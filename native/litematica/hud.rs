fn hud(game: &crate::game::Game<'_>, batch: &mut horizon_client::hud::HudBatch) {
    crate::game::herps_schematic::hud(game, batch);
}
