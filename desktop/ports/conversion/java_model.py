"""Opt-in, passive conversion of reviewed Java model inputs."""
import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import io
import json
import math
import zipfile
from pathlib import Path

from . import coral_model as coral
from .class_model import instructions, methods
from .model import LIMIT, archive, checkpoint, resource, vector, write_export

ENTITY = "adventurez:deer"
NAMESPACE = "adventurez"
MODEL = "net/adventurez/entity/model/DeerModel"
RENDERER = "net/adventurez/entity/render/DeerRenderer"
STATE = "Lnet/adventurez/entity/render/state/AdventureRenderState;"
JAR_HASH = "f88e8f763b989a5bda9e37d247a3f308b63f9b670ed03c22a15aeee4c03cfd03"
SAMPLES = {
    MODEL + ".class": "578935688ca403502f0da24390a3d8804d3060899d02f1fecfaae291d703835e",
    RENDERER + ".class": "f41f9e13242fa1d691e607a5e3b12f5d981f8161ea74ff4e1a09c40a3b9d4b81",
    "assets/adventurez/textures/entity/deer.png": "589467a07b24737f9bf0f6c184acf3ef9bccdf4f152edb94cb1cb90887dae55d",
}
GIDDY = "stalwart_dungeons:giddy_blaze"
GIDDY_NS = "stalwart_dungeons"
GIDDY_MODEL = "net/mcreator/stalwartdungeons/client/model/Modelgiddyblaze"
GIDDY_RENDERER = "net/mcreator/stalwartdungeons/client/renderer/GiddyBlazeRenderer"
GIDDY_JAR = "c0b967220e751629da248151a30d8d21f9cf3afc6c92da0aa8bd838a05f8fd7a"
GIDDY_SAMPLES = {
    GIDDY_MODEL + ".class": "a1bc125ffe9bad47308b5df5a5fc8338e87075f7153a0699e86ffd3ed73529cf",
    GIDDY_RENDERER + ".class": "9dbf10b3dc68ec4ae7a15a4f69239f86b1ced94cccf9150abd0446e18e1df766",
    "assets/stalwart_dungeons/textures/entities/giddy_blaze.png": "bfdce410e4974d42002b8d4682e548ca7db7c733cd2347f3f27ed30069ba547a",
    "assets/stalwart_dungeons/textures/giddy_blaze.png": "5552780c5db03f351c7dae517da39594fae3a83da202b6e4e8d496e5af754399",
}
REINFORCED = "stalwart_dungeons:reinforced_blaze"
R_MODEL = "net/mcreator/stalwartdungeons/client/model/Modelreinforcedblaze"
R_RENDERER = "net/mcreator/stalwartdungeons/client/renderer/ReinforcedBlazeRenderer"
R_SAMPLES = {
    R_MODEL + ".class": "4e4d049d46fcf67d4281eba0fb2f2168f75470e34185b3f6af166d57a7928c93",
    R_RENDERER + ".class": "1865f2a7cb324510042ac63a94704111414b1b0859ba50fe56db4b3cdd43b582",
    "assets/stalwart_dungeons/textures/entities/renforced_blaze.png": "693a4a0b056952ddb985879da93bf19d83b20f52bbba9e29931405db8be1a63d",
}
JAR_MODELS = {JAR_HASH: ENTITY, GIDDY_JAR: GIDDY, coral.JAR_HASH: coral.ENTITY}
SUPPORTED_MODELS = (ENTITY, GIDDY, coral.ENTITY, REINFORCED)
GEOM = "net/minecraft/client/model/geom/"
BUILDERS = GEOM + "builders/"
MESH, PART, CUBE, DEFORM, LAYER = (
    BUILDERS + name for name in ("MeshDefinition", "PartDefinition", "CubeListBuilder", "CubeDeformation", "LayerDefinition")
)
POSE = GEOM + "PartPose"
MODEL_PART = GEOM + "ModelPart"
ID = "Lnet/minecraft/resources/Identifier;"


