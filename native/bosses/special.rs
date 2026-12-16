//! Host-owned delayed strikes. Only committed paths persist. Impacts are consumed once.
use super::{boss::Kind, *};
use Kind::*;
pub const BOLT_DAMAGE: f32 = 6.;
pub const BOLT_TICKS: i32 = 100;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Path {
    start: [f64; 3],
    end: [f64; 3],
    age: u16,
    duration: u16,
}
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Arena {
    kind: Kind,
    #[serde(default)]
    damage_bucket: f32,
    #[serde(default)]
    heal_delay: u16,
    #[serde(default)]
    runes: Vec<([f64; 3], i16)>,
    paths: Vec<Path>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    volley: Option<Volley>,
    #[serde(skip)]
    bolts: Vec<(Victim, [f64; 3])>,
    #[serde(skip)]
    hits: Vec<[f64; 3]>,
}
// Ephemeral identities only. A connection number never enters the world save.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
enum Victim {
    Mob(u32),
    Host,
    Guest(u32),
}

// The nine lanes share a release clock, direction and fixed anchor.
// Cleared bits prevent blocked or spent lanes returning after a restart.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Volley {
    #[serde(default)]
    heights: [f64; 9],
    origin: [f64; 3],
    anchor: [f64; 3],
    dir: [i8; 2],
    age: u8,
    active: u16,
}
impl Volley {
    fn valid(&self) -> bool {
        self.age < 59
            && self.heights.iter().all(|y| (-2.0..2.0).contains(y))
            && self.active > 0
            && self.active < 512
            && matches!(self.dir, [1 | -1, 0] | [0, 1 | -1])
            && self
                .origin
                .iter()
                .chain(&self.anchor)
                .all(|x| x.is_finite() && x.abs() <= 32_000_000.)
            && distance(self.origin, self.anchor) < 70.
    }
    fn at(&self, lane: u8, age: u8) -> [f64; 3] {
        let [x, z] = self.dir.map(f64::from);
        let side = f64::from(lane) - 4.;
        let line = [
            self.anchor[0] + side * z,
            self.anchor[1],
            self.anchor[2] + side * x,
        ];
        if age < 30 {
            return std::array::from_fn(|i| {
                let start = self.origin[i]
                    + if i == 1 {
                        self.heights[lane as usize]
                    } else {
                        0.
                    };
                start + (line[i] - start) * f64::from(age) / 29.
            });
        }
        let t = f64::from(age - 29);
        let travel = 0.05 * t * (t + 1.);
        [line[0] + travel * x, line[1], line[2] + travel * z]
    }
}
fn point(p: [f64; 3]) -> Vec3 {
    Vec3::new(p[0], p[1], p[2])
}
fn distance(a: [f64; 3], b: [f64; 3]) -> f64 {
    (a[0] - b[0]).hypot(a[2] - b[2]).hypot(a[1] - b[1])
}
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct Defaults {
    damage_cap: f32,
    dps_cap: f32,
    range_cap: f64,
    nature_heal: f32,
    heal_cooldown: u16,
    death_ticks: i32,
    #[serde(flatten)]
    pub(super) values: HashMap<String, f64>,
}
pub(super) fn settings(kind: Kind) -> &'static Defaults {
    static VALUES: std::sync::OnceLock<HashMap<String, Defaults>> = std::sync::OnceLock::new();
    let key = REGISTRY
        .iter()
        .find(|p| p.kind == kind)
        .unwrap()
        .id
        .trim_start_matches("cataclysm:");
    &VALUES.get_or_init(|| serde_json::from_str(include_str!("defaults.json")).unwrap())[key]
}
pub(super) fn number(kind: Kind, key: &str) -> f32 {
    settings(kind).values[key] as f32
}
impl Arena {
    pub fn death_ticks(&self) -> i32 {
        settings(self.kind).death_ticks
    }
    pub(super) fn healing(&mut self, age: u32, engaged: bool) -> f32 {
        self.heal_delay = self.heal_delay.saturating_sub(1);
        if age % 20 != 0 {
            return 0.;
        }
        let passive = if self.heal_delay == 0 && !engaged {
            settings(self.kind).nature_heal
        } else {
            0.
        };
        passive
            + if self.kind == Harbinger {
                number(Harbinger, "AutoHeal")
            } else {
                0.
            }
    }
    pub fn new(kind: Kind) -> Self {
        Self {
            kind,
            damage_bucket: 0.,
            heal_delay: 0,
            paths: vec![],
            volley: None,
            bolts: vec![],
            runes: vec![],
            hits: vec![],
        }
    }
    pub fn save(&self) -> String {
        serde_json::to_string(self).unwrap()
    }
    pub fn restore(raw: &str, kind: Kind) -> Option<Box<Self>> {
        if raw.len() > 32768 {
            return None;
        }
        let a: Self = serde_json::from_str(raw).ok()?;
        if a.kind != kind
            || a.volley
                .as_ref()
                .is_some_and(|v| kind != Guardian || !v.valid())
            || a.heal_delay > settings(kind).heal_cooldown
            || !(0.0..=a.limits().0).contains(&a.damage_bucket)
            || (kind != Guardian && !a.runes.is_empty())
            || (kind == Guardian && !a.paths.is_empty())
            || a.runes.len() > 288
            || a.runes.iter().any(|(p, n)| {
                !(-29..=8).contains(n) || p.iter().any(|v| !v.is_finite() || v.abs() > 32_000_000.)
            })
            || a.paths.len() > 24
            || a.paths.iter().any(|p| {
                p.duration > 100
                    || p.age >= p.duration
                    || distance(p.start, p.end) > 55.
                    || p.start
                        .iter()
                        .chain(&p.end)
                        .any(|v| !v.is_finite() || v.abs() > 32_000_000.)
            })
        {
            return None;
        }
        Some(Box::new(a))
    }
    // CMCommonConfig defaults for per-hit cap, recovery per second and full range.
    fn limits(&self) -> (f32, f32, f64) {
        let d = settings(self.kind);
        (d.damage_cap, d.dps_cap, d.range_cap)
    }
    pub(in crate::mobs) fn allowed(
        &self,
        amount: f32,
        at: Vec3,
        from: Option<[f64; 3]>,
    ) -> Option<f32> {
        if !amount.is_finite() || amount <= 0. {
            return None;
        }
        let (cap, _, range) = self.limits();
        let mut hit = amount.min(cap);
        if let Some(p) = from {
            let d = distance([at.x, at.y, at.z], p);
            if !d.is_finite() || d >= 1.5 * range {
                return None;
            }
            if d > range {
                hit *= ((1.5 * range - d) / (0.5 * range)) as f32;
            }
        }
        Some(if self.damage_bucket >= cap {
            0.1
        } else {
            hit.min(cap - self.damage_bucket)
        })
    }
    pub(in crate::mobs) fn record(&mut self, hit: f32) {
        self.heal_delay = settings(self.kind).heal_cooldown;
        self.damage_bucket = (self.damage_bucket + hit).min(self.limits().0);
    }
    pub(super) fn recover(&mut self) {
        self.damage_bucket = (self.damage_bucket - self.limits().1 / 20.).max(0.);
    }
    fn moving(&self) -> bool {
        matches!(self.kind, Monstrosity | Ignis | Harbinger | Leviathan)
    }
    fn properties(&self) -> (&'static str, f32, f32) {
        match self.kind {
            Guardian => ("portal", 0.8, number(Guardian, "VoidRuneDamage")),
            Monstrosity => ("flame", 2.7, 13.),
            Ignis => ("flame", 1.9, 11.),
            Harbinger => ("smoke", 2., number(Harbinger, "WitherMissiledamage")),
            Leviathan => ("bubble", 2.5, number(Leviathan, "AbyssOrbdamage")),
            Remnant => ("poof", 2.25, 12.),
            Maledictus => ("soul", 1.55, number(Maledictus, "PhantomHalberdDamage")),
            Scylla => (
                "electric_spark",
                1.9,
                number(Scylla, "LightningStormDamage"),
            ),
        }
    }
    // Mark the target at release. Players can step off the path during travel.
    pub(super) fn cast(&mut self, from: Vec3, d: [f32; 3]) {
        let [x, y, z] = d.map(f64::from);
        let r = x.hypot(z);
        if !r.is_finite() || !y.is_finite() || r > 42. || y.abs() > 10. {
            return;
        }
        let (u, v) = if r < 0.01 { (0., 1.) } else { (x / r, z / r) };
        let start = [from.x, from.y + 1.5, from.z];
        let mut add = |forward: f64, side: f64, duration: u16| {
            if self.paths.len() >= 24 {
                return;
            }
            let end = [
                from.x + u * forward + v * side,
                from.y + y + 0.65,
                from.z + v * forward - u * side,
            ];
            self.paths.push(Path {
                start,
                end,
                age: 0,
                duration,
            });
        };
        match self.kind {
            Guardian => return,
            Monstrosity => {
                for side in [-4., 0., 4.] {
                    add(r, side, 14 + (r * 0.6) as u16)
                }
            }
            Ignis => {
                for i in 0..3 {
                    add(r, (i as f64 - 1.) * 2.5, 9 + r as u16 + i * 4)
                }
            }
            Harbinger => add(r, 0., 5 + (r * 0.65) as u16),
            Leviathan => {
                for side in [-3., 0., 3.] {
                    add(r, side, 12 + r as u16)
                }
            }
            Remnant => {
                for i in 0..5 {
                    add(r + (i as f64 - 2.) * 3., 0., 10 + 4 * i)
                }
            }
            Maledictus => {
                add(r, 0., 18);
                for i in 0..6 {
                    let angle = std::f64::consts::TAU * i as f64 / 6.;
                    add(r + 3. * angle.cos(), 3. * angle.sin(), 10);
                }
            }
            Scylla => {
                add(r, 0., 12);
                for i in 0..4 {
                    let angle = std::f64::consts::FRAC_PI_4 * i as f64;
                    for sign in [-1., 1.] {
                        add(
                            r + sign * 4. * angle.cos(),
                            sign * 4. * angle.sin(),
                            16 + i * 4,
                        )
                    }
                }
            }
        }
    }
    pub(super) fn volley(
        &mut self,
        o: Vec3,
        t: Target,
        supported: bool,
        mut draw: impl FnMut() -> f64,
    ) {
        if self.kind != Guardian || self.volley.is_some() {
            return;
        }
        let [x, y, z] = t.delta.map(f64::from);
        let tx = (o.x + x).floor();
        let tz = (o.z + z).floor();
        let dx = tx - o.x.floor();
        let dz = tz - o.z.floor();
        if dx == 0. && dz == 0. {
            return;
        }
        let dir = if dx.abs() > dz.abs() {
            [dx.signum() as i8, 0]
        } else {
            [0, dz.signum() as i8]
        };
        let anchor = [
            tx - 7. * f64::from(dir[0]),
            o.y + y + 0.1 - if t.grounded || supported { 0. } else { 1. },
            tz - 7. * f64::from(dir[1]),
        ];
        let v = Volley {
            heights: std::array::from_fn(|_| 4. * draw() - 2.),
            origin: [o.x, o.y, o.z],
            anchor,
            dir,
            age: 0,
            active: 511,
        };
        if v.valid() {
            self.volley = Some(v)
        }
    }
    pub(super) fn fan(
        &mut self,
        o: Vec3,
        d: [f32; 3],
        mut floor: impl FnMut(i32, i32) -> Option<f64>,
    ) {
        if self.kind != Guardian || !d.iter().all(|n| n.is_finite()) {
            return;
        }
        let yaw = f64::from(d[2]).atan2(f64::from(d[0]));
        for offset in [-0.3, -0.6, -0.9, 0., 0.3, 0.6, 0.9] {
            let (s, c) = (yaw + offset).sin_cos();
            for i in 0..10 {
                if self.runes.len() >= 288 {
                    return;
                }
                let r = 1.25 * f64::from(i + 1);
                let x = o.x + c * r;
                let z = o.z + s * r;
                if let Some(y) = floor(x.floor() as i32, z.floor() as i32) {
                    self.runes.push(([x, y + 0.1, z], (i * 3 / 4) as i16));
                }
            }
        }
    }
    // StrikeRune has eight steps on each of 8, 10 or 12 spokes. Each
    // stamped rune retains its own floor height and signed warm-up clock.
    pub(super) fn stomp(
        &mut self,
        origin: Vec3,
        variant: u32,
        mut floor: impl FnMut(i32, i32) -> Option<f64>,
    ) {
        if self.kind != Guardian || variant >= 3 {
            return;
        }
        let spokes = 8 + 2 * variant;
        for ray in 0..spokes {
            let angle = std::f64::consts::TAU * f64::from(ray) / f64::from(spokes);
            for step in 1..=8 {
                if self.runes.len() >= 288 {
                    return;
                }
                let radius = 1.15 * 1.25 * f64::from(step);
                let x = origin.x + angle.cos() * radius;
                let z = origin.z + angle.sin() * radius;
                if let Some(y) = floor(x.floor() as i32, z.floor() as i32) {
                    self.runes
                        .push(([x, y + 0.1, z], ((2 + variant) * step / 4) as i16));
                }
            }
        }
    }
    #[cfg(test)]
    fn advance(&mut self, clear: impl FnMut(Vec3, Vec3) -> bool, out: &mut Vec<MobEvent>) {
        self.step(clear, |_, _| None, out)
    }
    fn step(
        &mut self,
        mut clear: impl FnMut(Vec3, Vec3) -> bool,
        mut intercept: impl FnMut(Vec3, Vec3) -> Option<(Victim, Vec3)>,
        out: &mut Vec<MobEvent>,
    ) {
        self.hits.clear();
        self.bolts.clear();
        if let Some(v) = self.volley.as_mut() {
            v.age += 1;
            for lane in 0..9 {
                let bit = 1u16 << lane;
                if v.active & bit == 0 {
                    continue;
                }
                let mut at = v.at(lane, v.age);
                if v.age >= 30 {
                    let start = point(v.at(lane, v.age - 1));
                    let hit = intercept(start, point(at));
                    if let Some((_, h)) = hit {
                        at = [h.x, h.y, h.z]
                    }
                    if !clear(start, point(at)) {
                        v.active &= !bit;
                        continue;
                    }
                    if let Some((victim, _)) = hit {
                        // One contact per victim per tick, even for wide entities.
                        if !self.bolts.iter().any(|(id, _)| *id == victim) {
                            self.bolts.push((victim, at));
                        }
                        v.active &= !bit;
                    }
                }
                if v.age >= 30 || v.age % 3 == 1 {
                    out.push(MobEvent::LevelParticles {
                        kind: "portal",
                        at,
                        spread: [0.13; 3],
                        speed: 0.02,
                        count: 3,
                    });
                }
            }
            if v.age == 59 || v.active == 0 {
                self.volley = None;
            }
        }
        self.runes.retain_mut(|(at, delay)| {
            *delay -= 1;
            if *delay <= -30 {
                return false;
            }
            if *delay == 0 || *delay == -1 || *delay == -10 {
                out.push(MobEvent::LevelParticles {
                    kind: "portal",
                    at: *at,
                    spread: [0.2, if *delay == -10 { 0.95 } else { 0.1 }, 0.2],
                    speed: 0.04,
                    count: 4,
                });
            }
            if *delay < -10 {
                self.hits.push(*at)
            }
            true
        });
        // Runes and bolts have already advanced. Idle bosses need no path
        // processing or config lookup, including the final impact tick.
        if self.paths.is_empty() {
            return;
        }
        let moving = self.moving();
        let (particle, _, _) = self.properties();
        let lava = self.kind == Monstrosity;
        self.paths.retain_mut(|p| {
            let pos = |age: u16| {
                if !moving {
                    return p.end;
                }
                let t = f64::from(age) / f64::from(p.duration);
                let mut a = std::array::from_fn(|i| p.start[i] + (p.end[i] - p.start[i]) * t);
                if lava {
                    a[1] += 16. * t * (1. - t)
                }
                a
            };
            let prev = pos(p.age);
            p.age += 1;
            let mut at = pos(p.age);
            let mut contact = p.age == p.duration;
            if moving && let Some((_, hit)) = intercept(point(prev), point(at)) {
                at = [hit.x, hit.y, hit.z];
                contact = true;
            }
            if moving && !clear(point(prev), point(at)) {
                return false;
            }
            if !moving && (p.age == 1 || contact) && !clear(point(p.start), point(at)) {
                return false;
            }
            if moving || contact || p.age % 3 == 1 {
                out.push(MobEvent::LevelParticles {
                    kind: particle,
                    at,
                    spread: if contact {
                        [0.9, 0.6, 0.9]
                    } else {
                        [0.22, 0.28, 0.22]
                    },
                    speed: 0.04,
                    count: if contact { 20 } else { 4 },
                });
            }
            if contact {
                self.hits.push(at)
            }
            !contact
        });
    }
    fn damage(&self, pos: Vec3, mut visible: impl FnMut(Vec3) -> bool) -> Option<(f32, [f64; 3])> {
        let (_, radius, power) = self.properties();
        self.hits
            .iter()
            .copied()
            .find(|&at| {
                let [x, y, z] = delta(point(at), pos);
                let inside = if self.kind == Guardian {
                    x.abs() <= radius && z.abs() <= radius && (-1.9..=1.85).contains(&y)
                } else {
                    y.abs() <= 2.5 && x.abs() <= radius && z.abs() <= radius && x.hypot(z) <= radius
                };
                inside && visible(point(at))
            })
            .map(|at| (power, at))
    }
}

