"""Build verified local model and package pairs without touching launcher data."""
import argparse
import json

from herps_launcher.core import inspect_mod
from herps_launcher.port_lock import build_lock, LOCK_NAME
from hashlib import file_digest
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .conversion.java_model import ENTITY, GIDDY, REINFORCED, coral, convert_java

ROOT = Path(__file__).resolve().parent
SPECS = {
    "adventure": ("deer", ENTITY, "adventurez-deer-preview.hmod"),
    "stalwart": ("giddy", GIDDY, "stalwart-giddy-preview.hmod"),
    "cataclysm": ("coral", coral.ENTITY, "coral-preview.hmod"),
}


def build(output, inputs, tool, backend=None, *, vantage=None, full_cataclysm=False):
    output = Path(output).absolute()
    if not inputs or output.exists() or output.is_symlink():
        raise ValueError("Choose at least one source and a new output directory")
    if "adventure" in inputs and not backend:
        raise ValueError("AdventureZ requires the pinned horizon-port-pack")
    if full_cataclysm and ("cataclysm" not in inputs or not backend or not Path(inputs["cataclysm"]).is_file()):
        raise ValueError("Full Cataclysm requires the pinned JAR and port-pack backend")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        result = Path(tmp) / "result"
        models = result / "models"
        models.mkdir(parents=True)
        packages = result / "packages"
        packages.mkdir()
        for key, source in inputs.items():
            name, model, package = SPECS[key]
            convert_java(source, models / name, model_id=model)
            if key == "stalwart":
                convert_java(source, models / "reinforced", model_id=REINFORCED)
            stage = Path(tmp) / name
            cmd = [sys.executable, ROOT / f"build_{name}_preview.py",
                   "--tool", tool, "--output", stage]
            if key != "cataclysm":
                cmd.extend([f"--{key}", source])
            if key == "adventure":
                cmd.extend(["--backend", backend])
            if key == "cataclysm" and full_cataclysm:
                from .source_audit import audit
                audit(source)
                from .conversion.boss_defaults import verify as verify_defaults
                verify_defaults(source)
                from .conversion.boss_models import convert as convert_bosses
                convert_bosses(source, models)
                cmd = [sys.executable, ROOT / "build_cataclysm.py", "--native-coral",
                       "--tool", tool, "--output", stage, "--backend", backend, "--jar", source]
                package = "cataclysm.hmod"
            subprocess.run(cmd, check=True)
            shutil.copyfile(stage / package, packages / package)
        if vantage is not None:
            target = packages / "vantage_hud.hmod"
            shutil.copyfile(vantage, target)
            mod = inspect_mod(target)
            if (mod.id, mod.version, mod.metadata.get("side", "client"), mod.metadata["api"]) != (
                    "vantage_hud", "0.2.0", "client", "0.1"):
                raise ValueError("Expected the Vantage 0.2.0 client package")
        paths = sorted(packages.glob("*.hmod"))
        lock = build_lock(paths, {inspect_mod(path).id: {} for path in paths})
        (packages / LOCK_NAME).write_text(json.dumps(lock, indent=2) + "\n", encoding="utf8")
        with (result / "SHA256SUMS").open("w", encoding="utf-8") as sums:
            for path in sorted(result.rglob("*")):
                if path.is_file() and path.name != "SHA256SUMS":
                    with path.open("rb") as stream:
                        digest = file_digest(stream, "sha256").hexdigest()
                    print(digest, path.relative_to(result).as_posix(), sep="  ", file=sums)
        result.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in SPECS:
        parser.add_argument("--" + key, type=Path)
    parser.add_argument("--tool", default=shutil.which("cargo-horizon-mod"))
    parser.add_argument("--backend", default=shutil.which("horizon-port-pack"))
    parser.add_argument("--vantage", type=Path, help="Reviewed prebuilt Vantage .hmod")
    parser.add_argument("--full-cataclysm", action="store_true", help="Use the pinned full archive converter")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.tool:
        parser.error("Supply --tool or install the pinned cargo-horizon-mod")
    build(args.output, {k: getattr(args, k) for k in SPECS if getattr(args, k)}, args.tool, args.backend, vantage=args.vantage, full_cataclysm=args.full_cataclysm)
    print("Private packages and models built. Keep this directory local.")
