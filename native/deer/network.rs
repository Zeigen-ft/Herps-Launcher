//! Version negotiation for the opt-in native content previews.
use horizon_protocol::{
    connection::Connection,
    packets::login::{self, CustomQuery, CustomQueryAnswer},
};

pub const ID: &str = "adventurez:deer";
pub const WIRE_TYPE: i32 = i32::MAX;
pub const GIDDY_ID: &str = "stalwart_dungeons:giddy_blaze";
pub const GIDDY_WIRE_TYPE: i32 = i32::MAX - 1;
pub const DEER: u8 = 1;
pub const GIDDY: u8 = 2;
pub const CORAL_ID: &str = "cataclysm:coral_golem";
pub const CORAL_WIRE_TYPE: i32 = i32::MAX - 2;
pub const CORAL: u8 = 4;
pub const REINFORCED_ID: &str = "stalwart_dungeons:reinforced_blaze";
pub const REINFORCED_WIRE_TYPE: i32 = i32::MAX - 3;
pub const REINFORCED: u8 = 8;
pub const BOSSES: u8 = 16;
pub fn boss_wire(id: &str) -> Option<i32> {
    crate::mobs::herps_bosses::boss::REGISTRY
        .iter()
        .position(|p| p.id == id)
        .map(|i| i32::MAX - 4 - i as i32)
}
const SUPPORTED: u8 = BOSSES | DEER | GIDDY | CORAL | REINFORCED;
const CHANNEL: &str = "herps:deer_preview";
const TRANSACTION: i32 = 110_801;
pub const MISMATCH: &str = "Herps Round 19 requires a matching preview runtime and content packs.";

pub fn active(root: &std::path::Path) -> u8 {
    if !root.join(crate::content_identity::MARKER).is_file() {
        return 0;
    }
    let deer = root
        .join("data/adventurez/loot_table/entities/deer.json")
        .is_file();
    let giddy = root
        .join("data/stalwart_dungeons/loot_table/entities/giddy_blaze.json")
        .is_file();
    let coral = root
        .join("data/cataclysm/loot_table/entities/coral_golem.json")
        .is_file();
    let reinforced = giddy
        && root
            .join("data/stalwart_dungeons/loot_table/entities/reinforced_blaze.json")
            .is_file();
    let bosses = coral
        && root
            .join("data/cataclysm/horizon/mob_effect/stun.json")
            .is_file()
        && crate::mobs::herps_bosses::boss::REGISTRY
            .iter()
            .skip(1)
            .all(|p| {
                root.join(format!(
                    "data/cataclysm/loot_table/entities/{}.json",
                    p.id.trim_start_matches("cataclysm:")
                ))
                .is_file()
            })
        && ["gauntlet_of_guard", "music_disc_ender_guardian"]
            .iter()
            .all(|item| {
                root.join(format!("data/cataclysm/horizon/item/{item}.json"))
                    .is_file()
            });
    u8::from(bosses) * BOSSES
        | u8::from(reinforced) * REINFORCED
        | u8::from(coral) * CORAL
        | u8::from(deer) * DEER
        | u8::from(giddy) * GIDDY
}

// Keep the feature byte first for the entity decoder. The old one-byte
// handshake must fail in both directions even when pack locks match.
const ABI: &[u8] = b"herps-3.1-round19-v1";

fn handshake(features: u8) -> Vec<u8> {
    [&[features][..], ABI].concat()
}

pub fn client_reply(query: &CustomQuery, available: u8) -> Option<Vec<u8>> {
    let (&requested, abi) = query.data.split_first()?;
    (query.channel == CHANNEL
        && query.transaction == TRANSACTION
        && abi == ABI
        && requested != 0
        && requested & !(available & SUPPORTED) == 0)
        .then(|| handshake(requested))
}

fn server_query(features: u8) -> CustomQuery {
    CustomQuery {
        transaction: TRANSACTION,
        channel: CHANNEL.into(),
        data: handshake(features),
    }
}

fn accepted(answer: &CustomQueryAnswer, features: u8) -> bool {
    features != 0
        && features & !SUPPORTED == 0
        && answer.transaction == TRANSACTION
        && answer.payload.as_deref() == Some(handshake(features).as_slice())
}