fn nearest(
    start: Vec3,
    end: Vec3,
    boxes: impl Iterator<Item = (Victim, Aabb)>,
) -> Option<(Victim, Vec3)> {
    let d = |v: Vec3| (v.x - start.x).powi(2) + (v.y - start.y).powi(2) + (v.z - start.z).powi(2);
    boxes
        .filter_map(|(id, bounds)| {
            let b = bounds.inflate(Vec3::new(0.15, 0.15, 0.15));
            if b.contains(start) {
                Some(start)
            } else {
                b.clip(start, end)
            }
            .map(|p| (id, p))
        })
        .min_by(|a, b| d(a.1).total_cmp(&d(b.1)).then_with(|| a.0.cmp(&b.0)))
}
pub(super) fn update(
    m: &mut Mob,
    w: &MobWorld,
    guests: &[(u32, super::super::PlayerView)],
    blocked: &mut impl FnMut(Option<u32>, &super::super::PlayerView, Vec3) -> bool,
    out: &mut Vec<MobEvent>,
) {
    let Some(a) = m.boss_arena.as_mut() else {
        return;
    };
    let hostile = |v: &&super::super::Seen| {
        v.alive
            && v.id != m.id
            && v.species != Species::HerpsBoss
            && !matches!((w.teams.of(Who::Mob(m.id)),w.teams.of(Who::Mob(v.id))),(Some(x),Some(y)) if x.name==y.name)
    };
    a.step(
        |x, y| w.line_of_sight(x, y),
        |start, end| {
            let bounds = Aabb::new(start, start)
                .union_bounds(Aabb::new(end, end))
                .inflate(Vec3::new(0.2, 0.2, 0.2));
            let mobs = w
                .others_near(bounds)
                .filter(hostile)
                .map(|v| (Victim::Mob(v.id), v.bounds));
            let players = w
                .player
                .iter()
                .map(|p| (None, p))
                .chain(guests.iter().map(|(i, p)| (Some(*i), p)))
                .filter(|(id, p)| {
                    p.alive
                        && !p.creative
                        && !p.spectator
                        && !p.allies.contains(&m.id)
                        && bounds.intersects(p.bounds)
                        && !blocked(*id, p, start)
                })
                .map(|(id, p)| (id.map_or(Victim::Host, Victim::Guest), p.bounds));
            nearest(start, end, mobs.chain(players))
        },
        out,
    );
    let Some(region) = a
        .hits
        .iter()
        .map(|&p| Aabb::new(point(p), point(p)))
        .reduce(Aabb::union_bounds)
    else {
        return;
    };
    let bounds = region.inflate(Vec3::new(3., 3., 3.));
    for v in w.others_near(bounds).filter(hostile) {
        if let Some((amount, at)) = a.damage(v.position, |from| {
            w.line_of_sight(from, Vec3::new(v.position.x, v.eye_y, v.position.z))
        }) {
            out.push(MobEvent::AttackMob {
                target: v.id,
                amount,
                source: super::super::Damage::mob(m.id, at),
            });
        }
    }
}
pub(super) fn players(
    m: &mut Mob,
    local: Option<&super::super::PlayerView>,
    guests: &[(u32, super::super::PlayerView)],
    blocked: &mut impl FnMut(Option<u32>, &super::super::PlayerView, Vec3) -> bool,
    out: &mut Vec<MobEvent>,
    remote: &mut Vec<(u32, MobEvent)>,
) {
    let alive = m.alive();
    let Some(a) = m.boss_arena.as_mut() else {
        return;
    };
    if !alive {
        a.bolts.clear();
        a.hits.clear();
        return;
    }
    // Only this tick's collision snapshot supplies recipients. Never rescan
    // by proximity or interpret a missing guest as the local player.
    for (victim, from) in a.bolts.drain(..) {
        let target = match victim {
            Victim::Mob(id) => Who::Mob(id),
            _ => Who::Player,
        };
        let event = MobEvent::HerpsGuardianBolt {
            target,
            owner: m.id,
            from,
        };
        match victim {
            Victim::Guest(id) => remote.push((id, event)),
            _ => out.push(event),
        }
    }
    if a.hits.is_empty() {
        return;
    }
    for (id, p) in local
        .into_iter()
        .map(|p| (None, p))
        .chain(guests.iter().map(|(i, p)| (Some(*i), p)))
    {
        if !p.alive || p.creative || p.spectator || p.allies.contains(&m.id) {
            continue;
        }
        if let Some((amount, at)) = a.damage(p.position, |from| !blocked(id, p, from)) {
            let event = MobEvent::AttackPlayer(amount, at);
            if let Some(i) = id {
                remote.push((i, event))
            } else {
                out.push(event)
            }
        }
    }
    a.hits.clear();
}

