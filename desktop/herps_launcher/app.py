"""Qt desktop UI. Long operations run in workers; the window stays responsive."""
from __future__ import annotations

import json
from pathlib import Path
import platform
import shlex
import subprocess
import sys

from PySide6.QtCore import Qt, QThread, QTimer, Signal, QUrl, QLockFile
from PySide6.QtGui import QDesktopServices, QFont, QIcon
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
    QGridLayout, QTabWidget, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
    QPushButton, QScrollArea, QSizePolicy, QLayout, QSpinBox, QStackedWidget, QTextEdit, QVBoxLayout, QWidget)

from .core import Launcher, GAME, REVISION, build_native, pairs, read_json, tailscale, server_address
from .javamods.page import JavaModsPage
from .modpacks.page import ModpacksPage
from . import __version__, schematic_client, desktop, modded_host
from .core import Installation, archive

STYLE = """
QWidget { background: #0c1117; color: #dde7ee; font-family: 'Segoe UI', 'Helvetica Neue', sans-serif; font-size: 14px; }
QScrollArea { border: none; }
QScrollArea QScrollBar:vertical { background: #151e29; width: 12px; margin: 0; }
QScrollArea QScrollBar::handle:vertical { background: #53667a; min-height: 32px; border-radius: 5px; }
QScrollArea QScrollBar::handle:vertical:hover { background: #7994ac; }
QScrollArea QScrollBar::add-line:vertical, QScrollArea QScrollBar::sub-line:vertical { height: 0; }
QScrollArea QScrollBar::add-page:vertical, QScrollArea QScrollBar::sub-page:vertical { background: none; }
QLineEdit, QComboBox, QSpinBox { min-height: 21px; }
QMainWindow { background: #0c1117; }
QLabel#brand { color: #84f1b1; font-size: 19px; font-weight: 800; padding: 6px 0; }
QLabel#heading { font-size: 26px; font-weight: 700; padding-bottom: 6px; }
QLabel#muted { color: #9eafc1; }
QLabel#hero { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #132e28,stop:1 #172433); border: 1px solid #325b49; border-radius: 16px; padding: 18px 26px; font-size: 21px; font-weight: bold; }
QPushButton { background: #1a2634; border: 1px solid #354658; border-radius: 8px; padding: 9px 12px; text-align: left; }
QPushButton:hover { background: #304656; border-color: #7cbe99; }
QPushButton:disabled { color: #7b8895; background: #202731; }
QPushButton#play { background: #91edab; color: #10271b; font-size: 20px; font-weight: 800; padding: 16px; text-align: center; }
QPushButton#nav { border: none; background: transparent; padding: 10px 14px; }
QPushButton#nav:checked { background: #19362f; border: 1px solid #2c7155; color: #84f1b1; }
QLineEdit, QComboBox, QSpinBox, QListWidget, QTextEdit { background: #121a24; border: 1px solid #344252; border-radius: 7px; padding: 9px; selection-background-color: #31574a; }
QListWidget::item { padding: 12px; border-bottom: 1px solid #293544; }
QListWidget::item:selected { background: #2a4b3d; }
QCheckBox { padding: 8px; }
QCheckBox::indicator { border: 1px solid #6884a0; background: #121a24; border-radius: 4px; width: 14px; height: 14px; }
QCheckBox::indicator:checked { background: #84f1b1; border: 2px solid #2c7155; }
QWidget#rail { background: #101820; border-radius: 14px; border: 1px solid #233141; }
QWidget#rail QLabel { background: transparent; }
QLabel#chip { border-radius: 8px; background: #172737; border: 1px solid #31506b; padding: 7px; color: #beddf9; }
QLabel#good { border-radius: 8px; background: #16382a; border: 1px solid #2c7155; padding: 7px; color: #94f6ba; }
QPushButton#stop { background: #351c21; color: #ffb5b5; border-color: #65363b; }
QPushButton#stop:disabled { color: #a6878b; }
QTabWidget::pane { border: 1px solid #233141; padding: 6px; background: #101820; }
QTabBar::tab { background: #15202c; padding: 7px 12px; border-top-left-radius: 7px; border-top-right-radius: 7px; margin-right: 4px; }
QTabBar::tab:selected { background: #1e2d3c; color: #84f1b1; }
QPushButton:focus, QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border: 1px solid #56b894; }
QStatusBar { color: #a4b7c8; background: #18202a; }
"""


class Worker(QThread):
    done = Signal(object)
    failed = Signal(str)
    line = Signal(str)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            self.done.emit(self.function(self.line.emit))
        except Exception as error:
            self.failed.emit(str(error))


# Keep this stable across updates and in sync with both shortcuts in herps4.iss.
WINDOWS_APP_ID = "Herspers.HerpsLauncher.4"


def launcher_icon():
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    if sys.platform == "win32":
        icon = QIcon(str(root / "herps.ico"))
        if not icon.isNull():
            return icon
    assets = root if hasattr(sys, "_MEIPASS") else root / "packaging/icons"
    return QIcon(str(assets / "herps.png"))


