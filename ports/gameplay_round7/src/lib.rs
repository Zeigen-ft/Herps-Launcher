//! Host-side AdventureZ 1.6.2 defaults. Persist Gilded on the individual chest
//! stack and Heart on the living player. Remote observers only read snapshots.
pub mod guardian;
pub mod boss;
pub mod accessories;
use serde::{Deserialize, Serialize};
pub mod heart_rules;
mod gilded;
pub use gilded::{Gilded, Hit, SET};
#[derive(Default, Serialize, Deserialize, Clone, Debug, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Heart {
    remaining: u32,
}
impl Heart {
    /// Host owns the stack. Only a successful shift-use consumes one.
    pub fn use_item(&mut self, id: &str, count: &mut u32, shift: bool) -> bool {
        if !heart_rules::consume(id, count, shift) {
            return false;
        }
        self.remaining = heart_rules::DURATION;
        true
    }
    /// Derive the two modifiers from unmodified attributes so refresh never stacks.
    pub fn attributes(&self, attack: f32, max_health: f32) -> (f32, f32) {
        if self.remaining == 0 {
            (attack, max_health)
        } else {
            (attack + heart_rules::ATTACK, max_health + heart_rules::HEALTH)
        }
    }
    pub fn tick(&mut self, health: &mut f32, base_max: f32) {
        if self.remaining == 1 {
            self.clear(health, base_max);
        } else {
            self.remaining = self.remaining.saturating_sub(1);
        }
    }
    pub fn clear(&mut self, health: &mut f32, base_max: f32) {
        self.remaining = 0;
        *health = health.min(base_max);
    }
}
/// Write only this mod's two keys. Host supplies stable per-stack/player keys.
pub fn save(c: &mut herps_compat::Components, stack: &str, player: &str, g: &Gilded, h: &Heart) {
    c.0.entry(stack.into())
        .or_default()
        .insert("adventurez:gilded_data".into(), serde_json::json!(g));
    c.0.entry(player.into())
        .or_default()
        .insert("adventurez:blackstoned_heart".into(), serde_json::json!(h));
}
pub fn restore(
    c: &herps_compat::Components,
    stack: &str,
    player: &str,
) -> Result<(Gilded, Heart), String> {
    let get = |id: &str, key: &str| c.0.get(id).and_then(|map| map.get(key)).cloned();
    let g: Gilded = get(stack, "adventurez:gilded_data")
        .map(serde_json::from_value)
        .transpose()
        .map_err(|e| e.to_string())?
        .unwrap_or_default();
    let h: Heart = get(player, "adventurez:blackstoned_heart")
        .map(serde_json::from_value)
        .transpose()
        .map_err(|e| e.to_string())?
        .unwrap_or_default();
    if !g.valid() || h.remaining > heart_rules::DURATION {
        return Err("invalid AdventureZ component state".into());
    }
    Ok((g, h))
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn armor_cooldown_and_dodge() {
        let mut g = Gilded::default();
        for i in 0..4 {
            let mut armor = SET;
            armor[i] = "minecraft:air";
            assert_eq!(g.hit(0, armor, true, false, || panic!()), Hit::Pass);
        }
        assert_eq!(
            g.hit(7, SET, true, false, || panic!()),
            Hit::Activate {
                fire_resistance_ticks: 1200
            }
        );
        assert!(g.visible());
        assert_eq!(g.hit(7, SET, false, true, || panic!()), Hit::Pass);
        assert_eq!(g.hit(8, SET, false, false, || 0.2), Hit::Dodge);
        assert_eq!(g.hit(8, SET, false, false, || 0.21), Hit::Pass);
        assert!(!g.tick(1207));
        assert!(g.tick(1208));
        assert!(!g.visible());
        assert!(!g.tick(1209));
        g.tick(2407);
        assert_eq!(g.hit(2407, SET, true, false, || 0.5), Hit::Pass);
        g.tick(2408);
        assert!(matches!(
            g.hit(2408, SET, true, false, || panic!()),
            Hit::Activate { .. }
        ));
    }
    #[test]
    fn heart_refresh_expiry_and_reload() {
        let id = "adventurez:blackstone_golem_heart";
        let mut h = Heart::default();
        let mut n = 2;
        assert!(!h.use_item(id, &mut n, false));
        assert!(!h.use_item("minecraft:stone", &mut n, true));
        assert!(h.use_item(id, &mut n, true));
        assert!(h.use_item(id, &mut n, true));
        assert!(!h.use_item(id, &mut n, true));
        assert_eq!(h.attributes(2., 20.), (3., 24.));
        let mut health = 24.;
        for _ in 1..72000 {
            h.tick(&mut health, 20.);
        }
        assert_eq!(health, 24.);
        let mut c = herps_compat::Components::default();
        let mut g = Gilded::default();
        g.hit(10, SET, true, false, || panic!());
        save(&mut c, "stack", "p", &g, &h);
        let mut c = serde_json::from_value(serde_json::json!(c)).unwrap();
        let (loaded, mut effect) = restore(&c, "stack", "p").unwrap();
        assert_eq!(loaded, g);
        assert_eq!(restore(&c, "other", "p").unwrap().0, Gilded::default());
        effect.tick(&mut health, 20.);
        assert_eq!(health, 20.);
        assert_eq!(effect.attributes(2., 20.), (2., 20.));
        c.0.get_mut("p").unwrap().insert(
            "adventurez:blackstoned_heart".into(),
            serde_json::json!({"remaining":72001}),
        );
        assert!(restore(&c, "stack", "p").is_err());
    }
}

#[path = "../../../native/coral/controller.rs"]
pub mod controller;
pub mod observer;
