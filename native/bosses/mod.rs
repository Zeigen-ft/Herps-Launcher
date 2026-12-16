//! Full-pack native preview. Only the authoritative simulation advances fights.
use super::{DamageKind, Mob, MobEvent, MobType, MobWorld, Species, Who, goals::NearestTarget};
use horizon_core::{
    geometry::{Aabb, Axis, Vec3},
    random::RandomSource,
};
use serde::{Deserialize, Serialize};
use std::{collections::HashMap, sync::Arc};
pub mod boss;
pub mod encounter;
pub mod guardian;
pub mod special;
use boss::{Context, REGISTRY, Source, Target};
use encounter::{Impact, Motion};
use guardian::{Area, Clip, Event, Fight};

pub(super) fn install(types: &mut HashMap<String, MobType>) {
    let Some(base) = types.get("minecraft:creeper").cloned() else {
        return;
    };
    for p in REGISTRY {
        let mut k = base.clone();
        k.id = p.id.into();
        if p.kind == boss::Kind::Leviathan {
            k.flags.breathes_water = true;
        }
        // Pinned ModEntities registrations, including the Leviathan's eye override.
        use boss::Kind::*;
        let (width, height): (f32, f32) = match p.kind {
            Guardian => (2.5, 3.8),
            Monstrosity => (3., 5.75),
            Ignis => (2.25, 3.5),
            Harbinger => (1.6, 3.75),
            Leviathan => (4.5, 3.),
            Remnant => (4.35, 5.),
            Maledictus => (1.5, 3.),
            Scylla => (1.4, 3.),
        };
        k.width = width.into();
        k.height = height.into();
        k.eye_height = if p.kind == Leviathan {
            1.35
        } else {
            k.height * 0.85
        };
        k.flags.fire_immune = true;
        k.species = Species::HerpsBoss;
        k.max_health = p.hp;
        k.attack_damage = p.damage;
        k.armor = p.armor;
        k.follow_range = p.range as f64;
        k.speed = p.speed as f64;
        k.sounds = ["", "entity.iron_golem.hurt", "entity.iron_golem.death"];
        let a = Arc::make_mut(&mut k.attributes);
        for (name, v) in [
            ("max_health", p.hp),
            ("attack_damage", p.damage),
            ("armor", p.armor),
            ("movement_speed", p.speed),
            ("follow_range", p.range),
        ] {
            a.insert(format!("minecraft:{name}"), v as f64);
        }
        types.insert(k.id.clone(), k);
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct State {
    fight: Fight,
    seed: u64,
    #[serde(skip)]
    strike: Option<Area>,
    #[serde(skip)]
    pull: bool,
}
impl State {
    fn new(seed: u64) -> Self {
        Self {
            fight: Fight::spawn(),
            seed,
            strike: None,
            pull: false,
        }
    }
    fn advance(&mut self, targets: &[Target]) -> Option<Event> {
        let tick = self.fight.frame().tick.checked_add(1)?;
        let event = self
            .fight
            .step(tick, targets, |n| {
                // SplitMix64 with rejection sampling. Save the stream alongside the fight.
                loop {
                    self.seed = self.seed.wrapping_add(0x9e3779b97f4a7c15);
                    let mut z = self.seed;
                    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
                    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
                    let v = (z ^ (z >> 31)) as u32;
                    if v >= n.wrapping_neg() % n {
                        break v % n;
                    }
                }
            })
            .ok()
            .flatten();
        self.pull = matches!(event, Some(Event::Pull));
        self.strike = match event {
            Some(Event::Strike(a)) => Some(a),
            _ => None,
        };
        event
    }
    pub fn save(&self, hp: f32) -> String {
        let mut copy = self.clone();
        copy.fight.sync_health(hp);
        serde_json::to_string(&copy).unwrap()
    }
    pub fn restore(raw: &str, hp: f32) -> Option<Box<Self>> {
        if raw.len() > 4096 {
            return None;
        }
        let s: Self = serde_json::from_str(raw).ok()?;
        let f = Fight::restore(&serde_json::to_vec(&s.fight).ok()?).ok()?;
        (f.frame().hp == hp && f.frame().tick < u64::MAX).then(|| Box::new(s))
    }
}
pub(super) fn register(m: &mut Mob) {
    let kind = boss::Boss::spawn(&m.kind.id).unwrap().profile().kind;
    m.boss_arena = Some(Box::new(special::Arena::new(kind)));
    m.ai.targets.add(2, NearestTarget::player(true));
    if m.kind.id == REGISTRY[0].id {
        m.guardian = Some(Box::new(State::new(m.random.next_int() as u64)));
    } else {
        let b = boss::Boss::spawn(&m.kind.id).unwrap();
        m.encounter = Some(Box::new(encounter::Encounter::new(b.profile().kind)));
    }
}
pub(super) fn accepts(m: &mut Mob, kind: DamageKind) -> bool {
    let src = if kind == DamageKind::Arrow {
        Source::Arrow
    } else {
        Source::Other
    };
    let mut ctx = Context {
        bypass: kind.bypasses_invulnerability(),
        ..Context::default()
    };
    if let Some(s) = &mut m.guardian {
        s.fight.sync_health(m.health);
        ctx.phase_animation = s.fight.frame().clip == Clip::Destruction;
        s.fight.boss().multiplier(src, ctx) > 0.
    } else {
        let Some(mut b) = boss::Boss::spawn(&m.kind.id) else {
            return false;
        };
        if b.profile().kind == boss::Kind::Leviathan
            && !ctx.bypass
            && !m.fluids.eye_in_water
            && special::number(boss::Kind::Leviathan, "ImmuneOutofWater") != 0.
        {
            return false;
        }
        if let Some(s) = &m.encounter {
            let attack = s.context();
            ctx.attack_state = attack.attack_state;
            ctx.attack_ticks = attack.attack_ticks;
        }
        b.sync_health(m.health);
        b.multiplier(src, ctx) > 0.
    }
}
pub(super) fn armor(m: &Mob) -> f32 {
    m.guardian
        .as_ref()
        .map_or(m.kind.armor, |s| s.fight.boss().profile().armor)
}
fn delta(o: Vec3, p: Vec3) -> [f32; 3] {
    [(p.x - o.x) as f32, (p.y - o.y) as f32, (p.z - o.z) as f32]
}
fn gaps(a: Aabb, b: Aabb) -> [f32; 3] {
    [Axis::X, Axis::Y, Axis::Z]
        .map(|i| ((b.min(i) - a.max(i)).max(0.) - (a.min(i) - b.max(i)).max(0.)) as f32)
}
fn push(impact: Impact, target: Who, d: [f32; 3]) -> Option<MobEvent> {
    if impact.push == 0. {
        return None;
    }
    let k = impact.push / f64::from(d[0].hypot(d[2]).max(0.1));
    Some(MobEvent::Push {
        target,
        velocity: [d[0] as f64 * k, 0.28, d[2] as f64 * k],
    })
}
fn origin(m: &Mob) -> Vec3 {
    Vec3::new(m.position.x, m.position.y + m.kind.eye_height, m.position.z)
}
fn move_boss(m: &mut Mob, w: &MobWorld, cmd: Motion, target: Option<Target>) {
    let flying = m.kind.id == REGISTRY[3].id;
    let swim = m.kind.id == REGISTRY[4].id && m.fluids.in_water;
    m.no_gravity = flying || swim;
    if cmd == Motion::Approach && !flying && !swim {
        if let Some(p) = &w.player
            && (m.age % 10 == 0 || m.age < 10)
        {
            m.nav_move_to_entity(w, [p.position.x, p.position.y, p.position.z], 0, 1.);
        }
        return;
    }
    m.nav_stop();
    let desired = if let Motion::Dash(speed) = cmd {
        let yaw = m.encounter.as_ref().unwrap().heading();
        Vec3::new(
            -yaw.sin() * speed,
            if flying { 0. } else { m.velocity.y },
            yaw.cos() * speed,
        )
    } else if flying || swim {
        let [x, y, z] = target.map(|v| v.delta).unwrap_or_default().map(f64::from);
        let scale = if cmd == Motion::Approach {
            m.kind.speed / x.hypot(z).max(1.)
        } else {
            0.
        };
        let lift = if flying && target.is_some() { 2.5 } else { 0. };
        Vec3::new(x * scale, ((y + lift) * 0.18).clamp(-0.34, 0.34), z * scale)
    } else {
        return;
    };
    let dest = Vec3::new(
        m.position.x + desired.x,
        m.position.y + desired.y,
        m.position.z + desired.z,
    );
    m.velocity = if w.no_collision(m.bounds_at(dest)) {
        desired
    } else {
        Vec3::ZERO
    };
}
fn absorb_lava(
    pos: Vec3,
    shape: (i32, i32),
    enabled: bool,
    mut lava: impl FnMut([i32; 3]) -> bool,
    mut remove: impl FnMut([i32; 3]),
) {
    if !enabled {
        return;
    }
    let (r, h) = shape;
    let [x, y, z] = [pos.x, pos.y, pos.z].map(|c| c.floor() as i32);
    for dx in -r..=r {
        for dz in -r..=r {
            for dy in 0..=h {
                let at = [x + dx, y + dy, z + dz];
                if lava(at) {
                    remove(at)
                }
            }
        }
    }
}
fn recharge(hp: f32, max: f32) -> f32 {
    if hp <= 0. {
        return hp;
    }
    (hp + 15. * special::number(boss::Kind::Monstrosity, "healthMultiplier")).min(max)
}
pub(super) fn tick(m: &mut Mob, w: &MobWorld, out: &mut Vec<MobEvent>) {
    if let Some(a) = m.boss_arena.as_mut() {
        a.recover();
        if m.health > 0. && !m.no_ai {
            m.health = (m.health + a.healing(m.age, m.ai.target.is_some())).min(m.attrs.max_health);
        }
    }
    let target =
        m.ai.target
            .filter(|t| *t == Who::Player)
            .and_then(|_| w.player.as_ref())
            .filter(|p| p.alive && !p.spectator && !p.creative && !p.allies.contains(&m.id))
            .filter(|p| w.line_of_sight(origin(m), Vec3::new(p.eye[0], p.eye[1], p.eye[2])))
            .map(|p| {
                m.look_at_speed(p.eye, 30., 30.);
                Target {
                    id: 0,
                    delta: delta(m.position, p.position),
                    grounded: m.guardian.is_some() && super::herps_coral::supported(w, p.bounds),
                }
            });
    let impact = if let Some(s) = &mut m.encounter {
        let mut boss = boss::Boss::spawn(&m.kind.id).unwrap();
        boss.sync_health(m.health);
        let motion = s.tick_in(&boss, target.map(|t| t.delta), m.fluids.in_lava);
        if let Some(shape) = s.absorption() {
            m.health = recharge(m.health, m.attrs.max_health);
            absorb_lava(
                m.position,
                shape,
                w.mob_griefing,
                |[x, y, z]| w.block_name(x, y, z) == "minecraft:lava",
                |pos| {
                    out.push(MobEvent::SetBlock {
                        pos,
                        state: w.world.air,
                    })
                },
            );
            if shape.0 == 4 && !m.silent {
                out.push(MobEvent::Sound(
                    "item.bucket.fill_lava",
                    [m.position.x, m.position.y, m.position.z],
                    6.,
                    0.5,
                ));
            }
        }
        if s.releases() {
            s.pending = None;
            if let (Some(t), Some(arena)) = (target, m.boss_arena.as_mut()) {
                arena.cast(m.position, t.delta);
            }
        }
        let hit = s.pending;
        move_boss(m, w, motion, target);
        hit
    } else {
        let Some(s) = &mut m.guardian else { return };
        s.fight.sync_health(m.health);
        let event = s.advance(target.as_slice());
        let frame = s.fight.frame();
        if matches!(event, Some(Event::Volley))
            && let (Some(t), Some(arena)) = (target, m.boss_arena.as_mut())
        {
            let supported = w.player.as_ref().is_some_and(|p| {
                let [x, y, z] =
                    [p.position.x, p.position.y, p.position.z].map(|v| v.floor() as i32);
                p.swimming
                    || w.fluid(x, y, z) == crate::blocks::Fluid::Water
                    || w.solid(x, y - 1, z)
            });
            arena.volley(m.position, t, supported, || m.random.next_double());
        }
        if frame.clip == Clip::RageUppercut
            && frame.age == 84
            && let (Some(t), Some(arena)) = (target, m.boss_arena.as_mut())
        {
            let y = m.position.y;
            let other = y + f64::from(t.delta[1]);
            let low = y.min(other).floor() as i32;
            let high = y.max(other).floor() as i32 + 1;
            arena.fan(m.position, t.delta, |x, z| {
                (low..=high).rev().find_map(|level| {
                    if !w.solid(x, level - 1, z) {
                        return None;
                    }
                    let h = w.block_floor_height(x, level, z);
                    h.is_finite().then_some(f64::from(level) + h)
                })
            });
        }
        if matches!(event, Some(Event::StompRunes))
            && let Some(arena) = m.boss_arena.as_mut()
        {
            let y = m.position.y.floor() as i32;
            let variant = m.random.next_int_bound(3).unwrap_or(0) as u32;
            arena.stomp(m.position, variant, |x, z| {
                (y - 1..=y + 2).rev().find_map(|level| {
                    if !w.solid(x, level - 1, z) {
                        return None;
                    }
                    let height = w.block_floor_height(x, level, z);
                    height.is_finite().then_some(f64::from(level) + height)
                })
            });
        }
        m.attrs.speed = s.fight.boss().profile().speed as f64;
        if let Some(Event::Advance { .. }) = event {
            if let Some(p) = &w.player
                && (m.age % 10 == 0 || m.age < 10)
            {
                m.nav_move_to_entity(w, [p.position.x, p.position.y, p.position.z], 0, 1.);
            }
        } else {
            m.nav_stop();
        }
        match event {
            Some(Event::Strike(area)) => Some(Impact {
                area,
                inner: 0.,
                yaw: m.head_yaw,
                push: 0.,
            }),
            Some(Event::BurstParticles | Event::StompRunes) => {
                out.push(MobEvent::LevelParticles {
                    kind: "portal",
                    at: [m.position.x, m.position.y + 0.25, m.position.z],
                    spread: [2., 0.3, 2.],
                    speed: 0.12,
                    count: 32,
                });
                None
            }
            _ => None,
        }
    };
    if let Some(hit) = impact {
        let o = m.position;
        let at = [o.x, o.y, o.z];
        let range = f64::from(hit.area.reach);
        if !m.silent {
            out.push(MobEvent::Sound(
                if hit.push > 0. {
                    "entity.generic.explode"
                } else {
                    "entity.iron_golem.attack"
                },
                at,
                1.,
                0.8,
            ));
        }
        out.push(MobEvent::LevelParticles {
            kind: if m.fluids.in_water { "bubble" } else { "poof" },
            at,
            spread: [1.25, 0.3, 1.25],
            speed: 0.12,
            count: 16,
        });
        for v in w.others_near(
            m.bounds()
                .inflate(Vec3::new(range, hit.area.height as f64, range)),
        ) {
            if !v.alive
                || v.id == m.id
                || v.species == Species::HerpsBoss
                || matches!((w.teams.of(Who::Mob(m.id)),w.teams.of(Who::Mob(v.id))),(Some(x),Some(y)) if x.name==y.name)
            {
                continue;
            }
            let d = if hit.area.arc == 360. {
                gaps(m.bounds(), v.bounds)
            } else {
                delta(o, v.position)
            };
            if let Some(amount) = hit.damage(d, v.herps_max_health)
                && w.line_of_sight(origin(m), Vec3::new(v.position.x, v.eye_y, v.position.z))
            {
                out.push(if hit.area.stun_ticks > 0 {
                    guardian_hit(hit.area, Who::Mob(v.id), m.id, amount, at)
                } else {
                    MobEvent::AttackMob {
                        target: v.id,
                        amount,
                        source: super::Damage::mob(m.id, at),
                    }
                });
                out.extend(push(hit, Who::Mob(v.id), d));
            }
        }
    }
}
fn guardian_hit(area: Area, target: Who, owner: u32, amount: f32, from: [f64; 3]) -> MobEvent {
    MobEvent::HerpsGuardianHit {
        target,
        owner,
        amount,
        from,
        shield: area.shield_ticks,
        stun: area.stun_ticks,
        lift: area.lift,
    }
}
pub fn route_world(
    m: &mut Mob,
    world: &MobWorld,
    guests: &[(u32, super::PlayerView)],
    mut blocked: impl FnMut(Option<u32>, &super::PlayerView, Vec3) -> bool,
    out: &mut Vec<MobEvent>,
    remote: &mut Vec<(u32, MobEvent)>,
) {
    if !m.alive() || m.removed {
        return;
    }
    special::update(m, world, guests, &mut blocked, out);
    route(m, world.player.as_ref(), guests, blocked, out, remote);
}
pub fn route(
    m: &mut Mob,
    local: Option<&super::PlayerView>,
    guests: &[(u32, super::PlayerView)],
    mut allied: impl FnMut(Option<u32>, &super::PlayerView, Vec3) -> bool,
    out: &mut Vec<MobEvent>,
    remote: &mut Vec<(u32, MobEvent)>,
) {
    special::players(m, local, guests, &mut allied, out, remote);
    let pulling = m
        .guardian
        .as_mut()
        .is_some_and(|s| std::mem::take(&mut s.pull));
    let impact = m
        .encounter
        .as_mut()
        .and_then(|s| s.pending.take())
        .or_else(|| {
            m.guardian
                .as_mut()
                .and_then(|s| s.strike.take())
                .map(|area| Impact {
                    area,
                    inner: 0.,
                    yaw: m.head_yaw,
                    push: 0.,
                })
        });
    if !pulling && impact.is_none() {
        return;
    }
    let o = m.previous;
    for (id, p) in local
        .into_iter()
        .map(|p| (None, p))
        .chain(guests.iter().map(|(i, p)| (Some(*i), p)))
    {
        if !p.alive
            || p.creative
            || p.spectator
            || p.allies.contains(&m.id)
            || allied(id, p, Vec3::new(o.x, o.y + m.kind.eye_height, o.z))
        {
            continue;
        }
        if pulling {
            let d = delta(o, p.position);
            if d.iter().map(|v| v * v).sum::<f32>() < 64. {
                let event = MobEvent::Push {
                    target: Who::Player,
                    velocity: [-0.035 * d[0] as f64, 0., -0.035 * d[2] as f64],
                };
                match id {
                    Some(i) => remote.push((i, event)),
                    None => out.push(event),
                }
            }
            continue;
        }
        let Some(a) = impact else { continue };
        let d = if a.area.arc == 360. {
            gaps(m.bounds_at(o), p.bounds)
        } else {
            delta(o, p.position)
        };
        if let Some(amount) = a.damage(d, p.herps_max_health) {
            let from = [o.x, o.y, o.z];
            let e = if m.guardian.is_some() {
                guardian_hit(a.area, Who::Player, m.id, amount, from)
            } else {
                MobEvent::AttackPlayer(amount, from)
            };
            for event in std::iter::once(e).chain(push(a, Who::Player, d)) {
                match id {
                    Some(i) => remote.push((i, event)),
                    None => out.push(event),
                }
            }
        }
    }
}
pub(super) fn death(m: &mut Mob, drops: bool, out: &mut Vec<MobEvent>) {
    let Some(s) = &mut m.guardian else { return };
    // The Guardian stops drifting on death but can still fall.
    m.velocity = Vec3::new(0., m.velocity.y, 0.);
    s.fight.sync_health(0.);
    let at = [m.position.x, m.position.y, m.position.z];
    if let Some(e) = s.advance(&[]) {
        if drops {
            for item in e.drops() {
                out.push(MobEvent::DropItem {
                    item: item.into(),
                    count: 1,
                    at,
                });
            }
        }
        if !m.silent
            && let Some(sound) = match e {
                Event::LandSound => Some("entity.iron_golem.death"),
                Event::TeleportSound => Some("entity.shulker.teleport"),
                _ => None,
            }
        {
            out.push(MobEvent::Sound(sound, at, 1., 1.));
        }
    }
    m.death_time = if s.fight.frame().clip == Clip::Complete {
        196
    } else {
        s.fight.frame().age as i32
    };
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        entity_nbt::{mob_from_nbt, mob_to_nbt},
        herps_deer_network as net,
    };
    pub(super) fn spawn(i: usize) -> Mob {
        let mut k = (*super::super::sensor_scan_tests::kind()).clone();
        k.category = "monster".into();
        let mut types = HashMap::from([("minecraft:creeper".into(), k)]);
        install(&mut types);
        Mob::new(
            7,
            Arc::new(types.remove(REGISTRY[i].id).unwrap()),
            Vec3::ZERO,
            0.,
        )
    }
    pub(super) fn reload(m: &Mob) -> Mob {
        let tag = mob_to_nbt(m, [5, 6, 7, 8], None, None);
        mob_from_nbt(
            &tag,
            &HashMap::from([(m.kind.id.clone(), m.kind.clone())]),
            12,
            None,
        )
        .unwrap()
    }
    #[test]
    fn brand_reduces_defense_through_reload_and_expires() {
        let id = "cataclysm:blazing_brand";
        crate::brewing::register_mod_effects([(
            id.to_owned(),
            14423100,
            crate::brewing::Category::Harmful,
        )]);
        let mut plain = spawn(1);
        let mut marked = spawn(1);
        marked.add_effect(id, 60, 0);
        for _ in 0..30 {
            super::super::ai::tick_effects(&mut marked);
        }
        let mut restored = reload(&marked);
        assert!(restored.has_effect(id));
        for m in [&mut plain, &mut restored] {
            assert!(m.damage(8., super::super::Damage::mob(77, [0., 0., 1.])));
        }
        assert!(restored.health < plain.health);
        for _ in 0..29 {
            super::super::ai::tick_effects(&mut restored);
        }
        assert!(restored.has_effect(id));
        super::super::ai::tick_effects(&mut restored);
        assert!(!restored.has_effect(id));
    }
    #[test]
    fn registry_wire_and_reload() {
        for (i, p) in REGISTRY.iter().enumerate() {
            let m = spawn(i);
            assert_eq!(m.health, p.hp);
            assert_eq!(m.guardian.is_some(), i == 0);
            assert_eq!(reload(&m).kind.id, p.id);
            let wire = net::boss_wire(p.id).unwrap();
            assert_eq!(net::wire_name(wire, net::BOSSES), Some(p.id));
            assert_eq!(net::wire_name(wire, net::CORAL), None);
        }
    }
    #[test]
    fn host_damage_phase_and_reward_after_reload() {
        let mut m = spawn(0);
        assert!(!m.damage(8., super::super::Damage::of(DamageKind::Arrow)));
        // Start just above the transition and cross it with one legal hit.
        m.health = 175.;
        assert!(m.damage(16., super::super::Damage::of(DamageKind::Generic)));
        m = reload(&m);
        let s = m.guardian.as_mut().unwrap();
        s.advance(&[]);
        assert_eq!(s.fight.frame().clip, Clip::Destruction);
        assert_eq!(armor(&m), 15.);
        assert!(!accepts(&mut m, DamageKind::Arrow));
        for _ in 0..75 {
            m.guardian.as_mut().unwrap().advance(&[]);
        }
        assert!(accepts(&mut m, DamageKind::Arrow));
        m.health = 0.;
        let mut out = vec![];
        for i in 0..196 {
            if i == 0 || i == 195 {
                m = reload(&m);
            }
            death(&mut m, true, &mut out);
        }
        let count = |out: &[MobEvent]| {
            out.iter().filter(|e|matches!(e,MobEvent::DropItem{item,..} if item.as_ref()=="cataclysm:gauntlet_of_guard")).count()
        };
        assert_eq!(count(&out), 1);
        m = reload(&m);
        death(&mut m, true, &mut out);
        assert_eq!(count(&out), 1);
    }
    #[test]
    fn guardian_fall_preserves_vertical_motion_and_teleports_once_after_reload() {
        for silent in [false, true] {
            let mut m = spawn(0);
            m.health = 0.;
            for tick in 1..=196 {
                if tick == 100 || tick == 101 {
                    m = reload(&m);
                }
                m.silent = silent;
                m.velocity = Vec3::new(0.3, -0.4, -0.2);
                let mut out = vec![];
                death(&mut m, false, &mut out);
                assert_eq!([m.velocity.x, m.velocity.y, m.velocity.z], [0., -0.4, 0.]);
                assert_eq!(
                    out.iter()
                        .filter(|e| matches!(
                            e,
                            MobEvent::Sound("entity.shulker.teleport", _, 1., 1.)
                        ))
                        .count(),
                    usize::from(!silent && tick == 100)
                );
                assert!(!out.iter().any(|e| matches!(e, MobEvent::DropItem { .. })));
            }
        }
    }
    #[test]
    fn pull_filters_guests_and_is_consumed_once() {
        let mut m = spawn(0);
        m.guardian.as_mut().unwrap().pull = true;
        let p = super::super::world::test_player(Vec3::new(0., 0., 2.));
        let far = super::super::world::test_player(Vec3::new(0., 0., 8.));
        let guests = [(1, p.clone()), (2, p.clone()), (3, far)];
        let (mut out, mut remote) = (vec![], vec![]);
        let mut saved = reload(&m);
        for mob in [&mut saved, &mut m] {
            for _ in 0..2 {
                route(
                    mob,
                    Some(&p),
                    &guests,
                    |id, _, _| id == Some(2),
                    &mut out,
                    &mut remote,
                );
            }
        }
        assert_eq!((out.len(), remote.len(), remote[0].0), (1, 1, 1));
        for event in [&out[0], &remote[0].1] {
            assert!(matches!(event, MobEvent::Push { velocity, .. } if velocity[2] < 0.));
        }
    }
    #[test]
    fn host_strikes_survive_reload_and_route_once() {
        let mut m = spawn(0);
        let t = Target {
            id: 1,
            delta: [0., 0., 1.],
            grounded: true,
        };
        let s = m.guardian.as_mut().unwrap();
        s.advance(&[t]);
        let mut loaded = reload(&m);
        for _ in 0..40 {
            let a = m.guardian.as_mut().unwrap().advance(&[t]);
            assert_eq!(a, loaded.guardian.as_mut().unwrap().advance(&[t]));
            if matches!(a, Some(Event::Strike(_))) {
                break;
            }
        }
        let p = super::super::world::test_player(Vec3::new(0., 0., 1.));
        let guests = [(1, p.clone()), (2, p.clone())];
        let (mut out, mut remote) = (vec![], vec![]);
        for _ in 0..2 {
            route(
                &mut loaded,
                Some(&p),
                &guests,
                |id, _, _| id == Some(2),
                &mut out,
                &mut remote,
            );
        }
        assert_eq!((out.len(), remote.len(), remote[0].0), (1, 1, 1));
    }
}

/// Translate the authoritative phase into a short warning shared by local and LAN HUDs.
const GUARDIAN_LABELS: &[&str] = &[
    "Armor break",
    "Burst",
    "Uppercut",
    "Rage uppercut",
    "Strike",
    "Heavy strike",
    "Stomp",
    "Unarmored",
];
fn label_id(m: &Mob) -> i32 {
    if let Some(raw) = m.remote_boss_pose {
        return raw >> 12;
    }
    if let Some(s) = &m.encounter {
        return s.label_id();
    }
    let Some(s) = &m.guardian else { return 0 };
    let f = s.fight.frame();
    match f.clip {
        Clip::Destruction => 1,
        Clip::Burst => 2,
        Clip::Uppercut => 3,
        Clip::RageUppercut => 4,
        Clip::Right | Clip::Left => 5,
        Clip::StrongLeft | Clip::StrongRight => 6,
        Clip::Stomp | Clip::RageStomp => 7,
        _ if f.helmetless => 8,
        _ => 0,
    }
}
fn wire_label(m: &Mob, id: i32) -> Option<&'static str> {
    if id <= 0 {
        return None;
    }
    let profile = REGISTRY.iter().find(|p| p.id == m.kind.id.as_str())?;
    if profile.id == REGISTRY[0].id {
        return GUARDIAN_LABELS.get((id - 1) as usize).copied();
    }
    encounter::wire_label(id, profile.kind)
}
// A single metadata update keeps the action name and the animation atomic.
// Never transmit arbitrary text or replicate the AI on the guest.
pub fn boss_metadata(m: &Mob) -> i32 {
    (label_id(m) << 12) | pose_code(m)
}
pub fn receive_metadata(m: &mut Mob, raw: i32) {
    if raw >= 0 && (raw & 4095) <= 3003 && (raw < 4096 || wire_label(m, raw >> 12).is_some()) {
        m.remote_boss_pose = Some(raw);
    }
}
pub fn title(m: &Mob) -> String {
    let name = m
        .kind
        .id
        .trim_start_matches("cataclysm:")
        .split('_')
        .map(|word| {
            let mut c = word.chars();
            match c.next() {
                Some(first) => format!("{}{}", first.to_ascii_uppercase(), c.as_str()),
                None => String::new(),
            }
        })
        .collect::<Vec<_>>()
        .join(" ");
    match wire_label(m, label_id(m)) {
        Some(label) => format!("{name} · {label}"),
        None => name,
    }
}

