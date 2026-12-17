"""Offline executable and manifest probes with private disposable paths."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from stage_runtime import core, runtime


def verify(binary):
    binary = binary.resolve()
    receipt = binary.with_name("runtime.json")
    if receipt.exists():
        data = json.loads(receipt.read_text())
        assert data == runtime.receipt(binary, data["target"])
        print("Runtime manifest and SHA-256 verified")
    with TemporaryDirectory() as d:
        env = dict(os.environ, HORIZON_HOME=d, HORIZON_LAUNCHER_HOME=d, XDG_DATA_HOME=d,
                   XDG_CONFIG_HOME=d, HOME=d, LOCALAPPDATA=d, HORIZON_NO_AUDIO="1",
                   HORIZON_TELEMETRY_URL="off", HORIZON_LAUNCHER_NO_SELF_UPDATE="1")
        def run(*args):
            return subprocess.run([binary, *args], cwd=d, env=env,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        api = run("--launch-api")
        assert api.returncode == 0 and json.loads(api.stdout)["minecraft"] == core.GAME
        print("Launch API confirmed", core.GAME)
        for ip in (None, "100.80.1.2", "0.0.0.0"):
            game = Path(d) / ("regular" if not ip else ip)
            game.mkdir()
            if ip:
                env["HERPS_PERF_BIND"] = ip
            else:
                env.pop("HERPS_PERF_BIND", None)
            result = run("--game-dir", str(game), "--home", d, "--dedicated", "--nogui", "--initSettings")
            print("settings-only bind", ip, "exit", result.returncode)
            if ip == "0.0.0.0":
                assert result.returncode != 0 and b"Tailscale" in result.stderr+result.stdout
            else:
                assert result.returncode == 0, result.stderr[-500:]
                assert (game/"server.properties").is_file()
                assert "eula=false" in (game/"eula.txt").read_text()


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(Path(path).name)
        verify(Path(path))
