import io
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from repair403.report import Metrics, report
from repair403.replay import replay
from ports.repair_models import repair


class Timing(unittest.TestCase):
    def setUp(self):
        self.m = Metrics(True)

    def emit(self, stamp, kind, conn, seq, value=0):
        self.assertFalse(self.m.feed(f"HERPS6 {stamp} {kind} {conn} {seq} {value}".encode()))

    def test_slow_ack_and_cumulative(self):
        self.emit(0, "session", 1, 403, 1)
        for sequence in range(1, 4):
            self.emit(sequence*1000, "intent", 1, sequence)
            self.emit(sequence*1000+5, "send", 1, sequence)
            self.emit(sequence*1000+15, "writer_done", 1, sequence)
        self.emit(1000000, "frame", 0, 16, 12)
        row = self.m.sample(1)
        self.assertEqual((row["pending"], row["oldest_pending_ms"]), (3, 999))
        self.emit(19000000, "ack_read", 1, 3)
        self.emit(19100000, "ack", 1, 3)
        self.emit(19100100, "reconciled", 1, 3)
        row = self.m.sample(1)
        self.assertEqual(row["action_count"], 3)
        self.assertEqual(row["action_ack_p50_ms"], 19098)
        self.assertEqual(row["action_ack_max_ms"], 19099)
        self.assertEqual(row["client_ack_queue_max_ms"], 100)
        self.assertEqual(row["reconciliation_max_ms"], .1)
        self.assertEqual(row["pending"], 0)

    def test_reconnect_ignores_previous_connection(self):
        self.emit(10, "intent", 1, 1)
        self.emit(20, "session", 2, 403)
        self.emit(30, "intent", 2, 1)
        self.emit(40, "ack", 1, 1)
        self.assertEqual(self.m.sample(1)["pending"], 1)

    def test_per_player_server_processing(self):
        for c in (3, 4):
            self.emit(10, "receive", c, 1)
            self.emit(1010, "dispatch", c, 1)
            self.emit(2010, "processed", c, 1)
        self.emit(5010, "reply", 4, 3, 4096)
        self.emit(7010, "reply_written", 4, 3)
        self.assertEqual(list(self.m.received), [(3, 1)])
        row = self.m.sample(1)
        self.assertEqual(row["server_ack_max_ms"], 5)
        self.assertEqual(row["reply_write_max_ms"], 2)

    def test_frame_pause_and_percentiles(self):
        self.emit(0, "frame", 0, 24, 10)
        for i in range(1, 101):
            self.emit(16000*i, "frame", 0, 24, 10)
        self.emit(3683530, "frame", 0, 24, 10)
        self.emit(3683540, "state", 0, 0, 1)
        row = self.m.sample(1)
        self.assertEqual(row["frame_max_ms"], 2083.53)
        self.assertEqual(row["frame_p99_ms"], 16)
        self.assertTrue(row["paused"])
        self.assertFalse(row["focused"])

    def test_independent_clock_origins(self):
        from repair403.lifecycle import analyze
        client = {1: {"intent": 0, "writer_done": 100},
                  3: {"ack_read": 15100, "ack": 17000}}
        server = {1: {"receive": 7000000, "dispatch": 7001000, "processed": 7003000},
                  3: {"reply": 7004000, "reply_written": 7005000}}
        row, = analyze(client, server)
        self.assertEqual(row["server_residence"], 5)
        self.assertEqual(row["transport_and_unattributed"], 10)
        self.assertEqual(row["client_queue"], 1.9)

    def test_privacy_and_legacy_trace(self):
        raw = b"System chat: private\nHERPS6 20 intent 0 8 1\nHERPS6 3020 ack 0 8 0\n"
        rows = list(report(io.BytesIO(raw)))
        self.assertNotIn("private", json.dumps(rows))
        self.assertEqual(rows[0]["action_ack_max_ms"], 3)

    def test_monitor_pipe_and_report(self):
        import subprocess
        import sys
        import time
        from herps_launcher.live_diagnostics import Monitor
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"report.json"
            monitor = Monitor(path, True)
            log = io.BytesIO()
            child = subprocess.Popen([sys.executable, "-c",
                "print('System chat: PRIVATE');print('HERPS6 100 intent 1 1 1');"
                "print('HERPS6 2600 ack 1 1 0')"], stdout=subprocess.PIPE)
            monitor.start(child, log)
            code = child.wait(timeout=10)
            end = time.monotonic()+5
            while not monitor.finished(code):
                self.assertLess(time.monotonic(), end)
                time.sleep(.01)
            data = json.loads(path.read_text())
            self.assertEqual(data["schema"], 3)
            self.assertEqual(data["samples"][-1]["action_ack_max_ms"], 2.5)
            self.assertNotIn("PRIVATE", path.read_text())
            self.assertNotIn(b"HERPS6", log.getvalue())

    def test_no_ack_eviction_is_silent(self):
        for i in range(5000):
            self.emit(i, "intent", 1, i)
        row = self.m.sample(1)
        self.assertEqual(row["pending"], 4096)
        self.assertEqual(row["events"]["Trace capacity exceeded"], 904)

    def test_saturated_reader_recovers(self):
        for d in (8, 12, 16, 24, 32):
            for slow in (True, False):
                baseline = replay(d, 1, 30, slow)
                result = replay(d, 8, 30, slow)
                self.assertLess(result[0], baseline[0])
                self.assertLess(result[-1], 250)


class Models(unittest.TestCase):
    def test_static_and_dynamic_models(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            jar = root/"source.zip"
            folder = root/"cataclysm"
            assets = folder/"assets/cataclysm"
            path = assets/"blockstates/example.json"
            path.parent.mkdir(parents=True)
            data = {"variants": {"facing=north": {"model": "shruster", "y": 90},
                                 "facing=south": {"model": "cataclysm:block/spear_block"},
                                 "facing=east": {"model": "cataclysm:block/sandstone_spear_trap"}}}
            path.write_text(json.dumps(data))
            with ZipFile(jar, "w") as z:
                for key, obj in {"shruster":{"parent":"cataclysm:block/base"},
                                 "base":{"parent":"minecraft:block/cube_all",
                                         "textures":{"all":"cataclysm:block/test"}},
                                 "spear_block":{"loader":"unknown"},
                                 "sandstone_spear_trap":{"parent":"cataclysm:block/base"}}.items():
                    z.writestr("assets/cataclysm/models/block/"+key+".json", json.dumps(obj))
                z.writestr("assets/cataclysm/textures/block/test.png", b"synthetic")
            outcome = repair(jar, folder)
            self.assertIn("custom renderer", outcome["cataclysm:block/spear_block"])
            self.assertFalse((assets/"models/block/spear_block.json").exists())
            self.assertTrue((assets/"models/block/sandstone_spear_trap.json").exists())
            self.assertTrue((assets/"textures/block/test.png").exists())
            self.assertEqual(json.loads(path.read_text())["variants"]["facing=north"],
                             {"model": "cataclysm:block/shruster", "y": 90})


if __name__ == "__main__":
    unittest.main()
