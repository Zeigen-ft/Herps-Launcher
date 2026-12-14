# Herps 3.1 • Google Antigravity assignment

You own workstream 3, Porting Studio, in Zeigen-ft/Herps-Launcher. Start from the supplied source snapshot on a separate branch. Return a patch and tests to the owner. The installed Herps 3.0 launcher, Dual Host buttons, Felled paths, profiles and world files must be preserved.

## Work split

1. Codex owns the Herps loader and converted package dependencies in herps_launcher/port_lock.py. First delivery covers exact version pins, ID checks, SHA-256, side compatibility and ordering. Runtime integration and new engine capabilities remain future work.
2. Codex owns the server API and integration in herps_launcher/server_preflight.py. First delivery compares staged packages offline. Server event adapters, permission enforcement, the live connection check and dedicated server parity tests remain future work.
3. Google Antigravity owns the source importer and Porting Studio UI. Extend herps_launcher/javamods/ and tests/test_javamods_*.py. Keep changes to app.py limited to mounting the page if necessary. Coordinate changes to public APIs before modifying the two Codex modules, core.py, the engine or hosting code.

## Deliverables for workstream 3

- Start with JavaModsPage, JavaModLibrary and inspect_jar. Preserve passive bounded archive inspection. Read plugin.yml and paper-plugin.yml safely, distinguish Bukkit and Paper, report API version, dependencies, optional dependencies, load order, commands and permissions. Reject ambiguous metadata and duplicate identifiers. Do not execute downloaded Java code. Keep the current limits for imports. Report oversized files clearly.
- Preserve Fabric predicates, Forge and NeoForge ranges, side rules, exclusions, nested dependencies and exact source hashes. Resolve the transitive graph using the appropriate loader semantics. Show missing, conflicting, cyclic, optional and unresolved requirements separately. A bare Maven version may be a recommendation. Never coerce a range to an exact binary pin. Store verified local dependency digests with the analysis.
- Add drag and drop and file selection, an asynchronous analysis view, cancellation, dependency details, a feature report and export. Reuse the existing supported data conversion backend. Identify every unsupported event, renderer, mixin, registry and custom behavior. Paper plugins with no implemented adapter stay analysis-only. Never rename a JAR to a Herps package. No new archive extensions are registered in 3.0.
- Feed only converted .hmod files into the shared API below. Present source dependencies and runtime dependencies separately. Require a reviewed target mapping. Disable install on unresolved required target dependencies, incompatible engine, wrong side or digest mismatch. Partial conversions require explicit review and a new test profile. Never label a stand-in as equivalent.
- Test Windows and macOS layouts at small and large sizes. Supply synthetic Paper, Bukkit, Fabric, Forge and NeoForge fixtures covering valid imports, malformed archives, optional dependencies, conflicts, cycles, wrong sides, absent backends and cancellation. Return a git patch, test commands and results, screenshots, and a list of unresolved features. Do not publish or bundle private mod assets.

## Shared API v1

Use Python 3.12. Run commands from the repository root. The ZIP includes the launcher source and coordination tests. The full checkout is needed for engine builds. Install the pinned UI dependencies from herps_launcher/requirements.txt for Qt work.

```python
from herps_launcher.port_lock import build_lock, verify_side
from herps_launcher.server_preflight import check_pair

# Each key is the converted manifest ID. Each value maps dependency IDs
# to exact target versions. An empty map explicitly means independent.
lock = build_lock(all_target_paths, {"base": {}, "panel": {"base": "1.0"}})
client_order = verify_side(lock, client_paths, "client")
report = check_pair(lock, client_paths, server_paths)
```

build_lock reads one file per selected ID across both sides. Pass a reviewed dependency map for all selected IDs. It does not infer source dependency mappings or download dependencies. Keep the reviewed lock independent of the files being checked. Rebuilding it from the candidate files during verification defeats pinning. The caller must handle invalid input and archive or file errors without altering the active profile. Treat the returned order as a plan. The physical engine version and actual mod activation need separate runtime checks.

For integration, run `python -m unittest discover -s tests -p test_port_lock.py`. See preview03.lock.json, source-requirements.json and expected-pair.json next to this file. The original JAR requirements are recorded verbatim for the four supplied builds. These snapshots do not resolve transitive dependencies. The Cataclysm source exceeds the current launcher archive cap. Its metadata was inspected separately.

With the private Preview 03 pack available, stage only the selected .hmod files in two empty directories. Client gets all four. Server gets AdventureZ, Stalwart Dungeons and Cataclysm. Run the following command, replacing the last two arguments with the directory paths.

```sh
python -m herps_launcher.server_preflight docs/porting/preview03.lock.json CLIENT_DIR SERVER_DIR
```

Expect the output in expected-pair.json. Then change one copy, remove a shared mod, or add Vantage to the server. Each must fail. No server is started. A passing result means the staged files match. Keep gameplay unverified until both local and dedicated multiplayer tests pass against original behavior.

## Merge and release checks

Codex integrates the Studio patch after the API tests pass. Test each original loader in its own compatible runtime. Compare startup, permissions, events, recipes, rendering, AI, drops, save and reload, two-player join and reconnect, and server latency with the original versions. Record any intentional differences. Test only disposable worlds. A release claiming parity requires evidence for every required dependency and behavior on both supported operating systems.
