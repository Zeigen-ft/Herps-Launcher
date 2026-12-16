//! Server adapter for the reviewed Curios tag subset. Each host token denotes
//! one unique stack. The host owns inventory, item tags and modifier values.
use herps_compat::Slots;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};

type Layout = BTreeMap<String, u8>;
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Snapshot {
    pub revision: u64,
    pub slots: BTreeMap<String, Vec<Option<String>>>,
}

pub struct Equipment {
    slots: Slots,
    revision: u64,
    layout: Layout,
}

fn eligible(slot: &str, tags: &[String]) -> bool {
    tags.iter()
        .filter_map(|tag| tag.strip_prefix("curios:"))
        .any(|name| !name.is_empty() && (name == slot || name == "curio" || slot == "curio"))
}

impl Equipment {
    pub fn new(layout: Layout) -> Result<Self, String> {
        let mut known: Vec<String> = serde_json::from_str(include_str!("../slots.json")).unwrap();
        known.extend(Cataclysm::load().layout.into_keys());
        let mut slots = Slots::default();
        for (name, count) in &layout {
            if *count == 0 || !known.contains(name) {
                return Err("unsupported layout".into());
            }
            slots.define(name, *count);
        }
        Ok(Self {
            slots,
            layout,
            revision: 0,
        })
    }

    // Only materialize a view on inventory changes, saves or join.
    pub fn snapshot(&self) -> Snapshot {
        Snapshot {
            revision: self.revision,
            slots: serde_json::from_value(serde_json::to_value(&self.slots).unwrap()).unwrap(),
        }
    }

    /// Validate every saved token against the current authoritative stack registry.
    /// Reject changed layouts without overwriting the original save.
    pub fn restore(
        layout: Layout,
        saved: Snapshot,
        tags: &BTreeMap<String, Vec<String>>,
    ) -> Result<Self, String> {
        let mut state = Self::new(layout)?;
        if !state.layout.keys().eq(saved.slots.keys()) {
            return Err("slot set changed".into());
        }
        let mut seen = BTreeSet::new();
        for (name, items) in saved.slots {
            if items.len() != state.layout[&name] as usize {
                return Err("slot count changed".into());
            }
            for (i, item) in items.into_iter().enumerate() {
                if let Some(id) = item {
                    if id.is_empty()
                        || !seen.insert(id.clone())
                        || !tags.get(&id).is_some_and(|t| eligible(&name, t))
                    {
                        return Err("invalid saved accessory".into());
                    }
                    state.slots.swap(&name, i, Some(id))?;
                }
            }
        }
        state.revision = saved.revision;
        Ok(state)
    }

    /// Pass an actual server inventory cell. A rejected edit leaves both sides unchanged.
    pub fn exchange(
        &mut self,
        expected: u64,
        name: &str,
        index: usize,
        cell: &mut Option<String>,
        tags: &BTreeMap<String, Vec<String>>,
    ) -> Result<(), String> {
        if expected != self.revision {
            return Err("stale inventory".into());
        }
        let next = expected.checked_add(1).ok_or("revision exhausted")?;
        if let Some(id) = cell.as_ref() {
            if id.is_empty() || !tags.get(id).is_some_and(|t| eligible(name, t)) {
                return Err("ineligible accessory".into());
            }
            if self.snapshot().equipped().any(|token| token == id) {
                return Err("duplicate stack".into());
            }
        }
        *cell = self.slots.swap(name, index, cell.clone())?;
        self.revision = next;
        Ok(())
    }

    /// Host chooses keep or drop and commits the returned tokens with the player save.
    pub fn death(&mut self, keep: bool) -> Result<Vec<String>, String> {
        if keep {
            return Ok(vec![]);
        }
        let mut empty = Self::new(self.layout.clone())?;
        empty.revision = self.revision.checked_add(1).ok_or("revision exhausted")?;
        let drops = self
            .snapshot()
            .slots
            .into_values()
            .flatten()
            .flatten()
            .collect();
        *self = empty;
        Ok(drops)
    }
}

