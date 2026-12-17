use horizon_mod_sdk::{
    Mod, Registration, chat, game,
    hud::{self, Corner, Line},
    input, storage,
    ui::{self, ButtonWidget, Widget},
};

mod preferences;
use preferences::Preferences;

struct Overlay {
    prefs: Preferences,
    last: Vec<String>,
    dead: bool,
    location: Option<String>,
}

const CORNERS: [(Corner, &str); 4] = [
    (Corner::TopLeft, "Top left"),
    (Corner::TopRight, "Top right"),
    (Corner::BottomLeft, "Bottom left"),
    (Corner::BottomRight, "Bottom right"),
];
const LABELS: [&str; 3] = [
    "Death coordinates",
    "Food preview",
    "Hotbar keys and selected slot",
];

// Base gains before the hunger and saturation caps. The SDK only exposes hunger.
fn nutrition(id: &str) -> Option<(u32, f32)> {
    Some(match id {
        "minecraft:pufferfish" | "minecraft:tropical_fish" | "cataclysm:lionfish" => (1, 0.2),
        "minecraft:dried_kelp" | "minecraft:potato" => (1, 0.6),
        "minecraft:beetroot" => (1, 1.2),
        "minecraft:cookie" => (2, 0.4),
        "minecraft:poisonous_potato"
        | "minecraft:sweet_berries"
        | "minecraft:glow_berries"
        | "minecraft:cod"
        | "minecraft:salmon"
        | "minecraft:chicken"
        | "minecraft:melon_slice"
        | "minecraft:mutton"
        | "adventurez:iguana_meat"
        | "adventurez:skunk_meat" => (2, 1.2),
        "minecraft:rabbit"
        | "minecraft:porkchop"
        | "minecraft:beef"
        | "adventurez:mammoth_meat"
        | "adventurez:rhino_meat"
        | "adventurez:ender_whale_meat"
        | "adventurez:raw_venison"
        | "adventurez:warthog_meat" => (3, 1.8),
        "minecraft:carrot" => (3, 3.6),
        "minecraft:rotten_flesh" => (4, 0.8),
        "minecraft:apple" | "minecraft:chorus_fruit" => (4, 2.4),
        "minecraft:spider_eye" => (2, 3.2),
        "adventurez:cooked_skunk_meat" => (4, 6.4),
        "minecraft:golden_apple" | "minecraft:enchanted_golden_apple" => (4, 9.6),
        "minecraft:bread"
        | "minecraft:baked_potato"
        | "minecraft:cooked_cod"
        | "minecraft:cooked_rabbit" => (5, 6.0),
        "minecraft:honey_bottle" => (6, 1.2),
        "minecraft:cooked_chicken"
        | "minecraft:beetroot_soup"
        | "minecraft:mushroom_stew"
        | "minecraft:suspicious_stew"
        | "adventurez:cooked_iguana_meat" => (6, 7.2),
        "minecraft:cooked_mutton"
        | "minecraft:cooked_salmon"
        | "adventurez:cooked_venison"
        | "adventurez:cooked_warthog_meat" => (6, 9.6),
        "minecraft:golden_carrot"
        | "cataclysm:amethyst_crab_meat"
        | "cataclysm:blessed_amethyst_crab_meat" => (6, 14.4),
        "minecraft:pumpkin_pie" => (8, 4.8),
        "minecraft:cooked_beef"
        | "minecraft:cooked_porkchop"
        | "adventurez:cooked_mammoth_meat"
        | "adventurez:cooked_rhino_meat" => (8, 12.8),
        "adventurez:cooked_ender_whale_meat" => (8, 14.4),
        "minecraft:rabbit_stew" => (10, 12.0),
        _ => return None,
    })
}

fn food_effects(id: &str) -> Option<&'static str> {
    Some(match id {
        "adventurez:iguana_meat" => "30% Hunger 0:30",
        "adventurez:ender_whale_meat" => "50% Blindness 0:05",
        "adventurez:cooked_ender_whale_meat" => "Slow Falling 0:30",
        "adventurez:cooked_warthog_meat" => "Speed 0:30",
        "cataclysm:amethyst_crab_meat" | "cataclysm:blessed_amethyst_crab_meat" => {
            "Regeneration 0:05"
        }
        "cataclysm:lionfish" => "Poison + Nausea 0:03, Water Breathing 4:00",
        _ => return None,
    })
}

impl Overlay {
    fn page(&self) {
        let mut widgets = Vec::new();
        for (id, label) in LABELS.iter().enumerate() {
            let state = if self.prefs.enabled[id] { "ON" } else { "OFF" };
            widgets.push(Widget::Button(ButtonWidget {
                id: id as u32 + 1,
                label: format!("{label}: {state}"),
            }));
        }
        widgets.push(Widget::Button(ButtonWidget {
            id: 4,
            label: format!("Corner: {}", CORNERS[self.prefs.corner].1),
        }));
        widgets.push(Widget::Button(ButtonWidget {
            id: 5,
            label: format!(
                "HUD visibility: {}",
                if self.prefs.visible { "ON" } else { "OFF" }
            ),
        }));
        ui::set_settings(&widgets);
    }

