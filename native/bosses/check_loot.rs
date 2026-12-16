use horizon_core::random::LegacyRandom;
use horizon_world::loot::{EntityLootParams, LootData, LootEntity, PackOverlay};
fn main() {
    let path = std::env::args_os().nth(1).unwrap();
    let data = LootData::load(std::path::Path::new(&path), &PackOverlay::NONE).unwrap();
    let mut random = LegacyRandom::new(47);
    let cases: &[(&str, &[(&str, i32, i32)])] = &[
        (
            "netherite_monstrosity",
            &[
                ("infernal_forge", 1, 1),
                ("monstrous_horn", 1, 1),
                ("lava_power_cell", 16, 24),
            ],
        ),
        ("ignis", &[("ignitium_ingot", 3, 3)]),
        ("the_harbinger", &[("witherite_block", 1, 1)]),
        (
            "the_leviathan",
            &[("tidal_claws", 1, 1), ("abyssal_egg", 1, 1)],
        ),
        (
            "ancient_remnant",
            &[
                ("sandstorm_in_a_bottle", 1, 1),
                ("remnant_skull", 1, 1),
                ("ancient_metal_block", 1, 1),
            ],
        ),
        ("maledictus", &[("cursium_ingot", 3, 4)]),
        (
            "scylla",
            &[("lacrima", 8, 16), ("essence_of_the_storm", 3, 4)],
        ),
    ];
    for &(id, items) in cases {
        let table = format!("cataclysm:entities/{id}");
        assert_eq!(data.random_sequence(&table), Some(table.as_str()));
        let params = EntityLootParams {
            this: LootEntity::new(&format!("cataclysm:{id}")),
            ..Default::default()
        };
        let mut discs = 0;
        let mut bounds = vec![(i32::MAX, 0); items.len()];
        for _ in 0..512 {
            let drops = data.roll_entity(&table, &mut random, &params);
            let mut counts = vec![0; items.len()];
            let mut disc = false;
            for drop in drops {
                if drop.item == format!("cataclysm:music_disc_{id}") {
                    assert!(!disc);
                    assert_eq!(drop.count, 1);
                    disc = true;
                    discs += 1;
                } else {
                    let index = items
                        .iter()
                        .position(|(name, _, _)| drop.item == format!("cataclysm:{name}"))
                        .unwrap();
                    counts[index] += drop.count as i32;
                }
            }
            for (i, &count) in counts.iter().enumerate() {
                bounds[i] = (bounds[i].0.min(count), bounds[i].1.max(count));
            }
        }
        assert!((20..90).contains(&discs), "{id} {discs}");
        for (i, &(_, lo, hi)) in items.iter().enumerate() {
            assert_eq!(bounds[i], (lo, hi), "{id}");
        }
        println!("{id} 512 native rolls, {discs} discs, all quantity bounds verified");
    }
}
