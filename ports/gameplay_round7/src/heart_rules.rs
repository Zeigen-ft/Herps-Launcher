//! Pinned AdventureZ 1.6.2 defaults shared between the adapter and staged game.
pub const ITEM: &str = "adventurez:blackstone_golem_heart";
pub const EFFECT: &str = "adventurez:blackstoned_heart";
pub const DURATION: u32 = 72_000;
pub const ATTACK: f32 = 1.;
pub const HEALTH: f32 = 4.;

pub fn consume(id: &str, count: &mut u32, shift: bool) -> bool {
    if !shift || id != ITEM || *count == 0 {
        return false;
    }
    *count -= 1;
    true
}
