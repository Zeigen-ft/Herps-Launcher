"""Exercise the normal release build and native EULA gate, without game assets or accepting the EULA."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from profile import ROOT, TARGET


class ReleaseEntrypoint(unittest.TestCase):
    def test_clean_release_starts_in_the_selected_directory(self):
        with tempfile.TemporaryDirectory(prefix="herps-release-") as tmp:
            directory = Path(tmp)
            config = directory / "config.toml"
            (directory / "resources").mkdir()
            config.write_text('resources = "resources"\ndata_dir = "server data"\n')
            wrapper = ROOT / "scripts/perf-server"
            cmd = (["pwsh", "-NoProfile", "-File", str(wrapper / "run.ps1")] if os.name == "nt"
                   else [str(wrapper / "run.sh")])
            proc = subprocess.run([*cmd, "--offline", "--config", str(config)], cwd=directory,
                                  stdout=subprocess.PIPE, text=True, check=True)
            self.assertIn("You need to agree to the EULA", proc.stdout)
            if os.name == "nt":
                sys.path.insert(0, str(ROOT / "tools"))
                from package_windows import MIN_CLIENT_STACK_RESERVE, inspect_pe
                binary = TARGET / "release" / "horizon-client.exe"
                self.assertGreaterEqual(inspect_pe(binary.read_bytes())["stack_reserve_bytes"], MIN_CLIENT_STACK_RESERVE)
            data = directory / "server data"
            self.assertIn("eula=false", (data / "eula.txt").read_text())
            self.assertTrue((data / "server.properties").is_file())
            self.assertFalse((data / "world/level.dat").exists())


if __name__ == "__main__":
    unittest.main()