def descriptor(*types):
    return "".join(f"L{kind};" for kind in types)


@dataclass
class Cubes:
    uv: tuple = (0, 0)
    values: list = field(default_factory=list)
    mirror: bool = False


@dataclass
class Part:
    name: str | None
    offset: tuple
    rotation: tuple = (0, 0, 0)


def geometry(parsed, cancel, *, forge=False, neoforge=False):
    """Recognize flat builder operations. Never dispatch a Java method."""
    stack, locals_, parts, names = [], {}, [], set()
    root = Part(None, (0, 24, 0))
    calls = {
        ("special", MESH, "<init>", "()V"): (1, "mesh"),
        ("virtual", MESH, "getRoot", f"(){descriptor(PART)}"): (1, "root"),
        ("static", CUBE, "create", f"(){descriptor(CUBE)}"): (0, "cubes"),
        ("virtual", CUBE, "texOffs", f"(II){descriptor(CUBE)}"): (3, "uv"),
        ("virtual", CUBE, "addBox", f"(FFFFFF){descriptor(CUBE)}"): (7, "box"),
        ("virtual", CUBE, "addBox", f"(FFFFFF{descriptor(DEFORM)}){descriptor(CUBE)}"): (8, "box"),
        ("special", DEFORM, "<init>", "(F)V"): (2, "deformation"),
        ("static", POSE, "offset", f"(FFF){descriptor(POSE)}"): (3, "offset"),
        ("static", POSE, "offsetAndRotation", f"(FFFFFF){descriptor(POSE)}"): (6, "offset"),
        ("virtual", PART, "addOrReplaceChild", f"(Ljava/lang/String;{descriptor(CUBE, POSE)}){descriptor(PART)}"): (4, "part"),
        ("static", LAYER, "create", f"({descriptor(MESH)}II){descriptor(LAYER)}"): (3, "layer"),
    }
    entry = "getTexturedModelData"
    if neoforge:
        entry = "createBodyLayer"
        calls[("virtual", CUBE, "mirror", f"(){descriptor(CUBE)}")] = (1, "mirror_on")
        calls[("virtual", CUBE, "mirror", f"(Z){descriptor(CUBE)}")] = (2, "mirror")
    if forge:
        entry = "createBodyLayer"
        names_by_signature = {
            (MESH, "getRoot"): "m_171576_", (CUBE, "create"): "m_171558_",
            (CUBE, "texOffs"): "m_171514_", (CUBE, "addBox"): "m_171488_",
            (POSE, "offset"): "m_171419_", (POSE, "offsetAndRotation"): "m_171423_",
            (PART, "addOrReplaceChild"): "m_171599_", (LAYER, "create"): "m_171565_",
        }
        calls = {(op, owner, names_by_signature.get((owner, name), name), desc): action
                 for (op, owner, name, desc), action in calls.items()}
        calls[("virtual", CUBE, "m_171480_", f"(){descriptor(CUBE)}")] = (1, "mirror_on")
        calls[("virtual", CUBE, "m_171555_", f"(Z){descriptor(CUBE)}")] = (2, "mirror")
    result = None
    for _, op, arg in instructions(parsed, entry, f"(){descriptor(LAYER)}"):
        checkpoint(cancel)
        if result is not None:
            raise ValueError("Unexpected instructions after layer return")
        if op == "constant":
            stack.append(arg)
        elif op == "load":
            stack.append(locals_[arg])
        elif op == "store":
            locals_[arg] = stack.pop()
        elif op == "new" and arg in (MESH, DEFORM):
            stack.append([])
        elif op == "dup":
            stack.append(stack[-1])
        elif op == "pop":
            stack.pop()
        elif op == "areturn":
            result = stack.pop()
            if stack or not isinstance(result, tuple):
                raise ValueError("Invalid model layer return")
        elif (call := calls.get((op, *(arg if isinstance(arg, tuple) else ())))) is not None:
            count, action = call
            args = [stack.pop() for _ in range(count)][::-1]
            if action == "mesh":
                args[0].append(root)
            elif action == "root":
                mesh, = args
                stack.append(mesh[0])
            elif action == "cubes":
                stack.append(Cubes())
            elif action == "uv":
                builder, u, v = args
                builder.uv = (u, v)
                stack.append(builder)
            elif action in ("mirror_on", "mirror"):
                builder, *flag = args
                builder.mirror = bool(flag[0]) if flag else True
                stack.append(builder)
            elif action == "deformation":
                args[0].append(args[1])
            elif action == "box":
                builder, x, y, z, w, h, d, *deformation = args
                inflate = deformation[0][0] if deformation else 0
                builder.values.append(((x, y, z), (w, h, d), builder.uv, inflate, builder.mirror))
                stack.append(builder)
            elif action == "offset":
                stack.append((vector(args[:3]), vector(args[3:] or [0, 0, 0])))
            elif action == "part":
                parent, name, builder, pose = args
                if not isinstance(name, str) or not name or len(name) > 256 or name in names or len(names) >= 512:
                    raise ValueError("Invalid or duplicate model part")
                names.add(name)
                shift, rotation = pose
                part = Part(name, tuple(a + b for a, b in zip(parent.offset, shift)), tuple(rotation))
                parts.append((part, parent.name, builder.values.copy()))
                stack.append(part)
            elif action == "layer":
                mesh, width, height = args
                if mesh != [root] or not all(type(n) is int and 0 < n <= 512 for n in (width, height)):
                    raise ValueError("Invalid model layer size")
                stack.append((width, height))
        else:
            raise ValueError(f"Unsupported model builder operation {op} {arg}")
    if result is None or not parts:
        raise ValueError("Missing Java model layer")
    return result, parts


