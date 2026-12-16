//! Read-only Coral playback for one tracked entity. Discard on despawn.
//! Metadata must be timestamped by the host snapshot clock, never the local render clock.
use crate::controller::Controller;
use herps_compat::animation::{Controls, Player, Rig, State};
use std::sync::Arc;

pub struct Observer {
    rig: Arc<Rig>,
    player: Option<Player>,
    clock: Option<u64>,
    origin: u64,
    duration: u64,
}

impl Observer {
    pub fn new(rig: Arc<Rig>) -> Self {
        Self {
            rig,
            player: None,
            clock: None,
            origin: 0,
            duration: 0,
        }
    }

    /// Accept existing frame metadata only. Cooldown bits are server-private.
    /// A new observer consumes historical events silently on its first snapshot.
    pub fn receive(
        &mut self,
        tick: u64,
        frame: i32,
        mut emit: impl FnMut(&str),
    ) -> Result<bool, &'static str> {
        if self.clock.is_some_and(|last| tick <= last) {
            return Ok(false);
        }
        let state = Controller::decode(frame)
            .filter(|c| c.frame() == frame)
            .ok_or("bad frame")?;
        if let Some((name, length)) = state.clip_info() {
            let age = (frame & 255) as u64;
            let origin = tick.checked_sub(age).ok_or("frame predates clock")?;
            let clip = self.rig.clip(name).ok_or("missing clip")?;
            let next = State {
                clip,
                start: 0.,
                sequence: tick,
            };
            let mut resumed = self.clock.is_none();
            if let Some(player) = self.player.as_mut() {
                if self.duration == 0 || self.origin != origin || player.snapshot().clip != clip {
                    if !player.transition(next, 0.) {
                        return Err("transition");
                    }
                    resumed = age > 0;
                }
            } else {
                self.player = Some(Player::new(self.rig.clone(), next).ok_or("invalid player")?);
                resumed |= age > 0;
            }
            self.origin = origin;
            self.duration = length.into();
            self.player
                .as_mut()
                .unwrap()
                .advance(age as f64 / 20., |event| {
                    if !resumed {
                        emit(event)
                    }
                });
        } else {
            self.duration = 0;
        }
        self.clock = Some(tick);
        Ok(true)
    }

    /// Borrow the sampler's scratch output without allocating a second pose.
    pub fn sample(
        &mut self,
        tick: u64,
        partial: f64,
        distance: f32,
        limit: f32,
        controls: &Controls,
        mut bone: impl FnMut(usize, [f32; 16]),
    ) -> bool {
        if !(0.0..1.0).contains(&partial)
            || self.clock.is_none_or(|last| tick < last)
            || self.duration == 0
            || tick - self.origin >= self.duration
        {
            return false;
        }
        let seconds = ((tick - self.origin) as f64 + partial) / 20.;
        let Some(pose) = self
            .player
            .as_mut()
            .unwrap()
            .pose(seconds, distance, limit, controls)
        else {
            return false;
        };
        for (i, m) in pose.iter().enumerate() {
            bone(i, m.to_cols_array());
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn observer() -> Observer {
        let data=br#"{"schema":2,"bones":[{"name":"base","pivot":[0,0,0],"rotation":[0,0,0]}],"clips":[{"name":"smash","seconds":1.15,"loop":false,"tracks":[],"events":[[0.25,"splash"]]}]}"#;
        Observer::new(Arc::new(Rig::decode(data).unwrap()))
    }
    #[test]
    fn join_seek_and_stale_snapshots() {
        let mut live = observer();
        let mut events = 0;
        for (t, frame) in [(100, 0x200), (105, 0x205), (106, 0x206)] {
            assert_eq!(live.receive(t, frame, |_| events += 1), Ok(true));
        }
        assert_eq!(events, 1);
        let mut late = observer();
        assert_eq!(late.receive(106, 0x206, |_| panic!()), Ok(true));
        assert_eq!(late.receive(105, 0x205, |_| panic!()), Ok(false));
        assert!(late.receive(107, 0x10207, |_| panic!()).is_err());
        assert!(late.receive(107, 0x300, |_| panic!()).is_err());
        assert!(!late.sample(107, 0., 81., 80., &Controls::default(), |_, _| panic!()));
        assert!(
            late.sample(107, 0.5, 0., 80., &Controls::default(), |_, m| assert!(
                m.iter().all(|v| v.is_finite())
            ))
        );
        assert!(!late.sample(123, 0., 0., 80., &Controls::default(), |_, _| panic!()));
        assert_eq!(late.receive(123, 0, |_| panic!()), Ok(true));
        assert_eq!(late.receive(124, 0x200, |_| panic!()), Ok(true));
        assert_eq!(late.receive(129, 0x205, |_| events += 1), Ok(true));
        assert_eq!(events, 2);
    }
    #[test]
    fn lionfish_partial_tick_and_reconnect() {
        let data = br#"{"schema":2,"bones":[{"name":"base","pivot":[0,0,0],"rotation":[0,0,0]}],
        "clips":[{"name":"smash","seconds":1.15,"loop":false,"interpolation":"sine_out",
        "tracks":[{"bone":"base","translation":[{"time":0,"value":[0,0,0]},
        {"time":0.5,"value":[1,0,0]}]}]}]}"#;
        let rig = Arc::new(Rig::decode(data).unwrap());
        for age in 0..=10 {
            let mut late = Observer::new(rig.clone());
            late.receive(100 + age, 0x200 + age as i32, |_| panic!())
                .unwrap();
            for partial in [0., 0.25, 0.5, 0.75] {
                let fraction = ((age as f64 + partial) / 10.).min(1.);
                let expected = (fraction * std::f64::consts::FRAC_PI_2).sin();
                let mut x = f64::NAN;
                assert!(
                    late.sample(100 + age, partial, 0., 80., &Controls::default(), |_, m| {
                        x = m[12] as f64
                    })
                );
                assert!((expected - x).abs() < 1e-6);
            }
        }
    }
}
