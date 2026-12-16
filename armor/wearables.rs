//! Private, offline conversion of the pinned Cataclysm wearables.
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::{io::Read, sync::OnceLock};

const HASH: &str = "1276e836fa91e64b32a4ac95e9dbd2c9f7413fc06dcb410db4e20aa38749f743";
pub struct Wearables {
    pub items: Value,
    pub images: Vec<(String, u32, u32, Vec<u8>)>,
}

fn decode(bytes: &[u8]) -> Option<Wearables> {
    // Only accept the exact output of the version-pinned, passive reader.
    if format!("{:x}", Sha256::digest(bytes)) != HASH {
        return None;
    }
    let mut doc: Value = serde_json::from_slice(bytes).ok()?;
    let mut images = Vec::new();
    for (key, value) in doc["textures"].as_object()? {
        let raw = value.as_str()?;
        let png: Vec<u8> = (0..raw.len())
            .step_by(2)
            .map(|i| u8::from_str_radix(&raw[i..i + 2], 16).ok())
            .collect::<Option<_>>()?;
        let (w, h, pixels) = crate::hud::decode_bytes(&png).ok()?;
        images.push((format!("herps/worn/{key}"), w, h, pixels));
    }
    Some(Wearables {
        items: doc["items"].take(),
        images,
    })
}

pub fn get() -> Option<&'static Wearables> {
    static DATA: OnceLock<Option<Wearables>> = OnceLock::new();
    DATA.get_or_init(|| {
        let path = std::env::current_exe()
            .ok()?
            .parent()?
            .join("herps-armor.json");
        let mut bytes = Vec::new();
        std::fs::File::open(path)
            .ok()?
            .take(256 * 1024)
            .read_to_end(&mut bytes)
            .ok()?;
        let data = decode(&bytes);
        if data.is_some() {
            eprintln!("Herps: 13 Cataclysm wearable models ready");
        } else {
            eprintln!("Herps: armor data mismatch, using standard equipment");
        }
        data
    })
    .as_ref()
}

#[cfg(test)]
mod tests {
    #[test]
    fn rejects_invalid_wearables() {
        assert!(super::decode(b"{}").is_none());
    }
    #[test]
    #[ignore = "private local converter output"]
    fn converted_armor() {
        let raw = std::fs::read(std::env::var("HERPS_ARMOR_TEST").unwrap()).unwrap();
        let data = super::decode(&raw).unwrap();
        assert_eq!(data.images.len(), 8);
        assert_eq!(data.items.as_object().unwrap().len(), 13);
        for (_, w, h, pixels) in data.images {
            assert_eq!(pixels.len(), (w * h * 4) as usize);
            assert!(pixels.chunks_exact(4).any(|p| p[3] != 0));
        }
    }
}