#[cfg(test)]
mod checks {
    use super::super::tests::{reload, spawn};
    use super::*;
    #[test]
    fn every_pattern_survives_midflight_save_and_respects_cover_and_guests() {
        for (i, b) in REGISTRY.iter().enumerate() {
            let mut m = spawn(i);
            let a = m.boss_arena.as_mut().unwrap();
            if i == 0 {
                a.stomp(Vec3::ZERO, 0, |_, _| Some(0.));
            } else {
                a.cast(Vec3::ZERO, [0., 0., 10.]);
            }
            let total = a.paths.len();
            assert_eq!(total, [0, 3, 3, 1, 3, 5, 7, 9][i]);
            let mut blocked = a.clone();
            blocked.advance(|_, _| false, &mut vec![]);
            assert!(blocked.paths.is_empty() && blocked.hits.is_empty());
            for _ in 0..4 {
                a.advance(|_, _| true, &mut vec![]);
                assert!(a.hits.is_empty());
            }
            let mut loaded = reload(&m);
            let player = super::super::super::world::test_player(Vec3::new(0., 0., 10.));
            let dodge = super::super::super::world::test_player(Vec3::new(12., 0., 10.));
            let mut observer = player.clone();
            observer.spectator = true;
            let guests = [
                (1, player.clone()),
                (2, player.clone()),
                (3, observer),
                (4, dodge),
            ];
            let mut count = 0;
            let (mut here, mut there) = (vec![], vec![]);
            for _ in 0..80 {
                let original = m.boss_arena.as_mut().unwrap();
                original.advance(|_, _| true, &mut vec![]);
                let restored = loaded.boss_arena.as_mut().unwrap();
                restored.advance(|_, _| true, &mut vec![]);
                assert_eq!(original.hits.len(), restored.hits.len());
                count += restored.hits.len();
                assert!(restored.damage(player.position, |_| false).is_none());
                if !restored.hits.is_empty() {
                    assert!(
                        Arena::restore(&restored.save(), b.kind)
                            .unwrap()
                            .hits
                            .is_empty()
                    );
                }
                for _ in 0..2 {
                    route(
                        &mut loaded,
                        Some(&player),
                        &guests,
                        |id, _, _| id == Some(2),
                        &mut here,
                        &mut there,
                    );
                }
            }
            assert_eq!(count, if i == 0 { 64 * 19 } else { total }, "{}", b.id);
            assert_eq!(here.len(), if i == 0 { 19 } else { 1 }, "{}", b.id);
            assert_eq!(there.len(), here.len(), "{}", b.id);
            assert!(there.iter().all(|(id, _)| *id == 1));
            assert_eq!(there[0].0, 1);
        }
    }
    #[test]
    fn moving_cast_stops_at_first_intersection_and_cannot_cross_cover() {
        let target = |z| super::super::super::world::test_player(Vec3::new(0., 0., z)).bounds;
        let boxes = [(Victim::Host, target(12.)), (Victim::Guest(2), target(4.))];
        let p = nearest(
            Vec3::new(0., 1., 0.),
            Vec3::new(0., 1., 16.),
            boxes.into_iter(),
        )
        .unwrap();
        assert_eq!(p.0, Victim::Guest(2));
        assert!((p.1.z - 3.55).abs() < 0.001);
        for cover in [false, true] {
            let mut a = Arena::new(Harbinger);
            a.cast(Vec3::ZERO, [0., 0., 16.]);
            let mut contacts = vec![];
            for _ in 0..25 {
                a.step(
                    |_, to| !cover || to.z < 3.,
                    |start, end| nearest(start, end, boxes.into_iter()),
                    &mut vec![],
                );
                contacts.extend_from_slice(&a.hits);
            }
            assert_eq!(contacts.len(), usize::from(!cover));
            if !cover {
                assert!((contacts[0][2] - 3.55).abs() < 0.001);
            }
        }
    }
    #[test]
    fn damage_cap_falloff_and_recovery_for_all_eight() {
        for (i, b) in REGISTRY.iter().enumerate() {
            let mut m = spawn(i);
            m.fluids.eye_in_water = true;
            let a = m.boss_arena.as_ref().unwrap();
            let (cap, rate, range) = a.limits();
            assert_eq!(
                a.allowed(100., Vec3::ZERO, Some([range, 0., 0.])),
                Some(cap)
            );
            assert_eq!(
                a.allowed(100., Vec3::ZERO, Some([1.25 * range, 0., 0.])),
                Some(cap / 2.)
            );
            assert_eq!(
                a.allowed(10., Vec3::ZERO, Some([1.5 * range, 0., 0.])),
                None
            );
            assert!(!m.damage(
                100.,
                super::super::super::Damage::player([range * 2., 0., 0.])
            ));
            assert!(m.damage(100., super::super::super::Damage::of(DamageKind::Generic)));
            assert_eq!(m.health, b.hp - cap);
            let mut m = reload(&m);
            assert_eq!((m.invulnerable, m.last_hurt), (20, cap));
            let a = m.boss_arena.as_mut().unwrap();
            assert_eq!(a.allowed(100., Vec3::ZERO, None), Some(0.1));
            for _ in 0..9 {
                a.recover();
            }
            let remaining = a.damage_bucket;
            assert!((remaining - (cap - rate * 9. / 20.)).abs() < 0.001);
            m.invulnerable -= 9;
            assert!(!m.damage(1., super::super::super::Damage::of(DamageKind::Generic)));
            assert_eq!(m.boss_arena.as_ref().unwrap().damage_bucket, remaining);
        }
    }
    #[test]
    fn healing_delay_and_death_duration_survive_reload() {
        for (i, p) in REGISTRY.iter().enumerate() {
            let mut m = spawn(i);
            let a = m.boss_arena.as_mut().unwrap();
            let passive = if p.kind == Harbinger { 2. } else { 0. };
            let wait = if p.kind == Leviathan { 600 } else { 200 };
            a.record(1.);
            for t in 1..wait / 2 {
                assert_eq!(a.healing(t, false), if t % 20 == 0 { passive } else { 0. });
            }
            let mut m = reload(&m);
            let a = m.boss_arena.as_mut().unwrap();
            for t in wait / 2..wait {
                assert_eq!(a.healing(t, false), if t % 20 == 0 { passive } else { 0. });
            }
            assert_eq!(a.healing(wait, false), 25. + passive);
            assert_eq!(a.healing(wait + 20, true), passive);
            let ticks = [196, 60, 124, 144, 210, 70, 60, 160][i];
            assert_eq!(a.death_ticks(), ticks);
            assert_eq!(super::super::super::creaking::death_limit(&m), ticks);
        }
    }
    #[test]
    fn leviathan_needs_submersion_except_for_bypass() {
        let mut m = spawn(4);
        assert!(!accepts(&mut m, DamageKind::PlayerAttack));
        assert!(accepts(&mut m, DamageKind::GenericKill));
        m.fluids.eye_in_water = true;
        assert!(accepts(&mut m, DamageKind::PlayerAttack));
    }
    #[test]
    fn splash_edges_and_cover_are_preserved_across_species() {
        for kind in [Monstrosity, Ignis, Harbinger, Leviathan, Remnant, Maledictus, Scylla] {
            let mut a = Arena::new(kind);
            let r = f64::from(a.properties().1);
            a.hits.push([0.; 3]);
            assert!(a.damage(Vec3::new(r, 2.5, 0.), |_| true).is_some());
            assert!(a.damage(Vec3::new(r, 0., r), |_| panic!()).is_none());
            assert!(a.damage(Vec3::new(0., 2.51, 0.), |_| panic!()).is_none());
            assert!(a.damage(Vec3::ZERO, |_| false).is_none());
            a.advance(|_,_| panic!(), &mut vec![]);
            assert!(a.hits.is_empty());
        }
    }

