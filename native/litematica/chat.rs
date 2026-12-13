fn intercept(game: &mut crate::game::Game<'_>, message: &str) -> ::core::ops::ControlFlow<()> {
    if crate::game::herps_schematic::command(game, message) {
        game.ui.chat.add_recent(message);
        return ::core::ops::ControlFlow::Break(());
    }
    ::core::ops::ControlFlow::Continue(())
}
