//! Keep input suppression separate from physics. A stun must not erase launch velocity.
use super::{Game, Modifier, PlayerEffects};
use horizon_protocol::packets::play::Serverbound as S;

pub(in crate::game) const ID: &str = "cataclysm:stun";
pub(in crate::game) fn active(effects: &PlayerEffects) -> bool {
    effects.get(ID).is_some_and(|e| e.duration != 0)
}
pub(in crate::game) fn modifiers(effects: &PlayerEffects, out: &mut Vec<Modifier>) -> bool {
    if !active(effects) {
        return false;
    }
    out.push((
        "minecraft:movement_speed",
        "cataclysm:stun_speed",
        -0.5,
        "add_value",
    ));
    true
}

#[derive(Debug, PartialEq)]
pub(in crate::game) enum Decision {
    Pass,
    Cancel,
    Acknowledge(i32),
}

// Acknowledging a rejected prediction lets the guest restore the server block.
// Abort-dig, chat, movement and ordinary inventory operations must still pass.
pub(in crate::game) fn input(effects: &PlayerEffects, packet: &S) -> Decision {
    use Decision::*;
    if !active(effects) {
        return Pass;
    }
    match packet {
        S::PlayerAction(a) => match a.action {
            0 | 3 => Acknowledge(a.sequence),
            6 | 8 => Cancel,
            _ => Pass,
        },
        S::UseItemOn(p) => Acknowledge(p.sequence),
        S::UseItem(p) => Acknowledge(p.sequence),
        S::Attack(_) | S::Interact(_) | S::Punch(_) => Cancel,
        _ => Pass,
    }
}

impl Game<'_> {
    pub(in crate::game) fn interrupt_stun(&mut self) {
        self.using = None;
        // Only mining and using are swapped by enter_guest. The queued mouse
        // clicks and prediction controller still belong to the local host.
        if self.lan_acting.is_some() {
            self.mining = None;
        } else {
            self.stop_mining();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use Decision::*;
    use horizon_client::effects::EffectInstance;
    use horizon_protocol::packets::play;
    fn stunned() -> PlayerEffects {
        super::super::register_test_effects();
        let mut effects = PlayerEffects::default();
        effects.add(EffectInstance::new(ID, 60, 0));
        effects
    }

    #[test]
    fn saved_stun_blocks_exactly_the_remaining_ticks() {
        let mut e = stunned();
        for _ in 0..19 {
            e.tick();
        }
        let mut e = PlayerEffects::from_saved(&e.saved());
        let attack = S::Attack(play::Attack { id: 8 });
        for _ in 0..41 {
            let mut out = vec![];
            assert!(modifiers(&e, &mut out));
            assert_eq!(
                out,
                vec![(
                    "minecraft:movement_speed",
                    "cataclysm:stun_speed",
                    -0.5,
                    "add_value"
                )]
            );
            assert_eq!(input(&e, &attack), Cancel);
            e.tick();
        }
        let mut out = vec![];
        assert!(!modifiers(&e, &mut out));
        assert!(out.is_empty());
        assert_eq!(input(&e, &attack), Pass);
    }
    #[test]
    fn milk_clears_stun_and_retains_sickness_after_reload() {
        let mut e = stunned();
        e.add(EffectInstance::new("cataclysm:ghost_sickness", 500, 0));
        super::super::cursium::cleanse(&mut e);
        let e = PlayerEffects::from_saved(&e.saved());
        assert!(!active(&e));
        assert_eq!(e.get("cataclysm:ghost_sickness").unwrap().duration, 500);
    }
    #[test]
    fn rejected_guest_predictions_are_acknowledged() {
        let e = stunned();
        for action in 0..=8 {
            let packet = S::PlayerAction(play::PlayerAction {
                action,
                pos: [1, 2, 3],
                direction: 1,
                sequence: 77,
            });
            let expected = match action {
                0 | 3 => Acknowledge(77),
                6 | 8 => Cancel,
                _ => Pass,
            };
            assert_eq!(input(&e, &packet), expected);
            assert_eq!(input(&PlayerEffects::default(), &packet), Pass);
        }
        let item = S::UseItem(play::UseItem {
            hand: 0,
            sequence: 123,
            yaw: 0.,
            pitch: 0.,
        });
        let block = S::UseItemOn(play::UseItemOn {
            hand: 1,
            pos: [1, 64, 1],
            face: 1,
            cursor: [0.5, 1., 0.],
            inside: false,
            world_border: false,
            sequence: 124,
        });
        let interact = S::Interact(play::Interact {
            id: 9,
            hand: 0,
            location: [0.; 3],
            secondary: false,
        });
        assert_eq!(input(&e, &item), Acknowledge(123));
        assert_eq!(input(&e, &block), Acknowledge(124));
        assert_eq!(input(&e, &interact), Cancel);
        assert_eq!(
            input(&e, &S::SetCarriedItem(play::SetCarriedItem { slot: 1 })),
            Pass
        );
    }
    #[test]
    fn client_zero_duration_does_not_hold_input_until_removal() {
        let mut e = stunned();
        for _ in 0..60 {
            e.list[0].tick_client();
        }
        assert!(!active(&e));
        e.list[0].duration = -1;
        assert!(active(&e));
    }
}

// A shield may already have a cooldown from a different source. Publish
// only the duration actually installed by this Guardian block.
pub(in crate::game) fn shield_update(
    duration: Option<u16>,
    scale: f32,
    installed: u32,
) -> Option<i32> {
    let expected = ((f32::from(duration?) / 20.) * scale * 20.).round() as u32;
    (expected > 0 && installed == expected)
        .then(|| i32::try_from(installed).ok())
        .flatten()
}
#[test]
fn guardian_shield_groups_expire_on_the_same_tick_after_packet_roundtrip() {
    use horizon_client::cooldowns::Cooldowns;
    use horizon_protocol::{
        connection::{Connection, Pipe},
        packets::play::{Clientbound as C, Cooldown},
    };
    for (ticks, scale, installed) in [(80, 1., 80), (100, 1., 100), (150, 1., 150), (150, 0.5, 75)]
    {
        let duration = shield_update(Some(ticks), scale, installed).unwrap();
        let (a, b) = Pipe::pair();
        let mut sender = Connection::local(a);
        let mut receiver = Connection::local(b);
        sender
            .send(
                &C::Cooldown(Cooldown {
                    group: "minecraft:shield".into(),
                    duration,
                })
                .encode(),
            )
            .unwrap();
        let (kind, data) = receiver.recv().unwrap();
        let C::Cooldown(packet) = C::decode(kind, &data).unwrap() else {
            panic!()
        };
        let mut timers = Cooldowns::default();
        timers.add(packet.group.into(), packet.duration);
        for _ in 1..installed {
            assert!(timers.tick().is_empty());
            assert!(timers.is_on_cooldown("minecraft:shield"));
        }
        assert_eq!(timers.tick().len(), 1);
        assert!(!timers.is_on_cooldown("minecraft:shield"));
    }
    assert_eq!(shield_update(None, 1., 100), None);
    assert_eq!(shield_update(Some(0), 1., 80), None);
    assert_eq!(shield_update(Some(150), 0., 0), None);
    assert_eq!(shield_update(Some(150), 1., 80), None);
}
