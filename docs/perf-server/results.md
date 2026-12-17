# Performance server results

## Phase 1 — deployment baseline

The baseline is Herps-Launcher main at b292a48c279c2b718a5395fe5558f2ff83dcea30, using Horizon 7301f6f. The relocated upstream archive pins the same source commit. The dedicated profile adds a bind override, excludes the code runtime, bypasses content overlays at the loader and checks the native registry. No real players or prepared resources were supplied for a live measurement in this checkout.

| Metric | Before | After phase 1 |
| --- | --- | --- |
| Live TPS / mean / P95 MSPT | Not measured | Not measured |
| Physical-host gameplay / Tailscale join | Not run | Not run |

Existing reports from other branches and player counts are not a matched baseline. Linux launcher configuration and invalid-input tests exercise tooling only. The connected smoke test requires a real prepared resource directory.

## Phase 2 — datapack selector comparisons

Two independent switches preserve the existing command filter and results. Exact player and marker selectors can filter data-defined entity types before resolving unrelated IDs. A second switch avoids yaw and pitch lookups when a command has no rotation constraints. The engine also reports `tick_functions` within `tick_mobs`. One includes the other when reading a native report.

| Workload and metric | Before | After |
| --- | ---: | ---: |
| Type-ID comparison, median ns per ID — **sandbox, not representative** | 26.96 | 9.43 |
| Three-client fixed-world benchmark, TPS / mean / P95 / P99 MSPT | Not run on owner's host | Not run on owner's host |
| Physical Tailscale join and gameplay | Not run | Not run |

The Linux x86_64 sandbox ran Rust 1.95.0 in optimized mode. Each sample compares 650 synthetic IDs for 500 passes, with 11 alternating samples per variant and identical asserted match counts. Only the normalized type comparison is timed. The result excludes selector traversal, networking, disk, renderer and server scheduling. It establishes neither gameplay acceptance nor an improvement in whole-server TPS. Reproduce with `python scripts/perf-server/micro.py`.

The three-player gameplay report on the earlier optimized branch measured 19.42 TPS, 49.64 ms mean, 63.34 ms P95 and 34.32 ms/tick in functions. Its settings, build and workload differ from this profile. It is context for choosing the optimization, not either column of the comparison.

Linux configuration, protocol framing, loopback status probe, native Rust predicate tests and checksum-locked source verification were exercised. Phase 1's hosted Windows assertion compared short and long spellings of a temp path; Phase 2 canonicalizes the expected path. The release entry-point test reaches the engine's EULA gate without assets. A real connected world smoke and the three-player benchmark require the owner's legally prepared resources. Run the commands in [DEPLOY.md](DEPLOY.md) on the server and paste the summarized table.

## Phase 3 — Windows reinstall verification

Phase 2's native Linux release passed the EULA-gate test. Windows passed Rust formatting, Clippy, the native selector tests and configuration entry-point checks. [Performance server CI](https://github.com/Zeigen-ft/Herps-Launcher/actions/runs/46570632340)

The Phase 1 Windows packaging evidence shows that setup, installed launcher workflows, replacement, the first uninstall and the reinstalled smoke all succeeded. Inno Setup assigned the reinstall `unins001.exe`. The verifier then tried the old `unins000.exe` path and stopped. The verifier now reads the currently registered uninstaller, validates its location inside the disposable install, and checks shortcuts and data hashes after both uninstalls. A portable regression covers a stale numbered executable, a missing file, an external path and unexpected arguments. The benchmark fixture also declares the pinned engine's minimum and maximum datapack format, both 121. [Installer run](https://github.com/Zeigen-ft/Herps-Launcher/actions/runs/46567387844)

| Host verification | Before | After |
| --- | --- | --- |
| Three-client TPS and MSPT on the owner's server | Awaiting host run | Awaiting host run |
| Physical multiplayer over Tailscale | Not run | Not run |

