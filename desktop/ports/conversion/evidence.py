"""Reproducible compatibility inventory. No downloading or original asset export."""
import json
from pathlib import Path

from herps_launcher.core import GAME, digest
from herps_launcher.javamods.graph import resolve
from herps_launcher.javamods.metadata import inspect_jar
from .model import assets, inventory

DOCS = Path(__file__).resolve().parents[2] / "docs/porting"
SCOPE = {
    "adventurez": ("Partial item, component and recipe builder in ports/build_content.py",
                   "Entity models, animation, AI, loot and item actions"),
    "stalwart_dungeons": ("Partial structure and crafting builder in ports/build_content.py",
                          "1.20.1 registry mapping, placement, encounters, rituals and drops"),
    "cataclysm": ("Partial templates and multipart layouts in ports/build_cataclysm.py",
                  "1.21.1 migration, boss phases, animation, equipment, attacks and dependencies"),
    "vantage": ("Independent client HUD in ports/vantage, no original Vantage code",
                "HUD behavior, event timing, input, settings, rendering and persistence"),
}


def evidence(paths=()):
    records = json.loads((DOCS / "source-requirements.json").read_bytes())
    targets = json.loads((DOCS / "preview03.lock.json").read_bytes())["packages"]
    supplied = {}
    for path in paths:
        path = Path(path)
        if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".jar":
            raise ValueError("Expected a local source JAR")
        if path.stat().st_size > 512 << 20:
            raise ValueError("Source exceeds 512 MiB import limit")
        key = digest(path)
        if key in supplied or not any(row["sha256"] == key for row in records):
            raise ValueError("Unrecognized or duplicate source digest")
        supplied[key] = path
    output = []
    for row in records:
        partial, work = SCOPE[row["id"]]
        item = dict(declared=row, target_pin=targets[row["target"]], source="metadata only",
                    assets=None, existing_work=partial, remaining=work,
                    verified_model_conversions=[], gameplay="unverified")
        path = supplied.get(row["sha256"])
        if path:
            meta = inspect_jar(path)
            if meta.sha256 != row["sha256"]:
                raise ValueError("Source changed during inspection")
            if not meta.mod_id:
                item.update(source="inspection rejected", errors=[d.message for d in meta.diagnostics])
            else:
                if (meta.mod_id, meta.loader, meta.version) != (row["id"], row["loader"], row["version"]):
                    raise ValueError("Descriptor differs from supplied source record")
                item.update(source="passive archive inspection", assets=inventory(assets(path)),
                            observed=meta.required_dependencies,
                            graph={side: resolve(meta, {}, side)[0] for side in ("client", "server")})
                if digest(path) != meta.sha256:
                    raise ValueError("Source changed during inventory")
        output.append(item)
    return dict(game=GAME, records=output)


if __name__ == "__main__":
    import sys
    print(json.dumps(evidence(sys.argv[1:]), indent=2, sort_keys=True))
