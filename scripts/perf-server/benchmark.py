"""Compare identical releases with both performance switches off and on, on the real host."""
from pathlib import Path
import json
import platform
import subprocess
import sys
import tempfile
import time

import profile as host
from smoke import arguments, server, status, wait_for


def workload(directory):
    pack = directory / "world/datapacks/herps_perf"
    files = {
        "pack.mcmeta": json.dumps({"pack": {"min_format": 121, "max_format": 121, "description": "Local selector benchmark"}}),
        "data/minecraft/tags/function/tick.json": '{"values":["herps_perf:tick"]}',
        "data/herps_perf/function/tick.mcfunction": "\n".join([
            "execute if entity @a if entity @e[type=minecraft:marker,tag=bench] run scoreboard players add #hits hp 1"
        ] * 8),
        "data/herps_perf/function/seed.mcfunction": "\n".join([
            "scoreboard objectives add hp dummy",
            'execute at @p run summon minecraft:marker ~ ~ ~ {Tags:["bench"]}',
            *['execute at @p run summon minecraft:armor_stand ~ ~ ~ {Tags:["bench"],Marker:1b,NoGravity:1b}'] * 64,
            "scoreboard players set #stands hp 0",
            "execute as @e[type=minecraft:armor_stand,tag=bench] run scoreboard players add #stands hp 1",
            "execute if score #stands hp matches 64 run say HERPS_PERF_FIXTURE_READY",
        ]),
    }
    for name, body in files.items():
        out = pack / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(body + "\n", encoding="utf-8")


def console(proc, command):
    proc.stdin.write(command + "\n")
    proc.stdin.flush()


def sample(cfg, engine, root, enabled, seconds):
    count = 3
    clients = engine.with_name("horizon-bots" + engine.suffix)
    cfg = cfg | {"typed_selectors": enabled, "lazy_rotations": enabled}
    props = ("level-seed=12345\nlevel-type=minecraft:flat\ngenerate-structures=false\n"
             "online-mode=false\nview-distance=8\nsimulation-distance=6\ngamemode=creative\n"
             "difficulty=peaceful\nspawn-protection=0\npause-when-empty-seconds=-1\n")
    with server(cfg, engine, root, props, setup=workload) as (proc, port, log):
        with (root / "bots.log").open("wb") as botlog:
            bots = subprocess.Popen([str(clients), "--server", f"127.0.0.1:{port}", "--bots", str(count),
                                     "--behaviour", "stand", "--seed", "12345", "--view-distance", "8",
                                     "--join-every", "1", "--seconds", str(seconds + 180)],
                                    stdout=botlog, stderr=subprocess.STDOUT)
            try:
                deadline = time.monotonic() + 100
                while status(port)["players"]["online"] != count:
                    if bots.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError("The three benchmark clients did not connect")
                    time.sleep(1)
                console(proc, "function herps_perf:seed")
                wait_for(proc, log, "HERPS_PERF_FIXTURE_READY", 30)
                time.sleep(10)
                console(proc, "execute if score #hits hp matches 1.. run say HERPS_PERF_TICK_ACTIVE")
                wait_for(proc, log, "HERPS_PERF_TICK_ACTIVE", 10)
                start = (root / "bots.log").stat().st_size
                console(proc, f"horizon-report {seconds}")
                wait_for(proc, log, "performance report written to", seconds + 90)
                with (root / "bots.log").open("rb") as stream:
                    stream.seek(start)
                    checks = [json.loads(line) for line in stream if line.startswith(b'{') and line.endswith(b'\n')]
                if not checks or any(row.get("online") != count or row.get("failed") for row in checks):
                    raise RuntimeError("Player count changed during measurement")
                report_file, = (root / "reports").glob("perf-*.json")
                report = json.loads(report_file.read_bytes())
                if report["players"] != count or report["ticks"]["count"] < 1:
                    raise RuntimeError("Incomplete server report")
            finally:
                if bots.poll() is None:
                    bots.terminate()
                try:
                    bots.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    bots.kill()
                    bots.wait()
    return report


def summary(report):
    ticks = report["ticks"]
    span = next(s for s in report["spans"] if s["name"] == "tick_functions")
    return [ticks["tps"], ticks["mspt"]["average"], ticks["mspt"]["p95"],
            ticks["mspt"]["p99"], span["ms_per_tick"], ticks["over_50_ms"]]


def main():
    parser = arguments(__doc__)
    parser.add_argument("--seconds", type=int, default=30, choices=range(10, 121), metavar="10..120")
    parser.add_argument("--after-first", action="store_true", help="reverse arm order on a repeat run")
    parser.add_argument("--output", type=Path, help="parent for a fresh directory of private raw data")
    args = parser.parse_args()
    cfg = host.read_config(args)
    if not cfg["resources"].is_dir():
        raise ValueError("Set resources to your prepared 26.3 directory before benchmarking")
    engine = host.build(args.offline, bots=True)
    parent = args.output or host.config_path(args.config).parent / "benchmarks"
    parent.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="perf-", dir=parent)).resolve()
    print(f"Private disposable worlds and reports: {run}", flush=True)
    results = {}
    for enabled in ([True, False] if args.after_first else [False, True]):
        label = "After" if enabled else "Before"
        results[label] = summary(sample(cfg, engine, run / label, enabled, args.seconds))
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=host.ROOT, text=True).strip()
    print(f"Commit {commit} | {platform.system()} {platform.machine()} | three stand bots | {args.seconds}s per arm")
    print("| Profile | TPS | Mean ms | P95 ms | P99 ms | Functions ms/tick | Ticks >50 ms |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for label in ("Before", "After"):
        print("| " + " | ".join(map(str, [label, *results[label]])) + " |")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, EOFError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
