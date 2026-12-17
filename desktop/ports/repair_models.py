"""Recover only proven JSON models from a reviewed local archive, before packing."""
import json
from pathlib import Path
import re
from zipfile import ZipFile

TARGETS = ("minecraft:shruster", "cataclysm:block/spear_block",
           "cataclysm:block/sandstone_spear_trap")


def refs(node):
    if isinstance(node, list):
        for child in node:
            yield from refs(child)
    elif isinstance(node, dict):
        for k, v in node.items():
            if k in ("parent", "model") and isinstance(v, str):
                yield node, k, v
            else:
                yield from refs(v)


def repair(archive, folder):
    """Work only on the converter's fresh staging directory. Leave unresolved
    references visible. Never synthesize a block shape from a related block."""
    root = folder / "assets" / folder.name
    prefix = f"assets/{folder.name}/"
    report = {}
    with ZipFile(archive) as z:
        names = set(z.namelist())

        def read(relative):
            if not re.fullmatch(r"[a-z0-9_.-]+(/[a-z0-9_.-]+)*", relative) or ".." in relative:
                raise ValueError("invalid model dependency")
            path = root / relative
            if path.is_file():
                return path.read_bytes()
            if prefix+relative not in names or z.getinfo(prefix+relative).file_size > 16*1024*1024:
                raise ValueError("dependency unavailable")
            return z.read(prefix+relative)

        def gather(model, files, seen):
            if model in seen or len(seen) > 48:
                raise ValueError("cyclic or deep model")
            name = "models/"+model+".json"
            raw = read(name)
            data = json.loads(raw)
            if not isinstance(data, dict) or data.get("loader") or data.get("render_type") == "custom":
                raise ValueError("custom renderer needs inspection")
            parent = data.get("parent", "")
            if parent.startswith(folder.name+":"):
                gather(parent.split(":", 1)[1], files, seen | {model})
            elif parent and not parent.startswith(("minecraft:block/", "block/")):
                raise ValueError("external or dynamic parent")
            elif not parent and not data.get("elements"):
                raise ValueError("no static geometry")
            for texture in data.get("textures", {}).values():
                if texture.startswith(folder.name+":"):
                    png = "textures/"+texture.split(":", 1)[1]+".png"
                    files[png] = read(png)
                    if prefix+png+".mcmeta" in names:
                        files[png+".mcmeta"] = read(png+".mcmeta")
                elif ":" in texture and not texture.startswith("minecraft:"):
                    raise ValueError("external texture")
            files[name] = raw

        for category in ("blockstates", "items", "models"):
            for path in sorted((root/category).rglob("*.json")):
                document = json.loads(path.read_bytes())
                changed = False
                for node, field, value in refs(document):
                    key = value if ":" in value else "minecraft:"+value
                    if key not in TARGETS:
                        continue
                    if key.startswith("cataclysm:") and folder.name != "cataclysm":
                        continue
                    model = key.split(":", 1)[1]
                    candidates = [model] if "/" in model else [model, "block/"+model]
                    available = [m for m in candidates if prefix+"models/"+m+".json" in names
                                 or (root/"models"/(m+".json")).is_file()]
                    if len(available) != 1:
                        report[key] = "missing or ambiguous static model"
                        continue
                    files = {}
                    try:
                        gather(available[0], files, set())
                    except (ValueError, TypeError, AttributeError) as error:
                        report[key] = str(error)
                        continue
                    for relative, raw in files.items():
                        dest = root/relative
                        if not dest.exists():
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            dest.write_bytes(raw)
                    canonical = folder.name+":"+available[0]
                    if value != canonical:
                        node[field] = canonical
                        changed = True
                    report[key] = "static dependency chain found: "+canonical
                if changed:
                    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf8")
    return report


if __name__ == "__main__":
    import argparse
    import shutil
    parser = argparse.ArgumentParser(description="Audit and repair into a NEW private staging copy")
    parser.add_argument("jar", type=Path)
    parser.add_argument("converted", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir()
    folder = args.output / args.converted.name
    shutil.copytree(args.converted, folder)
    print(json.dumps(repair(args.jar, folder), indent=2))