#[cfg(test)]
#[test]
fn preview_titles_follow_phase() {
    let mut m = tests::spawn(0);
    assert_eq!(title(&m), "Ender Guardian");
    m.health = 150.;
    let s = m.guardian.as_mut().unwrap();
    s.fight.sync_health(m.health);
    s.advance(&[]);
    assert_eq!(title(&m), "Ender Guardian · Armor break");
    assert_eq!(title(&tests::spawn(1)), "Netherite Monstrosity");
}

#[test]
fn all_seven_save_mid_attack_and_route_one_hit_per_player() {
    for (i, p) in REGISTRY.iter().enumerate().skip(1) {
        let mut m = tests::spawn(i);
        assert!(!m.ai.goals.has("MeleeAttack"));
        let b = boss::Boss::spawn(p.id).unwrap();
        let t = [0., 0., 2.];
        m.encounter.as_mut().unwrap().tick(&b, Some(t));
        let mut m = tests::reload(&m);
        for _ in 0..100 {
            let s = m.encounter.as_mut().unwrap();
            s.tick(&b, Some(t));
            if s.pending.is_some() {
                break;
            }
        }
        let v = super::world::test_player(Vec3::new(0., 0., 2.));
        let mut spectator = v.clone();
        spectator.spectator = true;
        let guests = [(1, v.clone()), (2, v.clone()), (3, spectator)];
        let (mut here, mut there) = (vec![], vec![]);
        for _ in 0..2 {
            route(
                &mut m,
                Some(&v),
                &guests,
                |i, _, _| i == Some(2),
                &mut here,
                &mut there,
            );
        }
        assert_eq!(
            here.iter()
                .filter(|e| matches!(e, MobEvent::AttackPlayer(..)))
                .count(),
            1,
            "{}",
            p.id
        );
        assert_eq!(
            there
                .iter()
                .filter(|(_, e)| matches!(e, MobEvent::AttackPlayer(..)))
                .count(),
            1
        );
        assert!(there.iter().all(|(i, _)| *i == 1));
    }
}
/// Clients only receive a clip and normalized progress, never the host's AI state.
pub fn pose_code(m: &Mob) -> i32 {
    if let Some(code) = m.remote_boss_pose {
        return code & 4095;
    }
    if let Some(s) = &m.encounter {
        return s.pose();
    }
    let Some(s) = &m.guardian else { return 0 };
    let f = s.fight.frame();
    let contact = match f.clip {
        Clip::Right => 22,
        Clip::Left => 19,
        Clip::StrongRight => 29,
        Clip::StrongLeft => 34,
        Clip::Burst => 27,
        Clip::Uppercut | Clip::RageUppercut => {
            let (start, end, hit, offset) = match (f.clip, f.age) {
                (_, 0..=40) => (0, 40, 27, 0),
                (Clip::RageUppercut, 70..) => (69, 120, 84, 0),
                (Clip::RageUppercut, _) => (40, 69, 54, 2002),
                _ => (40, 100, 54, 2002),
            };
            return offset + encode(f.age - start, end - start, hit - start);
        }
        Clip::Stomp => return cast_code(f.age, f.clip.duration(), &[32]),
        Clip::RageStomp => return cast_code(f.age, f.clip.duration(), &[32, 53, 62]),
        // The armor break shockwave lands on tick 39 of 75.
        Clip::Destruction => return 1001 + encode(f.age, f.clip.duration(), 39),
        _ => return 0,
    };
    encode(f.age, f.clip.duration(), contact)
}
// Split recovery and wind-up at the midpoint between consecutive releases.
fn cast_code(age: u16, duration: u16, hits: &[u16]) -> i32 {
    let code = repeated_contact(age, duration, hits);
    if code == 0 { 0 } else { 2002 + code }
}
fn repeated_contact(age: u16, duration: u16, hits: &[u16]) -> i32 {
    let mut start = 0;
    for (i, &hit) in hits.iter().enumerate() {
        let end = hits.get(i + 1).map_or(duration, |next| (hit + next) / 2);
        if age <= end {
            return encode(age - start, end - start, hit - start);
        }
        start = end;
    }
    0
}
fn encode(age: u16, duration: u16, contact: u16) -> i32 {
    let n = i32::from(age);
    let t = i32::from(contact);
    let end = i32::from(duration);
    if t == 0 {
        1002 + n * 1000 / end
    } else if n <= t {
        1 + n * 500 / t
    } else {
        501 + (n - t) * 500 / (end - t)
    }
}
pub fn clip(code: i32) -> Option<(&'static str, f32)> {
    match code {
        1..=1001 => Some(("attack", (code - 1) as f32 / 1000.)),
        2003..=3003 => Some(("cast", (code - 2003) as f32 / 1000.)),
        1002..=2002 => Some(("phase", (code - 1002) as f32 / 1000.)),
        _ => None,
    }
}
#[cfg(test)]
#[test]
fn attack_contact_and_late_frame() {
    for (age, expect) in [(0, 0.), (13, 0.5), (24, 1.)] {
        assert_eq!(clip(encode(age, 24, 13)), Some(("attack", expect)));
    }
    assert_eq!(clip(encode(10, 20, 0)), Some(("phase", 0.5)));
    assert_eq!(clip(2003), Some(("cast", 0.)));
    assert_eq!(clip(3003), Some(("cast", 1.)));
    for age in [32, 53, 62] {
        assert_eq!(clip(cast_code(age, 83, &[32, 53, 62])), Some(("cast", 0.5)));
    }
    for code in [-1, 0, 3004, i32::MAX] {
        assert_eq!(clip(code), None);
    }
}

