"""Apply the reviewed guide to a disposable copy of the pinned RC1 client."""
from pathlib import Path
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from herps_launcher.core import inspect_mod, stage_native_mod, stage_native_source
from tools.build_litematica_native import package


def stage(source, work, tool):
    name, expected = package()
    archive = ROOT / "downloads" / name
    if archive.read_bytes() != expected:
        raise ValueError("Schematic bundle differs from source")
    work.mkdir(parents=True)
    stage_native_mod(inspect_mod(archive), work / "mods")
    staging = stage_native_source(source, work)
    engine = work / "engine"
    subprocess.run([tool, "apply", "--workspace", staging, "--mods", work / "mods", "--out", engine], check=True)
    def dependencies(folder):
        return {(p["name"], p["version"], p["source"], p.get("checksum"))
                for p in tomllib.loads((folder / "Cargo.lock").read_text(encoding="utf-8"))["package"]
                if "source" in p}
    if not dependencies(engine) <= dependencies(source):
        raise ValueError("Unexpected dependencies in transformed client")


if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
