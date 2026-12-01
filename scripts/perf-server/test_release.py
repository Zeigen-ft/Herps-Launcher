"""Exercise the normal release build and native EULA gate, without game assets or accepting the EULA."""
import os
from pathlib import Path
import subprocess
import struct
import tempfile
import unittest

from profile import ROOT, release_binary
from herps_launcher.perf_server import supports_private_bind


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
            binary = release_binary(ROOT)
            self.assertTrue(supports_private_bind(binary))
            if os.name == "nt":
                # IMAGE_OPTIONAL_HEADER64.SizeOfStackReserve is at offset 72.
                # This locally built server uses the MSVC runtime supplied with the build tools.
                with binary.open("rb") as exe:
                    self.assertEqual(exe.read(2), b"MZ")
                    exe.seek(0x3c)
                    pe = struct.unpack("<I", exe.read(4))[0]
                    exe.seek(pe)
                    self.assertEqual(exe.read(6), b"PE\0\0\x64\x86")
                    optional = pe + 24
                    exe.seek(optional)
                    self.assertEqual(struct.unpack("<H", exe.read(2))[0], 0x20b)
                    exe.seek(optional + 72)
                    self.assertGreaterEqual(struct.unpack("<Q", exe.read(8))[0], 16 * 1024 * 1024)
            data = directory / "server data"
            self.assertIn("eula=false", (data / "eula.txt").read_text())
            self.assertTrue((data / "server.properties").is_file())
            self.assertFalse((data / "world/level.dat").exists())


if __name__ == "__main__":
    unittest.main()
