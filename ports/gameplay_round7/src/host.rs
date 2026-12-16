//! Copied only to a disposable native-content client by Agent 3's integration patch.
use super::Game;
mod gilded;
use gilded::{Gilded, Hit, SET};
use horizon_client::items::ItemStack;
use horizon_core::random::RandomSource;
use horizon_world::nbt::Tag;

const CUSTOM: &str = "minecraft:custom_data";
const KEY: &str = "herps:gilded_v1";

fn load(stack: &ItemStack) -> Option<Gilded> {
    let Some((_, tag)) = stack
        .data()
        .and_then(|d| d.other.iter().find(|(k, _)| k == CUSTOM))
    else {
        return Some(Gilded::default());
    };
    let Tag::Compound(_) = tag else { return None };
    match tag.get(KEY) {
        None => Some(Gilded::default()),
        Some(Tag::String(s)) => serde_json::from_str::<Gilded>(&s.to_string_lossy())
            .ok()
            .filter(Gilded::valid),
        _ => None,
    }
}

fn store(stack: &mut ItemStack, state: &Gilded) {
    let data = &mut stack.data_mut().other;
    let index = data
        .iter()
        .position(|(k, _)| k == CUSTOM)
        .unwrap_or_else(|| {
            data.push((CUSTOM.into(), Tag::Compound(Default::default())));
            data.len() - 1
        });
    if let Tag::Compound(values) = &mut data[index].1 {
        if state == &Gilded::default() {
            values.remove(&KEY.into());
        } else {
            values.insert(
                KEY.into(),
                Tag::String(serde_json::to_string(state).unwrap().as_str().into()),
            );
        }
        if values.is_empty() {
            data.remove(index);
        }
    }
    stack.tidy();
}

fn tick_stack(stack: &mut ItemStack, now: u64) -> bool {
    if stack.item.as_ref() != SET[1] || stack.extra.is_none() {
        return false;
    }
    let Some(mut state) = load(stack) else {
        return false;
    };
    let before = state.clone();
    let clear = state.tick(now);
    if state != before {
        store(stack, &state);
    }
    clear
}

fn hit(
    armor: &mut [Option<ItemStack>; 4],
    now: u64,
    fire: bool,
    bypass: bool,
    roll: impl FnOnce() -> f32,
) -> Hit {
    if !armor.iter().zip(SET).all(|(slot, id)| {
        slot.as_ref()
            .is_some_and(|s| s.count == 1 && s.item.as_ref() == id)
    }) {
        return Hit::Pass;
    }
    let chest = armor[1].as_mut().unwrap();
    let Some(mut state) = load(chest) else {
        return Hit::Pass;
    };
    let result = state.hit(now, SET, fire, bypass, roll);
    if matches!(result, Hit::Activate { .. }) {
        store(chest, &state);
    }
    result
}

