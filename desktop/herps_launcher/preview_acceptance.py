"""Exercise the launcher's actual selection path without starting an imported executable."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from . import core, preview_runtime as runtime, port_install
from .port_lock import LOCK_NAME, build_lock


def probe(receipt, installation=None):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        support = root / "support"
        app = core.Launcher(support)
        if installation is None:
            installation = app.installation()
        original = installation.binary("horizon-client")
        app.save_player_name("TestPlayer")
        sentinel = app.game / "saves/fixture/level.dat"
        core.atomic(sentinel, b"owned fixture")
        app.add_profile("isolated_preview")
        pack = root / "sample.hmod"
        with ZipFile(pack, "w") as z:
            z.writestr("horizon-mod.toml", 'id="adventurez"\nname="Fixture"\nversion="1.6.2+26.3"\n'
                       'api="0.2"\nside="both"\ncapabilities=["registries"]')
            z.writestr("data/adventurez/loot_table/entities/deer.json", "{}")
        lock = build_lock([pack], {"adventurez": {}})
        core.json_write(root / LOCK_NAME, lock)
        port_install.install(app, root / LOCK_NAME, lock, consent=True)
        folder = root / "models"
        core.json_write(folder / "deer/model.json", {"id": "adventurez:deer", "texture": "adventurez:entity/deer"})
        core.atomic(folder / "deer/assets/adventurez/textures/entity/deer.png", b"fixture")
        selection = runtime.snapshot(app, receipt, folder)
        runtime.select(app, receipt, folder, approved=selection)
        app = core.Launcher(support)
        env = {}
        def command(clean=False):
            return app._command(installation, "", "", clean, environment=env)
        args = command()
        if (Path(args[0]) != receipt.parent / runtime.filename(core.target())
                or Path(args[args.index("--game-dir")+1]) != app.game
                or env.get("HERPS_MODEL_PREVIEW_DIR") != str(folder)):
            raise ValueError("Incorrect staged engine selection")
        if Path(command(True)[0]) != original or "HERPS_MODEL_PREVIEW_DIR" in env:
            raise ValueError("Clean runtime leaked preview state")
        runtime.rollback(app)
        try:
            command()
        except ValueError as exc:
            if "suspended" not in str(exc):
                raise
        else:
            raise ValueError("Suspended profile launched")
        runtime.rollback(app)
        app.unpin_ports()
        try:
            command()
        except ValueError as exc:
            if "locked" not in str(exc):
                raise
        else:
            raise ValueError("Unpinned world launched")
        if sentinel.read_bytes() != b"owned fixture" or app.config["player_name"] != "TestPlayer":
            raise ValueError("Profile isolation failed")
        return dict(status="passed", target=core.target(), engine_sha256=selection["runtime"]["sha256"],
                    gameplay_verified=False, checks=["selection", "reopen", "clean", "rollback",
                                                    "missing lock", "identity", "separate save"])


def run(receipt, destination):
    try:
        report = probe(Path(receipt).resolve())
    except Exception as error:
        report = dict(status="failed", error_type=type(error).__name__, gameplay_verified=False)
    core.json_write(Path(destination), report)
    return int(report["status"] != "passed")
