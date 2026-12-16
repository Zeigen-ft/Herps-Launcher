//! Inventory-backed accessory slots. The normal stack remains the only item owner.
use super::{CUSTOM, Game, ItemStack, Modifier, Tag};
use std::{collections::BTreeMap, sync::OnceLock};
const KEY: &str = "herps:accessory_v1";
#[derive(serde::Deserialize)]
struct Rules {
    layout: BTreeMap<String, u8>,
    tags: BTreeMap<String, Vec<String>>,
}
fn rules() -> &'static Rules {
    static RULES: OnceLock<Rules> = OnceLock::new();
    RULES.get_or_init(|| serde_json::from_str(include_str!("cat_slots.json")).unwrap())
}
fn slot(s: &ItemStack) -> Option<(&'static str, u8)> {
    if s.count != 1 {
        return None;
    }
    let r = rules();
    r.tags.get(s.item.as_ref())?.iter().find_map(|tag| {
        let name = tag.strip_prefix("curios:")?;
        Some((
            name,
            if name == "talisman" {
                0
            } else {
                *r.layout.get(name)?
            },
        ))
    })
}
fn marked(s: &ItemStack) -> bool {
    s.data().is_some_and(|d| {
        d.other
            .iter()
            .any(|(k, v)| k == CUSTOM && matches!(v.get(KEY), Some(Tag::Byte(1))))
    })
}
fn toggle(s: &mut ItemStack, equip: bool) -> bool {
    let data = &mut s.data_mut().other;
    let i = data
        .iter()
        .position(|(k, _)| k == CUSTOM)
        .unwrap_or_else(|| {
            data.push((CUSTOM.into(), Tag::Compound(Default::default())));
            data.len() - 1
        });
    let Tag::Compound(values) = &mut data[i].1 else {
        return false;
    };
    let k = KEY.into();
    if equip {
        if values.contains_key(&k) {
            return false;
        }
        values.insert(k, Tag::Byte(1));
    } else {
        values.remove(&k);
        if values.is_empty() {
            data.remove(i);
        }
    }
    s.tidy();
    true
}
fn belt(items: &[Option<ItemStack>]) -> bool {
    items
        .iter()
        .flatten()
        .any(|s| marked(s) && slot(s) == Some(("waist", 1)))
}
fn limit(name: &str, base: u8, has_belt: bool) -> u8 {
    if name == "talisman" && has_belt {
        2
    } else {
        base
    }
}
fn change(items: &mut [Option<ItemStack>], selected: usize) -> Option<&'static str> {
    let s = items.get(selected)?.as_ref()?;
    let (name, base) = slot(s)?;
    let equip = !marked(s);
    let cap = limit(name, base, belt(items));
    if equip && cap == 0 {
        return None;
    }
    if equip
        && items
            .iter()
            .flatten()
            .filter(|v| marked(v) && slot(v) == Some((name, base)))
            .count()
            >= cap as usize
    {
        return Some("Accessory slot full");
    }
    toggle(items[selected].as_mut()?, equip).then_some(if equip {
        "Accessory equipped"
    } else {
        "Accessory removed"
    })
}
// Inventory order resolves conflicts after a transfer without deleting either stack.
// A dormant mark can be removed even if its belt is no longer present.
#[derive(Default)]
pub(in crate::game) struct Equipped {
    pub(in crate::game) heal: bool,
    rings: u8,
    claws: u8,
    grips: u8,
    skulls: u8,
    boots: bool,
    amulet: bool,
}
pub(in crate::game) fn active(items: &[Option<ItemStack>]) -> Equipped {
    let mut e = Equipped::default();
    let mut used = [0u8; 7];
    let has_belt = belt(items);
    for s in items.iter().flatten().filter(|s| marked(s)) {
        let Some((name, base)) = slot(s) else {
            continue;
        };
        let idx = match name {
            "feet" => 0,
            "hands" => 1,
            "head" => 2,
            "necklace" => 3,
            "rings" => 4,
            "waist" => 5,
            "talisman" => 6,
            _ => continue,
        };
        if used[idx] >= limit(name, base, has_belt) {
            continue;
        }
        used[idx] += 1;
        match s.item.as_ref() {
            "cataclysm:sturdy_boots" => e.boots = true,
            "cataclysm:blazing_grips" => e.grips += 1,
            "cataclysm:chitin_claw" => e.claws += 1,
            "cataclysm:berserker_soul_amulet" => e.amulet = true,
            "cataclysm:vitality_ankh" => e.heal = true,
            "cataclysm:ring_of_grudged" => e.rings += 1,
            "cataclysm:unbreakable_skull" => e.skulls += 1,
            _ => {}
        }
    }
    e
}
impl Equipped {
    pub(in crate::game) fn brand(&self, roll: impl FnOnce() -> f32) -> bool {
        self.grips > 0 && roll() < 0.15 * f32::from(self.grips)
    }
    pub(in crate::game) fn critical(&self) -> f32 {
        1.5 + 0.1 * f32::from(self.rings)
    }
    pub(in crate::game) fn apply(&self, out: &mut Vec<Modifier>) {
        if self.boots {
            out.push((
                "minecraft:step_height",
                "cataclysm:sturdy_boots",
                0.5,
                "add_value",
            ));
        }
        if self.claws > 0 {
            let n = f64::from(self.claws);
            out.push((
                "minecraft:entity_interaction_range",
                "cataclysm:chitin_claw",
                0.25 * n,
                "add_value",
            ));
            out.push((
                "minecraft:block_interaction_range",
                "cataclysm:chitin_claw",
                n,
                "add_value",
            ));
        }
        if self.amulet {
            out.push((
                "minecraft:attack_damage",
                "cataclysm:berserker_soul_amulet",
                0.1,
                "add_multiplied_total",
            ));
            out.push((
                "minecraft:armor",
                "cataclysm:berserker_soul_amulet",
                -0.25,
                "add_multiplied_total",
            ));
        }
        if self.skulls > 0 {
            for attr in ["minecraft:armor", "minecraft:armor_toughness"] {
                out.push((
                    attr,
                    "cataclysm:unbreakable_skull",
                    self.skulls.into(),
                    "add_value",
                ));
            }
        }
    }
}
impl Game<'_> {
    fn accessory_sound(&mut self, index: usize, msg: &str) {
        if msg == "Accessory equipped"
            && let Some(sound) = self.inventory[index]
                .as_ref()
                .and_then(|s| equip_sound(&s.item))
        {
            self.audio.play(sound, None, 1., 1.);
        }
    }
    pub(in crate::game) fn use_accessory(&mut self, shift: bool) -> bool {
        if !shift
            || self.action_locked()
            || self.remote.is_some()
            || self.spectator()
            || self
                .player
                .as_ref()
                .is_none_or(|p| p.health.dead_or_dying())
        {
            return false;
        }
        let selected = self.held_slot();
        let Some(msg) = change(&mut self.inventory, selected) else {
            return false;
        };
        self.accessory_sound(selected, msg);
        self.message = Some((msg.to_owned(), std::time::Instant::now()));
        self.apply_effect_status();
        true
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    use horizon_client::item_data::canon_stack;
    use horizon_items::item_nbt::{item_from_nbt, item_to_nbt};
    #[test]
    fn shift_toggle_nbt_transfer_limits_and_death() {
        let mut boot = ItemStack::new("cataclysm:sturdy_boots", 1);
        boot.data_mut()
            .other
            .push((CUSTOM.into(), Tag::compound([("foreign", Tag::Int(8))])));
        let before = canon_stack(Some(&boot));
        let mut inv = vec![Some(boot.clone()), Some(boot)];
        assert_eq!(change(&mut inv, 0), Some("Accessory equipped"));
        assert_eq!(change(&mut inv, 1), Some("Accessory slot full"));
        inv[0] = item_from_nbt(&item_to_nbt(inv[0].as_ref().unwrap()));
        let mut m = vec![];
        active(&inv).apply(&mut m);
        assert_eq!(m.len(), 1);
        inv[1] = inv[0].clone();
        m.clear();
        active(&inv).apply(&mut m);
        assert_eq!(m.len(), 1);
        assert_eq!(change(&mut inv, 0), Some("Accessory removed"));
        assert_eq!(canon_stack(inv[0].as_ref()), before);
        inv.clear();
        m.clear();
        active(&inv).apply(&mut m);
        assert!(m.is_empty());
    }
    #[test]
    fn ring_capacity_unknown_items_and_disabled_slots() {
        let mut inv = [
            "ring_of_grudged",
            "ring_of_grudged",
            "ring_of_grudged",
            "unbreakable_skull",
            "unknown",
        ]
        .map(|id| Some(ItemStack::new(&format!("cataclysm:{id}"), 1)));
        for i in 0..2 {
            assert_eq!(change(&mut inv, i), Some("Accessory equipped"));
        }
        assert_eq!(change(&mut inv, 2), Some("Accessory slot full"));
        for i in 3..5 {
            assert_eq!(change(&mut inv, i), None);
        }
    }

    #[test]
    fn item_capacity_modifiers_and_transfer_order() {
        let mut inv = [
            "belt_of_beginner",
            "unbreakable_skull",
            "unbreakable_skull",
            "unbreakable_skull",
            "ring_of_grudged",
            "ring_of_grudged",
            "chitin_claw",
            "chitin_claw",
            "berserker_soul_amulet",
            "vitality_ankh",
        ]
        .map(|n| Some(ItemStack::new(&format!("cataclysm:{n}"), 1)));
        for i in [0, 1, 2, 4, 5, 6, 7, 8] {
            assert_eq!(change(&mut inv, i), Some("Accessory equipped"));
        }
        for i in [3, 9] {
            assert_eq!(change(&mut inv, i), Some("Accessory slot full"));
        }
        let e = active(&inv);
        assert_eq!(e.critical(), 1.7);
        let mut out = vec![];
        e.apply(&mut out);
        assert!(out.contains(&(
            "minecraft:armor",
            "cataclysm:unbreakable_skull",
            2.,
            "add_value"
        )));
        assert!(out.contains(&(
            "minecraft:block_interaction_range",
            "cataclysm:chitin_claw",
            2.,
            "add_value"
        )));
        assert!(out.contains(&(
            "minecraft:armor",
            "cataclysm:berserker_soul_amulet",
            -0.25,
            "add_multiplied_total"
        )));
        assert!(!e.heal);
        inv[0] = None;
        assert_eq!(active(&inv).skulls, 0);
        assert_eq!(change(&mut inv, 1), Some("Accessory removed"));
        toggle(inv[9].as_mut().unwrap(), true);
        assert!(!active(&inv).heal);
        inv.swap(8, 9);
        assert!(active(&inv).heal && !active(&inv).amulet);
    }
}