#[test]
fn absorption_respects_floor_bounds_and_world_rule() {
    let o = Vec3::new(-0.2, 2.7, 5.);
    let mut cells = vec![];
    absorb_lava(o, (4, 1), false, |_| panic!(), |_| panic!());
    absorb_lava(
        o,
        (4, 1),
        true,
        |p| p[0] == -5 && p[2] == 9,
        |p| cells.push(p),
    );
    assert_eq!(cells, [[-5, 2, 9], [-5, 3, 9]]);
    let mut scanned = 0;
    absorb_lava(
        o,
        (16, 4),
        true,
        |_| {
            scanned += 1;
            false
        },
        |_| panic!(),
    );
    assert_eq!(scanned, 5445);
    assert_eq!(recharge(0., 600.), 0.);
    assert_eq!(recharge(590., 600.), 600.);
    assert_eq!((0..3).fold(200., |hp, _| recharge(hp, 600.)), 245.);
}

#[test]
fn uppercut_routes_owner_launch_stun_and_shield_once() {
    let mut m = tests::spawn(0);
    let t = Target {
        id: 1,
        delta: [0., 0., 3.],
        grounded: true,
    };
    let state = m.guardian.as_mut().unwrap();
    let mut upper = Fight::spawn();
    for tick in 1..=60 {
        if let Some(Event::Strike(area)) = upper
            .step(tick, &[t], |n| if n == 100 { 99 } else { 0 })
            .unwrap()
        {
            if area.stun_ticks == 60 {
                state.strike = Some(area);
                break;
            }
        }
    }
    assert!(state.strike.is_some());
    let p = super::world::test_player(Vec3::new(0., 0., 3.));
    let guests = [(3, p.clone()), (4, p.clone())];
    let (mut here, mut there) = (vec![], vec![]);
    for _ in 0..2 {
        route(
            &mut m,
            Some(&p),
            &guests,
            |id, _, _| id == Some(4),
            &mut here,
            &mut there,
        );
    }
    assert_eq!((here.len(), there.len(), there[0].0), (1, 1, 3));
    for event in [&here[0], &there[0].1] {
        assert!(matches!(
            event,
            MobEvent::HerpsGuardianHit {
                owner: 7,
                target: Who::Player,
                shield: 150,
                stun: 60,
                lift: 0.5,
                ..
            }
        ));
    }
}

