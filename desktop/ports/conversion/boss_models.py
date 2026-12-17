"""Private Cataclysm 3.33 geometry with preview poses. No class loading or execution."""
from hashlib import file_digest, sha256
from pathlib import Path
from zipfile import ZipFile

from . import coral_model, java_model
from .class_model import methods
from .model import write_export

# Rust supplies normalized wind-up, contact, recovery and phase progress.
# The bone rotations below are original preview choreography, in degrees.
MODELS = {
    "ender_guardian": ("Ender_Guardian", "ender_guardian", 1,
        ("upperbody", "right_arm", "left_arm", "right_leg", "left_leg")),
    "netherite_monstrosity": ("Netherite_Monstrosity", "monstrosity/netherite_monstrosity", 1,
        ("upperbody", "rightarmjoint", "leftarmjoint", "lowerbody", "jaw")),
    "ignis": ("Ignis", "ignis/ignis_idle_0", 1,
        ("upperbody", "right_arm_joint", "left_arm_joint", "lowerbody", "shield_root")),
    "the_harbinger": ("The_Harbinger", "harbinger/the_harbinger", 2,
        ("mid", "righthead", "lefthead", "tail", "jaw")),
    "the_leviathan": ("The_Leviathan", "leviathan/the_leviathan", 1.75,
        ("Head", "UpperR_Tentacle", "UpperL_Tentacle", "Tail", "Tail2")),
    "ancient_remnant": ("Ancient_Remnant_Rework", "ancient_remnant/ancient_remnant", 1,
        ("neck1", "jaw", "tail1", "right_leg", "left_leg")),
    "maledictus": ("Maledictus", "maledictus/maledictus_armor", 1,
        ("body", "right_shoulder", "left_shoulder", "right_leg", "left_leg")),
    "scylla": ("Scylla", "scylla/scylla", 1.15,
        ("chest", "r_arm", "l_arm", "r_leg", "l_leg")),
}


def clips(key, parts):
    body, right, left, stride, opposite = parts
    aquatic = key == "the_leviathan"
    hover = key == "the_harbinger"
    def track(bone, axis, angles):
        return dict(bone=bone, rotation=[
            dict(time=i / (len(angles) - 1), value=[value if n == axis else 0 for n in range(3)])
            for i, value in enumerate(angles)])
    def cycle(name, tracks):
        return {"name": name, "seconds": 1, "loop": name in ("idle", "walk"), "tracks": tracks}
    idle = cycle("idle", [track(body, 0, [0, 3, 0, -3, 0]),
                          track(right, 2, [0, 4, 0, -4, 0]), track(left, 2, [0, -4, 0, 4, 0])])
    walk = cycle("walk", [track(stride, int(aquatic), [0, 24, 0, -24, 0]),
                          track(opposite, int(aquatic), [-12, -18, 12, 18, -12] if aquatic else [0, -24, 0, 24, 0]),
                          track(body, 2, [0, 4, 0, -4, 0])])
    if key == "ancient_remnant":
        limbs = [track(right, 0, [0, -32, 6, 2, 0]), track(left, 1, [0, 28, -30, -10, 0])]
    elif hover or aquatic:
        limbs = [track(right, 1, [0, 40, -16, -6, 0]), track(left, 1, [0, -40, 16, 6, 0])]
    else:
        limbs = [track(right, 0, [0, 95, 46, 13, 0]), track(left, 0, [0, 50, 85, 16, 0])]
    attack = cycle("attack", [track(body, 0, [0, 18, -24, -8, 0]), *limbs])
    phase = cycle("phase", [track(body, 0, [0, -12, 26, 10, 0]),
                            track(right, 2, [0, 8, 60, 38, 0]), track(left, 2, [0, -8, -60, -38, 0])])
    # The midpoint is synchronized to each host release, including repeated salvos.
    pitch, arm_axis, lift, reach, mirror = {
        "ender_guardian": (32, 0, 83, -22, 1),
        "netherite_monstrosity": (42, 2, 36, 13, -1),
        "ignis": (16, 0, 105, 46, 0.35),
        "the_harbinger": (12, 1, 55, -12, -1),
        "the_leviathan": (38, 1, 68, -22, -1),
        "ancient_remnant": (36, 0, -16, -48, 0),
        "maledictus": (23, 2, 42, 84, -1),
        "scylla": (21, 0, 122, 55, 0.4),
    }[key]
    pull = [0, lift, reach, reach / 2, 0]
    casting = cycle("cast", [track(body, 0, [0, pitch, -pitch, -pitch / 3, 0]),
                             track(right, arm_axis, pull),
                             track(left, arm_axis if mirror else 1,
                                   [a * mirror for a in pull] if mirror else [0, 32, -36, -12, 0])])
    return [idle, walk, attack, phase, casting]


def convert(source, models):
    source = Path(source)
    with source.open("rb") as stream:
        if source.stat().st_size != coral_model.JAR_BYTES or file_digest(stream, "sha256").hexdigest() != coral_model.JAR_HASH:
            raise ValueError("Expected pinned Cataclysm 3.33 archive")
        with ZipFile(stream) as jar:
            for key, (stem, texture, scale, joints) in MODELS.items():
                cls = coral_model.PREFIX + "client/model/entity/" + stem + "_Model"
                data = jar.read(cls + ".class")
                parsed = methods(data)
                if (b"<init>", b"()V") in parsed["code"]:
                    size, parts = coral_model.geometry(parsed, None, model_class=cls)
                else:
                    size, layer = java_model.geometry(parsed, None, neoforge=True)
                    parts = [(p.name, p.offset, p.rotation, parent, boxes) for p, parent, boxes in layer]
                    # The builder helper supplies a synthetic parent at Y=24. These
                    # layer definitions already position their roots at that height.
                    parts = [(name, (x, y-24, z), rot, parent, boxes)
                             for name, (x, y, z), rot, parent, boxes in parts]
                bones = java_model.bind_bones(parts)
                # Separate attachment passes must not render a second detached prop.
                hidden = {"scylla": {"anchor2", "chain_main"},
                          "maledictus": {"bow", "halberd"}}.get(key, set())
                for bone in bones:
                    if bone["parent"] in hidden:
                        hidden.add(bone["name"])
                bones = [b for b in bones if b["name"] not in hidden]
                if not set(joints) <= {b["name"] for b in bones}:
                    raise ValueError("Missing boss joint " + key)
                resource, path = java_model.texture_member("cataclysm", f"textures/entity/{texture}.png")
                png = jar.read(path)
                model = dict(schema=2, id="cataclysm:" + key, texture=resource, texture_size=size,
                             bones=bones, scale=scale, clips=clips(key, joints))
                report = dict(model=model["id"], bones=len(bones), cubes=sum(len(b["cubes"]) for b in bones),
                              inputs={cls: sha256(data).hexdigest(), path: sha256(png).hexdigest()},
                              unresolved=["Preview motion curves", "Additional texture passes and visibility conditions"])
                write_export(models / key, model, report, path, png)
