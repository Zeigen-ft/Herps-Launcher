from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from herps_launcher import core, preview_runtime
from tools.check_engine_startup import check
import json

folder=Path("dist")
original=folder/"Herps-Preview-3.1.0-x86_64-pc-windows-msvc.zip"
package=folder/"Herps-Engine-3.1.0-R21-Armor-Windows-x64.zip"
with TemporaryDirectory() as tmp, ZipFile(original) as archive:
    if sorted(archive.namelist()) != ["horizon-client.exe", "runtime.json"] or archive.testzip():
        raise ValueError("Bad archive")
    archive.extractall(tmp)
    binary, manifest=preview_runtime.inspect_runtime(Path(tmp)/"runtime.json")
    if manifest["abi"] != "herps-3.1-round19-v1":
        raise ValueError("Wrong ABI")
    print(json.dumps(check(binary, manifest["sha256"])))
from bundle_armor import append
append(original)
with ZipFile(original) as package_zip:
    if package_zip.testzip() or len(package_zip.namelist()) != 5:
        raise ValueError("Invalid final package")
original.rename(package)
(folder/"armor-engine.sha256").write_bytes(f"{core.digest(package)}  {package.name}\n".encode())
