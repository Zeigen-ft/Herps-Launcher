//! Host-owned HUD rows. This data never crosses the Wasm permission boundary.
fn item_name(id: &str) -> String {
    id.strip_prefix("minecraft:")
        .unwrap_or(id)
        .chars()
        .take(32)
        .collect::<String>()
        .replace('_', " ")
}

pub fn equipment(slot: &str, id: &str, damage: u32, max: u32, count: u32) -> String {
    let name = item_name(id);
    if max != 0 {
        format!("{slot} {name} {}/{max}", max.saturating_sub(damage))
    } else {
        format!("{slot} {name} x{count}")
    }
}

pub fn effect(id: &str, amplifier: i32, ticks: i32) -> String {
    let seconds = (i64::from(ticks) + 19) / 20;
    let duration = if ticks < 0 {
        "infinite".to_string()
    } else {
        format!("{}:{:02}", seconds / 60, seconds % 60)
    };
    format!(
        "{} {} {duration}",
        item_name(id),
        amplifier.saturating_add(1)
    )
}

pub fn visible_effects<'a>(rows: &mut Vec<String>, effects: impl Iterator<Item = (&'a str, i32, i32)>) {
    let mut remaining = 0;
    for (index, (id, level, ticks)) in effects.enumerate() {
        if index < 4 {
            rows.push(effect(id, level, ticks));
        } else {
            remaining += 1;
        }
    }
    if remaining > 0 {
        rows.push(format!("+{remaining} more effects"));
    }
}

pub fn contents<'a>(
    items: impl Iterator<Item = (&'a str, u32)> + ExactSizeIterator,
) -> Vec<String> {
    let total = items.len();
    let mut lines = vec![format!("Shulker {total}/27")];
    lines.extend(
        items
            .take(4)
            .map(|(id, count)| format!("  {} x{count}", item_name(id))),
    );
    if total > 4 {
        lines.push(format!("  +{} more stacks", total - 4));
    }
    lines
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn remaining_durability_and_overdamage() {
        assert_eq!(
            equipment("Head", "minecraft:iron_helmet", 10, 165, 1),
            "Head iron helmet 155/165"
        );
        assert_eq!(equipment("Feet", "boots", 200, 100, 1), "Feet boots 0/100");
    }
    #[test]
    fn offhand_count_keeps_namespace() {
        assert_eq!(
            equipment("Offhand", "custom:apple", 0, 0, 7),
            "Offhand custom:apple x7"
        );
    }
    #[test]
    fn extra_effect_count_is_visible() {
        let mut rows = Vec::new();
        visible_effects(&mut rows, [("speed", 1, 21); 7].into_iter());
        assert_eq!(rows.len(), 5);
        assert_eq!(rows[4], "+3 more effects");
    }
    #[test]
    fn duration_and_level() {
        assert_eq!(effect("speed", 1, 1201), "speed 2 1:01");
        assert_eq!(effect("jump_boost", 0, -1), "jump boost 1 infinite");
    }
    #[test]
    fn shulker_summary_is_bounded() {
        assert_eq!(contents(std::iter::empty()), ["Shulker 0/27"]);
        let lines = contents([("minecraft:stone", 64); 27].into_iter());
        assert_eq!(lines.len(), 6);
        assert_eq!(lines[1], "  stone x64");
        assert_eq!(lines[5], "  +23 more stacks");
    }
}
