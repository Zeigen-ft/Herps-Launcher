# AdventureZ deer development preview

This opt-in build adds one species to an isolated copy of the pinned engine. Use disposable test worlds and matched clients and server. Do not install the content pack in a normal 3.0 profile or alongside another AdventureZ build. The pack uses the same mod ID with different content and will fail existing lock checks. Do not disable those checks.

## Reproduction

Use Python 3.12 with herps_launcher/requirements.txt and nbtlib 2.0.4, Rust 1.95 and the pinned Horizon tools described in ports/README.md. Replace the uppercase paths with local paths. ENGINE and OUTPUT must be new folders. Use a clean Cargo target for the probe.

    python tools/stage_model_preview.py --deer ENGINE
    cargo check --manifest-path ENGINE/Cargo.toml -p horizon-client --locked --no-default-features
    cargo test --manifest-path ENGINE/Cargo.toml -p horizon-client --locked --no-default-features --lib
    python ports/build_deer_preview.py --adventure JAR --backend HORIZON_PORT_PACK --tool CARGO_HORIZON_MOD --output OUTPUT
    python ports/check_deer_preview.py OUTPUT/adventurez-deer-preview.hmod ENGINE/target/debug/deps
    python tools/check_model_pipeline.py
    cargo test --locked --manifest-path native/port_models/Cargo.toml

For a development session the client needs prepared Java 26.3 resources, a launcher-managed test home, and HERPS_MODEL_PREVIEW_DIR pointing to a reviewed exported adventurez:deer or synthetic herps_test:walker. The model loads once per process. The fallback mesh is a cow. Try /summon adventurez:deer and /place template adventurez:practice/deer in a disposable creative world with the matching development pack. Both commands still need live verification.

## Scope

The reviewed AdventureZ 1.6.2 JAR defines a 1.4 by 1.8 creature with health 10 and movement speed 0.215. The preview reuses common passive animal defaults, approximates eye height and the baby collision scale and registers a separate species. Goals follow DeerEntity.registerGoals. EscapePlayerGoal checks for a nearby player within four blocks, samples DefaultRandomPos with ranges 12 and 4 and navigates at speed 2 until finished. It does not deliberately choose a direction away from the player. Short grass, tall grass and fern are the food and temptation items. Age and health are covered by an NBT round trip.

The isolated deer build uses a versioned login query if the prepared,
lock-verified content root contains the deer loot table. The server requires
a matching answer before accepting the connection. It then uses a reserved
entity type for deer, independent of any vanilla type or spawn payload. A
configuration reload keeps the server's startup protocol. Restart the
server after staging the pack. The pairing and login tests exercise packet
transport and tracker behavior. They do not replace a live two-client session.

The private pack changes the forest encounter and practice templates to deer. The staged engine also adds a weighted forest spawn entry from the pinned AdventureZ defaults. It uses the prepared vanilla forest biome tag, weight 6, and groups of two to three. Custom Java config values and additional world biome tags remain unverified. The loot builder translates the pinned table's modifier names and conditions, namespaces predicates and assigns an explicit random sequence. The probe uses the actual Horizon loot evaluator, the packaged table and recipe, and minimal item facts. It checks the full unenchanted and Looting III ranges, fire and direct-attacker smelting, and the negative projectile case. The private pack carries five deer sound events. Audio playback, real pathfinding, rendering and actual player sessions remain open.

## Convert the private Java model locally

From the repository root:

    python -m ports.conversion.java_model PRIVATE_INPUTS EXPORT --model-id adventurez:deer
    cargo run --locked --manifest-path native/port_models/Cargo.toml --example preview -- ADULT.png EXPORT walk

PRIVATE_INPUTS is the supplied directory containing the mod sample folders.
A pinned original AdventureZ JAR also works. The adapter checks exact source
digests before inspecting the allowlisted builder and pose instructions. Both
inputs produce the same model, local texture and coverage report. The output
must be a fresh directory. Keep the output and image private.

Set `HERPS_MODEL_PREVIEW_DIR` to the absolute EXPORT directory in the isolated
client session. This loads the deer export for `adventurez:deer`. In the
source, head rotation depends on the supplied pitch and relative yaw, there is
no independent idle motion, and babies hide the antler subtree. The preview
uses separate head and body transforms. The pinned layer registration names
`head` and passes 17 and 4 as the Java Y and Z head offsets. The adapter uses
the standard age transform’s 0.75 head scale and 0.5 body scale. Live fawn
proportions and collision comparisons still need the prepared game runtime.
The reviewed deer builder contains
no mirror operation. The gait uses linear segments at 96 samples per cycle
and Horizon's motion signals. Java cosine rounding and movement input parity
remain open.
