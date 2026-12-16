//! Native combat timelines. Impact offsets come from Cataclysm 3.33.
//! Selection, movement, and conversion to Horizon collision volumes are preview rules.
use super::boss::{Boss, Context, Kind};
use super::guardian::Area;
use super::special::number;
use Kind::*;
use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
enum Move {
    Lightning,
    Halberds,
    Sand,
    Orbs,
    Fireballs,
    Lava,
    Reload,
    Quake,
    Fault,
    Overheat,
    Swing,
    Soul,
    Berserk,
    Sweep,
    SoulSweep,
    Kindle,
    Inferno,
    Beam,
    Volley,
    Rapid,
    Charge,
    Bite,
    Tentacle,
    Tail,
    Abyss,
    Snap,
    Stomp,
    Slam,
    Roar,
    Mace,
    Spin,
    Dash,
    Cleave,
    Double,
    Crush,
    Storm,
    Tempest,
}
use Move::*;
// Stable order for the Round 19 metadata field. Zero is idle, one is enraged.
const ACTIONS: &[Move] = &[
    Lightning, Halberds, Sand, Orbs, Fireballs, Lava, Reload, Quake, Fault, Overheat, Swing, Soul,
    Berserk, Sweep, SoulSweep, Kindle, Inferno, Beam, Volley, Rapid, Charge, Bite, Tentacle, Tail,
    Abyss, Snap, Stomp, Slam, Roar, Mace, Spin, Dash, Cleave, Double, Crush, Storm, Tempest,
];
pub(super) fn wire_label(code: i32, kind: Kind) -> Option<&'static str> {
    match code {
        1 => Some("Enraged"),
        2.. => ACTIONS
            .get((code - 2) as usize)
            .filter(|m| m.owner() == kind)
            .map(|m| m.action().name),
        _ => None,
    }
}
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Impact {
    pub area: Area,
    pub inner: f32,
    pub yaw: f32,
    pub push: f64,
}
impl Impact {
    pub fn damage(self, d: [f32; 3], max: f32) -> Option<f32> {
        if self.inner > 0.0 && d[0].hypot(d[2]) <= self.inner {
            return None;
        }
        self.area.damage(d, self.yaw, max)
    }
}
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Encounter {
    kind: Kind,
    phase: u8,
    current: Option<Move>,
    age: u16,
    turn: u8,
    #[serde(default)]
    magazine: u8,
    // Shared storage for mutually exclusive species-specific cooldowns.
    #[serde(default)]
    recovery: [u16; 2],
    yaw: f32,
    #[serde(skip)]
    pub pending: Option<Impact>,
}
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Motion {
    Hold,
    Approach,
    Dash(f64),
}
#[derive(Clone, Copy, Debug)]
struct Action {
    name: &'static str,
    duration: u16,
    hits: &'static [u16],
    reach: f32,
    height: f32,
    arc: f32,
    power: f32,
    fraction: f32,
}
impl Move {
    fn action(self) -> Action {
        let (name, duration, hits, reach, height, arc, power, fraction): (
            _,
            _,
            &'static [u16],
            _,
            _,
            _,
            _,
            _,
        ) = match self {
            Lightning => ("Windmill lightning", 68, &[20], 30., 9., 0., 0., 0.),
            Halberds => ("Phantom halberds", 70, &[22], 30., 9., 0., 0., 0.),
            Sand => ("Sandstorm", 80, &[32], 30., 9., 0., 0., 0.),
            Orbs => ("Abyss orbs", 72, &[24], 30., 9., 0., 0., 0.),
            Fireballs => ("Abyss fireballs", 74, &[26], 30., 9., 0., 0., 0.),
            Reload => ("Lava absorption", 60, &[], 0., 0., 0., 0., 0.),
            Lava => ("Lava barrage", 77, &[29], 30., 9., 0., 0., 0.),
            Quake => ("Earthquake", 58, &[19], 6.25, 6., 360., 1., 0.),
            Fault => (
                "Fault wave",
                75,
                &[31, 33, 35, 37, 39, 41],
                15.,
                5.,
                100.,
                1.05,
                0.,
            ),
            Overheat => ("Overheat", 54, &[17], 6.25, 6., 360., 1., 0.),
            Swing => ("Swing", 55, &[24], 6.5, 6., 70., 1., 0.05),
            Soul => ("Soul swing", 46, &[18], 6.5, 6., 70., 1., 0.05),
            Berserk => ("Berserk swing", 37, &[17], 6.5, 6., 70., 1., 0.05),
            Sweep => ("Sweep", 68, &[31], 5.25, 6., 210., 1., 0.06),
            SoulSweep => ("Soul sweep", 58, &[27], 5.25, 6., 210., 1., 0.06),
            Kindle => ("Soul ignition", 68, &[], 0., 0., 0., 0., 0.),
            Inferno => ("Inferno", 120, &[], 0., 0., 0., 0., 0.),
            Beam => (
                "Death laser",
                124,
                &[33, 43, 53, 63, 73],
                40.,
                8.,
                12.,
                1.,
                0.,
            ),
            Volley => (
                "Missile volley",
                118,
                &[80, 84, 88, 98, 102, 106],
                32.,
                8.,
                25.,
                0.65,
                0.,
            ),
            Rapid => ("Rapid salvo", 96, &[71, 75, 79], 32., 8., 32., 0.8, 0.),
            Charge => ("Charge", 45, &[24, 34], 4., 4., 145., 1., 0.),
            Bite => ("Bite", 24, &[13], 6., 4., 90., 1., 0.),
            Tentacle => ("Tentacle strike", 44, &[24], 9., 5., 70., 1., 0.),
            Tail => ("Tail whip", 42, &[10, 20, 30], 10., 5., 260., 1., 0.),
            Abyss => ("Abyss rising", 200, &[], 0., 0., 0., 0., 0.),
            Snap => ("Crushing bite", 70, &[31], 7., 7., 70., 1.35, 0.),
            Stomp => (
                "Stomp wave",
                50,
                &[28, 30, 32, 34, 36, 38, 40, 42, 44, 46],
                21.,
                6.,
                100.,
                0.9,
                0.,
            ),
            Slam => (
                "Triple tail slam",
                110,
                &[26, 55, 85],
                10.,
                10.,
                70.,
                1.,
                0.,
            ),
            Roar => ("Awakening", 60, &[], 0., 0., 0., 0., 0.),
            Mace => ("Mace swing", 44, &[25], 5.5, 5.5, 270., 1., 0.),
            Spin => ("Spinning slashes", 68, &[20, 34], 3.25, 3.25, 220., 1., 0.),
            Dash => ("Spectral rush", 40, &[16], 4., 4., 120., 1., 0.),
            Cleave => ("Cleave", 38, &[15], 3.25, 6., 100., 1., 0.),
            Double => ("Double swing", 54, &[16, 30], 3.25, 6., 100., 0.9, 0.),
            Crush => ("Heavy smash", 44, &[17], 5., 6.75, 65., 1.1, 0.),
            Storm => ("Storm rising", 55, &[], 0., 0., 0., 0., 0.),
            Tempest => ("Tempest", 68, &[], 0., 0., 0., 0., 0.),
        };
        Action {
            name,
            duration,
            hits,
            reach,
            height,
            arc,
            power,
            fraction,
        }
    }
    fn owner(self) -> Kind {
        match self {
            Lightning => Scylla,
            Halberds => Maledictus,
            Sand => Remnant,
            Orbs => Leviathan,
            Fireballs => Ignis,
            Lava | Reload => Monstrosity,
            Quake | Fault | Overheat => Monstrosity,
            Swing | Soul | Berserk | Sweep | SoulSweep | Kindle | Inferno => Ignis,
            Beam | Volley | Rapid | Charge => Harbinger,
            Bite | Tentacle | Tail | Abyss => Leviathan,
            Snap | Stomp | Slam | Roar => Remnant,
            Mace | Spin | Dash => Maledictus,
            Cleave | Double | Crush | Storm | Tempest => Scylla,
        }
    }
}
impl Encounter {
    pub fn new(kind: Kind) -> Self {
        Self {
            kind,
            current: None,
            age: 0,
            turn: 0,
            magazine: 0,
            recovery: [0; 2],
            phase: 0,
            yaw: 0.,
            pending: None,
        }
    }
    pub fn save(&self) -> String {
        serde_json::to_string(self).unwrap()
    }
    pub fn restore(data: &str, kind: Kind) -> Option<Box<Self>> {
        if data.len() > 512 {
            return None;
        }
        let s: Self = serde_json::from_str(data).ok()?;
        let max = match kind {
            Ignis | Scylla | Maledictus => 2,
            _ => 1,
        };
        let limits = match kind {
            Monstrosity => [240, 0],
            Remnant => [110, 0],
            Maledictus => [80, 100],
            _ => [0, 0],
        };
        if s.recovery.iter().zip(limits).any(|(v, cap)| *v > cap)
            || s.magazine
                > if kind == Monstrosity {
                    Self::capacity()
                } else {
                    0
                }
            || kind == Guardian
            || s.kind != kind
            || s.phase > max
            || !(-180.0..=180.0).contains(&s.yaw)
            || match s.current {
                None => s.age != 0,
                Some(m) => m.owner() != kind || s.age >= m.action().duration,
            }
        {
            return None;
        }
        Some(Box::new(s))
    }
    fn delayed(&self) -> bool {
        matches!(
            self.current,
            Some(Lava | Fireballs | Orbs | Sand | Halberds | Lightning | Volley | Rapid)
        )
    }
    pub(super) fn releases(&self) -> bool {
        self.delayed() && self.pending.is_some()
    }
    pub fn pose(&self) -> i32 {
        let Some(m) = self.current else { return 0 };
        let a = m.action();
        if self.delayed() {
            return super::cast_code(self.age, a.duration, a.hits);
        }
        // These are separate physical swings. A spreading wave or a sustained
        // beam still has just one wind-up, even when it deals damage repeatedly.
        if matches!(m, Tail | Slam | Spin | Double) {
            return super::repeated_contact(self.age, a.duration, a.hits);
        }
        super::encode(self.age, a.duration, a.hits.first().copied().unwrap_or(0))
    }
    pub(super) fn label_id(&self) -> i32 {
        match self.current {
            Some(m) => ACTIONS
                .iter()
                .position(|&a| a == m)
                .map_or(0, |i| i as i32 + 2),
            None => i32::from(self.phase > 0),
        }
    }
    pub fn label(&self) -> Option<&'static str> {
        self.current.map(|m| m.action().name).or(if self.phase > 0 {
            Some("Enraged")
        } else {
            None
        })
    }
    pub fn context(&self) -> Context {
        Context {
            attack_state: match self.current {
                Some(Overheat) => 4,
                Some(Roar) => 7,
                Some(Storm) => 21,
                Some(Tempest) => 22,
                _ => 0,
            },
            attack_ticks: self.age,
            ..Default::default()
        }
    }
    fn capacity() -> u8 {
        number(Monstrosity, "Lavabombmagazine") as u8
    }
    fn select(&self, d: f32) -> Option<Move> {
        let alt = self.turn % 2 != 0;
        let m = match self.kind {
            Guardian => return None,
            Scylla if d > 5.0 || self.turn % 4 == 3 => Lightning,
            Maledictus if d > 12.0 || self.turn % 4 == 3 => Halberds,
            Remnant if d > 21.0 || self.turn % 4 == 3 => Sand,
            Leviathan if d > 9.0 || self.turn % 4 == 3 => Orbs,
            Ignis if d > 6.5 || self.turn % 4 == 3 => Fireballs,
            Monstrosity
                if self.magazine < Self::capacity()
                    && self.recovery[0] == 0
                    && (d > 15.0 || self.turn % 4 == 3) =>
            {
                Lava
            }
            Monstrosity => {
                if d > 6. || alt {
                    Fault
                } else {
                    Quake
                }
            }
            Ignis => match (self.phase, alt && d <= 5.25) {
                (0, true) => Sweep,
                (_, true) => SoulSweep,
                (0, false) => Swing,
                (1, false) => Soul,
                _ => Berserk,
            },
            Harbinger => {
                if d < 6. {
                    Charge
                } else if alt && d <= 32. {
                    if self.phase > 0 { Rapid } else { Volley }
                } else {
                    Beam
                }
            }
            Leviathan => {
                if self.phase > 0 && self.turn % 3 == 2 {
                    Tail
                } else if d > 6. || alt {
                    Tentacle
                } else {
                    Bite
                }
            }
            Remnant => {
                if self.recovery[0] == 0 && (d > 10. || self.turn % 3 == 1) {
                    Stomp
                } else if d > 7. || self.turn % 3 == 2 {
                    Slam
                } else {
                    Snap
                }
            }
            Maledictus => {
                if self.recovery[0] == 0 && (d > 5.5 || self.turn % 3 == 2) {
                    Dash
                } else if self.recovery[1] == 0 && d <= 3.25 && alt {
                    Spin
                } else {
                    Mace
                }
            }
            Scylla => {
                if d > 3.25 || self.turn % 3 == 2 {
                    Crush
                } else if alt || self.phase > 0 {
                    Double
                } else {
                    Cleave
                }
            }
        };
        (d <= if m == Dash { 12. } else { m.action().reach }).then_some(m)
    }
    #[cfg(test)]
    pub fn tick(&mut self, b: &Boss, target: Option<[f32; 3]>) -> Motion {
        self.tick_in(b, target, false)
    }
    pub fn tick_in(&mut self, b: &Boss, target: Option<[f32; 3]>, in_lava: bool) -> Motion {
        for time in &mut self.recovery {
            *time = time.saturating_sub(1);
        }
        self.pending = None;
        let t = target.filter(|p| p.iter().all(|x| x.is_finite()));
        if self.current.is_none() {
            if self.phase < b.threshold() {
                self.phase += 1;
                self.current = match self.kind {
                    Monstrosity => Some(Overheat),
                    Ignis => Some(if self.phase == 1 { Kindle } else { Inferno }),
                    Remnant => Some(Roar),
                    Scylla => Some(if self.phase == 1 { Storm } else { Tempest }),
                    Leviathan => Some(Abyss),
                    _ => None,
                };
                if self.current.is_some() {
                    return Motion::Hold;
                }
            }
            let Some([x, y, z]) = t else {
                return Motion::Hold;
            };
            if self.kind == Monstrosity && self.magazine >= Self::capacity() && in_lava {
                self.current = Some(Reload);
                return Motion::Hold;
            }
            let Some(m) = self.select(x.hypot(z)) else {
                return Motion::Approach;
            };
            if y.abs() > m.action().height {
                return Motion::Approach;
            }
            self.current = Some(m);
            self.turn = self.turn.wrapping_add(1);
            self.yaw = (-x).atan2(z).to_degrees();
            return Motion::Hold;
        }
        let m = self.current.unwrap();
        let a = m.action();
        self.age += 1;
        if let Some([x, _, z]) = t
            && self.age + 4 < a.hits.first().copied().unwrap_or(0)
        {
            self.yaw = (-x).atan2(z).to_degrees();
        }
        if m == Reload && self.age == 24 {
            self.magazine = 0;
        }
        if let Some(i) = a.hits.iter().position(|&n| n == self.age) {
            let wave = matches!(m, Fault | Stomp);
            let reach = if wave {
                (if m == Fault { 5. } else { 3. }) + 2. * i as f32
            } else {
                a.reach
            };
            let fraction = match m {
                Quake => number(Monstrosity, "SmashHpdamage"),
                Charge => number(Harbinger, "ChargeHpDamage"),
                Beam => number(Harbinger, "DeathLaserHpdamage"),
                Tail => number(Leviathan, "TailSwingHpDamage"),
                Tentacle => number(Leviathan, "TentacleHpDamage"),
                Snap => number(Remnant, "HpDamage"),
                Stomp => number(Remnant, "StompHpDamage"),
                Spin => number(Maledictus, "HpDamage"),
                _ => a.fraction,
            };
            self.pending = Some(Impact {
                area: Area {
                    reach,
                    height: a.height,
                    arc: a.arc,
                    base: if m == Beam {
                        number(Harbinger, "DeathLaserdamage")
                    } else {
                        b.profile().damage * a.power
                    },
                    fraction,
                    shield_ticks: 0,
                    stun_ticks: 0,
                    lift: 0.,
                },
                inner: if wave && i > 0 { reach - 2. } else { 0. },
                yaw: self.yaw,
                push: if matches!(m, Quake | Fault | Stomp | Slam | Overheat | Tail | Crush) {
                    0.6
                } else {
                    0.
                },
            });
        }
        if self.age >= a.duration {
            match m {
                Lava => {
                    self.magazine = self.magazine.saturating_add(1).min(Self::capacity());
                    self.recovery[0] = 240;
                }
                Dash => self.recovery[0] = 80,
                Spin => self.recovery[1] = 100,
                Stomp => self.recovery[0] = 110,
                _ => {}
            }
            self.current = None;
            self.age = 0;
        }
        match (m, self.age) {
            (Charge, 24..=36) => Motion::Dash(0.85),
            (Dash, 16..=25) => Motion::Dash(0.72),
            _ => Motion::Hold,
        }
    }
    // Called after tick_in only. Resuming a saved frame advances past that
    // frame before computing effects, so no separate persisted flags are needed.
    pub(super) fn absorption(&self) -> Option<(i32, i32)> {
        match (self.current, self.age) {
            (Some(Reload), 24) => Some((4, 1)),
            (Some(Reload), 26) => Some((8, 2)),
            (Some(Reload), 28) => Some((16, 4)),
            _ => None,
        }
    }
    pub fn heading(&self) -> f64 {
        (self.yaw as f64).to_radians()
    }
}

