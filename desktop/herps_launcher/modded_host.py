"""Private dedicated copies for the Round 22 and Herps 4 content profiles."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

from . import core, port_lock, preview_runtime


def four_pack(app):
    if not app.port_lock_path.exists():
        return False
    lock = port_lock.read_lock(app.port_lock_path)
    if set(lock["packages"]) != set(preview_runtime.PACKS) | {"vantage_hud"}:
        return False
    if any(lock["packages"][key]["side"] != "both" for key in preview_runtime.PACKS) or (
            lock["packages"]["vantage_hud"]["side"] != "client"):
        raise ValueError("Expected three shared ports and a client-only Vantage HUD")
    return True


def destination(app, world):
    if not four_pack(app):
        return None
    key = hashlib.sha256(os.fsencode(os.path.normcase(world.resolve()))).hexdigest()[:16]
    return app.support / "servers" / f"modded-{app.config['profile']}-{key}"


def _check_path(path):
    if path.is_symlink() or path.is_junction():
        raise ValueError(f"Linked server files are unsupported: {path}")


@contextmanager
def _stopped(world):
    session = world / "session.lock"
    _check_path(session)
    if not session.exists():
        yield
        if session.exists():
            raise ValueError("The source world opened during the copy. Stop it and retry.")
        return
    with session.open("rb") as stream:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError("Stop the source server before copying its world.") from error
        yield


def _ignore_links(folder, names):
    for name in names:
        _check_path(Path(folder) / name)
    return {"session.lock"}


def prepare(app, world, directory):
    lock = port_lock.read_lock(app.port_lock_path)
    app.check_client_ports(lock, joining=True)
    if directory.resolve().is_relative_to(world):
        raise ValueError("Choose a source world outside the modded server folder")
    _check_path(directory)
    _check_path(directory.parent)
    if not directory.exists():
        directory.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory.parent) as temp:
            stage = Path(temp) / "server"
            stage.mkdir()
            with _stopped(world):
                shutil.copytree(world, stage / world.name, ignore=_ignore_links)
                for name in ("server.properties", "eula.txt", "ops.json", "whitelist.json",
                             "banned-ips.json", "banned-players.json", "usercache.json"):
                    source = world.parent / name
                    _check_path(source)
                    if source.is_file():
                        shutil.copyfile(source, stage / name)
            stage_packages(app, stage, lock)
            stage.rename(directory)
    for path in (directory / world.name, directory / world.name / "level.dat",
                 directory / "server.properties", directory / "horizon-mods",
                 directory / port_lock.LOCK_NAME, directory / "horizon-mods.txt"):
        _check_path(path)
    if not (directory / world.name / "level.dat").is_file() or not (directory / "server.properties").is_file():
        raise ValueError(f"Incomplete modded server copy. Check {directory}")
    if port_lock.read_lock(directory / port_lock.LOCK_NAME) != lock:
        raise ValueError("This modded world uses a different lock. Restore its original profile.")
    port_lock.verify_directory(lock, directory, "server")
    eula = directory / "eula.txt"
    if not eula.exists():
        with eula.open("xb") as stream:
            stream.write(b"# Read https://aka.ms/MinecraftEULA before agreeing.\neula=false\n")
    declarations = [line.strip().lower() for line in eula.read_text(encoding="latin-1").splitlines()
                    if line.strip().lower().startswith("eula=")]
    if not declarations or declarations[-1] != "eula=true":
        raise ValueError(f"Review https://aka.ms/MinecraftEULA. If you agree, set eula=true in {eula} and host again.")
    return directory / world.name


def stage_packages(app, stage, lock):
    mods = stage / "horizon-mods"
    mods.mkdir()
    for path in port_lock.enabled_paths(app.game):
        mod_id = core.inspect_mod(path).id
        if mod_id in preview_runtime.PACKS:
            shutil.copyfile(path, mods / (mod_id + ".hmod"))
    core.update_pairs(stage / "horizon-mods.txt",
                      {"mod." + key: "true" for key in preview_runtime.PACKS})
    core.json_write(stage / port_lock.LOCK_NAME, lock)
    port_lock.verify_directory(lock, stage, "server")
