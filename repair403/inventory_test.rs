    #[test]
    fn rapid_chest_reopen_and_transfer() {
        let rules = SwapRules;
        let mut g = guest();
        g.offhand = Some(ItemStack::new("minecraft:shield", 1));
        let mut chest = vec![Some(ItemStack::new("minecraft:diamond", 1)), None];
        for n in 0..1000 {
            // Recreate the container view between swaps. Verify both sides.
            let mut view = View {
                guest: &mut g, container: Some(&mut chest), shulker: false, hidden: &[],
            };
            click(&mut view, &mut None, 0, 40, input::SWAP, &rules);
            let (slot, hand) = if n % 2 == 0 {
                ("minecraft:shield", "minecraft:diamond")
            } else {
                ("minecraft:diamond", "minecraft:shield")
            };
            assert_eq!(&*view.get(0).as_ref().unwrap().item, slot);
            assert_eq!(&*view.guest.offhand.as_ref().unwrap().item, hand);
        }
    }