#[cfg(test)]
mod tests {
    use super::super::boss::REGISTRY;
    use super::*;
    fn actor(kind: Kind) -> Boss {
        Boss::spawn(REGISTRY.iter().find(|p| p.kind == kind).unwrap().id).unwrap()
    }
    #[test]
    fn magazine_requires_lava_and_resets_on_tick_24() {
        let mut s = Encounter::new(Monstrosity);
        let b = actor(Monstrosity);
        let target = Some([0., 0., 24.]);
        for round in 1..=3 {
            s.tick(&b, target);
            assert_eq!(s.current, Some(Lava));
            for _ in 0..77 {
                s.tick(&b, target);
            }
            s = *Encounter::restore(&s.save(), Monstrosity).unwrap();
            assert_eq!(s.magazine, round);
            for _ in 0..239 {
                s.tick(&b, target);
                assert!(s.current.is_none());
            }
        }
        s.tick(&b, target);
        assert!(s.current.is_none());
        s.tick_in(&b, target, true);
        assert_eq!(s.current, Some(Reload));
        for _ in 0..23 {
            s.tick(&b, target);
        }
        assert_eq!(s.magazine, 3);
        s.tick(&b, target);
        assert_eq!(s.magazine, 0);
        s.magazine = 4;
        assert!(Encounter::restore(&s.save(), Monstrosity).is_none());
    }
    #[test]
    fn absorption_survives_every_reload_boundary() {
        let mut s = Encounter::new(Monstrosity);
        s.magazine = 3;
        let b = actor(Monstrosity);
        s.tick_in(&b, Some([1., 0., 0.]), true);
        let mut pulses = vec![];
        for i in 1..=60 {
            s = *Encounter::restore(&s.save(), Monstrosity).unwrap();
            s.tick(&b, None);
            if let Some(shape) = s.absorption() {
                pulses.push((i, shape));
            }
        }
        assert_eq!(pulses, [(24, (4, 1)), (26, (8, 2)), (28, (16, 4))]);
        assert_eq!(s.magazine, 0);
    }
    #[test]
    fn every_attack_replays_at_every_boundary() {
        for m in [
            Lightning, Halberds, Sand, Orbs, Fireballs, Lava, Reload, Quake, Fault, Overheat,
            Swing, Soul, Berserk, Sweep, SoulSweep, Kindle, Inferno, Beam, Volley, Rapid, Charge,
            Bite, Tentacle, Tail, Abyss, Snap, Stomp, Slam, Roar, Mace, Spin, Dash, Cleave, Double,
            Crush, Storm, Tempest,
        ] {
            let mut state = Encounter::new(m.owner());
            let b = actor(m.owner());
            state.current = Some(m);
            let mut hits = vec![];
            for age in 1..=m.action().duration {
                let mut loaded = Encounter::restore(&state.save(), m.owner()).unwrap();
                assert!(loaded.pending.is_none());
                let motion = state.tick(&b, None);
                assert_eq!(loaded.tick(&b, None), motion);
                assert_eq!(state, *loaded);
                if state.pending.is_some() {
                    hits.push(age);
                }
            }
            assert_eq!(hits, m.action().hits);
            assert!(state.current.is_none());
            state.tick(&b, None);
            assert!(state.pending.is_none());
        }
    }
    #[test]
    fn ranged_releases_are_reachable_and_synchronized() {
        for p in REGISTRY.iter().skip(1) {
            let b = actor(p.kind);
            let mut s = Encounter::new(p.kind);
            let mut hits = 0;
            for _ in 0..300 {
                s.tick(&b, Some([0., 0., 24.]));
                if s.releases() {
                    assert_eq!(super::super::clip(s.pose()), Some(("cast", 0.5)));
                    hits += 1;
                }
            }
            assert!(hits > 0, "{}", p.id);
        }
    }
    #[test]
    fn distinct_swings_reach_contact_on_each_damage_tick_after_reload() {
        for m in [Tail, Slam, Spin, Double] {
            let a = m.action();
            let mut s = Encounter::new(m.owner());
            s.current = Some(m);
            for age in 0..a.duration {
                s.age = age;
                let restored = Encounter::restore(&s.save(), m.owner()).unwrap();
                assert_eq!(s.pose(), restored.pose());
                let (clip, progress) = super::super::clip(restored.pose()).unwrap();
                assert_eq!(clip, "attack");
                assert_eq!(progress == 0.5, a.hits.contains(&age));
            }
        }
    }

