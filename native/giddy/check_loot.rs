use horizon_core::random::LegacyRandom;
use horizon_world::loot::{EntityLootParams, LootData, LootEntity, PackOverlay};

fn main() {
    let root = std::env::args_os().nth(1).unwrap();
    let data = LootData::load(std::path::Path::new(&root), &PackOverlay::NONE).unwrap();
    let table = "stalwart_dungeons:entities/giddy_blaze";
    assert_eq!(data.random_sequence(table), Some(table));
    let params = EntityLootParams {
        this: LootEntity::new("stalwart_dungeons:giddy_blaze"),
        ..Default::default()
    };
    let mut seen = [false; 3];
    let mut random = LegacyRandom::new(47);
    for _ in 0..256 {
        let drops = data.roll_entity(table, &mut random, &params);
        assert_eq!(drops.len(), 2);
        let bricks = drops
            .iter()
            .find(|drop| drop.item == "minecraft:nether_brick")
            .unwrap();
        assert!((1..=3).contains(&bricks.count));
        seen[(bricks.count - 1) as usize] = true;
        let rods = drops
            .iter()
            .find(|drop| drop.item == "minecraft:blaze_rod")
            .unwrap();
        assert_eq!(rods.count, 1);
    }
    assert!(seen.into_iter().all(|amount| amount));
    let table = "stalwart_dungeons:entities/reinforced_blaze";
    assert_eq!(data.random_sequence(table), Some(table));
    let params = EntityLootParams {
        this: LootEntity::new("stalwart_dungeons:reinforced_blaze"),
        ..Default::default()
    };
    for _ in 0..256 {
        let drops = data.roll_entity(table, &mut random, &params);
        assert_eq!(drops.len(), 2);
        for item in ["stalwart_dungeons:blaze_armor_scrap", "minecraft:blaze_rod"] {
            assert!(drops.iter().any(|d| d.item == item && d.count == 1));
        }
    }
    println!("256 rolls passed for Reinforced Blaze scrap and rods");
    println!("256 rolls passed for Giddy Blaze nether bricks and blaze rods");
}
