"""Run on the Windows builder with the original unmodified Dual Host modules."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "original"), str(root / "packaging")]
from install_litematica import Launcher, install, digest, json_write

with tempfile.TemporaryDirectory() as tmp:
    support = Path(tmp)
    (support / "resources/26.3").mkdir(parents=True)
    settings = support / "herps-launcher/settings.json"
    stock = root / "base/Herps Launcher/game/Herspers-Minecraft"
    json_write(settings, {"profile": "default", "installation": str(stock), "profiles": ["default"]})
    launcher = Launcher(support)
    snapshot = settings.read_bytes()
    game = launcher.game
    save = game / "saves/test/level.dat"
    save.parent.mkdir(parents=True)
    save.write_bytes(b"fixture")
    source = root / "payload"
    assert not install(launcher, source, lambda text: False)
    assert not launcher.mods()
    assert install(launcher, source, lambda text: True)
    assert install(launcher, source, lambda text: True)
    launcher = Launcher(support)
    for args in ((), ("100.80.12.34:25565", "TestPlayer")):
        cmd = launcher.command(*args)
        assert digest(Path(cmd[0])) == digest(source / "client.bin")
        assert cmd[cmd.index("--resources") + 1] == str(support / "resources/26.3")
        assert cmd[cmd.index("--game-dir") + 1] == str(game)
    subprocess.run([cmd[0], "--launch-api"], check=True, timeout=30)
    mod, = launcher.mods()
    launcher.set_enabled(mod, False)
    assert Path(launcher.command()[0]) == stock / "bin/horizon-client.exe"
    assert settings.read_bytes() == snapshot and save.read_bytes() == b"fixture"
    assert not (support / "servers").exists()
