"""Passive GeckoLib asset conversion into the shared model-v1 interchange."""
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import struct
import tempfile

from herps_launcher.core import archive

LIMIT = 64 << 20
VECTOR = (0, 0, 0)


def checkpoint(cancel):
    if cancel and cancel.is_set():
        raise InterruptedError("Conversion cancelled")


def resource(value):
    if len(value) > 256 or not re.fullmatch(r"[a-z0-9_-][a-z0-9_.-]*:[a-z0-9_./-]+", value):
        raise ValueError("Expected a namespaced resource ID")
    namespace, path = value.split(":")
    for part in [namespace, *path.split("/")]:
        if not part or part.endswith(".") or re.fullmatch(r"con|prn|aux|nul|(?:com|lpt)\d", part.split(".")[0]):
            raise ValueError("Unsafe resource path")
    return namespace, path


def assets(source, cancel=None):
    source = Path(source)
    checkpoint(cancel)
    if source.is_symlink() or source.is_junction():
        raise ValueError("Linked source")
    if source.is_file():
        if source.suffix.lower() != ".jar" or source.stat().st_size > 512 << 20:
            raise ValueError("Expected a JAR up to 512 MiB")
        return archive(source)
    if not source.is_dir():
        raise ValueError("Missing asset root")
    result, seen, total = {}, set(), 0
    pending = [source]
    while pending:
        for path in pending.pop().iterdir():
            checkpoint(cancel)
            name = path.relative_to(source).as_posix()
            if (path.is_symlink() or path.is_junction() or len(seen) >= 20000
                    or name.casefold() in seen or "\\" in name or ":" in name):
                raise ValueError("Unsafe, duplicate or excessive local entries")
            seen.add(name.casefold())
            if path.is_dir():
                pending.append(path)
            elif path.is_file() and name.endswith((".json", ".png", ".class")):
                if path.stat().st_size > LIMIT - total:
                    raise ValueError("Asset set exceeds 64 MiB")
                with path.open("rb") as stream:
                    result[name] = stream.read(LIMIT - total + 1)
                total += len(result[name])
                if total > LIMIT:
                    raise ValueError("Asset set exceeds 64 MiB")
    return result


def inventory(files):
    result = {"geometry": [], "animations": [], "textures": [], "unsupported": []}
    for name in sorted(files):
        if name.endswith(".geo.json"):
            result["geometry"].append(name)
        elif name.endswith(".animation.json"):
            result["animations"].append(name)
        elif name.endswith(".png") and "/textures/" in name:
            result["textures"].append(name)
        elif name.endswith(".class") and re.search("model|render", name, re.I):
            result["unsupported"].append("Java model or custom renderer candidate: " + name)
    if any(name.endswith(".class") for name in files):
        result["unsupported"].append("Java-built models, custom renderers and Java behavior are unresolved")
    return result


def read_json(files, key):
    if key not in files or not key.endswith(".json") or len(files[key]) > 4 << 20:
        raise ValueError(f"Missing or oversized JSON asset: {key}")

    def unique(pairs):
        obj = dict(pairs)
        if len(pairs) != len(obj):
            raise ValueError("Duplicate field or keyframe")
        return obj

    value = json.loads(files[key], object_pairs_hook=unique)
    json.dumps(value, allow_nan=False)
    return value


def number(x):
    if isinstance(x, str):
        raise ValueError("Expressions are unsupported")
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("Expected a finite number")
    return x


def vector(value, size=3):
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise ValueError("Invalid vector dimensions")
    values = [number(x) for x in value]
    if any(abs(x) > 65536 for x in values):
        raise ValueError("Vector exceeds model-v1 range")
    return values


def native_time(value):
    # The native player stores seconds as f32. Distinct JSON keys can collapse.
    return struct.unpack("f", struct.pack("f", number(value)))[0]


def fields(obj, allowed):
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    extra = obj.keys() - set(allowed.split())
    if extra:
        raise ValueError("Unsupported fields or interpolation: " + ", ".join(sorted(extra)))


def bones_from(geometry, width, height):
    bones, parents = [], {}
    if sum(len(b.get("cubes", [])) for b in geometry["bones"]) > 4096:
        raise ValueError("More than 4096 cubes")
    for bone in geometry["bones"]:
        fields(bone, "name parent pivot rotation cubes")
        name, parent = bone["name"], bone.get("parent")
        if not isinstance(name, str) or not name.strip() or len(name.encode()) > 256 or name in parents or len(parents) >= 512:
            raise ValueError("Invalid, duplicate or excessive bone names")
        parents[name] = parent
        cubes = []
        for cube in bone.get("cubes", []):
            fields(cube, "origin size uv")
            size = vector(cube["size"])
            if min(size) <= 0:
                raise ValueError("Cube dimensions must be positive")
            if isinstance(cube["uv"], dict):
                raise ValueError("Per-face UVs are unsupported")
            u, v = vector(cube["uv"], 2)
            x, y, z = size
            if min(u, v) < 0 or u + 2*(x+z) > width or v + y+z > height:
                raise ValueError("Box UVs exceed texture bounds")
            cubes.append(dict(origin=vector(cube["origin"]), size=size, uv=[u, v]))
        bones.append(dict(name=name, parent=parent, cubes=cubes, pivot=vector(bone["pivot"]),
                          rotation=vector(bone.get("rotation", VECTOR))))
    if not any(bone["cubes"] for bone in bones):
        raise ValueError("No cube geometry")
    for name in parents:
        seen = set()
        while name is not None:
            if name not in parents:
                raise ValueError(f"Missing parent {name}")
            if name in seen:
                raise ValueError("Bone cycle")
            seen.add(name)
            name = parents[name]
    return bones


