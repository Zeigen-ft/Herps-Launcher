"""Read the Coral Golem's pinned Lionfish API constructor as bind-pose data."""
from dataclasses import dataclass, field
import math

from .class_model import instructions
from .model import checkpoint, vector

JAR_HASH = "371956d0c2e3b56729ee93b955e936875d210e372fe734cdb74326d89ef79875"
JAR_BYTES = 73375667
NAMESPACE = "cataclysm"
ENTITY = "cataclysm:coral_golem"
PREFIX = "com/github/L_Ender/cataclysm/"
MODEL = PREFIX + "client/model/entity/Coral_Golem_Model"
RENDERER = PREFIX + "client/render/entity/Coral_Golem_Renderer"
STATE = "L" + PREFIX + "entity/Deepling/Coral_Golem_Entity;"
TEXTURE = "assets/cataclysm/textures/entity/deepling/coral_golem.png"
SAMPLES = {
    MODEL + ".class": "b6f3408ad765327ae72ae6e6b508c1159412c009409e5aa6bccfe8be7799be87",
    RENDERER + ".class": "7c049c00aaefbd3ed2f555168d215939622aa3026931b0434e310cee661fd912",
    TEXTURE: "11bdd6a78675de68bae5f198593e6e4ef870fb4b699e6e665976b57f37282d91",
}
TOOLS = "com/github/L_Ender/lionfishapi/client/model/tools/"
MODEL_BOX = TOOLS + "AdvancedModelBox"
MODEL_BASE = TOOLS + "AdvancedEntityModel"
ANIMATOR = "com/github/L_Ender/lionfishapi/client/model/Animations/ModelAnimator"


@dataclass
class CoralPart:
    name: str | None = None
    point: tuple = (0, 0, 0)
    rotation: tuple = (0, 0, 0)
    parent: str | None = None
    uv: tuple = (0, 0)
    boxes: list = field(default_factory=list)


def geometry(parsed, cancel, *, model_class=MODEL):
    parts, dims, stack = {}, {}, []
    aliases = {
        ("special", MODEL_BASE, "<init>", "()V"): (1, "base"),
        ("special", MODEL_BOX, "<init>", f"(L{MODEL_BASE};)V"): (2, "box_init"),
        ("virtual", MODEL_BOX, "setRotationPoint", "(FFF)V"): (4, "point"),
        ("virtual", MODEL_BOX, "addChild", f"(L{TOOLS}BasicModelPart;)V"): (2, "child"),
        ("virtual", model_class, "setRotationAngle", f"(L{MODEL_BOX};FFF)V"): (5, "angle"),
        ("virtual", MODEL_BOX, "setTextureOffset", f"(II)L{MODEL_BOX};"): (3, "uv"),
        ("virtual", MODEL_BOX, "addBox", "(FFFFFFFZ)V"): (9, "cube"),
        ("static", ANIMATOR, "create", f"()L{ANIMATOR};"): (0, "animator"),
        ("virtual", model_class, "updateDefaultPose", "()V"): (1, "finish"),
    }
    owner, animator = object(), object()
    done = False
    for _, op, arg in instructions(parsed, "<init>", "()V"):
        checkpoint(cancel)
        if done and op != "return":
            raise ValueError("Unexpected action after Coral Golem default pose")
        if op == "load" and arg == 0:
            stack.append(owner)
        elif op == "constant":
            stack.append(arg)
        elif op == "new" and arg == MODEL_BOX:
            stack.append(CoralPart())
        elif op == "dup":
            stack.append(stack[-1])
        elif op == "getfield" and arg[0] == model_class and arg[2] == f"L{MODEL_BOX};":
            if stack.pop() is not owner:
                raise ValueError("Unexpected Coral Golem field owner")
            stack.append(parts[arg[1]])
        elif op == "putfield" and arg[0] == model_class:
            value, target = stack.pop(), stack.pop()
            _, name, kind = arg
            if target is not owner:
                raise ValueError("Unexpected Coral Golem field owner")
            if kind == f"L{MODEL_BOX};" and isinstance(value, CoralPart) and value.name is None and name not in parts:
                value.name = name
                parts[name] = value
            elif kind == "I" and name in ("texWidth", "texHeight") and type(value) is int and 0 < value <= 512:
                dims[name] = value
            elif name != "animator" or kind != f"L{ANIMATOR};" or value is not animator:
                raise ValueError(f"Unrecognized Coral Golem field {name}")
        elif op == "return" and done and not stack:
            break
        elif (call := aliases.get((op, *(arg if isinstance(arg, tuple) else ())))) is not None:
            arity, action = call
            args = [stack.pop() for _ in range(arity)][::-1]
            if action == "point":
                part, *values = args
                part.point = tuple(vector(values))
            elif action == "child":
                parent, child = args
                if child.parent is not None or parent.name is None:
                    raise ValueError("Duplicate or uninitialized Coral Golem parent")
                child.parent = parent.name
            elif action == "angle":
                target, part, *values = args
                if target is not owner:
                    raise ValueError("Unexpected Coral Golem rotation owner")
                part.rotation = tuple(vector(values))
            elif action == "uv":
                part, u, v = args
                part.uv = (u, v)
                stack.append(part)
            elif action == "cube":
                part, x, y, z, w, h, d, inflate, mirror = args
                if type(mirror) is not int or mirror not in (0, 1):
                    raise ValueError("Invalid Coral Golem mirror flag")
                part.boxes.append(((x, y, z), (w, h, d), part.uv, inflate, bool(mirror)))
            elif action == "animator":
                stack.append(animator)
            elif action == "finish" and args == [owner]:
                done = True
            elif action != "base" and action != "box_init":
                raise ValueError(f"Unsupported Coral Golem model operation {action}")
        else:
            raise ValueError(f"Unsupported Coral Golem constructor operation {op} {arg}")
    else:
        raise ValueError("Incomplete Coral Golem constructor")
    if not parts or len(parts) > 512 or {p.name for p in parts.values() if p.parent is None} != {"root"}:
        raise ValueError("Invalid Coral Golem hierarchy")
    ordered = []
    for part in parts.values():
        origin, parent, seen = part.point, part.parent, {part.name}
        while parent is not None:
            if parent in seen or parent not in parts:
                raise ValueError("Cyclic or missing Coral Golem parent")
            seen.add(parent)
            node = parts[parent]
            origin = tuple(x + y for x, y in zip(origin, node.point))
            parent = node.parent
        ordered.append((part.name, origin, part.rotation, part.parent, part.boxes))
    return (dims["texWidth"], dims["texHeight"]), ordered


