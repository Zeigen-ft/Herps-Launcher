"""Local, consent-based installation of a reviewed v1 lock and its sibling packages."""
from pathlib import Path
from zipfile import BadZipFile

from .core import atomic, digest, inspect_mod, json_write, package_inspections
from .port_lock import read_lock, verify_side


def plan(launcher, path):
    path = Path(path)
    lock = read_lock(path)
    # Check each component below the launcher support root on review and approval.
    current = launcher.support
    for part in launcher.game.relative_to(current).parts:
        current = current / part
        if current.is_symlink() or current.is_junction():
            raise ValueError("Choose a profile without linked profile folders")
    if launcher.port_lock_path.exists() or launcher.port_lock_path.is_symlink():
        raise ValueError("This profile already has a port lock")
    if launcher.schematic_enabled([]):
        raise ValueError("Choose a separate test profile without bundled Litematica")
    mode = lock.get("profile_mode", "client")
    records = lock["packages"]
    needed = {k for k, record in records.items() if mode == "integrated" or record["side"] != "server"}
    if not needed:
        raise ValueError("No client packages in this lock")
    folder = launcher.game / "horizon-mods"
    if folder.is_symlink() or folder.is_junction() or (launcher.game / "horizon-mods.txt").is_symlink():
        raise ValueError("Choose a profile without linked mod files or folders")
    existing = {m.id: m for m in launcher.mods()}
    if any(launcher.enabled(m) for m in existing.values()):
        raise ValueError("Choose a profile without enabled mods")
    if needed & existing.keys():
        raise ValueError(f"Already installed: {sorted(needed & existing.keys())}")
    for key in sorted(needed):
        target = folder / (key + ".hmod")
        if target.exists() or target.is_symlink():
            raise ValueError(f"Occupied package destination for {key}")
    by_hash = {records[k]["sha256"]: k for k in needed}
    sources = {}
    # Check likely names first, still accepting renamed packages by digest.
    candidates = sorted(path.parent.glob("*.hmod"), key=lambda p: p.stem not in needed)
    for source in candidates:
        if source.is_symlink() or not source.is_file() or source.stat().st_size > 96 << 20:
            continue
        key = by_hash.get(digest(source))
        if key:
            sources[key] = source
            if len(sources) == len(needed):
                break
    if needed - sources.keys():
        lines = ["Missing or changed sibling packages. Place matching .hmod files beside the lock."]
        for key in sorted(needed - sources.keys()):
            parents = sorted(k for k in needed if key in records[k]["requires"])
            detail = ", required by " + ", ".join(parents) if parents else ""
            lines.append(f"{key} {records[key]['version']} (SHA-256 {records[key]['sha256'][:12]}…{detail})")
        raise ValueError("\n".join(lines))
    try:
        order = verify_side(lock, sources.values(), mode)
    except BadZipFile as error:
        raise ValueError("Corrupt .hmod archive. Replace the damaged package and review again.") from error
    return lock, [sources[k] for k in order]


@package_inspections()
def install(launcher, path, reviewed, *, consent=False):
    if not consent:
        raise ValueError("Review and approve the package set first")
    lock, sources = plan(launcher, path)
    if lock != reviewed:
        raise ValueError("Lock changed during review")
    settings = launcher.game / "horizon-mods.txt"
    original = settings.read_bytes() if settings.exists() else None
    lock_path = launcher.port_lock_path
    added = []
    writing_lock = False
    try:
        for source in sources:
            mod = launcher.install_mod(source, pending=added)
            record = lock["packages"].get(mod.id)
            if mod.native or not record or digest(mod.path) != record["sha256"]:
                raise ValueError("Mod changed during installation")
        for mod in added:
            launcher.set_enabled(mod, True)
        order = launcher.check_client_ports(lock)
        # The atomic lock rename commits the already verified package set.
        writing_lock = True
        json_write(lock_path, lock)
        return order
    except (Exception, KeyboardInterrupt):
        if writing_lock and lock_path.is_file() and not lock_path.is_symlink():
            try:
                committed = read_lock(lock_path) == lock
            except (OSError, ValueError):
                committed = False
            if committed:
                raise
        for mod in reversed(added):
            mod.path.unlink(missing_ok=True)
        if original is None:
            settings.unlink(missing_ok=True)
        elif not settings.exists() or settings.read_bytes() != original:
            atomic(settings, original)
        raise


def summary(lock, sources):
    lines = []
    for source in sources:
        mod = inspect_mod(source)
        record = lock["packages"].get(mod.id)
        if not record or digest(source) != record["sha256"]:
            raise ValueError("Package changed during review. Review the packages again.")
        caps = ", ".join(mod.metadata.get("capabilities", [])) or "none"
        lines.append(f"{mod.id} {record['version']} ({record['side']}, API {record['api']}) · {caps}")
        if record["requires"]:
            deps = ", ".join(f"{key} {version}" for key, version in sorted(record["requires"].items()))
            lines.append(f"    Requires {deps}")
    return "\n".join(lines)
