"""Exercise the packaged launcher's dedicated path using disposable local files."""
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent / "desktop"))
from herps_launcher import core, modded_host, port_lock, preview_runtime as runtime


class HostTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        app = self.app = core.Launcher(base / "support")
        app.add_profile("round22")
        mods = app.game / "horizon-mods"
        mods.mkdir(parents=True)
        models = base / "models"
        for key, (version, names) in runtime.PACKS.items():
            with ZipFile(mods / (key + ".hmod"), "w") as archive:
                archive.writestr("horizon-mod.toml", f'id="{key}"\nname="{key}"\nversion="{version}"\n'
                                 'api="0.2"\nside="both"\ncapabilities=["registries"]')
                for name in names:
                    entity = runtime.ENTITIES[name]
                    archive.writestr(f"data/{key}/loot_table/entities/{entity.split(':')[1]}.json", "{}")
                    core.json_write(models / name / "model.json", {"id": entity, "texture": entity})
                    core.atomic(models / name / "assets" / key / "textures" /
                                (entity.split(":")[1] + ".png"), b"texture")
        hud = Path(__file__).parent / "desktop/vantage_hud.hmod"
        core.atomic(mods / hud.name, hud.read_bytes())
        ids = [*runtime.PACKS, "vantage_hud"]
        core.update_pairs(app.game / "horizon-mods.txt", {"mod." + key: "true" for key in ids})
        lock = port_lock.build_lock(mods.glob("*.hmod"), {key: {} for key in ids})
        core.json_write(app.port_lock_path, lock)
        self.original_lock = app.port_lock_path.read_bytes()
        self.world = base / "original" / "Survival"
        core.atomic(self.world / "level.dat", b"original")
        core.atomic(self.world / "session.lock", b"lock")
        core.atomic(self.world.parent / "server.properties", b"level-name=Survival\n")
        core.atomic(self.world.parent / "eula.txt", b"eula=true\n")
        core.atomic(self.world.parent / "whitelist.json", b"[]")
        (app.support / "resources" / core.GAME).mkdir(parents=True)
        checkout = base / "performance"
        core.atomic(checkout / "OPTIMIZED-SERVER.txt", b"")
        core.atomic(checkout / "Herspers-Minecraft.exe", b"launcher")
        with patch.object(core.platform, "system", return_value="Windows"):
            app.set_performance_server(checkout, self.world, 25565)
        self.directory = modded_host.destination(app, self.world)
        self.binary = base / "engine/horizon-client.exe"
        core.atomic(self.binary, b"HERPS_PERF_BIND")
        self.binary.chmod(0o755)
        self.models = models

    def test_first_host_and_resume(self):
        app = self.app
        with patch.object(core.platform, "system", return_value="Windows"), \
             patch.object(core, "target", return_value="x86_64-pc-windows-msvc"), \
             patch.object(core, "tailscale", return_value={"connected": True, "ips": ["100.80.1.2"]}), \
             patch.object(core.socket, "socket"), patch.object(core.subprocess, "Popen") as popen, \
             patch.object(runtime, "__file__", str(self.binary.parents[1] / "launcher/preview_runtime.py")), \
             patch.dict(sys.modules, herps_engine_payload=types.SimpleNamespace(ENGINE_SHA=core.digest(self.binary))):
            receipt = self.binary.with_name("runtime.json")
            core.json_write(receipt, runtime.receipt(self.binary, core.target()))
            runtime.select(app, receipt, self.models, approved=runtime.snapshot(app, receipt, self.models))
            self.assertEqual(app.launch_performance_server(), "100.80.1.2:25565")
            cmd = popen.call_args.args[0]
            self.assertIn("--dedicated", cmd)
            self.assertEqual(cmd[0], str(self.binary))
            self.assertEqual(popen.call_args.kwargs["cwd"], self.directory)
            self.assertEqual(popen.call_args.kwargs["env"]["HERPS_PERF_BIND"], "100.80.1.2")
            self.assertEqual(app._command(object(), "100.80.1.2:25565", "Alex", False)[0], cmd[0])
            self.assertEqual({p.stem for p in (self.directory / "horizon-mods").iterdir()}, set(runtime.PACKS))
            copy = self.directory / self.world.name
            self.assertFalse((copy / "session.lock").exists())
            self.assertEqual((self.directory / "whitelist.json").read_bytes(), b"[]")
            (copy / "level.dat").write_bytes(b"progress")
            app.launch_performance_server()
            self.assertEqual((copy / "level.dat").read_bytes(), b"progress")
            self.assertEqual((self.world / "level.dat").read_bytes(), b"original")
            self.assertEqual(app.port_lock_path.read_bytes(), self.original_lock)
            (self.directory / "horizon-mods/adventurez.hmod").unlink()
            with self.assertRaisesRegex(ValueError, "missing"):
                app.launch_performance_server()
            self.assertEqual(popen.call_count, 2)

    def test_round22_runtime_is_upgraded_without_changing_reviewed_files(self):
        previous = self.app.state / "old/horizon-client.exe"
        core.atomic(previous, b"round22")
        armor = previous.with_name("herps-armor.json")
        core.atomic(armor, b"wearables")
        with patch.object(runtime, "resolve", return_value=(previous, self.models)), \
             patch.object(runtime, "ROUND22_ENGINE", core.digest(previous)), \
             patch.object(runtime, "ARMOR_SHA", core.digest(armor)), \
             patch.object(runtime, "__file__", str(self.binary.parents[1] / "launcher/preview_runtime.py")), \
             patch.dict(sys.modules, herps_engine_payload=types.SimpleNamespace(ENGINE_SHA=core.digest(self.binary))):
            updated, models = runtime.launch_runtime(self.app, hosting=True)
            self.assertEqual((updated, models), runtime.launch_runtime(self.app))
            self.assertEqual(updated.read_bytes(), self.binary.read_bytes())
            self.assertEqual(updated.with_name(armor.name).read_bytes(), armor.read_bytes())
            self.assertEqual(previous.read_bytes(), b"round22")
            self.assertEqual(self.app.port_lock_path.read_bytes(), self.original_lock)

    def test_interrupted_copy_and_retry(self):
        with patch.object(modded_host.shutil, "copytree", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"):
                modded_host.prepare(self.app, self.world, self.directory)
        self.assertFalse(self.directory.exists())
        copy = modded_host.prepare(self.app, self.world, self.directory)
        self.assertEqual((copy / "level.dat").read_bytes(), b"original")

    def test_running_source(self):
        with modded_host._stopped(self.world):
            with self.assertRaisesRegex(ValueError, "Stop the source"):
                modded_host.prepare(self.app, self.world, self.directory)
        self.assertFalse(self.directory.exists())

    def test_unmodded_and_damaged_client(self):
        app = self.app
        (app.game / "horizon-mods/cataclysm.hmod").unlink()
        with self.assertRaisesRegex(ValueError, "missing"):
            modded_host.prepare(app, self.world, self.directory)
        self.assertFalse(self.directory.exists())
        app.config["profile"] = "default"
        self.assertIsNone(modded_host.destination(app, self.world))

    def test_mac_terminal_launch(self):
        import subprocess
        from herps_launcher import perf_server
        path = self.app.state / "host path with ' single quote"
        path.mkdir()
        script = "import os; print(os.getcwd(), os.environ['HERPS_PERF_BIND'])"
        with patch.object(subprocess, "run") as run:
            perf_server.open_terminal(self.app.state, path, [sys.executable, "-c", script],
                                      {"HERPS_PERF_BIND": "100.70.1.2", "OTHER": "private"})
            command = Path(run.call_args.args[0][-1])
        self.assertNotIn("private", command.read_text())
        if sys.platform != "win32":
            result = subprocess.check_output([command], text=True)
            self.assertEqual(result.strip(), str(path.resolve()) + " 100.70.1.2")
            self.assertFalse(command.exists())

    def test_no_implicit_eula(self):
        (self.world.parent / "eula.txt").unlink()
        with self.assertRaisesRegex(ValueError, "eula=true"):
            modded_host.prepare(self.app, self.world, self.directory)
        self.assertIn(b"eula=false", (self.directory / "eula.txt").read_bytes())
        self.assertFalse((self.world.parent / "eula.txt").exists())


if __name__ == "__main__":
    unittest.main()