def texture_from_renderer(parsed):
    field = (RENDERER, "TEXTURE", ID)
    get = [(op, arg) for _, op, arg in instructions(parsed, "getTextureLocation", f"({STATE}){ID}")]
    init = [(op, arg) for _, op, arg in instructions(parsed, "<clinit>", "()V")]
    if (get != [("getstatic", field), ("areturn", None)] or len(init) != 4
            or init[0][0] != "constant"
            or init[1:] != [("static", ("net/adventurez/AdventureMain", "identifierOf", f"(Ljava/lang/String;){ID}")),
                            ("putstatic", field), ("return", None)]):
        raise ValueError("Unsupported renderer texture selection")
    path = init[0][1]
    if not isinstance(path, str) or not path.startswith("textures/") or not path.endswith(".png"):
        raise ValueError("Invalid renderer texture path")
    texture = NAMESPACE + ":" + path.removeprefix("textures/").removesuffix(".png")
    resource(texture)
    return texture, f"assets/{NAMESPACE}/{path}"


def coral_members(source, cancel):
    """Hash the full 3.33 JAR, then inflate only three individually pinned members."""
    if source.suffix.lower() != ".jar" or source.stat().st_size != coral.JAR_BYTES:
        raise ValueError("Unrecognized Cataclysm JAR size or digest")
    with source.open("rb") as handle:
        digest = sha256()
        for _ in range(0, coral.JAR_BYTES, 1 << 20):
            checkpoint(cancel)
            digest.update(handle.read(1 << 20))
        if handle.read(1) or digest.hexdigest() != coral.JAR_HASH:
            raise ValueError("Unrecognized Cataclysm JAR digest")
        result = {}
        with zipfile.ZipFile(handle) as jar:
            for name in coral.SAMPLES:
                checkpoint(cancel)
                with jar.open(name) as member:
                    result[name] = member.read((256 << 10) + 1)
        return result