// The panel references real inventory indices. No second inventory or copy of the stack.
use crate::game::{HudBatch, Screen, rgba};
const ROWS: [(&str, &str); 7] = [
    ("head", "Head"),
    ("necklace", "Neck"),
    ("hands", "Hands"),
    ("rings", "Rings"),
    ("waist", "Waist"),
    ("talisman", "Charm"),
    ("feet", "Feet"),
];

// Collect at most the two visible tokens in each row in one inventory pass.
// Resolve the belt after collecting tokens so order cannot disable a talisman.
#[derive(Default, Copy, Clone)]
struct PanelRow {
    cap: usize,
    indices: [usize; 2],
    len: usize,
}
impl PanelRow {
    fn selected(&self) -> &[usize] {
        &self.indices[..self.len.min(self.cap)]
    }
}
fn panel(items: &[Option<ItemStack>]) -> [PanelRow; 7] {
    let mut rows = [PanelRow::default(); 7];
    let mut belt = false;
    for (i, s) in items.iter().enumerate() {
        let Some(s) = s.as_ref().filter(|s| marked(s)) else {
            continue;
        };
        let Some((name, _)) = slot(s) else { continue };
        belt |= name == "waist";
        if let Some(r) = ROWS.iter().position(|row| row.0 == name) {
            let row = &mut rows[r];
            if row.len < 2 {
                row.indices[row.len] = i;
                row.len += 1;
            }
        }
    }
    for (r, (name, _)) in ROWS.iter().enumerate() {
        rows[r].cap = limit(name, *rules().layout.get(*name).unwrap_or(&0), belt) as usize;
    }
    rows
}
#[cfg(test)]
fn row(items: &[Option<ItemStack>], name: &str) -> (usize, Vec<usize>) {
    let row = panel(items)[ROWS.iter().position(|r| r.0 == name).unwrap()];
    (row.cap, row.selected().to_vec())
}
// Shift-right-click addresses only the selected hotbar item, including
// a dormant mark hidden by belt loss or a higher-priority duplicate.
const HELD_COLUMN: usize = 255;
fn panel_selection(items: &[Option<ItemStack>], r: usize, c: usize, held: usize) -> Option<usize> {
    let name = ROWS.get(r)?.0;
    if c == HELD_COLUMN {
        let stack = items.get(held)?.as_ref()?;
        let (kind, base) = slot(stack)?;
        return (held < 9 && kind == name && (marked(stack) || limit(name, base, belt(items)) > 0))
            .then_some(held);
    }
    let row = panel(items)[r];
    if c >= row.cap {
        return None;
    }
    if let Some(i) = row.selected().get(c) {
        return Some(*i);
    }
    let stack = items.get(held)?.as_ref()?;
    (!marked(stack) && slot(stack)?.0 == name).then_some(held)
}
fn equip_sound(id: &str) -> Option<&'static str> {
    match id {
        "cataclysm:blazing_grips" | "cataclysm:chitin_claw" | "cataclysm:unbreakable_skull" => {
            Some("minecraft:item.armor.equip_netherite")
        }
        "cataclysm:sturdy_boots" => Some("minecraft:item.armor.equip_leather"),
        "cataclysm:sticky_gloves" => Some("minecraft:entity.slime.squish"),
        _ => None,
    }
}
pub(in crate::game) fn hint(
    items: &[Option<ItemStack>],
    i: usize,
    s: &ItemStack,
) -> Option<String> {
    let (name, _) = slot(s)?;
    let entry = panel(items)[ROWS.iter().position(|r| r.0 == name)?];
    let cap = entry.cap;
    let selected = entry.selected();
    let status = if marked(s) {
        if selected.contains(&i) {
            "Equipped"
        } else {
            "Dormant"
        }
    } else if cap == 0 {
        "Requires belt"
    } else if selected.len() >= cap {
        "Full"
    } else {
        "Shift-use to equip"
    };
    Some(format!("{name} {}/{} · {status}", selected.len(), cap))
}
fn icon_at(dx: f32, dy: f32) -> Option<(usize, usize)> {
    let row = ((dy - 17.) / 19.).floor();
    let col = ((dx - 41.) / 19.).floor();
    if !(0.0..7.0).contains(&row)
        || !(0.0..2.0).contains(&col)
        || dy - 17. - row * 19. >= 17.
        || dx - 41. - col * 19. >= 17.
    {
        return None;
    }
    Some((row as usize, col as usize))
}
impl Game<'_> {
    fn panel_origin(&self, batch: &HudBatch) -> Option<(f32, f32)> {
        if self.screen != Screen::Inventory
            || self.container.is_some()
            || self.craft_size != 2
            || self.mount_active()
            || self.book_covers_menu(batch.width)
            || self.recipe_book_shift(batch.width) != 0.
            || !self.inventory.iter().flatten().any(|s| slot(s).is_some())
        {
            return None;
        }
        let (x, y) = self.inventory_origin(batch);
        (x >= 88. && y >= 0. && y + 166. <= batch.height).then_some((x - 87., y))
    }
    pub(in crate::game) fn draw_accessory_panel(&self, batch: &mut HudBatch) {
        let Some((x, y)) = self.panel_origin(batch) else {
            return;
        };
        let atlas = &self.gui.atlas;
        batch.fill(atlas, x, y, 82., 166., rgba(17, 23, 32, 242));
        batch.fill(atlas, x, y, 82., 1., rgba(109, 222, 197, 255));
        batch.text(
            atlas,
            "Accessories",
            x + 5.,
            y + 5.,
            rgba(148, 242, 212, 255),
            false,
        );
        let rows = panel(&self.inventory);
        let mut skull_hover = false;
        for (r, &(_, label)) in ROWS.iter().enumerate() {
            let cap = rows[r].cap;
            let indices = rows[r].selected();
            let top = y + 17. + 19. * r as f32;
            batch.text(
                atlas,
                label,
                x + 4.,
                top + 5.,
                if cap > 0 {
                    u32::MAX
                } else {
                    rgba(151, 159, 173, 255)
                },
                false,
            );
            if cap == 0 {
                batch.text(
                    atlas,
                    "Belt",
                    x + 42.,
                    top + 5.,
                    rgba(221, 185, 119, 255),
                    false,
                );
            }
            for c in 0..cap.min(2) {
                let left = x + 41. + 19. * c as f32;
                let hovered = icon_at(self.cursor.0 - x, self.cursor.1 - y) == Some((r, c));
                batch.fill(
                    atlas,
                    left,
                    top,
                    17.,
                    17.,
                    if hovered {
                        rgba(58, 112, 105, 255)
                    } else {
                        rgba(49, 60, 75, 255)
                    },
                );
                if let Some(&i) = indices.get(c) {
                    let item = self.inventory[i].as_ref().unwrap();
                    self.draw_item(batch, item, left, top);
                    if item.item.as_ref() == SKULL {
                        skull_hover |= hovered;
                        let ticks = self.cooldowns.herps_remaining(SKULL);
                        let width =
                            15. * (1. - ticks as f32 / f32::from(SKULL_TICKS)).clamp(0., 1.);
                        batch.fill(atlas, left + 1., top + 15., 15., 2., rgba(17, 23, 32, 255));
                        if width > 0. {
                            batch.fill(
                                atlas,
                                left + 1.,
                                top + 15.,
                                width,
                                2.,
                                rgba(109, 222, 197, 255),
                            );
                        }
                    }
                }
            }
        }
        let status;
        let tip = if skull_hover && !self.has_shift_down() {
            status = skull_status(&self.cooldowns);
            status.as_str()
        } else if self.has_shift_down() {
            "RMB held"
        } else {
            "L swap R use"
        };
        batch.text(
            atlas,
            tip,
            x + 5.,
            y + 153.,
            rgba(177, 203, 217, 255),
            false,
        );
    }
    pub(in crate::game) fn accessory_panel_press(&mut self, right: bool) -> bool {
        let Some(r) = self.renderer.as_ref() else {
            return false;
        };
        let batch = HudBatch::new([r.config.width, r.config.height]);
        let Some((x, y)) = self.panel_origin(&batch) else {
            return false;
        };
        let (dx, dy) = (self.cursor.0 - x, self.cursor.1 - y);
        if !(0.0..82.).contains(&dx) || !(0.0..166.).contains(&dy) {
            return false;
        }
        if self.carried.is_none()
            && !self.spectator()
            && !self.action_locked()
            && self
                .player
                .as_ref()
                .is_some_and(|p| !p.health.dead_or_dying())
            && let Some((r, c)) = icon_at(dx, dy)
        {
            let c = if right && self.has_shift_down() {
                HELD_COLUMN
            } else {
                c
            };
            if let Some(remote) = self.remote.as_ref() {
                if let Some(state) = remote.accessory_revision()
                    && let Some(data) = intent(&self.inventory, r, c, self.selected, state, !right)
                {
                    use horizon_protocol::packets::{
                        configuration::CustomPayload, play::Serverbound,
                    };
                    self.send(Serverbound::CustomPayload(CustomPayload {
                        channel: CHANNEL.into(),
                        data,
                    }));
                }
            } else if let Some(data) = intent(&self.inventory, r, c, self.selected, 0, !right)
                && let Some((i, msg)) = apply_intent(&mut self.inventory, self.selected, 0, &data)
            {
                self.accessory_sound(i, msg);
                self.message = Some((msg.to_owned(), std::time::Instant::now()));
                self.apply_effect_status();
            }
        }
        true
    }
}
#[test]
fn panel_matches_slot_order_belt_and_dormant_marks() {
    let mut items = vec![];
    for name in [
        "belt_of_beginner",
        "unbreakable_skull",
        "ring_of_grudged",
        "ring_of_grudged",
        "ring_of_grudged",
    ] {
        let mut s = ItemStack::new(&format!("cataclysm:{name}"), 1);
        assert!(toggle(&mut s, true));
        items.push(Some(s));
    }
    assert_eq!(row(&items, "talisman"), (2, vec![1]));
    assert_eq!(row(&items, "rings"), (2, vec![2, 3]));
    assert_eq!(icon_at(61., 75.), Some((3, 1)));
    assert_eq!(icon_at(59., 75.), None);
    assert_eq!(icon_at(41., 150.), None);
    change(&mut items, 0);
    assert_eq!(row(&items, "talisman"), (0, vec![]));
    assert!(
        hint(&items, 1, items[1].as_ref().unwrap())
            .unwrap()
            .contains("Dormant")
    );
    change(&mut items, 2);
    assert_eq!(row(&items, "rings"), (2, vec![3, 4]));
}

