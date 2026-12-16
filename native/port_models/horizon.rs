// Include in a Horizon client module once the registered texture has an atlas slot.
use herps_port_models::Vertex as PortVertex;
use horizon_client::{hud::Rect, mesher::Vertex};

/// Append camera-relative quads to the entity pass, preserving earlier draws.
pub fn append_entity(
    out: &mut Vec<Vertex>,
    vertices: &[PortVertex],
    sprite: &Rect,
    packed_light: u32,
) {
    assert!(vertices.len().is_multiple_of(4));
    out.extend(vertices.iter().map(|v| Vertex {
        pos: v.pos,
        uv: [
            sprite.u0 + v.uv[0] * (sprite.u1 - sprite.u0),
            sprite.v0 + v.uv[1] * (sprite.v1 - sprite.v0),
        ],
        normal: v.normal,
        light: packed_light,
        color: u32::MAX,
        layer: 0,
        glint_uv: [0.0; 2],
    }));
}
