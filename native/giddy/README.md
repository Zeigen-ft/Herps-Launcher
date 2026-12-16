# Stalwart Dungeons Giddy Blaze development preview

Use the reviewed Stalwart Dungeons 1.2.8 JAR from the original private inputs.
Use a new output directory and the pinned Horizon pack tool. Build a
disposable engine with `tools/stage_model_preview.py --native-content ENGINE`.

    python ports/build_giddy_preview.py --stalwart JAR --tool CARGO_HORIZON_MOD --output OUTPUT
    python ports/check_giddy_preview.py OUTPUT/stalwart-giddy-preview.hmod ENGINE/target/debug/deps
    python -m ports.conversion.java_model JAR EXPORT --model-id stalwart_dungeons:giddy_blaze

The pack is content-only and uses the Stalwart Dungeons mod ID. Keep it in a
new isolated profile with the matching engine and the same content on both
server and clients. The content root's native loot table enables the type
and participates in login feature negotiation. Set
`HERPS_MODEL_PREVIEW_DIR` to EXPORT on each client for the reviewed Giddy
Blaze model. It can also point to a directory of immediate export folders
to load the deer and Giddy Blaze models in the same session.

Use `/summon stalwart_dungeons:giddy_blaze` and
`/place template stalwart_dungeons:practice/giddy_blaze` in a disposable
world when the prepared runtime is available. The source-defined native
goals and loot have automated checks. Live appearance, melee timing,
the source tick procedure, remaining damage immunities and platform
packaging still require verification.