#[cfg(test)]
#[test]
fn armor_break_tracks_shockwave_through_reload_and_guest_reset() {
    let mut m = tests::spawn(0);
    let mut guest = tests::spawn(0);
    m.health = 150.;
    let s = m.guardian.as_mut().unwrap();
    s.fight.sync_health(m.health);
    s.advance(&[]);
    let mut hits = 0;
    for age in 0..75 {
        if age == 38 {
            m = tests::reload(&m);
        }
        let raw = boss_metadata(&m);
        receive_metadata(&mut guest, raw);
        assert_eq!(title(&guest), "Ender Guardian · Armor break");
        assert_eq!(pose_code(&guest), pose_code(&m));
        let (action, t) = clip(pose_code(&guest)).unwrap();
        assert_eq!(action, "phase");
        assert_eq!(t == 0.5, age == 39);
        if m.guardian.as_ref().unwrap().strike.is_some() {
            hits += 1;
            assert_eq!(age, 39);
        }
        m.guardian.as_mut().unwrap().advance(&[]);
    }
    assert_eq!(hits, 1);
    receive_metadata(&mut guest, boss_metadata(&m));
    assert_eq!(title(&guest), "Ender Guardian · Unarmored");
    assert_eq!(pose_code(&guest), 0);
    receive_metadata(&mut guest, 0);
    assert_eq!(title(&guest), "Ender Guardian");
}