impl Game<'_> {
    // Motion simulation borrows the player separately from the inventory.
    // Arm just that simulation, then resolve any activation against its own stack.
    pub(super) fn prepare_gilded(&mut self) {
        let armed = self.remote.is_none()
            && !self.creative
            && !self.spectator()
            && self.armor.iter().zip(SET).all(|(slot, id)| {
                slot.as_ref()
                    .is_some_and(|s| s.count == 1 && s.item.as_ref() == id)
            })
            && self.armor[1].as_ref().and_then(load) == Some(Gilded::default());
        if let Some(p) = self.player.as_mut() {
            p.health.herps_fire_ready = armed && !p.health.dead_or_dying();
            p.health.herps_fire_triggered = false;
        }
    }

    pub(super) fn finish_gilded(&mut self) {
        if let Some(p) = self.player.as_mut() {
            p.health.herps_fire_ready = false;
            if std::mem::take(&mut p.health.herps_fire_triggered) {
                self.gilded_defense("minecraft:in_fire", 1.);
            }
        }
    }

    pub(super) fn tick_gilded(&mut self) {
        if self.remote.is_some() {
            return;
        }
        let now = self.world.game_time.max(0) as u64;
        let mut clear = false;
        for stack in self
            .armor
            .iter_mut()
            .chain(self.inventory.iter_mut())
            .chain(std::iter::once(&mut self.offhand))
            .flatten()
        {
            clear |= tick_stack(stack, now);
        }
        if clear && let Some(player) = self.player.as_mut() {
            player.fire_ticks = 0;
        }
    }

    pub(super) fn gilded_defense(&mut self, kind: &str, amount: f32) -> bool {
        if self.remote.is_some()
            || self.creative
            || !amount.is_finite()
            || amount <= 0.
            || (!cursium::leggings(self.armor[2].as_ref())
                && self.armor[1]
                    .as_ref()
                    .is_none_or(|s| s.item.as_ref() != SET[1]))
            || self.spectator()
        {
            return false;
        }
        let Some(player) = self.player.as_ref() else {
            return false;
        };
        if player.health.dead_or_dying() {
            return false;
        }
        let at = [player.position.x, player.position.y, player.position.z];
        let damage = &self.motion.health.damage;
        let Some(id) = damage.id(kind) else {
            return false;
        };
        let fire = damage.in_tag(id, "is_fire") || damage.in_tag(id, "minecraft:is_fire");
        let bypass = damage.in_tag(id, "bypasses_invulnerability")
            || damage.in_tag(id, "minecraft:bypasses_invulnerability");
        if cursium::leggings(self.armor[2].as_ref()) {
            let projectile =
                damage.in_tag(id, "is_projectile") || damage.in_tag(id, "minecraft:is_projectile");
            return cursium::evade(projectile, bypass, || self.world.random.next_float());
        }
        match hit(
            &mut self.armor,
            self.world.game_time.max(0) as u64,
            fire,
            bypass,
            || self.world.random.next_float(),
        ) {
            Hit::Pass => false,
            Hit::Dodge => true,
            Hit::Activate {
                fire_resistance_ticks,
            } => {
                self.give_player_effect(
                    "minecraft:fire_resistance",
                    fire_resistance_ticks as i32,
                    0,
                );
                self.audio
                    .play("minecraft:block.fire.extinguish", Some(at), 1., 1.);
                true
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use horizon_client::item_data::canon_stack;
    use horizon_items::item_nbt::{item_from_nbt, item_to_nbt};
    use horizon_world::nbt::{Limits, NamedTag, read_named, write_named};

    #[test]
    fn gilded_stack_round_trip_preserves_other_components() {
        let mut armor = SET.map(|s| Some(ItemStack::new(s, 1)));
        let chest = armor[1].as_mut().unwrap();
        chest.damage = 9;
        chest
            .data_mut()
            .other
            .push((CUSTOM.into(), Tag::compound([("other", Tag::Int(42))])));
        let original = canon_stack(Some(chest));
        assert!(matches!(
            hit(&mut armor, 10, true, false, || panic!()),
            Hit::Activate {
                fire_resistance_ticks: 1200
            }
        ));
        let tag = NamedTag {
            name: "stack".into(),
            tag: item_to_nbt(armor[1].as_ref().unwrap()),
        };
        let bytes = write_named(&tag, Limits::saved()).unwrap();
        let (restored, used) = read_named(&bytes, Limits::saved()).unwrap();
        assert_eq!(used, bytes.len());
        armor[1] = item_from_nbt(&restored.tag);
        assert!(load(armor[1].as_ref().unwrap()).unwrap().visible());
        assert!(tick_stack(armor[1].as_mut().unwrap(), 1211));
        assert!(!tick_stack(armor[1].as_mut().unwrap(), 1211));
        assert_eq!(hit(&mut armor, 1211, true, false, || 0.9), Hit::Pass);
        tick_stack(armor[1].as_mut().unwrap(), 2411);
        assert_eq!(canon_stack(armor[1].as_ref()), original);
        assert!(matches!(
            hit(&mut armor, 2411, true, false, || panic!()),
            Hit::Activate { .. }
        ));
    }
    #[test]
    fn incomplete_and_malformed_equipment_pass_through() {
        let mut armor = SET.map(|s| Some(ItemStack::new(s, 1)));
        armor[0] = None;
        assert_eq!(hit(&mut armor, 1, true, false, || panic!()), Hit::Pass);
        armor[0] = Some(ItemStack::new(SET[0], 1));
        assert_eq!(hit(&mut armor, 1, false, false, || 0.1), Hit::Dodge);
        assert_eq!(hit(&mut armor, 1, false, true, || panic!()), Hit::Pass);
        let chest = armor[1].as_mut().unwrap();
        chest
            .data_mut()
            .other
            .push((CUSTOM.into(), Tag::compound([(KEY, Tag::Int(1))])));
        let before = canon_stack(Some(chest));
        assert_eq!(hit(&mut armor, 1, true, false, || panic!()), Hit::Pass);
        assert_eq!(canon_stack(armor[1].as_ref()), before);
    }
}

pub(super) mod accessory;
mod heart_rules;
use horizon_client::effects::{EffectInstance, PlayerEffects};
type Modifier = (&'static str, &'static str, f64, &'static str);

pub(super) fn heart_modifiers(effects: &PlayerEffects, out: &mut Vec<Modifier>) {
    if effects.get(heart_rules::EFFECT).is_some() {
        out.push((
            "minecraft:attack_damage",
            "adventurez:blackstoned",
            heart_rules::ATTACK.into(),
            "add_value",
        ));
        out.push((
            "minecraft:max_health",
            "adventurez:blackstoned_health",
            heart_rules::HEALTH.into(),
            "add_value",
        ));
    }
}

fn use_stack(cell: &mut Option<ItemStack>, shift: bool) -> Option<EffectInstance> {
    let stack = cell.as_mut()?;
    if !heart_rules::consume(&stack.item, &mut stack.count, shift) {
        return None;
    }
    if stack.count == 0 {
        *cell = None;
    }
    let mut effect = EffectInstance::new(heart_rules::EFFECT, heart_rules::DURATION as i32, 0);
    effect.visible = false;
    Some(effect)
}

impl Game<'_> {
    pub(super) fn use_blackstone_heart(&mut self, shift: bool) -> bool {
        if !shift
            || self.remote.is_some()
            || self.spectator()
            || self
                .player
                .as_ref()
                .is_none_or(|p| p.health.dead_or_dying())
            || self
                .held()
                .is_none_or(|s| s.item.as_ref() != heart_rules::ITEM)
            || horizon_client::brewing::effect(heart_rules::EFFECT).is_none()
        {
            return false;
        }
        let Some(effect) = use_stack(self.held_mut(), shift) else {
            return false;
        };
        self.add_player_effect(effect);
        true
    }
}

#[cfg(test)]
mod heart_tests {
    use super::*;
    #[test]
    fn shift_use_refresh_save_and_expire() {
        super::register_test_effects();
        let mut hand = Some(ItemStack::new(heart_rules::ITEM, 2));
        let mut effects = PlayerEffects::default();
        assert!(use_stack(&mut hand, false).is_none());
        effects.add(use_stack(&mut hand, true).unwrap());
        assert_eq!(hand.as_ref().unwrap().count, 1);
        effects.tick();
        effects.add(use_stack(&mut hand, true).unwrap());
        assert!(hand.is_none());
        assert!(use_stack(&mut hand, true).is_none());
        let mut saved = effects.saved();
        assert_eq!(
            saved,
            [(heart_rules::EFFECT.into(), 72000, 0, false, false)]
        );
        saved[0].1 = 1;
        let mut restored = PlayerEffects::from_saved(&saved);
        let mut modifiers = Vec::new();
        heart_modifiers(&restored, &mut modifiers);
        assert_eq!(modifiers.len(), 2);
        assert_eq!((modifiers[0].2, modifiers[1].2), (1., 4.));
        restored.tick();
        modifiers.clear();
        heart_modifiers(&restored, &mut modifiers);
        assert!(modifiers.is_empty());
    }
}

#[cfg(test)]
fn register_test_effects() {
    use horizon_client::brewing::{Category, register_mod_effects};
    static REGISTER: std::sync::Once = std::sync::Once::new();
    REGISTER.call_once(|| {
        assert!(register_mod_effects([
            (heart_rules::EFFECT.into(), 3481390, Category::Beneficial),
            ("cataclysm:stun".into(), 16747520, Category::Harmful),
            ("cataclysm:ghost_form".into(), 3789490, Category::Beneficial),
            (
                "cataclysm:ghost_sickness".into(),
                9722673,
                Category::Harmful
            ),
        ]));
    });
}
