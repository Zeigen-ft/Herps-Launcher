use serde::{Deserialize, Serialize};
pub const SET: [&str; 4] = [
    "adventurez:gilded_netherite_helmet",
    "adventurez:gilded_netherite_chestplate",
    "adventurez:gilded_netherite_leggings",
    "adventurez:gilded_netherite_boots",
];
const DURATION: u64 = 1200;
#[derive(Default, Serialize, Deserialize, Clone, Debug, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Gilded {
    started: Option<u64>,
    visuals: bool,
}
#[derive(Debug, PartialEq)]
pub enum Hit {
    Pass,
    Dodge,
    Activate { fire_resistance_ticks: u64 },
}
impl Gilded {
    pub fn valid(&self) -> bool {
        !self.visuals || self.started.is_some()
    }
    pub fn visible(&self) -> bool {
        self.visuals && self.started.is_some()
    }
    /// Run inventory tick even when unequipped. True asks the host to clear fire once.
    pub fn tick(&mut self, now: u64) -> bool {
        let Some(start) = self.started else {
            return false;
        };
        let elapsed = now.saturating_sub(start);
        if elapsed > 2 * DURATION {
            *self = Self::default();
            return false;
        }
        if elapsed > DURATION && self.visuals {
            self.visuals = false;
            return true;
        }
        false
    }
    /// Invoke after inventory tick and before applying the incoming hit.
    /// The host rolls only when the original mixin would consume RNG.
    pub fn hit(
        &mut self,
        now: u64,
        armor: [&str; 4],
        fire: bool,
        bypass: bool,
        roll: impl FnOnce() -> f32,
    ) -> Hit {
        if armor != SET {
            return Hit::Pass;
        }
        if fire && self.started.is_none() {
            self.started = Some(now);
            self.visuals = true;
            Hit::Activate {
                fire_resistance_ticks: DURATION,
            }
        } else if !bypass && (0.0..=0.2).contains(&roll()) {
            Hit::Dodge
        } else {
            Hit::Pass
        }
    }
}
