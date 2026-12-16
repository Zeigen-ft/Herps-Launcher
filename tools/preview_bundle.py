"""Bundle a freshly built native staged client on its matching build runner."""
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED
from herps_launcher import core, preview_runtime as runtime


def bundle(folder, output):
    triple = core.target()
    binary = folder / runtime.filename(triple)
    manifest = runtime.receipt(binary, triple)
    output.mkdir(parents=True, exist_ok=True)
    package = output / f"Herps-Preview-3.1.0-{triple}.zip"
    import json
    with ZipFile(package, "x", compression=ZIP_DEFLATED) as z:
        z.write(binary, binary.name)
        z.writestr("runtime.json", json.dumps(manifest, indent=2))
    core.json_write(folder / "runtime.json", manifest)
    print("Engine SHA-256", manifest["sha256"])
    print("Bundle SHA-256", core.digest(package))
    return package


if __name__ == "__main__":
    bundle(Path(sys.argv[1]), Path(sys.argv[2]))