#[test]
fn brand_probability_uses_active_hands_only() {
    let mut items = vec![Some(ItemStack::new("cataclysm:blazing_grips", 1)); 3];
    assert!(!active(&items).brand(|| panic!("unequipped must not draw")));
    change(&mut items, 0);
    assert!(active(&items).brand(|| 0.149));
    assert!(!active(&items).brand(|| 0.15));
    change(&mut items, 1);
    toggle(items[2].as_mut().unwrap(), true);
    assert!(active(&items).brand(|| 0.299));
    assert!(!active(&items).brand(|| 0.30));
}

#[test]
fn panel_selection_respects_capacity_and_slot_type() {
    let mut items = [
        "sticky_gloves",
        "sturdy_boots",
        "belt_of_beginner",
        "unbreakable_skull",
    ]
    .map(|s| Some(ItemStack::new(&format!("cataclysm:{s}"), 1)));
    let row_idx = |name: &str| ROWS.iter().position(|r| r.0 == name).unwrap();
    let hands = row_idx("hands");
    assert_eq!(panel_selection(&items, hands, 0, 1), None);
    assert_eq!(panel_selection(&items, hands, 0, 0), Some(0));
    assert_eq!(change(&mut items, 0), Some("Accessory equipped"));
    assert_eq!(panel_selection(&items, hands, 1, 0), None);
    assert_eq!(panel_selection(&items, hands, 0, 1), Some(0));
    assert_eq!(panel_selection(&items, row_idx("talisman"), 0, 3), None);
    change(&mut items, 2);
    assert_eq!(panel_selection(&items, row_idx("talisman"), 0, 3), Some(3));
    assert_eq!(panel_selection(&items, hands, 2, 0), None);
    assert_eq!(
        equip_sound("cataclysm:sticky_gloves"),
        Some("minecraft:entity.slime.squish")
    );
}

