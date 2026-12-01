"""Run the isolated type-comparison microbenchmark without building the game or loading a world."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from profile import ROOT

sys.path.insert(0, str(ROOT / "tools"))
from prepare_upstream import apply_patch

path = "crates/horizon-client/src/game/perf_server.rs"
manifest = json.loads((ROOT / "patches/upstream.json").read_bytes())
row, = [r for r in manifest["files"] if r["path"] == path and r["before_sha256"] is None]
source = apply_patch(b"", (ROOT / "patches" / row["patch"]).read_bytes(), path, True)
if hashlib.sha256(source).hexdigest() != row["after_sha256"]:
    sys.exit("Profile source checksum mismatch")
cache = ROOT / ".cache/perf-micro"
cache.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=cache) as temporary:
    folder = Path(temporary)
    (folder / "perf_server.rs").write_bytes(source)
    (folder / "main.rs").write_text("mod perf_server;\n")
    exe = folder / ("micro.exe" if os.name == "nt" else "micro")
    subprocess.run(["rustc", "--edition=2024", "-O", "--test", "-A", "dead_code", str(folder / "main.rs"),
                    "-o", str(exe)], cwd=ROOT, check=True)
    subprocess.run([exe, "--ignored", "--nocapture", "measure_type_comparisons"], check=True)
