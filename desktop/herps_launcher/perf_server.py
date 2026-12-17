"""Runtime command shared by the performance server and desktop launcher."""
import mmap
import os
from pathlib import Path
import platform


PERF_TARGET = Path(".cache/perf-target")


def release_binary(checkout):
    filename = "horizon-client.exe" if platform.system() == "Windows" else "horizon-client"
    return checkout / PERF_TARGET / "release" / filename


def supports_private_bind(binary):
    with binary.open("rb") as source:
        if not os.fstat(source.fileno()).st_size:
            return False
        with mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as image:
            return image.find(b"HERPS_PERF_BIND") >= 0


def launch(cfg, binary):
    data = cfg["data_dir"]
    cmd = [str(binary), "--resources", str(cfg["resources"]), "--game-dir", str(data),
           "--dedicated", "--nogui", "--world", cfg["world"], "--port", str(cfg["port"])]
    env = os.environ | {
        "HERPS_PERF_BIND": cfg["bind"], "HORIZON_HOME": str(data),
        "HERPS_PERF_TYPED_SELECTORS": str(int(cfg.get("typed_selectors", True))),
        "HERPS_PERF_LAZY_ROTATIONS": str(int(cfg.get("lazy_rotations", True))),
    }
    return cmd, env


def open_terminal(state, folder, command, env):
    """Run the host with an interactive console for the server's stop command."""
    import shlex
    import subprocess
    import tempfile

    overrides = {key: value for key, value in env.items()
                 if key in ("HERPS_PERF_BIND", "HORIZON_HOME", "HERPS_MODEL_PREVIEW_DIR",
                            "HERPS_PERF_TYPED_SELECTORS", "HERPS_PERF_LAZY_ROTATIONS")}
    overrides.update(HORIZON_NO_AUDIO="1", HORIZON_LAUNCHER_NO_SELF_UPDATE="1")
    with tempfile.NamedTemporaryFile(mode="w", suffix=".command", prefix="Host-", dir=state,
                                     encoding="utf-8", delete=False) as script:
        path = Path(script.name)
        script.write('#!/bin/bash\nset -e\n/bin/rm -f "$0"\n')
        script.write("cd " + shlex.quote(str(folder)) + "\n")
        for key, value in overrides.items():
            script.write(f"export {key}={shlex.quote(value)}\n")
        script.write("exec " + shlex.join(command) + "\n")
    path.chmod(0o700)
    try:
        subprocess.run(["/usr/bin/open", "-a", "Terminal", str(path)], check=True)
    except (OSError, subprocess.CalledProcessError):
        path.unlink(missing_ok=True)
        raise