    #[test]
    fn rune_layouts_and_warmup_windows() {
        for variant in 0..3 {
            let mut a = Arena::new(Guardian);
            a.stomp(Vec3::ZERO, variant, |_, _| None);
            assert!(a.runes.is_empty());
            a.stomp(Vec3::ZERO, variant, |_, _| Some(0.));
            assert_eq!(a.runes.len(), (8 + 2 * variant as usize) * 8);
            let mut strikes = vec![];
            for tick in 1..=40 {
                a.advance(|_, _| true, &mut vec![]);
                if let Some((power, _)) = a.damage(Vec3::new(11.5, 0., 0.), |_| true) {
                    assert_eq!(power, 9.);
                    strikes.push(tick);
                }
            }
            assert_eq!(
                strikes,
                (15 + variant * 2..=33 + variant * 2).collect::<Vec<_>>()
            );
            assert!(a.runes.is_empty());
        }
    }
    #[test]
    fn invalid_path_saves_and_excess_spawns_are_bounded() {
        let mut a = Arena::new(Scylla);
        a.cast(Vec3::ZERO, [f32::NAN, 0., 0.]);
        assert!(a.paths.is_empty());
        for _ in 0..100 {
            a.cast(Vec3::ZERO, [3., 1., 8.]);
        }
        assert_eq!(a.paths.len(), 24);
        assert!(Arena::restore(&a.save(), Scylla).is_some());
        assert!(Arena::restore(&a.save(), Guardian).is_none());
        a.paths[0].duration = 0;
        assert!(Arena::restore(&a.save(), Scylla).is_none());
    }
}

