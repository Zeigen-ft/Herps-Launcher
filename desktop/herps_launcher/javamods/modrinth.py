"""Opt-in source retrieval via Modrinth v2 /version/{id}. No descriptor URLs."""
from hashlib import sha512
from http.client import HTTPException
from io import BytesIO
from pathlib import Path
import re
import tempfile
from urllib.parse import unquote, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

from ..core import GAME
from .graph import resolve
from .metadata import inspect_jar

MAX_JAR = 64 << 20
MAX_SET = 512 << 20


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Modrinth redirects are disabled")


def check(cancel):
    if cancel and cancel.is_set():
        raise InterruptedError("Dependency download cancelled")


def stream(url, output, limit, cancel):
    check(cancel)
    request = Request(url, headers={"User-Agent": "Zeigen-ft/Herps-Launcher/3.1 (Porting Studio)"})
    with build_opener(NoRedirect()).open(request, timeout=15) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError("Unexpected Modrinth response")
        declared = response.headers.get("Content-Length")
        if declared is not None and not 0 < int(declared) <= limit:
            raise ValueError("Invalid download length")
        count = 0
        while True:
            check(cancel)
            chunk = response.read(min(65536, limit - count + 1))
            if not chunk:
                break
            count += len(chunk)
            if count > limit:
                raise ValueError("Download exceeds size limit")
            output.write(chunk)
        check(cancel)
        if declared and int(declared) != count:
            raise ValueError("Truncated download")


def parse_selection(text):
    from .adapter import _json
    if len(text) > 65536:
        raise ValueError("Oversized Modrinth selection")
    data = _json(text)
    if not isinstance(data, dict) or not 1 <= len(data) <= 64:
        raise ValueError("Select 1–64 exact Modrinth versions")
    for key, pin in data.items():
        if (not re.fullmatch(r"[a-z][a-z0-9_-]{0,127}", key)
                or not isinstance(pin, dict) or set(pin) != {"project", "version"}
                or not all(isinstance(v, str) and re.fullmatch("[A-Za-z0-9]{1,64}", v)
                           for v in pin.values())):
            raise ValueError(f"Expected one project ID and version ID for {key}")
    return data


def artifact(pin, loader, cancel):
    from .adapter import _json
    project, version = pin["project"], pin["version"]
    data = BytesIO()
    stream("https://api.modrinth.com/v2/version/" + version, data, 2 << 20, cancel)
    release = _json(data.getvalue().decode())
    if (release["project_id"] != project or release["id"] != version
            or not isinstance(release["loaders"], list) or loader not in release["loaders"]
            or not isinstance(release["game_versions"], list) or GAME not in release["game_versions"]):
        raise ValueError("Project, version, loader or game mismatch")
    files = release["files"]
    if not isinstance(files, list):
        raise ValueError("Invalid Modrinth file list")
    candidates = [f for f in files if f["primary"] is True and f["filename"].endswith(".jar")]
    if len(candidates) != 1:
        raise ValueError("Missing or ambiguous primary Modrinth JAR")
    item = candidates[0]
    url, size, expected = item["url"], item["size"], item["hashes"]["sha512"]
    parts = urlsplit(url)
    filename = item["filename"]
    if (parts.scheme != "https" or parts.netloc != "cdn.modrinth.com" or parts.query or parts.fragment
            or not re.fullmatch(r"[A-Za-z0-9._+ ()-]+\.jar", filename)
            or unquote(parts.path) != f"/data/{project}/versions/{version}/{filename}"
            or any(ord(c) < 33 for c in url)):
        raise ValueError("Unapproved Modrinth URL or filename")
    if type(size) is not int or not 0 < size <= MAX_JAR or not re.fullmatch("[a-f0-9]{128}", expected):
        raise ValueError("Invalid size or SHA-512")
    return url, size, expected


def verified(path, size, expected, cancel):
    if path.is_symlink() or path.is_junction() or not path.is_file() or path.stat().st_size != size:
        return False
    digest = sha512()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(65536), b""):
            check(cancel)
            digest.update(chunk)
    return digest.hexdigest() == expected


def fetch(key, pin, loader, cache, budget, cancel=None):
    from json import dumps
    parse_selection(dumps({key: pin}))
    url, size, expected = artifact(pin, loader, cancel)
    if size > budget:
        raise ValueError("Dependency set exceeds import limits")
    if cache.is_symlink() or cache.is_junction():
        raise ValueError("Linked dependency cache")
    cache.mkdir(exist_ok=True, parents=True)
    target = cache / (expected + ".jar")
    if not verified(target, size, expected, cancel):
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            partial = Path(tmp) / "download"
            with partial.open("xb") as out:
                stream(url, out, size, cancel)
            if not verified(partial, size, expected, cancel):
                raise ValueError("Downloaded size or SHA-512 mismatch")
            check(cancel)
            partial.replace(target)
    return target


def complete(adapter, root, available, report, pins):
    """Recompute missing transitive IDs after each approved download."""
    attempted = set()
    records = report.raw_evidence["modrinth"] = {}
    budget = MAX_SET - sum(Path(m.raw["source_path"]).stat().st_size for m in available.values())
    while True:
        check(adapter.cancel)
        missing = set()
        for side in ("client", "server"):
            resolve(root, available, side, missing=missing)
        pending = sorted((missing & pins.keys()) - attempted)
        if not pending:
            return
        key = pending[0]
        attempted.add(key)
        record = records[key] = dict(pins[key])
        try:
            if len(available) >= 4096:
                raise ValueError("Too many dependencies")
            path = fetch(key, pins[key], root.loader, report.workspace.parent.parent / "modrinth",
                         budget, adapter.cancel)
            budget -= path.stat().st_size
            dest = adapter._copy(path, report.workspace / "dependencies" / path.name)
            if not verified(dest, path.stat().st_size, path.stem, adapter.cancel):
                raise ValueError("Dependency changed during staging")
            meta = inspect_jar(dest)
            if meta.mod_id != key or meta.loader != root.loader:
                raise ValueError("Downloaded descriptor ID or loader mismatch")
            meta.raw.update(source_path=str(dest), original_filename=path.name)
            available[key] = meta
            record.update(sha512=path.stem, sha256=meta.sha256, status="verified bytes")
        except InterruptedError:
            raise
        except (ValueError, OSError, HTTPException, KeyError, TypeError, AttributeError) as exc:
            record.update(status="unresolved", error=str(exc))
