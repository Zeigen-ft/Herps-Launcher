//! Native opt-in Coral Golem. Only the host runs tick().
use super::{
    Damage, Mob, MobEvent, MobType, MobWorld, Species, Who,
    goals::{HurtByTarget, NearestTarget, RandomLookAround, Stroll},
};
use horizon_core::{
    geometry::{Aabb, Axis, Vec3},
    random::RandomSource,
};
use std::{collections::HashMap, sync::Arc};
pub mod controller;
use controller::{Event, Target};

pub(super) fn install(types: &mut HashMap<String, MobType>) {
    let Some(mut kind) = types.get("minecraft:creeper").cloned() else {
        return;
    };
    kind.id = crate::herps_deer_network::CORAL_ID.into();
    kind.species = Species::HerpsCoral;
    // Temporary collision dimensions and sensing range pending source review.
    kind.width = 2.;
    kind.height = 2.8;
    kind.eye_height = 2.3;
    kind.follow_range = 24.;
    kind.flags.breathes_water = true;
    kind.max_health = 110.;
    kind.speed = 0.28;
    kind.attack_damage = 11.;
    kind.sounds = ["", "entity.iron_golem.hurt", "entity.iron_golem.death"];
    kind.step_sound = Some("entity.iron_golem.step");
    let attrs = Arc::make_mut(&mut kind.attributes);
    for (name, value) in [
        ("max_health", kind.max_health as f64),
        ("movement_speed", kind.speed),
        ("attack_damage", kind.attack_damage as f64),
        ("follow_range", kind.follow_range),
    ] {
        attrs.insert(format!("minecraft:{name}"), value);
    }
    types.insert(kind.id.clone(), kind);
}

pub(super) fn register(m: &mut Mob) {
    m.ai.targets.add(1, HurtByTarget::new());
    m.ai.targets.add(2, NearestTarget::player(true));
    m.ai.goals.add(5, Stroll::new(0.8));
    m.ai.goals.add(6, RandomLookAround::default());
}

pub(super) fn supported(w: &MobWorld, b: Aabb) -> bool {
    supported_by(b, |pos| w.collision_bounds(pos))
}

// Collision shapes are block-local. Compare in the target's world coordinates,
// including the block containing the feet (slabs) and tall shapes below it.
fn supported_by(b: Aabb, mut shape_at: impl FnMut([i32; 3]) -> Option<Aabb>) -> bool {
    let feet = b.min(Axis::Y);
    let y = (feet - 0.001).floor() as i32;
    let span = |axis| b.min(axis).floor() as i32..=b.max(axis).floor() as i32;
    span(Axis::X).any(|x| {
        span(Axis::Z).any(|z| {
            [y, y - 1].into_iter().any(|j| {
                shape_at([x, j, z]).is_some_and(|shape| {
                    (j as f64 + shape.max(Axis::Y) - feet).abs() < 0.001
                        && [(Axis::X, x), (Axis::Z, z)].into_iter().all(|(a, offset)| {
                            offset as f64 + shape.max(a) > b.min(a)
                                && offset as f64 + shape.min(a) < b.max(a)
                        })
                })
            })
        })
    })
}

fn eligible(m: &Mob, w: &MobWorld, who: Who) -> bool {
    if let Who::Mob(id) = who {
        if id == m.id || w.seen(id).is_none_or(|s| s.species == Species::HerpsCoral) {
            return false;
        }
    } else {
        return w
            .player
            .as_ref()
            .is_some_and(|p| !p.creative && !p.spectator && !p.allies.contains(&m.id));
    }
    hostile_team(m, w, who)
}

fn hostile_team(m: &Mob, w: &MobWorld, who: Who) -> bool {
    !matches!((w.teams.of(Who::Mob(m.id)),w.teams.of(who)),(Some(a),Some(b)) if a.name==b.name)
}