#[cfg(test)]
mod uppercut_tests {
    use super::*;
    #[test]
    fn lane_hits_once_and_reloads() {
        let mut a = Arena::new(Guardian);
        a.volley(
            Vec3::ZERO,
            Target {
                id: 1,
                delta: [0., 0., 10.],
                grounded: true,
            },
            false,
            || 0.5,
        );
        for _ in 0..29 {
            a.step(|_, _| panic!(), |_, _| panic!(), &mut vec![]);
        }
        let mut b = Arena::restore(&a.save(), Guardian).unwrap();
        for v in [&mut a, &mut *b] {
            v.step(
                |p, _| p.x >= 0.,
                |p, q| (p.x.abs() < 0.1).then_some((Victim::Host, q)),
                &mut vec![],
            );
            assert_eq!(v.bolts.len(), 1);
            assert_eq!(v.bolts[0].0, Victim::Host);
            assert!(v.damage(Vec3::new(0., 0., 3.), |_| true).is_none());
            assert_eq!(v.volley.as_ref().unwrap().active.count_ones(), 4);
        }
        let mut c = Arena::restore(&a.save(), Guardian).unwrap();
        for _ in 0..29 {
            c.advance(|_, _| true, &mut vec![]);
            assert!(c.hits.is_empty() && c.bolts.is_empty());
        }
        assert!(c.volley.is_none());
    }
    #[test]
    fn fan_timing_and_floor() {
        let mut a = Arena::new(Guardian);
        a.fan(Vec3::ZERO, [5., 0., 0.], |_, _| Some(1.));
        assert_eq!(a.runes.len(), 70);
        assert_eq!(a.runes[39], ([12.5, 1.1, 0.], 6));
        assert!(Arena::restore(&a.save(), Guardian).is_some());
        a.fan(Vec3::ZERO, [5., 0., 0.], |_, _| None);
        assert_eq!(a.runes.len(), 70);
    }
    #[test]
    fn reject_invalid_lanes() {
        let mut a = Arena::new(Guardian);
        a.volley(
            Vec3::ZERO,
            Target {
                id: 1,
                delta: [10., 0., 0.],
                grounded: true,
            },
            false,
            || 0.5,
        );
        a.volley.as_mut().unwrap().active = 512;
        assert!(Arena::restore(&a.save(), Guardian).is_none());
    }
}

