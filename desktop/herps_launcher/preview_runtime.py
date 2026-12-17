"""Explicit preview runtime selection, scoped to a disposable locked profile."""
from pathlib import Path
from zipfile import ZipFile
import os

from . import core
from .port_lock import read_lock

ABI = "herps-3.1-round19-v1"
ROUND18_ABI = "herps-3.1-round18-v1"
ROUND17_ABI = "herps-3.1-round17-v1"
ROUND16_ABI = "herps-3.1-round16-v1"
PREVIOUS_ABI = "herps-3.1-round14-v1"
LEGACY_ABI = "herps-3.1-round11-v1"
MARKER = "herps-preview-runtime.json"
PACKS = {
    "adventurez": ("1.6.2+26.3", ("deer",)),
    "stalwart_dungeons": ("1.2.8", ("giddy", "reinforced")),
    "cataclysm": ("3.33.0", ("coral",)),
}
ENTITIES = {"deer": "adventurez:deer", "giddy": "stalwart_dungeons:giddy_blaze",
            "reinforced": "stalwart_dungeons:reinforced_blaze", "coral": "cataclysm:coral_golem"}


BOSS_MODELS = ("ender_guardian", "netherite_monstrosity", "ignis", "the_harbinger",
               "the_leviathan", "ancient_remnant", "maledictus", "scylla")
ENTITIES.update({key: "cataclysm:" + key for key in BOSS_MODELS})


def filename(triple):
    return "horizon-client.exe" if triple.endswith("windows-msvc") else "horizon-client"


def receipt(binary, triple):
    if binary.name != filename(triple) or binary.is_symlink() or not binary.is_file():
        raise ValueError("Expected the original staged horizon-client binary beside its receipt")
    if not os.access(binary, os.X_OK):
        raise ValueError("Preview binary is not executable. Re-extract the native package.")
    return dict(abi=ABI, game=core.GAME, horizon=core.REVISION, target=triple,
                sha256=core.digest(binary), packs={k: v[0] for k, v in PACKS.items()})


def inspect_runtime(path, *, abi=ABI):
    triple = core.target()
    if path.is_symlink() or path.name != "runtime.json":
        raise ValueError("Choose runtime.json from the matching prebuilt preview")
    binary = path.parent / filename(triple)
    data = core.read_json(path)
    expected = receipt(binary, triple)
    if abi in (ROUND18_ABI, ROUND17_ABI, ROUND16_ABI, PREVIOUS_ABI, LEGACY_ABI):
        expected["abi"] = abi
    if data != expected:
        raise ValueError("Wrong platform, build, game, pack versions or binary hash. Reinstall the matching preview.")
    return binary, data


def native_tables(mod, *, legacy=False):
    # Match the activation files checked by the staged engine.
    if mod.native or mod.id not in PACKS:
        return set()
    with ZipFile(mod.path) as archive:
        names = set(archive.namelist())
    if mod.id == "cataclysm" and mod.version == "3.33":
        required = {"data/cataclysm/horizon/item/gauntlet_of_guard.json",
                    "data/cataclysm/horizon/item/music_disc_ender_guardian.json",
                    "data/cataclysm/horizon/mob_effect/ghost_form.json",
                    "data/cataclysm/horizon/mob_effect/stun.json",
                    "data/cataclysm/horizon/mob_effect/ghost_sickness.json",
                    "data/cataclysm/horizon/mob_effect/blazing_brand.json"}
        if legacy:
            stun = "data/cataclysm/horizon/mob_effect/stun.json"
            if stun in names:
                return set()
            required.remove(stun)
        required.update(f"data/cataclysm/loot_table/entities/{key}.json"
                        for key in BOSS_MODELS if key != "ender_guardian")
        if not required <= names or "data/cataclysm/loot_table/entities/ender_guardian.json" in names:
            return set()
    return {name for name in PACKS[mod.id][1]
            if f"data/{mod.id}/loot_table/entities/{ENTITIES[name].split(':')[1]}.json" in names}


