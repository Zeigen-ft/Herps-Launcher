"""Read-only Herps port checks. Only target .hmod inputs, never source JARs."""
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
        packages[key]["requires"] = dict(sorted(deps.items()))
        graph.add(key, *sorted(deps))
    try:
        order = list(graph.static_order())
    except CycleError as error:
        raise ValueError("Dependency cycle through " + " -> ".join(error.args[1])) from error
    return dict(schema=1, game=GAME, horizon=REVISION,
                packages={key: packages[key] for key in sorted(packages)}, order=order)


def verify_side(lock, paths, side):
    """Reinspect exactly the files intended for this side against a trusted lock."""
    if side not in ("client", "server"):
        raise ValueError("Expected client or server")
    if not isinstance(lock, dict) or (lock.get("schema"), lock.get("game"), lock.get("horizon")) != (1, GAME, REVISION):
        raise ValueError("Unsupported lock or engine target")
    packages = lock.get("packages")
    if not isinstance(packages, dict) or not packages:
        raise ValueError("Missing locked packages")
    expected = {}
    for key, item in packages.items():
        if not isinstance(item, dict) or item.get("side") not in ("both", "client", "server"):
            raise ValueError(f"Invalid package record for {key}")
        if item["side"] in ("both", side):
            expected[key] = item
    paths = list(paths)
    if not expected and not paths:
        return []
    requirements = {key: item.get("requires") for key, item in expected.items()}
    actual = build_lock(paths, requirements)
    for key, item in actual["packages"].items():
        if item != expected[key]:
            raise ValueError(f"{side} package differs from lock: {key}")
    return actual["order"]
