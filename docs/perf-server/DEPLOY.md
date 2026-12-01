# Run the Herps 26.3 performance server

Install Git, Python 3.11 or newer, Rust through rustup, and a native linker (Linux C build tools or Visual Studio Build Tools with Desktop development with C++ and a Windows SDK). Rustup reads the committed toolchain file. Allow several GB for an initial optimized build. Provision your own prepared Minecraft Java 26.3 resources. The Windows launcher's Setup prepares these from your licensed client, matching official server JAR and JDK 25. See [resource preparation](../../INSTALLATION.md#prepare-legitimate-minecraft-resources). On a Linux server you can copy that prepared resources directory from your own PC. Java is used for preparation.

```sh
git clone --branch feature/herps-performance-server https://github.com/Zeigen-ft/Herps-Launcher.git
cd Herps-Launcher
./scripts/perf-server/run.sh init
./scripts/perf-server/run.sh build
./scripts/perf-server/run.sh
```

On Windows use PowerShell in the checked-out repository. Substitute `.\scripts\perf-server\run.ps1` for the shell script in every command. The first run also generates the commented TOML config if you skip `init`. The engine checks the Minecraft EULA. After reviewing https://aka.ms/MinecraftEULA, set `eula=true` in the data directory's eula.txt if you agree. Run the same command again. Wait for `Done`. Type `stop` in the server console to save and exit.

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

## Verify a connection

After reviewing the EULA, run `python scripts/perf-server/smoke.py --accept-eula` (use `python3` on Linux). It creates a disposable loopback host, connects over the actual Minecraft status protocol, verifies its unique MOTD and version, and checks the engine's mod inventory. It shuts down that process and cleans up its temporary world. This is a status connection; manual gameplay and Tailscale reachability need a real client.
