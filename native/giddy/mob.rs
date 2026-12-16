//! Ground melee mob from the reviewed Stalwart Dungeons 1.2.8 source.
use super::{
    Mob, MobType, Species,
    goals::{HurtByTarget, MeleeAttack, NearestTarget, RandomLookAround, Stroll},
};
use std::{collections::HashMap, sync::Arc};

pub(super) fn install(types: &mut HashMap<String, MobType>) {
    // Reuse one ground monster's default movement and fallback rendering.
    // The new species selects its own goals, combat, and sound behavior.
    let Some(mut kind) = types.get("minecraft:creeper").cloned() else {
        return;
    };
    kind.id = crate::herps_deer_network::GIDDY_ID.to_owned();
    kind.species = Species::HerpsGiddyBlaze;
    kind.width = f64::from(0.6_f32);
    kind.height = f64::from(1.8_f32);
    kind.eye_height = kind.height * 0.85;
    kind.max_health = 15.;
    kind.speed = 0.4;
    kind.attack_damage = 8.;
    kind.armor = 2.;
    kind.follow_range = 16.;
    kind.knockback_resistance = 0.4;
    kind.flags.fire_immune = true;
    kind.sounds = [
        "block.lava.ambient",
        "block.nether_bricks.hit",
        "block.nether_bricks.break",
    ];
    kind.step_sound = Some("block.nether_bricks.step");
    let attrs = Arc::make_mut(&mut kind.attributes);
    for (key, value) in [
        ("minecraft:max_health", f64::from(kind.max_health)),
        ("minecraft:movement_speed", kind.speed),
        ("minecraft:attack_damage", f64::from(kind.attack_damage)),
        ("minecraft:armor", f64::from(kind.armor)),
        ("minecraft:follow_range", kind.follow_range),
        ("minecraft:knockback_resistance", kind.knockback_resistance),
    ] {
        attrs.insert(key.into(), value);
    }
    types.insert(kind.id.clone(), kind);
}

// Reviewed ReinforcedBlazeEntity and inner melee goal, Stalwart 1.2.8.
pub(super) fn reinforced(types: &mut HashMap<String, MobType>) {
    let Some(mut kind) = types.get("minecraft:blaze").cloned() else {
        return;
    };
    kind.id = crate::herps_deer_network::REINFORCED_ID.to_owned();
    kind.species = Species::HerpsReinforced;
    kind.width = f64::from(0.6_f32);
    kind.height = f64::from(1.8_f32);
    kind.eye_height = kind.height * 0.85;
    kind.max_health = 20.;
    kind.speed = 0.25;
    kind.flying_speed = 0.25;
    kind.attack_damage = 10.;
    kind.attack_knockback = 1.;
    kind.armor = 15.;
    kind.follow_range = 16.;
    kind.knockback_resistance = 0.5;
    kind.flags.fire_immune = true;
    kind.flags.flying = true;
    kind.sounds = [
        "entity.blaze.ambient",
        "entity.blaze.hurt",
        "entity.blaze.death",
    ];
    let attrs = Arc::make_mut(&mut kind.attributes);
    for (key, value) in [
        ("minecraft:max_health", f64::from(kind.max_health)),
        ("minecraft:movement_speed", kind.speed),
        ("minecraft:flying_speed", kind.flying_speed),
        ("minecraft:attack_damage", f64::from(kind.attack_damage)),
        ("minecraft:attack_knockback", kind.attack_knockback),
        ("minecraft:armor", f64::from(kind.armor)),
        ("minecraft:follow_range", kind.follow_range),
        ("minecraft:knockback_resistance", kind.knockback_resistance),
    ] {
        attrs.insert(key.into(), value);
    }
    types.insert(kind.id.clone(), kind);
}
// ReinforcedBlazeEntity$2 overrides RandomStrollGoal.getPosition.
// Preserve Java float arithmetic before adding each offset to a double.
fn flight_target(mob: &mut Mob) -> [f64; 3] {
    use horizon_core::random::RandomSource;
    let p = mob.position;
    [p.x, p.y, p.z].map(|v| v + f64::from((mob.random.next_float() * 2. - 1.) * 16.))
}

// Preserve the sampled heading when a destination is embedded in terrain.
// Navigation still checks the actual path. Never consume extra random draws.
fn reachable_endpoint(
    m: &Mob,
    goal: [f64; 3],
    mut open: impl FnMut(horizon_core::geometry::Aabb) -> bool,
) -> Option<[f64; 3]> {
    use horizon_core::geometry::Vec3;
    let p = m.position;
    for scale in [1., 0.75, 0.5, 0.25] {
        let [x, y, z] = if scale == 1. {
            goal
        } else {
            [
                p.x + (goal[0] - p.x) * scale,
                p.y + (goal[1] - p.y) * scale,
                p.z + (goal[2] - p.z) * scale,
            ]
        };
        let point = Vec3::new(x, y, z);
        if open(m.bounds_at(point)) {
            return Some([x, y, z]);
        }
    }
    None
}

