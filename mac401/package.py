"""Assemble one self-contained Herps 4.0.4 app and verify the released disk image."""
import json
import os
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))
from herps_launcher import __version__, core, preview_runtime


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def sign(app):
    run("codesign", "--force", "--sign", "-", "--timestamp=none", app)
    run("codesign", "--verify", "--deep", "--strict", app)


def assemble(volume):
    app = volume / "Herps Launcher.app"
    contents = app / "Contents"
    resources = contents / "Resources"
    resources.mkdir(parents=True)
    executable = contents / "MacOS/Herps Launcher"
    executable.parent.mkdir()
    run("clang", "-Wall", "-O2", "mac401/start.c", "-o", executable)
    info = dict(CFBundleIdentifier="io.herspers.herps-launcher", CFBundleExecutable=app.stem,
                CFBundleName=app.stem, CFBundlePackageType="APPL", CFBundleIconFile="herps.icns",
                NSHighResolutionCapable=True, LSMinimumSystemVersion="15.0",
                CFBundleVersion=__version__, CFBundleShortVersionString=__version__)
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    shutil.copy2("mac401/herps.icns", resources)
    shutil.move("runtime", resources / "runtime")
    game = resources / "Herspers Minecraft.app"
    shutil.move(game.name, game)
    client = game / "Contents/MacOS/horizon-client"
    shutil.copy2("mac/horizon-client", client)
    metadata = game / "Contents/Resources/build-metadata.json"
    data = core.read_json(metadata)
    data["binaries_sha256"][client.name] = core.digest(client)
    data["engine_source"]["villager_patch_sha256"] = core.digest(Path("patches/villager-minecart.patch"))
    core.json_write(metadata, data)
    sign(game)
    core.Installation.inspect(game)

    launcher = resources / "launcher"
    shutil.copytree("desktop", launcher, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.exe"))
    shutil.copy2("mac401/mac_start.py", launcher)
    (launcher / ".cache").mkdir()
    shutil.move("targeted-content", launcher / ".cache/targeted-content")
    shutil.copy2("herps-host", launcher / ".cache")
    (launcher / "bin").mkdir()
    for tool in ("cargo-horizon-mod", "horizon-port-pack"):
        shutil.copy2(Path("preview") / tool, launcher / "bin")
    (launcher / "engine").mkdir()
    binary = launcher / "engine/horizon-client"
    shutil.copy2("preview/horizon-client", binary)
    receipt = preview_runtime.receipt(binary, core.target())
    core.json_write(binary.with_name("runtime.json"), receipt)
    (launcher / "herps_engine_payload.py").write_text(f'ENGINE_SHA="{receipt["sha256"]}"\n')
    for item in (executable, client, binary, launcher / ".cache/herps-host",
                 resources / "runtime/bin/python3", *list((launcher / "bin").iterdir())):
        run("lipo", item, "-verify_arch", platform.machine())
    shutil.copytree("licenses", resources / "licenses")
    shutil.copy2("LICENSE", resources)
    shutil.copytree("setup22/source", resources / "licenses/Vantage-source")
    shutil.copy2("mac401/START-HERE.txt", volume)
    assert not list(app.rglob("herps-armor.json"))
    sign(app)
    return app


def verify(image, name):
    run("hdiutil", "verify", image)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        mount = folder / "mount"
        copy = folder / "Installed Apps" / name
        run("hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, image)
        try:
            run("ditto", mount / name, copy)
        finally:
            run("hdiutil", "detach", mount)
        run("codesign", "--verify", "--deep", "--strict", copy)
        home = folder / "home"
        home.mkdir()
        run(copy / "Contents/MacOS/Herps Launcher", "--smoke-test", cwd=home, timeout=240,
            env=dict(HOME=str(home), PATH="/usr/bin:/bin", QT_QPA_PLATFORM="offscreen",
                     HORIZON_NO_AUDIO="1", LANG="en_US.UTF-8"))


if __name__ == "__main__":
    label = {"arm64": "Apple-Silicon", "x86_64": "Intel"}[platform.machine()]
    assert label == os.environ["LABEL"]
    volume = ROOT / "volume"
    app = assemble(volume)
    image = ROOT / f"Herps-Launcher-{__version__}-macOS-{label}.dmg"
    run("hdiutil", "create", "-volname", "Herps Launcher 4", "-srcfolder", volume, "-format", "UDZO", image)
    verify(image, app.name)
    Path(label + ".sha256").write_text(core.digest(image) + "  " + image.name + "\n")
