//! Run against an unpacked private development pack with a test items.json.
use horizon_core::random::LegacyRandom;
use horizon_world::loot::{
    EntityLootParams, LootDamage, LootData, LootEntity, LootStack, PackOverlay,
};

fn main() {
    let root = std::env::args_os()
        .nth(1)
        .expect("pass the loot fixture folder");
    let tables = LootData::load(std::path::Path::new(&root), &PackOverlay::NONE).unwrap();
    assert_eq!(
        tables.random_sequence("adventurez:entities/deer"),
        Some("adventurez:entities/deer")
    );
    for (fire, weapon_smelts, projectile, looting, expected_cooked) in [
        (false, false, false, 0, false),
        (true, false, false, 0, true),
        (false, true, false, 0, true),
        (false, true, true, 0, false),
        (false, false, false, 3, false),
        (false, true, false, 3, true),
    ] {
        check_rolls(
            &tables,
            fire,
            weapon_smelts,
            projectile,
            looting,
            expected_cooked,
        );
    }
}

fn check_rolls(
    tables: &LootData,
    fire: bool,
    weapon_smelts: bool,
    projectile: bool,
    looting: i32,
    cooked: bool,
) {
    let mut attacker = LootEntity::new("minecraft:player");
    let mut sword = LootStack {
        item: "minecraft:iron_sword".into(),
        count: 1,
        damage: 0,
        enchantments: Vec::new(),
        potion: None,
        ominous_amplifier: None,
        stew_effects: Vec::new(),
        names: Vec::new(),
        map: false,
        exploration: None,
        components: Vec::new(),
    };
    if looting != 0 {
        sword
            .enchantments
            .push(("minecraft:looting".into(), looting));
    }
    if weapon_smelts {
        sword.enchantments.push(("minecraft:fire_aspect".into(), 1));
    }
    attacker.equipment.push(("mainhand".into(), sword));
    let direct = if projectile {
        LootEntity {
            kind: "minecraft:arrow".into(),
            ..Default::default()
        }
    } else {
        attacker.clone()
    };
    let mut params = EntityLootParams {
        this: LootEntity::new("adventurez:deer"),
        damage: Some(LootDamage {
            kind: if projectile {
                "minecraft:arrow"
            } else {
                "minecraft:player_attack"
            }
            .into(),
            source: Some(attacker),
            direct: Some(direct),
        }),
        ..Default::default()
    };
    params.this.on_fire = fire;
    let food = if cooked {
        "adventurez:cooked_venison"
    } else {
        "adventurez:raw_venison"
    };
    let mut random = LegacyRandom::new(31);
    let mut seen = vec![false; (3 + looting) as usize];
    let mut amounts = seen.clone();
    for _ in 0..256 {
        let mut venison = 0;
        let mut leather = 0;
        for stack in tables.roll_entity("adventurez:entities/deer", &mut random, &params) {
            match stack.item.as_str() {
                "minecraft:leather" => leather += stack.count,
                item if item == food => venison += stack.count,
                _ => panic!("unexpected item {}", stack.item),
            }
        }
        assert!((1..=3 + looting).contains(&venison));
        assert!((0..=2 + looting).contains(&leather));
        seen[leather as usize] = true;
        amounts[(venison - 1) as usize] = true;
    }
    assert!(seen.into_iter().all(|x| x));
    assert!(amounts.into_iter().all(|x| x));
    println!(
        "256 rolls passed for {food} (fire={fire}, weapon_smelts={weapon_smelts}, projectile={projectile}, looting={looting})"
    );
}