pub(super) fn register(mob: &mut Mob) {
    if mob.species() == Species::HerpsReinforced {
        mob.ai.mov.kind = super::control::MoveKind::Flying {
            max_turn: 10.,
            hovers: true,
        };
        mob.ai.nav.kind = super::nav::NavKind::Flying;
        mob.ai.targets.add(1, NearestTarget::player(false));
        mob.ai.goals.add(2, MeleeAttack::new(0.9, false));
        mob.ai.goals.add(3, Stroll::new(0.8));
        mob.ai.goals.add(
            4,
            Stroll::new(1.)
                .interval(20)
                .position(|m, cx| {
                    let goal = flight_target(m);
                    reachable_endpoint(m, goal, |b| cx.w.no_collision(b))
                })
                .named("ReinforcedFlight"),
        );
        mob.ai.targets.add(5, HurtByTarget::new());
        mob.ai.goals.add(6, RandomLookAround::default());
        return;
    }
    mob.ai.targets.add(1, NearestTarget::player(false));
    mob.ai.goals.add(2, MeleeAttack::new(0.9, false));
    mob.ai.targets.add(3, HurtByTarget::new());
    mob.ai.goals.add(4, Stroll::new(0.8));
    mob.ai.goals.add(5, RandomLookAround::default());
}

pub(super) fn within_reach(mob: &Mob, target: &super::world::TargetInfo) -> bool {
    use horizon_core::geometry::Axis;
    let width = target.bounds.max(Axis::X) - target.bounds.min(Axis::X);
    mob.distance_sqr(target.position) <= mob.kind.width * mob.kind.width + width
}

/// The original damage handler rejects ThrownPotion and AreaEffectCloud.
/// Only the instant harm branches call this. Healing and timed effects stay intact.
pub fn accepts_potion_hit(m: &Mob) -> bool {
    m.species() != Species::HerpsGiddyBlaze
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        entity_nbt::{mob_from_nbt, mob_to_nbt},
        herps_deer_network::GIDDY_ID,
        mobs::{Damage, DamageKind},
    };
    use horizon_core::geometry::{Aabb, Vec3};

    #[test]
    fn reinforced_flight_immunities_and_save() {
        use crate::herps_deer_network::REINFORCED_ID;
        let base = (*crate::mobs::sensor_scan_tests::kind()).clone();
        let mut types = HashMap::from([("minecraft:blaze".into(), base)]);
        reinforced(&mut types);
        let kind = Arc::new(types.remove(REINFORCED_ID).unwrap());
        assert_eq!(kind.attributes["minecraft:armor"], 15.);
        assert_eq!(kind.attack_damage, 10.);
        let mut mob = Mob::new(42, kind.clone(), Vec3::ZERO, 0.);
        assert!(mob.ai.goals.has("ReinforcedFlight"));
        let mut above = false;
        let mut below = false;
        for _ in 0..128 {
            let point = flight_target(&mut mob);
            assert!(point.iter().all(|x| (-16.0..16.0).contains(x)));
            above |= point[1] > 8.;
            below |= point[1] < -8.;
        }
        assert!(above && below);
        assert!(mob.ai.goals.has("MeleeAttack"));
        assert!(matches!(
            mob.ai.nav.kind,
            super::super::nav::NavKind::Flying
        ));
        for damage in [DamageKind::Arrow, DamageKind::Fall, DamageKind::Lava] {
            assert!(!mob.damage(5., Damage::of(damage)));
        }
        assert_eq!(mob.health, 20.);
        assert!(mob.damage(5., Damage::of(DamageKind::Generic)));
        let tag = mob_to_nbt(&mob, [1, 2, 3, 4], None, None);
        let registry = HashMap::from([(REINFORCED_ID.to_owned(), kind)]);
        let loaded = mob_from_nbt(&tag, &registry, 3, None).unwrap();
        assert_eq!(loaded.species(), Species::HerpsReinforced);
        assert_eq!(loaded.health, mob.health);
    }
    #[test]
    fn uses_ground_melee_goals_dimensions_and_round_trips_its_own_identity() {
        let mut base = (*crate::mobs::sensor_scan_tests::kind()).clone();
        base.id = "minecraft:creeper".into();
        base.category = "monster".into();
        let mut types = HashMap::from([(base.id.clone(), base)]);
        install(&mut types);
        let kind = Arc::new(types.remove(GIDDY_ID).unwrap());
        assert_eq!(kind.max_health, 15.);
        assert_eq!(kind.attributes["minecraft:attack_damage"], 8.);
        assert_eq!(kind.attributes["minecraft:armor"], 2.);
        assert!(kind.flags.fire_immune);
        let mut mob = Mob::new(2, kind.clone(), Vec3::ZERO, 0.);
        assert!(mob.ai.goals.has("MeleeAttack"));
        assert!(mob.ai.targets.has("NearestTarget"));
        assert!(mob.ai.targets.has("HurtByTarget"));
        assert!(!mob.ai.goals.has("Swell"));
        assert!(!mob.damage(1., Damage::of(DamageKind::Lava)));
        assert!(!accepts_potion_hit(&mob));
        let cow = Mob::new(10, crate::mobs::sensor_scan_tests::kind(), Vec3::ZERO, 0.);
        assert!(accepts_potion_hit(&cow));
        assert!(mob.damage(2., Damage::of(DamageKind::Generic)));
        mob.health = 7.;
        let registry = HashMap::from([(GIDDY_ID.to_owned(), kind)]);
        let tag = mob_to_nbt(&mob, [11, 12, 13, 14], None, None);
        let restored = mob_from_nbt(&tag, &registry, 3, None).unwrap();
        assert_eq!(restored.species(), Species::HerpsGiddyBlaze);
        assert_eq!(restored.health, 7.);
        let target = |x| super::super::world::TargetInfo {
            position: Vec3::new(x, 0., 0.),
            eye_y: 1.6,
            bounds: Aabb::new(Vec3::new(x - 0.3, 0., -0.3), Vec3::new(x + 0.3, 1.8, 0.3)),
            alive: true,
            can_be_seen_as_enemy: true,
            is_player: true,
            creative: false,
            passenger: false,
        };
        assert!(within_reach(&restored, &target(0.97)));
        assert!(!within_reach(&restored, &target(0.99)));
    }

    #[test]
    fn reinforced_avoids_low_roof_and_recovers_after_airborne_reload() {
        use crate::herps_deer_network::REINFORCED_ID;
        use horizon_core::geometry::Axis;
        let mut types = HashMap::from([(
            "minecraft:blaze".into(),
            (*crate::mobs::sensor_scan_tests::kind()).clone(),
        )]);
        reinforced(&mut types);
        let kind = Arc::new(types.remove(REINFORCED_ID).unwrap());
        let mut m = Mob::new(3, kind.clone(), Vec3::new(20., 60., -30.), 0.);
        m.velocity = Vec3::new(0.1, 0.25, -0.4);
        m.on_ground = false;
        let tag = mob_to_nbt(&m, [1, 2, 3, 4], None, None);
        let loaded = mob_from_nbt(
            &tag,
            &HashMap::from([(REINFORCED_ID.into(), kind)]),
            5,
            None,
        )
        .unwrap();
        assert_eq!(loaded.velocity, m.velocity);
        assert!(!loaded.on_ground);
        assert!(loaded.ai.goals.has("ReinforcedFlight"));
        let goal = [28., 68., -30.];
        assert_eq!(reachable_endpoint(&loaded, goal, |_| true), Some(goal));
        assert_eq!(
            reachable_endpoint(&loaded, goal, |b| b.max(Axis::Y) < 67.),
            Some([24., 64., -30.])
        );
        assert_eq!(reachable_endpoint(&loaded, goal, |_| false), None);
    }
}