pub(super) fn tick(m: &mut Mob, w: &MobWorld, events: &mut Vec<MobEvent>) {
    if !m.alive() {
        return;
    }
    let swimming = m.fluids.in_water;
    let target =
        m.ai.target
            .filter(|&id| eligible(m, w, id))
            .and_then(|id| w.target_info(id))
            .filter(|t| t.alive && t.can_be_seen_as_enemy)
            .map(|t| {
                let p = t.position;
                let delta = [p.x - m.position.x, p.y - m.position.y, p.z - m.position.z];
                m.look_at_speed([p.x, t.eye_y, p.z], 30., 30.);
                let grounded = !swimming
                    && m.coral.can_leap()
                    && m.distance_sqr(p) <= 225.
                    && supported(w, t.bounds);
                Target { delta, grounded }
            });
    let event = m.coral.step(target, m.on_ground, swimming, true, |n| {
        m.random.next_int_bound(n as i32).unwrap_or(0) as u32
    });
    if m.coral.frame() != 0 {
        m.nav_stop();
    } else if let Some(Target {
        delta: [x, y, z], ..
    }) = target
    {
        if swimming {
            m.nav_stop();
            let desired = swim(m.velocity, [x, y, z]);
            m.velocity = steer(desired, |v| {
                w.no_collision(m.bounds_at(Vec3::new(
                    m.position.x + v.x,
                    m.position.y + v.y,
                    m.position.z + v.z,
                )))
            });
        } else if (m.age as u32).wrapping_add(m.id) % 10 == 0 {
            m.nav_move_to_entity(
                w,
                [m.position.x + x, m.position.y + y, m.position.z + z],
                0,
                1.,
            );
        }
    }
    match event {
        Some(Event::SetVelocity([x, y, z])) => m.velocity = Vec3::new(x, y, z),
        Some(Event::Quake {
            inflate,
            bonus_bound,
        }) => {
            let area = m.bounds().inflate(Vec3::new(inflate, inflate, inflate));
            effects(m, events);
            for s in w.others_near(area) {
                if victim(m.id, s, area) && hostile_team(m, w, Who::Mob(s.id)) {
                    hit(m, Who::Mob(s.id), s.position, bonus_bound, events);
                }
            }
        }
        None => {}
    }
}

// Slide along a wall or rise over an obstruction. Travel still resolves the swept box.
fn steer(v: Vec3, clear: impl Fn(Vec3) -> bool) -> Vec3 {
    let mut slides = [Vec3::new(v.x, v.y, 0.), Vec3::new(0., v.y, v.z)];
    if v.z.abs() > v.x.abs() {
        slides.swap(0, 1);
    }
    if clear(v) {
        return v;
    }
    for slide in slides {
        if (slide.x != 0. || slide.z != 0.) && clear(slide) {
            return slide;
        }
    }
    let rise = Vec3::new(0., v.y.max(0.12), 0.);
    if clear(rise) { rise } else { Vec3::ZERO }
}

fn swim(v: Vec3, [x, y, z]: [f64; 3]) -> Vec3 {
    let gain = 0.12 / (x * x + y * y + z * z).sqrt().max(1.);
    Vec3::new(
        v.x * 0.75 + x * gain,
        v.y * 0.75 + y * gain + 0.02,
        v.z * 0.75 + z * gain,
    )
}

fn victim(id: u32, s: &super::Seen, area: Aabb) -> bool {
    s.id != id && s.alive && s.species != Species::HerpsCoral && s.bounds.intersects(area)
}

fn effects(m: &Mob, out: &mut Vec<MobEvent>) {
    let at = [m.position.x, m.position.y + 0.1, m.position.z];
    if !m.silent {
        out.push(MobEvent::Sound("entity.iron_golem.attack", at, 1., 0.7));
    }
    out.push(MobEvent::LevelParticles {
        kind: if m.fluids.in_water { "bubble" } else { "poof" },
        at,
        spread: [1.5, 0.2, 1.5],
        speed: 0.15,
        count: 24,
    });
}

