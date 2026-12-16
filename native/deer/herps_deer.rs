//! AdventureZ 1.6.2 deer for the isolated development engine.
use super::{
    Mob, MobType, Species,
    goals::{
        Breed, Cx, Float, FollowParent, Goal, LookAtPlayer, MOVE, Panic, RandomLookAround, Stroll,
        Tempt,
    },
};
use std::{collections::HashMap, sync::Arc};

use crate::herps_deer_network::ID;

// Reuse the quadruped fallback mesh and common passive animal defaults only.
// A distinct species keeps breeding and parent selection separate from cattle.
pub(super) fn install(types: &mut HashMap<String, MobType>) {
    let Some(mut deer) = types.get("minecraft:cow").cloned() else {
        return;
    };
    deer.id = ID.to_owned();
    deer.species = Species::HerpsDeer;
    deer.width = f64::from(1.4_f32);
    deer.height = f64::from(1.8_f32);
    deer.eye_height = f64::from(1.8_f32 * 0.85);
    deer.max_health = 10.;
    deer.speed = 0.215;
    let attrs = Arc::make_mut(&mut deer.attributes);
    attrs.insert("minecraft:max_health".into(), f64::from(deer.max_health));
    attrs.insert("minecraft:movement_speed".into(), deer.speed);
    deer.food = [
        "minecraft:short_grass",
        "minecraft:tall_grass",
        "minecraft:fern",
    ]
    .map(String::from)
    .into();
    deer.tempt = deer.food.clone();
    deer.flags.animal = true;
    deer.step_sound = Some("entity.wolf.step");
    deer.sounds = voice(false);
    types.insert(deer.id.clone(), deer);
}

pub(super) fn voice(baby: bool) -> [&'static str; 3] {
    if baby {
        [
            "adventurez:baby_deer_idle",
            "adventurez:baby_deer_hurt",
            "adventurez:baby_deer_hurt",
        ]
    } else {
        [
            "adventurez:deer_idle",
            "adventurez:deer_hurt",
            "adventurez:deer_death",
        ]
    }
}

pub(super) fn register(m: &mut Mob) {
    let g = &mut m.ai.goals;
    g.add(0, Float);
    g.add(1, Panic::new(2.));
    g.add(2, Breed::new(1.));
    g.add(3, Tempt::new(1.22, m.kind.tempt.clone(), true));
    g.add(4, FollowParent::new(1.25));
    g.add(5, EscapePlayer::default());
    g.add(6, Stroll::avoiding_water(1.));
    g.add(7, LookAtPlayer::new(6.));
    g.add(8, RandomLookAround::default());
}

#[derive(Clone, Debug, Default)]
struct EscapePlayer {
    target: [f64; 3],
}

fn startled(distance_squared: Option<f64>) -> bool {
    distance_squared.is_some_and(|d| d < 4. * 4.)
}