def renderer(parsed):
    location = "Lnet/minecraft/resources/ResourceLocation;"
    field = (RENDERER, "CORALSSUS_TEXTURES", location)
    get = [(op, arg) for _, op, arg in instructions(parsed, "getTextureLocation", f"({STATE}){location}")]
    init = [(op, arg) for _, op, arg in instructions(parsed, "<clinit>", "()V")]
    scale = [(op, arg) for _, op, arg in instructions(
        parsed, "scale", f"({STATE}Lcom/mojang/blaze3d/vertex/PoseStack;F)V")]
    if (get != [("getstatic", field), ("areturn", None)] or len(init) != 5
            or init[0] != ("constant", NAMESPACE) or init[1][0] != "constant"
            or init[2:] != [
                ("static", (location[1:-1], "fromNamespaceAndPath", f"(Ljava/lang/String;Ljava/lang/String;){location}")),
                ("putstatic", field), ("return", None)
            ]):
        raise ValueError("Unsupported Coral Golem texture selection")
    if (len(scale) != 6 or scale[0] != ("load", 2) or scale[1:4] != [scale[1]] * 3
            or scale[1][0] != "constant" or type(scale[1][1]) is not float
            or not 0 < scale[1][1] <= 16
            or scale[4:] != [("virtual", ("com/mojang/blaze3d/vertex/PoseStack", "scale", "(FFF)V")),
                             ("return", None)]):
        raise ValueError("Unsupported Coral Golem renderer scale")
    return NAMESPACE, init[1][1], scale[1][1]