fn hit(m: &mut Mob, who: Who, p: Vec3, bound: u32, out: &mut Vec<MobEvent>) {
    let from = [m.position.x, m.position.y, m.position.z];
    let (amount, velocity) = controller::impact(
        p.x - from[0],
        p.z - from[2],
        m.attrs.attack_damage,
        bound,
        |n| m.random.next_int_bound(n as i32).unwrap_or(0) as u32,
    );
    out.push(match who {
        Who::Player => MobEvent::AttackPlayer(amount, from),
        Who::Mob(target) => MobEvent::AttackMob {
            target,
            amount,
            source: Damage::mob(m.id, from),
        },
    });
    out.push(MobEvent::Push {
        target: who,
        velocity,
    });
}

/// Area attacks apply to all players. The ordinary AI only sees the nearest one.
/// Called after that player's individual events have been separated by the host.
pub fn route_players(
    m: &mut Mob,
    previous: controller::Controller,
    local: Option<&super::PlayerView>,
    guests: &[(u32, super::PlayerView)],
    mut allied: impl FnMut(Option<u32>) -> bool,
    local_events: &mut Vec<MobEvent>,
    guest_events: &mut Vec<(u32, MobEvent)>,
) {
    if previous.frame() == m.coral.frame() {
        return;
    }
    let Some(Event::Quake {
        inflate,
        bonus_bound,
    }) = m.coral.quake()
    else {
        return;
    };
    // Movement is integrated after AI, so use the pre-travel box and origin.
    let origin = m.previous;
    let area = m
        .bounds_at(origin)
        .inflate(Vec3::new(inflate, inflate, inflate));
    let players = local
        .into_iter()
        .map(|p| (None, p))
        .chain(guests.iter().map(|(id, p)| (Some(*id), p)));
    for (conn, p) in players {
        if !p.alive || p.spectator || p.creative || !p.bounds.intersects(area) || allied(conn) {
            continue;
        }
        let (amount, velocity) = controller::impact(
            p.position.x - origin.x,
            p.position.z - origin.z,
            m.attrs.attack_damage,
            bonus_bound,
            |n| m.random.next_int_bound(n as i32).unwrap_or(0) as u32,
        );
        let pair = [
            MobEvent::AttackPlayer(amount, [origin.x, origin.y, origin.z]),
            MobEvent::Push {
                target: Who::Player,
                velocity,
            },
        ];
        match conn {
            Some(id) => guest_events.extend(pair.map(|e| (id, e))),
            None => local_events.extend(pair),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::super::PlayerView;
    use super::*;
    use crate::{
        entity_nbt::{mob_from_nbt, mob_to_nbt},
        herps_deer_network::CORAL_ID,
    };
    // PlayerView fixture
    #[test]
    fn host_and_multiple_guests_hit_once_even_during_movement() {
        let mut m = golem();
        m.previous = Vec3::new(0., 64., 0.);
        m.position = Vec3::new(20., 64., 0.);
        m.coral = controller::Controller::decode(0x202).unwrap();
        let mut spectator = view(0., false);
        spectator.spectator = true;
        let mut dead = view(0., false);
        dead.alive = false;
        let guests = [
            (1, view(1., false)),
            (2, view(-1., false)),
            (3, view(0., true)),
            (4, spectator),
            (5, dead),
            (6, view(30., false)),
            (7, view(1., false)),
        ];
        let mut local = Vec::new();
        let mut remote = Vec::new();
        for frame in [0x201, 0x202] {
            route_players(
                &mut m,
                controller::Controller::decode(frame).unwrap(),
                Some(&view(1., false)),
                &guests,
                |id| id == Some(7),
                &mut local,
                &mut remote,
            );
        }
        assert_eq!(local.len(), 2);
        assert_eq!(
            remote.iter().map(|(id, _)| *id).collect::<Vec<_>>(),
            [1, 1, 2, 2]
        );
        assert!(matches!(
            remote[0].1,
            MobEvent::AttackPlayer(11.0..=14.0, [0., 64., 0.])
        ));
        assert!(matches!(
            remote[3].1,
            MobEvent::Push {
                velocity: [-2., 0.5, 0.],
                ..
            }
        ));
    }

    #[test]
    fn support_is_world_relative_and_requires_overlap() {
        for (x, y, z, h) in [(70, 64, -22, 1.), (-71, -30, 3, 0.5), (42, 20, 32, 1.5)] {
            let feet = y as f64 + h;
            let body = |dx: f64| {
                Aabb::new(
                    Vec3::new(x as f64 + dx, feet, z as f64),
                    Vec3::new(x as f64 + dx + 0.6, feet + 1.8, z as f64 + 0.6),
                )
            };
            let block = |pos: [i32; 3]| {
                (pos == [x, y, z]).then(|| Aabb::new(Vec3::ZERO, Vec3::new(0.5, h, 1.)))
            };
            assert!(supported_by(body(0.2), block));
            assert!(!supported_by(body(0.5), block));
            assert!(!supported_by(body(0.2), |_| None));
        }
    }
    #[test]
    fn swim_slides_then_rises_but_never_drives_into_a_ceiling() {
        let v = Vec3::new(0.1, 0., -0.2);
        assert_eq!(steer(v, |_| true), v);
        assert_eq!(steer(v, |v| v.z == 0.), Vec3::new(0.1, 0., 0.));
        assert!(steer(v, |v| v.y > 0.).y > 0.);
        assert_eq!(steer(v, |_| false), Vec3::ZERO);
    }
    fn golem() -> Mob {
        let mut base = (*super::super::sensor_scan_tests::kind()).clone();
        base.category = "monster".into();
        let mut types = HashMap::from([("minecraft:creeper".into(), base)]);
        install(&mut types);
        Mob::new(1, Arc::new(types.remove(CORAL_ID).unwrap()), Vec3::ZERO, 0.)
    }
    #[test]
    fn reload_during_smash_preserves_exact_hit_and_cooldown() {
        let mut m = golem();
        assert_eq!(m.health, 110.);
        assert!(m.kind.flags.breathes_water);
        assert!(m.ai.targets.has("NearestTarget"));
        assert!(!m.ai.goals.has("Swell") && !m.ai.goals.has("MeleeAttack"));
        m.health = 76.;
        m.coral = controller::Controller::decode((120 << 16) | 0x201).unwrap();
        let types = HashMap::from([(CORAL_ID.to_owned(), m.kind.clone())]);
        for should_hit in [true, false] {
            let tag = mob_to_nbt(&m, [1, 2, 3, 4], None, None);
            let mut restored = mob_from_nbt(&tag, &types, 2, None).unwrap();
            assert_eq!(restored.health, 76.);
            assert_eq!(restored.coral, m.coral);
            assert_eq!(
                matches!(
                    restored.coral.step(None, true, false, true, |_| 0),
                    Some(Event::Quake { .. })
                ),
                should_hit
            );
            m = restored;
        }
    }
    #[test]
    fn quake_bounds_damage_and_effects() {
        let mut m = golem();
        let area = m.bounds().inflate(Vec3::new(3., 3., 3.));
        let mut other = Mob::new(
            2,
            super::super::sensor_scan_tests::kind(),
            Vec3::new(4.2, 0., 0.),
            0.,
        );
        assert!(victim(1, &other.seen(None), area));
        assert!(!victim(2, &other.seen(None), area));
        assert!(!victim(2, &m.seen(None), area));
        let mut events = Vec::new();
        hit(&mut m, Who::Mob(2), other.position, 2, &mut events);
        let MobEvent::AttackMob {
            target: 2,
            amount,
            source,
        } = events[0]
        else {
            panic!()
        };
        assert!((11.0..=12.0).contains(&amount));
        assert!(other.damage(amount, source));
        assert!(!victim(1, &other.seen(None), area));
        hit(&mut m, Who::Player, Vec3::ZERO, 4, &mut events);
        effects(&m, &mut events);
        assert!(matches!(events[2], MobEvent::AttackPlayer(11.0..=14.0, _)));
        assert!(matches!(
            events[3],
            MobEvent::Push {
                velocity: [0., 0.5, 0.],
                ..
            }
        ));
        assert!(matches!(events[4], MobEvent::Sound(..)));
        assert!(matches!(
            events[5],
            MobEvent::LevelParticles { kind: "poof", .. }
        ));
        m.silent = true;
        m.fluids.in_water = true;
        effects(&m, &mut events);
        assert!(matches!(
            events[6],
            MobEvent::LevelParticles { kind: "bubble", .. }
        ));
        assert!(swim(Vec3::ZERO, [1., 3., 0.]).y > 0.);
        assert!(swim(Vec3::ZERO, [0., -3., 0.]).y < 0.);
    }
    #[test]
    fn indexed_density_matches_full_scan() {
        use super::super::seen_grid::SeenGrid;
        use std::time::Instant;
        let kind = super::super::sensor_scan_tests::kind();
        for n in [64usize, 100, 250, 500, 512, 1000, 2000, 2048] {
            let seen: Vec<_> = (0..n)
                .map(|id| {
                    let p = Vec3::new((id % 64) as f64, 0., (id / 64) as f64);
                    Mob::new(id as u32, kind.clone(), p, 0.).seen(None)
                })
                .collect();
            let grid = SeenGrid::new(seen.iter().map(|s| s.bounds));
            let mut samples = Vec::new();
            let mut before = vec![];
            let mut after = vec![];
            let mut indices = Vec::new();
            for i in 0..1000 {
                let me = &seen[i % n];
                let area = me.bounds.inflate(Vec3::new(4., 4., 4.));
                let start = Instant::now();
                indices.clear();
                assert!(grid.candidates(area, &mut indices));
                let count = indices
                    .iter()
                    .filter(|&&j| victim(me.id, &seen[j as usize], area))
                    .count();
                samples.push(start.elapsed().as_nanos());
                // Reproduce the old unindexed MobWorld::seen fallback vs reusing
                // the validated candidate. Team filtering is common to both.
                for old in [i % 2 == 0, i % 2 != 0] {
                    let start = Instant::now();
                    let hits = indices
                        .iter()
                        .filter(|&&j| {
                            let s = &seen[j as usize];
                            victim(me.id, s, area)
                                && (!old
                                    || std::hint::black_box(&seen)
                                        .iter()
                                        .find(|t| t.id == s.id)
                                        .is_some_and(|t| t.species != Species::HerpsCoral))
                        })
                        .count();
                    (if old { &mut before } else { &mut after }).push(start.elapsed().as_nanos());
                    assert_eq!(count, hits);
                }
                assert_eq!(
                    count,
                    seen.iter().filter(|s| victim(me.id, s, area)).count()
                );
            }
            before.sort_unstable();
            after.sort_unstable();
            println!(
                "snapshot filter n={n} old_ns_p50={} old_ns_p95={} new_ns_p50={} new_ns_p95={}",
                before[499], before[949], after[499], after[949]
            );
            samples.sort_unstable();
            println!(
                "debug quake broad phase + filter, n={n}, snapshot_bytes={}, samples=1000, p50={}ns p95={}ns p99={}ns max={}ns",
                n * std::mem::size_of::<super::super::Seen>(),
                samples[499],
                samples[949],
                samples[989],
                samples[999]
            );
        }
    }
}

#[cfg(test)]
mod steering_tests {
    use super::*;
    #[test]
    fn swim_has_buoyancy_damping_and_bounded_acceleration() {
        let still = swim(Vec3::ZERO, [0.; 3]);
        assert_eq!(still, Vec3::new(0., 0.02, 0.));
        let drift = swim(Vec3::new(1., 0., -1.), [0.; 3]);
        assert_eq!(drift, Vec3::new(0.75, 0.02, -0.75));
        for scale in [1., 50., 1_000.] {
            let v = swim(Vec3::ZERO, [3. * scale, 0., 4. * scale]);
            assert!((v.x - 0.072).abs() < 1e-10 && (v.z - 0.096).abs() < 1e-10);
        }
    }
}