impl Snapshot {
    pub fn equipped(&self) -> impl Iterator<Item = &str> {
        self.slots.values().flatten().filter_map(Option::as_deref)
    }
    /// Recalculate from the base, so removing a stack removes its contribution.
    pub fn attributes<T>(&self, base: T, apply: impl FnMut(T, &str) -> T) -> T {
        self.equipped().fold(base, apply)
    }
    /// For trusted server snapshots within one player lifetime only.
    pub fn receive(&mut self, next: Self) -> bool {
        if next.revision <= self.revision {
            return false;
        }
        *self = next;
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn layout() -> Layout {
        BTreeMap::from([("ring".into(), 2), ("curio".into(), 1)])
    }
    fn tags() -> BTreeMap<String, Vec<String>> {
        BTreeMap::from([
            ("a".into(), vec!["curios:ring".into()]),
            ("b".into(), vec!["curios:belt".into()]),
            ("c".into(), vec!["curios:curio".into()]),
        ])
    }
    #[test]
    fn tag_scope_and_transaction() {
        let mut e = Equipment::new(layout()).unwrap();
        let mut cell = Some("b".into());
        assert!(e.exchange(0, "ring", 0, &mut cell, &tags()).is_err());
        assert!(e.exchange(0, "curio", 1, &mut cell, &tags()).is_err());
        assert_eq!(cell.as_deref(), Some("b"));
        e.exchange(0, "curio", 0, &mut cell, &tags()).unwrap();
        assert_eq!(cell, None);
        let mut any = Some("c".into());
        e.exchange(1, "ring", 1, &mut any, &tags()).unwrap();
        let mut duplicate = Some("b".into());
        assert!(e.exchange(2, "ring", 0, &mut duplicate, &tags()).is_err());
        assert!(e.exchange(2, "curio", 0, &mut duplicate, &tags()).is_err());
        assert!(!eligible("curio", &["other:ring".into()]));
        assert!(Equipment::new(BTreeMap::from([("unregistered".into(), 1)])).is_err());
    }
    #[test]
    fn swap_reload_and_clear_modifiers() {
        let mut e = Equipment::new(layout()).unwrap();
        let mut cell = Some("a".into());
        e.exchange(0, "ring", 0, &mut cell, &tags()).unwrap();
        let saved = serde_json::to_vec(&e.snapshot()).unwrap();
        let mut e =
            Equipment::restore(layout(), serde_json::from_slice(&saved).unwrap(), &tags()).unwrap();
        let score = |s: Snapshot| s.attributes(10, |n, id| n + if id == "a" { 3 } else { 1 });
        assert_eq!(score(e.snapshot()), 13);
        let mut other = Some("c".into());
        e.exchange(1, "ring", 0, &mut other, &tags()).unwrap();
        assert_eq!(other.as_deref(), Some("a"));
        assert_eq!(score(e.snapshot()), 11);
        e.exchange(2, "ring", 0, &mut cell, &tags()).unwrap();
        assert_eq!(cell.as_deref(), Some("c"));
        assert_eq!(score(e.snapshot()), 10);
    }
    #[test]
    fn stale_edit_join_and_death() {
        let mut e = Equipment::new(layout()).unwrap();
        let mut client = e.snapshot();
        let mut cell = Some("a".into());
        e.exchange(0, "ring", 0, &mut cell, &tags()).unwrap();
        let joined = e.snapshot();
        assert!(client.receive(joined.clone()));
        assert!(e.exchange(0, "ring", 0, &mut cell, &tags()).is_err());
        assert!(e.death(true).unwrap().is_empty());
        assert_eq!(e.snapshot(), joined);
        assert_eq!(e.death(false).unwrap(), ["a"]);
        assert!(client.receive(e.snapshot()));
        assert!(!client.receive(joined));
        assert_eq!(client.equipped().count(), 0);
        assert!(e.death(false).unwrap().is_empty());
    }
    #[test]
    fn corrupted_and_incompatible_saves() {
        let mut s = Equipment::new(layout()).unwrap().snapshot();
        s.slots.insert("ring".into(), vec![Some("a".into()); 2]);
        assert!(Equipment::restore(layout(), s.clone(), &tags()).is_err());
        s.slots.insert("ring".into(), vec![Some("b".into()), None]);
        assert!(Equipment::restore(layout(), s.clone(), &tags()).is_err());
        s.slots.remove("ring");
        assert!(Equipment::restore(layout(), s, &tags()).is_err());
    }
}

/// Load once per content registry. Tokens remain distinct from registry IDs.
#[derive(Deserialize)]
pub struct Cataclysm {
    layout: Layout,
    tags: BTreeMap<String, Vec<String>>,
}
impl Cataclysm {
    pub fn load() -> Self {
        serde_json::from_str(include_str!("../cat_slots.json")).unwrap()
    }
    pub fn layout(&self) -> Layout {
        self.layout.clone()
    }
    pub fn stack_tags(&self, items: &BTreeMap<String, String>) -> BTreeMap<String, Vec<String>> {
        items
            .iter()
            .filter_map(|(token, id)| self.tags.get(id).map(|tags| (token.clone(), tags.clone())))
            .collect()
    }
}
impl Snapshot {
    pub fn step_height(&self, base: f32, items: &BTreeMap<String, String>) -> f32 {
        if self
            .slots
            .get("feet")
            .into_iter()
            .flatten()
            .flatten()
            .any(|token| items.get(token).map(String::as_str) == Some("cataclysm:sturdy_boots"))
        {
            base + 0.5
        } else {
            base
        }
    }
}
#[test]
fn cataclysm_equipment_roundtrip() {
    let registry = Cataclysm::load();
    assert_eq!(registry.tags.len(), 13);
    assert_eq!(registry.layout.values().sum::<u8>(), 8);
    let mut e = Equipment::new(registry.layout()).unwrap();
    let items = BTreeMap::from([
        ("a".into(), "cataclysm:sturdy_boots".into()),
        ("b".into(), "cataclysm:ring_of_grudged".into()),
    ]);
    let tags = registry.stack_tags(&items);
    let mut cell = Some("a".into());
    assert!(e.exchange(0, "hands", 0, &mut cell, &tags).is_err());
    e.exchange(0, "feet", 0, &mut cell, &tags).unwrap();
    e.exchange(1, "rings", 1, &mut Some("b".into()), &tags)
        .unwrap();
    let mut reloaded = Equipment::restore(registry.layout(), e.snapshot(), &tags).unwrap();
    assert_eq!(reloaded.snapshot().step_height(1., &items), 1.5);
    reloaded.exchange(2, "feet", 0, &mut cell, &tags).unwrap();
    assert_eq!(reloaded.snapshot().step_height(1., &items), 1.);
    assert_eq!(cell.as_deref(), Some("a"));
}
