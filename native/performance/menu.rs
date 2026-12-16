// Included in the staged server's menu tests. Read the same immutable slots
// with the original algorithm and the staged one, alternating order.
#[test]
fn herps_chest_reads() {
    use std::{hint::black_box, time::Instant};
    fn original(slots: Slots, world: &World) -> Option<Vec<Option<ItemStack>>> {
        let keys = match slots {
            Slots::Block(k) => vec![k],
            Slots::Double(a, b) => vec![a, b],
            _ => unreachable!(),
        };
        let mut items = Vec::new();
        for k in keys {
            items.extend_from_slice(shown(world, k)?);
        }
        Some(items)
    }
    let mut world = World::new(horizon_world::registry::BlockStateId(0), 0);
    let mut g = guest();
    let a = (0, 64, 0);
    let b = (1, 64, 0);
    for (key, item) in [(a, "minecraft:stone"), (b, "minecraft:dirt")] {
        world.block_entities.insert(
            key,
            BlockEntity::Chest(vec![Some(ItemStack::new(item, 32)); 27]),
        );
    }
    for slots in [Slots::Block(a), Slots::Double(a, b)] {
        let expected = original(slots, &world).unwrap();
        assert_eq!(slots.read(&world, &g).unwrap(), expected);
        for (i, item) in expected.iter().enumerate() {
            assert_eq!(slots.get(&world, &g, i), *item);
        }
        let mut runs = [Vec::new(), Vec::new()];
        for i in 0..2200 {
            for j in [i % 2, 1 - i % 2] {
                let start = Instant::now();
                let result = if j == 0 {
                    original(black_box(slots), &world)
                } else {
                    black_box(slots).read(&world, &g)
                };
                let ns = start.elapsed().as_nanos();
                assert_eq!(result.as_ref().unwrap(), &expected);
                if i >= 200 {
                    runs[j].push(ns);
                }
            }
        }
        for (label, mut samples) in ["original", "staged"].into_iter().zip(runs) {
            samples.sort_unstable();
            println!(
                "debug chest read {label} slots={} samples=2000 p50={}ns p95={}ns p99={}ns max={}ns",
                expected.len(),
                samples[999],
                samples[1899],
                samples[1979],
                samples[1999]
            );
        }
        slots.write(&mut world, &mut g, expected.clone());
        assert_eq!(slots.read(&world, &g), Some(expected));
    }
    let missing = Slots::Double(a, (2, 64, 0));
    assert!(!missing.valid(&world));
    assert!(missing.read(&world, &g).is_none());
}
