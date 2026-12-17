"""Read-only Herps port checks. Only target .hmod inputs, never source JARs."""
import re
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from .core import GAME, ID, REVISION, digest, inspect_mod


def build_lock(paths, requirements):
    """Resolve explicit, exact Herps dependencies and hash the supplied files.

    requirements must include an entry for every ID, even independent ports.
    A lock records file identity, not a compatibility or trust certificate.
    """
    packages = {}
    for value in paths:
        path = Path(value)
        if path.suffix != ".hmod":
            raise ValueError(f"Expected a converted .hmod package: {path.name}")
        before = digest(path)
        mod = inspect_mod(path)
        if digest(path) != before:
            raise ValueError(f"File changed while inspecting {path.name}")
        if mod.id in packages:
            raise ValueError(f"Duplicate mod ID {mod.id}")
        side = mod.metadata.get("side", "client")
        if side not in ("client", "server", "both"):
            raise ValueError(f"Unknown side for {mod.id}")
        if not isinstance(mod.version, str) or not mod.version.strip():
            raise ValueError(f"Invalid version for {mod.id}")
        packages[mod.id] = dict(version=mod.version, sha256=before,
                                side=side, api=mod.metadata["api"])
    if not isinstance(requirements, dict) or any(not isinstance(k, str) for k in requirements):
        raise ValueError("Expected a dependency map keyed by package ID")
    missing = sorted(requirements.keys() - packages.keys())
    extra = sorted(packages.keys() - requirements.keys())
    if missing or extra:
        raise ValueError(f"Missing packages {missing}. Packages without lock entries {extra}")
    if not packages:
        raise ValueError("Supply at least one package")
    order = _resolve(packages, requirements)
    for key, deps in requirements.items():
        packages[key]["requires"] = dict(sorted(deps.items()))
    return dict(schema=1, game=GAME, horizon=REVISION,
                packages={key: packages[key] for key in sorted(packages)}, order=order)


def _resolve(packages, requirements):
    graph = TopologicalSorter()
    for key in sorted(packages):
        deps = requirements[key]
        if not isinstance(deps, dict):
            raise ValueError(f"Expected a dependency map for {key}")
        for dep, version in deps.items():
            if not isinstance(dep, str) or not ID.fullmatch(dep) or dep not in packages:
                raise ValueError(f"{key} requires missing package {dep}")
            if packages[dep]["version"] != version:
                raise ValueError(f"{key} requires {dep} exactly {version}, found {packages[dep]['version']}")
            if packages[dep]["side"] not in ("both", packages[key]["side"]):
                raise ValueError(f"{key} cannot depend on {packages[dep]['side']}-only {dep}")

        graph.add(key, *sorted(deps))
    try:
        return list(graph.static_order())
    except CycleError as error:
        raise ValueError("Dependency cycle through " + " -> ".join(error.args[1])) from error


def validate_lock(lock):
    if (not isinstance(lock, dict) or type(lock.get("schema")) is not int
            or (lock.get("schema"), lock.get("game"), lock.get("horizon")) != (1, GAME, REVISION)):
        raise ValueError("Unsupported lock or engine target")
    if lock.get("profile_mode", "client") not in ("client", "integrated"):
        raise ValueError("Unsupported port profile mode")
    packages = lock.get("packages")
    if not isinstance(packages, dict) or not packages:
        raise ValueError("Missing locked packages")
    for key, item in packages.items():
        if (not isinstance(key, str) or not ID.fullmatch(key) or not isinstance(item, dict)
                or set(item) != {"version", "sha256", "side", "api", "requires"}
                or not isinstance(item["version"], str) or not item["version"].strip()
                or not isinstance(item["sha256"], str) or not re.fullmatch("[a-f0-9]{64}", item["sha256"])
                or item["side"] not in ("client", "server", "both")
                or item["api"] not in ("0.1", "0.2", "0.3")
                or (item["side"] == "server") != (item["api"] == "0.3")):
            raise ValueError(f"Invalid package record for {key}")
    order = _resolve(packages, {k: v["requires"] for k,v in packages.items()})
    if lock.get("order") != order:
        raise ValueError("Invalid package order in port lock")


def verify_side(lock, paths, side):
    """Reinspect exactly the files intended for this side against a trusted lock."""
    if side not in ("client", "server", "integrated"):
        raise ValueError("Expected client, server or integrated")
    validate_lock(lock)
    expected = {k: v for k, v in lock["packages"].items() if side == "integrated" or v["side"] in ("both", side)}
    paths = list(paths)
    if not expected and not paths:
        return []
    requirements = {key: item.get("requires") for key, item in expected.items()}
    actual = build_lock(paths, requirements)
    for key, item in actual["packages"].items():
        if item != expected[key]:
            raise ValueError(f"{side} package differs from lock: {key}")
    return actual["order"]


LOCK_NAME = "herps-ports.lock.json"


def read_lock(path):
    """Read a reviewed v1 lock without silently discarding duplicate keys."""
    import json

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate lock key {key}")
            result[key] = value
        return result

    with path.open("rb") as stream:
        data = stream.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise ValueError("Port lock exceeds 1 MiB")
    lock = json.loads(data, object_pairs_hook=unique)
    validate_lock(lock)
    return lock


def enabled_paths(directory):
    """Match Horizon's mod.<id>:true flags. Reject ambiguous toggles."""
    settings = directory / "horizon-mods.txt"
    enabled = set()
    seen = set()
    if settings.exists():
        for line in settings.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition(":")
            key = key.strip()
            if not sep or not key.startswith("mod."):
                continue
            name = key[4:]
            if name in seen or value.strip() not in ("true", "false"):
                raise ValueError(f"Ambiguous mod flag {key} in {settings}")
            seen.add(name)
            if value.strip() == "true":
                enabled.add(name)
    paths = []
    found = set()
    for folder, extension in (("horizon-mods", ".hmod"), ("horizon-native-mods", ".hnmod")):
        for path in sorted((directory / folder).glob("*" + extension)):
            mod_id = inspect_mod(path).id
            if mod_id in enabled:
                paths.append(path)
                found.add(mod_id)
    if enabled - found:
        raise ValueError(f"Enabled packages missing from disk {sorted(enabled - found)}")
    return paths


def verify_directory(lock, directory, side):
    try:
        return verify_side(lock, enabled_paths(directory), side)
    except ValueError as error:
        raise ValueError(f"Port check failed for {side} in {directory}. {error}") from error
