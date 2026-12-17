"""Static checks for reviewed inputs. Never load an imported class or run its code."""
import argparse
import csv
import json
from pathlib import Path
from zipfile import ZipFile

from herps_launcher.core import digest
from herps_launcher.javamods.metadata import inspect_jar
from .conversion.class_model import methods, instructions

ROOT = Path(__file__).resolve().parent
BOSSES = {"netherite_monstrosity", "ender_guardian", "ignis", "the_harbinger",
          "the_leviathan", "ancient_remnant", "maledictus", "scylla"}


def inventory():
    with (ROOT / "cataclysm/entities.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    ids = {row["registered_id"] for row in rows}
    if len(rows) != 103 or len(ids) != len(rows) or not {"cataclysm:" + k for k in BOSSES} <= ids:
        raise ValueError("Cataclysm registration inventory mismatch")
    attributes = json.loads((ROOT / "attributes.json").read_text(encoding="utf8"))
    for row in rows:
        key = row["registered_id"].removeprefix("cataclysm:")
        row.update(priority_boss=key in BOSSES, attribute_record=key in attributes,
                   native="partial" if key == "coral_golem" else "missing")
    return rows


def deer_step(raw):
    code = list(instructions(methods(raw), "playStepSound",
        "(Lnet/minecraft/core/BlockPos;Lnet/minecraft/world/level/block/state/BlockState;)V"))
    expected = [
        ("load", 0),
        ("getstatic", ("net/minecraft/sounds/SoundEvents", "WOLF_STEP", "Lnet/minecraft/core/Holder$Reference;")),
        ("virtual", ("net/minecraft/core/Holder$Reference", "value", "()Ljava/lang/Object;")),
        ("checkcast", "net/minecraft/sounds/SoundEvent"),
        ("constant", 0.15000000596046448), ("constant", 1.0),
        ("virtual", ("net/adventurez/entity/DeerEntity", "playSound", "(Lnet/minecraft/sounds/SoundEvent;FF)V")),
        ("return", None)]
    if [(op, arg) for _, op, arg in code] != expected:
        raise ValueError("Unexpected deer step sound implementation")
    return "entity.wolf.step", 0.15, 1.0


def audit(path):
    pins = json.loads((ROOT.parent / "docs/porting/source-requirements.json").read_text(encoding="utf8"))
    sha = digest(path)
    pin = next((p for p in pins if p["sha256"] == sha), None)
    if not pin:
        raise ValueError("Unknown source archive digest")
    # The pinned 3.33 distribution expands to 96,665,055 bytes. Never raise
    # the general launcher limit or let a mutable descriptor expand this exception.
    if sha == "371956d0c2e3b56729ee93b955e936875d210e372fe734cdb74326d89ef79875":
        from herps_launcher.javamods.metadata import _inspect
        m = _inspect(path, [96_665_055, 4236], 0)
        if m.sha256 != sha or m.unreadable_classes:
            raise ValueError("Unexpected Cataclysm archive or class data")
    else:
        m = inspect_jar(path)
    if (m.mod_id, m.version, m.loader, m.required_dependencies) != (
            pin["id"], pin["version"], pin["loader"], pin["required"]):
        raise ValueError("Source metadata differs from the pinned descriptor")
    report = dict(pin=pin, classes=m.class_count)
    with ZipFile(path) as z:
        if m.mod_id == "adventurez":
            report["step"] = deer_step(z.read("net/adventurez/entity/DeerEntity.class"))
        if m.mod_id == "cataclysm":
            if m.class_count != 1313:
                raise ValueError("Expected 1,313 Cataclysm class files")
            files = set(z.namelist())
            for row in inventory():
                key = row["registered_id"].split(":")[1]
                has_loot = f"data/cataclysm/loot_table/entities/{key}.json" in files
                if (row["java_type"].replace(".", "/") + ".class" not in files
                        or has_loot != (row["same_name_loot_table"] == "True")):
                    raise ValueError(f"Review class and loot evidence for {key}")
            report["registered_classes_checked"] = 103
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="+", type=Path)
    print(json.dumps([audit(p) for p in parser.parse_args().archives], indent=2))
