# Run the Herps 26.3 performance server

Install Git, Python 3.11 or newer, Rust through rustup, and a native linker (Linux C build tools or Visual Studio Build Tools with Desktop development with C++ and a Windows SDK). Rustup reads the committed toolchain file. Allow several GB for an initial optimized build. Provision your own prepared Minecraft Java 26.3 resources. The Windows launcher's Setup prepares these from your licensed client, matching official server JAR and JDK 25. See [resource preparation](../../INSTALLATION.md#prepare-legitimate-minecraft-resources). On a Linux server you can copy that prepared resources directory from your own PC. Java is used for preparation.

```sh
git clone --branch feature/herps-performance-server https://github.com/Zeigen-ft/Herps-Launcher.git
cd Herps-Launcher
./scripts/perf-server/run.sh init
./scripts/perf-server/run.sh build
./scripts/perf-server/run.sh
```

On Windows use x64 PowerShell in the checked-out repository with the MSVC x64 toolchain. The locally built server uses the Visual C++ x64 runtime installed alongside those build tools. Substitute `.\scripts\perf-server\run.ps1` for the shell script in every command. The first run also generates the commented TOML config if you skip `init`. The engine checks the Minecraft EULA. After reviewing https://aka.ms/MinecraftEULA, set `eula=true` in the data directory's eula.txt if you agree. Run the same command again. Wait for `Done`. Type `stop` in the server console to save and exit.

The default config lives in `performance-server/config.toml` under the Herps support folder: `%LOCALAPPDATA%\Herspers Minecraft` on Windows, `~/Library/Application Support/Herspers Minecraft` on macOS, or `$XDG_DATA_HOME/Herspers Minecraft` (normally `~/.local/share/Herspers Minecraft`) on Linux. Use `--config PATH` to choose another location. Paths in the file are relative to its parent. Use single-quoted literal strings for Windows backslashes in TOML.

| Setting | Default | Effect |
| --- | --- | --- |
| data_dir | `data` beside the config | Holds server.properties, EULA, logs, and the world. |
| world | `world` | World folder name under data_dir. |
| resources | empty | Uses `resources/26.3` under the Herps support folder. Set an absolute path to use a different prepared copy. |
| bind | `127.0.0.1` | Numeric address on this host. For Tailscale use the host's own Tailscale address. |
| port | `25565` | TCP port. |

Override those settings per launch with `--data-dir`, `--world`, `--resources`, `--bind`, and `--port`. For an existing private host, stop it, make a complete offline backup, and point data_dir at a **copy** of its server folder first. Set world to its actual level-name. Keep its existing server.properties, Tailscale access rules and private player names. Bind to the same Tailscale IP and port. The engine uses the existing online-mode setting. Only one host may open a world. Never open a world that relies on modded items or blocks under a mod-free profile. WASM code mods, native source mods and .hmod content overlays are excluded; vanilla world datapacks and gamerules still work.

To update, stop the server, record `git rev-parse HEAD`, back up the data, run `git pull --ff-only` on the feature branch and start again. The scripts prepare the pinned source and let Cargo rebuild stale release artifacts. To roll back, stop the server, check out the recorded SHA with `git switch --detach SHA` and launch with the same config. Return with `git switch feature/herps-performance-server`. Use a backup copy if a world requires an older format.

## Host from Herps Launcher on Windows

With the release executable already built, open **Multiplayer → Host performance server** in a launcher built from this branch. On the first use, select the checkout where you built the server, the folder containing `level.dat` inside your backed-up server copy, and the TCP port. The launcher remembers those choices. Use **Configure performance server…** to change them.

Start Tailscale and stop any server already using that world or port. The launcher opens the built executable in a separate console, binds to this PC's Tailscale IPv4 address, and uses the standard prepared Herps resources and the selected world's existing server settings. Both selector optimizations are enabled. Wait for `Done` before joining and type `stop` in the server console to save and exit. Build from the checkout again when updating the server executable.

## Verify a connection

After reviewing the EULA, run `python scripts/perf-server/smoke.py --accept-eula` (use `python3` on Linux). It creates a disposable loopback host, connects over the actual Minecraft status protocol, verifies its unique MOTD and version, and checks the engine's mod inventory. It shuts down that process and cleans up its temporary world. Manual gameplay and Tailscale reachability need a real client.

## Performance controls

Both switches default to `true`. To use the unoptimized baseline, set both false in the config, stop and restart the host. Change either one independently to isolate its effect. An older config without these keys uses the defaults. These switches affect CPU work on the host. They do not change player visibility, distance settings, lighting rules or wire protocol.

| Setting | Default | Effect |
| --- | --- | --- |
| typed_selectors | true | Narrow candidate discovery for exact player and marker types before resolving entity IDs. Selectors with scoreboard, team, NBT, or predicate side effects retain the full traversal. |
| lazy_rotations | true | Skip reading an entity's yaw and pitch when a selector has neither rotation constraint. |

## Benchmark on your server

Stop other workloads you can spare. Use the same committed source, machine, power mode and prepared resources for both arms. Review the Minecraft EULA. In the repo run:

```sh
python3 scripts/perf-server/benchmark.py --accept-eula
python3 scripts/perf-server/benchmark.py --accept-eula --after-first
```

Use `python` on Windows. Optional flags include `--config PATH`, `--seconds 60`, `--output PATH` and `--offline` after caching dependencies. The script builds the release engine and its matching Horizon bot client. Each arm starts a **new loopback world** with fixed seed 12345, view distance 8, simulation distance 6 and three standing clients. Only the isolated benchmark and smoke hosts use offline test identities. The benchmark creates 64 tagged armor stands and a marker near a connected player. A small vanilla tick function runs eight identical player/marker queries per tick. The harness checks the fixture, warms up for ten seconds, captures the engine's report, verifies the connected count, and stops its own processes. Gameplay changes from the fixture stay in these new worlds.

Before turns both switches off. After turns both on. Raw reports and worlds stay in fresh subdirectories under the displayed output path, by default next to the config in `benchmarks/`. Paste only the printed table with the commit and host description. Lower median or tail tick times are better; the 20 TPS target allows 50 ms per tick. Compare mean and P95/P99 MSPT, `tick_functions` and ticks over 50 ms across repeats in both orders. Similar TPS at the 20 TPS cap can conceal CPU headroom. The bots share the server CPU. This is a fixed synthetic workload, not a physical multiplayer acceptance test.

For a quick CPU-only check without Minecraft assets, run `python scripts/perf-server/micro.py`. This measures just normalized type-ID comparison (ns per comparison) with the same Rust routine as the optimized server. Keep those numbers separate from whole-server MSPT.

The smoke test also makes one real loopback play-protocol login with the pinned bot and requires at least one received terrain chunk. It needs the prepared resources even if the configuration tests passed.
