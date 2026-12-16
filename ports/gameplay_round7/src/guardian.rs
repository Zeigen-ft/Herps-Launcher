//! Server-only Ender Guardian encounter. The host owns the encounter ID,
//! collision, common boss damage caps, path search, and atomic event delivery.
use crate::boss::{Boss, Context, Source, Target, nearest};
use Clip::*;
use serde::{Deserialize, Serialize};
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
pub enum Clip {
    Idle,
    Right,
    Left,
    StrongRight,
    StrongLeft,
    Burst,
    Stomp,
    RageStomp,
    Uppercut,
    RageUppercut,
    Destruction,
    Fallen,
    Complete,
}
impl Clip {
    pub fn duration(self) -> u16 {
        match self {
            Idle | Complete => 0,
            Right | Left => 40,
            StrongRight | StrongLeft => 60,
            Burst => 53,
            Stomp => 48,
            RageStomp => 83,
            Uppercut => 100,
            RageUppercut => 120,
            Destruction => 75,
            Fallen => 196,
        }
    }
}
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Area {
    pub reach: f32,
    pub height: f32,
    pub arc: f32,
    pub base: f32,
    pub fraction: f32,
    pub shield_ticks: u16,
    pub stun_ticks: u16,
    pub lift: f64,
}
impl Area {
    /// Pre-filter allies, other Guardians and self on the host. For destruction
    /// pass signed nearest bounding-box gaps rather than center distances.
    pub fn damage(self, delta: [f32; 3], yaw: f32, max_hp: f32) -> Option<f32> {
        let [x, y, z] = delta;
        if !delta.iter().all(|v| v.is_finite())
            || !yaw.is_finite()
            || !max_hp.is_finite()
            || max_hp <= 0.
            || y.abs() > self.height
        {
            return None;
        }
        if self.arc == 360. {
            if x.abs().max(z.abs()) > self.reach {
                return None;
            }
        } else {
            let angle = ((-x).atan2(z).to_degrees() - yaw + 180.).rem_euclid(360.) - 180.;
            if x * x + z * z > self.reach * self.reach || angle.abs() > self.arc / 2. {
                return None;
            }
        }
        Some(self.base + (self.fraction * max_hp).min(self.base))
    }
}
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Event {
    Advance { target: u64, velocity: [f32; 2] },
    Pull,
    BurstParticles,
    Strike(Area),
    StompRunes,
    Volley,
    LandSound,
    TeleportSound,
    Reward { disc: bool },
}
impl Event {
    pub fn drops(self) -> impl Iterator<Item = &'static str> {
        [
            matches!(self, Self::Reward { .. }).then_some("cataclysm:gauntlet_of_guard"),
            matches!(self, Self::Reward { disc: true })
                .then_some("cataclysm:music_disc_ender_guardian"),
        ]
        .into_iter()
        .flatten()
    }
}
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Fight {
    boss: Boss,
    used: bool,
    clip: Clip,
    age: u16,
    stomp_cd: u16,
    #[serde(default)]
    uppercut_cd: u16,
    tick: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Frame {
    pub tick: u64,
    pub hp: f32,
    pub helmetless: bool,
    pub clip: Clip,
    pub age: u16,
}
impl Frame {
    pub fn receive(&mut self, next: Frame) -> bool {
        if next.tick <= self.tick {
            return false;
        }
        *self = next;
        true
    }
}
impl Fight {
    pub fn spawn() -> Self {
        Self {
            boss: Boss::spawn("cataclysm:ender_guardian").unwrap(),
            used: false,
            clip: Idle,
            age: 0,
            stomp_cd: 0,
            uppercut_cd: 0,
            tick: 0,
        }
    }
    pub fn restore(data: &[u8]) -> Result<Self, &'static str> {
        let s: Self = serde_json::from_slice(data).map_err(|_| "invalid save")?;
        if !s.boss.valid()
            || s.boss.profile().id != "cataclysm:ender_guardian"
            || s.stomp_cd > 400
            || s.uppercut_cd > 200
            || s.age >= s.clip.duration().max(1)
            || s.age as u64 > s.tick
            || (s.boss.health() == 0.) != matches!(s.clip, Fallen | Complete)
            || (s.used && s.boss.threshold() == 0)
            || (s.clip == Destruction && !s.used)
            || (matches!(s.clip, RageStomp | RageUppercut) && !s.used)
        {
            return Err("inconsistent encounter");
        }
        Ok(s)
    }
    pub fn frame(&self) -> Frame {
        Frame {
            tick: self.tick,
            hp: self.boss.health(),
            helmetless: self.boss.threshold() != 0,
            clip: self.clip,
            age: self.age,
        }
    }
    pub fn boss(&self) -> &Boss {
        &self.boss
    }
    fn start(&mut self, clip: Clip) {
        self.clip = clip;
        self.age = 0;
    }
    /// Apply the boss-specific modifier before asking the server for final damage.
    pub fn hurt(
        &mut self,
        src: Source,
        bypass: bool,
        raw: f32,
        resolve: impl FnOnce(f32) -> f32,
    ) -> bool {
        if raw <= 0. || !raw.is_finite() || self.boss.health() == 0. {
            return false;
        }
        let m = self.boss.multiplier(
            src,
            Context {
                phase_animation: self.clip == Destruction,
                bypass,
                ..Context::default()
            },
        );
        if m == 0. || !self.boss.apply(resolve(raw * m)) {
            return false;
        }
        if self.boss.health() == 0. {
            self.start(Fallen)
        }
        true
    }
    /// Tick numbers are relative to spawn. Each draw must be uniform in 0..bound.
    /// Commit returned event and new state together, keyed by encounter and tick.
    pub fn step(
        &mut self,
        tick: u64,
        targets: &[Target],
        mut draw: impl FnMut(u32) -> u32,
    ) -> Result<Option<Event>, &'static str> {
        if self.tick.checked_add(1) != Some(tick) {
            return Err("duplicate or missing tick");
        }
        self.tick = tick;
        self.uppercut_cd = self.uppercut_cd.saturating_sub(1);
        self.stomp_cd = self.stomp_cd.saturating_sub(1);
        if self.clip == Complete {
            return Ok(None);
        }
        if self.clip == Idle {
            if !self.used && self.boss.threshold() > 0 {
                self.used = true;
                self.start(Destruction);
            } else if let Some(t) = nearest(self.boss.profile(), targets) {
                let d = t.distance2().sqrt();
                if d < 2.75 {
                    let clip = if draw(6) == 0 {
                        Burst
                    } else {
                        match draw(4) {
                            0 => StrongRight,
                            1 => StrongLeft,
                            2 => Right,
                            _ => Left,
                        }
                    };
                    self.start(clip);
                } else if self.stomp_cd == 0
                    && t.grounded
                    && ((d > 6. && d < 13. && draw(100) < 10)
                        || (d > 2.75 && d < 4.3 && draw(100) < 2))
                {
                    self.uppercut_cd = self.uppercut_cd.saturating_sub(1);
                    self.stomp_cd = 400;
                    self.start(if self.boss.threshold() > 0 {
                        RageStomp
                    } else {
                        Stomp
                    });
                } else if d > 2.75 && d < 4.3 {
                    if self.uppercut_cd == 0 && draw(4) == 0 {
                        self.uppercut_cd = 200;
                        self.start(if self.boss.threshold() > 0 {
                            RageUppercut
                        } else {
                            Uppercut
                        });
                    } else {
                        self.start(match draw(4) {
                            0 => StrongRight,
                            1 => StrongLeft,
                            2 => Right,
                            _ => Left,
                        });
                    }
                } else {
                    let [x, _, z] = t.delta;
                    let scale = self.boss.profile().speed / x.hypot(z).max(1.);
                    return Ok(Some(Event::Advance {
                        target: t.id,
                        velocity: [x * scale, z * scale],
                    }));
                }
            }
            return Ok(None);
        }
        self.age += 1;
        let strike = |reach, arc, base, fraction, shield_ticks| {
            Some(Event::Strike(Area {
                reach,
                height: if arc == 100. { 6. } else { 5. },
                arc,
                base,
                fraction,
                shield_ticks,
                stun_ticks: 0,
                lift: 0.,
            }))
        };
        let event = match (self.clip, self.age) {
            (Left, 19) | (Right, 22) => strike(5.85, 80., 16., 0., 80),
            (StrongRight, 1..=23) | (StrongLeft, 1..=28) => Some(Event::Pull),
            (StrongRight, 29) | (StrongLeft, 34) => strike(5.15, 70., 16., 0.05, 100),
            (Uppercut | RageUppercut, 27) => Some(Event::Strike(Area {
                reach: 6.25,
                height: 7.,
                arc: 60.,
                base: 16. * 1.4,
                fraction: 0.1,
                shield_ticks: 150,
                stun_ticks: 60,
                lift: 0.5,
            })),
            (Uppercut | RageUppercut, 54) => Some(Event::Volley),
            (RageUppercut, 84) => strike(5.5, 120., 16. * 1.2, 0.08, 100),
            (Burst, 15) => Some(Event::BurstParticles),
            (Burst, 27) => strike(7.5, 100., 16., 0.06, 0),
            (Stomp, 32) | (RageStomp, 32 | 53 | 62) => Some(Event::StompRunes),
            (Destruction, 39) => strike(5., 360., 16. * 1.1, 0., 150),
            (Fallen, 50) => Some(Event::LandSound),
            (Fallen, 100) => Some(Event::TeleportSound),
            (Fallen, 196) => Some(Event::Reward {
                disc: draw(10) == 0,
            }),
            _ => None,
        };
        if self.age == self.clip.duration() {
            self.start(if self.clip == Fallen { Complete } else { Idle });
        }
        Ok(event)
    }
}

impl Fight {
    /// The engine owns armor, invulnerability frames, healing and final health.
    pub fn sync_health(&mut self, hp: f32) -> bool {
        if !hp.is_finite() || self.boss.health() == 0. && hp > 0. {
            return false;
        }
        let alive = self.boss.health() > 0.;
        self.boss.sync_health(hp);
        if alive && self.boss.health() == 0. {
            self.start(Fallen);
        }
        true
    }
}