    #[test]
    fn sustained_attacks_do_not_repeat_windup_on_damage_pulses() {
        for m in [Stomp, Fault, Beam, Charge] {
            let mut s = Encounter::new(m.owner());
            s.current = Some(m);
            let mut previous = 0;
            for age in 0..m.action().duration {
                s.age = age;
                assert!(s.pose() > previous);
                previous = s.pose();
            }
        }
    }

    #[test]
    fn selected_moves_match_first_impacts() {
        for (kind, dist, m, hit) in [
            (Monstrosity, 4., Quake, 19),
            (Ignis, 3., Swing, 24),
            (Harbinger, 20., Beam, 33),
            (Leviathan, 4., Bite, 13),
            (Remnant, 5., Snap, 31),
            (Maledictus, 3., Mace, 25),
            (Scylla, 2., Cleave, 15),
        ] {
            let b = actor(kind);
            let mut s = Encounter::new(kind);
            let target = [0., 0., dist];
            assert_eq!(s.tick(&b, Some([0., 0., 60.])), Motion::Approach);
            s.tick(&b, Some(target));
            assert_eq!(s.current, Some(m));
            for _ in 1..hit {
                s.tick(&b, None);
                assert_eq!(s.pending, None);
            }
            s.tick(&b, None);
            let a = s.pending.unwrap();
            assert!(a.damage(target, 20.).unwrap() > 0.);
            assert!(a.damage([0., 0., 50.], 20.).is_none());
            if kind != Monstrosity {
                assert!(a.damage([0., 0., -dist], 20.).is_none());
            }
        }
    }
    #[test]
    fn skipped_thresholds_latch_once_and_survive_healing() {
        for (k, first, second) in [(Scylla, Storm, Tempest), (Ignis, Kindle, Inferno)] {
            let mut b = actor(k);
            b.sync_health(1.);
            let mut s = Encounter::new(k);
            for m in [first, second] {
                s.tick(&b, None);
                assert_eq!(s.current, Some(m));
                for _ in 0..m.action().duration {
                    s.tick(&b, None);
                }
            }
            b.sync_health(b.profile().hp);
            s.tick(&b, None);
            assert_eq!(s.phase, 2);
            assert!(s.current.is_none());
        }
    }
    #[test]
    fn ring_wave_does_not_rehit_stationary_targets() {
        let mut s = Encounter::new(Remnant);
        s.current = Some(Stomp);
        let b = actor(Remnant);
        for i in 0..50 {
            s.tick(&b, None);
            if let Some(a) = s.pending {
                assert_eq!(a.damage([0., 0., 2.], 20.).is_some(), i == 27);
                assert_eq!(a.damage([0., 0., 3.], 20.).is_some(), i == 27);
            }
        }
    }
    #[test]
    fn cross_species_invalid_save_and_nonfinite_inputs() {
        let mut s = Encounter::new(Scylla);
        s.current = Some(Mace);
        assert!(Encounter::restore(&s.save(), Scylla).is_none());
        s.current = Some(Cleave);
        s.age = 38;
        assert!(Encounter::restore(&s.save(), Scylla).is_none());
        s.age = 0;
        assert!(Encounter::restore(&s.save(), Ignis).is_none());
        s.current = None;
        assert_eq!(s.tick(&actor(Scylla), Some([f32::NAN; 3])), Motion::Hold);
    }
}

#[cfg(test)]
#[test]
fn action_codes_preserve_names_and_reject_wrong_boss() {
    for (i, &m) in ACTIONS.iter().enumerate() {
        let mut s = Encounter::new(m.owner());
        s.current = Some(m);
        let code = s.label_id();
        assert_eq!(code, 2 + i as i32);
        assert_eq!(wire_label(code, m.owner()), s.label());
        let other = if m.owner() == Scylla { Ignis } else { Scylla };
        assert_eq!(wire_label(code, other), None);
    }
}
