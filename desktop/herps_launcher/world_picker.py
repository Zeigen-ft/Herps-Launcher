"""Select a dedicated world without changing the default performance host."""
from copy import copy
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

from . import modded_host as host, port_lock


def recent(app):
    return app.config.get("host_worlds", {}).get(app.config["profile"], [])


def choices(app):
    """Scan only the active profile and direct children of known server roots."""
    seen = set()
    servers = app.support / "servers"
    configured = app.config.get("performance_server", {}).get("world")
    paths = [Path(p) for p in recent(app)]
    if configured:
        paths.append(Path(configured))
    saves = app.game / "saves"
    roots = [saves, servers]
    if servers.is_dir():
        roots.extend(p for p in sorted(servers.iterdir())
                     if not p.name.startswith(("modded-", "hostsave-")) and p.is_dir())
    for root in roots:
        try:
            host._check_path(root)
            if root.is_dir() and (root == saves or (root / "server.properties").is_file()):
                paths.extend(p for p in sorted(root.iterdir()) if (p / "level.dat").is_file())
        except (ValueError, OSError):
            continue
    for path in paths:
        if path not in seen:
            seen.add(path)
            yield path


def target(app, source):
    """Return the path passed to the launcher, actual save and import mode."""
    source = source.absolute()
    for p in (source.parent, source, source / "level.dat", source.parent / "server.properties"):
        host._check_path(p)
    if source.parent.name.startswith(("modded-", "hostsave-")):
        raise ValueError("Select the original world. Herps automatically resumes its server copy.")
    if source.parent == app.game / "saves" and (source.parent / "server.properties").is_file():
        raise ValueError("Unexpected server.properties in saves. Choose a separate server folder.")
    if (source.parent / "server.properties").is_file():
        directory = host.destination(app, source)
        return source, (directory / source.name if directory else source), False
    key = hashlib.sha256(os.fsencode(os.path.normcase(source.resolve()))).hexdigest()[:16]
    seed = app.support / "servers" / f"hostsave-{app.config['profile']}-{key}" / "world"
    directory = host.destination(app, seed)
    return seed, (directory / "world" if directory else seed), True


def import_save(app, source, dest, consent):
    folder = dest.parent
    for p in (folder.parent, folder, dest, dest / "level.dat", folder / "server.properties"):
        host._check_path(p)
    if folder.exists():
        if not (dest / "level.dat").is_file() or not (folder / "server.properties").is_file():
            raise ValueError(f"Incomplete server copy. Restore it from backup before hosting {dest}")
        return
    if not consent:
        raise ValueError("Review the Minecraft EULA before creating the server.")
    if not (source / "level.dat").is_file() or folder.resolve().is_relative_to(source.resolve()):
        raise ValueError("Choose a separate save containing level.dat.")
    modded = host.four_pack(app)
    if app.port_lock_path.exists() and not modded:
        raise ValueError("Use a clean or matching four-mod profile to import a save.")
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp) / "server"
        stage.mkdir()
        with host._stopped(source):
            shutil.copytree(source, stage / "world", ignore=host._ignore_links)
        (stage / "server.properties").write_bytes(
            b"level-name=world\nonline-mode=false\nwhite-list=true\nenable-rcon=false\nenable-query=false\n")
        (stage / "eula.txt").write_bytes(b"eula=true\n")
        if modded:
            lock = port_lock.read_lock(app.port_lock_path)
            app.check_client_ports(lock, joining=True)
            host.stage_packages(app, stage, lock)
        stage.rename(folder)


def launch(app, source, port, reviewed, consent):
    if app.performance_host is not None and app.performance_host.poll() is None:
        raise ValueError("Type stop in the running server console before switching worlds.")
    world, dest, standalone = target(app, source)
    if (world, dest, standalone) != reviewed:
        raise ValueError("World selection changed. Review the destination again.")
    if standalone:
        import_save(app, source, dest, consent)
    if not (dest / "level.dat").is_file() and not (source / "level.dat").is_file():
        raise ValueError("World unavailable. Choose a folder containing level.dat.")
    # Use a launch-local configuration so switching profiles never redirects the old host.
    run = copy(app)
    checkout = app.config.get("performance_server", {}).get("checkout")
    bundled = Path(__file__).resolve().parents[2] / "performance-server"
    if not checkout or not Path(checkout).is_dir():
        checkout = str(bundled)
    run.config = dict(app.config, performance_server=dict(world=str(world), checkout=checkout, port=port))
    address = run.launch_performance_server()
    app.performance_host = run.performance_host
    return address


