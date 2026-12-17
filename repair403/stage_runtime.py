"""Create a new local test bundle. Never edit an installed profile or lock."""
from pathlib import Path
import argparse
import json
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"desktop"))
from herps_launcher import core, preview_runtime as runtime


def stage(binary, target, output):
    api = json.loads(subprocess.check_output([str(binary.resolve()), "--launch-api"], timeout=60))
    if api["minecraft"] != core.GAME:
        raise ValueError("Unexpected game version")
    output.mkdir(parents=True, exist_ok=False)
    staged = output / runtime.filename(target)
    shutil.copy2(binary, staged)
    data = runtime.receipt(staged, target)
    core.json_write(output / "runtime.json", data)
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    target = "x86_64-unknown-linux-gnu" if sys.platform == "linux" and core.platform.machine() == "x86_64" else core.target()
    stage(args.binary, target, args.output)