def verified_inputs(source, cancel, namespace, pins, jar_hash):
    source = Path(source)
    checkpoint(cancel)
    if source.is_symlink() or source.is_junction():
        raise ValueError("Linked source")
    if source.is_file():
        if jar_hash == coral.JAR_HASH:
            available = coral_members(source, cancel)
        else:
            with source.open("rb") as handle:
                data = handle.read((16 << 20) + 1)
            if source.suffix.lower() != ".jar" or sha256(data).hexdigest() != jar_hash:
                raise ValueError("Unrecognized Java model JAR digest")
            available = archive(io.BytesIO(data), LIMIT)
    else:
        available = {}
        root = source.resolve(strict=True)
        for member in pins:
            checkpoint(cancel)
            name = (member + ".bin") if member.endswith(".class") else member
            path = root / namespace / name
            if path.resolve(strict=True) != path or not path.is_file():
                raise ValueError("Missing or linked private sample")
            with path.open("rb") as handle:
                available[member] = handle.read((256 << 10) + 1)
    result = {}
    for path, digest in pins.items():
        checkpoint(cancel)
        content = available.get(path)
        if content is None or sha256(content).hexdigest() != digest:
            raise ValueError(f"Unrecognized private sample digest: {path}")
        result[path] = content
    return result



def add_deer_pose(parsed, model, report):
    # Capture expressions as data, matching the supported deer channels below.
    stack, locals_, assignments = [], {0: ("model",), 1: ("state",)}, {}
    branches = []
    for pc, op, arg in instructions(parsed, "setupAnim", f"({STATE})V"):
        if op == "load":
            stack.append(locals_[arg])
        elif op == "store":
            locals_[arg] = stack.pop()
        elif op == "constant":
            stack.append(arg)
        elif op == "getfield" and arg[0] in (MODEL, STATE[1:-1]):
            stack.append((*stack.pop(), arg[1]))
        elif op in ("add", "multiply"):
            right, left = stack.pop(), stack.pop()
            stack.append((op, left, right))
        elif op == "widen" and stack:
            continue
        elif op == "static" and arg == ("net/minecraft/util/Mth", "cos", "(D)F"):
            stack.append(("cos", stack.pop()))
        elif op == "putfield" and arg[0] == MODEL_PART:
            value, (_, part) = stack.pop(), stack.pop()
            assignments.setdefault((part, arg[1]), []).append((pc, value))
        elif op in ("ifeq", "goto"):
            branches.append((pc, op, arg, stack.pop() if op == "ifeq" else None))
        elif op == "return" and not stack:
            end = pc
        else:
            raise ValueError(f"Unsupported deer pose operation {op} {arg}")

    hidden = assignments.pop(("antlers", "visible"))
    (adult_jump, eq, adult_start, baby), (baby_jump, goto, finished, _) = branches
    if not (eq == "ifeq" and goto == "goto" and baby == ("state", "isBaby")
            and finished == end and adult_jump < hidden[0][0] < baby_jump
            and baby_jump < adult_start <= hidden[1][0] < end
            and [value for _, value in hidden] == [0, 1]):
        raise ValueError("Unsupported fawn visibility condition")
    bones = {bone["name"]: bone for bone in model["bones"]}
    leg_waves = []
    look = {}
    phase_multiplier = None
    for (part, axis), [(_, value)] in assignments.items():
        bone = bones[part]
        index = ("xRot", "yRot", "zRot").index(axis)
        sign = (-1, -1, 1)[index]
        match value:
            case ("multiply", ("state", state_axis), factor) if part == "head":
                if (axis, state_axis) not in (("xRot", "xRot"), ("yRot", "yRot")):
                    raise ValueError("Unsupported head pose axes")
                look[axis[0]] = math.degrees(factor) * sign
            case ("multiply", ("multiply", ("cos", frequency), amplitude),
                  ("state", "walkAnimationSpeed")) if index == 0:
                shift = 0
                match frequency:
                    case ("add", base, shift):
                        frequency = base
                match frequency:
                    case ("multiply", ("state", "walkAnimationPos"), rate):
                        if phase_multiplier is not None and rate != phase_multiplier:
                            raise ValueError("Inconsistent deer walk cycle")
                        phase_multiplier = rate
                    case _:
                        raise ValueError("Unsupported deer walk phase")
                leg_waves.append((part, math.degrees(amplitude) * sign, shift))
            case int() | float():
                bone["rotation"][index] = math.degrees(value) * sign
            case _:
                raise ValueError("Unsupported deer pose expression")

    if len(leg_waves) != 4 or set(look) != {"x", "y"} or phase_multiplier is None:
        raise ValueError("Missing deer pose channels")
    add_walk(model, leg_waves, phase_multiplier, look, ["antlers"])
    # RenderInit's deer baby layer uses the head part with Java offsets
    # (0, 17, 4). Express the standard relative head/body transforms in the
    # export's feet-relative coordinate frame. Java's down axis is reversed.
    model["creature"]["baby_layer"] = dict(
        head_root="head", head_scale=0.75, head_offset=[0, -6.75, 3],
        body_scale=0.5, body_offset=[0, 0, 0],
    )
    report.update(clips=1, gait="96 linear segments sampled over one source cycle at unit walk speed",
                  idle="Source stance at zero walk speed, with independent head rotation",
                  baby="Separate head and body transforms from the reviewed deer layer, with the antler subtree hidden.",
                  unresolved=report["unresolved"] + [
                      "Live fawn comparison using the game-provided baby transform",
                      "Game-driven limb phase, walk speed, head rotation, and source cosine rounding",
                  ])


