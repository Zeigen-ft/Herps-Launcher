import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "desktop"))
from herps_launcher import quick_pack as qp, core, preview_runtime, port_lock


class QuickPackTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = core.Launcher(self.root / "game data")
        self.pins = {k: (v[0], hashlib.sha256(k.encode()).hexdigest()) for k, v in qp.SOURCES.items()}
        fake = patch.dict(sys.modules, four_pack=SimpleNamespace(EXPECTED=self.pins))
        fake.start()
        self.addCleanup(fake.stop)
        self.dest = self.app.state / "packs4/herps4"
        self.folders = [self.root, self.root / "mods"]
        self.folders[1].mkdir()

    def setup_files(self, network=False):
        qp.prepare(self.app, self.folders, self.dest, lambda _: None, network)

    def test_renamed_and_split(self):
        for i, k in enumerate(qp.SOURCES):
            (self.folders[i % 2] / f"{i}.JAR").write_bytes(k.encode())
        def converter(app, stage, dest, emit):
            self.assertEqual(qp.local_files([stage], self.pins).keys(), self.pins.keys())
        with patch.object(qp.onboarding, "convert", side_effect=converter) as convert, patch.object(qp, "stream") as net:
            self.setup_files()
            convert.assert_called_once()
            net.assert_not_called()

    def test_missing_and_corrupt(self):
        (self.root / qp.SOURCES["adventure"][2]).write_bytes(b"wrong")
        for key in ("stalwart", "cataclysm"):
            (self.root / (key + ".jar")).write_bytes(key.encode())
        with self.assertRaisesRegex(ValueError, "adventurez-fabric") as error:
            self.setup_files()
        self.assertNotIn("stalwart", str(error.exception))
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.app.config["profiles"], ["default"])

    def response(self, url, sink, limit, cancel):
        if "/search?" in url:
            sink.write(json.dumps({"hits": [{"title": "AdventureZ", "project_id": "abc"}]}).encode())
        elif "/project/" in url:
            sink.write(json.dumps([{"files": [{"filename": qp.SOURCES["adventure"][2], "size": 9,
                "url": "https://cdn.modrinth.com/data/abc/versions/123/example.jar"}]}]).encode())
        else:
            sink.write(b"adventure")

    def test_partial_download_reused(self):
        with patch.object(qp, "stream", side_effect=self.response):
            with self.assertRaisesRegex(ValueError, "stalwart"):
                self.setup_files(True)
        found = qp.local_files([self.app.state / "four-pack-sources"], self.pins)
        self.assertEqual(list(found), ["adventure"])
        self.assertFalse(self.dest.exists())

    def test_reject_mismatch(self):
        with patch.object(qp, "stream", side_effect=self.response):
            with self.assertRaisesRegex(ValueError, "differs"):
                qp.download("adventure", "0"*64, self.root / "mismatch.jar")

    def test_existing_profile(self):
        self.app.add_profile("herps22")
        self.app.game.mkdir(parents=True)
        packages = {key: dict(version="1", sha256="f"*64, api="0.1", requires={},
                     side="client" if key=="vantage_hud" else "both")
                    for key in [*preview_runtime.PACKS, "vantage_hud"]}
        core.json_write(self.app.port_lock_path, dict(schema=1, horizon=core.REVISION, game=core.GAME,
                        packages=packages, order=sorted(packages)))
        before = self.app.port_lock_path.read_bytes()
        self.assertFalse(list(qp.existing_profiles(self.app)))
        (self.app.game / preview_runtime.MARKER).touch()
        self.app.config["profile"] = "default"
        self.assertEqual(list(qp.existing_profiles(self.app)), ["herps22"])
        self.assertEqual(self.app.config["profile"], "default")
        self.assertEqual((self.app.state / "profiles/herps22" / port_lock.LOCK_NAME).read_bytes(), before)
