"""Tests for bundled client selection without a native toolchain on the end user's PC."""
import gzip
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from herps_launcher import schematic_client
from herps_launcher.core import Launcher, Installation, digest
from tools.build_litematica_native import build


class BundledClientTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.support = self.root / "Herspers Minecraft"
        self.helper = self.root / "litematica" / "horizon-client.exe"
        self.helper.parent.mkdir()
        self.helper.write_bytes(b"fixture")
        payload = patch.object(schematic_client, "bundled", return_value=(self.helper, digest(self.helper)))
        payload.start()
        self.addCleanup(payload.stop)
        self.launcher = Launcher(self.support)
        self.install = Installation(self.root, self.root / "bin", self.root, {})
        installation = patch.object(Launcher, "installation", return_value=self.install)
        installation.start()
        self.addCleanup(installation.stop)

    def test_switch_keeps_game_profile_server_and_clean_client(self):
        self.launcher.config.update(installation="Felled", native_source="different engine",
                                    performance_server={"world": "existing world", "port": 25565})
        self.launcher.save()
        before = dict(self.launcher.config)
        self.launcher.set_schematic_enabled(True)
        stock = str(self.install.binary("horizon-client"))
        for args in ((), ("100.80.12.34:25565", "Player06702")):
            cmd = self.launcher.command(*args)
            self.assertEqual(cmd[0], str(self.helper))
            self.assertEqual(cmd[cmd.index("--game-dir") + 1], str(self.support / "game"))
            if args:
                self.assertEqual(cmd[-4:], ["--server", args[0], "--name", args[1]])
        self.assertEqual(self.launcher.command(clean=True)[0], stock)
        self.launcher.set_schematic_enabled(False)
        reopened = Launcher(self.support)
        self.assertEqual(reopened.command()[0], stock)
        self.assertEqual({k: reopened.config[k] for k in before}, before)
        reopened.add_profile("another")
        self.assertEqual(reopened.command()[0], stock)
        self.assertFalse((self.support / "servers").exists())
        self.assertFalse((self.launcher.state / "native").exists())

    def test_wrong_or_missing_binary_never_runs(self):
        self.launcher.set_schematic_enabled(True)
        self.helper.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.launcher.command()
        self.helper.unlink()
        with self.assertRaisesRegex(ValueError, "Missing Litematica"):
            self.launcher.command()
        self.launcher.set_schematic_enabled(False)
        self.assertEqual(self.launcher.command()[0], str(self.install.binary("horizon-client")))

    def test_active_native_mod_cannot_be_silently_replaced(self):
        self.launcher.install_mod(build(self.root))
        mod, = self.launcher.mods()
        self.launcher.set_enabled(mod, True)
        self.assertFalse(self.launcher.schematic_enabled([mod]))
        with self.assertRaisesRegex(ValueError, "native mods"):
            self.launcher.set_schematic_enabled(True)
        with patch("herps_launcher.core.target", return_value="x86_64-pc-windows-msvc"):
            with self.assertRaisesRegex(ValueError, "need rebuilding"):
                self.launcher.command()
        self.assertTrue(self.launcher.enabled(mod))

    def test_import_is_profile_local_and_never_overwrites(self):
        source = self.root / "My project.litematic"
        original = gzip.compress(b"fixture")
        source.write_bytes(original)
        self.launcher.add_profile("creative")
        dest = schematic_client.import_file(self.launcher.game, source)
        self.assertEqual(dest, self.launcher.game / "schematics" / source.name)
        self.assertEqual(schematic_client.import_file(self.launcher.game, source), dest)
        source.write_bytes(gzip.compress(b"another"))
        with self.assertRaisesRegex(ValueError, "different schematic"):
            schematic_client.import_file(self.launcher.game, source)
        source.write_bytes(b"invalid")
        with self.assertRaisesRegex(ValueError, "gzip"):
            schematic_client.import_file(self.launcher.game, source)
        self.assertEqual(dest.read_bytes(), original)
        self.assertFalse((self.support / "game").exists())
