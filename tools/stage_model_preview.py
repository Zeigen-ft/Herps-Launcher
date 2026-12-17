"""Build a disposable source tree for a Herps Studio client preview."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

from prepare_upstream import ROOT, STAMP, prepare

MODELS = ROOT / "native/port_models"


def replace_once(path, old, new):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise ValueError(f"Unexpected engine source at {path}")
    path.write_text(text.replace(old, new), encoding="utf-8")


def integrate(tree):
    render = tree / "crates/horizon-client-render/src"
    client = tree / "crates/horizon-client/src"
    replace_once(render / "lib.rs", "pub mod hud;", "pub mod herps_port_models;\npub mod hud;")
    replace_once(client / "game.rs", "mod creatures;", "mod creatures;\nmod herps_preview;")
    for destination, parts in [
        (render / "herps_port_models.rs", ["src/lib.rs", "preview_registry.rs"]),
        (client / "game/herps_preview.rs", ["client.rs", "horizon.rs"]),
    ]:
        with destination.open("xb") as out:
            for part in parts:
                out.write((MODELS / part).read_bytes() + b"\n")
    shutil.copyfile(ROOT / "native/animation/mod.rs", render / "herps_skeletal.rs")
    replace_once(render / "herps_port_models.rs", '#[path = "../../animation/mod.rs"]',
                 '#[path = "herps_skeletal.rs"]')
    marker = "        // The minimap extra's image (game/extras.rs)."
    replace_once(render / "hud.rs", marker, """        for (model, sprite) in crate::herps_port_models::previews() {
            let ([w, h], pixels) = model.texture();
            images.push((sprite.clone(), w, h, pixels.to_vec()));
        }
