"""Build an asset-free Coral Golem encounter for the staged native engine."""
import argparse
from pathlib import Path
import shutil
import subprocess

from build_content import write
import encounters

FRAGMENT = "crystallized_coral_fragments"
LOOT = "loot_table/entities/coral_golem.json"


def add_loot(root):
    write(root / LOOT, {
        "type": "minecraft:entity",
        "random_sequence": "cataclysm:entities/coral_golem",
        "pools": [{"rolls": 1, "entries": [
            {"type": "minecraft:item", "name": f"cataclysm:{FRAGMENT}"}
        ]}],
    })


def standalone(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "horizon-mod.toml").write_text(
        'id = "cataclysm"\nname = "Coral Golem native test"\nversion = "3.33.0"\n'
        'api = "0.2"\nside = "both"\ncapabilities = ["registries"]\n'
        'description = "Requires the Round 4 native engine on both sides. Use a disposable profile."\n',
        encoding="utf-8")
    root = folder / "data/cataclysm"
    assets = folder / "assets/cataclysm"
    write(root / f"horizon/item/{FRAGMENT}.json", {"template": "minecraft:prismarine_crystals"})
    write(assets / f"items/{FRAGMENT}.json", {
        "model": {"type": "minecraft:model", "model": "minecraft:item/prismarine_crystals"}})
    write(assets / "lang/en_us.json", {
        "entity.cataclysm.coral_golem": "Coral Golem",
        f"item.cataclysm.{FRAGMENT}": "Crystallized Coral Fragments"})
    add_loot(root)
    encounters.practice(root, native_coral=True, only="coral_golem")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    tool = args.tool.resolve()
    folder = args.output / "coral"
    standalone(folder)
    subprocess.run([tool, "build"], cwd=folder, check=True)
    package = folder / "target/horizon-mod/cataclysm.hmod"
    subprocess.run([tool, "check", package], check=True)
    shutil.copy2(package, args.output / "coral-preview.hmod")


if __name__ == "__main__":
    main()
