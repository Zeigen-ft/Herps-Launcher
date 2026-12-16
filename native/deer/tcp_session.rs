// Staged inside net::tests. Uses real server and client connection loops with
// small synthetic resources, so a game installation is unnecessary.
#[test]
fn negotiated_mobs_reach_two_matching_clients_and_a_reconnect() {
    use crate::{
        herps_deer_network::{self as preview, CORAL, DEER, GIDDY, GIDDY_WIRE_TYPE, WIRE_TYPE},
        lan::{Lan, NetConfig, NetEvent, data::SyncData},
    };
    use std::time::Instant;

    let root = std::env::temp_dir().join(format!("herps-preview-net-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(&root).unwrap();
    let cleanup = crate::net::tests::HerpsNetFixture(root.clone());
    for member in [
        "data/cataclysm/loot_table/entities/netherite_monstrosity.json",
        "data/cataclysm/loot_table/entities/ignis.json",
        "data/cataclysm/loot_table/entities/the_harbinger.json",
        "data/cataclysm/loot_table/entities/the_leviathan.json",
        "data/cataclysm/loot_table/entities/ancient_remnant.json",
        "data/cataclysm/loot_table/entities/maledictus.json",
        "data/cataclysm/loot_table/entities/scylla.json",
        crate::content_identity::MARKER,
        "data/cataclysm/loot_table/entities/coral_golem.json",
        "data/cataclysm/horizon/item/gauntlet_of_guard.json",
        "data/cataclysm/horizon/item/music_disc_ender_guardian.json",
        "data/stalwart_dungeons/loot_table/entities/reinforced_blaze.json",
        "data/adventurez/loot_table/entities/deer.json",
        "data/stalwart_dungeons/loot_table/entities/giddy_blaze.json",
    ] {
        let path = root.join(member);
        std::fs::create_dir_all(path.parent().unwrap()).unwrap();
        std::fs::write(path, b"{}").unwrap();
    }
    std::fs::write(root.join("facts.json"), b"{\"states\":[]}").unwrap();
    assert_eq!(preview::active(&root) & preview::BOSSES, 0, "older layout must not enable bosses");
    let stun = root.join("data/cataclysm/horizon/mob_effect/stun.json");
    std::fs::create_dir_all(stun.parent().unwrap()).unwrap();
    std::fs::write(stun, br#"{"category":"harmful","color":16747520}"#).unwrap();
    assert_ne!(preview::active(&root) & preview::BOSSES, 0);
    let mut sync = SyncData::empty();
    sync.content_identity = Some(crate::content_identity::identity(&root).unwrap());
    sync.preview_features = DEER | GIDDY | CORAL | preview::REINFORCED | preview::BOSSES;
    let host = Lan::start_with(
        Arc::new(sync),
        NetConfig {
            bind: Some(std::net::Ipv4Addr::LOCALHOST.into()),
            announce: false,
            ..NetConfig::lan(0, "Herps network test".into(), 8)
        },
    )
    .unwrap();
    let connect = |name: &str, resources: PathBuf| {
        Session::connect(
            &format!("127.0.0.1:{}", host.port),
            name,
            None,
            cfg::ClientInformation::new(8),
            Arc::new(Language::new()),
            resources,
        )
    };
    let rejected = connect("MissingPacks", root.join("missing"));
    let deadline = Instant::now() + Duration::from_secs(10);
    loop {
        match rejected
            .events
            .recv_timeout(deadline.saturating_duration_since(Instant::now()))
            .unwrap()
        {
            Event::Disconnected { reason, .. } => {
                assert!(reason.contains(preview::MISMATCH), "{reason}");
                break;
            }
            Event::Joined { .. } => panic!("peer without preview packs joined"),
            _ => {}
        }
    }
    let join = |name: &str| {
        let session = connect(name, root.clone());
        let deadline = Instant::now() + Duration::from_secs(10);
        loop {
            match session
                .events
                .recv_timeout(deadline.saturating_duration_since(Instant::now()))
                .unwrap()
            {
                Event::Joined {
                    preview_features,
                    uuid,
                    ..
                } => {
                    assert_eq!(preview_features, DEER | GIDDY | CORAL | preview::REINFORCED | preview::BOSSES);
                    assert_eq!(uuid, offline_uuid(name));
                    break;
                }
                Event::Disconnected { reason, .. } => panic!("preview login failed: {reason}"),
                _ => {}
            }
        }
        loop {
            if let Some(player) = host.poll().into_iter().find_map(|event| match event {
                NetEvent::Joined(player) if player.name == name => Some(player),
                _ => None,
            }) {
                return (session, player.sender, player.conn);
            }
            assert!(Instant::now() < deadline);
            std::thread::sleep(Duration::from_millis(1));
        }
    };
    let assert_pair = |session: &Session, sender: &crate::lan::conn::PlayerSender| {
        for (kind, name) in [
            (preview::CORAL_WIRE_TYPE, preview::CORAL_ID),
            (preview::REINFORCED_WIRE_TYPE, preview::REINFORCED_ID),
            (WIRE_TYPE, preview::ID),
            (GIDDY_WIRE_TYPE, preview::GIDDY_ID),
        ].into_iter().chain(crate::mobs::herps_bosses::boss::REGISTRY.iter().map(|p| (preview::boss_wire(p.id).unwrap(),p.id))) {
            let packet = play::Clientbound::AddEntity(play::AddEntity {
                id: 17,
                uuid: 132,
                kind,
                position: [3.5, 80., 9.5],
                velocity: [0.; 3],
                pitch: 0,
                yaw: 0,
                head_yaw: 0,
                data: 0,
            });
            let started = Instant::now();
            sender.send_many([packet.encode()]);
            let deadline = Instant::now() + Duration::from_secs(10);
            loop {
                let event = session
                    .events
                    .recv_timeout(deadline.saturating_duration_since(Instant::now()))
                    .unwrap();
                match event {
                    Event::Packet(packet) => {
                        if let play::Clientbound::AddEntity(spawn) = *packet {
                            assert_eq!(
                                preview::wire_name(spawn.kind, DEER | GIDDY | CORAL | preview::REINFORCED | preview::BOSSES),
                                Some(name)
                            );
                            assert_eq!(spawn.id, 17);
                            assert_eq!(spawn.uuid, 132);
                            eprintln!("herps_loopback_us {} {}", name, started.elapsed().as_micros());
                            assert_eq!(spawn.position, [3.5, 80., 9.5]);
                            break;
                        }
                    }
                    Event::Disconnected { reason, .. } => panic!("preview session ended: {reason}"),
                    _ => {}
                }
            }
            use crate::mobs::herps_bosses as bosses;
            use horizon_protocol::entity_data::{Value, serializer};
            if let Some(i) = bosses::boss::REGISTRY.iter().position(|p| p.id == name) {
                let (host, mut guest) = bosses::network_pair(i);
                let active = bosses::boss_metadata(&host);
                assert!(active >= 4096);
                for expected in [active, 0] {
                    sender.send_many([play::Clientbound::SetEntityData(play::SetEntityData {
                        id: 17,
                        values: vec![(16, serializer::INT, Value::Int(expected))],
                    }).encode()]);
                    loop {
                        match session.events.recv_timeout(deadline.saturating_duration_since(Instant::now())).unwrap() {
                            Event::Packet(packet) => {
                                if let play::Clientbound::SetEntityData(d) = *packet && d.id == 17 {
                                    let [(16, serializer::INT, Value::Int(raw))] = d.values.as_slice() else {
                                        panic!("wrong boss metadata field");
                                    };
                                    assert_eq!(*raw, expected);
                                    bosses::receive_metadata(&mut guest, *raw);
                                    assert_eq!(bosses::boss_metadata(&guest), expected);
                                    if expected != 0 {
                                        assert_eq!(bosses::title(&guest), bosses::title(&host));
                                        assert_eq!(bosses::pose_code(&guest), bosses::pose_code(&host));
                                    } else {
                                        assert!(!bosses::title(&guest).contains('·'));
                                    }
                                    break;
                                }
                            }
                            Event::Disconnected {reason,..} => panic!("boss sync disconnected: {reason}"),
                            _ => {}
                        }
                    }
                }
                eprintln!("boss_action_reset {name}");
            }
        }
    };
    let check_click = |session: &Session, conn:u32, revision:u8| {
        let data=vec![0,revision,6,0,0,0,10,0];
        session.send(play::Serverbound::CustomPayload(cfg::CustomPayload{
            channel:"herps:accessory_v1".into(),data:data.clone(),
        }));
        let deadline=Instant::now()+Duration::from_secs(10);
        loop {
            for event in host.poll() {
                if let NetEvent::Packet(id,packet,_) = event
                    && let play::Serverbound::CustomPayload(p) = *packet
                    && p.channel=="herps:accessory_v1" {
                    assert_eq!(id,conn);
                    assert_eq!(p.data,data);
                    eprintln!("accessory_intent revision={revision} matched sender");
                    return;
                }
            }
            assert!(Instant::now()<deadline,"accessory intent not delivered");
            std::thread::sleep(Duration::from_millis(1));
        }
    };
    let first = join("FirstPreview");
    assert_pair(&first.0, &first.1);
    let second = join("LatePreview");
    assert_pair(&second.0, &second.1);
    check_click(&first.0,first.2,1);
    check_click(&second.0,second.2,2);
    let previous = second.2;
    drop(second);
    let reconnected = join("LatePreview");
    assert_ne!(previous,reconnected.2);
    check_click(&reconnected.0,reconnected.2,3);
    check_click(&first.0,first.2,4);
    assert_pair(&reconnected.0, &reconnected.1);
    assert_pair(&first.0, &first.1);
    drop((first, reconnected, rejected, host, cleanup));
}

struct HerpsNetFixture(PathBuf);
impl Drop for HerpsNetFixture {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}
