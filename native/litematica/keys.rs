fn shortcuts(game: &mut crate::game::Game<'_>, key: &str, pressed: bool) {
    if pressed && game.native_playing() && game.native_window() {
        crate::game::herps_schematic::key(game, key);
    }
}
