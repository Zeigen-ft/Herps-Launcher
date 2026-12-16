//! Server-side Cursium hooks for local players and swapped-in LAN guests.
use super::{EffectInstance, Game, ItemStack, PlayerEffects};
pub(in crate::game) const FORM: &str = "cataclysm:ghost_form";
const SICK: &str = "cataclysm:ghost_sickness";

pub(super) fn leggings(slot: Option<&ItemStack>) -> bool {
    slot.is_some_and(|s| s.count == 1 && &*s.item == "cataclysm:cursium_leggings")
}
// ServerEventHandler handles projectiles first. The bypass exclusion applies
// only to the second (non-projectile) branch.
pub(super) fn evade(projectile: bool, bypass: bool, draw: impl FnOnce() -> f32) -> bool {
    if projectile {
        draw() < 0.15
    } else {
        !bypass && draw() < 0.08
    }
}

fn ready(chest: Option<&ItemStack>, effects: &PlayerEffects) -> bool {
    chest.is_some_and(|s| s.count == 1 && &*s.item == "cataclysm:cursium_chestplate")
        && effects.get(FORM).is_none()
        && effects.get(SICK).is_none()
}

fn revive(effects: &mut PlayerEffects) {
    effects.add(EffectInstance::new("fire_resistance", 200, 0));
    effects.add(EffectInstance::new(FORM, 100, 0));
}

pub(in crate::game) fn before_tick(effects: &mut PlayerEffects) {
    if effects.get(FORM).is_some_and(|e| e.duration == 1) {
        // The effect list decrements all entries in this tick.
        let mut cooldown = EffectInstance::new(SICK, 7201, 0);
        cooldown.visible = false;
        effects.add(cooldown);
    }
}

pub(in crate::game) fn cleanse(effects: &mut PlayerEffects) {
    effects.list.retain(|e| e.id == SICK);
}

// A protected lethal hit leaves health at zero until the game consumes the
// signal. Only a subsequent committed death cancels the pending revival.
fn consume_revival(pending: &mut bool, dead: bool) -> bool {
    std::mem::take(pending) && !dead
}

impl Game<'_> {
    pub(in crate::game) fn action_locked(&self) -> bool {
        self.ghost_form() || super::stun::active(&self.potions.effects)
    }
    pub(in crate::game) fn ghost_form(&self) -> bool {
        self.potions.effects.get(FORM).is_some()
    }

    pub(in crate::game) fn prepare_cursium(&mut self) {
        let ghost = self.ghost_form();
        if let Some(p) = self.player.as_mut() {
            p.health.herps_ghost = ghost || p.health.herps_rebirth_used;
            p.health.herps_rebirth_ready = self.remote.is_none()
                && !p.health.dead_or_dying()
                && !p.health.herps_rebirth_used
                && ready(self.armor[1].as_ref(), &self.potions.effects);
            p.health.herps_boots = self.armor[3]
                .as_ref()
                .is_some_and(|s| s.count == 1 && &*s.item == "cataclysm:cursium_boots");
        }
    }

    pub(in crate::game) fn finish_cursium(&mut self) {
        let Some(p) = self.player.as_mut() else {
            return;
        };
        if !consume_revival(&mut p.health.herps_rebirth_used, p.health.dead) {
            return;
        }
        let _ = p.set_health(5., false);
        let at = [p.position.x, p.position.y, p.position.z];
        revive(&mut self.potions.effects);
        self.apply_effect_status();
        self.audio
            .play("minecraft:item.totem.use", Some(at), 1.25, 1.);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn revival_is_consumed_once_and_cannot_undo_a_committed_death() {
        let mut pending = true;
        assert!(consume_revival(&mut pending, false));
        assert!(!consume_revival(&mut pending, false));
        pending = true;
        assert!(!consume_revival(&mut pending, true));
        assert!(!pending);
    }
    #[test]
    fn death_protection_reloads_then_locks_for_six_minutes() {
        super::super::register_test_effects();
        let chest = ItemStack::new("cataclysm:cursium_chestplate", 1);
        let mut effects = PlayerEffects::default();
        assert!(!ready(None, &effects));
        assert!(ready(Some(&chest), &effects));
        revive(&mut effects);
        assert!(!ready(Some(&chest), &effects));
        for _ in 0..99 {
            before_tick(&mut effects);
            effects.tick();
        }
        assert_eq!(effects.get(FORM).unwrap().duration, 1);
        effects = PlayerEffects::from_saved(&effects.saved());
        before_tick(&mut effects);
        effects.tick();
        assert!(effects.get(FORM).is_none());
        assert_eq!(effects.get("fire_resistance").unwrap().duration, 100);
        cleanse(&mut effects);
        effects = PlayerEffects::from_saved(&effects.saved());
        assert_eq!(effects.get(SICK).unwrap().duration, 7200);
        assert!(!effects.get(SICK).unwrap().visible);
        for _ in 0..7200 {
            assert!(!ready(Some(&chest), &effects));
            effects.tick();
        }
        assert!(ready(Some(&chest), &effects));
    }
}

#[test]
fn leggings_dodge_boundaries() {
    assert!(!leggings(None));
    assert!(!leggings(Some(&ItemStack::new(
        "cataclysm:cursium_boots",
        1
    ))));
    assert!(leggings(Some(&ItemStack::new(
        "cataclysm:cursium_leggings",
        1
    ))));
    assert!(!evade(false, true, || panic!()));
    assert!(evade(true, true, || 0.149));
    for (projectile, expected) in [(false, 8), (true, 15)] {
        assert_eq!(
            (0..100)
                .filter(|&i| evade(projectile, false, || i as f32 / 100.))
                .count(),
            expected
        );
    }
}

#[test]
fn uppercut_stun_persists_then_expires_without_clearing_sickness() {
    super::register_test_effects();
    let mut effects = PlayerEffects::default();
    effects.add(EffectInstance::new("cataclysm:stun", 60, 0));
    effects.add(EffectInstance::new(SICK, 180, 0));
    for _ in 0..23 {
        effects.tick();
    }
    let mut effects = PlayerEffects::from_saved(&effects.saved());
    assert_eq!(effects.get("cataclysm:stun").unwrap().duration, 37);
    for _ in 0..37 {
        effects.tick();
    }
    assert!(effects.get("cataclysm:stun").is_none());
    assert_eq!(effects.get(SICK).unwrap().duration, 120);
}
