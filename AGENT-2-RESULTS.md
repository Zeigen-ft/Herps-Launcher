# Herps 3.1 · Agent 2 handoff

The supplied integrated snapshot identifies itself as `4dac48b3ecef28b0d9851af754eeae067543697d`.
That Git object was unavailable locally. I extracted Herps-Agent-2-Start.zip
(SHA-256 `4961a4aa187334d7c59e6b4ddb10c6c19af4daa2d0ea37550f5132200f4d77f9`)
into a new repository. The local tag `agent2-base` points to
`f5cb3ec0eeb985664087fbfb232879bdafaf04e4`. Original commit IDs are local.
Applying the mail patch creates new IDs.

| Milestone | Local commit |
| --- | --- |
| Model, texture and animation converter and walker fixture | `a755ad602d34796be3c73865f0a81f70ce37ec88` |
| Dependency graph and reviewed Modrinth selection | `7bd30d898262931688a00583501f4ca4f7a7e41e` |
| Studio workers and plugin reports | `5ee83b6c8585d363d892ccd1f8fc987df6f5b134` |
| Compatibility inventory and integrated-profile regression | `abcdec909897d235897cd932f46d96f9417d2f6d` |

The final documentation commit is identified by the last From line in the patch and the accompanying commit list.
No changes were made to Agent 1's files, shared contract, installation paths, lock implementation or native runtime.
No publication or deployment was performed.

## Integration

Start in a clean checkout containing the integrated base. Use a fresh branch.
Do not reapply the earlier Workstream 3 patch. If a newer checkout contains conflicts,
preserve its shared API and profile protections and review the conflicts before continuing.

```sh
git switch -c integration/agent-2 4dac48b3ecef28b0d9851af754eeae067543697d
git am --whitespace=error /absolute/path/Herps-Agent-2.patch
git diff --check 4dac48b3ecef28b0d9851af754eeae067543697d HEAD
python3.12 -m venv ../agent2-env
. ../agent2-env/bin/activate
python -m pip install -r herps_launcher/requirements.txt
python -m pip check
export QT_QPA_PLATFORM=offscreen
export HERPS_TEST_PORT_PACK=/absolute/path/to/trusted/horizon-port-pack
python -m unittest discover -s tests -p test_port_lock.py
python -m unittest discover -s tests -p 'test_javamods_*.py'
python -m unittest discover -s tests -p 'test_conversion_*.py' -v
python -m unittest discover -s tests -v
```

For a ZIP-only checkout, initialize and commit the clean extracted Herps-3.1 tree as in START-HERE.md,
then run the git am and test steps above. Keep the repository root on Python's import path.
Include ports.conversion in packaged builds. No new Python dependencies are required.

## Renderer smoke input

From the repository root, choose an unused output path.

```sh
python -m ports.conversion ports/conversion/walker ./walker-v1 \
  --geometry assets/herps_test/geo/walker.geo.json \
  --animation assets/herps_test/animations/walker.animation.json \
  --model-id herps_test:walker --texture herps_test:entity/walker
python -m ports.conversion.evidence > compatibility.json
```

The first command also accepts a bounded JAR path. Omit --animation for a static model.
The walker test compares parsed model.json with docs/porting/contract/model-v1.json.
Both local and JAR inputs yield byte-identical output trees. The original 32×32 PNG
maps to assets/herps_test/textures/entity/walker.png and is copied without transcoding.
Its SHA-256 is `328d80269fd4e0595aacb9833501bee4fbd93957a999212b4b471a1ffda7a7b9`.
Read coverage.json separately for source hashes, omitted assets and Java indicators.

For playback, check the leg at 0, 0.25, 0.5, 0.75 and 1 seconds for −20°, 0°, 20°, 0° and −20° on X.
Preserve absolute pivots and cube origins, Y up, 16 units per block, top-left pixel UVs,
additive local XYZ Euler degrees, then parent transforms. This is interpolation evidence only.
The converter does not play animation or register an entity.

## Studio workflow and boundaries

- In Java Mods → Sources, select an imported mod and choose JAR models, or use Asset folder
  on the directory containing assets/. Review the inventory and use Export model to choose
  the geometry, explicit texture, optional animation file and model ID. Select a parent folder
  for the new model-v1 directory. Existing output is refused.
- Supported input is one minecraft:geometry entry with positive boxes, box UVs, named bones,
  parent/pivot and bind rotation, plus time-keyed rotation vectors spanning each clip.
  Source coordinates must already follow the stated contract. Clip IDs use the final dotted
  name segment. Ambiguous names, unsupported transforms, expressions, per-face UVs and
  non-linear interpolation stop export with a diagnostic. Java models and custom renderer
  indicators are reported separately. No JAR or model folder is installed as a package.
- Resolve dependencies retains offline folder inspection. Modrinth is optional and requires
  confirmation. Enter a JSON object such as
  `{"library":{"project":"ProjectID","version":"VersionID"}}`, replacing both with exact
  Modrinth IDs. Include each approved transitive ID. Only missing required IDs are requested.
  No version search, arbitrary descriptor URL, automatic optional fetch or silent fallback.
  Review each side's graph. Unknown runtime versions and complex predicates remain unresolved.
  Bare Maven versions are recommendations. The graph API accepts explicit runtime versions
  for offline comparisons. Fabric provides aliases are checked for ambiguity.