impl Goal for EscapePlayer {
    fn flags(&self) -> u8 {
        MOVE
    }
    fn box_clone(&self) -> Box<dyn Goal> {
        Box::new(self.clone())
    }
    fn can_use(&mut self, m: &mut Mob, cx: &mut Cx) -> bool {
        if !startled(cx.w.nearest_player.map(|p| m.distance_sqr(p))) {
            return false;
        }
        // DefaultRandomPos.getPos, not a directional avoidance goal.
        let Some(target) = m.default_random_pos(cx.w, 12, 4) else {
            return false;
        };
        // A walkable floor alone may leave insufficient clearance for antlers/body.
        let [x, y, z] = target;
        if !cx
            .w
            .no_collision(m.bounds_at(horizon_core::geometry::Vec3::new(x, y, z)))
        {
            return false;
        }
        self.target = target;
        true
    }
    fn start(&mut self, m: &mut Mob, cx: &mut Cx) {
        m.nav_move_to(cx.w, self.target, 2.);
    }
    fn can_continue(&mut self, m: &mut Mob, _: &mut Cx) -> bool {
        !m.ai.nav.is_done()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::entity_nbt::{mob_from_nbt, mob_to_nbt};
    use horizon_core::geometry::Vec3;

    fn registry() -> HashMap<String, Arc<MobType>> {
        // MobTypes::load would set process-global tags from an empty fixture.
        let mut cow = (*crate::mobs::sensor_scan_tests::kind()).clone();
        Arc::make_mut(&mut cow.attributes).insert("minecraft:movement_speed".into(), 0.2);
        let mut types = HashMap::from([(cow.id.clone(), cow)]);
        install(&mut types);
        types
            .into_iter()
            .map(|(key, t)| (key, Arc::new(t)))
            .collect()
    }

    #[test]
    fn independent_type_and_goal_selection() {
        let types = registry();
        let cow = &types["minecraft:cow"];
        let d = &types[ID];
        assert_ne!(cow.species, d.species);
        assert_eq!(cow.attributes["minecraft:movement_speed"], 0.2);
        assert_eq!(d.attributes["minecraft:movement_speed"], 0.215);
        assert_eq!(d.max_health, 10.);
        assert_eq!(
            &*d.food,
            [
                "minecraft:short_grass",
                "minecraft:tall_grass",
                "minecraft:fern"
            ]
        );
        assert_eq!(d.tempt, d.food);
        let m = Mob::new(1, d.clone(), Vec3::ZERO, 0.);
        assert!(m.kind.flags.animal);
        assert!(crate::mobs::drops::is_animal(m.species()));
        assert_eq!(m.width(), 1.4);
        assert_eq!(m.height(), 1.8);
        for goal in [
            "Float",
            "Panic",
            "Breed",
            "Tempt",
            "FollowParent",
            "EscapePlayer",
            "Stroll",
            "LookAtPlayer",
            "RandomLookAround",
        ] {
            assert!(m.ai.goals.has(goal), "missing {goal}");
        }
    }

    #[test]
    fn escape_range() {
        assert!(!startled(None));
        assert!(startled(Some(15.99)));
        assert!(!startled(Some(16.)));
        assert!(!startled(Some(25.)));
    }

    #[test]
    fn baby_and_health_round_trip() {
        let types = registry();
        let mut deer = Mob::new(1, types[ID].clone(), Vec3::new(3., 66., 5.), 0.);
        deer.extra.age = -100;
        deer.health = 7.;
        let tag = mob_to_nbt(&deer, [1, 2, 3, 4], None, None);
        let saved = mob_from_nbt(&tag, &types, 2, None).unwrap();
        assert_eq!(saved.kind.id, ID);
        assert_eq!(saved.health, 7.);
        assert_eq!(saved.extra.age, -100);
        assert_eq!(saved.width(), 0.7);
        assert_eq!(saved.height(), 0.9);
        assert!(saved.ai.goals.has("EscapePlayer"));
    }

    #[test]
    fn feeding_growth_and_breeding_lockout_survive_reload() {
        use crate::mobs::ai::feed_animal;
        let types = registry();
        let mut m = Mob::new(1, types[ID].clone(), Vec3::ZERO, 0.);
        let mut rng = Mob::new(2, types[ID].clone(), Vec3::ZERO, 0.).random;
        let resume = |m: &Mob| {
            mob_from_nbt(&mob_to_nbt(m, [1, 2, 3, 4], None, None), &types, 7, None).unwrap()
        };
        assert!(feed_animal(&mut m, &mut rng).is_some());
        m = resume(&m);
        assert_eq!(m.extra.in_love, 600);
        assert!(feed_animal(&mut m, &mut rng).is_none());
        m.extra.in_love = 0;
        m.extra.age = 3000;
        assert!(feed_animal(&mut resume(&m), &mut rng).is_none());
        m.extra.age = -24000;
        assert!(feed_animal(&mut m, &mut rng).is_some());
        m = resume(&m);
        assert_eq!(m.extra.age, -21600);
        assert_eq!(voice(m.is_baby())[0], "adventurez:baby_deer_idle");
        assert_eq!(m.extra.in_love, 0);
    }
}

#[cfg(test)]
mod feeding {
    use super::*;
    use crate::entity_nbt::{mob_from_nbt, mob_to_nbt};
    use crate::mobs::ai::{feed_animal, takes_food};
    use horizon_core::{geometry::Vec3, random::LegacyRandom};

    #[test]
    fn reloading_fed_deer_preserves_breeding_gate_and_fawn_growth() {
        let base = (*crate::mobs::sensor_scan_tests::kind()).clone();
        let mut types = HashMap::from([("minecraft:cow".to_owned(), base)]);
        install(&mut types);
        let registry = HashMap::from([(ID.to_owned(), Arc::new(types.remove(ID).unwrap()))]);
        let mut rng = LegacyRandom::new(7);
        for (age, love, after, accepts_more) in [
            (0, 600, 0, false),
            (-2000, 0, -1800, true),
            (6000, 0, 6000, false),
        ] {
            let mut deer = Mob::new(1, registry[ID].clone(), Vec3::ZERO, 0.);
            deer.extra.age = age;
            assert_eq!(feed_animal(&mut deer, &mut rng).is_some(), age <= 0);
            let tag = mob_to_nbt(&deer, [1, 2, 3, 4], None, None);
            let loaded = mob_from_nbt(&tag, &registry, 2, None).unwrap();
            assert_eq!(loaded.extra.in_love, love);
            assert_eq!(loaded.extra.age, after);
            assert_eq!(takes_food(&loaded), accepts_more);
            assert_eq!(loaded.seen(None).in_love, love > 0);
        }
    }
}