#[test]
fn panel_matches_scan_after_every_inventory_rotation() {
    let mut slots = vec![None; 36];
    for (i, id) in [
        "sturdy_boots",
        "chitin_claw",
        "belt_of_beginner",
        "vitality_ankh",
        "ring_of_grudged",
        "unbreakable_skull",
        "sticky_gloves",
        "blazing_grips",
        "ring_of_grudged",
        "ring_of_grudged",
    ]
    .iter()
    .enumerate()
    {
        let mut s = ItemStack::new(&format!("cataclysm:{id}"), 1);
        assert!(toggle(&mut s, true));
        slots[i] = Some(s);
    }
    fn scan(slots: &[Option<ItemStack>], name: &str) -> (usize, Vec<usize>) {
        let cap = limit(name, *rules().layout.get(name).unwrap_or(&0), belt(slots)) as usize;
        let v = slots
            .iter()
            .enumerate()
            .filter_map(|(i, opt)| {
                let s = opt.as_ref()?;
                (marked(s) && slot(s)?.0 == name).then_some(i)
            })
            .take(cap)
            .collect();
        (cap, v)
    }
    for _ in 0..36 {
        let rows = panel(&slots);
        for (i, (name, _)) in ROWS.iter().enumerate() {
            assert_eq!(
                (rows[i].cap, rows[i].selected().to_vec()),
                scan(&slots, name)
            );
        }
        slots.rotate_left(1);
    }
    if std::env::var_os("HERPS_PANEL_BENCH").is_some() {
        use std::{hint::black_box, time::Instant};
        let start = Instant::now();
        for _ in 0..5000 {
            for (name, _) in ROWS {
                black_box(scan(black_box(&slots), name));
            }
        }
        let old = start.elapsed();
        let start = Instant::now();
        for _ in 0..5000 {
            black_box(panel(black_box(&slots)));
        }
        eprintln!(
            "5000 layouts, 36 slots, old {:?}, new {:?}",
            old,
            start.elapsed()
        );
    }
}