class Window(QMainWindow):
    def __init__(self, launcher=None):
        super().__init__()
        self.launcher = launcher or Launcher()
        self.worker = None
        self.mod_entries = []
        self.server_entries = []
        self.setWindowTitle(f"Herps Launcher · {__version__} · Dual Host" if platform.system() == "Windows" else f"Herps Launcher · {__version__}")
        self.setWindowIcon(launcher_icon())
        self.resize(1280, 750)
        self.setMinimumSize(700, 440)
        shell = QWidget()
        layout = QHBoxLayout(shell)
        layout.setContentsMargins(12, 8, 14, 8)
        layout.setSpacing(14)
        sidebar = QVBoxLayout()
        brand = QLabel("HERPS\nLAUNCHER")
        brand.setObjectName("brand")
        brand_row = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(self.windowIcon().pixmap(42, 42))
        brand_row.addWidget(logo)
        brand_row.addWidget(brand, 1)
        sidebar.addLayout(brand_row)
        edition = QLabel(f"JAVA {GAME}   ·   v{__version__}")
        edition.setObjectName("muted")
        sidebar.addWidget(edition)
        self.pages = QStackedWidget()
        self.nav = []
        for index, name in enumerate(("Home", "Mods", "Java Mods", "Modpacks", "Shaders", "Multiplayer", "Settings", "Live Diagnostics")):
            button = QPushButton(name)
            button.setObjectName("nav")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self.navigate(i))
            sidebar.addWidget(button)
            self.nav.append(button)
        sidebar.addStretch()
        badge = QLabel(f"Standalone engine\nHorizon 0.7.6\n\n{platform.system()} · {platform.machine()}")
        badge.setObjectName("muted")
        sidebar.addWidget(badge)
        side = QWidget()
        side.setObjectName("rail")
        side.setLayout(sidebar)
        rail = self.scroll_area(side)
        rail.setFixedWidth(210)
        layout.addWidget(rail)
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(shell)
        self.home_page()
        self.mods_page()
        self.java_mods = JavaModsPage(self)
        self.pages.addWidget(self.java_mods)
        self.modpacks = ModpacksPage(self)
        self.pages.addWidget(self.modpacks)
        self.shaders_page()
        self.multiplayer_page()
        self.settings_page()
        from .diagnostics_page import Dashboard
        self.diagnostics = Dashboard(self)
        self.navigate(0)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(800)
        self.refresh()
        self.statusBar().showMessage(f"Ready · profile {self.launcher.config['profile']}" if self.launcher.config.get("installation")
                                     else "Select a game installation in Settings to get started.")

    @staticmethod
    def scroll_area(content):
        area = QScrollArea()
        area.setWidgetResizable(True)
        content.layout().setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        area.setWidget(content)
        return area

    def page(self, title, description):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName("heading")
        box.addWidget(heading)
        label = QLabel(description)
        label.setWordWrap(True)
        label.setObjectName("muted")
        box.addWidget(label)
        self.pages.addWidget(self.scroll_area(page))
        return box

    def button(self, layout, label, function):
        button = QPushButton(label)
        button.clicked.connect(lambda: self.guard(function))
        layout.addWidget(button)
        return button

    def guard(self, function):
        try:
            function()
        except Exception as error:
            QMessageBox.warning(self, "Herps Launcher", str(error))

    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        for i, button in enumerate(self.nav):
            button.setChecked(i == index)
        if hasattr(self, "java_mods") and self.pages.currentWidget() is self.java_mods:
            self.java_mods.refresh_profile()
        if hasattr(self, "modpacks") and self.pages.currentWidget() is self.modpacks:
            self.modpacks.refresh_profile()
        if hasattr(self, "performance_info"):
            self.update_performance_info()

    def busy(self):
        return self.worker is not None or self.launcher.child is not None

    def require_idle(self):
        if self.busy():
            raise ValueError("Wait for the current operation or game to finish before changing the profile")

    def start_work(self, function, done=None, failed=None, progress=None):
        self.require_idle()
        self.worker = Worker(function, self)
        self.worker.line.connect(progress or self.build_log.append)
        self.worker.failed.connect(failed or (lambda message: QMessageBox.warning(self, "Operation failed", message)))
        self.worker.done.connect(lambda result: self.guard(lambda: done(result)) if done else None)
        self.worker.finished.connect(self.work_finished)
        self.worker.start()
        self.play.setEnabled(False)
        self.java_mods.busy_changed()
        self.modpacks.busy_changed()

    def work_finished(self):
        worker, self.worker = self.worker, None
        worker.deleteLater()
        self.refresh()

    def setup_game(self):
        from . import onboarding as guide
        self.require_idle()
        self.statusBar().showMessage("Checking Minecraft 26.3 files…")
        self.start_work(lambda emit: guide.check(self.launcher), self.setup_result,
                        lambda msg: QMessageBox.warning(self, "Game folder unavailable",msg+"\nUse Settings to select the bundled game."))

    def setup_result(self, result):
        from . import onboarding as guide
        import os
        if result[1]:
            self.statusBar().showMessage("Game files verified. Choose Play or set up the four mods.")
            return
        mc=Path(os.getenv("APPDATA",str(Path.home())))/".minecraft"
        if sys.platform == "darwin":
            mc = Path.home() / "Library/Application Support/minecraft"
        if not (mc/"versions/26.3/26.3.jar").is_file():
            QMessageBox.information(self,"Locate Minecraft Java 26.3",
                "Launch Minecraft Java Edition 26.3 once through the official launcher, then select your Minecraft folder. It should contain versions, libraries and assets.")
            folder=QFileDialog.getExistingDirectory(self,"Choose your Minecraft folder",str(mc))
            if not folder:
                return
            mc=Path(folder)
            if not (mc/"versions/26.3/26.3.jar").is_file():
                raise ValueError("No versions/26.3/26.3.jar here. Run Java Edition 26.3 once and retry Game setup.")
        java=guide.java_home()
        if not java:
            box=QMessageBox(self)
            box.setWindowTitle("Java development kit 25 required")
            box.setText("Choose your JDK 25 folder, or download the JDK for this computer from Eclipse Adoptium and run Game setup again after installation.")
            choose=box.addButton("Choose folder",QMessageBox.AcceptRole)
            download=box.addButton("Get JDK 25",QMessageBox.ActionRole)
            box.addButton(QMessageBox.Cancel)
            box.exec()
            if box.clickedButton() is download:
                system = "mac" if sys.platform == "darwin" else "windows"
                arch = "aarch64" if platform.machine() == "arm64" else "x64"
                QDesktopServices.openUrl(QUrl(f"https://adoptium.net/temurin/releases/?version=25&os={system}&arch={arch}&package=jdk"))
                return
            if box.clickedButton() is not choose: return
            folder=QFileDialog.getExistingDirectory(self,"Select JDK 25, above the bin folder")
            if not folder: return
            java=Path(folder)
            if (java / "Contents/Home").is_dir():
                java = java / "Contents/Home"
            if not (java / guide.JAVAC).is_file():
                raise ValueError(f"Choose a JDK folder containing {guide.JAVAC}.")
        box=QMessageBox(self)
        box.setWindowTitle("Prepare game files")
        box.setText("Herps needs the official 26.3 server JAR to prepare resources from your copy of Minecraft. No server will start. Herps verifies the JAR before use.\n\n"+str(mc))
        download=box.addButton("Download from Mojang",QMessageBox.AcceptRole)
        local=box.addButton("Choose server.jar",QMessageBox.ActionRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        jar=None
        if box.clickedButton() is local:
            jar,_=QFileDialog.getOpenFileName(self,"Official 26.3 server JAR","","Java archive (*.jar)")
            if not jar: return
        elif box.clickedButton() is not download:
            return
        self.start_work(lambda emit: guide.prepare_game(self.launcher,mc,java,jar,emit),
                        lambda _: self.statusBar().showMessage("Minecraft 26.3 is ready. Choose Play."),
                        progress=self.statusBar().showMessage)

    def four_mod_setup(self):
        from . import onboarding as guide
        self.require_idle()
        name=guide.next_profile(self.launcher)
        box=QMessageBox(self)
        box.setWindowTitle("Set up four mods")
        box.setTextFormat(Qt.PlainText)
        box.setText(f"Create a separate profile named {name} and switch to it? Your existing worlds stay in their profiles.\n\n"
                    "Choose one folder containing these three original JARs.\n"
                    "• AdventureZ 1.6.2 for 26.3\n• Stalwart Dungeons 1.2.8 for 1.20.1\n• Cataclysm 3.33 for 1.21.1\n\n"
                    "Herps converts local data and enables its bundled armor engine and Vantage HUD. The HUD reads game and input data, draws panels, uses chat and stores preferences.\n\n"
                    "These are partial conversions. Start a new world. Litematica stays separate.")
        box.setStandardButtons(QMessageBox.Ok|QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel)
        if box.exec()!=QMessageBox.Ok: return
        folder=QFileDialog.getExistingDirectory(self,"Choose the folder containing all three JARs",str(Path.home()/"Downloads"))
        if not folder: return
        dest=self.launcher.state/"packs4"/name
        self.statusBar().showMessage("Checking the three original JARs…")
        def finish(_):
            guide.activate(self.launcher,name,dest)
            self.profile.blockSignals(True)
            self.profile.addItem(name)
            self.profile.setCurrentText(name)
            self.profile.blockSignals(False)
            self.navigate(0)
            self.statusBar().showMessage(f"{name} is ready. Choose Play, create a new world and press V for the HUD.")
        self.start_work(lambda emit: guide.convert(self.launcher,Path(folder),dest,emit), finish,
                        progress=self.statusBar().showMessage)

    def home_page(self):
        box = self.page("Your standalone world awaits", "Choose a profile, check your setup and launch Minecraft Java Edition.")
        self.hero = QLabel("Herps 4.0   ·   Minecraft Java Edition 26.3")
        self.hero.setObjectName("hero")
        self.hero.setWordWrap(True)
        box.addWidget(self.hero)
        row=QHBoxLayout()
        self.button(row,"Game setup",self.setup_game)
        self.button(row,"Set up four mods…",self.four_mod_setup)
        box.addLayout(row)
        row = QHBoxLayout()
        self.profile_label = QLabel("PROFILE")
        row.addWidget(self.profile_label)
        self.profile = QComboBox()
        self.profile.addItems(self.launcher.config["profiles"])
        self.profile.setCurrentText(self.launcher.config["profile"])
        self.profile.currentTextChanged.connect(lambda value: self.guard(lambda: self.change_profile(value)))
        row.addWidget(self.profile, 1)
        self.button(row, "+ New profile", self.new_profile)
        self.button(row, "Clone…", self.clone_profile)
        self.remove_profile_button = self.button(row, "Remove", self.remove_profile)
        box.addLayout(row)
        if self.launcher.schematic_payload:
            self.schematic_toggle = QCheckBox("Litematica · Press M in game")
            self.schematic_toggle.clicked.connect(self.toggle_schematic)
            row = QHBoxLayout()
            self.schematic_row = row
            row.addWidget(self.schematic_toggle)
            self.button(row, "Import .litematic…", self.import_schematic)
            self.button(row, "Open schematics", lambda: self.open_path(self.launcher.game / "schematics"))
            box.addLayout(row)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        box.addWidget(self.summary)
        row = QHBoxLayout()
        self.runtime, self.native, self.home_tail = QLabel(), QLabel(), QLabel("Tailscale · not checked")
        for chip in (self.runtime, self.native, self.home_tail):
            chip.setWordWrap(True)
            chip.setObjectName("chip")
            row.addWidget(chip, 1)
        box.addLayout(row)
        row = QHBoxLayout()
        self.play = self.button(row, "PLAY  →", self.play_game)
        self.play.setObjectName("play")
        self.button(row, "Clean startup\n(no mods / shaders)", lambda: self.play_game(clean=True))
        self.stop = self.button(row, "Stop game", self.stop_game)
        self.stop.setObjectName("stop")
        self.stop.setVisible(platform.system() == "Windows")
        for i in range(3):
            row.setStretch(i, 1)
        box.addLayout(row)
        self.run_tabs = QTabWidget()
        self.run_tabs.setMinimumHeight(120)
        self.run_tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.activity = QListWidget()
        self.live_log = QTextEdit()
        self.live_log.setReadOnly(True)
        self.live_log.setPlaceholderText("Start a game to see its log.")
        self.run_tabs.addTab(self.activity, "Recent Activity")
        self.run_tabs.addTab(self.live_log, "Live Game Log")
        box.addWidget(self.run_tabs, 1)
        row = QHBoxLayout()
        self.button(row, "Open selected log", self.open_run)
        self.button(row, "Open logs folder", lambda: self.open_path(self.launcher.state / "logs"))
        box.addLayout(row)

    def open_run(self):
        item = self.activity.currentItem()
        if not item:
            raise ValueError("Select a run first")
        path = Path(item.data(Qt.ItemDataRole.UserRole)).resolve()
        if path.parent != (self.launcher.state / "logs").resolve() or path.suffix != ".log" or not path.is_file():
            raise ValueError("Run log unavailable")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def stop_game(self):
        child = self.launcher.child
        if child and child.poll() is None:
            from .desktop import request_close
            request_close(child.pid)
            self.statusBar().showMessage("Close requested. Check the game window for a save prompt.")

    def clone_profile(self):
        self.require_idle()
        name, ok = QInputDialog.getText(self, "Clone settings", "New profile ID (graphics settings only, empty saves and mods)")
        if ok:
            self.launcher.clone_settings(name)
            self.profile.addItem(name)
            self.profile.setCurrentText(name)

    def remove_profile(self):
        self.require_idle()
        name = self.launcher.config["profile"]
        if name == "default":
            return
        if QMessageBox.question(self, "Remove profile", f"Remove {name} from the list? Files and saves will stay on disk.",
                                defaultButton=QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.launcher.config["profiles"].remove(name)
            self.profile.setCurrentText("default")
            self.profile.removeItem(self.profile.findText(name))

    def toggle_schematic(self, enabled):
        def update():
            self.require_idle()
            self.launcher.set_schematic_enabled(enabled)
        self.guard(update)
        self.refresh()

    def import_schematic(self):
        self.require_idle()
        path, _ = QFileDialog.getOpenFileName(self, "Import a schematic", "", "Litematica (*.litematic)")
        if path:
            saved = schematic_client.import_file(self.launcher.game, Path(path))
            self.statusBar().showMessage(f"Saved {saved.name}. With Litematica on, press M in game and choose Load schematic.")

    def change_profile(self, value):
        if self.busy():
            self.profile.blockSignals(True)
            self.profile.setCurrentText(self.launcher.config["profile"])
            self.profile.blockSignals(False)
            raise ValueError("Profile changes are locked while the game or a build is running")
        self.statusBar().showMessage(f"Ready · profile {value}")
        self.launcher.config["profile"] = value
        self.launcher.save()
        self.refresh()

    def new_profile(self):
        self.require_idle()
        name, ok = QInputDialog.getText(self, "New profile", "Profile id (lowercase letters, numbers, underscores):")
        if ok:
            self.launcher.add_profile(name)
            self.profile.addItem(name)
            self.profile.setCurrentText(name)

    def play_game(self, clean=False, server="", name=""):
        self.live_log.clear()
        def failure(msg):
            if "Game resource validation failed" in msg:
                QMessageBox.information(self,"Game setup needed","Use Game setup on Home to prepare your Minecraft 26.3 files.")
            else:
                QMessageBox.warning(self,"Could not start game",msg)
        self.start_work(lambda progress: self.launcher.launch(server, name, clean),failed=failure)
        self.statusBar().showMessage("Checking resources and starting the game…")

    def mods_page(self):
        box = self.page("Mods & Native .hnmod Builder", "Review source and hooks before trusting native code. Native builds run with your account permissions.")
        row = QHBoxLayout()
        self.native_status = QLabel()
        self.native_status.setObjectName("good")
        self.mod_status_row = row
        row.addWidget(self.native_status, 1)
        self.rust_status = QLabel("Rust toolchain · not checked")
        self.rust_status.setObjectName("chip")
        row.addWidget(self.rust_status, 1)
        self.button(row, "Check Rust", self.check_rust)
        box.addLayout(row)
        panes = self.mod_panes = QHBoxLayout()
        left = QVBoxLayout()
        self.mod_list = QListWidget()
        self.mod_list.setMinimumHeight(140)
        self.mod_list.currentRowChanged.connect(self.mod_details)
        left.addWidget(self.mod_list, 1)
        row = QHBoxLayout()
        self.button(row, "Import mod…", self.import_mod)
        self.button(row, "Enable / disable", self.toggle_mod)
        self.button(row, "Remove to backup", self.remove_mod)
        self.button(row, "Restore…", self.restore_mod)
        left.addLayout(row)
        row = QHBoxLayout()
        self.button(row, "Rebuild native mods…", self.rebuild)
        self.button(row, "Roll back native", self.rollback)
        left.addLayout(row)
        self.button(left, "Set up four mods…", self.four_mod_setup)
        self.button(left, "Install locked packages…", self.install_ports)
        row = QHBoxLayout()
        self.button(row, "Select preview engine…", self.select_preview_engine)
        self.button(row, "Roll back preview", self.rollback_preview)
        left.addLayout(row)
        self.port_button = self.button(left, "Pin port lock…", self.manage_port_lock)
        panes.addLayout(left, 1)
        self.review = QTabWidget()
        self.review.setMinimumHeight(210)
        self.mod_detail = QTextEdit()
        self.source_review = QTextEdit()
        self.build_log = QTextEdit()
        self.build_log.document().setMaximumBlockCount(2000)
        self.mod_detail.setPlaceholderText("Select a mod to inspect its metadata and hooks.")
        self.build_log.setPlaceholderText("Native compilation logs appear here.")
        for widget, title in ((self.mod_detail, "Overview / Hooks"), (self.source_review, "Source Review"),
                              (self.build_log, "Build Log")):
            widget.setReadOnly(True)
            self.review.addTab(widget, title)
        panes.addWidget(self.review, 1)
        box.addLayout(panes, 1)

    def select_preview_engine(self):
        from . import preview_runtime as runtime
        self.require_idle()
        path, _ = QFileDialog.getOpenFileName(self, "Choose trusted staged engine receipt", "", "Engine (runtime.json)")
        if not path:
            return
        folder = QFileDialog.getExistingDirectory(self, "Choose the matching private models directory")
        if not folder:
            return
        self.review_preview_engine(Path(path), Path(folder))

    def review_preview_engine(self, path, folder):
        from . import preview_runtime as runtime
        reviewed = runtime.snapshot(self.launcher, path, folder)
        answer = QMessageBox.warning(self, "Trust this preview executable?",
            "Native code runs with your permissions. Verify this SHA-256 against a trusted build before selecting it.\n"
            + reviewed["runtime"]["sha256"] + "\nProfile " + self.launcher.config["profile"],
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Yes:
            self.require_idle()
            runtime.select(self.launcher, Path(path), Path(folder), approved=reviewed)
            self.statusBar().showMessage("Preview selected for this profile. Clean startup stays separate.")

    def rollback_preview(self):
        from . import preview_runtime as runtime
        self.require_idle()
        if not (self.launcher.game / runtime.MARKER).is_file():
            raise ValueError("No preview selection in this profile")
        restored = runtime.rollback(self.launcher)
        self.statusBar().showMessage("Previous preview restored" if restored else
                                     "Preview suspended. Switch profiles or roll back again to restore.")

    def install_ports(self):
        from . import port_install
        self.require_idle()
        path, _ = QFileDialog.getOpenFileName(self, "Select a reviewed lock beside its packages",
                                              "", "Port lock (*.json)")
        if not path:
            return
        profile = self.launcher.config["profile"]
        lock, sources = port_install.plan(self.launcher, path)
        message = QMessageBox(self)
        message.setWindowTitle("Install and enable locked packages?")
        message.setTextFormat(Qt.TextFormat.PlainText)
        message.setText(f"Profile {profile} · {lock.get('profile_mode', 'client')} · Packages to enable · {len(sources)}\n"
                        "Only approve trusted local packages. "
                        "Preview entities require the matching staged engine.\n\n"
                        + port_install.summary(lock, sources))
        message.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        message.setDefaultButton(QMessageBox.StandardButton.Cancel)
        if message.exec() == QMessageBox.StandardButton.Yes:
            self.require_idle()
            if self.launcher.config["profile"] != profile:
                raise ValueError("Profile changed during review. Review the packages again.")
            ids = port_install.install(self.launcher, path, lock, consent=True)
            self.refresh()
            self.statusBar().showMessage(f"Installed, enabled and pinned {len(ids)} packages")
            from . import preview_runtime as runtime
            try:
                candidate = runtime.discover(self.launcher, path)
                if candidate:
                    self.review_preview_engine(*candidate)
            except (OSError, ValueError, KeyError) as error:
                QMessageBox.warning(self, "Packages installed, preview not selected", str(error))

    def manage_port_lock(self):
        self.require_idle()
        if self.launcher.port_lock_path.exists():
            answer = QMessageBox.question(self, "Unpin port lock?",
                "Stop verifying this profile’s packages on launch? The lock will be backed up. "
                "Mods and saves will stay in place.", QMessageBox.StandardButton.Yes |
                QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Yes:
                path = self.launcher.unpin_ports()
                self.refresh()
                self.statusBar().showMessage(f"Port lock backed up to {path}")
            return
        path, _ = QFileDialog.getOpenFileName(self, "Select reviewed port lock", "", "Port locks (*.json)")
        if path:
            self.start_work(lambda _: self.launcher.import_port_lock(path),
                            lambda ids: self.statusBar().showMessage(f"Port lock pinned · {len(ids)} client packages"))

    def selected_mod(self):
        i = self.mod_list.currentRow()
        if i < 0:
            raise ValueError("Select a mod first")
        return self.mod_entries[i]

    def mod_details(self, index):
        self.mod_detail.clear()
        self.source_review.clear()
        if not 0 <= index < len(self.mod_entries):
            return
        m = self.mod_entries[index]
        detail = f"{m.name} {m.version} · "
        if m.native:
            detail += f"Native code · {m.metadata['horizon'][:12]} · rebuilt per platform and architecture. Not sandboxed."
        else:
            detail += f"API {m.metadata['api']} · {m.metadata.get('side', 'client')} · capabilities: {', '.join(m.metadata.get('capabilities', [])) or 'none'}. "
            detail += "This upstream manifest format declares no dependency graph; game loading remains the compatibility check."
        self.mod_detail.setPlainText(detail + "\n\n" + json.dumps(m.metadata, indent=2))
        try:
            files = archive(m.path)
            text = []
            remaining = 512 * 1024
            for name, data in files.items():
                if name.endswith((".rs", ".toml", ".json")):
                    text.append(f"--- {name} ---\n" + data[:remaining].decode("utf-8", "replace"))
                    remaining -= len(data)
                    if remaining <= 0:
                        text.append("Preview limit reached. Review the full archive before enabling.")
                        break
            self.source_review.setPlainText("\n\n".join(text))
            if m.native:
                hooks = files[f"mixins/{m.id}/horizon-mixin.toml"]
                self.mod_detail.setPlainText(self.mod_detail.toPlainText() + "\n\nHooks and modules\n" +
                                             hooks[:65536].decode("utf-8", "replace"))
        except Exception as error:
            self.source_review.setPlainText(str(error))

    def import_mod(self):
        self.require_idle()
        path, _ = QFileDialog.getOpenFileName(self, "Import Horizon mod", filter="Horizon mods (*.hmod *.hnmod)")
        if path:
            self.launcher.install_mod(Path(path))
            self.refresh()
            self.statusBar().showMessage("Mod imported disabled. Select it and review its capabilities before enabling.")

    def restore_mod(self):
        self.require_idle()
        folder = self.launcher.state / "removed"
        if not folder.is_dir():
            raise ValueError("No removed mods in launcher backups")
        path, _ = QFileDialog.getOpenFileName(self, "Restore removed mod", str(folder),
                                             "Horizon backups (*.hmod *.hnmod)")
        if path:
            self.launcher.restore_mod(Path(path))
            self.refresh()
            self.statusBar().showMessage("Restored disabled. Review before enabling. Backup retained.")

    def toggle_mod(self):
        self.require_idle()
        mod = self.selected_mod()
        enabled = self.launcher.enabled(mod)
        if not enabled and mod.native and not self.trust_native():
            return
        self.launcher.set_enabled(mod, not enabled)
        self.refresh()

    def remove_mod(self):
        self.require_idle()
        self.launcher.remove_mod(self.selected_mod())
        self.refresh()

    def trust_native(self):
        return QMessageBox.warning(self, "Trust native code?", "Native mods can execute build scripts and game code with your full permissions. Review the source before continuing. Build only mods you trust. A Windows build cannot be reused on macOS.",
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes

    def rebuild(self):
        self.require_idle()
        source = self.source.text().strip()
        if not source:
            raise ValueError("Set the verified prepared engine source folder in Settings before rebuilding")
        if self.trust_native():
            self.review.setCurrentWidget(self.build_log)
            self.build_log.clear()
            self.start_work(lambda progress: build_native(self.launcher, Path(source), trusted=True, progress=progress),
                            lambda result: self.statusBar().showMessage("Native build completed. PLAY uses this profile's matching binary."))

    def rollback(self):
        self.require_idle()
        if self.launcher.schematic_payload:
            self.launcher.set_schematic_enabled(False)
        for mod in self.launcher.mods():
            if mod.native:
                self.launcher.set_enabled(mod, False)
        self.refresh()

    def shaders_page(self):
        box = self.page("Shaders", "Install a pack, select it, then launch the game. Selection is not proof of rendering compatibility: the game's loader compiles and validates each pack on your GPU.")
        backend = "Metal" if platform.system() == "Darwin" else "Vulkan / DirectX 12 / OpenGL, according to your GPU and settings"
        box.addWidget(QLabel("PLATFORM BACKEND · " + backend))
        self.shader_list = QListWidget()
        box.addWidget(self.shader_list, 1)
        row = QHBoxLayout()
        self.button(row, "Import pack…", self.import_shader)
        self.button(row, "Select pack", self.activate_shader)
        self.button(row, "Restore default shaders", self.disable_shader)
        box.addLayout(row)
        box.addWidget(QLabel("If a pack fails, Horizon falls back to its default renderer.\nUse Restore default shaders to clear the saved selection before relaunching."))
        self.button(box, "Open shader folder", lambda: self.open_path(self.launcher.game / "shaderpacks"))

    def import_shader(self):
        self.require_idle()
        path, _ = QFileDialog.getOpenFileName(self, "Import shader pack", filter="Shader packs (*.zip *.hshader)")
        if path:
            self.launcher.install_shader(Path(path))
            self.refresh()

    def activate_shader(self):
        self.require_idle()
        item = self.shader_list.currentItem()
        if not item:
            raise ValueError("Select a shader pack first")
        self.launcher.select_shader(item.data(Qt.ItemDataRole.UserRole))
        self.refresh()

    def disable_shader(self):
        self.require_idle()
        self.launcher.select_shader("")
        self.refresh()

    def multiplayer_page(self):
        box = self.page("Multiplayer", "Connect both PCs to Tailscale. Type stop in the host console to save and shut down.")
        self.button(box, "Host regular server", self.host)
        if platform.system() in ("Windows", "Darwin"):
            self.button(box, "Host performance server · Choose world…", self.host_performance_server)
            self.performance_info = QLabel()
            self.performance_info.setWordWrap(True)
            self.performance_info.setTextFormat(Qt.TextFormat.PlainText)
            self.update_performance_info()
            box.addWidget(self.performance_info)
            self.button(box, "Configure performance server…", self.configure_performance_server)
        self.tail_status = QLabel("Tailscale status has not been checked")
        box.addWidget(self.tail_status)
        self.button(box, "Refresh Tailscale status", lambda: self.start_work(lambda progress: tailscale(), self.tail_result))
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.address = QLineEdit()
        self.address.setPlaceholderText("100.80.12.34:25565")
        self.player_name = QLineEdit()
        self.player_name.setText(self.launcher.config.get("player_name", ""))
        form.addRow("Host address", self.address)
        form.addRow("In-Game Player Name", self.player_name)
        box.addLayout(form)
        self.button(box, "Save player name", self.save_player_name)
        note = QLabel("Use the same name each time. Private offline servers use it to find your inventory and progress.")
        note.setWordWrap(True)
        box.addWidget(note)
        self.server_list = QListWidget()
        self.server_list.currentRowChanged.connect(self.pick_server)
        box.addWidget(self.server_list, 1)
        row = QHBoxLayout()
        self.button(row, "Save favorite", self.save_server)
        self.button(row, "Remove favorite", self.remove_server)
        self.button(row, "JOIN →", self.join)
        box.addLayout(row)
        self.tail_status.setWordWrap(True)
        # Long notices and world paths must wrap inside the viewport on Windows.
        for label in box.parentWidget().findChildren(QLabel):
            if label.wordWrap():
                policy = label.sizePolicy()
                policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
                label.setSizePolicy(policy)

    def update_performance_info(self):
        from .world_picker import recent, target
        history = recent(self.launcher)
        if history:
            try:
                _, dest, _ = target(self.launcher, Path(history[0]))
                if (dest / "level.dat").is_file():
                    self.performance_info.setText(f"Last selected world · {dest}")
                    return
            except (OSError, ValueError):
                pass
        settings = self.launcher.config.get("performance_server")
        if not settings:
            self.performance_info.setText("Choose an existing world when you first host a performance server.")
            return
        world = Path(settings["world"])
        try:
            directory = modded_host.destination(self.launcher, world)
        except (ValueError, OSError) as error:
            self.performance_info.setText(str(error))
            return
        if directory:
            label = "Modded world" if directory.exists() else "New modded copy"
            world = directory / world.name
        else:
            label = "Performance world"
        self.performance_info.setText(f"{label} · {world}   (port {settings['port']})")

    def tail_result(self, result):
        status = ("CONNECTED · " if result["connected"] else "OFFLINE · ") + result["message"] + " · " + ", ".join(result.get("ips", []))
        self.tail_status.setText(status)
        self.home_tail.setText("Tailscale · " + status)

    def pick_server(self, index):
        if 0 <= index < len(self.launcher.config["servers"]):
            self.address.setText(self.launcher.config["servers"][index])

    def save_server(self):
        self.require_idle()
        address = server_address(self.address.text())
        if address not in self.launcher.config["servers"]:
            self.launcher.config["servers"].append(address)
        self.launcher.save()
        self.refresh()

    def remove_server(self):
        self.require_idle()
        index = self.server_list.currentRow()
        if index >= 0:
            del self.launcher.config["servers"][index]
            self.launcher.save()
            self.refresh()

    def save_player_name(self):
        self.launcher.save_player_name(self.player_name.text())
        self.statusBar().showMessage("Player name saved for the next private game.")

    def join(self):
        address = server_address(self.address.text())
        self.save_player_name()
        self.play_game(server=address, name=self.player_name.text())

    def host(self):
        self.require_idle()
        if modded_host.four_pack(self.launcher):
            return self.host_performance_server()
        self.start_work(lambda _: self.launcher.regular_host_installation(), self.open_host_console)

    def open_host_console(self, installation):
        if platform.system() == "Windows":
            # Launch the existing tested host entrypoint with its interactive EULA prompt.
            subprocess.Popen([str(installation.root / "Herspers-Minecraft.exe"), "--host-tailscale"],
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        else:
            helper = (Path(sys._MEIPASS) / "herps-host") if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1] / ".cache/herps-host"
            if not helper.is_file():
                raise ValueError("Build the native herps-host helper with tools/package_herps.py before hosting on macOS")
            script = self.launcher.state / "Host-Tailscale.command"
            from .core import atomic
            args = [str(helper), str(installation.binary("horizon-client")), str(self.launcher.support / "resources/26.3"), str(self.launcher.support)]
            atomic(script, ("#!/bin/bash\n" + shlex.join(args) + "\nresult=$?\nread -r -p 'Press Return to close this console. '\nexit \"$result\"\n").encode())
            script.chmod(0o700)
            subprocess.Popen(["/usr/bin/open", "-a", "Terminal", str(script)])

    def configure_performance_server(self):
        self.require_idle()
        settings = self.launcher.config.get("performance_server", {})
        if platform.system() == "Darwin":
            checkout = str(self.launcher.installation().root)
        else:
            default_checkout = (Path(sys.executable).parent / "performance-server" if getattr(sys, "frozen", False)
                                else Path(__file__).resolve().parents[2] / "performance-server")
            checkout = QFileDialog.getExistingDirectory(self, "Select the extracted optimized server folder or built Herps checkout",
                                                        settings.get("checkout", str(default_checkout)))
            if not checkout:
                return False
        world = QFileDialog.getExistingDirectory(self, "Select the world folder inside your server copy",
                                                 settings.get("world", str(self.launcher.support / "servers")))
        if not world:
            return False
        port, accepted = QInputDialog.getInt(self, "Performance server", "TCP port",
                                              settings.get("port", 25565), 1, 65535)
        if not accepted:
            return False
        self.launcher.set_performance_server(checkout, world, port)
        self.update_performance_info()
        self.statusBar().showMessage("Performance server settings saved.")
        return True

    def host_performance_server(self):
        self.require_idle()
        from .world_picker import choose
        choose(self)

    def performance_server_started(self, address):
        self.address.setText(address)
        self.statusBar().showMessage(f"Server console opened for {address}. Wait for Done before joining.")

    def settings_page(self):
        box = self.page("Settings", "Keep your game installation and data separate. Default profile reuses existing Herspers saves; new profiles start with their own game folders.")
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.installation_path = QLineEdit(self.launcher.config["installation"])
        self.source = QLineEdit(self.launcher.config.get("native_source", ""))
        for field in (self.installation_path, self.source):
            field.setToolTip(field.text())
            field.textChanged.connect(field.setToolTip)
        self.width, self.height, self.distance = QSpinBox(), QSpinBox(), QSpinBox()
        self.width.setRange(640, 7680)
        self.height.setRange(480, 4320)
        self.distance.setRange(2, 128)
        self.backend = QComboBox()
        self.backend.addItems(["auto"] if platform.system() == "Darwin" else ["auto", "vulkan", "dx12", "opengl"])
        form.addRow("Herspers folder / .app", self.installation_path)
        form.addRow("Prepared native source", self.source)
        form.addRow("Window width", self.width)
        form.addRow("Window height", self.height)
        form.addRow("Render distance", self.distance)
        form.addRow("Renderer (Mac auto = Metal)", self.backend)
        box.addLayout(form)
        self.actions = QGridLayout()
        self.settings_buttons = []
        for label, action in (
            ("Find installation…", self.browse_installation),
            ("Auto-detect source", self.detect_source),
            ("Save settings", self.save_settings),
            ("Validate installation", self.validate_installation),
            ("Desktop diagnostics", self.desktop_diagnostics),
            ("Check Rust toolchain", self.check_rust),
            ("Metal preset…", self.metal_preset) if platform.system() == "Darwin" else ("Felled preset…", self.felled_preset),
            *([("DX12 · 12 chunks", self.dx12_preset)] if platform.system() == "Windows" else []),
            ("Open game data and saves", lambda: self.open_path(self.launcher.game)),
            ("Open .hnmod folder", lambda: self.open_path(self.launcher.game / "horizon-native-mods")),
            ("Open .hmod folder", lambda: self.open_path(self.launcher.game / "horizon-mods")),
            ("Restore original graphics", self.restore_settings),
            ("Roll back installation", self.rollback_installation),
            ("Open launcher data", lambda: self.open_path(self.launcher.state)),
        ):
            self.settings_buttons.append(self.button(self.actions, label, action))
        box.addLayout(self.actions)
        self.reflow_settings()
        self.details = QLabel()
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setWordWrap(True)
        self.details.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        box.addWidget(self.details)
        box.addStretch()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "settings_buttons"):
            self.reflow_settings()

    def reflow_settings(self):
        narrow = self.size().width() < 870
        self.profile_label.setVisible(not narrow)
        self.mod_status_row.setDirection(QHBoxLayout.Direction.TopToBottom if narrow else QHBoxLayout.Direction.LeftToRight)
        if hasattr(self, "schematic_row"):
            self.schematic_row.setDirection(QHBoxLayout.Direction.TopToBottom if narrow else QHBoxLayout.Direction.LeftToRight)
        self.mod_panes.setDirection(QHBoxLayout.Direction.TopToBottom if self.size().width() < 1080 else QHBoxLayout.Direction.LeftToRight)
        cell = max(b.sizeHint().width() for b in self.settings_buttons) + 12
        columns = max(1, min(3, (self.size().width() - 285) // cell))
        if columns != getattr(self, "_columns", None):
            self._columns = columns
            for i, button in enumerate(self.settings_buttons):
                self.actions.removeWidget(button)
                self.actions.addWidget(button, *divmod(i, columns))

    def check_rust(self):
        def show(result):
            self.rust_status.setText(result)
            self.details.setText(result)
        self.start_work(lambda _: desktop.rust_check(), show)

    def browse_installation(self):
        self.require_idle()
        path = QFileDialog.getExistingDirectory(self, "Select Herspers Minecraft folder or .app", self.installation_path.text())
        if path:
            self.installation_path.setText(path)
            self.detect_source()

    def detect_source(self):
        path, current = Path(self.installation_path.text()), self.source.text()
        def detected(installation):
            if Path(self.installation_path.text()) == path and self.source.text() == current:
                self.source.setText(installation.matching_native_source(current))
                self.details.setText("Game validated. Review the source path and save settings to apply.")
        self.start_work(lambda _: Installation.inspect(path), detected)

    def dx12_preset(self):
        self.require_idle()
        self.distance.setValue(12)
        self.backend.setCurrentText("dx12")
        self.details.setText("DirectX 12 and 12 chunks selected. Save settings and restart the game to try this workaround for long freezes.")

    def metal_preset(self):
        self.require_idle()
        self.width.setValue(1280)
        self.height.setValue(720)
        self.distance.setValue(16)
        self.backend.setCurrentText("auto")
        self.details.setText("Metal selected via Auto. Save settings to apply 1280 × 720 and 16 chunks.")

    def felled_preset(self):
        self.require_idle()
        folder = desktop.felled_path()
        def preview(installation):
            self.installation_path.setText(str(installation.root))
            self.width.setValue(1280)
            self.height.setValue(720)
            self.distance.setValue(16)
            self.backend.setCurrentText("vulkan")
            self.details.setText("Felled selected. Save settings to apply. Turn off Litematica on Home to use the standard client.")
        self.start_work(lambda _: Installation.inspect(folder), preview)

    def save_settings(self):
        path = Path(self.installation_path.text())
        source = self.source.text()
        graphics = self.width.value(), self.height.value(), self.distance.value(), self.backend.currentText()
        def save(_):
            installation = Installation.inspect(path)
            self.launcher.save_graphics(*graphics)
            self.launcher.switch_installation(installation, source)
            return installation
        self.start_work(save, lambda installation: self.settings_saved(installation, source))

    def settings_saved(self, installation, source):
        self.installation_path.setText(str(installation.root))
        self.source.setText(source)
        self.details.setText("Settings saved.")
        self.statusBar().showMessage("Settings saved.", 4000)

    def rollback_installation(self):
        self.start_work(lambda _: self.launcher.rollback_installation(),
                        lambda result: self.settings_saved(*result))

    def desktop_diagnostics(self):
        from .desktop_diagnostics import report
        self.start_work(lambda _: report(self.launcher), self.details.setText)

    def validate_installation(self):
        path = Path(self.installation_path.text())
        def show(installation):
            self.details.setText(f"Validated Java {GAME} · product {installation.metadata.get('product_version', 'unknown')} · {installation.metadata['architecture']}\nSource {REVISION}\n{installation.root}")
        self.start_work(lambda _: Installation.inspect(path), show)

    def restore_settings(self):
        self.require_idle()
        for name in ("options.txt", "horizon-graphics.txt"):
            path = self.launcher.game / name
            backup = path.with_name(name + ".herps-backup")
            if backup.exists():
                from .core import atomic
                atomic(path, backup.read_bytes())
        self._graphics_game = None
        self.refresh()

    def open_path(self, path):
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def refresh(self):
        self.play.setEnabled(not self.busy())
        self.stop.setEnabled(self.launcher.child is not None)
        self.remove_profile_button.setEnabled(self.launcher.config["profile"] != "default")
        self.port_button.setText("Unpin port lock…" if self.launcher.port_lock_path.exists() else "Pin port lock…")
        self.java_mods.refresh_profile()
        self.modpacks.refresh_profile()
        if hasattr(self, "performance_info"):
            self.update_performance_info()
        try:
            self.mod_entries = self.launcher.mods()
            if self.launcher.schematic_payload:
                conflict = any(m.native and self.launcher.enabled(m) for m in self.mod_entries)
                self.schematic_toggle.setEnabled(not conflict and not self.launcher.port_lock_path.exists())
                self.schematic_toggle.setChecked(self.launcher.schematic_enabled(self.mod_entries))
                self.schematic_toggle.setText("Litematica unavailable · Native mods enabled" if conflict
                                              else "Litematica · Press M in game")
            self.mod_list.clear()
            for m in self.mod_entries:
                self.mod_list.addItem(f"{'ON' if self.launcher.enabled(m) else 'OFF'}   {m.name}  {m.version}   ·   {'native build' if m.native else 'runtime / content'}")
            selected = pairs(self.launcher.game / "horizon-graphics.txt").get("pickedShaderPack", "")
            active_mods = sum(self.launcher.enabled(m) for m in self.mod_entries)
            if self.launcher.schematic_payload:
                guide = "ON" if self.schematic_toggle.isChecked() else "OFF"
                summary = f"Litematica {guide}  ·  {active_mods} other active packages"
            else:
                summary = f"{active_mods} active runtime/native packages"
            saves = self.launcher.game / "saves"
            worlds = sum((world / "level.dat").is_file() for world in saves.glob("*"))
            self.summary.setText(f"Profile · {self.launcher.config['profile']}   ·   {worlds} worlds   ·   {summary}   ·   Shader · {selected or 'Default'}")
            self.runtime.setText(f"Java {GAME} · " + ("selected" if self.launcher.config["installation"] else "select in Settings"))
            count = sum(m.native and self.launcher.enabled(m) for m in self.mod_entries)
            self.native.setText(f"{count} native mods enabled" if count else "Client · " + ("Litematica" if self.launcher.schematic_enabled(self.mod_entries) else "Mod engine" if self.launcher.port_lock_path.exists() else "Standard"))
            self.native_status.setText(f"{count} native mods enabled" if count else "No active .hnmod modules")
            self.shader_list.clear()
            for path in sorted((self.launcher.game / "shaderpacks").glob("*")):
                if path.is_file() and path.suffix in (".zip", ".hshader"):
                    self.shader_list.addItem(("SELECTED   " if path.name == selected else "") + path.name + " · rendering unverified")
                    self.shader_list.item(self.shader_list.count() - 1).setData(Qt.ItemDataRole.UserRole, path.name)
            self.server_list.clear()
            self.server_list.addItems(self.launcher.config["servers"])
            self.activity.clear()
            history = self.launcher.state / "activity.json"
            for item in read_json(history) if history.exists() else []:
                self.activity.addItem(f"{item['profile']}   ·   exit {item['exit_code']}   ·   {Path(item['log']).name}")
                self.activity.item(self.activity.count() - 1).setData(Qt.ItemDataRole.UserRole, item["log"])
            if getattr(self, "_graphics_game", None) == self.launcher.game:
                return
            self._graphics_game = self.launcher.game
            options = pairs(self.launcher.game / "options.txt")
            self.width.setValue(int(options.get("overrideWidth", "1280")) or 1280)
            self.height.setValue(int(options.get("overrideHeight", "720")) or 720)
            self.distance.setValue(int(options.get("renderDistance", "12")))
            self.backend.setCurrentText(pairs(self.launcher.game / "horizon-graphics.txt").get("graphicsApi", "auto"))
        except Exception as error:
            self.statusBar().showMessage(str(error))

    def tick(self):
        if self.worker is not None:
            return
        try:
            code = self.launcher.poll()
            self.diagnostics.refresh()
            if code is not None:
                self.statusBar().showMessage(f"Game exited with code {code}. You can play again. Logs saved in {self.launcher.state}")
                self.refresh()
            elif self.launcher.child:
                if self.live_log.isVisible():
                    with Path(self.launcher.session["log"]).open("rb") as stream:
                        stream.seek(max(0, stream.seek(0, 2) - 65536))
                        text = stream.read(65536).decode("utf-8", "replace")
                    if text != self.live_log.toPlainText():
                        self.live_log.setPlainText(text)
                        scroll = self.live_log.verticalScrollBar()
                        scroll.setValue(scroll.maximum())
                self.statusBar().showMessage(f"Herspers is running · PID {self.launcher.child.pid}")
        except Exception as error:
            self.statusBar().showMessage(str(error))

    def closeEvent(self, event):
        if self.busy():
            QMessageBox.information(self, "Operation in progress", "Close the game or wait for the current operation before closing Herps Launcher. Server consoles must be stopped separately with stop.")
            event.ignore()
        else:
            event.accept()


def create_application(argv):
    if sys.platform == "win32":
        # The GUI runs in pythonw.exe. Set identity there before Qt creates any HWND.
        import ctypes
        try:
            set_id = ctypes.OleDLL("shell32").SetCurrentProcessExplicitAppUserModelID
            set_id.argtypes = [ctypes.c_wchar_p]
            set_id(WINDOWS_APP_ID)
        except OSError:
            # A shell integration failure must not prevent playing.
            pass
    app = QApplication(argv)
    if sys.platform == "win32":
        app.setWindowIcon(launcher_icon())
    app.setApplicationName("Herps Launcher")
    app.setOrganizationName("Herspers")
    app.setStyleSheet(STYLE)
    return app


def main():
    app = create_application(sys.argv)
    launcher = Launcher()
    single = QLockFile(str(launcher.state / "window.lock"))
    if not single.tryLock(100):
        QMessageBox.information(None, "Herps Launcher", "Herps Launcher is already open for this game data folder.")
        return 1
    window = Window(launcher)
    window.show()
    if sys.platform in ("darwin", "win32") and not (launcher.support/"resources"/GAME).is_dir():
        QTimer.singleShot(100,lambda: window.guard(window.setup_game))
    return app.exec()
