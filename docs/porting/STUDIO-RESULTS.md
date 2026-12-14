# Workstream 3 | Porting Studio

The base is Herps-3.1-Antigravity.zip, SHA-256
`e0ecffce9e6afa186a2a96a9f260f22afce6b93a3b4c3f14e29ad695ca1530cd`.
The separate source dependency JSON matches source-requirements.json byte for byte.
The patch includes the existing repository's synthetic fixture generator because the ZIP omitted it.
If your checkout already has the identical generator, use
`git apply --exclude=tools/make_javamods_fixtures.py Workstream-3.patch`.
The older 0.2 checkout lacks the shared modules. Apply to the 3.1 snapshot or a matching integration branch.

## Using the Studio

Open **Java Mods → Sources**. Choose or drop one local JAR, then use **Analyze** or
**Resolve dependencies** to select a local dependency directory. Review the source graph for
each side. Export JSON or text to retain full findings. Discard stops subsequent copies and backend
calls and waits for any current call to finish before dropping the result.

**Data ports** retains the existing backend's validated standalone folder workflow.
Unsupported and partial results cannot use it. Bukkit and Paper have no adapter.
No JAR is repackaged or run.

**Runtime** accepts a reviewed v1 lock, or an exact target map such as
`{"base": {}, "panel": {"base": "1.0"}}` with a separate reference folder of converted
.hmod files. Review every ID, dependency, side and hash. Save the lock separately.
Verify independently staged client and server directories. Cancel the server chooser
only for a lock without server packages. Verification checks the configured installation
and does not start a server. After explicit review, install disabled client packages into
a fresh test profile. The current profile stays selected. Server deployment is outside this flow.

## Reproduction and results

Linux x86-64, Python 3.12.14, PySide6 Essentials and shiboken6 6.8.3, PyYAML 6.0.2.
Use the pinned launcher requirements. The locally built horizon-port-pack used here had SHA-256
`f11723d994de8ebed36bc3a979fabf2d85131cd983a6c0b6b0fb83ca008428ad`.
No executable or private mod assets are included.

Run from the patched root with a trusted local backend. Set STUDIO_CAPTURES to an existing
directory for the optional four PNGs.

```sh
export HERPS_TEST_PORT_PACK=/absolute/path/to/horizon-port-pack
export QT_QPA_PLATFORM=offscreen
python -m unittest discover -s tests -p test_port_lock.py
python -m unittest discover -s tests -v
```

- Baseline with restored fixture helper passed 126 tests.
- Shared API passed 4 of 4. Full suite passed 140 of 140, including those four, with zero skips.
- Clean ZIP application and a second full suite passed. Tests cover changed pins, profile rollback,
  malformed metadata, side conflicts, cancellation, missing backends, and synthetic descriptors for
  all four supplied requirement records. The synthetic archives have their own hashes.
- Qt offscreen checks at 800×600 and 1440×900 use mocked Windows and Darwin platform branches
  and Windows and Fusion styles, respectively. The small layout scrolls vertically.
  These captures cannot establish native platform behavior.

## Remaining verification and limitations

- Run native Windows and macOS checks with physical installations. Verify Dual Host, Felled,
  performance, world persistence, and the actual game on disposable profiles.
- The private Preview 03 files and original mod runtimes were unavailable. Dedicated multiplayer,
  startup, join, reconnect, events, permissions, rendering, recipes, AI, drops and latency remain unverified.
- Class names, constant-pool indicators, descriptors and backend findings cannot identify every
  dynamically registered or obfuscated behavior. Java execution, custom adapters, registry translation,
  mixin conversion and gameplay equivalence remain unsupported.
- The source resolver uses local candidates, numeric constraints and explicit declarations.
  It does not download libraries or select between duplicate providers. Complex qualifiers,
  unknown runtime versions and unsupported predicates may remain unresolved. Embedded archives
  are inspected as evidence and block automatic carry-over. Bare Maven recommendations never
  supply exact target pins.