// The client sends only an intent. The host re-derives the slot and item
// from the current guest inventory, never taking a stack or NBT from the wire.
pub(in crate::game) const CHANNEL: &str = "herps:accessory_v1";
fn request(
    items: &[Option<ItemStack>],
    r: usize,
    c: usize,
    held: usize,
    state: i32,
) -> Option<[u8; 8]> {
    if held >= 9 || !(0..=32767).contains(&state) {
        return None;
    }
    let i = panel_selection(items, r, c, held)?;
    if i >= 36 {
        return None;
    }
    let stack = items.get(i)?.as_ref()?;
    let key = rules()
        .tags
        .keys()
        .position(|k| k.as_str() == stack.item.as_ref())?;
    let [a, b] = (state as u16).to_be_bytes();
    Some([
        a,
        b,
        r as u8,
        c as u8,
        held as u8,
        i as u8,
        u8::try_from(key).ok()?,
        u8::from(marked(stack)),
    ])
}

fn checked_slot(
    items: &[Option<ItemStack>],
    held: usize,
    state: i32,
    data: &[u8],
) -> Option<usize> {
    let [_, _, r, c, _, i, _, _] = *data else {
        return None;
    };
    (request(items, r.into(), c.into(), held, state)?.as_slice() == data).then_some(i.into())
}

