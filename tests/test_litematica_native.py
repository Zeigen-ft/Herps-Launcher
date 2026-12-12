"""Exercise the shipped .hnmod with the same import and staging APIs as the GUI."""
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
import unittest
from unittest.mock import patch

from herps_launcher.core import (GAME, REVISION, Installation, Launcher, digest, inspect_mod,
                                 json_write, stage_native_mod)
from tools.build_litematica_native import MIXINS, SOURCE, build, package


class NativeSchematicTests(unittest.TestCase):
    def test_import_toggle_and_stage_without_changing_a_save(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            launcher = Launcher(root / "support")
            launcher.add_profile("existing")
            world = launcher.game / "saves/test/level.dat"
            world.parent.mkdir(parents=True)
            world.write_bytes(b"existing world")
            path = build(root / "dist")
            self.assertEqual(package(), (path.name, path.read_bytes()))
            launcher.install_mod(path)
            mod, = launcher.mods()
            self.assertTrue(mod.native)
            self.assertFalse(launcher.enabled(mod))
            self.assertEqual(mod.id, "herps_litematic")
            self.assertEqual(mod.metadata["mixins"], MIXINS)
            self.assertEqual(mod.metadata["horizon"], REVISION)
            self.assertEqual(mod.metadata["game"], GAME)
            launcher.set_enabled(mod, True)
            self.assertTrue(launcher.enabled(mod))
            directory = stage_native_mod(mod, root / "mods")
            config = tomllib.loads((directory / "horizon-mixin.toml").read_text())
            for hook in config["injection"]:
                self.assertEqual((directory / hook["helper"]).read_bytes(),
                                 (SOURCE / hook["helper"]).read_text(encoding="utf-8").encode())
            self.assertEqual((directory / "guide.rs").read_bytes(),
                             (SOURCE / "guide.rs").read_text(encoding="utf-8").encode())
            self.assertEqual({p.name for p in directory.iterdir()},
                             {"guide.rs", "chat.rs", "commands.rs", "keys.rs", "outlines.rs", "models.rs", "hud.rs",
                              "reset.rs", "LICENSE.txt", "README.md", "horizon-mixin.toml"})
            launcher.set_enabled(mod, False)
            self.assertIsNone(launcher.native_binary())
            self.assertEqual(world.read_bytes(), b"existing world")

    def test_play_and_join_use_the_rebuilt_client_and_active_profile(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            launcher = Launcher(root / "support")
            launcher.add_profile("existing")
            launcher.install_mod(build(root / "dist"))
            mod, = launcher.mods()
            launcher.set_enabled(mod, True)
            install = Installation(root, root / "bin", root, {})
            with (patch.object(launcher, "installation", return_value=install),
                  patch("herps_launcher.core.target", return_value="x86_64-pc-windows-msvc"),
                  patch("herps_launcher.core.platform.system", return_value="Windows")):
                with self.assertRaisesRegex(ValueError, "need rebuilding"):
                    launcher.command()
                folder = launcher.state / "native" / launcher.build_key([mod])
                folder.mkdir(parents=True)
                binary = folder / "horizon-client.exe"
                binary.write_bytes(b"test client receipt fixture")
                json_write(folder / "receipt.json", {"sha256": digest(binary)})
                for command in [launcher.command(), launcher.command("100.80.1.1:25565", "Player")]:
                    self.assertEqual(command[0], str(binary))
                    self.assertEqual(command[command.index("--game-dir") + 1], str(launcher.game))
                self.assertEqual(launcher.command(clean=True)[0], str(install.binary("horizon-client")))

    def test_download_matches_reviewed_sources_and_can_be_reinstalled(self):
        name, data = package()
        download = Path(__file__).resolve().parents[1] / "downloads" / name
        self.assertEqual(download.read_bytes(), data)
        with TemporaryDirectory() as temp:
            launcher = Launcher(Path(temp))
            launcher.add_profile("existing")
            schematic = launcher.game / "schematics" / "existing.litematic"
            schematic.parent.mkdir(parents=True, exist_ok=True)
            schematic.write_bytes(b"owned fixture")
            launcher.install_mod(download)
            mod, = launcher.mods()
            launcher.set_enabled(mod, True)
            launcher.remove_mod(mod)
            backup, = (launcher.state / "removed").glob("*.hnmod")
            self.assertEqual(backup.read_bytes(), data)
            launcher.install_mod(download)
            current, = launcher.mods()
            self.assertFalse(launcher.enabled(current))
            self.assertEqual(schematic.read_bytes(), b"owned fixture")

    def test_build_preserves_an_unrelated_existing_file(self):
        with TemporaryDirectory() as temp:
            path = build(Path(temp))
            self.assertEqual(inspect_mod(path).version, "0.4.0")
            with self.assertRaises(FileExistsError):
                path.write_bytes(b"unrelated file")
                build(Path(temp))
            self.assertEqual(path.read_bytes(), b"unrelated file")