def add_walk(model, waves, phase_multiplier, look, hide_for_baby):
    # A cycle uses normalized time. Keep its endpoints equal for a seamless wrap.
    segments = 96
    tracks = []
    for part, amplitude, shift in waves:
        keys = [dict(time=i / segments, value=[amplitude * math.cos(math.tau * i / segments + shift), 0, 0])
                for i in range(segments)]
        keys.append(dict(time=1, value=keys[0]["value"]))
        tracks.append(dict(bone=part, rotation=keys))
    model["clips"] = [dict(name="walk", seconds=1, loop=True, tracks=tracks)]
    model["creature"] = dict(phase_multiplier=phase_multiplier, look_bone="head",
                             look=[look["x"], look["y"]], hide_for_baby=hide_for_baby)


def giddy_texture(parsed, kind=GIDDY):
    name = "ReinforcedBlaze" if kind == REINFORCED else "GiddyBlaze"
    entity = f"Lnet/mcreator/stalwartdungeons/entity/{name}Entity;"
    location = "net/minecraft/resources/ResourceLocation"
    code = [(op, arg) for _, op, arg in instructions(parsed, "getTextureLocation", f"({entity}){descriptor(location)}")]
    if (len(code) != 5 or code[:2] != [("new", location), ("dup", None)]
            or code[2][0] != "constant"
            or code[3:] != [("special", (location, "<init>", "(Ljava/lang/String;)V")), ("areturn", None)]):
        raise ValueError("Unsupported Giddy Blaze renderer texture selection")
    ns, path = resource(code[2][1])
    return texture_member(ns, path)


def texture_member(namespace, path):
    if not isinstance(path, str) or not path.startswith("textures/") or not path.endswith(".png"):
        raise ValueError("Invalid renderer texture path")
    texture = namespace + ":" + path.removeprefix("textures/").removesuffix(".png")
    resource(texture)
    return texture, f"assets/{namespace}/{path}"


