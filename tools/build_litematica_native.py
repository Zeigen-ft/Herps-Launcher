#!/usr/bin/env python3
"""Build the standalone Herps schematic guide as a deterministic source-only .hnmod."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import tomllib
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "native/litematica"
MIXINS = "4342a0bfbe71d4d14185528d64e496d6022f16a1"


def package() -> tuple[str, bytes]:
    lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
    mixin = tomllib.loads((SOURCE / "horizon-mixin.toml").read_text(encoding="utf-8"))
    if mixin["compatibility"]["horizon_revision"] != lock["commit"]:
        raise ValueError("Update and retest the native injections against the pinned game")
    identity = mixin["mod"]["id"]
    version = mixin["mod"]["version"]
    manifest = {"schema": 1, "id": identity, "version": version, "game": lock["minecraft_version"],
                "horizon": lock["commit"], "mixins": MIXINS}
    # This mod targets game functions as well as named hooks, so it needs the
    # exact source revision and does not advertise hooks-only compatibility.
    members = {"horizon-native.json": json.dumps(manifest, indent=2) + "\n"}
    prefix = f"mixins/{identity}/"
    names = {"horizon-mixin.toml", "README.md"}
    names.update(item["helper"] for item in mixin["injection"])
    names.update(item["source"] for item in mixin["module"])
    for name in sorted(names):
        if Path(name).name != name or (SOURCE / name).is_symlink():
            raise ValueError("Invalid native module path")
        members[prefix + name] = (SOURCE / name).read_text(encoding="utf-8")
    members[prefix + "LICENSE.txt"] = (ROOT / "licenses/Horizon-LICENSE.txt").read_text(encoding="utf-8")
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        for name, contents in members.items():
            info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, contents.encode("utf-8"))
    return f"Herps-Litematica-{version}.hnmod", data.getvalue()


def build(output: Path) -> Path:
    name, data = package()
    output.mkdir(parents=True, exist_ok=True)
    path = output / name
    if path.is_symlink():
        raise ValueError("Refusing a linked output")
    if not path.exists() or path.read_bytes() != data:
        with path.open("xb") as target:
            target.write(data)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/native")
    result = build(parser.parse_args().output)
    print(hashlib.sha256(result.read_bytes()).hexdigest(), result)
