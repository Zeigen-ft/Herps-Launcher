"""Rebuild the Windows desktop around the checksum-pinned multiplayer RC1 payload."""
import argparse
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.package_herps import Installation, copy_documentation, digest, pyinstaller_command, run, smoke, target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--litematica", type=Path, help="Verified Windows RC1 native guide artifact")
    payload = parser.parse_args().litematica
    base = ROOT / "base" / "Herps Launcher"
    helpers = base / "_internal"
    Installation.inspect(base / "game" / "Herspers-Minecraft")
    output = ROOT / "dist" / "portable"
    build = ROOT / ".cache" / "host-ui"
    build.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True)
    command = pyinstaller_command(output, build, helpers / "herps-host.exe",
                                  helpers / "horizon-port-pack.exe", target())
    if payload:
        from tools.build_litematica_native import package
        mod_name, expected = package()
        if (payload / mod_name).read_bytes() != expected:
            raise ValueError("Prebuilt guide source does not match this release")
        binary = payload / "horizon-client.exe"
        if digest(binary) == digest(base / "game/Herspers-Minecraft/bin/horizon-client.exe"):
            raise ValueError("Stock client supplied instead of the native schematic build")
        (build / "herps_litematica_payload.py").write_text(
            f'SHA256 = "{digest(binary)}"\n', encoding="ascii")
        command[-1:-1] = ["--paths", build, "--hidden-import", "herps_litematica_payload"]
    run(command, cwd=ROOT)
    folder = output / "Herps Launcher"
    for name in ("game", "engine-source"):
        shutil.copytree(base / name, folder / name)
    copy_documentation(output)
    if payload:
        dest = folder / "litematica"
        dest.mkdir()
        shutil.copy2(binary, dest)
        shutil.copy2(payload / mod_name, dest)
        shutil.copy2(ROOT / "native/litematica/README.md", output / "LITEMATICA.txt")
        from tools.build_litematica import build as build_viewer
        build_viewer(dest)
        shutil.copy2(ROOT / "docs/HERPS-3.md", output / "START-HERE.txt")
    felled = ROOT / "felled"
    if felled.is_dir():
        Installation.inspect(felled)
        shutil.copytree(felled, folder / "felled/Herspers-Minecraft")
    server = ROOT / "optimized"
    if server.is_dir():
        if not (server / "OPTIMIZED-SERVER.txt").is_file():
            raise ValueError("Missing performance server marker")
        Installation.inspect(server)
        shutil.copytree(server, folder / "performance-server")
    report = smoke(folder / "Herps Launcher.exe", output.parent)
    if felled.is_dir() and not report.get("felled_verified"):
        raise ValueError("Frozen launcher did not validate the bundled Felled runtime")
    if payload and not report.get("litematica_verified"):
        raise ValueError("Frozen launcher did not select the verified schematic client")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"::error::{error}")
        raise
