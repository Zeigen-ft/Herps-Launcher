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
