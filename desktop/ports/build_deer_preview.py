"""Build a private AdventureZ development pack for the --deer engine only."""
import argparse
import gzip
import json
import hashlib
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

import nbtlib as n

from build_content import ADVENTURE, adventure, write
from encounters import dump

LOOT = "data/adventurez/loot_table/entities/deer.json"
SOUND_EVENTS = ("deer_idle", "deer_hurt", "deer_death", "baby_deer_idle", "baby_deer_hurt")
SOUND_MAP = "assets/adventurez/sounds.json"


def copy_deer_sounds(jar, folder):
    original = json.loads(jar.read(SOUND_MAP))
    sound_map = {name: original[name] for name in SOUND_EVENTS}
    for event in sound_map.values():
        for sound in event["sounds"]:
            if not isinstance(sound, str) or not sound.startswith("adventurez:deer/"):
                raise ValueError("Unexpected deer audio mapping")
            name = sound.removeprefix("adventurez:deer/")
            if not name or not name.replace("_", "").isalnum():
                raise ValueError("Unsafe deer audio resource")
            member = f"assets/adventurez/sounds/deer/{name}.ogg"
            data = jar.read(member)
            if not data.startswith(b"OggS"):
                raise ValueError("Invalid deer audio data")
            write(folder / member, data)
    write(folder / SOUND_MAP, sound_map)


def convert_templates(folder):
    root = folder / "data/adventurez/structure"
    for name, expected in (("deer.nbt", 2), ("practice/deer.nbt", 1)):
        path = root / name
        template = n.load(path)
        if len(template["entities"]) != expected:
            raise ValueError(f"Unexpected deer count in {name}")
        for entity in template["entities"]:
            tag = entity["nbt"]
            if tag["id"] != "minecraft:cow" or tag["CustomName"] != "Deer (stand-in)":
                raise ValueError(f"Unexpected stand-in in {name}")
            # Drop the placeholder name, reward equipment and attribute overrides.
            entity["nbt"] = n.Compound(id=n.String("adventurez:deer"), PersistenceRequired=n.Byte(1))
        write(path, gzip.compress(dump(template), mtime=0))


def convert_loot(table):
    """Translate the pinned JAR's legacy functions and nested conditions."""
    table["random_sequence"] = "adventurez:entities/deer"
    for pool in table["pools"]:
        for entry in pool["entries"]:
            modifiers = entry.pop("functions")
            for modifier in modifiers:
                modifier["type"] = modifier.pop("function")
                if "conditions" in modifier:
                    modifier["condition"] = modifier.pop("conditions")
                    for condition in modifier["condition"]:
                        condition["type"] = condition.pop("condition")
                        for term in condition["terms"]:
                            term["type"] = term.pop("condition")
                            term["predicate"] = {"minecraft:" + k: v for k, v in term["predicate"].items()}
            entry["modifier"] = modifiers
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("adventure", "backend", "tool", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    with args.adventure.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ADVENTURE:
            parser.error("Requires the reviewed AdventureZ 1.6.2 build")
    args.output.mkdir(parents=True, exist_ok=False)
    folder = adventure(args.adventure, args.output, args.backend.resolve())
    convert_templates(folder)
    # EffectInit in the reviewed 1.6.2 archive. Join the ordinary mod registry.
    write(folder / "data/adventurez/horizon/mob_effect/blackstoned_heart.json",
          {"category": "beneficial", "color": 3481390})
    if not (folder / "data/adventurez/horizon/item/raw_venison.json").is_file():
        raise ValueError("Missing venison item")
    with ZipFile(args.adventure) as jar:
        table = json.loads(jar.read(LOOT))
        write(folder / LOOT, convert_loot(table))
        copy_deer_sounds(jar, folder)
    tool = args.tool.resolve()
    subprocess.run([tool, "build"], cwd=folder, check=True)
    package = folder / "target/horizon-mod/adventurez.hmod"
    subprocess.run([tool, "check", package], check=True)
    shutil.copyfile(package, args.output / "adventurez-deer-preview.hmod")


if __name__ == "__main__":
    main()
