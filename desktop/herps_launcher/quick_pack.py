"""Local discovery and optional, hash-pinned retrieval for the four-mod profile."""
from copy import copy
from http.client import HTTPException
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urlencode, urlsplit

from herps_launcher import core, modded_host, onboarding, preview_runtime
from herps_launcher.javamods.modrinth import stream

# The installed converter supplies the required SHA-256s. Names only narrow network
# requests. A renamed local JAR is fine, but every byte must still match the pin.
SOURCES = {
    "adventure": ("AdventureZ", "26.3", "adventurez-fabric-1.6.2-26.3.jar"),
    "stalwart": ("Stalwart Dungeons", "1.20.1", "stalwart-dungeons-1.20.1-1.2.8.jar"),
    "cataclysm": ("L_Ender's Cataclysm", "1.21.1", "L_Ender's Cataclysm 1.21.1-3.33.jar"),
}
MAX_BYTES = 100 << 20


def existing_profiles(app):
    for name in app.config["profiles"]:
        other = copy(app)
        other.config = dict(app.config, profile=name)
        try:
            if modded_host.four_pack(other) and (other.game / preview_runtime.MARKER).is_file():
                yield name
        except (OSError, ValueError, KeyError, TypeError):
            continue


def local_files(folders, pins):
    found = {}
    wanted = {sha: key for key, (_, sha) in pins.items()}
    for folder in dict.fromkeys(folders):
        try:
            if folder.is_symlink() or folder.is_junction() or not folder.is_dir():
                continue
            for path in folder.iterdir():
                if path.suffix.lower() != ".jar" or path.is_symlink():
                    continue
                try:
                    if not path.is_file() or not 0 < path.stat().st_size < MAX_BYTES:
                        continue
                    key = wanted.get(core.digest(path))
                except OSError:
                    continue
                if key:
                    found.setdefault(key, path)
                    if len(found) == len(pins):
                        return found
        except OSError:
            continue
    return found


def api(route, **params):
    buf = BytesIO()
    stream("https://api.modrinth.com/v2/" + route + "?" + urlencode(params), buf, 4 << 20, None)
    return json.loads(buf.getvalue())


def download(key, sha, target):
    title, game, filename = SOURCES[key]
    results = api("search", query=title, limit=10, facets='[["project_type:mod"]]')
    def normalize(text):
        return re.sub("[^a-z0-9]", "", text.lower())
    for hit in results["hits"]:
        project = hit["project_id"]
        if normalize(hit["title"]) != normalize(title) or not re.fullmatch("[a-zA-Z0-9]+", project):
            continue
        versions = api("project/" + project + "/version", game_versions=json.dumps([game]))
        for release in versions:
            for file in release["files"]:
                if file["filename"].lower() != filename.lower():
                    continue
                url, size = file["url"], file["size"]
                parts = urlsplit(url)
                if (parts.scheme != "https" or parts.netloc != "cdn.modrinth.com"
                        or not parts.path.startswith("/data/" + project + "/versions/")
                        or parts.query or parts.fragment or type(size) is not int
                        or not 0 < size < MAX_BYTES):
                    raise ValueError("Invalid download details")
                with target.open("xb") as dest:
                    stream(url, dest, size, None)
                if target.stat().st_size != size or core.digest(target) != sha:
                    raise ValueError("This download differs from the required build")
                return
    raise ValueError("Exact file unavailable on Modrinth")


def prepare(app, folders, dest, emit, online=False):
    from four_pack import EXPECTED
    emit("Checking local JARs…")
    found = local_files(folders, EXPECTED)
    missing = []
    with TemporaryDirectory(dir=app.state) as tmp:
        stage = Path(tmp)
        for key, (title, sha) in EXPECTED.items():
            filename = SOURCES[key][2]
            target = stage / filename
            if key in found:
                shutil.copyfile(found[key], target)
            elif online:
                emit("Looking for " + title + " on Modrinth…")
                try:
                    download(key, sha, target)
                    cache = app.state / "four-pack-sources"
                    cache.mkdir(exist_ok=True)
                    if cache.is_symlink() or cache.is_junction():
                        raise ValueError("Linked download cache")
                    cached = cache / (sha + ".jar")
                    if not cached.exists() and not cached.is_symlink():
                        target.replace(cached)
                        shutil.copyfile(cached, target)
                except (OSError, HTTPException, ValueError, TypeError, KeyError, AttributeError) as error:
                    missing.append(filename + " (" + str(error)[:100] + ")")
            else:
                missing.append(filename)
        if missing:
            raise ValueError("Still needed or different version:\n" + "\n".join(missing)
                             + "\n\nPlace the original JARs in the mods folder and retry. "
                               "Do not unpack them. No new profile was created.")
        # The separate converter checks all hashes again, including Vantage and the engine.
        emit("Converting the four mods…")
        onboarding.convert(app, stage, dest, emit)