def choose(window):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
        QPushButton, QFileDialog, QSpinBox, QCheckBox)
    app = window.launcher
    if app.performance_host is not None and app.performance_host.poll() is None:
        raise ValueError("Type stop in the running server console before switching worlds.")
    dialog = QDialog(window)
    dialog.setWindowTitle("Choose a server world")
    dialog.resize(610, 380)
    box = QVBoxLayout(dialog)
    box.addWidget(QLabel("Server world  ·  " + app.config["profile"]))
    row = QHBoxLayout()
    combo = QComboBox()
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    row.addWidget(combo, 1)
    browse = QPushButton("Browse…")
    row.addWidget(browse)
    box.addLayout(row)
    port = QSpinBox()
    port.setRange(1, 65535)
    port.setPrefix("Port  ")
    port.setValue(app.config.get("performance_server", {}).get("port", 25565))
    box.addWidget(port)
    details = QLabel()
    details.setTextFormat(Qt.TextFormat.PlainText)
    details.setWordWrap(True)
    box.addWidget(details, 1)
    note = QLabel("Stop other servers first. Use trusted Tailscale peers only. Offline names are unauthenticated. "
                  "For a new copy, type whitelist add PlayerName in the console for each player.")
    note.setWordWrap(True)
    box.addWidget(note)
    agree = QCheckBox("I agree to the Minecraft EULA at https://aka.ms/MinecraftEULA")
    box.addWidget(agree)
    actions = QHBoxLayout()
    cancel, start = QPushButton("Cancel"), QPushButton("Start server")
    actions.addWidget(cancel)
    actions.addWidget(start)
    box.addLayout(actions)
    cancel.clicked.connect(dialog.reject)
    start.clicked.connect(dialog.accept)
    selection = None

    def refresh():
        nonlocal selection
        selection = None
        agree.hide()
        agree.setChecked(False)
        start.setEnabled(False)
        source = combo.currentData()
        if not source:
            details.setText("Browse to a world folder containing level.dat.")
            return
        try:
            selection = target(app, source)
            _, dest, standalone = selection
            resume = (dest / "level.dat").is_file()
            if not resume and not (source / "level.dat").is_file():
                raise ValueError("World unavailable. Browse to a folder containing level.dat.")
            action = ("Host in place" if dest == source else
                      "Resume server copy" if resume else "Copy once and host separately")
            details.setText(f"Selected folder\n{source}\n\n{action}\n{dest}")
            needs = standalone and not dest.parent.exists()
            agree.setVisible(needs)
            start.setEnabled(not needs)
        except (ValueError, OSError) as error:
            details.setText(str(error))

    def add(path):
        combo.addItem(f"{path.name}  ·  {path.parent.name}", path)

    def pick():
        folder = QFileDialog.getExistingDirectory(dialog, "Choose the world containing level.dat", str(app.support))
        if folder:
            add(Path(folder))
            combo.setCurrentIndex(combo.count() - 1)

    for path in choices(app):
        add(path)
    combo.currentIndexChanged.connect(refresh)
    browse.clicked.connect(pick)
    agree.toggled.connect(start.setEnabled)
    refresh()
    if not dialog.exec() or not selection:
        return
    source, tcp, consent = combo.currentData(), port.value(), agree.isChecked()

    def started(address):
        history = [str(source)] + [p for p in recent(app) if p != str(source)]
        app.config.setdefault("host_worlds", {})[app.config["profile"]] = history[:30]
        window.performance_server_started(address)
        window.performance_info.setText(f"Hosting · {selection[1]}   (port {tcp})")
        app.save()

    window.start_work(lambda _: launch(app, source, tcp, selection, consent), started)
