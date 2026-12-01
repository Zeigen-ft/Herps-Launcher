# Performance server results

## Phase 1 — deployment baseline

The baseline is Herps-Launcher main at b292a48c279c2b718a5395fe5558f2ff83dcea30, using Horizon 7301f6f. The relocated upstream archive pins the same source commit. The dedicated profile adds a bind override, excludes the code runtime, bypasses content overlays at the loader and checks the native registry. No real players or prepared resources were supplied for a live measurement in this checkout.

| Metric | Before | After phase 1 |
| --- | --- | --- |
| Live TPS / mean / P95 MSPT | Not measured | Not measured |
| Physical-host gameplay / Tailscale join | Not run | Not run |

Existing reports from other branches and player counts are not a matched baseline. Linux launcher configuration and invalid-input tests exercise tooling only. The connected smoke test requires a real prepared resource directory.
