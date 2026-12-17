"""Build an isolated, content-only Stalwart Dungeons preview from the pinned JAR."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

import nbtlib as n

from build_content import STALWART, stalwart, write
from encounters import dump

ID = "stalwart_dungeons:giddy_blaze"
REINFORCED = "stalwart_dungeons:reinforced_blaze"
SOURCE_LOOT = "data/stalwart_dungeons/loot_tables/entities/giddy_blaze.json"
TARGET_LOOT = "data/stalwart_dungeons/loot_table/entities/giddy_blaze.json"


def convert_giddy_loot(table):
    for pool in table["pools"]:
        for entry in pool["entries"]:
            modifiers = entry.pop("functions")
            for modifier in modifiers:
                if modifier.pop("function") != "set_count":
                    raise ValueError("Unsupported Giddy Blaze loot modifier")
                modifier["type"] = "minecraft:set_count"
                modifier["count"]["type"] = "minecraft:uniform"
            entry["modifier"] = modifiers
    return table


def convert_encounters(folder):
    replaced = 0

    def replace(entity):
        nonlocal replaced
        kind = {"Giddy Blaze (stand-in)": ID, "Reinforced Blaze (stand-in)": REINFORCED}.get(entity.get("CustomName"))
        if entity.get("id") == "minecraft:blaze" and kind:
            target = n.Compound(id=n.String(kind))
            if "PersistenceRequired" in entity:
                target["PersistenceRequired"] = entity["PersistenceRequired"]
            replaced += 1
            return target
        return entity

    for path in sorted((folder / "data/stalwart_dungeons/structure").rglob("*.nbt")):
        doc = n.load(path)
        before = replaced
        for marker in doc.get("entities", []):
            marker["nbt"] = replace(marker["nbt"])
        for block in doc.get("blocks", []):
            nbt = block.get("nbt", {})
            if nbt.get("id") != "minecraft:mob_spawner":
                continue
            for payload in [nbt.get("SpawnData", {}), *(p["data"] for p in nbt.get("SpawnPotentials", []))]:
                if "entity" in payload:
                    payload["entity"] = replace(payload["entity"])
        if replaced != before:
            write(path, gzip.compress(dump(doc), mtime=0))
    if not replaced:
        raise ValueError("Giddy Blaze encounter marker is missing")
    return replaced


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("stalwart", "tool", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    with args.stalwart.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != STALWART:
            parser.error("Requires the reviewed Stalwart Dungeons 1.2.8 build")
    args.output.mkdir(parents=True, exist_ok=False)
    folder = stalwart(args.stalwart, args.output)
    print(f"Converted {convert_encounters(folder)} Stalwart encounter placements", flush=True)
    with ZipFile(args.stalwart) as jar:
        for mob in ("giddy_blaze", "reinforced_blaze"):
            source = SOURCE_LOOT.replace("giddy_blaze", mob)
            target = TARGET_LOOT.replace("giddy_blaze", mob)
            write(folder / target, convert_giddy_loot(json.loads(jar.read(source))))
    manifest = folder / "horizon-mod.toml"
    text = manifest.read_text(encoding="utf-8").replace("structures and crafting (partial)", "Giddy Blaze preview")
    text = text.replace("Original buildings with new placement rules, vanilla templates and no custom AI.",
                        "Experimental native Giddy and Reinforced Blazes. Requires the matching isolated Herps preview engine.")
    manifest.write_text(text, encoding="utf-8")
    tool = args.tool.resolve()
    subprocess.run([tool, "build"], cwd=folder, check=True)
    built = folder / "target/horizon-mod/stalwart_dungeons.hmod"
    subprocess.run([tool, "check", built], check=True)
    shutil.copyfile(built, args.output / "stalwart-giddy-preview.hmod")


if __name__ == "__main__":
    main()