No engine optimization changed in Phase 3. The selector timing in Phase 2 still describes only the isolated sandbox comparison.

## Phase 4 — source-built Windows verification

The preceding Windows CI release process built successfully and reached the native EULA prompt. Its next assertion reused the portable installer's DLL policy and failed on the two Visual C++ runtime libraries. The source deployment requires the x64 MSVC build tools. Its test now inspects the 64-bit PE header directly to verify the required 16 MiB stack. Portable installer policy and server code are unchanged in this phase. The isolated header read also found 16,777,216 bytes on a cached reference Herps x64 engine. [Windows CI finding](https://github.com/Zeigen-ft/Herps-Launcher/actions/runs/46570632340/job/142380605740)

| Measurement | Before | After |
| --- | --- | --- |
| Three-client TPS, mean and tail MSPT on the owner's hardware | Awaiting host run | Awaiting host run |

## Phase 5 — prepare for Windows host testing

The Linux and Windows performance jobs passed the source-built release and native EULA gate checks. The macOS desktop jobs passed. The Windows desktop job stopped while fetching the mixin tool from the old GitHub URL. The contributor fork contains the [exact GitHub-verified upstream merge](https://github.com/reservedbytes/horizon-mixins/commit/4342a0bfbe71d4d14185528d64e496d6022f16a1) in its published history. The desktop launcher now fetches from that fork with the same revision pin and locked dependencies. [Performance CI](https://github.com/Zeigen-ft/Herps-Launcher/actions/runs/46574306855) · [Windows desktop failure](https://github.com/Zeigen-ft/Herps-Launcher/actions/runs/46574306890/job/142392853831)

The shared smoke and benchmark harness explicitly disables the engine's default empty whitelist in its fresh loopback worlds so the test clients can join.

## Phase 6 — owner's Windows host verification

On Windows AMD64 at `fd671bf62441e52886fa57258bf11af30132f496`, the disposable loopback smoke passed Minecraft 26.3 status, one bot login, terrain receipt, and zero loaded mods. A Horizon client joined a separate disposable world over Tailscale with `online-mode=false`, and the server saved players and worlds on shutdown. Block persistence across a restart remains unverified.

Each benchmark arm used a fresh loopback world, three standing bots, and a 60-second measurement. Before disabled both optimizations and After enabled both. The host's CPU model and RAM were unreported.

| Run order | Profile | TPS | Mean MSPT | P95 MSPT | P99 MSPT | Tick functions ms/tick | Ticks >50 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Before first | Before | 20.01 | 7.49 | 15.02 | 17.51 | 1.38 | 0 |
| Before first | After | 20.01 | 8.15 | 14.69 | 16.65 | 0.99 | 0 |
| After first | Before | 20.01 | 10.15 | 16.85 | 18.38 | 1.97 | 0 |
| After first | After | 20.01 | 8.66 | 15.46 | 17.50 | 1.02 | 0 |

Tick-function time fell by 28% and 48%, respectively, and P95 and P99 improved in both orders. Mean tick time rose in the first run and fell in the repeat. Every arm held about 20 TPS without a tick over 50 ms. These measurements describe the fixed three-bot workload.

At the benchmarked revision the Windows desktop job passed, including the native-mod compile and rollback check. The two macOS desktop jobs and the Linux and Windows performance jobs also passed. [Desktop CI](https://github.com/Zeigen-ft/Herps-Launcher/actions/runs/46615186934) · [Performance CI](https://github.com/Zeigen-ft/Herps-Launcher/actions/runs/46615186883)

## Phase 7 — start the performance server from Windows Multiplayer

The launcher remembers the built checkout, the selected server world, and its port. It opens the existing optimized executable in a separate console and uses this host's Tailscale IPv4 address. The owner's copied world was opened with the command-line entry point before the launcher change. The launch command and saved selections passed the offscreen Qt test with a fixture executable. A native Windows click-to-host trial remains pending.