def verified_models(folder, lock):
    required = set()
    for key, item in lock["packages"].items():
        if key == "vantage_hud" and item["side"] == "client" and item["version"] == "0.2.0":
            continue
        full_cataclysm = key == "cataclysm" and item["version"] == "3.33"
        if (key not in PACKS or (item["version"] != PACKS[key][0] and not full_cataclysm)
                or item["side"] != "both" or item["api"] != "0.2"):
            raise ValueError(f"Unsupported preview package or version for {key}")
        required.update(PACKS[key][1])
        if full_cataclysm:
            required.update(BOSS_MODELS)
    if not required or folder.is_symlink() or not folder.is_dir() or {p.name for p in folder.iterdir()} != required:
        raise ValueError("Select the matching private models directory for this exact pack set")
    hashes = {}
    for name in sorted(required):
        base = folder / name
        if base.is_symlink():
            raise ValueError("Model directories must not be links")
        model = core.read_json(base / "model.json")
        if model.get("id") != ENTITIES[name]:
            raise ValueError(f"Unexpected entity in {name} export")
        if name in BOSS_MODELS:
            clips = model.get("clips")
            if (not isinstance(clips, list) or len(clips) != 5
                    or any(not isinstance(c, dict) or not isinstance(c.get("name"), str) for c in clips)
                    or {c["name"] for c in clips} != {"idle", "walk", "phase", "attack", "cast"}):
                raise ValueError(f"Rebuild the Round 10 animation set for {name}")
        ns, _, texture = model.get("texture", "").partition(":")
        if ns != ENTITIES[name].split(":")[0] or not texture:
            raise ValueError(f"Invalid {name} texture")
        image = base / "assets" / ns / "textures" / (texture + ".png")
        if not image.resolve().is_relative_to(base.resolve()) or not image.is_file():
            raise ValueError(f"Missing local texture for {name}")
        for file in (base / "model.json", image):
            if file.is_symlink():
                raise ValueError("Linked model files are not supported")
            hashes[file.relative_to(folder).as_posix()] = core.digest(file)
    return hashes


def snapshot(app, path, folder, *, legacy=False, previous=False, reviewed_abi=None):
    if app.config["profile"] == "default" or app.game.is_symlink():
        raise ValueError("Create a dedicated, non-default test profile first")
    if not app.port_lock_path.is_file() or app.port_lock_path.is_symlink():
        raise ValueError("Install the matching locked packages before selecting this runtime")
    lock = read_lock(app.port_lock_path)
    app.check_client_ports(lock)
    for mod in app.mods():
        if mod.id in lock["packages"] and mod.id in PACKS and native_tables(mod, legacy=legacy) != set(PACKS[mod.id][1]):
            raise ValueError(f"Missing native activation data for {mod.id}. Rebuild the matching preview.")
    abi = LEGACY_ABI if legacy else PREVIOUS_ABI if previous else ABI
    if reviewed_abi in (ROUND16_ABI, ROUND17_ABI, ROUND18_ABI):
        abi = reviewed_abi
    _, manifest = inspect_runtime(path, abi=abi)
    return dict(receipt=str(path.absolute()), models=str(folder.absolute()), runtime=manifest,
                model_hashes=verified_models(folder, lock), lock=lock)


def discover(app, lock_path):
    """Propose only a platform-specific bundle adjacent to this private set."""
    root = Path(lock_path).absolute().parent.parent
    marker = app.game / MARKER
    models = root / "models"
    runtimes = root / "runtimes"
    if (marker.exists() or marker.is_symlink() or not models.is_dir()
            or not runtimes.is_dir() or app.config["profile"] == "default"):
        return None
    receipt_path = runtimes / core.target() / "runtime.json"
    if not receipt_path.is_file():
        return None
    if any(p.is_symlink() or p.is_junction() for p in (runtimes, receipt_path.parent, models)):
        raise ValueError("Choose a local, unlinked preview bundle")
    return receipt_path, models


