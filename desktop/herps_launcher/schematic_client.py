"""Optional RC1 client packaged beside the stock game, never used to host."""
import hashlib
from pathlib import Path
import sys


def bundled():
    if sys.platform != "win32":
        return None
    try:
        # Generated inside the packaging work directory and frozen into the EXE.
        from herps_litematica_payload import SHA256
    except ImportError:
        return None
    return (Path(sys.executable).parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parents[2]) / "litematica" / "horizon-client.exe", SHA256


def verified(payload):
    path, expected = payload
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing Litematica client. Extract the entire ZIP or turn Litematica off on Home.")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Litematica client changed. Extract a fresh package or turn Litematica off on Home.")
    return path


def import_file(game, source):
    """Copy a gzip schematic without overwriting files or unpacking untrusted NBT here."""
    if source.suffix.lower() != ".litematic" or not source.is_file() or source.is_symlink():
        raise ValueError("Choose a regular .litematic file.")
    limit = 32 << 20
    with source.open("rb") as inp:
        data = inp.read(limit + 1)
    if len(data) > limit or not data.startswith(b"\x1f\x8b\x08"):
        raise ValueError("Choose a gzip .litematic file up to 32 MiB.")
    folder = game / "schematics"
    if folder.is_symlink() or (hasattr(folder, "is_junction") and folder.is_junction()):
        raise ValueError("Use a regular schematics folder inside this profile.")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / source.name
    if target.is_symlink():
        raise ValueError("Choose a different file name. The destination is a link.")
    if target.exists():
        if target.is_file() and target.stat().st_size == len(data) and target.read_bytes() == data:
            return target
        raise ValueError("A different schematic has this name. Rename the incoming file first.")
    if sum(p.suffix.lower() == ".litematic" and p.is_file() for p in folder.iterdir()) >= 256:
        raise ValueError("This profile already has 256 schematics.")
    with target.open("xb") as out:
        try:
            out.write(data)
            out.flush()
        except OSError:
            out.close()
            target.unlink(missing_ok=True)
            raise
    return target