pub fn negotiate(connection: &mut Connection, features: u8) -> horizon_protocol::Result<bool> {
    connection.send(&login::Clientbound::CustomQuery(server_query(features)).encode())?;
    let (packet, payload) = connection.recv()?;
    Ok(matches!(
        login::Serverbound::decode(packet, &payload)?,
        login::Serverbound::CustomQueryAnswer(answer) if accepted(&answer, features)
    ))
}

pub fn wire_name(wire_type: i32, features: u8) -> Option<&'static str> {
    if features & BOSSES != 0 {
        let index = (i32::MAX - 4).checked_sub(wire_type)?;
        if let Some(profile) = crate::mobs::herps_bosses::boss::REGISTRY.get(index as usize) {
            return Some(profile.id);
        }
    }
    match wire_type {
        CORAL_WIRE_TYPE if features & CORAL != 0 => Some(CORAL_ID),
        WIRE_TYPE if features & DEER != 0 => Some(ID),
        REINFORCED_WIRE_TYPE if features & REINFORCED != 0 => Some(REINFORCED_ID),
        GIDDY_WIRE_TYPE if features & GIDDY != 0 => Some(GIDDY_ID),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reject_mixed_preview_revisions_in_both_directions() {
        for features in 1..=SUPPORTED {
            let mut q = server_query(features);
            assert_eq!(client_reply(&q, SUPPORTED), Some(handshake(features)));
            for stale in [
                vec![features],
                [&[features][..], b"herps-3.1-round14-v1"].concat(),
                vec![],
            ] {
                q.data = stale.clone();
                assert_eq!(client_reply(&q, SUPPORTED), None);
                assert!(!accepted(
                    &CustomQueryAnswer {
                        transaction: TRANSACTION,
                        payload: Some(stale)
                    },
                    features
                ));
            }
        }
    }

    #[test]
    fn entity_types_require_their_negotiated_content() {
        let mut challenge = server_query(SUPPORTED);
        assert_eq!(client_reply(&challenge, DEER), None);
        assert_eq!(client_reply(&challenge, GIDDY), None);
        assert!(accepted(
            &CustomQueryAnswer {
                transaction: challenge.transaction,
                payload: client_reply(&challenge, SUPPORTED),
            },
            SUPPORTED
        ));
        assert!(!accepted(
            &CustomQueryAnswer {
                transaction: challenge.transaction + 1,
                payload: client_reply(&challenge, SUPPORTED),
            },
            SUPPORTED
        ));
        assert_eq!(client_reply(&challenge, DEER | GIDDY), None);
        assert_eq!(wire_name(CORAL_WIRE_TYPE, DEER | GIDDY), None);
        assert_eq!(client_reply(&challenge, DEER | GIDDY | CORAL), None);
        assert_eq!(wire_name(REINFORCED_WIRE_TYPE, GIDDY), None);
        challenge.data.push(0);
        assert_eq!(client_reply(&challenge, SUPPORTED), None);
        assert_eq!(wire_name(WIRE_TYPE, 0), None);
        assert_eq!(wire_name(GIDDY_WIRE_TYPE, DEER), None);
        assert_eq!(wire_name(WIRE_TYPE, DEER), Some(ID));
        assert_eq!(wire_name(GIDDY_WIRE_TYPE, GIDDY), Some(GIDDY_ID));
    }

    #[test]
    fn login_query_over_the_connection_accepts_only_matching_clients() {
        for compatible in [true, false] {
            let (server, client) = horizon_protocol::connection::Pipe::pair();
            let responder = std::thread::spawn(move || {
                let mut client = Connection::local(client);
                let (id, bytes) = client.recv().unwrap();
                let login::Clientbound::CustomQuery(query) =
                    login::Clientbound::decode(id, &bytes).unwrap()
                else {
                    panic!("expected deer negotiation query");
                };
                client
                    .send(
                        &login::Serverbound::CustomQueryAnswer(CustomQueryAnswer {
                            transaction: query.transaction,
                            payload: if compatible {
                                client_reply(&query, SUPPORTED)
                            } else {
                                None
                            },
                        })
                        .encode(),
                    )
                    .unwrap();
            });
            assert_eq!(
                negotiate(&mut Connection::local(server), SUPPORTED).unwrap(),
                compatible
            );
            responder.join().unwrap();
        }
    }
}