def add_giddy_pose(parsed, model, report):
    args = "(Lnet/minecraft/world/entity/Entity;FFFFF)V"
    code = [(op, arg) for _, op, arg in instructions(parsed, "m_6973_", args)]
    MTH_COS = ("static", ("net/minecraft/util/Mth", "m_14089_", "(F)F"))
    rotations = {"x": "f_104203_", "y": "f_104204_"}
    bones = {bone["name"]: bone for bone in model["bones"]}

    def ops(part, axis, *expr):
        return [("load", 0), ("getfield", (GIDDY_MODEL, part, descriptor(MODEL_PART))), *expr,
                ("putfield", (MODEL_PART, rotations[axis], "F"))]

    try:
        _, y_divisor = code[3]
        _, x_divisor = code[9]
        _, rate = code[15]
        _, shift = code[17]
    except IndexError as error:
        raise ValueError("Incomplete Giddy Blaze animation") from error
    if not all(type(n) is float and math.isfinite(n) for n in (x_divisor, y_divisor, rate, shift)) or min(x_divisor, y_divisor, rate) <= 0:
        raise ValueError("Invalid Giddy Blaze animation coefficients")
    phase = [("load", 2), ("constant", rate), ("multiply", None)]
    speed = [MTH_COS, ("load", 3), ("multiply", None)]
    expected = (ops("head", "y", ("load", 5), ("constant", y_divisor), ("divide", None))
                + ops("head", "x", ("load", 6), ("constant", x_divisor), ("divide", None))
                + ops("rightarm", "x", *phase, ("constant", shift), ("add", None), *speed)
                + ops("leftarm", "x", *phase, *speed) + [("return", None)])
    if code != expected:
        raise ValueError("Unsupported Giddy Blaze animation expressions")
    for part in ("head", "rightarm", "leftarm"):
        bones[part]["rotation"][0] = 0.
    bones["head"]["rotation"][1] = 0.
    amplitude = math.degrees(-1.)
    look = {"x": amplitude / x_divisor, "y": amplitude / y_divisor}
    add_walk(model, [("rightarm", amplitude, shift), ("leftarm", amplitude, 0.)], rate, look, [])
    report.update(clips=1, gait="96 linear samples over one opposing-arm cycle",
                  idle="Arms at zero motion, with independent head rotation",
                  unresolved=report["unresolved"] + [
                      "Live entity behavior and renderer lighting",
                      "Horizon signal parity and Java cosine rounding",
                  ])

def add_reinforced_pose(parsed, model, report):
    # Reject unfamiliar expressions even when reading an extracted sample.
    args = "(Lnet/minecraft/world/entity/Entity;FFFFF)V"
    code = [(op, arg) for _, op, arg in instructions(parsed, "m_6973_", args)]
    expected = []
    bones = {b["name"]: b for b in model["bones"]}
    for part, slot, axis, divisor in (("head", 5, 1, 57.2957763671875),
                                     ("head", 6, 0, 57.2957763671875), ("shield", 4, 1, 20.)):
        field = ("f_104203_", "f_104204_")[axis]
        expected.extend([("load", 0), ("getfield", (R_MODEL, part, descriptor(MODEL_PART))),
                         ("load", slot), ("constant", divisor), ("divide", None),
                         ("putfield", (MODEL_PART, field, "F"))])
        bones[part]["rotation"][axis] = 0.
    if code != expected + [("return", None)]:
        raise ValueError("Unsupported Reinforced Blaze pose")
    # Java ageInTicks / 20 gives radians. Native age uses seconds.
    keys = [dict(time=i * math.tau / 4, value=[0, -90 * i, 0]) for i in range(5)]
    model["clips"] = [dict(name="idle", seconds=math.tau, loop=True,
                           tracks=[dict(bone="shield", rotation=keys)])]
    factor = -math.degrees(1.) / 57.2957763671875
    model["creature"] = dict(phase_multiplier=1, look_bone="head",
                             look=[factor, factor], hide_for_baby=[])
    report.update(clips=1, idle="Shield rotation and independent head tracking")


