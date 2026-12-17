"""Keep reviewed runtime pins independent of the candidate client/server set."""
from copy import copy
from pathlib import Path
import shutil
import uuid

from ..core import json_write
from ..port_lock import build_lock, read_lock, verify_side
from ..server_preflight import check_pair
from .adapter import _json
from .library import JavaModLibrary, _plain, MAX_BYTES, MAX_FILES


def packages(folder: Path):
    _plain(folder)
    if not folder.is_dir():
        raise ValueError("Select a staged package directory")
    paths, total = [], 0
    for path in folder.iterdir():
        if path.suffix.lower() not in (".hmod", ".hnmod", ".jar"):
            continue
        _plain(path)
        if path.suffix != ".hmod" or not path.is_file():
            raise ValueError(f"Only converted .hmod packages are allowed: {path.name}")
        total += path.stat().st_size
        if len(paths) >= MAX_FILES or total > MAX_BYTES:
            raise ValueError("Target set exceeds 4096 files or 512 MiB")
        paths.append(path)
    return sorted(paths)


def read_review(path, reference=None):
    _plain(path)
    if path.stat().st_size > 4 << 20:
        raise ValueError("Review file exceeds 4 MiB")
    if reference is None:
        return read_lock(path)
    return build_lock(packages(reference), _json(path.read_text(encoding="utf-8")))


def verify_targets(launcher, lock, client, server):
    clients = packages(client)
    if lock.get("profile_mode") == "integrated":
        if server is not None:
            raise ValueError("Select one combined directory for an integrated profile")
        order = verify_side(lock, clients, "integrated")
        report = dict(schema=1, integrated=order, status="files_match", gameplay="unverified")
        launcher.installation()
        return report, clients
    servers = packages(server) if server else []
    report = check_pair(lock, clients, servers)
    if not report["client"]:
        raise ValueError("No client targets to install")
    launcher.installation()
    return report, clients


def install_test_profile(launcher, lock, client, server, *, reviewed=False):
    if not reviewed:
        raise ValueError("Explicit partial conversion review required")
    library = JavaModLibrary(launcher)
    with library._mutation():
        report, paths = verify_targets(launcher, lock, client, server)
        name = "port_test_" + uuid.uuid4().hex[:12]
        test = copy(launcher)
        test.config = dict(launcher.config, profile=name)
        library._safe(test.game.absolute())
        if name in launcher.config["profiles"]:
            raise ValueError("Profile already exists")
        test.game.mkdir(parents=True, exist_ok=False)
        try:
            for path in paths:
                test.install_mod(path)
            mode = lock.get("profile_mode", "client")
            order = verify_side(lock, packages(test.game / "horizon-mods"), mode)
            if order != report[mode]:
                raise ValueError("Client plan changed during staging")
            # Use the launcher's active lock. Keep every package disabled until
            # the user enables it. Validate the stored lock before publishing.
            json_write(test.port_lock_path, lock)
            if read_lock(test.port_lock_path) != lock:
                raise ValueError("Stored port lock differs from the reviewed lock")
            profiles = [*launcher.config["profiles"], name]
            json_write(launcher.config_file, dict(launcher.config, profiles=profiles))
        except Exception:
            shutil.rmtree(test.game)
            raise
        launcher.config["profiles"] = profiles
        return name
