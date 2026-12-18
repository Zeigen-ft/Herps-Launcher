"""Start the Mac launcher from a relocatable application bundle."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
from herps_launcher import app, core, onboarding, preview_runtime


class MacLauncher(core.Launcher):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bundled = root.parent / "Herspers Minecraft.app"
        current = self.config.get("installation")
        if not current or not Path(current).exists() or Path(current).name == bundled.name:
            game = core.Installation.inspect(bundled)
            self.config.update(installation=str(game.root), installation_identity=game.build_identity())


def smoke():
    import four_pack
    import nbtlib
    import yaml
    from PySide6.QtWidgets import QApplication

    with tempfile.TemporaryDirectory() as temp:
        support = Path(temp)
        qt = QApplication([])
        launcher = MacLauncher(support)
        assert app.__version__ == "4.0.5"
        assert launcher.installation().root == root.parent / "Herspers Minecraft.app"
        assert not onboarding.check(launcher)[1]
        assert four_pack.TARGET == core.target()
        assert (root / ".cache/herps-host").is_file()
        assert (root / "bin/horizon-port-pack").is_file()
        subprocess.run([root / "bin/cargo-horizon-mod", "check", root / "vantage_hud.hmod"], check=True)
        binary, receipt = preview_runtime.inspect_runtime(root / "engine/runtime.json")
        assert receipt["sha256"] == four_pack.ENGINE_SHA
        for client in (binary, launcher.installation().binary("horizon-client")):
            info = json.loads(subprocess.check_output([client, "--launch-api"], timeout=60))
            assert info["minecraft"] == "26.3"
            assert core.perf_server.supports_private_bind(client)
            folder = support / client.parent.name
            folder.mkdir()
            cmd, env = core.perf_server.launch(dict(data_dir=folder, resources=support,
                                                  world="World", bind="100.80.1.2", port=25565), client)
            subprocess.run(cmd + ["--initSettings"], stdin=subprocess.DEVNULL, cwd=folder, env=env, check=True, timeout=60)
            assert "eula=false" in (folder / "eula.txt").read_text()
            env["HERPS_PERF_BIND"] = "0.0.0.0"
            assert subprocess.run(cmd + ["--initSettings"], stdin=subprocess.DEVNULL, cwd=folder, env=env, timeout=60).returncode != 0
        window = app.Window(launcher)
        window.show()
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QDialog, QPushButton
        from herps_launcher.quick_pack import SOURCES
        assert set(four_pack.EXPECTED) == set(SOURCES)
        seen = []
        def review_dialog():
            dialog = qt.activeModalWidget()
            if isinstance(dialog, QDialog):
                seen.extend(b.text() for b in dialog.findChildren(QPushButton))
                dialog.reject()
        QTimer.singleShot(100, review_dialog)
        window.four_mod_setup()
        assert "Install four mods" in seen and "Open game mods folder" in seen
        assert launcher.config["profiles"] == ["default"]
        for page in range(8):
            window.navigate(page)
            qt.processEvents()
            assert window.pages.currentIndex() == page
        assert window.performance_info.text()
        window.close()
        print("Herps", app.__version__, core.target(), "installed Mac smoke passed")


if __name__ == "__main__":
    app.Launcher = MacLauncher
    if sys.argv[1:] == ["--smoke-test"]:
        smoke()
    else:
        raise SystemExit(app.main())