- Network access uses GET https://api.modrinth.com/v2/version/{id} and one primary JAR on
  https://cdn.modrinth.com/data/{project}/versions/{version}/. Redirects are refused.
  API responses are limited to 2 MiB, archives to 64 MiB each, and the selected dependency
  set to 512 MiB. The 64-pin selection limit bounds traversal. Cached JARs under the selected
  profile's java-mods/modrinth are rehashed against the API SHA-512 before reuse. Metadata
  is re-requested on explicit online runs. The report retains source SHA-256 hashes.
  A digest verifies bytes only. Cancellation is cooperative between reads and stages,
  so an in-progress socket read, archive operation or backend call may finish first.
  Already verified cache entries can remain. Downloads were tested with mocked responses.
- Plugin map exports commands, permission declarations and static event candidates.
  Event names, listener markers and annotations do not prove callback registration.
  Detection is limited to 512 classes and 128 candidates per class with truncation flagged.
  Dynamic and obfuscated behavior remains unresolved. Paper and Bukkit stay analysis-only.
- Runtime still uses a separately reviewed lock with genuine .hmod inputs. Integrated
  single-player uses one combined folder. The regression re-reads the stored lock, checks
  disabled defaults for client/shared and server content and checks the active profile and
  sentinel save. The installation lookup is mocked in this test.

## Compatibility evidence

I inspected docs/porting/source-requirements.json, preview03.lock.json, ports/README.md,
ports/START-HERE.txt, the existing content and Cataclysm builders, and the Vantage HUD manifest.
No original JARs or corresponding private Preview 03 packages were available for this run.
All four original asset inventories are unknown. Zero original models or gameplay behaviors
were verified. The following source predicates are preserved verbatim in compatibility.json.
The builder descriptions refer to existing partial experiments. The tests use synthetic descriptors.

| Source | Declared requirements | Available work and remaining validation |
| --- | --- | --- |
| AdventureZ 1.6.2+26.3 · Fabric | cloth-config2 >=26.3.159, fabric-api >=0.166.2+26.3, fabricloader >=0.20.1, java >=25, minecraft >=26.3 | Item and recipe builder. Verify entity geometry, animation, AI, drops and item actions. |
| Stalwart Dungeons 1.2.8 · Forge | javafml [47,), minecraft [1.20.1] | Exact game conflict with 26.3. Structure and crafting builder. Verify registry migration, placement, rituals and encounters. |
| Cataclysm 3.33 · NeoForge | curios [9.2.2+1.21.1,), javafml [4,), lionfishapi 3.1, minecraft 1.21.1, neoforge [21.1.0,) | Multipart layout code. The bare game declaration supplies no 26.3 compatibility evidence. Prior handoff reports an oversized source. Keep import limits. Verify boss animation, combat, equipment and dependencies. |
| Vantage 0.2.0+mc26.3 · Fabric | fabric-api *, fabricloader >=0.19.5, java >=25, minecraft 26.3 | Independent vantage_hud 0.2.0 client implementation. Verify HUD layout, input, events and persistence. |

The evidence command optionally accepts local JAR paths with the declared digests.
It inventories readable assets without executing Java. No assumed GeckoLib content or gameplay parity.

## Tests

Python 3.12.14 on Linux x86-64, isolated environment, pinned requirements, Qt offscreen.
The trusted local horizon-port-pack SHA-256 was
`f11723d994de8ebed36bc3a979fabf2d85131cd983a6c0b6b0fb83ca008428ad`.

| Check | Before | After |
| --- | --- | --- |
| pip check | clean | clean |
| Shared API | 11 passed | 11 passed |
| Java Mods | 138 passed | 149 passed |
| Conversion | no suite | 5 passed |
| Full discovery | 558 passed, 0 failed, 19 skipped | 574 passed, 0 failed, 19 skipped |

The same 19 skips in both runs cover 12 PowerShell stack-repair tests, five Windows junction
tests, one macOS AppleScript check and one optional APK integration. Native Windows/macOS,
real provider responses, original-mod gameplay, rendering and multiplayer remain unverified.

## Questions for Agent 1

Can a future contract represent per-face UVs, per-cube pivots and rotations, scale/translation
and non-linear keyframes? Until specified, the v1 exporter rejects these. Which native builds
should receive the walker smoke test and the four original-runtime comparisons?

## Changed files

- herps_launcher/javamods/adapter.py
- herps_launcher/javamods/graph.py
- herps_launcher/javamods/metadata.py
- herps_launcher/javamods/modrinth.py
- herps_launcher/javamods/page.py
- herps_launcher/javamods/plugins.py
- herps_launcher/javamods/studio_dialogs.py
- ports/conversion/__main__.py
- ports/conversion/evidence.py
- ports/conversion/model.py
- ports/conversion/walker/assets/herps_test/animations/walker.animation.json
- ports/conversion/walker/assets/herps_test/geo/walker.geo.json
- ports/conversion/walker/assets/herps_test/textures/entity/walker.png
- tests/test_conversion_evidence.py
- tests/test_conversion_model.py
- tests/test_javamods_providers.py
- tests/test_javamods_ui.py
- docs/porting/AGENT-2-RESULTS.md