// A swap extends a normal intent with the incoming item key. No stack
// contents cross the wire. The host derives both items again at commit time.
fn intent(
    items: &[Option<ItemStack>],
    r: usize,
    c: usize,
    held: usize,
    state: i32,
    swap: bool,
) -> Option<Vec<u8>> {
    let mut bytes = request(items, r, c, held, state)?.to_vec();
    if swap {
        let incoming = items.get(held)?.as_ref()?;
        if c >= 2 || bytes[7] != 1 || marked(incoming) || slot(incoming)?.0 != ROWS.get(r)?.0 {
            return None;
        }
        let key = rules()
            .tags
            .keys()
            .position(|k| k.as_str() == incoming.item.as_ref())?;
        bytes[2] |= 0x80; // A truncated swap must never decode as a toggle.
        bytes.push(u8::try_from(key).ok()?);
    }
    Some(bytes)
}

fn apply_intent(
    items: &mut [Option<ItemStack>],
    held: usize,
    state: i32,
    data: &[u8],
) -> Option<(usize, &'static str)> {
    if data.len() == 8 {
        let i = checked_slot(items, held, state, data)?;
        return Some((i, change(items, i)?));
    }
    let [_, _, r, c, _, old, _, _, _] = *data else {
        return None;
    };
    let r = r & 0x7f;
    if intent(items, r.into(), c.into(), held, state, true)?.as_slice() != data {
        return None;
    }
    let old = usize::from(old);
    // Only commit if both toggles succeed and the replacement becomes active.
    // This also protects dormant duplicates which can win by inventory order.
    let mut next = items.to_vec();
    if change(&mut next, old)? != "Accessory removed"
        || change(&mut next, held)? != "Accessory equipped"
        || !panel(&next)[usize::from(r)].selected().contains(&held)
    {
        return None;
    }
    items[old] = next[old].take();
    items[held] = next[held].take();
    Some((held, "Accessory equipped"))
}

impl Game<'_> {
    pub(in crate::game) fn guest_accessory(
        &mut self,
        host: &mut crate::game::lan::LanHost,
        gi: usize,
        data: &[u8],
    ) {
        let g = &host.hub.guests[gi];
        if !host.hub.accessory_preview()
            || !host.hub.here(g)
            || !g.loaded
            || g.dead
            || g.spectator()
            || g.menu.is_some()
            || g.carried.is_some()
            || super::stun::active(&g.effects)
            || g.effects.get("cataclysm:ghost_form").is_some()
        {
            return;
        }
        if !matches!(data.len(), 8 | 9)
            || data[4] as usize != g.selected
            || i32::from(u16::from_be_bytes([data[0], data[1]])) != g.menu_state
        {
            return;
        }
        let (held, revision) = (g.selected, g.menu_state);
        let conn = g.conn;
        if self.as_guest(host, conn, |game| {
            if game.action_locked()
                || game
                    .player
                    .as_ref()
                    .is_none_or(|p| p.health.dead_or_dying())
            {
                return false;
            }
            let Some((i, msg)) = apply_intent(&mut game.inventory, held, revision, data) else {
                return false;
            };
            if msg == "Accessory slot full" {
                return false;
            }
            game.accessory_sound(i, msg);
            game.apply_effect_status();
            true
        }) == Some(true)
        {
            // Advance inventory revision immediately, before a queued second click.
            host.hub.send_inventory(gi);
        }
    }
}
#[cfg(test)]
mod packet_tests {
    use super::*;
    fn inventory() -> Vec<Option<ItemStack>> {
        let mut v = vec![None; 36];
        for (i, id) in [
            (0, "sturdy_boots"),
            (1, "belt_of_beginner"),
            (2, "unbreakable_skull"),
            (3, "ring_of_grudged"),
            (4, "ring_of_grudged"),
        ] {
            v[i] = Some(ItemStack::new(&format!("cataclysm:{id}"), 1));
        }
        v
    }
    #[test]
    fn stale_or_forged_intents_cannot_toggle_another_slot() {
        let mut inv = inventory();
        let data = request(&inv, 6, 0, 0, 32767).unwrap();
        assert_eq!(checked_slot(&inv, 0, 32767, &data), Some(0));
        for k in 0..8 {
            let mut bad = data;
            bad[k] ^= 0x80;
            assert_eq!(checked_slot(&inv, 0, 32767, &bad), None);
            assert_eq!(checked_slot(&inv, 0, 32767, &data[..k]), None);
        }
        assert_eq!(checked_slot(&inv, 0, 32767, &[0; 9]), None);
        assert_eq!(checked_slot(&inv, 0, 0, &data), None);
        assert_eq!(checked_slot(&inv, 1, 32767, &data), None);
        change(&mut inv, 0);
        assert_eq!(checked_slot(&inv, 0, 32767, &data), None);
        let remove = request(&inv, 6, 0, 1, 0).unwrap();
        assert_eq!(checked_slot(&inv, 1, 0, &remove), Some(0));
    }
    #[test]
    fn belt_loss_and_identical_ring_reordering_invalidate_clicks() {
        let mut inv = inventory();
        assert!(request(&inv, 5, 0, 2, 0).is_none());
        change(&mut inv, 1);
        let equip = request(&inv, 5, 0, 2, 1).unwrap();
        inv[1] = None;
        assert!(checked_slot(&inv, 2, 1, &equip).is_none());
        change(&mut inv, 3);
        change(&mut inv, 4);
        let remove = request(&inv, 3, 1, 0, 2).unwrap();
        assert_eq!(checked_slot(&inv, 0, 2, &remove), Some(4));
        inv.swap(4, 30);
        assert!(checked_slot(&inv, 0, 2, &remove).is_none());
    }
    #[test]
    fn held_intent_removes_dormant_talisman_after_belt_loss() {
        let mut inv = inventory();
        change(&mut inv, 1);
        change(&mut inv, 2);
        inv[1] = None;
        assert_eq!(active(&inv).skulls, 0);
        let data = request(&inv, 5, HELD_COLUMN, 2, 32).unwrap();
        assert_eq!(checked_slot(&inv, 2, 32, &data), Some(2));
        assert_eq!(checked_slot(&inv, 2, 33, &data), None);
        assert_eq!(checked_slot(&inv, 3, 32, &data), None);
        assert_eq!(request(&inv, 3, HELD_COLUMN, 2, 32), None);
        assert_eq!(change(&mut inv, 2), Some("Accessory removed"));
        assert_eq!(checked_slot(&inv, 2, 32, &data), None);
        assert_eq!(request(&inv, 5, HELD_COLUMN, 2, 33), None);
    }

