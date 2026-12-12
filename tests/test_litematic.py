"""Small generated schematics exercise the reader and the Java Mods entry point."""
import gzip
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from herps_launcher.core import Launcher
from herps_launcher.javamods.library import JavaModLibrary
from herps_launcher import litematica_addon as addon
from tools.build_litematica import build
from content.litematica.reader import load_schematic

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    from herps_launcher.app import Window
except ImportError:
    QApplication = None


def string(value):
    data = value.encode()
    return struct.pack(">H", len(data)) + data


def integer(name, value):
    return b"\x03" + string(name) + struct.pack(">i", value)


def compound(name, data):
    return b"\x0a" + string(name) + data + b"\0"


def vector(name, xyz):
    return compound(name, b"".join(integer(k, v) for k, v in zip("xyz", xyz)))


def schematic(size=(-4, -2, 3), last=4, words=2):
    names = ["air", "stone", "cave_air", "oak_log", "oak_log"]
    palette = b"\x09" + string("BlockStatePalette") + struct.pack(">Bi", 10, len(names))
    for i, name in enumerate(names):
        palette += b"\x08" + string("Name") + string("minecraft:" + name)
        if i >= 3:
            palette += compound("Properties", b"\x08" + string("axis") + string("x" if i == 3 else "z"))
        palette += b"\0"
    # The last log starts at bit 63. Store the low word first.
    packed = 1 | (2 << 3) | (3 << 6) | (last << 63)
    states = b"\x0c" + string("BlockStates") + struct.pack(">i", words)
    states += struct.pack(">QQ", packed % (1 << 64), packed >> 64)[:words * 8]
    region = vector("Size", size) + palette + states
    regions = compound("West", vector("Position", (2, 0, -4)) + region)
    regions += compound("East", vector("Position", (6, 0, -4)) + region)
    return gzip.compress(compound("", integer("Version", 6) + integer("MinecraftDataVersion", 2975)
                                  + compound("Regions", regions)))


class LitematicTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "two regions.litematic"
        self.path.write_bytes(schematic())
        self.extension = build(self.path.parent)

    def test_extension_is_optional_pinned_and_rechecked(self):
        launcher = Launcher(self.path.parent / "support")
        library = JavaModLibrary(launcher)
        with self.assertRaises(ValueError):
            addon.load(library)
        addon.install(library, self.extension)
        path = launcher.state / addon.NAME
        original = path.read_bytes()
        self.extension.write_bytes(b"raise AssertionError()")
        with self.assertRaisesRegex(ValueError, "damaged"):
            addon.install(library, self.extension)
        self.assertEqual(path.read_bytes(), original)
        path.write_bytes(original + b" ")
        with self.assertRaisesRegex(ValueError, "damaged"):
            addon.load(library)

    def test_signed_extents_contiguous_bits_and_grouped_states(self):
        west, east = load_schematic(self.path).regions
        self.assertEqual(west.minimum, (-1, -1, -4))
        self.assertEqual(east.minimum, (3, -1, -4))
        self.assertEqual(west.size, (4, 2, 3))
        self.assertEqual(west.counts, {"minecraft:stone": 1, "minecraft:oak_log": 2})
        self.assertEqual(str(west.palette[west.layer(1)[9]]), "minecraft:oak_log[axis=z]")
        self.assertEqual(str(west.palette[west.layer(0)[2]]), "minecraft:oak_log[axis=x]")

    def test_malformed_or_excessive_data_is_rejected(self):
        for data in (b"invalid", schematic()[:-4], schematic(size=(0, 1, 1)),
                     schematic(size=(4000, 4000, 4000)), schematic(last=5), schematic(words=1)):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                self.path.write_bytes(data)
                load_schematic(self.path)

    @unittest.skipIf(QApplication is None, "Requires launcher Qt dependencies")
    def test_failed_stage_preserves_previous_plan_and_refuses_links(self):
        launcher = Launcher(self.path.parent / "support")
        library = JavaModLibrary(launcher)
        addon.install(library, self.extension)
        region = load_schematic(self.path).regions[0]
        library.stage_schematic(region, (0, 50, 0), 0)
        path = launcher.game / "herps-litematic.json"
        original = path.read_bytes()
        with self.assertRaises(ValueError):
            library.stage_schematic(region, (0, 50, 0), 2)
        self.assertEqual(path.read_bytes(), original)
        launcher.add_profile("linked")
        launcher.game.parent.mkdir(parents=True, exist_ok=True)
        try:
            launcher.game.symlink_to(path.parent, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaises(ValueError):
            library.stage_schematic(region, (0, 75, 0), 1)
        self.assertEqual(path.read_bytes(), original)

    @unittest.skipIf(QApplication is None, "Requires launcher Qt dependencies")
    def test_open_from_java_mods_and_inspect_placement(self):
        app = QApplication.instance() or QApplication([])
        window = Window(Launcher(self.path.parent / "support"))
        self.addCleanup(window.close)
        window.navigate(2)
        page = window.java_mods
        app.processEvents()
        self.assertIn("Install Litematica", page.schematic_button.text())
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(str(self.extension), "")):
            page.schematic_button.click()
        self.assertIn("Open Litematica", page.schematic_button.text())
        SchematicDialog = addon.load(page.library).SchematicDialog
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(str(self.path), "")):
            page.schematic_button.click()
        self.assertTrue(window.worker.wait(5000))
        app.processEvents()
        view = window.findChild(SchematicDialog)
        self.assertIsNotNone(view, page.status.text())
        self.addCleanup(view.close)
        self.assertEqual(view.layer_total, 2)
        view.slider.setValue(2)
        self.assertEqual(view.layer_total, 1)
        view.origin[1].setValue(64)

        def hover(x, z):
            point = QPointF((x + 0.5) * view.map.zoom, (z + 0.5) * view.map.zoom)
            app.sendEvent(view.map, QMouseEvent(QEvent.Type.MouseMove, point, view.map.mapToGlobal(point),
                                                Qt.NoButton, Qt.NoButton, Qt.NoModifier))

        hover(1, 2)
        self.assertIn("X 0   Y 64   Z -2", view.position.text())
        self.assertIn("minecraft:oak_log[axis=z]", view.position.text())
        view.stage.click()
        path = window.launcher.game / "herps-litematic.json"
        plan = json.loads(path.read_text())
        self.assertEqual(plan["minimum"], [-1, 63, -4])
        self.assertEqual(plan["size"], [4, 2, 3])
        self.assertEqual(plan["layer"], 1)
        self.assertEqual(plan["palette"][plan["indices"][21]]["properties"], {"axis": "z"})
        view.regions.setCurrentIndex(1)
        self.assertEqual(view.layer.value(), 1)
        hover(0, 0)
        self.assertIn("X 3   Y 63   Z -4", view.position.text())
        self.assertFalse(page.test_button.isEnabled())
        self.assertFalse(page.library.root.exists())
        window.launcher.add_profile("separate")
        with self.assertRaisesRegex(ValueError, "Switch back"):
            view.stage_placement()
        self.assertFalse((window.launcher.game / path.name).exists())
