"""Rebuild the Windows desktop around the checksum-pinned multiplayer RC1 payload."""
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.package_herps import Installation, pyinstaller_command, run, smoke, target


def main():
    base = ROOT / "base" / "Herps Launcher"
    helpers = base / "_internal"
    Installation.inspect(base / "game" / "Herspers-Minecraft")
    output = ROOT / "dist" / "portable"
    build = ROOT / ".cache" / "host-ui"
    build.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True)
    run(pyinstaller_command(output, build, helpers / "herps-host.exe",
                            helpers / "horizon-port-pack.exe", target()), cwd=ROOT)
    folder = output / "Herps Launcher"
    for name in ("game", "engine-source"):
        shutil.copytree(base / name, folder / name)
    for file in base.parent.iterdir():
        if file.is_file() and file.suffix.lower() in (".txt", ".md"):
            shutil.copy2(file, output)
    smoke(folder / "Herps Launcher.exe", output.parent)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"::error::{error}")
        raise