""" + marker)
    # Keep Horizon's visibility, packed light, outlines and culling on both paths.
    source = client / "game/creatures.rs"
    text = source.read_text(encoding="utf-8")
    start = text.index("            let render = if layers_only {", text.index("fn mob_geometry("))
    end = text.index("            if is_player {", start)
    original = text[start:end]
    if "self.res.mob_data()" not in original or len(original) > 900:
        raise ValueError("Unknown mob render sequence")
    replace_once(source, original, """            if !super::herps_preview::render(
                mob, alpha as f32, camera, atlas, packed, out,
            ) {
""" + "".join("    " + line for line in original.splitlines(True)) + "            }\n")


def integrate_deer(tree):
    """Add a distinct species in disposable builds only."""
    src = tree / "crates/horizon-client/src"
    mobs = src / "mobs"
    with (mobs / "herps_deer.rs").open("xb") as out:
        out.write((ROOT / "native/deer/herps_deer.rs").read_bytes())
    biome = tree / "crates/horizon-client-render/src/biome.rs"
    with biome.open("ab") as output:
        output.write(b"\n" + (ROOT / "native/deer/forest.rs").read_bytes())
    replace_once(biome, "        let index = list\n            .iter()",
                 "        apply_deer_spawns(root, &mut list)?;\n        let index = list\n            .iter()")
    spawn = mobs / "spawn_rules.rs"
    replace_once(spawn, "        | S::Cow\n", "        | S::Cow\n        | S::HerpsDeer\n")
    ai = mobs / "ai.rs"
    marker = "        Species::Zombie | Species::Husk if m.is_baby() => m.kind.sounds[0],"
    replace_once(ai, marker, "        Species::HerpsDeer => super::herps_deer::voice(m.is_baby())[0],\n" + marker)
    marker = "pub fn voice_sounds(m: &Mob) -> [&'static str; 3] {\n    match m.species() {"
    replace_once(ai, marker, marker + "\n        Species::HerpsDeer => super::herps_deer::voice(m.is_baby()),")
    marker = '        S::Mooshroom => quiet("entity.cow.step"),'
    replace_once(ai, marker, '        S::HerpsDeer => quiet("entity.wolf.step"),\n' + marker)
    replace_once(src / "mobs.rs", "pub mod farm;", "pub mod farm;\npub mod herps_deer;")
    replace_once(src / "mobs.rs", "        Ok(Self { types: out })",
                 "        herps_deer::install(&mut out);\n        Ok(Self { types: out })")
    replace_once(mobs / "species.rs", "    Mannequin,\n}", "    Mannequin,\n    HerpsDeer,\n}")
    # Keep the new ID out of vanilla enumeration. The explicit definition also
    # supplies baby dimensions to Horizon's hitbox and visibility calculations.
    marker = "pub fn def(s: Species) -> &'static Def {"
    replace_once(mobs / "species.rs", marker, """const HERPS_DEER: Def = def!(
    HerpsDeer, "adventurez:deer", "cow#main", "entity/cow/cow_temperate",
    A::Quadruped, ["", "entity.generic.hurt", "entity.generic.death"],
    Some("entity.wolf.step"), Baby::Scale(0.5, None)
);
""" + marker + """
    if s == Species::HerpsDeer {
        return &HERPS_DEER;
    }""")
    marker = "        Family::Farm => farm::register(m),"
    replace_once(mobs / "ai.rs", marker,
                 "        Family::Generic if m.species() == Species::HerpsDeer => super::herps_deer::register(m),\n" + marker)
    replace_once(mobs / "ai.rs", "            | S::Cow\n", "            | S::Cow\n            | S::HerpsDeer\n")
    replace_once(src / "game/chat.rs", "        types.sort();\n        reg.entity_types = types;",
                 """        if reg.summonable.iter().any(|id| id == "adventurez:deer") {
            types.push("adventurez:deer".into());
        }
        types.sort();
        types.dedup();
        reg.entity_types = types;""")
    for filename, name in [("finalize.rs", "ageable"), ("drops.rs", "can_be_baby"), ("drops.rs", "is_animal")]:
        marker = f"pub fn {name}(s: Species) -> bool {{"
        replace_once(mobs / filename, marker, marker + "\n    if s == Species::HerpsDeer { return true; }")
    replace_once(mobs / "drops.rs", '''        let table = format!(
            "minecraft:entities/{}",
            m.kind.id.trim_start_matches("minecraft:")
        );''', '''        let table = if s == Species::HerpsDeer {
            "adventurez:entities/deer".to_owned()
        } else {
            format!("minecraft:entities/{}", m.kind.id.trim_start_matches("minecraft:"))
        };''')
    marker = "fn is_animal(id: &str) -> bool {"
    replace_once(src / "entity_nbt.rs", marker, marker + """
    if id == "adventurez:deer" { return true; }""")
    marker = "    #[test]\n    fn a_forgotten_entity_is_paired_again_at_the_next_tick()"
    pairing = (ROOT / "native/deer/pairing.rs").read_text(encoding="utf-8")
    replace_once(src / "lan/entity.rs", marker, pairing + "\n" + marker)
    lan = src / "game/lan.rs"
    marker = "pub(super) fn baby_index(kind: &str) -> Option<u8> {"
    replace_once(lan, marker, marker + """
    if kind == "adventurez:deer" { return Some(16); }""")
    integrate_custom_mob_audio(src)
    integrate_giddy(src)
    integrate_native_content_network(src)
    integrate_coral(src)
    integrate_bosses(src)
    integrate_menu(src)
    integrate_latency(src)
    integrate_hotbar(src)
    integrate_vantage(src)
    commands = src / "game/commands.rs"
    code = commands.read_text(encoding="utf-8")
    start = code.index("    fn cmd_summon(")
    end = code.index("            match short.as_str() {", start)
    summon = code[start:end]
    if summon.count('&format!("minecraft:{short}")') != 3:
        raise ValueError("Unexpected summon command")
    replace_once(commands, summon, summon.replace('&format!("minecraft:{short}")', 'kind.as_str()'))





def integrate_custom_mob_audio(src):
    creatures = src / "game/creatures.rs"
    marker = "    pub(super) fn spawn_mob_spawned("
    text = creatures.read_text(encoding="utf-8")
    start = text.index("    /// `SummonCommand` and `SpawnEggItem`")
    insertion = text[start:text.index(marker, start)]
    replace_once(creatures, insertion, """    pub(super) fn play_herps_mob_sound(
        &mut self, name: &str, at: [f64; 3], volume: f32, pitch: f32,
    ) {
        if !name.starts_with("adventurez:") {
            self.audio.play(&format!("minecraft:{name}"), Some(at), volume, pitch);
            return;
        }
        self.audio.play(name, Some(at), volume, pitch);
        if self.lan.is_some() {
            self.creatures.lan_sounds.push(NativeSound {
                dimension: match self.dim {
                    Dim::Nether => "minecraft:the_nether",
                    Dim::End => "minecraft:the_end",
                    _ => "minecraft:overworld",
                },
                sound: name.to_owned(),
                at, volume, pitch,
                source: 6, // SoundSource.NEUTRAL
            });
        }
    }

""" + insertion)
    replace_once(creatures, """                let center = t.center();
                for event in std::mem::take(&mut t.outbox) {""",
                 """                let center = t.center();
                let mut sounds = Vec::new();
                for event in std::mem::take(&mut t.outbox) {""")
    replace_once(creatures, """                            self.audio
                                .play(&format!("minecraft:{s}"), Some(center), volume, pitch);""",
                 "                            sounds.push((s, volume, pitch));")
    marker = """        if hurt {
            self.resolve_player_responsible(target, source);"""
    original = creatures.read_text(encoding="utf-8")
    start = original.index("                let mut sounds = Vec::new();")
    end = original.index(marker, start)
    tail = original[start:end]
    before_end = tail.removesuffix("            }\n        }\n")
    if before_end == tail:
        raise ValueError("Unexpected mob hurt sound sequence")
    replace_once(creatures, tail, before_end + """                for (sound, volume, pitch) in sounds {
                    self.play_herps_mob_sound(sound, center, volume, pitch);
                }
            }
        }
""")
    replace_once(creatures, """                    self.audio
                        .play(&format!("minecraft:{name}"), Some(at), volume, pitch)""",
                 "                    self.play_herps_mob_sound(name, at, volume, pitch)")
    replace_once(src / "game.rs", """                        self.audio
                            .play(&format!("minecraft:{s}"), Some(at), volume, pitch);""",
                 "                        self.play_herps_mob_sound(s, at, volume, pitch);")
    marker = """            if host
                .hub
                .registry_id("minecraft:sound_event", &sound.sound)"""
    replace_once(src / "game/lan_particles.rs", marker,
                 marker.replace("if host", 'if !sound.sound.starts_with("adventurez:") && host'))



def integrate_giddy(src):
    mobs = src / "mobs"
    shutil.copyfile(ROOT / "native/giddy/mob.rs", mobs / "herps_giddy.rs")
    for spaces, expr in [(32, "amount(6)"), (20, "(intensity * f64::from(6 << amp) + 0.5) as i32 as f32")]:
        indent = " " * spaces
        marker = f"{indent}let harm = m.potion_harm({expr});"
        replace_once(src / "game/potions.rs", marker,
                     indent + "if !horizon_client::mobs::herps_giddy::accepts_potion_hit(m) { continue; }\n" + marker)
    marker = "pub mod herps_deer;"
    replace_once(src / "mobs.rs", marker, marker + "\npub mod herps_giddy;")
    marker = "        herps_deer::install(&mut out);"
    replace_once(src / "mobs.rs", marker, marker + """
        if preview_features & crate::herps_deer_network::GIDDY != 0 {
            herps_giddy::install(&mut out);
        }
        if preview_features & crate::herps_deer_network::REINFORCED != 0 {
            herps_giddy::reinforced(&mut out);
        }""")
    replace_once(mobs / "species.rs", "    HerpsDeer,\n}", "    HerpsDeer,\n    HerpsGiddyBlaze,\n    HerpsReinforced,\n}")
    marker = "    if s == Species::HerpsDeer {"
    replace_once(mobs / "species.rs", marker, """    if s == Species::HerpsReinforced { return def(Species::Blaze); }
    if s == Species::HerpsGiddyBlaze {
        return def(Species::Creeper);
    }
""" + marker)
    marker = "        Family::Farm => farm::register(m),"
    replace_once(mobs / "ai.rs", marker, """        Family::Generic if matches!(m.species(), Species::HerpsGiddyBlaze | Species::HerpsReinforced) => super::herps_giddy::register(m),
""" + marker)
    marker = "    pub fn within_melee_range(&self, t: &TargetInfo) -> bool {"
    replace_once(mobs / "goals.rs", marker, marker + """
        if self.species() == Species::HerpsReinforced { return self.distance_sqr(t.position) <= 1.; }
        if self.species() == Species::HerpsGiddyBlaze {
            return super::herps_giddy::within_reach(self, t);
        }""")
    marker = '        S::HerpsDeer => quiet("entity.wolf.step"),'
    replace_once(mobs / "ai.rs", marker, marker + '\n        S::HerpsGiddyBlaze => quiet("block.nether_bricks.step"),')
    marker = '            "adventurez:entities/deer".to_owned()'
    replace_once(mobs / "drops.rs", marker, marker + """
        } else if s == Species::HerpsReinforced {
            "stalwart_dungeons:entities/reinforced_blaze".to_owned()
        } else if s == Species::HerpsGiddyBlaze {
            "stalwart_dungeons:entities/giddy_blaze".to_owned()""")
    marker = '        if reg.summonable.iter().any(|id| id == "adventurez:deer") {'
    damage = "        axolotl::before_damage(self, amount, &source);"
    replace_once(src / "mobs.rs", damage, """        if self.species() == Species::HerpsReinforced && matches!(source.kind, DamageKind::Fall | DamageKind::Arrow) { return false; }
""" + damage)
    replace_once(src / "game/chat.rs", marker, """        if reg.summonable.iter().any(|id| id == "stalwart_dungeons:reinforced_blaze") {
            types.push("stalwart_dungeons:reinforced_blaze".into());
        }
        if reg.summonable.iter().any(|id| id == "stalwart_dungeons:giddy_blaze") {
            types.push("stalwart_dungeons:giddy_blaze".into());
        }
""" + marker)



def integrate_native_content_network(src):
    shutil.copyfile(ROOT / "native/deer/network.rs", src / "herps_deer_network.rs")
    replace_once(src / "lib.rs", "pub mod mobs;", "pub mod mobs;\npub mod herps_deer_network;")
    data = src / "lan/data.rs"
    replace_once(data, "    pub content_identity: Option<[u8; 32]>,",
                 "    pub content_identity: Option<[u8; 32]>,\n    pub preview_features: u8,")
    replace_once(data, "            content_identity: None,",
                 "            content_identity: None,\n            preview_features: 0,")
    replace_once(data, "            content_identity,\n            builtin,",
                 """            preview_features: crate::herps_deer_network::active(resources),
            content_identity,
            builtin,""")
    # Reload cannot change the entity protocol of connected peers.
    marker = "        self.dynamic = kept.dynamic.clone();"
    replace_once(data, marker, "        self.preview_features = kept.preview_features;\n" + marker)

    conn = src / "lan/conn.rs"
    replace_once(conn, "    let sync_data = shared.sync();\n    let sync: &SyncData = &sync_data;\n", "")
    marker = "    c.send(\n        &login::Clientbound::LoginFinished("
    replace_once(conn, marker, """    let sync_data = shared.sync();
    let sync: &SyncData = &sync_data;
    if sync.preview_features != 0
        && !crate::herps_deer_network::negotiate(c, sync.preview_features).map_err(e)?
    {
        let reason = horizon_world::nbt::Tag::String(
            horizon_world::nbt::JavaString::from(crate::herps_deer_network::MISMATCH),
        );
        login_disconnect(c, &reason);
        return Ok(None);
    }
""" + marker)
    replace_once(conn, '    if brand == "horizon"\n        && let Some(hash) = sync.content_identity',
                 '    if (brand == "horizon" || sync.preview_features != 0)\n        && let Some(hash) = sync.content_identity')
    # The experimental type uses an agreed extension ID, never a vanilla type.
    hub = src / "lan/hub.rs"
    marker = '    let id = sync.builtin.get("minecraft:entity_type")?.id(kind)?;'
    replace_once(hub, marker, """    let enabled = sync.preview_features;
    if kind == crate::herps_deer_network::ID {
        return (enabled & crate::herps_deer_network::DEER != 0)
            .then_some(crate::herps_deer_network::WIRE_TYPE);
    }
    if kind == crate::herps_deer_network::REINFORCED_ID {
        return (enabled & crate::herps_deer_network::REINFORCED != 0)
            .then_some(crate::herps_deer_network::REINFORCED_WIRE_TYPE);
    }
    if kind == crate::herps_deer_network::GIDDY_ID {
        return (enabled & crate::herps_deer_network::GIDDY != 0)
            .then_some(crate::herps_deer_network::GIDDY_WIRE_TYPE);
    }
""" + marker)
    entity = src / "lan/entity.rs"
    replace_once(entity, "            level.tick(entities, &Riding::default(), &mut viewers, |_| Some(100));",
                 """            level.tick(entities, &Riding::default(), &mut viewers, |kind| {
                Some(if kind == crate::herps_deer_network::ID {
                    crate::herps_deer_network::WIRE_TYPE
                } else if kind == crate::herps_deer_network::CORAL_ID {
                    crate::herps_deer_network::CORAL_WIRE_TYPE
                } else {
                    100
                })
            });""")

    net = src / "net.rs"
    net_test = (ROOT / "native/deer/tcp_session.rs").read_text(encoding="utf-8")
    marker = "    #[test]\n    fn private_names_and_chunk_delivery_with_three_live_connections() {"
    replace_once(net, marker, net_test + "\n" + marker)
    marker = "    Joined {\n        registries:"
    replace_once(net, marker, "    Joined {\n        preview_features: u8,\n        registries:")
    marker = "    let profile = loop {"
    replace_once(net, marker, "    let mut preview_features = 0;\n" + marker)
    marker = "            login::Clientbound::CustomQuery(q) => {\n"
    replace_once(net, marker + """                c.send(
                    &login::Serverbound::CustomQueryAnswer(login::CustomQueryAnswer {
                        transaction: q.transaction,
                        payload: None,""", marker + """                let available = crate::herps_deer_network::active(resources);
                let payload = crate::herps_deer_network::client_reply(&q, available);
                if let Some(ref data) = payload {
                    preview_features |= data[0];
                }
                c.send(
                    &login::Serverbound::CustomQueryAnswer(login::CustomQueryAnswer {
                        transaction: q.transaction,
                        payload,""")
    replace_once(net, "    let _ = send.send(Event::Joined {",
                 "    let _ = send.send(Event::Joined {\n        preview_features,")
    remote = src / "game/remote.rs"
    for marker, insert in [
        ("    pub mod_net: bool,", "    preview_features: u8,"),
        ("            mod_net: false,", "            preview_features: 0,"),
        ("                Event::Joined {", "                    preview_features,"),
        ("                        r.joined = true;", "                        r.preview_features = preview_features;"),
    ]:
        replace_once(remote, marker, marker + "\n" + insert)
    marker = '''                    .and_then(|r| {
                        r.builtin
                            .get("minecraft:entity_type")?'''
    replace_once(remote, marker, '''                    .and_then(|r| {
                        if let Some(name) = horizon_client::herps_deer_network::wire_name(p.kind, r.preview_features) {
                            return Some(name.to_owned());
                        }
                        r.builtin
                            .get("minecraft:entity_type")?''')



def integrate_coral(src):
    mobs = src / "mobs"
    folder = mobs / "herps_coral"
    folder.mkdir()
    for name in ("mob", "controller"):
        shutil.copyfile(ROOT / f"native/coral/{name}.rs", folder / ("mod.rs" if name == "mob" else "controller.rs"))

    def after(path, marker, code):
        replace_once(src / path, marker, marker + "\n" + code)

    marker = "                let kept = m.tick(&w, &mut scratch, &mut events);"
    replace_once(src / "game/creatures.rs", marker, """                let coral_before = m.coral;
""" + marker)
    marker = "                // Killed during its own tick (drowning, burning, falling...)."
    replace_once(src / "game/creatures.rs", marker, """                if m.species() == Species::HerpsCoral {
                    let own = base.teams.of(Who::Mob(m.id));
                    horizon_client::mobs::herps_coral::route_players(
                        m, coral_before, base.player.as_ref(), &guests,
                        |conn| {
                            let Some(team) = own else { return false };
                            let other = match conn {
                                None => base.teams.player,
                                Some(id) => self.lan.as_ref()
                                    .and_then(|host| host.hub.guests.iter().find(|g| g.conn == id))
                                    .and_then(|g| self.score.board.players_team(&g.name)),
                            };
                            other.is_some_and(|t| t.name == team.name)
                        }, &mut events, &mut guest_events);
                }
""" + marker)
    # Use the pinned engine's own PlayerView fixture in the library tests.
    views = (src / "game/lan_mobs.rs").read_text(encoding="utf-8")
    start = views.index("    fn view(x: f64, creative: bool) -> PlayerView {")
    end = views.index("    const MOB:", start)
    replace_once(folder / "mod.rs", "    // PlayerView fixture", views[start:end].rstrip())
    after("mobs.rs", "pub mod herps_giddy;", "pub mod herps_coral;")
    after("mobs.rs", "pub struct Mob {", "    pub coral: herps_coral::controller::Controller,")
    after("mobs.rs", "        let mut mob = Self {\n            id,", "            coral: Default::default(),")
    after("mobs.rs", "        herps_deer::install(&mut out);", """        let preview_features = crate::herps_deer_network::active(root);
        if preview_features & crate::herps_deer_network::CORAL != 0 {
            herps_coral::install(&mut out);
        }""")
    after("mobs/species.rs", "    HerpsGiddyBlaze,", "    HerpsCoral,")
    after("mobs/species.rs", "pub fn def(s: Species) -> &'static Def {",
          "    if s == Species::HerpsCoral { return def(Species::Creeper); }")
    after("mobs/ai.rs", "    match family(m.species()) {\n        Family::Generic if m.species() == Species::HerpsDeer => super::herps_deer::register(m),",
          "        Family::Generic if m.species() == Species::HerpsCoral => super::herps_coral::register(m),")
    after("mobs/ai.rs", "    m.ai.targets = targets;\n    m.ai.goals = goals;",
          "    if m.species() == Species::HerpsCoral { super::herps_coral::tick(m, w, events); }")
    after("mobs/ai.rs", '        S::HerpsDeer => quiet("entity.wolf.step"),',
          '        S::HerpsCoral => quiet("entity.iron_golem.step"),')
    after("mobs/drops.rs", "pub fn is_monster(s: Species) -> bool {",
          "    if matches!(s, Species::HerpsCoral | Species::HerpsGiddyBlaze | Species::HerpsReinforced) { return true; }")
    after("mobs/drops.rs", '            "adventurez:entities/deer".to_owned()', """        } else if s == Species::HerpsCoral {
            "cataclysm:entities/coral_golem".to_owned()""")
    marker = "    // `NeutralMob.addPersistentAngerSaveData`"
    replace_once(src / "entity_nbt.rs", marker, """    if m.kind.id == crate::herps_deer_network::CORAL_ID {
        put(&mut tag, "HerpsCoral", Tag::Int(m.coral.saved()));
    }
""" + marker)
    after("entity_nbt.rs", '    m.health = float(tag.get("Health")).map_or(m.attrs.max_health, |h| h as f32);',
          """    if m.kind.id == crate::herps_deer_network::CORAL_ID && let Some(Tag::Int(value)) = tag.get("HerpsCoral") {
        m.coral = crate::mobs::herps_coral::controller::Controller::decode(*value).unwrap_or_default();
    }""")
    after("game/chat.rs", '            types.push("adventurez:deer".into());\n        }',
          """        if reg.summonable.iter().any(|id| id == "cataclysm:coral_golem") {
            types.push("cataclysm:coral_golem".into());
        }""")
    after("lan/hub.rs", "    let enabled = sync.preview_features;", """    if kind == crate::herps_deer_network::CORAL_ID {
        return (enabled & crate::herps_deer_network::CORAL != 0)
            .then_some(crate::herps_deer_network::CORAL_WIRE_TYPE);
    }""")
    after("game/lan.rs", "    defaults.push((15, serializer::BYTE, Value::Byte(0)));", """    if kind == horizon_client::herps_deer_network::CORAL_ID {
        if m.coral.frame() != 0 {
            meta.push((16, serializer::INT, Value::Int(m.coral.frame())));
        }
        defaults.push((16, serializer::INT, Value::Int(0)));
    }""")
    after("game/remote_mob_data.rs", "    for (index, _, value) in values {\n        match (*index, value) {\n            // Entity.DATA_POSE: a player's or mannequin's box follows it.",
          """            (16, Value::Int(raw)) if species == Species::HerpsCoral => {
                if let Some(state) = horizon_client::mobs::herps_coral::controller::Controller::decode(*raw) {
                    m.coral = state;
                }
            }""")


def integrate_bosses(src):
    folder = src / "mobs/herps_bosses"
    folder.mkdir()
    shutil.copyfile(ROOT / "native/bosses/mod.rs", folder / "mod.rs")
    shutil.copyfile(ROOT / "native/bosses/defaults.json", folder / "defaults.json")
    shutil.copyfile(ROOT / "native/bosses/special.rs", folder / "special.rs")
    shutil.copyfile(ROOT / "native/bosses/encounter.rs", folder / "encounter.rs")
    for name in ("boss", "guardian"):
        data = (ROOT / f"ports/gameplay_round7/src/{name}.rs").read_text()
        data = data.split("#[cfg(test)]")[0].replace("use crate::boss::", "use super::boss::")
        (folder / f"{name}.rs").write_text(data)

    def after(path, marker, code):
        replace_once(src / path, marker, marker + "\n" + code)

    after("mobs.rs", "pub enum MobEvent {",
          "    HerpsGuardianHit { target: Who, owner: u32, amount: f32, from: [f64;3], shield: u16, stun: u16, lift: f64 },")
    after("game/lan_mobs.rs", "        MobEvent::AttackPlayer(..)",
          "            | MobEvent::HerpsGuardianHit { target: Who::Player, .. }")
    # Carry shield timing with this specific hit rather than guessing from nearby mobs.
    marker = "        let rocket = std::mem::take(&mut self.combat.rocket_hit);"
    replace_once(src / "game/creatures.rs", marker, """        self.hurt_with_shield_duration(amount, from, damage_type, known, None)
    }
    fn hurt_with_shield_duration(&mut self, amount: f32, from: Option<[f64;3]>,
        damage_type: &str, known: Option<Option<u32>>, duration: Option<u16>) -> bool {
""" + marker)
    replace_once(src / "game/creatures.rs", "self.after_block(outcome, amount, attacker, projectile);",
                 "self.after_block(outcome, amount, attacker, projectile, duration);")
    replace_once(src / "game/explosion.rs", "self.after_block(outcome, amount, None, false);",
                 "self.after_block(outcome, amount, None, false, None);")
    after("game/shield.rs", "        projectile: bool,", "        duration: Option<u16>,")
    replace_once(src / "game/shield.rs", "let disable = if m.species() ==",
                 "let disable = if let Some(t) = duration { f32::from(t) / 20. } else if m.species() ==")
    replace_once(src / "mobs/ai.rs", "let immobile = (m.species() == Species::Ravager",
                 'let immobile = m.has_effect("cataclysm:stun") || (m.species() == Species::Ravager')
    after("mobs.rs", "pub enum MobEvent {",
          "    HerpsGuardianBolt { target: Who, owner: u32, from: [f64; 3] },")
    after("game/lan_mobs.rs", "        MobEvent::AttackPlayer(..)",
          "            | MobEvent::HerpsGuardianBolt { target: Who::Player, .. }")
    marker = "                MobEvent::AttackPlayer(amount, from) => {"
    replace_once(src / "game/creatures.rs", marker, """                MobEvent::HerpsGuardianHit { target, owner, amount, from, shield, stun, lift } => {
                    // AreaAttack applies launch independently of hurt, stun only after hurt.
                    match target {
                        Who::Player => {
                            let hurt = self.hurt_with_shield_duration(amount, Some(from), "minecraft:mob_attack", Some(Some(owner)), Some(shield));
                            if let Some(p) = self.player.as_mut() {
                                p.velocity.y += lift;
                            }
                            if hurt && stun > 0 && !self.skull_blocks_stun() {
                                self.give_player_effect("cataclysm:stun", i32::from(stun), 0);
                                self.interrupt_stun();
                                self.apply_effect_status();
                            }
                        }
                        Who::Mob(id) => {
                            let hurt = self.mob_hits_mob(id, amount, Damage::mob(owner, from));
                            if let Some(m) = self.mobs.iter_mut().find(|m| m.id == id && m.alive()) {
                                m.velocity.y += lift;
                                if hurt && stun > 0 {
                                    m.add_effect("cataclysm:stun", i32::from(stun), 0);
                                }
                            }
                        }
                    }
                }
                MobEvent::HerpsGuardianBolt { target, owner, from } => {
                    use horizon_client::mobs::herps_bosses::special::BOLT_DAMAGE;
                    use horizon_client::mobs::herps_bosses::special::BOLT_TICKS;
                    match target {
                        Who::Player => {
                            if self.hurt_player_from(BOLT_DAMAGE, Some(from), "minecraft:mob_projectile", Some(Some(owner))) {
                                self.give_player_effect("minecraft:levitation", BOLT_TICKS, 0);
                            }
                        }
                        Who::Mob(id) => {
                            let mut source = Damage::mob(owner, from);
                            source.kind = horizon_client::mobs::DamageKind::Thrown;
                            if self.mob_hits_mob(id, BOLT_DAMAGE, source)
                                && let Some(v) = self.mobs.iter_mut().find(|v| v.id == id && v.alive())
                            {
                                v.add_effect("minecraft:levitation", BOLT_TICKS, 0);
                            }
                        }
                    }
                }
""" + marker)
    after("mobs.rs", "pub mod herps_coral;", "pub mod herps_bosses;")
    after("mobs.rs", "pub struct Mob {", "    pub boss_arena: Option<Box<herps_bosses::special::Arena>>,\n    pub remote_boss_pose: Option<i32>,\n    pub encounter: Option<Box<herps_bosses::encounter::Encounter>>,\n    pub guardian: Option<Box<herps_bosses::State>>,")
    after("mobs.rs", "        let mut mob = Self {\n            id,", "            boss_arena: None,\n            remote_boss_pose: None,\n            encounter: None,\n            guardian: None,")
    after("mobs.rs", "pub struct PlayerView {", "    pub herps_max_health: f32,")
    after("game/creatures.rs", "        Some(PlayerView {",
          '            herps_max_health: p.attributes.lookup(p.attributes.key("minecraft:max_health").as_ref()).and_then(|h| p.attributes.instance(&h).ok()).map(|i| i.cached_value()).filter(|v| *v > 0.).unwrap_or(20.) as f32,')
    for path, marker in [
        ("mobs/world.rs", "    super::PlayerView {"),
        ("mobs/cube.rs", "            w.player = Some(crate::mobs::PlayerView {"),
        ("game/lan_mobs.rs", "        PlayerView {"),
        ("mobs/herps_coral/mod.rs", "        PlayerView {"),
    ]:
        after(path, marker, "            herps_max_health: 20.,")
    after("mobs.rs", "pub struct Seen {", "    pub herps_max_health: f32,")
    after("mobs.rs", "            health: m.health,", "            herps_max_health: m.attrs.max_health,")
    after("mobs.rs", "        let preview_features = crate::herps_deer_network::active(root);",
          "        if preview_features & crate::herps_deer_network::BOSSES != 0 { herps_bosses::install(&mut out); }")
    after("mobs/species.rs", "    HerpsCoral,", "    HerpsBoss,")
    after("mobs/species.rs", "pub fn def(s: Species) -> &'static Def {",
          "    if s == Species::HerpsBoss { return def(Species::Creeper); }")
    after("mobs/ai.rs", "        Family::Generic if m.species() == Species::HerpsCoral => super::herps_coral::register(m),",
          "        Family::Generic if m.species() == Species::HerpsBoss => super::herps_bosses::register(m),")
    after("mobs/ai.rs", "    m.ai.targets = targets;\n    m.ai.goals = goals;",
          "    if m.species() == Species::HerpsBoss && m.alive() { super::herps_bosses::tick(m, w, events); }")
    after("mobs/ai.rs", '        S::HerpsCoral => quiet("entity.iron_golem.step"),',
          '        S::HerpsBoss => quiet("entity.iron_golem.step"),')
    after("mobs/ai.rs", "        m.death_time += 1;",
          "        if m.guardian.is_some() { super::herps_bosses::death(m, w.mob_drops, events); }")
    after("mobs/creaking.rs", "pub fn death_limit(m: &Mob) -> i32 {", "    if let Some(a)=&m.boss_arena { return a.death_ticks(); }")
    replace_once(src / "mobs/drops.rs", "let table = if s == Species::HerpsDeer {",
                 """let table = if s == Species::HerpsBoss && m.guardian.is_none() {
            format!("cataclysm:entities/{}", m.kind.id.trim_start_matches("cataclysm:"))
        } else if s == Species::HerpsDeer {""")
    after("mobs/drops.rs", "pub fn is_monster(s: Species) -> bool {", "    if s == Species::HerpsBoss { return true; }")
    after("mobs.rs", "        if self.species() == Species::HerpsReinforced && matches!(source.kind, DamageKind::Fall | DamageKind::Arrow) { return false; }",
          "        if self.species() == Species::HerpsBoss && !herps_bosses::accepts(self,source.kind) { return false; }")
    after("mobs.rs","        let mut amount = if reflected { 1000.0 } else { amount };",
          """        let mut boss_hit = None;
        if let Some(arena) = &self.boss_arena && !source.kind.bypasses_invulnerability() {
            let Some(hit) = arena.allowed(amount,self.position,source.from) else {return false};
            amount=hit;
            boss_hit=Some(hit);
        }""")
    after("mobs.rs","        if !absorbed && dealt != 0.0 {",
          """            if let (Some(arena),Some(hit)) = (&mut self.boss_arena,boss_hit) {
                arena.record(hit);
            }""")
    replace_once(src / "mobs.rs", "let armor = self.kind.armor + worn + covered;",
                 """let brand = if self.has_effect("cataclysm:blazing_brand") {0.8} else {1.0};
            let armor = (herps_bosses::armor(self) + worn + covered) * brand;""")
    replace_once(src / "mobs.rs", "let toughness = 2.0 + (self.kind.armor_toughness + worn_toughness) / 4.0;",
                 "let toughness = 2.0 + (self.kind.armor_toughness + worn_toughness) * brand / 4.0;")
    replace_once(src / "mobs/ai.rs", "fn tick_effects(m: &mut Mob) {", "pub(super) fn tick_effects(m: &mut Mob) {")
    after("game.rs", "        let landed = self.hurt_by_player(index, amount, source);",
          """        if landed && self.mobs[index].alive()
            && horizon_client::brewing::effect("cataclysm:blazing_brand").is_some()
            && herps_gilded::accessory::active(&self.inventory).brand(|| self.world.random.next_float()) {
            self.mobs[index].add_effect("cataclysm:blazing_brand",60,0);
        }""")
    after("entity_nbt.rs", '        put(&mut tag, "HerpsCoral", Tag::Int(m.coral.saved()));\n    }',
          '    if let Some(a) = &m.boss_arena { put(&mut tag, "HerpsArena1", Tag::String(a.save().as_str().into())); put(&mut tag,"HerpsHitTicks",Tag::Int(m.invulnerable)); put(&mut tag,"HerpsLastHit",Tag::Float(m.last_hurt.to_bits())); }\n    if let Some(s) = &m.encounter { put(&mut tag, "HerpsEncounter1", Tag::String(s.save().as_str().into())); }\n    if let Some(s) = &m.guardian { put(&mut tag, "HerpsGuardian1", Tag::String(s.save(m.health).as_str().into())); }')
    after("entity_nbt.rs", "    // A mob saved mid-death finishes dying; one saved dead is dropped.",
          """    if m.boss_arena.is_some() && let Some(raw) = tag.get("HerpsArena1") {
        let Tag::String(data) = raw else {return None};
        let kind = crate::mobs::herps_bosses::boss::Boss::spawn(&m.kind.id)?.profile().kind;
        m.boss_arena = Some(crate::mobs::herps_bosses::special::Arena::restore(&data.to_string_lossy(),kind)?);
        match (tag.get("HerpsHitTicks"),tag.get("HerpsLastHit")) {
            (None,None)=>{},
            (Some(Tag::Int(n)),Some(Tag::Float(v))) if (0..=20).contains(n)&&f32::from_bits(*v).is_finite()&&f32::from_bits(*v)>=0.=>{
                m.invulnerable=*n;
                m.last_hurt=f32::from_bits(*v);
            }
            _=>return None,
        }
    }
    if m.encounter.is_some() && let Some(raw) = tag.get("HerpsEncounter1") {
        let Tag::String(data) = raw else {return None};
        let kind = crate::mobs::herps_bosses::boss::Boss::spawn(&m.kind.id)?.profile().kind;
        m.encounter = Some(crate::mobs::herps_bosses::encounter::Encounter::restore(&data.to_string_lossy(),kind)?);
    }
    if m.guardian.is_some() {
        if let Some(raw) = tag.get("HerpsGuardian1") {
            let Tag::String(data) = raw else { return None };
            m.guardian = Some(crate::mobs::herps_bosses::State::restore(&data.to_string_lossy(), m.health)?);
            if m.health == 0. && m.death_time == 0 { m.death_time = 1; }
        } else if m.health <= 0. { return None; }
    }""")
    after("game/chat.rs", '            types.push("cataclysm:coral_golem".into());\n        }',
          """        for p in horizon_client::mobs::herps_bosses::boss::REGISTRY {
            if reg.summonable.iter().any(|id| id == p.id) { types.push(p.id.into()); }
        }""")
    after("lan/hub.rs", "    let enabled = sync.preview_features;", """    if let Some(id) = crate::herps_deer_network::boss_wire(kind) {
        return (enabled & crate::herps_deer_network::BOSSES != 0).then_some(id);
    }""")
    after("game/lan.rs", "    defaults.push((15, serializer::BYTE, Value::Byte(0)));",
          """    if m.species() == horizon_client::mobs::Species::HerpsBoss {
        let pose = horizon_client::mobs::herps_bosses::boss_metadata(m);
        if pose > 0 { meta.push((16,serializer::INT,Value::Int(pose))); }
        defaults.push((16,serializer::INT,Value::Int(0)));
    }""")
    after("game/remote_mob_data.rs", "            // Entity.DATA_POSE: a player's or mannequin's box follows it.",
          """            (16, Value::Int(code)) if species == Species::HerpsBoss => {
                horizon_client::mobs::herps_bosses::receive_metadata(m,*code);
            }""")
    preview = src / "game/herps_preview.rs"
    replace_once(preview, "    if !(deer || walker || giddy || reinforced || coral)",
                 """    let boss = mob.species() == horizon_client::mobs::Species::HerpsBoss;
    if !(boss || deer || walker || giddy || reinforced || coral)""")
    replace_once(preview, "        let result = if coral {", """        let result = if boss {
            use horizon_client::mobs::herps_bosses::{pose_code,clip};
            let (action,time)=clip(pose_code(mob)).unwrap_or_else(||{
                if speed > 0.025 { ("walk", phase.abs() * 0.18) } else { ("idle", state.age * 0.45) }
            });
            model.draw(Some(action),time,pose,vertices)
        } else if coral {""")
    bars = src / "game/bossbars.rs"
    replace_once(bars, "m.species() == Species::Wither && m.alive() && !m.removed",
                 "matches!(m.species(), Species::Wither | Species::HerpsBoss) && m.alive() && !m.removed")
    replace_once(bars, "let progress = if m.extra.counter > 0 {",
                 "let progress = if m.species() == Species::Wither && m.extra.counter > 0 {")
    replace_once(bars, "let name = if let Some(text) = &m.custom_name_text {",
                 """let name = if m.species() == Species::HerpsBoss && m.custom_name.is_none() {
                    Tag::String(horizon_client::mobs::herps_bosses::title(m).as_str().into())
                } else if let Some(text) = &m.custom_name_text {""")
    path = src / "game/creatures.rs"
    text = path.read_text()
    start = text.index("                if m.species() == Species::HerpsCoral {")
    end = text.index("                // Killed during its own tick", start)
    route = text[start:end].replace("m.species() == Species::HerpsCoral", "m.species() == Species::HerpsBoss")
    route = route.replace("|conn| {", """|conn,p,eye| {
                            if !base.line_of_sight(eye, Vec3::new(p.eye[0],p.eye[1],p.eye[2])) {return true}""")
    route = route.replace("herps_coral::route_players(", "herps_bosses::route_world(").replace("m, coral_before, base.player.as_ref(),", "m, &base,")
    replace_once(path, text[start:end], text[start:end] + route)


def integrate_menu(src):
    menu = src / "lan/menu.rs"
    replace_once(menu, """    fn halves(self) -> Vec<(i32, i32, i32)> {
        match self {
            Slots::Block(k) => vec![k],
            Slots::Double(a, b) => vec![a, b],
            Slots::Ender | Slots::Native => Vec::new(),
        }
    }""", """    fn halves(self) -> impl Iterator<Item = (i32, i32, i32)> {
        match self {
            Slots::Block(k) => [Some(k), None],
            Slots::Double(a, b) => [Some(a), Some(b)],
            Slots::Ender | Slots::Native => [None, None],
        }.into_iter().flatten()
    }""")
    replace_once(menu, """        self.halves()
            .iter()
            .all(|k| world.block_entities.contains_key(k))""",
                 "        self.halves().all(|k| world.block_entities.contains_key(&k))")
    replace_once(menu, """        let blocks = match self {
            Slots::Ender => at.into_iter().collect(),
            Slots::Native => Vec::new(),
            _ => self.halves(),
        };""", """        let ender = if self == Slots::Ender { at } else { None };""")
    replace_once(menu, "            && blocks\n                .iter()", "            && self.halves().chain(ender)")
    replace_once(menu, """        let mut items = Vec::new();
        for k in self.halves() {
            items.extend_from_slice(shown(world, k)?);
        }
        Some(items)""", """        let mut halves = self.halves();
        let first = shown(world, halves.next()?)?;
        let Some(k) = halves.next() else { return Some(first.to_vec()); };
        let second = shown(world, k)?;
        let mut items = Vec::with_capacity(first.len() + second.len());
        items.extend_from_slice(first);
        items.extend_from_slice(second);
        Some(items)""")
    marker = "    #[test]\n    fn guest_chest_f_swaps_with_the_off_hand()"
    replace_once(menu, marker, (ROOT / "native/performance/menu.rs").read_text() + marker)
    # Slot contents do not change during hash comparison and packet encoding.
    # Reuse the final synchronization snapshot for both operations.
    containers = src / "lan/containers.rs"
    snapshot = "        let items: Vec<_> = (0..total).map(|s| self.view_slot(i, world, s)).collect();"
    replace_once(containers, snapshot, "        // Reuse the post-click snapshot above.")
    replace_once(containers, """        let mut resend: Vec<usize> = Vec::new();
        for slot in 0..total {
            let mine = self.view_slot(i, world, slot);
            let agreed = match claimed.get(&slot) {
                Some(c) => self.hashed_matches(c, &mine),""", snapshot + """
        let mut resend: Vec<usize> = Vec::new();
        for (slot, mine) in items.iter().enumerate() {
            let agreed = match claimed.get(&slot) {
                Some(c) => self.hashed_matches(c, mine),""")
    replace_once(containers, """        for slot in resend {
            let mine = self.view_slot(i, world, slot);
            let net = self.stack(&mine);""", """        for slot in resend {
            let net = self.stack(&items[slot]);""")
    replace_once(containers, "        let claimed: HashMap<usize, Option<Hashed>> = p",
                 "        let claimed: HashMap<usize, &Option<Hashed>> = p")
    replace_once(containers, "            .map(|(s, h)| (*s as usize, h.clone()))",
                 "            .map(|(s, h)| (*s as usize, h))")
    chunks = src / "lan/chunks.rs"
    marker = "        assert!(chunks.len() * SECTIONS >= WARM_MIN);\n        warmed.warm(&chunks);\n        assert_eq!(bodies(&warmed), expected);"
    replace_once(chunks, marker, marker + """
        let mut times = Vec::new();
        for _ in 0..100 {
            let start = std::time::Instant::now();
            let data = bodies(&warmed);
            times.push(start.elapsed().as_micros());
            assert_eq!(data, expected);
        }
        times.sort_unstable();
        println!("debug 17 warmed column packets samples=100 p50={}us p95={}us p99={}us max={}us",
                 times[49], times[94], times[98], times[99]);""")


def integrate_latency(src):
    shutil.copyfile(ROOT / "native/performance/trace.rs", src / "herps_trace.rs")
    def after(path, marker, extra):
        replace_once(src / path, marker, marker + "\n" + extra)
    marker = "pub mod herps_deer_network;" if (src / "herps_deer_network.rs").exists() else "pub mod net;"
    after("lib.rs", marker, "pub mod herps_trace;")
    after("net.rs", "    pub fn send(&self, packet: play::Serverbound) {",
          '        crate::herps_trace::packet("send", 0, &packet);')
    replace_once(src / "net.rs", """        if let Some(w) = writer.as_mut()
            && w.send(&packet.encode()).is_err()
        {
            w.shutdown();
        }""", """        let Some(w) = writer.as_mut() else { return };
        if w.send(&packet.encode()).is_err() {
            w.shutdown();
            return;
        }
        drop(writer);
        crate::herps_trace::packet("writer_done", 0, &packet);""")
    after("lan/conn.rs", "            Ok(p) => {",
          '                crate::herps_trace::packet("receive", conn, &p);')
    after("lan/hub.rs", "            if sequence >= 0 {\n                g.send(&C::BlockChangedAck(play::BlockChangedAck { sequence }));",
          '                crate::herps_trace::mark("reply", g.conn, sequence, 0);')
    after("lan/containers.rs", "            slots,\n            size: items.len(),\n            state: 0,\n            sent: Vec::new(),\n            drag: None,\n            sent_data: Vec::new(),\n            hidden: Vec::new(),\n        });\n        self.send_menu_content(i, items);",
          "        crate::herps_trace::menu(conn, window);")
    after("game/lan_actions.rs", "    pub(super) fn lan_guest_packet(&mut self, host: &mut LanHost, conn: u32, packet: S) {",
          "        let _action = horizon_client::herps_trace::dispatch(conn, &packet);")
    after("game/remote.rs", "    pub(super) fn send(&self, packet: S) {\n        if let Some(r) = &self.remote {",
          '            horizon_client::herps_trace::packet("intent", 0, &packet);')
    after("game/remote.rs", "    fn end_predictions(&mut self, sequence: i32) {",
          '        horizon_client::herps_trace::mark("ack", 0, sequence, 0);')
    after("game/remote.rs", "                self.carried = self.to_stack(&p.carried);\n                self.remote_synced();",
          '                horizon_client::herps_trace::mark("content", 0, 0, p.container);')
    after("game.rs", "    fn tick(&mut self) -> Result<()> {",
          "        let _tick = horizon_client::herps_trace::tick();")
    after("game.rs", "                    let rendered = self.render()?;",
          '                    if rendered { horizon_client::herps_trace::mark("frame", 0, 0, 0); }')


def integrate_vantage(src):
    # Keep mod attribution for the host renderer without changing the guest ABI.
    runtime = src.parents[1] / "horizon-mods/src/runtime.rs"
    marker = "    pub fn panels(&self) -> impl Iterator<Item = &Panel> {"
    replace_once(runtime, marker, """    pub fn named_panels(&self) -> impl Iterator<Item = (&str, &Panel)> {
        self.entries.iter().filter_map(|e| Some((e.manifest.as_ref()?.id.as_str(),
            e.run.as_ref()?.store.data().panel.as_ref()?)))
    }
""" + marker)
    path = src / "game/mods.rs"
    source = ROOT / "native/vantage"
    with path.open("a", encoding="utf8") as out:
        out.write('\n#[cfg(any(test, feature = "mods"))]\nmod herps_rows {\n')
        out.write((source / "rows.rs").read_text(encoding="utf8") + "}\n")
    marker = "pub(super) struct ModsState {"
    replace_once(path, marker, marker + '\n    #[cfg(feature = "mods")]\n    vantage: Vec<String>,')
    marker = "        self.mods.mods.tick(self.ticks);"
    replace_once(path, marker, marker + "\n" + (source / "tick.rs").read_text(encoding="utf8"))
    replace_once(path, "        for panel in self.mods.mods.panels() {",
                 "        for (owner, panel) in self.mods.mods.named_panels() {")
    replace_once(path, "            let lines: Vec<(&str, u32)> = panel",
                 "            let mut lines: Vec<(&str, u32)> = panel")
    marker = "            extras_hud::draw_lines(batch, &self.gui.atlas, corners, corner, &lines);"
    replace_once(path, marker, """            if owner == "vantage_hud" {
                lines.extend(self.mods.vantage.iter().map(|s| (s.as_str(), 0xbbeaff)));
            }
""" + marker)


def integrate_hotbar(src):
    path = src / "game/mods.rs"
    # The pinned upstream declares two test modules with the same name
    # when Wasm is enabled. Keep both suites and their assertions.
    marker = '#[cfg(all(test, feature = "mods"))]\nmod tests {'
    replace_once(path, marker, marker.replace("mod tests", "mod layout_tests"))
    # Use Horizon's existing mapping snapshot, including empty slots.
    replace_once(path, "KeyCode>); 9] = {", "KeyCode>); 18] = {")
    marker = '        ("key.use", None),'
    rows = [f'        ("key.hotbar.{slot}", Some(K::Digit{slot})),' for slot in range(1, 10)]
    replace_once(path, marker, "\n".join([marker, *rows]))


def integrate_skull(src):
    # PlayerEffects is swapped as a unit for each LAN guest. Keep the item
    # timer separate from potion entries, which can be removed by milk.
    def after(path, marker, code):
        replace_once(src / path, marker, marker + "\n" + code)

    after("../../horizon-items/src/cooldowns.rs", "impl Cooldowns {", """
    pub fn herps_remaining(&self, group: &str) -> i32 {
        self.entries.get(group).map_or(0, |&(_, end)| end.wrapping_sub(self.tick_count).max(0))
    }""")
    after("../../horizon-client-render/src/effects.rs", "pub struct PlayerEffects {",
          "    pub herps_skull_ticks: u16,")
    after("save.rs", "pub struct Level {", "    pub herps_skull_ticks: u16,")
    after("save.rs", '        self.xp_seed = n("XpSeed").unwrap_or(0) as i32;', """
        self.herps_skull_ticks = match p.get("herps:skull_ticks") {
            Some(Tag::Int(n)) if (1..=900).contains(n) => *n as u16,
            _ => 0,
        };""")
    after("save.rs", '                "equipment",\n                "active_effects",',
          '                "herps:skull_ticks",')
    after("save.rs", '            entries.retain(|(key, _)| *key != "active_effects");\n        }', """
        if (1..=900).contains(&self.herps_skull_ticks) {
            entries.push(("herps:skull_ticks", Tag::Int(i32::from(self.herps_skull_ticks))));
        }""")
    marker = "    #[test]\n    fn effects_that_ended_are_not_saved_again() {"
    replace_once(src / "save.rs", marker, """    #[test]
    fn herps_skull_timer_roundtrips_and_expired_tags_stay_removed() {
        let mut level = Level::default();
        assert!(level.player_tag().get("herps:skull_ticks").is_none());
        for ticks in [1, 421, 900] {
            level.herps_skull_ticks = ticks;
            let tag = level.player_tag();
            let mut loaded = Level::default();
            loaded.read_player(&tag);
            assert_eq!(loaded.herps_skull_ticks, ticks);
            loaded.herps_skull_ticks = 0;
            assert!(loaded.player_tag().get("herps:skull_ticks").is_none());
        }
        for ticks in [-1, 901, i32::MAX] {
            level.read_player(&Tag::compound([("herps:skull_ticks", Tag::Int(ticks))]));
            assert_eq!(level.herps_skull_ticks, 0);
        }
    }
""" + marker)
    after("game.rs", "        level.active_effects = self.potions.effects.saved();",
          "        level.herps_skull_ticks = self.potions.effects.herps_skull_ticks;")
    after("game/potions.rs", "        self.potions.effects = PlayerEffects::from_saved(&self.level.active_effects);", """
        self.potions.effects.herps_skull_ticks = self.level.herps_skull_ticks;
        let group = super::herps_gilded::accessory::SKULL;
        self.cooldowns.remove(group);
        if self.level.herps_skull_ticks > 0 {
            self.cooldowns.add(group.into(), i32::from(self.level.herps_skull_ticks));
        }""")
    after("lan/playerdata.rs", "    guest.effects = crate::effects::PlayerEffects::from_saved(&level.active_effects);",
          "    guest.effects.herps_skull_ticks = level.herps_skull_ticks;")
    after("lan/playerdata.rs", "    level.active_effects = guest.effects.saved();",
          "    level.herps_skull_ticks = guest.effects.herps_skull_ticks;")
    after("game.rs", "        self.shield_cooldown = self.shield_cooldown.saturating_sub(1);",
          "        herps_gilded::accessory::tick_skull(&mut self.potions.effects.herps_skull_ticks, &mut self.cooldowns);")
    after("game/lan_actions.rs", "            play.shield_cooldown = play.shield_cooldown.saturating_sub(1);", """
            if let Some(duration) = super::herps_gilded::accessory::tick_skull(
                &mut host.hub.guests[gi].effects.herps_skull_ticks, &mut play.cooldowns
            ) {
                host.hub.send_to(conn, &C::Cooldown(play::Cooldown {
                    group: super::herps_gilded::accessory::SKULL.into(), duration,
                }));
            }""")


def integrate_stun(src, folder):
    shutil.copyfile(ROOT / "native/bosses/stun.rs", folder / "stun.rs")
    marker = "pub(super) mod cursium;"
    replace_once(folder / "mod.rs", marker, marker + "\npub(super) mod stun;")
    lan = src / "game/lan_actions.rs"
    marker = "        let spectator = host.hub.guests[gi].spectator();\n        match packet {"
    replace_once(lan, marker, """        use super::herps_gilded::stun::{self, Decision};
        match stun::input(&host.hub.guests[gi].effects, &packet) {
            Decision::Pass => {}
            Decision::Cancel => { self.guest_forget_digging(host,conn); return; }
            Decision::Acknowledge(sequence) => {
                host.hub.ack(conn,sequence);
                self.guest_forget_digging(host,conn);
                return;
            }
        }
""" + marker)
    marker = "            // ServerGamePacketListenerImpl.tick's dropSpamThrottler."
    # Cancel delayed breaks even when no new input arrives this tick.
    old = "            let play = host.play.entry(conn).or_default();\n" + marker
    replace_once(lan, old, """            if super::herps_gilded::stun::active(&host.hub.guests[gi].effects) {
                self.guest_forget_digging(host,conn);
            }
""" + old)
    reset = """        let cracked = play.digging.take().filter(|_| play.last_progress >= 0);
        play.mining = None;
        play.delayed = None;
        play.destroy_delay = 0;
        play.using = None;
        play.last_progress = -1;"""
    replace_once(lan, reset, "        let cracked = play.interrupt_actions();")
    with lan.open("a") as f:
        f.write("""
impl GuestPlay {
    fn interrupt_actions(&mut self) -> Option<([i32;3],[i32;3])> {
""" + reset.replace("play.", "self.") + """
        cracked
    }
}

#[test]
fn herps_interrupt_clears_only_the_affected_guests_pending_actions() {
    let make = || GuestPlay {
        digging: Some(([1,2,3],[0,1,0])), delayed: Some(([4,5,6],22)),
        using: Some((2,10)), last_progress: 4, destroy_delay: 3,
        shield_cooldown: 150, ..Default::default()
    };
    let mut guests=[make(),make()];
    assert_eq!(guests[1].interrupt_actions(),Some(([1,2,3],[0,1,0])));
    assert_eq!(guests[1].interrupt_actions(),None);
    assert!(guests[1].delayed.is_none() && guests[1].using.is_none());
    assert_eq!(guests[1].shield_cooldown,150);
    assert_eq!(guests[1].last_progress,-1);
    assert!(guests[0].delayed.is_some() && guests[0].using.is_some());
    assert_eq!(guests[0].last_progress,4);
}
""")
    remote = src / "game/remote.rs"
    for marker, stop in [
        ("    fn remote_use(&mut self) {", "return;"),
        ("    pub(super) fn remote_start_attack(&mut self) -> bool {", "return false;"),
        ("    fn remote_continue_attack(&mut self, down: bool) {", "self.stop_remote_mining(); self.mining=None; return;"),
    ]:
        replace_once(remote, marker, marker + "\n        if self.action_locked() {" + stop + "}")
    marker = "        // On a server (not this game's own server thread), the stick moves"
    replace_once(remote, marker, """        if super::herps_gilded::stun::active(&self.potions.effects) { keys.jump=false; }
""" + marker)
    marker = "        let mut e = horizon_client::effects::EffectInstance::new(id, p.duration, p.amplifier);"
    replace_once(remote, marker, """        if id == super::herps_gilded::stun::ID && p.duration != 0 {
            self.interrupt_stun();
            self.stop_remote_mining();
        }
""" + marker)
    motion = src / "motion.rs"
    marker = "        sprint(self.player, keys)?;"
    replace_once(motion, marker, """        if self.player.health.herps_stunned { keys.jump=false; }
""" + marker)
    marker = "    pub fn jump_from_ground(&mut self) -> Result<()> {"
    replace_once(motion, marker, marker + """
        if self.player.health.herps_stunned { return Ok(()); }""")
    marker = "        self.blocked_by_attacker(&component, [mx, mz], fully, disable, at);"
    replace_once(src / "game/shield.rs", marker, marker + """
        if let Some(ticks) = super::herps_gilded::stun::shield_update(duration,component.disable_scale,self.shield_cooldown) {
            let default = self.items().get(&stack.item).and_then(|i| i.use_cooldown.as_ref());
            let group = horizon_client::cooldowns::group(&stack, default);
            self.add_cooldown(group, ticks);
        }""")


def integrate_gilded(tree):
    src = tree / "crates/horizon-client/src"
    folder = src / "game/herps_gilded"
    folder.mkdir()
    gameplay = ROOT / "ports/gameplay_round7/src"
    shutil.copyfile(gameplay / "host.rs", folder / "mod.rs")
    shutil.copyfile(ROOT / "native/bosses/cursium.rs", folder / "cursium.rs")
    marker = "pub(super) mod accessory;"
    replace_once(folder / "mod.rs", marker, marker + "\npub(super) mod cursium;")
    integrate_stun(src, folder)
    integrate_skull(src)
    health = src / "health.rs"
    marker = "        let source_name = source.definition().name.clone();"
    replace_once(health, marker, """        if self.health.herps_ghost && !source.immunity_tag(ImmunityTag::BypassesInvulnerability) {
            return Ok(BlockOutcome::default());
        }
""" + marker)
    replace_once(health, "        let totem_ready = self.health.totem_ready;", """        let rebirth = !self.health.totem_ready && self.health.herps_rebirth_ready;
        let totem_ready = self.health.totem_ready || rebirth;""")
    replace_once(health, "            h.totem_used = true;", """            if rebirth {
                h.herps_rebirth_used = true;
                h.herps_rebirth_ready = false;
                h.herps_ghost = true;
            } else {
                h.totem_used = true;
            }""")
    for file, signature, code in (
        ("game/totem.rs", "pub(super) fn update_totem_ready(&mut self)", "self.prepare_cursium();"),
        ("game/totem.rs", "pub(super) fn apply_totem(&mut self) -> Option<Body>", "self.finish_cursium();"),
        ("game.rs", "fn attack(&mut self) -> bool", "if self.action_locked() {return false;}"),
        ("game.rs", "pub(super) fn attack_mob(&mut self, index: usize)", "if self.action_locked() {return;}"),
        ("game.rs", "fn use_item_as_player(&mut self) -> Result<Option<Hand>>", "if self.action_locked() {return Ok(None);}"),
        ("game.rs", "fn tick_mining(&mut self) -> Result<()>", "if self.action_locked() {self.interrupt_stun(); return Ok(());}"),
        ("game/lan_pvp.rs", "pub(super) fn pvp_strike(&mut self) -> Option<Strike>", "if self.action_locked() {return None;}"),
    ):
        marker = "    " + signature + " {"
        replace_once(src / file, marker, marker + "\n        " + code)
    marker = "    fn destroy_block(&mut self, pos: [i32; 3]) -> bool {"
    replace_once(src / "game/hand.rs", marker, marker + "\n        if self.game.action_locked() {return false;}")
    for file in ("game.rs", "game/totem.rs"):
        replace_once(src / file, "self.potions.effects.clear();",
                     "crate::game::herps_gilded::cursium::cleanse(&mut self.potions.effects);")
    marker = "        let (actions, raid_omen_added) ="
    replace_once(src / "game/potions.rs", marker,
                 "        super::herps_gilded::cursium::before_tick(&mut effects);\n" + marker)
    marker = "        horizon_world::living_landing::check_living_fall_damage(self, dy, grounded, state, position)"
    replace_once(src / "motion.rs", marker,
                 "        if grounded && self.player.health.herps_boots { self.player.fall_distance *= 0.3; }\n" + marker)
    marker = "        let hand_damage = self.attack_damage();"
    replace_once(src / "game.rs", marker, """        self.melee_with_brand(target_kind, living, false)
    }
    fn melee_with_brand(&mut self, target_kind: &str, living: bool, brand: bool) -> (f32, f32, bool, bool) {
""" + marker)
    replace_once(src / "game.rs", "let crit = living && self.critical_attack(scale);",
                 "let crit = living && (brand || self.critical_attack(scale));")
    replace_once(src / "game.rs", "        let (amount, scale, crit, magic) = self.melee_damage(&target_kind, true);",
                 """        let brand = self.held().is_some_and(|s| &*s.item == "cataclysm:the_immolator")
            && self.mobs[index].has_effect("cataclysm:blazing_brand");
        let (amount, scale, crit, magic) = self.melee_with_brand(&target_kind, true, brand);""")
    shutil.copyfile(gameplay / "gilded.rs", folder / "gilded.rs")
    replace_once(src / "game.rs", "mod creatures;", "mod creatures;\nmod herps_gilded;")
    marker = "            self.world.game_time += 1;"
    replace_once(src / "game.rs", marker, marker + "\n            self.tick_gilded();")
    file = src / "game/creatures.rs"
    marker = "        // A projectile entity dealt it:"
    replace_once(file, marker, """        if self.gilded_defense(damage_type, amount) {
            self.combat.projectile_owner = None;
            self.combat.projectile_attacker = None;
            self.combat.projectile_direct = None;
            return false;
        }
""" + marker)
    marker = "    pub(super) fn hurt_player_by(&mut self, damage_type: &str, amount: f32) {"
    replace_once(file, marker, marker + "\n        if self.gilded_defense(damage_type, amount) { return; }")


    # The same short-lived signal is used for the host and the guest whose
    # inventory is swapped into the server during as_guest.
    marker = "    pub totem_used: bool,"
    replace_once(src / "health.rs", marker, marker + """
    pub herps_ankh: bool,
    pub herps_ghost: bool,
    pub herps_rebirth_ready: bool,
    pub herps_rebirth_used: bool,
    pub herps_stunned: bool,
    pub herps_boots: bool,
    pub herps_fire_ready: bool,
    pub herps_fire_triggered: bool,""")
    marker = "            totem_used: false,"
    replace_once(src / "health.rs", marker, marker + """
            herps_ankh: false,
            herps_ghost: false,
            herps_rebirth_ready: false,
            herps_rebirth_used: false,
            herps_stunned: false,
            herps_boots: false,
            herps_fire_ready: false,
            herps_fire_triggered: false,""")
    marker = "        let source = resources\n            .damage\n            .source::<()>(source, None, None, None)"
    replace_once(src / "health.rs", marker, """        if self.health.herps_fire_ready && !self.invulnerable && !self.spectator
            && amount.is_finite() && amount > 0.
            && (resources.damage.in_tag(source, "is_fire") || resources.damage.in_tag(source, "minecraft:is_fire")) {
            self.health.herps_fire_triggered = true;
            return Ok(BlockOutcome::default());
        }
""" + marker)
    marker = "        let sprint_window = self.settings.sprint_window;\n        self.sync_player_body();"
    replace_once(src / "game.rs", marker, marker + "\n        self.prepare_gilded();")
    marker = "        self.eye += (camera_eye.unwrap_or(eye_height) - self.eye) * 0.5;"
    replace_once(src / "game.rs", marker, marker + "\n        self.finish_gilded();")
    lan = src / "game/lan_actions.rs"
    marker = "            let (rules, motion) = (game.world.health_rules, game.motion);"
    replace_once(lan, marker, "            game.tick_gilded();\n            game.prepare_gilded();\n" + marker)
    marker = "            // LayeredCauldronBlock.handleEntityOnFireInside along those moves."
    replace_once(lan, marker, "            game.finish_gilded();\n" + marker)


    marker = "            self.draw_inventory_player(batch, ox, oy);"
    replace_once(src / "game.rs", marker, marker + "\n            self.draw_accessory_panel(batch);")
    marker = "        let (slot, outside) = self.inventory_target();"
    source = src / "game.rs"
    begin = source.read_text().index("    fn inventory_press(&mut self, right: bool) {")
    end = source.read_text().index(marker, begin)
    replace_once(source, source.read_text()[begin:end] + marker, source.read_text()[begin:end] + """        if self.accessory_panel_press(right) {
            self.inv_clicks.skip_release();
            return;
        }
""" + marker)
    marker = "        if let Some(stack) = stack {\n            self.draw_stack_tooltip(batch, &stack, self.cursor.0, self.cursor.1);"
    replace_once(src / "game/stations.rs", marker, """        if let Some(stack) = stack {
            let extra = super::herps_gilded::accessory::hint(&self.inventory,slot,&stack)
                .map(|line| (horizon_client::text::Text::literal(line),u32::MAX))
                .into_iter().collect();
            self.draw_stack_tooltip_with(batch, &stack, false, self.cursor.0, self.cursor.1, extra);""")
    # Preserve inventory state independently from the revision of an open chest.
    path = src / "game/remote.rs"
    replace_once(path, "    state_id: i32,", "    state_id: i32,\n    herps_inventory_state: i32,")
    replace_once(path, "            state_id: 0,", "            state_id: 0,\n            herps_inventory_state: 0,")
    marker = "    fn remote_menu_state(&mut self, container: i32, state: i32) {"
    replace_once(path, marker, marker + """
        if container == 0 && let Some(r)=self.remote.as_mut() { r.herps_inventory_state=state; }""")
    with path.open("a") as f:
        f.write("""
impl Remote {
    pub(super) fn accessory_revision(&self) -> Option<i32> {
        (self.preview_features & horizon_client::herps_deer_network::BOSSES != 0 && self.menu.is_none())
            .then_some(self.herps_inventory_state)
    }
}
""")
    marker = "    pub fn send_inventory(&mut self, i: usize) {"
    replace_once(src / "lan/hub.rs", marker, """    pub fn accessory_preview(&self) -> bool {
        self.sync.preview_features & crate::herps_deer_network::BOSSES != 0
    }
""" + marker)
    marker = "            S::CustomPayload(p) if p.channel == horizon_protocol::quiet::CHANNEL => {"
    replace_once(src / "game/lan_actions.rs", marker, """            S::CustomPayload(p) if p.channel == super::herps_gilded::accessory::CHANNEL => {
                self.guest_accessory(host,gi,&p.data)
            }
""" + marker)
    shutil.copyfile(ROOT / "native/bosses/accessory_host.rs", folder / "accessory.rs")
    shutil.copyfile(gameplay.parent / "cat_slots.json", folder / "cat_slots.json")
    shutil.copyfile(gameplay / "heart_rules.rs", folder / "heart_rules.rs")
    marker = "            self.native_use_item(&stack, &mut claimed);"
    replace_once(src / "game.rs", marker, marker + """
            if !claimed {
                claimed = self.use_blackstone_heart(sneaking) || self.use_accessory(sneaking);
            }""")
    replace_once(src / "game.rs", "            amount *= 1.5;",
                 "            amount *= herps_gilded::accessory::active(&self.inventory).critical();")
    hunger = src / "hunger.rs"
    replace_once(hunger, "        let mut world = TickWorld {", "        let mut world = TickWorld {\n            ankh: h.herps_ankh,")
    replace_once(hunger, "struct TickWorld<'a> {", "struct TickWorld<'a> {\n    ankh: bool,")
    replace_once(hunger, "        .heal(amount)?)", "        .heal(if self.ankh {amount * 1.2} else {amount})?)")
    file = src / "game/potions.rs"
    marker = "        let modifiers = self.potions.effects.modifiers();"
    replace_once(file, marker, """        let mut modifiers = self.potions.effects.modifiers();
        super::herps_gilded::heart_modifiers(&self.potions.effects, &mut modifiers);
        let stunned = super::herps_gilded::stun::modifiers(&self.potions.effects, &mut modifiers);
        if let Some(p) = self.player.as_mut() { p.health.herps_stunned = stunned; }
        let ghost = self.ghost_form();
        if ghost { modifiers.push(("minecraft:movement_speed","cataclysm:ghost_speed",0.4,"add_multiplied_total")); }
        if let Some(p) = self.player.as_mut() { p.health.herps_ghost = ghost || p.health.herps_rebirth_used; }
        let equipped = if !self.spectator() && self.player.as_ref().is_some_and(|p| !p.health.dead_or_dying()) {
            super::herps_gilded::accessory::active(&self.inventory)
        } else { Default::default() };
        equipped.apply(&mut modifiers);
        if let Some(p)=self.player.as_mut(){p.health.herps_ankh=equipped.heal;}""")
    marker = "            self.potions.applied = modifiers;"
    replace_once(file, marker, """            if self.potions.applied.iter().any(|m| m.1 == "adventurez:blackstoned_health")
                && !modifiers.iter().any(|m| m.1 == "adventurez:blackstoned_health")
                && let Ok(max) = p.attribute("minecraft:max_health")
                && p.health.health() > max as f32 {
                let _ = p.set_health(max as f32, false);
            }
""" + marker)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--deer", "--native-content", action="store_true",
                        help="Include experimental AdventureZ, Stalwart and Cataclysm native previews")
    args = parser.parse_args()
    dest = args.destination.absolute()
    if dest.exists() or dest.is_symlink():
        parser.error("Choose a new destination")
    source = prepare(json.loads((ROOT / "upstream.lock.json").read_text()),
                     ROOT / "patches/upstream.json", ROOT / ".cache/herspers-upstream", None)
    if dest.resolve().is_relative_to(source.resolve()):
        parser.error("Choose a destination outside the source cache")
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        tree = Path(temp) / "client"
        shutil.copytree(source, tree, ignore=shutil.ignore_patterns(STAMP))
        integrate(tree)
        if args.deer:
            integrate_deer(tree)
            integrate_gilded(tree)
            import sys
            sys.path.insert(0, str(ROOT))
            from armor.install import install
            install(tree, replace_once)
        else:
            # The render-only build has no extra Mob fields.
            replace_once(tree / "crates/horizon-client/src/game/herps_preview.rs",
                         "mob.coral.pose()", "(None, 0.0_f32)")
        tree.rename(dest)
    print(dest)


if __name__ == "__main__":
    main()
