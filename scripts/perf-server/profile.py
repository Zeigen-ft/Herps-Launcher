"""Build and launch the checksum-locked, mod-free Herps dedicated server."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[2]
FEATURE = "herps-performance-server"
LOCK = json.loads((ROOT / "upstream.lock.json").read_text())
TARGET = ROOT / ".cache" / "perf-target"
CONFIG = """# Herps performance server for Minecraft 26.3. Relative paths start beside this file.
# Keep your normal server and a backup. Use a new directory for your first test.
data_dir = "data"
# A single folder name inside data_dir. Set this explicitly for an existing world.
world = "world"
# Empty uses the standard Herps launcher 26.3 prepared resources directory.
resources = ""
# Loopback is local only. For private multiplayer use your host's Tailscale IP.
bind = "127.0.0.1"
port = 25565
# Pre-filter player and marker selectors before resolving unrelated entity IDs.
# Set false to use the baseline candidate discovery order and work.
typed_selectors = true
# Skip the rotation lookup when a selector has no pitch/yaw constraints.
lazy_rotations = true
"""


def support():
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "Herspers Minecraft"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Herspers Minecraft"
    return Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "Herspers Minecraft"


def config_path(path):
    return (path or support() / "performance-server" / "config.toml").expanduser().resolve()


def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as out:
            out.write(CONFIG)
        print(f"Created {path}", flush=True)
    except FileExistsError:
        pass


def read_config(args):
    path = config_path(args.config)
    initialize(path)
    defaults = tomllib.loads(CONFIG)
    with path.open("rb") as src:
        overrides = tomllib.load(src)
    for key, value in overrides.items():
        if key not in defaults or type(value) is not type(defaults[key]):
            raise ValueError(f"Unknown setting or invalid type for {key} in {path}")
    cfg = defaults | overrides
    for key in ("bind", "port", "data_dir", "world", "resources"):
        value = getattr(args, key, None)
        if value is not None:
            cfg[key] = value
    cfg["bind"] = str(ipaddress.ip_address(cfg["bind"]))
    if not 1 <= cfg["port"] <= 65535:
        raise ValueError("port must be 1..65535")
    name = cfg["world"]
    if not name.strip() or name in (".", "..") or any(c in name for c in '/\\:\0'):
        raise ValueError("world must be one directory name")
    if not cfg["data_dir"].strip():
        raise ValueError("data_dir must name a directory")
    for key in ("data_dir", "resources"):
        cfg[key] = (path.parent / Path(cfg[key]).expanduser()).resolve() if cfg[key] else support() / "resources/26.3"
    return cfg


def source_tree(offline):
    cmd = [sys.executable, str(ROOT / "tools/prepare_upstream.py")]
    if offline:
        archive = ROOT / ".cache/upstream" / LOCK["archive_sha256"][:12] / (LOCK["commit"] + ".tar.gz")
        cmd += ["--archive", str(archive)]
    tree = Path(subprocess.check_output(cmd, cwd=ROOT, text=True).strip())
    if (tree / "Cargo.lock").read_bytes() != (ROOT / "Cargo.lock").read_bytes():
        raise ValueError("Prepared engine Cargo.lock differs from the committed lock")
    return tree


def build(offline=False, *, bots=False):
    tree = source_tree(offline)
    cmd = ["cargo", "+" + LOCK["rust_toolchain"], "build", "--locked", "--release",
           "--no-default-features", "--features", "horizon-client/" + FEATURE, "-p", "horizon-client",
           "--bin", "horizon-client"]
    if bots:
        cmd += ["-p", "horizon-bots", "--bin", "horizon-bots"]
    if offline:
        cmd.append("--offline")
    env = os.environ | {"CARGO_TARGET_DIR": str(TARGET), "HORIZON_VERSION": LOCK["horizon_version"]}
    if os.name == "nt":
        # Match the game's 16 MiB stack requirement on Windows MSVC.
        if "CARGO_ENCODED_RUSTFLAGS" in env:
            flags = env["CARGO_ENCODED_RUSTFLAGS"]
            env["CARGO_ENCODED_RUSTFLAGS"] = "\x1f".join(filter(None, (flags, "-C", "link-arg=/STACK:16777216")))
        else:
            env["RUSTFLAGS"] = (env.get("RUSTFLAGS", "") + " -C link-arg=/STACK:16777216").strip()
    subprocess.run(cmd, cwd=tree, check=True, env=env)
    return TARGET / "release" / ("horizon-client.exe" if os.name == "nt" else "horizon-client")


def launch(cfg, binary):
    data = cfg["data_dir"]
    cmd = [str(binary), "--resources", str(cfg["resources"]), "--game-dir", str(data),
           "--dedicated", "--nogui", "--world", cfg["world"], "--port", str(cfg["port"])]
    env = os.environ | {
        "HERPS_PERF_BIND": cfg["bind"], "HORIZON_HOME": str(data),
        "HERPS_PERF_TYPED_SELECTORS": str(int(cfg["typed_selectors"])),
        "HERPS_PERF_LAZY_ROTATIONS": str(int(cfg["lazy_rotations"])),
    }
    return cmd, env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "init", "build"), default="run", nargs="?")
    parser.add_argument("--config", type=Path)
    for flag in ("--data-dir", "--world", "--resources", "--bind"):
        parser.add_argument(flag)
    parser.add_argument("--port", type=int)
    parser.add_argument("--offline", action="store_true", help="require cached engine archive and crates")
    args = parser.parse_args()
    if args.action == "build":
        print(build(args.offline))
        return 0
    cfg = read_config(args)
    if args.action == "init":
        print(config_path(args.config))
        return 0
    data = cfg["data_dir"]
    if not cfg["resources"].is_dir():
        raise ValueError(f"Set resources in {config_path(args.config)} to your prepared 26.3 directory")
    data.mkdir(parents=True, exist_ok=True)
    eula = data / "eula.txt"
    if not eula.exists():
        with eula.open("x", encoding="ascii") as out:
            out.write("# Review https://aka.ms/MinecraftEULA before changing this setting.\neula=false\n")
    cmd, env = launch(cfg, build(args.offline))
    print(f"Serving {data / cfg['world']} on {cfg['bind']} port {cfg['port']}. Console: stop to save.", flush=True)
    os.chdir(data)
    if os.name != "nt":
        os.execve(cmd[0], cmd, env)
    return subprocess.call(cmd, env=env)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"perf-server: {exc}")
