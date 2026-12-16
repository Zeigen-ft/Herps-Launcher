"""Probe a trusted, freshly built engine. Never called on user imports."""
import json
from pathlib import Path
import subprocess

from herps_launcher import core


REQUIRED = {"--resources": "DIR", "--game-dir": "DIR", "--session-stdin": None,
            "--quickPlaySingleplayer": "WORLD", "--quickPlayMultiplayer": "HOST[:PORT]"}


def validate(report):
    if not isinstance(report, dict) or report.get("launch_api") != "0.1.0":
        raise ValueError("Incompatible launch API")
    if report.get("minecraft") != core.GAME:
        raise ValueError("Unexpected game version")
    options = report.get("options")
    if not isinstance(options, list):
        raise ValueError("Missing option list")
    seen = {}
    for option in options:
        if not isinstance(option, dict) or not isinstance(option.get("name"), str) or "value" not in option:
            raise ValueError("Malformed launch option")
        if option["name"] in seen:
            raise ValueError("Duplicate launch option")
        seen[option["name"]] = option["value"]
    for name, value in REQUIRED.items():
        if name not in seen or seen[name] != value:
            raise ValueError(f"Missing or incompatible launch option {name}")


def check(engine: Path, expected_sha256: str):
    if engine.is_symlink() or not engine.is_file() or core.digest(engine) != expected_sha256:
        raise ValueError("Engine does not match the selected build")
    process = subprocess.run([str(engine.resolve()), "--launch-api"], stdin=subprocess.DEVNULL,
                             capture_output=True, timeout=60, check=True)
    report = json.loads(process.stdout)
    validate(report)
    if core.digest(engine) != expected_sha256:
        raise ValueError("Engine changed during the probe")
    return {"engine_sha256": expected_sha256, "launch_api": report["launch_api"],
            "minecraft": report["minecraft"], "startup_verified": True, "gameplay_verified": False}
