import argparse
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import profile as host
import smoke


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.args = argparse.Namespace(config=Path(self.tmp.name) / "config.toml")

    def test_init_preserves_changes_and_resolves_paths_from_config(self):
        host.read_config(self.args)
        text = self.args.config.read_text().replace('data_dir = "data"', 'data_dir = "my world data"')
        self.args.config.write_text(text)
        self.args.bind = "100.64.0.8"
        cfg = host.read_config(self.args)
        cmd, env = host.launch(cfg, Path("engine"))
        self.assertEqual(cfg["data_dir"], self.args.config.parent.resolve() / "my world data")
        self.assertEqual(self.args.config.read_text(), text)
        self.assertEqual(env["HERPS_PERF_BIND"], self.args.bind)
        self.assertEqual(cmd[cmd.index("--world") + 1], "world")
        self.assertIn("--dedicated", cmd)

    def test_invalid_configuration_fails_closed(self):
        for line in ['bind="oops"', 'world="../live"', 'port=0', 'port=true', 'typo=true']:
            with self.subTest(line=line):
                self.args.config.write_text(line)
                with self.assertRaises(ValueError):
                    host.read_config(self.args)

    def test_optimization_toggles_reach_engine(self):
        self.args.config.write_text("typed_selectors=false\nlazy_rotations=true\n")
        cfg = host.read_config(self.args)
        _, env = host.launch(cfg, Path("engine"))
        self.assertEqual(env["HERPS_PERF_TYPED_SELECTORS"], "0")
        self.assertEqual(env["HERPS_PERF_LAZY_ROTATIONS"], "1")

    def test_probe_checks_actual_wire_status(self):
        import socket
        from threading import Thread
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            listener.settimeout(3)
            def respond():
                with listener.accept()[0] as conn, conn.makefile("rb") as stream:
                    stream.read(smoke.read_int(stream))
                    request = stream.read(2)
                    if request == b"\x01\x00":
                        data = b'{"version":{"name":"26.3"},"description":"local-test"}'
                        body = b"\0" + smoke.varint(len(data)) + data
                        conn.sendall(smoke.varint(len(body)) + body)
            worker = Thread(target=respond)
            worker.start()
            try:
                self.assertEqual(smoke.status(listener.getsockname()[1])["description"], "local-test")
            finally:
                worker.join(4)

    def test_disposable_host_admits_bots_on_loopback(self):
        cfg = host.read_config(self.args) | {"bind": "100.64.0.8"}
        directory = self.args.config.parent / "disposable"
        with (
            patch.object(smoke.subprocess, "Popen") as popen,
            patch.object(smoke, "wait_for"),
            patch.object(smoke, "status") as status,
        ):
            popen.return_value.poll.return_value = 0
            popen.return_value.returncode = 0

            def respond(_port):
                motd = (directory / "server.properties").read_text().splitlines()[0].removeprefix("motd=")
                return {"description": motd, "version": {"name": "26.3"}}

            status.side_effect = respond
            with smoke.server(cfg, Path("engine"), directory, "online-mode=false\n"):
                properties = (directory / "server.properties").read_text().splitlines()
                self.assertIn("white-list=false", properties)
                self.assertIn("online-mode=false", properties)
                self.assertEqual(popen.call_args.kwargs["env"]["HERPS_PERF_BIND"], "127.0.0.1")
        self.assertFalse(cfg["data_dir"].exists())

    def test_status_framing(self):
        from io import BytesIO
        for n in (0, 1, 127, 128, 500000):
            self.assertEqual(smoke.read_int(BytesIO(smoke.varint(n))), n)


if __name__ == "__main__":
    unittest.main()
