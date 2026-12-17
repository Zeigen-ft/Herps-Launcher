        // Saturate all three receive channels. Deliver real use/break packets
        // upstream while columns wait downstream. This fixture has no World.
        for (session, player) in &clients {
            player.send_many((0..64).flat_map(|_| [column.clone(), forget.clone()]));
            for sequence in 1..=12 {
                let packet = if sequence % 2 == 1 {
                    play::Serverbound::UseItemOn(play::UseItemOn {
                        hand: 0, pos: [1, 64, 0], face: 1, cursor: [0.5; 3],
                        inside: false, world_border: false, sequence,
                    })
                } else {
                    play::Serverbound::PlayerAction(play::PlayerAction {
                        action: 0, pos: [1, 64, 0], direction: 1, sequence,
                    })
                };
                session.send(packet);
            }
        }
        let mut counters = std::collections::BTreeMap::new();
        let deadline = Instant::now() + Duration::from_secs(15);
        while counters.values().copied().sum::<i32>() < 36 {
            for event in host.poll() {
                if let NetEvent::Packet(conn, p, _) = event {
                    let seq = match *p {
                        play::Serverbound::UseItemOn(a) => a.sequence,
                        play::Serverbound::PlayerAction(a) => a.sequence,
                        _ => continue,
                    };
                    let last = counters.entry(conn).or_insert(0);
                    assert_eq!(seq, *last + 1);
                    *last = seq;
                }
            }
            assert!(Instant::now() < deadline);
            std::thread::yield_now();
        }
        assert_eq!(counters.len(), 3);
        for (session, _) in &clients {
            let mut count = 0;
            while count < 128 {
                for ev in session.poll_limit(32) {
                    if let Event::Packet(p) = ev {
                        match *p {
                            C::LevelChunkWithLight(c) => {
                                assert_eq!(count % 2, 0);
                                assert_eq!(c.chunk.sections(24, 16, 2).unwrap().len(), 24);
                            }
                            C::ForgetLevelChunk(_) => assert_eq!(count % 2, 1),
                            _ => continue,
                        }
                        count += 1;
                    }
                }
                assert!(Instant::now() < deadline);
                std::thread::yield_now();
            }
            assert_eq!(count, 128);
        }
