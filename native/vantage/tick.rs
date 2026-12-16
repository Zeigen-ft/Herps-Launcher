        // Only the active Vantage panel opts in. Cache once per tick, never per frame.
        self.mods.vantage.clear();
        if let Some(panel) = self.mods.mods.named_panels()
            .find_map(|(id,p)| (id == "vantage_hud").then_some(p))
            && let Some(player) = self.player.as_ref()
            && player.health.health() > 0.
        {
            let mut rows = std::mem::take(&mut self.mods.vantage);
            if panel.lines.iter().any(|l| l.text.starts_with("Food ")) {
                rows.push(format!("Saturation {:.1}", player.health.food.saturation));
            }
            for (label, slot) in ["Head", "Chest", "Legs", "Feet", "Offhand"].into_iter()
                .zip(self.armor.iter().chain(std::iter::once(&self.offhand))) {
                if let Some(stack) = slot {
                    let max = self.items().get(&stack.item).map_or(0, |i| i.max_damage);
                    rows.push(herps_rows::equipment(label, &stack.item, stack.damage, max, stack.count));
                }
            }
            herps_rows::visible_effects(&mut rows, self.potions.effects.list.iter()
                .filter(|e| e.visible).map(|e| (e.id, e.amplifier, e.duration)));
            if let Some(Some(stack)) = self.inventory.get(self.selected)
                && super::storage::is_shulker_box(&stack.item) {
                rows.extend(herps_rows::contents(stack.data().map_or(&[][..], |d| d.container.as_slice()).iter()
                    .map(|(_, s)| (s.item.as_ref(),s.count))));
            }
            self.mods.vantage = rows;
        }
