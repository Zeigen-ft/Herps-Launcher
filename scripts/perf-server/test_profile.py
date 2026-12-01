import argparse
from pathlib import Path
import tempfile
import unittest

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
        self.assertEqual(cfg["data_dir"], self.args.config.parent / "my world data")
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

    def test_status_framing(self):
        from io import BytesIO
        for n in (0, 1, 127, 128, 500000):
            self.assertEqual(smoke.read_int(BytesIO(smoke.varint(n))), n)


if __name__ == "__main__":
    unittest.main()
