// Included inside Horizon's lan::entity::tests, using its real entity tracker.
#[test]
fn herps_deer_pairs_with_two_clients_and_reconnects() {
    use crate::herps_deer_network::{DEER, ID, WIRE_TYPE, wire_name};
    let mut level = Entities::default();
    let mut clients = Clients::new();
    let mut deer = state(0.);
    deer.kind = ID.to_owned();
    let verify = |packet: &[u8]| {
        let event = play::Clientbound::decode(i32::from(packet[0]), &packet[1..]).unwrap();
        let play::Clientbound::AddEntity(spawn) = event else {
            panic!("missing spawn");
        };
        assert_eq!(spawn.id, deer.id);
        assert_eq!(spawn.kind, WIRE_TYPE);
        assert_eq!(spawn.data, 0);
        assert_eq!(wire_name(spawn.kind, DEER), Some(ID));
        assert_eq!(wire_name(spawn.kind, 0), None);
    };
    clients.tick(&mut level, &[&deer]);
    verify(&clients.out[0][0]);
    verify(&clients.out[1][0]);
    assert!(clients.trackers[1].forget(deer.id));
    clients.tick(&mut level, &[&deer]);
    verify(&clients.out[1][0]);
}

#[test]
fn coral_attack_frames_pair_change_reconnect_and_clear() {
    use crate::herps_deer_network::{CORAL_ID, CORAL_WIRE_TYPE};
    let mut level = Entities::default();
    let mut clients = Clients::new();
    let mut mob = state(0.);
    mob.kind = CORAL_ID.into();
    mob.defaults = vec![(16, serializer::INT, Value::Int(0))];
    for frame in [0x315, 0x316, 0x317, 0] {
        if frame == 0x317 {
            assert!(clients.trackers[1].forget(mob.id));
        }
        mob.meta = if frame == 0 {
            vec![]
        } else {
            vec![(16, serializer::INT, Value::Int(frame))]
        };
        clients.tick(&mut level, &[&mob]);
        for (i, packets) in clients.out.iter().enumerate() {
            let mut received = Vec::new();
            let mut spawned = false;
            for packet in packets {
                match play::Clientbound::decode(i32::from(packet[0]), &packet[1..]).unwrap() {
                    play::Clientbound::AddEntity(e) => {
                        assert_eq!(e.kind, CORAL_WIRE_TYPE);
                        spawned = true;
                    }
                    play::Clientbound::SetEntityData(d) => received.extend(d.values),
                    _ => {}
                }
            }
            assert_eq!(spawned, frame == 0x315 || (frame == 0x317 && i == 1));
            assert!(
                received.contains(&(16, serializer::INT, Value::Int(frame))),
                "{i} {frame}: {received:?}"
            );
        }
    }
}
