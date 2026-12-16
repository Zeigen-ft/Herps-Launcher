use horizon_core::random::LegacyRandom;
use horizon_world::loot::{EntityLootParams, LootData, LootEntity, PackOverlay};

fn main() {
    let root = std::env::args_os().nth(1).unwrap();
    let data = LootData::load(std::path::Path::new(&root), &PackOverlay::NONE).unwrap();
    let table = "cataclysm:entities/coral_golem";
    assert_eq!(data.random_sequence(table), Some(table));
    let params = EntityLootParams {
        this: LootEntity::new("cataclysm:coral_golem"),
        ..Default::default()
    };
    let mut random = LegacyRandom::new(47);
    for _ in 0..256 {
        let drops = data.roll_entity(table, &mut random, &params);
        assert_eq!(drops.len(), 1);
        assert_eq!(drops[0].item, "cataclysm:crystallized_coral_fragments");
        assert_eq!(drops[0].count, 1);
    }
    println!("256 native loot rolls returned one crystallized coral fragments item each");
}