#[cfg(test)]
mod direct_tests {
    use super::super::tests::{reload, spawn};
    use super::*;
    fn ready() -> Arena {
        let mut a = Arena::new(Guardian);
        a.volley(
            Vec3::ZERO,
            Target {
                id: 0,
                delta: [0., 0., 10.],
                grounded: true,
            },
            false,
            || 0.5,
        );
        a.volley.as_mut().unwrap().age = 29;
        a
    }
    #[test]
    fn direct_hits_never_splash_or_replay() {
        let mut m = spawn(0);
        let p = super::super::super::world::test_player(Vec3::new(0., 0., 3.));
        let guests = [(9, p.clone()), (2, p.clone())];
        let mut a = ready();
        a.step(
            |_, _| true,
            |_, end| Some((Victim::Guest(9), end)),
            &mut vec![],
        );
        assert!(a.volley.is_none());
        assert_eq!(a.bolts.len(), 1);
        m.boss_arena = Some(Box::new(a));
        let mut loaded = reload(&m);
        let (mut out, mut remote) = (vec![], vec![]);
        for actor in [&mut loaded, &mut m] {
            players(
                actor,
                Some(&p),
                &guests,
                &mut |_, _, _| false,
                &mut out,
                &mut remote,
            );
        }
        players(
            &mut m,
            Some(&p),
            &guests,
            &mut |_, _, _| false,
            &mut out,
            &mut remote,
        );
        assert!(out.is_empty());
        assert!(matches!(
            remote.as_slice(),
            [(
                9,
                MobEvent::HerpsGuardianBolt {
                    target: Who::Player,
                    owner: 7,
                    ..
                }
            )]
        ));
    }
    #[test]
    fn equal_distance_uses_stable_victim_order() {
        let b = super::super::super::world::test_player(Vec3::ZERO).bounds;
        for order in [[8, 3], [3, 8]] {
            assert_eq!(
                nearest(
                    Vec3::ZERO,
                    Vec3::new(0., 0., 1.),
                    order.into_iter().map(|id| (Victim::Guest(id), b))
                )
                .unwrap()
                .0,
                Victim::Guest(3)
            );
        }
    }
    #[test]
    fn cover_cancels_contacts_and_host_and_mob_are_distinct() {
        let mut a = ready();
        a.step(
            |p, _| p.x >= 0.,
            |p, end| {
                Some((
                    if p.x < 0. {
                        Victim::Guest(7)
                    } else if p.x == 0. {
                        Victim::Host
                    } else {
                        Victim::Mob(8)
                    },
                    end,
                ))
            },
            &mut vec![],
        );
        let mut m = spawn(0);
        m.boss_arena = Some(Box::new(a));
        let (mut out, mut remote) = (vec![], vec![]);
        players(
            &mut m,
            None,
            &[],
            &mut |_, _, _| false,
            &mut out,
            &mut remote,
        );
        assert!(remote.is_empty());
        assert_eq!(out.len(), 2);
        assert!(out.iter().any(|e| matches!(
            e,
            MobEvent::HerpsGuardianBolt {
                target: Who::Mob(8),
                owner: 7,
                ..
            }
        )));
        assert!(out.iter().any(|e| matches!(
            e,
            MobEvent::HerpsGuardianBolt {
                target: Who::Player,
                ..
            }
        )));
    }
    #[test]
    fn height_initialization_reload_and_legacy_defaults() {
        for (grounded, supported, y) in
            [(true, false, 0.1), (false, true, 0.1), (false, false, -0.9)]
        {
            let mut a = Arena::new(Guardian);
            let mut i = 0;
            a.volley(
                Vec3::ZERO,
                Target {
                    id: 0,
                    delta: [0., 0., 10.],
                    grounded,
                },
                supported,
                || {
                    i += 1;
                    i as f64 / 10.
                },
            );
            let v = a.volley.as_ref().unwrap();
            assert_eq!(v.anchor[1], y);
            assert!(v.at(0, 0)[1] < -1.5 && v.at(8, 0)[1] > 1.5);
            let b = Arena::restore(&a.save(), Guardian).unwrap();
            assert_eq!(v.at(4, 15), b.volley.unwrap().at(4, 15));
            let mut raw: serde_json::Value = serde_json::from_str(&a.save()).unwrap();
            raw["volley"].as_object_mut().unwrap().remove("heights");
            assert_eq!(
                Arena::restore(&raw.to_string(), Guardian)
                    .unwrap()
                    .volley
                    .unwrap()
                    .heights,
                [0.; 9]
            );
            a.volley.as_mut().unwrap().heights[1] = 2.;
            assert!(Arena::restore(&a.save(), Guardian).is_none());
        }
    }
    #[test]
    fn levitation_expires_at_original_duration_across_save() {
        assert_eq!(BOLT_DAMAGE, 6.);
        let mut m = spawn(0);
        m.add_effect("minecraft:levitation", BOLT_TICKS, 0);
        for _ in 0..37 {
            super::super::super::ai::tick_effects(&mut m);
        }
        let mut m = reload(&m);
        for _ in 37..99 {
            super::super::super::ai::tick_effects(&mut m);
        }
        assert!(m.has_effect("minecraft:levitation"));
        super::super::super::ai::tick_effects(&mut m);
        assert!(!m.has_effect("minecraft:levitation"));
    }
}