def bind_bones(parts):
    bones = []
    for name, (px, py, pz), (rx, ry, rz), parent, boxes in parts:
        cubes = []
        for (x, y, z), (w, h, d), uv, inflate, mirror in boxes:
            cubes.append(dict(origin=vector([-px - x - w, 24 - py - y - h, pz + z]),
                              size=vector([w, h, d]), uv=vector(uv, 2), inflate=inflate))
            if mirror:
                cubes[-1]["mirror"] = True
        bones.append(dict(name=name, parent=parent, pivot=vector([-px, 24 - py, pz]),
                          rotation=[math.degrees(-rx), math.degrees(-ry), math.degrees(rz)], cubes=cubes))
    return bones


def convert_java(source, destination, *, model_id, cancel=None):
    if model_id == ENTITY:
        namespace, pins, jar_hash = NAMESPACE, SAMPLES, JAR_HASH
        model_class, renderer_class = MODEL, RENDERER
    elif model_id == GIDDY:
        namespace, pins, jar_hash = GIDDY_NS, GIDDY_SAMPLES, GIDDY_JAR
        model_class, renderer_class = GIDDY_MODEL, GIDDY_RENDERER
    elif model_id == REINFORCED:
        namespace, pins, jar_hash = GIDDY_NS, R_SAMPLES, GIDDY_JAR
        model_class, renderer_class = R_MODEL, R_RENDERER
    elif model_id == coral.ENTITY:
        namespace, pins, jar_hash = coral.NAMESPACE, coral.SAMPLES, coral.JAR_HASH
        model_class, renderer_class = coral.MODEL, coral.RENDERER
    else:
        raise ValueError(f"Unsupported Java model: {model_id}")
    files = verified_inputs(source, cancel, namespace, pins, jar_hash)
    parsed = methods(files[model_class + ".class"])
    renderer = methods(files[renderer_class + ".class"])
    renderer_scale = None
    if model_id == coral.ENTITY:
        ns, path, renderer_scale = coral.renderer(renderer)
        texture, member = texture_member(ns, path)
        size, parts = coral.geometry(parsed, cancel)
    else:
        texture, member = texture_from_renderer(renderer) if model_id == ENTITY else giddy_texture(renderer, model_id)
        size, boxes_by_part = geometry(parsed, cancel, forge=model_id in (GIDDY, REINFORCED))
        parts = [(part.name, part.offset, part.rotation, parent, boxes)
                 for part, parent, boxes in boxes_by_part]
    bones = bind_bones(parts)
    model = dict(schema=2, id=model_id, texture=texture, texture_size=size, bones=bones, clips=[])
    report = dict(model=model_id, texture=texture, bones=len(bones), clips=0, inputs=pins,
                  gameplay="unverified", unresolved=["Live rendering and gameplay parity"])
    if model_id == ENTITY:
        add_deer_pose(parsed, model, report)
    elif model_id == GIDDY:
        add_giddy_pose(parsed, model, report)
    elif model_id == REINFORCED:
        add_reinforced_pose(parsed, model, report)
    else:
        model["scale"] = renderer_scale
        model["clips"] = coral.clips_from_frames(
            coral.animation_frames(parsed, cancel), {bone["name"] for bone in bones})
        report["clips"] = len(model["clips"])
        report["animation_seconds"] = {clip["name"]: clip["seconds"] for clip in model["clips"]}
        report["unresolved"] += [
            "Lionfish API texture and transform parity",
            "Live triggering and timing against Lionfish API; sine-out interpolation assumed",
            "Blended pose controls from setupAnim, walk, flap, faceTarget and progressRotationPrev",
            "Entity state, melee attacks, bosses and supporting content",
        ]
    write_export(destination, model, report, member, files[member], cancel)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Private inputs directory or pinned supported JAR")
    parser.add_argument("destination", help="New local export directory")
    parser.add_argument("--model-id", required=True)
    args = parser.parse_args()
    print(json.dumps(convert_java(**vars(args)), indent=2, sort_keys=True))