def select(app, path, folder, *, approved):
    selection = snapshot(app, path, folder)
    if selection != approved:
        raise ValueError("Preview changed during review. Inspect it again.")
    file = app.game / MARKER
    if file.is_symlink():
        raise ValueError("Refusing a linked runtime selection")
    old = core.read_json(file) if file.exists() else {}
    if not old and (app.game / "saves").exists() and any((app.game / "saves").iterdir()):
        raise ValueError("Choose a fresh preview profile without existing worlds")
    if old and old["lock"] != selection["lock"]:
        raise ValueError("World pack set changed. Create a separate profile.")
    if old.get("active") == selection:
        return
    previous = old.get("active") or old.get("previous")
    core.json_write(file, dict(lock=selection["lock"], active=selection,
                               previous=None if previous == selection else previous))


def rollback(app):
    file = app.game / MARKER
    if file.is_symlink():
        raise ValueError("Refusing a linked runtime selection")
    data = core.read_json(file)
    prior = data["previous"]
    if prior and prior["lock"] != data["lock"]:
        raise ValueError("Rollback would change the world pack lock")
    if prior:
        validate(app, prior)
    core.json_write(file, dict(lock=data["lock"], active=prior, previous=data["active"]))
    return bool(prior)


def validate(app, selection):
    path, folder = Path(selection["receipt"]), Path(selection["models"])
    # Existing approved profiles keep their exact old runtime and package lock.
    # All new selections still require the current ABI.
    abi = selection["runtime"].get("abi")
    if snapshot(app, path, folder, legacy=abi == LEGACY_ABI,
                previous=abi == PREVIOUS_ABI, reviewed_abi=abi) != selection:
        raise ValueError("Preview binary, models or locked packages changed. Restore the reviewed set.")
    return path.parent / filename(selection["runtime"]["target"]), folder


def resolve(app):
    file = app.game / MARKER
    if file.is_symlink():
        raise ValueError("Refusing a linked runtime selection")
    if not file.exists():
        if app.port_lock_path.exists() and any(app.enabled(m) and (native_tables(m) or native_tables(m, legacy=True)) for m in app.mods()):
            raise ValueError("Select a matching staged runtime in Mods for this locked preview")
        return None
    data = core.read_json(file)
    if not data["active"]:
        raise ValueError("Preview suspended. Restore the runtime or switch profiles. Clean startup remains available.")
    if data["active"]["lock"] != data["lock"]:
        raise ValueError("Restore the original world pack lock")
    return validate(app, data["active"])


ROUND22_ENGINE = "09ff8b6d410ee170b0ac260e4ef64d465d1187d7a9ae929d111bd8ffdc16e1a4"
ARMOR_SHA = "1276e836fa91e64b32a4ac95e9dbd2c9f7413fc06dcb410db4e20aa38749f743"


def launch_runtime(app, *, hosting=False):
    """Keep reviewed packages intact while upgrading the known Round 22 executable."""
    selected = resolve(app)
    if not selected:
        if hosting:
            raise ValueError("Select the matching preview runtime in Mods before hosting.")
        return None
    binary, models = selected
    bundled = Path(__file__).resolve().parents[1] / "engine" / "horizon-client.exe"
    if not bundled.is_file():
        if hosting:
            raise ValueError("Reinstall Herps 4.0.1 to restore the modded server engine.")
        return selected
    from herps_engine_payload import ENGINE_SHA
    current = core.digest(binary)
    if current == ENGINE_SHA:
        return selected
    if current != ROUND22_ENGINE:
        if hosting:
            raise ValueError("Use a Round 22 or Herps 4 four-mod profile to host.")
        return selected
    if core.digest(bundled) != ENGINE_SHA:
        raise ValueError("Reinstall Herps 4.0.1 to restore the verified game engine.")
    armor = binary.with_name("herps-armor.json")
    target = app.state / "runtimes" / ENGINE_SHA[:16]
    if armor.is_file():
        if core.digest(armor) != ARMOR_SHA:
            raise ValueError("Restore the original converted armor file before playing.")
        target = target / "armor"
        copied = target / armor.name
        if not copied.is_file() or core.digest(copied) != ARMOR_SHA:
            core.atomic(copied, armor.read_bytes())
    updated = target / bundled.name
    if not updated.is_file() or core.digest(updated) != ENGINE_SHA:
        core.atomic(updated, bundled.read_bytes())
    if core.digest(updated) != ENGINE_SHA:
        raise ValueError("Engine copy failed verification")
    return updated, models
