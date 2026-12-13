"""Rebuild the 3.0 Mac launcher using the matching, pinned RC1 game and helpers."""
from pathlib import Path
import platform
import plistlib
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from herps_launcher import __version__
from herps_launcher.core import Installation, target
from tools.build_litematica import build as build_viewer
from tools.package_herps import copy_documentation, pyinstaller_command, run, smoke
from tools.verify_herps_dmg import verify


def main(mount):
    arch = platform.machine()
    label = {"arm64": "Apple-Silicon", "x86_64": "Intel"}[arch]
    base = mount / "Herps Launcher.app/Contents/Frameworks"
    game = mount / "Herspers Minecraft.app"
    installation = Installation.inspect(game)
    for binary in (installation.binary("horizon-client"), base / "herps-host", base / "horizon-port-pack"):
        run(["lipo", binary, "-verify_arch", arch])
    work = ROOT / ".cache/mac-v3"
    work.mkdir(parents=True)
    output = work / "volume"
    command = pyinstaller_command(work / "dist", work, base / "herps-host", base / "horizon-port-pack", target())
    run(command, cwd=ROOT)
    output.mkdir()
    app = output / "Herps Launcher.app"
    shutil.move(work / "dist" / app.name, app)
    info = app / "Contents/Info.plist"
    metadata = plistlib.loads(info.read_bytes())
    metadata.update(CFBundleVersion=__version__, CFBundleShortVersionString=__version__)
    info.write_bytes(plistlib.dumps(metadata))
    run(["codesign", "--force", "--sign", "-", app])
    run(["ditto", game, output / game.name])
    run(["ditto", mount / "engine-source", output / "engine-source"])
    if not (output / "engine-source/.herspers-prepared.json").is_file():
        raise ValueError("Prepared engine source missing")
    copy_documentation(output)
    shutil.copyfile(ROOT / "docs/HERPS-3-MAC.md", output / "START-HERE.txt")
    build_viewer(output)
    smoke(app / "Contents/MacOS/Herps Launcher", work)
    image = ROOT / f"Herps-Launcher-{__version__}-macOS-{label}.dmg"
    run(["hdiutil", "create", "-volname", "Herps Launcher 3", "-srcfolder", output, "-format", "UDZO", image])
    verify(image, work / "verification", arch)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