def clips_from(document, names):
    fields(document, "format_version animations")
    clips, used = [], set()
    if len(document["animations"]) > 256:
        raise ValueError("More than 256 clips")
    for key, clip in document["animations"].items():
        fields(clip, "animation_length loop bones")
        name = key.split(".")[-1]
        length, loop = number(clip["animation_length"]), clip.get("loop", False)
        if not name or name in used or not 0 < native_time(length) < math.inf or type(loop) is not bool:
            raise ValueError("Invalid clip name, length or loop mode")
        used.add(name)
        tracks = []
        for bone, track in clip["bones"].items():
            fields(track, "rotation")
            if bone not in names:
                raise ValueError(f"Unknown animated bone {bone}")
            keys = []
            for t, value in track["rotation"].items():
                time = number(float(t))
                if time < 0 or time > length or (keys and native_time(time) <= native_time(keys[-1]["time"])):
                    raise ValueError("Keyframe times must increase within clip")
                if isinstance(value, dict):
                    fields(value, "vector lerp_mode")
                    if value.get("lerp_mode", "linear") != "linear":
                        raise ValueError("Unsupported interpolation")
                    value = value["vector"]
                keys.append(dict(time=time, value=vector(value)))
            if not keys or keys[0]["time"] != 0 or keys[-1]["time"] != length:
                raise ValueError("Rotation keys must span clip from zero through length")
            tracks.append(dict(bone=bone, rotation=keys))
        if not tracks:
            raise ValueError("No rotation tracks")
        clips.append(dict(name=name, seconds=length, loop=loop, tracks=tracks))
    return clips


def convert(source, destination, *, geometry, texture, model_id, animation=None, cancel=None):
    """Export to a new directory. Explicit source members are never extracted."""
    from PySide6.QtGui import QImage

    resource(model_id)
    ns, path = resource(texture)
    member = f"assets/{ns}/textures/{path}.png"
    files = assets(source, cancel)
    checkpoint(cancel)
    try:
        doc = read_json(files, geometry)
        fields(doc, "format_version minecraft:geometry")
        geo, = doc["minecraft:geometry"]
        fields(geo, "description bones")
        desc = geo["description"]
        w, h = desc["texture_width"], desc["texture_height"]
        if not all(type(n) is int and 0 < n <= 4096 for n in (w, h)):
            raise ValueError("Invalid texture dimensions")
        png = files.get(member)
        if not png:
            raise ValueError("Missing texture " + member)
        if (len(png) > 32 << 20 or png[:8] != b"\x89PNG\r\n\x1a\n" or png[12:16] != b"IHDR"
                or png[16:24] != w.to_bytes(4) + h.to_bytes(4)
                or not png.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")
                or QImage.fromData(png, "PNG").isNull()):
            raise ValueError("Corrupt PNG or mismatched texture size")
        bones = bones_from(geo, w, h)
        clips = clips_from(read_json(files, animation), {b["name"] for b in bones}) if animation else []
        model = dict(schema=1, id=model_id, texture=texture, texture_size=[w, h], bones=bones, clips=clips)
    except (TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        raise ValueError(f"Invalid geometry or keyframes: {exc}") from exc
    report = inventory(files)
    report.update(model=model_id, texture=texture, bones=len(bones), clips=len(clips), gameplay="unverified",
                  inputs={k: sha256(files[k]).hexdigest() for k in (geometry, animation, member) if k})
    report["unselected"] = sorted(set(report["geometry"] + report["animations"]) - {geometry, animation})
    write_export(destination, model, report, member, png, cancel)
    return report


def write_export(destination, model, report, member, png, cancel=None):
    target = Path(destination)
    if target.exists() or target.is_symlink():
        raise ValueError("Choose a new export directory")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "export"
        (stage / member).parent.mkdir(parents=True)
        (stage / member).write_bytes(png)
        for filename, data in [("model.json", model), ("coverage.json", report)]:
            encoded = (json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
            if filename == "model.json" and len(encoded) > 4 << 20:
                raise ValueError("Encoded model exceeds native 4 MiB limit")
            (stage / filename).write_bytes(encoded)
        checkpoint(cancel)
        stage.rename(target)