    fn save_preferences(&mut self, next: Preferences) {
        if storage::set("preferences", &next.encode()).is_err() {
            chat::show("Vantage could not save HUD settings.");
            return;
        }
        self.prefs = next;
        self.clear();
        self.page();
    }

    fn clear(&mut self) {
        if !self.last.is_empty() {
            hud::clear();
            self.last.clear();
        }
    }
}
impl Mod for Overlay {
    fn init() -> Result<(Self, Registration), String> {
        let view = Self {
            prefs: Preferences::restore(
                storage::get("preferences").as_deref(),
                storage::get("settings").as_deref(),
                storage::get("visible").as_deref(),
            ),
            last: Vec::new(),
            dead: false,
            location: None,
        };
        input::register_key("toggle", "Toggle Vantage HUD", "key.keyboard.v")?;
        view.page();
        Ok((view, Registration::new().command("vlast").on_tick()))
    }
    fn ui_settings_opened(&mut self) {
        self.page();
    }
    fn ui_select(&mut self, id: u32, _row: u32) {
        let mut next = self.prefs;
        match id {
            1..=3 => next.enabled[id as usize - 1] ^= true,
            4 => next.corner = (next.corner + 1) % CORNERS.len(),
            5 => next.visible = !next.visible,
            _ => return,
        }
        self.save_preferences(next);
    }
    fn tick(&mut self, _tick: u64) {
        for event in input::poll() {
            if let input::Event::KeyDown(key) = event {
                if key == "toggle" {
                    let mut next = self.prefs;
                    next.visible = !next.visible;
                    self.save_preferences(next);
                }
            }
        }
        let Some(p) = game::get_player() else {
            self.clear();
            self.location = None;
            self.dead = false;
            return;
        };
        let mut rows = Vec::new();
        if p.health <= 0.0 {
            if self.prefs.enabled[0] {
                if !self.dead {
                    let line = format!(
                        "You died at {}, {}, {} ({})",
                        p.x.floor(),
                        p.y.floor(),
                        p.z.floor(),
                        p.dimension
                    );
                    chat::show(&line);
                    self.location = Some(line);
                }
                rows.extend(self.location.iter().cloned());
            }
            self.dead = true;
        } else {
            self.dead = false;
            if !self.prefs.visible || !(self.prefs.enabled[1] || self.prefs.enabled[2]) {
                self.clear();
                return;
            }
            let held = input::held();
            if self.prefs.enabled[1] {
                let mut line = format!("Food {}/20", p.food);
                if let Some((points, saturation)) = held.as_ref().and_then(|i| nutrition(&i.id)) {
                    line.push_str(&format!(
                        "  +{} -> {}/20   Sat +{saturation:.1}",
                        points,
                        (points + p.food).min(20)
                    ));
                }
                rows.push(line);
                if let Some(effect) = held.as_ref().and_then(|i| food_effects(&i.id)) {
                    rows.push(effect.to_string());
                }
            }
            if self.prefs.enabled[2] {
                let bindings = [
                    "key.hotbar.1",
                    "key.hotbar.2",
                    "key.hotbar.3",
                    "key.hotbar.4",
                    "key.hotbar.5",
                    "key.hotbar.6",
                    "key.hotbar.7",
                    "key.hotbar.8",
                    "key.hotbar.9",
                ]
                .map(|name| input::mapping(name).map(|state| state.label));
                // Older engines expose just one mapping or none.
                if bindings.iter().all(Option::is_some) {
                    for (group, keys) in bindings.chunks(3).enumerate() {
                        let mut line = String::new();
                        for (i, key) in keys.iter().enumerate() {
                            if i > 0 {
                                line.push_str("  ");
                            }
                            let label = key.as_deref().filter(|k| !k.is_empty()).unwrap_or("-");
                            line.push_str(&format!("{}:{label}", group * 3 + i + 1));
                        }
                        rows.push(line);
                    }
                }
                if let Some(item) = held {
                    let slot = item.slot + 1;
                    let key = bindings
                        .get(item.slot as usize)
                        .and_then(Option::as_deref)
                        .filter(|label| !label.is_empty())
                        .map(|label| format!(" [{label}]"))
                        .unwrap_or_default();
                    rows.push(format!(
                        "Slot {slot}{key}  {} x{}",
                        item.id.split(':').next_back().unwrap_or(""),
                        item.count
                    ));
                }
            }
        }
        if !self.prefs.visible || rows.is_empty() {
            self.clear();
        } else if rows != self.last {
            let lines: Vec<_> = rows
                .iter()
                .map(|text| Line {
                    text: text.clone(),
                    color: if self.dead { 0xff967f } else { 0x91edab },
                })
                .collect();
            hud::set_panel(CORNERS[self.prefs.corner].0, &lines);
            self.last = rows;
        }
    }
    fn command(&mut self, _name: &str, _args: &str) -> Result<Option<String>, String> {
        Ok(Some(self.location.clone().unwrap_or_else(|| {
            "No death recorded in this session".into()
        })))
    }
}
horizon_mod_sdk::export_mod!(Overlay);
