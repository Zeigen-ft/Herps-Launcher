"""Read the pinned default settings without loading Java classes."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
from zipfile import ZipFile

from .class_model import methods, instructions
from .coral_model import JAR_HASH, JAR_BYTES, PREFIX

REFERENCE = Path(__file__).resolve().parents[2] / "native/bosses/defaults.json"
BOSSES = {
    "ender_guardian": ("EnderGuardian", "GUARDIAN_FALLEN"),
    "netherite_monstrosity": ("NetheriteMonstrosity", None),
    "ignis": ("Ignis", "IGNIS_DEATH"),
    "the_harbinger": ("Harbinger", "DEATH_ANIMATION"),
    "the_leviathan": ("Leviathan", "LEVIATHAN_DEATH"),
    "ancient_remnant": ("AncientRemnant", None),
    "maledictus": ("Maledictus", None),
    "scylla": ("Scylla", None),
}


def death_duration(entity, field):
    if field is None:
        code = entity["code"][b"deathtimer", b"()I"]
        if code[-1] != 172 or (code[0], len(code)) not in ((16, 3), (17, 4)):
            raise ValueError("Unexpected death timer")
        return int.from_bytes(code[1:-1], "big", signed=True)
    values = []
    previous = []
    for _, op, v in instructions(entity, "<clinit>", "()V", class_literals=True):
        if op == "putstatic" and v[1] == field:
            if previous[-1][0] != "static" or previous[-1][1][1] != "create" or previous[-2][0] != "constant":
                raise ValueError("Unexpected animation declaration")
            values.append(previous[-2][1])
            break
        previous.append((op, v))
    if len(values) != 1:
        raise ValueError("Missing death animation")
    return values[0]


def extract(source):
    result = {}
    with Path(source).open("rb") as stream:
        if stream.seek(0, 2) != JAR_BYTES:
            raise ValueError("Expected pinned 3.33 archive")
        stream.seek(0)
        if file_digest(stream, "sha256").hexdigest() != JAR_HASH:
            raise ValueError("Expected pinned 3.33 archive")
        with ZipFile(stream) as z:
            for key, (config, death) in BOSSES.items():
                cls = PREFIX + "config/CMCommonConfig$" + config
                data = methods(z.read(cls + ".class"))
                settings = {}
                last = None
                for _, op, arg in instructions(data, "<clinit>", "()V"):
                    if op == "putstatic":
                        if arg[0] != cls or last is None:
                            raise ValueError("Unexpected config initializer " + key)
                        settings[arg[1]] = last
                    last = arg if op == "constant" else None
                suffix = "/" + key.title() + "_Entity.class"
                candidates = [n for n in z.namelist() if n.startswith(PREFIX + "entity/") and n.endswith(suffix)]
                if len(candidates) != 1:
                    raise ValueError("Ambiguous entity class " + key)
                entity = methods(z.read(candidates[0]))
                parent = ("AnimationMonster/BossMonsters/LLibrary_Boss_Monster" if death else
                          "InternalAnimationMonster/IABossMonsters/IABoss_monster")
                base = methods(z.read(PREFIX + "entity/" + parent + ".class"))
                timer = (b"HealCooldown", b"()I")
                raw = entity["code"].get(timer, base["code"][timer])
                if len(raw) != 4 or raw[0] != 17 or raw[-1] != 172:
                    raise ValueError("Unexpected heal cooldown")
                settings["healCooldown"] = int.from_bytes(raw[1:3], "big")
                settings["deathTicks"] = death_duration(entity, death)
                result[key] = settings
    return result


def verify(source):
    actual = extract(source)
    if actual != json.loads(REFERENCE.read_bytes()):
        raise ValueError("Boss settings differ from pinned reference")
    print(f"Verified {sum(map(len, actual.values()))} settings for {len(actual)} bosses")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    verify(parser.parse_args().source)
