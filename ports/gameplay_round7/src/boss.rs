//! Cataclysm 3.33 base defaults. Host supplies validated damage after shared
//! defenses, authoritative random draws, collision and movement resolution.
use Kind::*;
use serde::{Deserialize, Serialize};
#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum Kind {
    Guardian,
    Monstrosity,
    Ignis,
    Harbinger,
    Leviathan,
    Remnant,
    Maledictus,
    Scylla,
}
#[derive(Clone, Copy, Debug)]
pub struct Profile {
    pub kind: Kind,
    pub id: &'static str,
    pub hp: f32,
    pub speed: f32,
    pub damage: f32,
    pub armor: f32,
    pub range: f32,
}
macro_rules! profile {
    ($k:ident,$id:literal,$hp:expr,$speed:expr,$damage:expr,$armor:expr,$range:expr) => {
        Profile {
            kind: $k,
            id: concat!("cataclysm:", $id),
            hp: $hp,
            speed: $speed,
            damage: $damage,
            armor: $armor,
            range: $range,
        }
    };
}
pub const REGISTRY: [Profile; 8] = [
    profile!(Guardian, "ender_guardian", 333., 0.27, 16., 20., 50.),
    profile!(
        Monstrosity,
        "netherite_monstrosity",
        600.,
        0.25,
        25.,
        12.,
        50.
    ),
    profile!(Ignis, "ignis", 450., 0.33, 14., 10., 50.),
    profile!(Harbinger, "the_harbinger", 390., 0.6, 9., 12., 40.),
    profile!(Leviathan, "the_leviathan", 400., 0.15, 15., 10., 64.),
    profile!(Remnant, "ancient_remnant", 450., 0.33, 25., 12., 70.),
    profile!(Maledictus, "maledictus", 420., 0.33, 13., 10., 50.),
    profile!(Scylla, "scylla", 390., 0.31, 18., 12., 50.),
];
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Source {
    Other,
    Arrow,
    ShulkerBullet,
    GuardianBullet,
    Golem,
    HarbingerOwner,
    AbyssBlast,
    PortalBlast,
}
#[derive(Clone, Copy, Default)]
pub struct Context {
    pub bypass: bool,
    pub asleep: bool,
    pub attack_state: u8,
    pub attack_ticks: u16,
    pub facing: bool,
    pub phase_animation: bool,
}
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Boss {
    kind: Kind,
    hp: f32,
    helmetless: bool,
}
impl Boss {
    pub fn spawn(id: &str) -> Option<Self> {
        let p = REGISTRY.iter().find(|p| p.id == id)?;
        Some(Self {
            kind: p.kind,
            hp: p.hp,
            helmetless: false,
        })
    }
    pub fn profile(&self) -> Profile {
        let mut p = REGISTRY
            .iter()
            .find(|p| p.kind == self.kind)
            .copied()
            .unwrap();
        if self.kind == Guardian && self.helmetless {
            p.speed = 0.29;
            p.armor = 15.;
        }
        p
    }
    pub(crate) fn sync_health(&mut self, hp: f32) {
        self.hp = hp.clamp(0., self.profile().hp);
        if self.kind == Guardian && self.hp > 0. && self.progress() <= 0.5 {
            self.helmetless = true;
        }
    }
    pub fn health(&self) -> f32 {
        self.hp
    }
    pub fn progress(&self) -> f32 {
        self.hp / self.profile().hp
    }
    pub fn valid(&self) -> bool {
        (0.0..=self.profile().hp).contains(&self.hp)
            && (!self.helmetless || self.kind == Guardian)
            && (self.kind != Guardian || self.hp == 0. || self.progress() > 0.5 || self.helmetless)
    }
    /// Threshold eligibility only. Transition animations are separate.
    pub fn threshold(&self) -> u8 {
        let p = self.progress();
        match self.kind {
            Guardian => self.helmetless as u8,
            Monstrosity => (p <= 0.4) as u8,
            Ignis => (self.hp <= 300.) as u8 + (self.hp <= 150.) as u8,
            Harbinger | Leviathan | Remnant => (p <= 0.5) as u8,
            Maledictus => (p <= 0.5) as u8 + (p <= 0.25) as u8,
            Scylla => {
                (self.hp * 3. <= self.profile().hp * 2.) as u8
                    + (self.hp * 3. <= self.profile().hp) as u8
            }
        }
    }
    pub fn multiplier(&self, source: Source, c: Context) -> f32 {
        use Source::*;
        match self.kind {
            Guardian
                if c.phase_animation && !c.bypass
                    || source == Arrow && !self.helmetless
                    || matches!(source, ShulkerBullet | GuardianBullet) =>
            {
                0.
            }
            Monstrosity if c.attack_state == 4 && !c.bypass => 0.,
            Guardian | Monstrosity if source == Golem => 0.5,
            Harbinger if source == HarbingerOwner || source == Arrow && self.threshold() > 0 => 0.,
            Leviathan if matches!(source, AbyssBlast | PortalBlast) => 0.,
            Remnant
                if (c.asleep || c.attack_state == 7) && !c.bypass
                    || source == Arrow && c.attack_state != 12 =>
            {
                0.
            }
            Scylla
                if !c.bypass
                    && (c.asleep
                        || matches!(c.attack_state, 21 | 22)
                        || c.facing
                            && c.attack_state == 19
                            && (2..=10).contains(&c.attack_ticks)) =>
            {
                0.
            }
            _ => 1.,
        }
    }
    /// Host calls once per accepted hit. Clamp overkill and latch helmet loss.
    pub fn apply(&mut self, damage: f32) -> bool {
        if !damage.is_finite() || damage <= 0. || self.hp <= 0. {
            return false;
        }
        self.hp = (self.hp - damage).max(0.);
        if self.kind == Guardian && self.hp > 0. && self.progress() <= 0.5 {
            self.helmetless = true;
        }
        true
    }
}
/// Host supplies living, visible, hostile candidates only.
#[derive(Clone, Copy)]
pub struct Target {
    pub id: u64,
    pub delta: [f32; 3],
    pub grounded: bool,
}
impl Target {
    pub fn distance2(self) -> f32 {
        self.delta.iter().map(|x| x * x).sum()
    }
}
pub fn nearest(p: Profile, targets: &[Target]) -> Option<Target> {
    let mut best = None;
    let mut distance = p.range * p.range;
    for &t in targets {
        let d = t.distance2();
        if d < distance || (d == distance && best.is_none_or(|old: Target| t.id < old.id)) {
            distance = d;
            best = Some(t);
        }
    }
    best
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn defaults_and_thresholds() {
        let data: serde_json::Value =
            serde_json::from_str(include_str!("../../attributes.json")).unwrap();
        for (p, thresholds) in REGISTRY.iter().zip([
            &[166.5][..],
            &[240.],
            &[300., 150.],
            &[195.],
            &[200.],
            &[225.],
            &[210., 105.],
            &[260., 130.],
        ]) {
            let mut b = Boss::spawn(p.id).unwrap();
            let row = &data[&p.id[10..]];
            for (key, x) in [
                ("max_health", p.hp),
                ("attack_damage", p.damage),
                ("movement_speed", p.speed),
            ] {
                assert_eq!(row[key].as_f64().unwrap() as f32, x);
            }
            assert_eq!(b.progress(), 1.);
            for (i, &hp) in thresholds.iter().enumerate() {
                b.apply(b.hp - hp - 0.5);
                assert_eq!(b.threshold(), i as u8);
                b.apply(0.5);
                assert_eq!(b.threshold(), i as u8 + 1);
            }
            assert!(!b.apply(f32::NAN));
            b.apply(1000.);
            assert_eq!(b.progress(), 0.);
            assert!(!b.apply(1.));
        }
    }
    #[test]
    fn source_filters() {
        use Source::*;
        let c = Context::default();
        let mut h = Boss::spawn(REGISTRY[3].id).unwrap();
        assert_eq!(h.multiplier(Arrow, c), 1.);
        h.apply(195.);
        assert_eq!(h.multiplier(Arrow, c), 0.);
        for (i, source, factor) in [
            (0, ShulkerBullet, 0.),
            (1, Golem, 0.5),
            (3, HarbingerOwner, 0.),
            (4, PortalBlast, 0.),
            (4, AbyssBlast, 0.),
            (5, Arrow, 0.),
        ] {
            assert_eq!(
                Boss::spawn(REGISTRY[i].id).unwrap().multiplier(source, c),
                factor
            );
        }
        let s = Boss::spawn(REGISTRY[7].id).unwrap();
        for tick in [1, 2, 10, 11] {
            assert_eq!(
                s.multiplier(
                    Other,
                    Context {
                        attack_state: 19,
                        attack_ticks: tick,
                        facing: true,
                        ..c
                    }
                ),
                if tick == 1 || tick == 11 { 1. } else { 0. }
            );
        }
    }
}
