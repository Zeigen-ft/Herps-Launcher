fn outlines(
    game: &crate::game::Game<'_>,
    camera: [f64; 3],
    lines: &mut horizon_client::gizmos::Gizmos,
) {
    crate::game::herps_schematic::draw(game, camera, lines);
}
