//! Cataclysm 3.33 Coral Golem server simulation, one step per game tick.
//! Target delta is target position minus golem position. None means no living target.
#[derive(Clone, Copy, Debug)]
pub struct Target {
    pub delta: [f64; 3],
    pub grounded: bool,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Attack {
    Leap,
    Smash,
    Left,
    Right,
}

impl Attack {
    pub fn clip(self) -> (&'static str, u16) {
        match self {
            Self::Leap => ("leap", 100),
            Self::Smash => ("smash", 23),
            Self::Left => ("left_smash", 36),
            Self::Right => ("right_smash", 36),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Event {
    SetVelocity([f64; 3]),
    // Inflate the golem AABB, excluding self, allies and other Coral Golems.
    Quake { inflate: f64, bonus_bound: u32 },
}

/// Resolve one eligible victim already inside the expanded collision box.
/// dx and dz are victim minus attacker. Roll independently for each victim.
pub fn impact(
    dx: f64,
    dz: f64,
    base_damage: f32,
    bonus_bound: u32,
    mut roll: impl FnMut(u32) -> u32,
) -> (f32, [f64; 3]) {
    let squared = (dx * dx + dz * dz).max(0.001);
    (
        base_damage + roll(bonus_bound) as f32,
        [2. * dx / squared, 0.5, 2. * dz / squared],
    )
}

#[derive(Default, Clone, Copy, Debug, PartialEq)]
pub struct Controller {
    active: Option<Attack>,
    tick: u16,
    cooldown: u16,
}

impl Controller {
    /// Low byte is the tick, next byte the clip, then server-only cooldown.
    pub fn frame(&self) -> i32 {
        let clip = match self.active {
            None => 0,
            Some(Attack::Leap) => 1,
            Some(Attack::Smash) => 2,
            Some(Attack::Left) => 3,
            Some(Attack::Right) => 4,
        };
        (clip << 8) | i32::from(self.tick)
    }

    pub fn saved(&self) -> i32 {
        self.frame() | (i32::from(self.cooldown) << 16)
    }

    pub fn decode(raw: i32) -> Option<Self> {
        let cooldown = u16::try_from(raw >> 16).ok()?;
        let tick = (raw & 255) as u16;
        let active = match (raw >> 8) & 255 {
            0 if tick == 0 => None,
            1 => Some(Attack::Leap),
            2 => Some(Attack::Smash),
            3 => Some(Attack::Left),
            4 => Some(Attack::Right),
            _ => return None,
        };
        (cooldown <= 160 && active.is_none_or(|a| tick < a.clip().1)).then_some(Self {
            active,
            tick,
            cooldown,
        })
    }
    pub fn quake(&self) -> Option<Event> {
        match (self.active?, self.tick) {
            (Attack::Smash, 2) => Some(Event::Quake {
                inflate: 4.,
                bonus_bound: 4,
            }),
            (Attack::Left | Attack::Right, 16) => Some(Event::Quake {
                inflate: 3.,
                bonus_bound: 2,
            }),
            _ => None,
        }
    }

    pub fn can_leap(&self) -> bool {
        self.active.is_none() && self.cooldown <= 1
    }

    /// The same clip bounds drive server expiry and observer culling.
    pub fn clip_info(&self) -> Option<(&'static str, u16)> {
        self.active.map(Attack::clip)
    }

    pub fn pose(&self) -> (Option<&'static str>, f32) {
        (self.active.map(|a| a.clip().0), self.tick as f32 / 20.)
    }

    // roll(n) must produce a uniform integer in 0..n. Only the server rolls.
    pub fn step(
        &mut self,
        target: Option<Target>,
        grounded: bool,
        swimming: bool,
        ai: bool,
        mut roll: impl FnMut(u32) -> u32,
    ) -> Option<Event> {
        self.cooldown = self.cooldown.saturating_sub(1);
        if let Some(attack) = self.active {
            self.tick += 1;
            match (attack, self.tick) {
                (Attack::Leap, 22) => {
                    let [x, y, z] = target.map_or([0.; 3], |t| t.delta);
                    return Some(Event::SetVelocity([
                        x * 0.15,
                        0.75 + (y * 0.05).clamp(0., 10.),
                        z * 0.15,
                    ]));
                }
                (Attack::Leap, 23..) if grounded => {
                    self.active = Some(Attack::Smash);
                    self.tick = 0;
                }
                _ if self.quake().is_some() => return self.quake(),
                _ if self.tick >= attack.clip().1 => {
                    self.active = None;
                    self.tick = 0;
                }
                _ => {}
            }
            return None;
        }
        let t = target?;
        if !ai {
            return None;
        }
        let [x, y, z] = t.delta;
        let d2 = x * x + y * y + z * z;
        if !swimming && self.cooldown == 0 && t.grounded && roll(25) == 0 && d2 <= 225. {
            self.cooldown = 160;
            self.active = Some(Attack::Leap);
        } else if d2 < 3.75 * 3.75 {
            self.active = Some(if roll(2) == 0 {
                Attack::Right
            } else {
                Attack::Left
            });
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn validate_save_and_wire_frames() {
        for bad in [-1, 1, 0x164, 0x217, 0x324, 0x424, 0x500, 161 << 16] {
            assert!(Controller::decode(bad).is_none());
        }
        let mut state = Controller::default();
        for i in 0..165 {
            state.step(at(9.), i >= 32, false, true, |_| 0);
            assert_eq!(state.can_leap(), i == 159);
            assert_eq!(Controller::decode(state.saved()), Some(state));
            assert_eq!(
                Controller::decode(state.frame()).unwrap().pose(),
                state.pose()
            );
        }
    }
    #[test]
    fn impact_bounds_and_coincident_positions() {
        assert_eq!(impact(0., 0., 11., 2, |n| n - 1), (12., [0., 0.5, 0.]));
        assert_eq!(impact(2., 0., 11., 4, |n| n - 1), (14., [1., 0.5, 0.]));
        assert_eq!(impact(0., -4., 11., 4, |_| 0), (11., [0., 0.5, -0.5]));
    }

    fn at(x: f64) -> Option<Target> {
        Some(Target {
            delta: [x, 0., 0.],
            grounded: true,
        })
    }
    #[test]
    fn melee_boundary_and_one_hit_per_swing() {
        for (side, name) in [(0, "right_smash"), (1, "left_smash")] {
            let mut c = Controller::default();
            c.step(at(3.75), true, true, true, |_| panic!());
            assert_eq!(c.pose().0, None);
            c.step(at(3.), true, true, true, |n| {
                assert_eq!(n, 2);
                side
            });
            assert_eq!(c.pose().0, Some(name));
            for tick in 1..=36 {
                assert_eq!(
                    c.step(None, true, false, true, |_| panic!()),
                    (tick == 16).then_some(Event::Quake {
                        inflate: 3.,
                        bonus_bound: 2
                    })
                );
            }
            assert_eq!(c.pose().0, None);
        }
    }
    #[test]
    fn leap_landing_and_cooldown() {
        let mut c = Controller::default();
        c.step(at(15.01), true, false, true, |_| 0);
        assert_eq!(c.pose().0, None);
        c.step(at(15.), true, false, true, |_| 0);
        for tick in 1..160 {
            let e = c.step(at(10.), tick >= 30, false, true, |_| panic!());
            assert_eq!(
                e,
                match tick {
                    22 => Some(Event::SetVelocity([1.5, 0.75, 0.])),
                    32 => Some(Event::Quake {
                        inflate: 4.,
                        bonus_bound: 4
                    }),
                    _ => None,
                }
            );
        }
        c.step(at(15.), true, false, true, |_| 0);
        assert_eq!(c.pose().0, Some("leap"));
    }
    #[test]
    fn target_lost_before_takeoff_and_no_landing() {
        let mut c = Controller::default();
        c.step(at(10.), true, false, true, |_| 0);
        for tick in 1..=100 {
            assert_eq!(
                c.step(None, false, false, true, |_| panic!()),
                (tick == 22).then_some(Event::SetVelocity([0., 0.75, 0.]))
            );
        }
        assert_eq!(c.pose().0, None);
    }

    #[test]
    fn reload_and_reacquire_at_every_leap_boundary() {
        let mut c = Controller::default();
        c.step(at(10.), true, false, true, |_| 0);
        let mut hits = 0;
        for tick in 1..160 {
            let mut restored = Controller::decode(c.saved()).unwrap();
            let target = if tick < 22 { None } else { at(8.) };
            let event = c.step(target, tick >= 29, false, true, |_| panic!());
            assert_eq!(
                restored.step(target, tick >= 29, false, true, |_| panic!()),
                event
            );
            assert_eq!(c, restored);
            let observer = Controller::decode(c.frame()).unwrap();
            assert_eq!(observer.pose(), c.pose());
            if tick == 22 {
                assert_eq!(event, Some(Event::SetVelocity([1.2, 0.75, 0.])));
            }
            if matches!(event, Some(Event::Quake { .. })) {
                hits += 1;
                assert_eq!(tick, 31);
            }
        }
        assert_eq!(hits, 1);
        c.step(at(8.), true, false, true, |_| 0);
        assert_eq!(c.frame(), 0x100);
    }
}

#[cfg(test)]
mod replay {
    use super::*;

    #[test]
    fn every_interruption_preserves_one_landing_and_cooldown() {
        // A swimmer has no supported leap. On land the same roll initiates one.
        let far = Some(Target {
            delta: [9., 0., 0.],
            grounded: true,
        });
        let mut c = Controller::default();
        c.step(far, true, true, true, |_| panic!());
        assert_eq!(c.frame(), 0);
        c.step(far, true, false, true, |_| 0);
        let mut snapshots = vec![c.saved()];
        let mut events = vec![];
        for tick in 1..=160 {
            events.push(c.step(None, tick >= 30, false, false, |_| panic!()));
            snapshots.push(c.saved());
        }
        assert_eq!(events.iter().flatten().count(), 2);
        assert_eq!(events[21], Some(Event::SetVelocity([0., 0.75, 0.])));
        assert_eq!(
            events[31],
            Some(Event::Quake {
                inflate: 4.,
                bonus_bound: 4
            })
        );
        for cut in 0..=160 {
            let mut restored = Controller::decode(snapshots[cut]).unwrap();
            for next in cut..160 {
                assert_eq!(
                    restored.step(None, next + 1 >= 30, false, false, |_| panic!()),
                    events[next]
                );
                assert_eq!(restored.saved(), snapshots[next + 1]);
                // Joining guests see the pose but never the server cooldown.
                let observer = Controller::decode(restored.frame()).unwrap();
                assert_eq!(observer.pose(), restored.pose());
                assert_eq!(observer.cooldown, 0);
            }
            assert_eq!(restored.saved(), 0);
        }
    }
}