def show_setup(window):
    from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog,
                                   QHBoxLayout, QLabel, QPushButton, QVBoxLayout)
    from PySide6.QtCore import Qt
    window.require_idle()
    app = window.launcher
    name = onboarding.next_profile(app)
    existing = list(existing_profiles(app))
    if app.config["profile"] in existing:
        existing.remove(app.config["profile"])
        existing.insert(0, app.config["profile"])
    dialog = QDialog(window)
    dialog.setWindowTitle("Set up four mods")
    dialog.setMinimumWidth(540)
    layout = QVBoxLayout(dialog)

    def note(text):
        label = QLabel(text)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        return label

    note("AdventureZ   ·   Stalwart Dungeons   ·   Cataclysm   ·   Vantage HUD")
    profile = QComboBox()
    for old in existing:
        profile.addItem("Use existing profile  ·  " + old, old)
    profile.addItem("Create separate profile  ·  " + name, "")
    layout.addWidget(profile)
    hint = note("Existing worlds stay in their profiles. The three original JARs are converted locally. "
                "The included Vantage HUD reads game and input data, draws panels, uses chat and stores preferences. "
                "These are partial ports. Keep Litematica separate.")
    files = note("\n".join(item[2] for item in SOURCES.values()))
    folders = [app.game / "mods", app.game / "horizon-mods", app.support / "game" / "mods",
               app.state / "four-pack-sources"]
    location = note("")
    buttons = QHBoxLayout()
    layout.addLayout(buttons)
    open_folder = QPushButton("Open game mods folder")
    open_folder.clicked.connect(lambda: window.guard(lambda: window.open_path(app.game / "mods")))
    browse = QPushButton("Choose another folder…")
    buttons.addWidget(open_folder)
    buttons.addWidget(browse)
    def choose():
        path = QFileDialog.getExistingDirectory(dialog, "Choose a folder with original JARs", str(Path.home() / "Downloads"))
        if path:
            folders.insert(0, Path(path))
            location.setText("Also checking " + path)
    browse.clicked.connect(choose)
    downloads = QCheckBox("Also check Downloads and Downloads/HERPS MODS for JARs")
    downloads.setChecked(True)
    layout.addWidget(downloads)
    online = QCheckBox("Try Modrinth for missing JARs and keep verified downloads locally")
    layout.addWidget(online)
    row = QHBoxLayout()
    layout.addLayout(row)
    cancel, install = QPushButton("Cancel"), QPushButton()
    row.addWidget(cancel)
    row.addWidget(install)
    cancel.clicked.connect(dialog.reject)
    install.clicked.connect(dialog.accept)
    def update():
        new = not profile.currentData()
        for widget in (hint, files, open_folder, browse, downloads, online):
            widget.setVisible(new)
        install.setText("Install four mods" if new else "Use profile")
        if not new:
            location.setText("Use the existing four-mod profile and keep its worlds and package lock.")
        else:
            location.setText("Herps checks local JARs and installs the pack in the new profile’s horizon-mods folder."
                             + (" Also checking " + str(folders[0]) if folders[0] != app.game / "mods" else ""))
        dialog.adjustSize()
    profile.currentIndexChanged.connect(update)
    update()
    if not dialog.exec():
        return
    if old := profile.currentData():
        window.profile.setCurrentText(old)
        window.navigate(0)
        window.statusBar().showMessage(f"{old} selected. Choose Play or Multiplayer.")
        return
    if downloads.isChecked():
        home = Path.home() / "Downloads"
        folders.extend([home / "HERPS MODS", home])
    network = online.isChecked()
    dest = app.state / "packs4" / name
    def finish(_):
        onboarding.activate(app, name, dest)
        window.profile.blockSignals(True)
        try:
            window.profile.addItem(name)
            window.profile.setCurrentText(name)
        finally:
            window.profile.blockSignals(False)
        window.navigate(0)
        window.statusBar().showMessage(f"{name} ready. Choose Play or Multiplayer. Press V for the HUD.")
    window.start_work(lambda emit: prepare(app, folders, dest, emit, network), finish,
                      progress=window.statusBar().showMessage)
