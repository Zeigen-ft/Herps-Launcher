//! Run `write` and `read` as separate processes on the same disposable .hmod.
use horizon_mods::{Mods, Snapshot, UiWidget, testing::default_player};
use std::path::Path;

fn main() {
    let mut args = std::env::args_os().skip(1);
    let mode = args.next().expect("pass write or read");
    let location = args.next().expect("pass a disposable .hmod path");
    let mut mods = Mods::load(&[Path::new(&location).to_path_buf()], |_| true, |_| false);
    assert!(mods.is_running(), "{:?}", mods.entries()[0].status);
    let button = |mods: &Mods, id| {
        mods.settings_widgets(0)
            .iter()
            .find_map(|widget| match widget {
                UiWidget::Button(button) if button.id == id => Some(button.label.clone()),
                _ => None,
            })
            .expect("settings button")
    };
    if mode == "write" {
        assert_eq!(button(&mods, 5), "HUD visibility: ON");
        mods.ui_select(0, 1, 0);
        mods.ui_select(0, 4, 0);
        mods.ui_select(0, 4, 0);
        mods.ui_select(0, 5, 0);
        assert_eq!(button(&mods, 5), "HUD visibility: OFF");
        println!("Modified HUD preferences through the WebAssembly settings controls.");
    } else {
        assert_eq!(mode, "read");
        assert_eq!(button(&mods, 1), "Death coordinates: OFF");
        assert_eq!(button(&mods, 2), "Food preview: ON");
        assert_eq!(button(&mods, 4), "Corner: Bottom left");
        assert_eq!(button(&mods, 5), "HUD visibility: OFF");
        let mut player = default_player();
        player.food = 11;
        mods.set_snapshot(Snapshot {
            player: Some(player),
            ..Default::default()
        });
        mods.tick(1);
        assert!(mods.panels().next().is_none());
        mods.ui_select(0, 5, 0);
        mods.tick(2);
        let panel = mods.panels().next().expect("enabled HUD panel");
        assert_eq!(panel.lines[0].text, "Food 11/20");
        for (tick, mapping, expected) in [
            (
                3,
                vec![("key.hotbar.3", "R".to_string(), false)],
                "Slot 3 [R]  stone x8",
            ),
            (4, Vec::new(), "Slot 3  stone x8"),
        ] {
            mods.set_snapshot(Snapshot {
                player: Some(default_player()),
                held: Some(horizon_mods::HeldItem {
                    id: "minecraft:stone".into(),
                    count: 8,
                    slot: 2,
                }),
                mappings: mapping,
                ..Default::default()
            });
            mods.tick(tick);
            assert_eq!(
                mods.panels().next().unwrap().lines.last().unwrap().text,
                expected
            );
        }
        let names = [
            "key.hotbar.1",
            "key.hotbar.2",
            "key.hotbar.3",
            "key.hotbar.4",
            "key.hotbar.5",
            "key.hotbar.6",
            "key.hotbar.7",
            "key.hotbar.8",
            "key.hotbar.9",
        ];
        let labels = ["A", "B", "C", "4", "", "6", "7", "8", "Mouse 5"];
        mods.set_snapshot(Snapshot {
            player: Some(default_player()),
            mappings: names
                .into_iter()
                .zip(labels)
                .map(|(n, l)| (n, l.into(), false))
                .collect(),
            ..Default::default()
        });
        mods.tick(5);
        let lines = &mods.panels().next().unwrap().lines;
        assert_eq!(lines.len(), 4);
        assert_eq!(lines[1].text, "1:A  2:B  3:C");
        assert_eq!(lines[2].text, "4:4  5:-  6:6");
        assert_eq!(lines[3].text, "7:7  8:8  9:Mouse 5");
        println!("All nine bindings displayed with empty hand, unbound and mouse keys.");
        println!("Custom selected-slot binding and legacy fallback passed.");
        println!("WebAssembly restarted with persisted visibility, feature toggle and corner.");
    }
}
