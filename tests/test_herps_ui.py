"""Exercise real Qt widgets offscreen when the optional UI dependencies exist."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLabel, QPushButton
    from herps_launcher.app import Window, STYLE
except ImportError:
    QApplication = None

from herps_launcher.core import Launcher


@unittest.skipIf(QApplication is None, "Install herps_launcher/requirements.txt for desktop integration tests")
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.launcher = Launcher(Path(self.temporary.name))
        self.window = Window(self.launcher)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        if self.window.worker:
            self.window.worker.wait(10000)
            self.app.processEvents()
        if self.launcher.child:
            self.launcher.child.wait(timeout=10)
            self.launcher.poll()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.temporary.cleanup()

    def test_schematic_home_switch_and_file_picker(self):
        import gzip
        source = Path(self.temporary.name) / "Example project.litematic"
        source.write_bytes(gzip.compress(b"owned fixture"))
        self.launcher.schematic_payload = (Path("preview.exe"), "unused")
        window = Window(self.launcher)
        try:
            window.resize(878, 520)
            window.show()
            self.app.processEvents()
            self.assertFalse(window.schematic_toggle.isChecked())
            window.schematic_toggle.click()
            self.assertTrue(window.schematic_toggle.isChecked())
            window.schematic_toggle.click()
            self.assertFalse(self.launcher.schematic_enabled([]))
            window.schematic_toggle.click()
            self.assertTrue(self.launcher.schematic_enabled([]))
            with patch("herps_launcher.app.QFileDialog.getOpenFileName", return_value=(str(source), "")):
                window.import_schematic()
            self.assertEqual((self.launcher.game / "schematics" / source.name).read_bytes(), source.read_bytes())
        finally:
            window.close()
            window.deleteLater()

    def test_settings_keep_full_height_when_window_shrinks(self):
        self.window.navigate(6)
        page = self.window.pages.currentWidget()
        for width, height in [(1120, 689), (878, 520), (700, 440), (1360, 960)]:
            self.window.resize(width, height)
            self.app.processEvents()
            for field in (self.window.installation_path, self.window.source, self.window.width,
                          self.window.height, self.window.distance, self.window.backend):
                self.assertGreaterEqual(field.height(), field.fontMetrics().height() + 10)
            if height <= 520:
                self.assertGreater(page.verticalScrollBar().maximum(), 0)
            page.ensureWidgetVisible(self.window.backend)
            self.app.processEvents()
            self.assertTrue(self.window.backend.visibleRegion().boundingRect().height() > 0)

    def test_windows_host_actions_are_separate_and_visible(self):
        with patch("herps_launcher.app.platform.system", return_value="Windows"), \
             patch.object(Window, "host") as regular, \
             patch.object(Window, "host_performance_server") as performance:
            window = Window(self.launcher)
            try:
                window.resize(878, 520)
                window.show()
                window.navigate(5)
                QTest.qWait(100)  # Allow Qt to deliver deferred layout and scrollbar changes.
                page = window.pages.currentWidget()
                buttons = {b.text(): b for b in page.findChildren(QPushButton)}
                for text in ("Host regular server", "Host performance server"):
                    button = buttons[text]
                    self.assertEqual(button.visibleRegion().boundingRect().size(), button.size(),
                                     (text, page.viewport().size(), page.widget().size(),
                                      [(type(c).__name__, c.minimumSizeHint().width())
                                       for c in page.widget().children() if hasattr(c, "minimumSizeHint")]))
                    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
                regular.assert_called_once_with()
                performance.assert_called_once_with()
            finally:
                window.close()
                window.deleteLater()

    def test_private_name_can_be_saved_before_play_and_used_to_join(self):
        QTest.mouseClick(self.window.nav[5], Qt.MouseButton.LeftButton)
        page = self.window.pages.currentWidget()
        self.assertIn("In-Game Player Name", [label.text() for label in page.findChildren(QLabel)])
        buttons = {button.text(): button for button in page.findChildren(QPushButton)}
        self.window.player_name.setText("CJ_Corto")
        QTest.mouseClick(buttons["Save player name"], Qt.MouseButton.LeftButton)
        self.assertEqual(Launcher(self.launcher.support).config["player_name"], "CJ_Corto")
        self.window.address.setText("100.80.1.1:25565")
        with patch.object(self.window, "play_game") as play:
            QTest.mouseClick(buttons["JOIN →"], Qt.MouseButton.LeftButton)
            play.assert_called_once_with(server="100.80.1.1:25565", name="CJ_Corto")

    def test_all_seven_sidebar_buttons_navigate_actual_pages(self):
        self.assertEqual([button.text() for button in self.window.nav],
                         ["Home", "Mods", "Java Mods", "Modpacks", "Shaders", "Multiplayer", "Settings"])
        self.assertEqual(self.window.pages.count(), 7)
        for i, button in enumerate(self.window.nav):
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            self.app.processEvents()
            self.assertEqual(self.window.pages.currentIndex(), i)
            self.assertTrue(button.isChecked())

    def test_profile_selection_changes_game_directory_and_persists(self):
        original = self.launcher.game
        self.launcher.add_profile("creative")
        self.window.profile.addItem("creative")
        self.window.profile.setCurrentText("creative")
        self.app.processEvents()
        self.assertNotEqual(self.launcher.game, original)
        self.assertEqual(Launcher(self.launcher.support).config["profile"], "creative")
        self.assertIn("creative", self.window.summary.text())

    def test_tailscale_result_is_visible_on_home_and_multiplayer(self):
        self.window.tail_result({"connected": True, "message": "Running", "ips": ["100.80.12.34"]})
        self.assertIn("100.80.12.34", self.window.home_tail.text())
        self.assertIn("CONNECTED", self.window.tail_status.text())

    def test_favorite_server_is_saved_and_selected_through_widgets(self):
        self.window.address.setText("100.80.12.34:25565")
        self.window.save_server()
        self.window.address.clear()
        self.window.server_list.setCurrentRow(0)
        self.app.processEvents()
        self.assertEqual(self.window.address.text(), "100.80.12.34:25565")
        self.assertEqual(Launcher(self.launcher.support).config["servers"], ["100.80.12.34:25565"])

    def test_play_button_runs_worker_and_reenables_after_exit(self):
        # The owned process fixture is exercised in the core suite on POSIX.
        # Here the actual button/worker/timer lifecycle is the integration under test.
        completed = []
        def launched(server, name, clean):
            completed.append((server, name, clean))
        with patch.object(self.launcher, "launch", side_effect=launched):
            QTest.mouseClick(self.window.play, Qt.MouseButton.LeftButton)
            self.assertFalse(self.window.play.isEnabled())
            deadline = time.monotonic() + 5
            while self.window.worker and time.monotonic() < deadline:
                QTest.qWait(10)
                self.app.processEvents()
            self.assertIsNone(self.window.worker)
            self.assertEqual(completed, [("", "", False)])
            self.assertTrue(self.window.play.isEnabled())


if __name__ == "__main__":
    unittest.main()