def animation_frames(parsed, cancel):
    """Read keyframe operands and timing without running Lionfish or Java."""
    animated = "com/github/L_Ender/lionfishapi/server/animation/"
    animator_field = (MODEL, "animator", f"L{ANIMATOR};")
    targets = {
        "CORAL_GOLEM_LEAP": "leap", "CORAL_GOLEM_SMASH": "smash",
        "CORAL_GOLEM_LEFT_SMASH": "left_smash", "CORAL_GOLEM_RIGHT_SMASH": "right_smash",
    }
    timeline, stack = {}, []
    previous, pending, duration, tick = {}, None, 0, 0
    current_clip = None
    for _, op, arg in instructions(parsed, "animate", f"({STATE}FFFFF)V"):
        checkpoint(cancel)
        if op == "load" and arg in (0, 1):
            stack.append(("model", "entity")[arg])
        elif op == "getfield" and stack.pop() == "model":
            if arg == animator_field:
                stack.append("animator")
            elif arg[0] == MODEL and arg[2] == f"L{MODEL_BOX};":
                stack.append(arg[1])
            else:
                raise ValueError("Unknown Coral Golem animation field")
        elif op == "getstatic" and arg[0] == STATE[1:-1] and arg[2] == f"L{animated}Animation;":
            stack.append(targets[arg[1]])
        elif op == "constant":
            stack.append(arg)
        elif op == "narrow" and stack and type(stack[-1]) is float:
            # The source narrows a toRadians constant to float. Render values
            # are converted to degrees before being narrowed by the reader.
            continue
        elif op == "static" and arg == ("java/lang/Math", "toRadians", "(D)D"):
            stack.append(math.radians(stack.pop()))
        elif op == "pop":
            if stack.pop() != "animation selected":
                raise ValueError("Unexpected Coral Golem animation stack value")
        elif op == "virtual":
            owner, method, types = arg
            if arg == (MODEL, "resetToDefaultPose", "()V") and stack.pop() == "model":
                continue
            if arg == (ANIMATOR, "update", f"(L{animated}IAnimatedEntity;)V") and stack[-2:] == ["animator", "entity"]:
                del stack[-2:]
                continue
            if owner != ANIMATOR:
                raise ValueError(f"Unsupported Coral Golem animation call {arg}")
            if method == "setAnimation" and types == f"(L{animated}Animation;)Z":
                receiver, current_clip = stack[-2:]
                del stack[-2:]
                if receiver != "animator" or current_clip in timeline or pending is not None:
                    raise ValueError("Unexpected Coral Golem animation track")
                tick, previous = 0, {}
                timeline[current_clip] = [(tick, previous)]
                stack.append("animation selected")
            elif method in ("move", "rotate") and types == f"(L{MODEL_BOX};FFF)V" and pending is not None:
                receiver, part, x, y, z = stack[-5:]
                del stack[-5:]
                if receiver != "animator" or not isinstance(part, str):
                    raise ValueError("Invalid Coral Golem animation part")
                rot, move = pending.setdefault(part, ([0., 0., 0.], [0., 0., 0.]))
                vector([x, y, z])
                values = [-x, -y, z]
                channel = rot if method == "rotate" else move
                for index, value in enumerate(values):
                    channel[index] += math.degrees(value) if method == "rotate" else value
            elif method == "endKeyframe" and types == "()V" and pending is not None:
                if stack.pop() != "animator":
                    raise ValueError("Unexpected Coral Golem keyframe receiver")
                previous, pending = pending, None
                tick += duration
                if timeline[current_clip][-1][0] == tick:
                    timeline[current_clip][-1] = (tick, previous)
                else:
                    timeline[current_clip].append((tick, previous))
            elif method in ("startKeyframe", "setStaticKeyframe", "resetKeyframe") and types == "(I)V":
                receiver, length = stack[-2:]
                del stack[-2:]
                if (receiver != "animator" or pending is not None or current_clip is None
                        or type(length) is not int or not 0 <= length <= 200):
                    raise ValueError("Invalid Coral Golem keyframe duration")
                if method == "startKeyframe":
                    pending, duration = {}, length
                else:
                    tick += length
                    if method == "resetKeyframe":
                        previous = {}
                    timeline[current_clip].append((tick, previous))
            else:
                raise ValueError(f"Unsupported Coral Golem animation call {arg}")
        elif op == "return" and not stack and pending is None:
            if set(timeline) == set(targets.values()):
                return timeline
            raise ValueError("Missing Coral Golem animation phases")
        else:
            raise ValueError(f"Unsupported Coral Golem animation instruction {op} {arg}")
    raise ValueError("Incomplete Coral Golem animation method")


def clips_from_frames(timeline, names):
    clips = []
    for name, frames in timeline.items():
        used = set().union(*(pose for _, pose in frames))
        if not used or not used <= names or any(a[0] >= b[0] for a, b in zip(frames, frames[1:])):
            raise ValueError("Invalid Coral Golem keyframe timeline")
        tracks = []
        for part in sorted(used):
            channels = [pose.get(part, ([0., 0., 0.], [0., 0., 0.])) for _, pose in frames]
            track = {"bone": part, "rotation": [
                {"time": tick / 20, "value": values[0]} for (tick, _), values in zip(frames, channels)
            ]}
            if any(any(values[1]) for values in channels):
                track["translation"] = [
                    {"time": tick / 20, "value": values[1]} for (tick, _), values in zip(frames, channels)
                ]
            tracks.append(track)
        clips.append({"name": name, "seconds": frames[-1][0] / 20, "loop": False,
                      "interpolation": "sine_out", "tracks": tracks})
    return clips
