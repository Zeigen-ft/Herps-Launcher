// Run in a disposable copy of the prepared engine, from its root:
// cat /path/to/tests/fixtures/chest_reply.rs >> crates/horizon-client/src/lan/containers.rs
// cargo test --locked --no-default-features -p horizon-client --lib chest_reply_does_not_wait_for_tick_end
// Keep the original source cache intact so its verification hash stays valid.

#[cfg(test)]
#[test]
fn chest_reply_does_not_wait_for_tick_end() {
    use crate::lan::{
        Holding, Joined, Lan, NetConfig, Out, PlayerSender, chunks::ChunkEncoder, data::SyncData,
        guest::Guest, hub::HubConfig,
    };
    use horizon_protocol::packets::configuration::ClientInformation;
    use std::sync::{Arc, mpsc::channel};
    let mut sync = SyncData::empty();
    sync.builtin=horizon_protocol::registry::Builtin::parse(r#"{"minecraft:menu":{"entries":{"minecraft:generic_9x3":{"protocol_id":0},"minecraft:generic_9x6":{"protocol_id":1}}}}"#).unwrap();
    let sync = Arc::new(sync);
    let lan = Lan::start_with(
        sync.clone(),
        NetConfig {
            listen: false,
            announce: false,
            ..NetConfig::lan(0, "test".into(), 8)
        },
    )
    .unwrap();
    let encoder = ChunkEncoder::new(
        vec![("minecraft:air".into(), false)],
        &sync.builtin,
        &[],
        &[],
    );
    let mut hub = Hub::new(
        lan,
        sync,
        encoder,
        HubConfig {
            allow_flight: true,
            default_game_mode: 0,
            guest_commands: false,
            force_game_mode: false,
            hardcore: false,
            view_distance: 3,
            simulation_distance: 3,
            dedicated: true,
            integrated: false,
            dimension: "minecraft:overworld".into(),
            seed: 0,
            max_players: 8,
            levels: Default::default(),
        },
    );
    let mut clients = vec![];
    for conn in [0, 1] {
        let (tx, rx) = channel();
        hub.guests.push(Guest::new(
            Joined {
                conn,
                uuid: conn.into(),
                name: format!("Guest{conn}"),
                properties: vec![],
                info: ClientInformation::new(8),
                brand: String::new(),
                sender: PlayerSender::new(tx, Arc::default()),
                latency: Arc::default(),
                address: "127.0.0.1:1".parse().unwrap(),
            },
            conn as i32 + 1,
            [0.; 3],
            3,
        ));
        clients.push(rx);
    }
    let _hold = Holding::start();
    for guest in &hub.guests {
        guest.sender.send(vec![123]);
    }
    for (i, rx) in clients.iter().enumerate() {
        let pos = (0, 64, 0);
        let size = 27 * (i + 1);
        let title = Tag::String("Chest".into());
        let slots = if i == 0 {
            Slots::Block(pos)
        } else {
            Slots::Double(pos, (1, 64, 0))
        };
        hub.open_container(
            i as u32,
            ["minecraft:generic_9x3", "minecraft:generic_9x6"][i],
            title.clone(),
            pos,
            slots,
            vec![None; size],
        );
        let Out::Packets(bytes) = rx.try_recv().expect("reply still waiting for tick end") else {
            panic!("expected batch")
        };
        let open = C::OpenScreen(play::OpenScreen {
            container: 1,
            menu: i as i32,
            title,
        })
        .encode();
        let contents = C::ContainerSetContent(play::ContainerSetContent {
            container: 1,
            state: 1,
            items: vec![None; size + 36],
            carried: None,
        })
        .encode();
        assert_eq!(bytes, vec![vec![123], open, contents]);
        if i == 0 {
            assert!(clients[1].try_recv().is_err());
        }
        hub.guests[i].sender.flush();
        assert!(rx.try_recv().is_err());
    }
}