#[cfg(test)]
mod recovery {
    use super::*;
    use crate::entity_nbt::{mob_from_nbt, mob_to_nbt};
    use crate::herps_deer_network::{GIDDY_ID, REINFORCED_ID};
    use crate::mobs::{Damage, DamageKind, nav::NavKind};
    use horizon_core::geometry::Vec3;

    #[test]
    fn restored_blazes_retain_distinct_navigation_and_damage_rules() {
        let base = (*crate::mobs::sensor_scan_tests::kind()).clone();
        let mut types = HashMap::from([
            ("minecraft:creeper".to_owned(), base.clone()),
            ("minecraft:blaze".to_owned(), base),
        ]);
        install(&mut types);
        reinforced(&mut types);
        let registry: HashMap<_, _> = types.into_iter().map(|(id, k)| (id, Arc::new(k))).collect();
        for id in [GIDDY_ID, REINFORCED_ID] {
            let m = Mob::new(1, registry[id].clone(), Vec3::ZERO, 0.);
            let tag = mob_to_nbt(&m, [5, 6, 7, 8], None, None);
            let mut restored = mob_from_nbt(&tag, &registry, 2, None).unwrap();
            assert_eq!(accepts_potion_hit(&restored), id == REINFORCED_ID);
            assert!(!restored.damage(5., Damage::of(DamageKind::Lava)));
            if id == REINFORCED_ID {
                assert!(matches!(restored.ai.nav.kind, NavKind::Flying));
                assert!(!restored.damage(5., Damage::of(DamageKind::Arrow)));
                assert!(restored.ai.goals.has("ReinforcedFlight"));
            } else {
                assert!(matches!(restored.ai.nav.kind, NavKind::Ground));
                assert!(!restored.ai.goals.has("ReinforcedFlight"));
            }
        }
    }
}