    #[test]
    fn held_intent_selects_exact_duplicate_and_respects_capacity() {
        let mut inv = inventory();
        inv[5] = inv[3].clone();
        change(&mut inv, 3);
        change(&mut inv, 4);
        assert_eq!(change(&mut inv, 5), Some("Accessory slot full"));
        let data = request(&inv, 3, HELD_COLUMN, 4, 1).unwrap();
        let i = checked_slot(&inv, 4, 1, &data).unwrap();
        assert_eq!(change(&mut inv, i), Some("Accessory removed"));
        assert_eq!(row(&inv, "rings").1, vec![3]);
        assert_eq!(checked_slot(&inv, 4, 1, &data), None);
    }

    fn necklaces() -> Vec<Option<ItemStack>> {
        let mut inv = inventory();
        inv[0] = Some(ItemStack::new("cataclysm:vitality_ankh", 1));
        inv[8] = Some(ItemStack::new("cataclysm:berserker_soul_amulet", 1));
        change(&mut inv, 0);
        inv
    }
    #[test]
    fn swap_replaces_modifiers_once_and_rejects_replay() {
        let mut inv = necklaces();
        let data = intent(&inv, 1, 0, 8, 33, true).unwrap();
        assert_eq!(
            apply_intent(&mut inv, 8, 33, &data),
            Some((8, "Accessory equipped"))
        );
        assert!(active(&inv).amulet && !active(&inv).heal);
        assert!(apply_intent(&mut inv, 8, 33, &data).is_none());
        let back = intent(&inv, 1, 0, 0, 34, true).unwrap();
        apply_intent(&mut inv, 0, 34, &back).unwrap();
        assert!(active(&inv).heal && !active(&inv).amulet);
    }
    #[test]
    fn swap_rejects_stale_state_changed_item_and_wrong_row() {
        let mut inv = necklaces();
        let mut data = intent(&inv, 1, 0, 8, 33, true).unwrap();
        assert!(intent(&inv, 1, 0, 3, 33, true).is_none());
        assert!(intent(&inv, 1, HELD_COLUMN, 8, 33, true).is_none());
        assert!(apply_intent(&mut inv, 8, 34, &data).is_none());
        assert!(apply_intent(&mut inv, 7, 33, &data).is_none());
        assert!(apply_intent(&mut inv, 8, 33, &data[..8]).is_none());
        data[8] ^= 1;
        assert!(apply_intent(&mut inv, 8, 33, &data).is_none());
        data[8] ^= 1;
        inv[8] = Some(ItemStack::new("cataclysm:vitality_ankh", 1));
        assert!(apply_intent(&mut inv, 8, 33, &data).is_none());
        assert_eq!(row(&inv, "necklace").1, vec![0]);
    }
    #[test]
    fn failed_swap_keeps_both_original_stacks() {
        use horizon_client::item_data::canon_stack;
        let mut inv = necklaces();
        inv[8]
            .as_mut()
            .unwrap()
            .data_mut()
            .other
            .push((CUSTOM.into(), Tag::Int(7)));
        let before = [0, 8].map(|i| canon_stack(inv[i].as_ref()));
        let data = intent(&inv, 1, 0, 8, 12, true).unwrap();
        assert!(apply_intent(&mut inv, 8, 12, &data).is_none());
        assert_eq!(before, [0, 8].map(|i| canon_stack(inv[i].as_ref())));
    }
    #[test]
    fn belt_swap_keeps_talisman_active_in_full_inventory() {
        let mut inv = inventory();
        inv[0] = Some(ItemStack::new("cataclysm:belt_of_monstrosity", 1));
        for s in &mut inv[5..] {
            *s = Some(ItemStack::new("minecraft:stone", 64));
        }
        change(&mut inv, 1);
        change(&mut inv, 2);
        let data = intent(&inv, 4, 0, 0, 2, true).unwrap();
        apply_intent(&mut inv, 0, 2, &data).unwrap();
        assert_eq!(active(&inv).skulls, 1);
        assert_eq!(row(&inv, "waist").1, vec![0]);
        assert_eq!(inv.iter().flatten().count(), 36);
    }

