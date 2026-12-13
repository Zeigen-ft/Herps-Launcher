"""Install the pinned RC1 mod into the active profile using the existing Herps cache."""
from pathlib import Path
import shutil
import sys
import tempfile

from herps_launcher.core import (Launcher, REVISION, digest, inspect_mod, json_write,
                                 read_json, support_dir, target)

PATCHES = "903c8dcfc1ce74be20cc7283dfec7b34aae4935ace5acb89b8b961093c3c3757"


def install(launcher, payload, confirm):
    if (launcher.state / "window.lock").exists():
        raise ValueError("Close Herps Launcher and the game before installing.")
    launcher.acquire()
    try:
        installation = launcher.installation()
        engine = installation.metadata.get("engine_source") or {}
        if engine.get("patches_sha256") != PATCHES:
            raise ValueError("The selected game differs from multiplayer RC1. No mod installed. "
                             "Keep your current installation. Game patch ID: " + str(engine.get("patches_sha256")))
        if not (launcher.support / "resources" / "26.3").is_dir():
            raise ValueError("No prepared Herps 26.3 resources found. Check PLAY in your original launcher.")
        mod = inspect_mod(payload / "Herps-Litematica-0.5.0.hnmod")
        binary = payload / "client.bin"
        checksum = digest(binary)
        if mod.id != "herps_litematic" or mod.version != "0.5.0" or not mod.native:
            raise ValueError("Unexpected mod package")
        mods = launcher.mods()
        existing = next((m for m in mods if m.id == mod.id), None)
        if existing and (not existing.native or digest(existing.path) != digest(mod.path)):
            raise ValueError("A different Litematica version is installed. Use Mods > Remove to backup for that mod first.")
        if any(m.native and m != existing and launcher.enabled(m) for m in mods):
            raise ValueError("Other native mods are enabled. This package needs a profile without them.")
        game = launcher.game
        folder = game / "horizon-native-mods"
        destination = folder / (mod.id + ".hnmod")
        build = launcher.state / "native" / launcher.build_key([mod])
        client = build / "horizon-client.exe"
        for path in (game, folder, build.parent, build, client, build / "receipt.json",
                     destination, game / "horizon-mods.txt", game / "schematics"):
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"Linked destination detected: {path}")
        if not existing and destination.exists():
            raise ValueError("A file already occupies the mod destination.")
        if build.exists() and (not client.is_file() or digest(client) != checksum or
                               read_json(build / "receipt.json").get("sha256") != checksum):
            raise ValueError("A different cached build already exists. No files replaced.")
        if not confirm(f"Enable Litematica 0.5.0 for {launcher.config['profile']}?\n\n"
                       f"Game: {installation.root}\nProfile: {game}\n\n"
                       "This adds the prebuilt RC1 client to Herps' native mod cache. "
                       "Your launcher, game installation and servers stay in place."):
            return False
        if read_json(launcher.config_file) != launcher.config or (launcher.state / "window.lock").exists():
            raise ValueError("Herps settings changed. Close Herps and try again.")
        build.parent.mkdir(exist_ok=True)
        if not build.exists():
            with tempfile.TemporaryDirectory(dir=build.parent) as tmp:
                stage = Path(tmp) / "cache"
                stage.mkdir()
                shutil.copyfile(binary, stage / client.name)
                if digest(stage / client.name) != checksum:
                    raise ValueError("Copy verification failed.")
                json_write(stage / "receipt.json", {"target": target(), "revision": REVISION,
                                                   "sha256": checksum, "prebuilt": "Herps Litematica 0.5.0"})
                stage.rename(build)
        (game / "schematics").mkdir(parents=True, exist_ok=True)
        if not existing:
            folder.mkdir(exist_ok=True)
            with destination.open("xb") as out:
                out.write(mod.path.read_bytes())
        try:
            launcher.set_enabled(existing or mod, True)
        except Exception:
            if not existing:
                destination.unlink()
            raise
        return True
    finally:
        launcher.release()


def check_package(stock):
    """Test the frozen payload using disposable data, without touching the active profile."""
    with tempfile.TemporaryDirectory() as tmp:
        support = Path(tmp)
        (support / "resources/26.3").mkdir(parents=True)
        json_write(support / "herps-launcher/settings.json",
                   {"profile": "default", "installation": str(stock), "profiles": ["default"]})
        launcher = Launcher(support)
        payload = Path(sys._MEIPASS) / "payload"
        if not install(launcher, payload, lambda _: True):
            raise ValueError("Package installation test failed")
        client = launcher.native_binary()
        if not client or digest(client) != digest(payload / "client.bin"):
            raise ValueError("Packaged build was not selected")
        mod, = launcher.mods()
        launcher.set_enabled(mod, False)
        if launcher.native_binary() is not None:
            raise ValueError("Disabling the mod failed")
    return 0


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--check-package":
        try:
            return check_package(Path(sys.argv[2]).resolve(strict=True))
        except Exception:
            return 1
    import ctypes
    message = ctypes.windll.user32.MessageBoxW
    def show(text, flags=0):
        return message(None, text, "Herps Litematica 0.5.0", flags)
    try:
        support = support_dir()
        settings = support / "herps-launcher/settings.json"
        if not settings.exists() or not read_json(settings).get("installation"):
            raise ValueError("Open your existing Herps launcher, validate the game in Settings, then close it.")
        launcher = Launcher(support)
        if install(launcher, Path(sys._MEIPASS) / "payload", lambda text: show(text, 0x124) == 6):
            show("Installed. Open your usual Herps Launcher and use PLAY or JOIN. "
                 "Press M in a world. To switch back, disable herps_litematic in Mods.\n\n"
                 f"Copy .litematic files into:\n{launcher.game / 'schematics'}")
    except Exception as error:
        show(str(error), 0x10)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