#[cfg(test)]
#[test]
fn late_guest_gets_current_action_and_corrupt_frames_are_ignored() {
    for (i, p) in REGISTRY.iter().enumerate().skip(1) {
        let mut host = tests::spawn(i);
        let mut guest = tests::spawn(i);
        let b = boss::Boss::spawn(p.id).unwrap();
        for _ in 0..15 {
            host.encounter
                .as_mut()
                .unwrap()
                .tick(&b, Some([0., 0., 2.]));
        }
        let raw = boss_metadata(&host);
        assert!(raw >= 4096);
        receive_metadata(&mut guest, raw);
        for bad in [-1, 3004, 4095, i32::MAX, 999 << 12] {
            receive_metadata(&mut guest, bad);
        }
        assert_eq!(title(&guest), title(&host));
        assert_eq!(pose_code(&guest), pose_code(&host));
        assert_eq!(boss_metadata(&guest), raw);
        receive_metadata(&mut guest, 0);
        assert_eq!(pose_code(&guest), 0);
        assert!(!title(&guest).contains('·'));
    }
}

#[cfg(test)]
pub(crate) fn network_pair(i: usize) -> (Mob, Mob) {
    let mut m = tests::spawn(i);
    if i == 0 {
        m.health = 150.;
        let s = m.guardian.as_mut().unwrap();
        s.fight.sync_health(m.health);
        for _ in 0..40 {
            s.advance(&[]);
        }
    } else {
        let b = boss::Boss::spawn(REGISTRY[i].id).unwrap();
        for _ in 0..15 {
            m.encounter.as_mut().unwrap().tick(&b, Some([0., 0., 2.]));
        }
    }
    (m, tests::spawn(i))
}