    #[test]
    fn guest_packet_survives_play_codec_without_touching_other_inventory() {
        use horizon_protocol::packets::{configuration::CustomPayload, play::Serverbound as S};
        let mut first = inventory();
        let other = first.clone();
        let data = request(&first, 6, 0, 0, 45).unwrap().to_vec();
        let packet = S::CustomPayload(CustomPayload {
            channel: CHANNEL.into(),
            data,
        });
        let raw = packet.encode();
        assert!(!raw.is_empty());
        use horizon_protocol::connection::{Connection, Pipe};
        let (sender, receiver) = Pipe::pair();
        Connection::local(sender).send(&raw).unwrap();
        let (id, bytes) = Connection::local(receiver).recv().unwrap();
        let S::CustomPayload(p) = S::decode(id, &bytes).unwrap() else {
            unreachable!()
        };
        assert_eq!(p.channel, CHANNEL);
        let i = checked_slot(&first, 0, 45, &p.data).unwrap();
        assert_eq!(change(&mut first, i), Some("Accessory equipped"));
        assert!(active(&first).boots && !active(&other).boots);
        assert_eq!(
            first.iter().flatten().count(),
            other.iter().flatten().count()
        );
    }
}

// Cataclysm 3.33 LivingEntityMixin uses a player-wide item cooldown.
// Storing it on a stack would let a spare skull bypass the cooldown.
pub(in crate::game) const SKULL: &str = "cataclysm:unbreakable_skull";
const SKULL_TICKS: u16 = 900;

fn prevent_stun(items: &[Option<ItemStack>], remaining: &mut u16) -> bool {
    if *remaining != 0 || active(items).skulls == 0 {
        return false;
    }
    *remaining = SKULL_TICKS;
    true
}

impl Game<'_> {
    pub(in crate::game) fn skull_blocks_stun(&mut self) -> bool {
        if self.remote.is_some()
            || self.creative
            || self.spectator()
            || self.cooldowns.is_on_cooldown(SKULL)
            || !prevent_stun(&self.inventory, &mut self.potions.effects.herps_skull_ticks)
        {
            return false;
        }
        self.add_cooldown(SKULL.into(), i32::from(SKULL_TICKS));
        true
    }
}

// A reconnect creates a new item timer map. Re-send the remaining time
// once, before counting down, so the server and guest agree on expiry.
pub(in crate::game) fn tick_skull(
    remaining: &mut u16,
    timers: &mut horizon_client::cooldowns::Cooldowns,
) -> Option<i32> {
    if *remaining == 0 {
        return None;
    }
    let restored = (!timers.is_on_cooldown(SKULL)).then_some(i32::from(*remaining));
    if let Some(duration) = restored {
        timers.add(SKULL.into(), duration);
    }
    *remaining -= 1;
    restored
}

#[cfg(test)]
mod skull_tests {
    use super::*;
    use horizon_client::cooldowns::Cooldowns;

    fn equipped() -> Vec<Option<ItemStack>> {
        let mut items = vec![
            Some(ItemStack::new("cataclysm:belt_of_beginner", 1)),
            Some(ItemStack::new(SKULL, 1)),
            Some(ItemStack::new(SKULL, 1)),
        ];
        for i in 0..3 {
            assert_eq!(change(&mut items, i), Some("Accessory equipped"));
        }
        items
    }

    #[test]
    fn dormant_skulls_do_not_spend_a_charge_and_duplicates_share_one_timer() {
        let mut items = equipped();
        let mut ticks = 0;
        change(&mut items, 0);
        assert!(!prevent_stun(&items, &mut ticks));
        assert_eq!(ticks, 0);
        change(&mut items, 0);
        assert!(prevent_stun(&items, &mut ticks));
        change(&mut items, 1);
        assert!(!prevent_stun(&items, &mut ticks));
        assert_eq!(ticks, 900);
    }

    #[test]
    fn recharge_is_per_player_and_survives_reconnect_and_milk() {
        let items = equipped();
        let mut a = super::super::PlayerEffects::default();
        let mut b = super::super::PlayerEffects::default();
        assert!(prevent_stun(&items, &mut a.herps_skull_ticks));
        let mut timers = Cooldowns::default();
        timers.add(SKULL.into(), 900);
        for tick in 0..900 {
            if tick == 300 {
                super::super::cursium::cleanse(&mut a);
                timers = Cooldowns::default();
                assert!(prevent_stun(&items, &mut b.herps_skull_ticks));
            }
            assert!(!prevent_stun(&items, &mut a.herps_skull_ticks));
            assert_eq!(
                tick_skull(&mut a.herps_skull_ticks, &mut timers),
                (tick == 300).then_some(600)
            );
            timers.tick();
            assert_eq!(timers.is_on_cooldown(SKULL), tick < 899);
        }
        assert!(prevent_stun(&items, &mut a.herps_skull_ticks));
        assert_eq!(b.herps_skull_ticks, 900);
    }
}

fn skull_status(timers: &horizon_client::cooldowns::Cooldowns) -> String {
    match timers
        .herps_remaining(SKULL)
        .clamp(0, i32::from(SKULL_TICKS))
    {
        0 => "Guard ready".into(),
        n => format!("Guard {}s", (n + 19) / 20),
    }
}
#[cfg(test)]
#[test]
fn skull_status_uses_remaining_ticks_after_reconnect() {
    let mut timers = horizon_client::cooldowns::Cooldowns::default();
    timers.add(SKULL.into(), 900);
    assert_eq!(skull_status(&timers), "Guard 45s");
    timers = horizon_client::cooldowns::Cooldowns::default();
    let mut remaining = 21;
    assert_eq!(tick_skull(&mut remaining, &mut timers), Some(21));
    assert_eq!(skull_status(&timers), "Guard 2s");
    for _ in 0..20 {
        timers.tick();
        assert_eq!(skull_status(&timers), "Guard 1s");
    }
    timers.tick();
    assert_eq!(skull_status(&timers), "Guard ready");
}
