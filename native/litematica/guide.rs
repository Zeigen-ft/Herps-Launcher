// SPDX-License-Identifier: MIT
// Independent native guide for pinned Horizon clients, including those without /lite.
use super::{Dim, Game};
use horizon_client::gizmos::Gizmos;
use horizon_world::{
    chunk::BlockState,
    registry::{BlockRegistry, BlockStateId},
};
use serde::Deserialize;
use std::{collections::BTreeMap, fs, io::Read};

const FILE: &str = "herps-litematic.json";
const MAX_BYTES: u64 = 8 << 20;
const HELP: &str = "M toggles the guide. Page Up/Down changes layers. /schem list | load [file] [region] | staged | here | layer N | up | down | status | paste | off";
pub(super) const MOD_ID: &str = "herps_litematic";

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Entry {
    name: String,
    properties: BTreeMap<String, String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Plan {
    version: u8,
    minimum: [i32; 3],
    size: [usize; 3],
    layer: usize,
    palette: Vec<Entry>,
    indices: Vec<u16>,
}

impl Plan {
    fn parse(data: &[u8]) -> Result<Self, &'static str> {
        if data.len() > MAX_BYTES as usize {
            return Err("Placement exceeds 8 MiB.");
        }
        let plan: Self = serde_json::from_slice(data).map_err(|_| "Invalid placement file.")?;
        if plan.version != 1
            || plan.indices.len() != volume(plan.size)?
            || plan.layer >= plan.size[1]
            || plan.minimum.iter().any(|p| p.unsigned_abs() > 30_000_000)
            || plan.palette.len() > 65536
            || plan
                .indices
                .iter()
                .any(|&id| id as usize >= plan.palette.len())
        {
            return Err("Invalid placement bounds or palette.");
        }
        Ok(plan)
    }

    fn load() -> Result<Self, &'static str> {
        let meta =
            fs::symlink_metadata(FILE).map_err(|_| "Stage a region in Herps Launcher first.")?;
        if !meta.is_file() || linked(&meta) || meta.len() > MAX_BYTES {
            return Err("Expected a regular placement file up to 8 MiB.");
        }
        let mut bytes = Vec::new();
        fs::File::open(FILE)
            .and_then(|f| f.take(MAX_BYTES + 1).read_to_end(&mut bytes))
            .map_err(|_| "Could not read placement.")?;
        Self::parse(&bytes)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Target {
    Air,
    Unknown,
    Known(BlockStateId),
}

impl Target {
    fn resolve(entry: Entry, registry: &BlockRegistry) -> Self {
        if matches!(
            entry.name.as_str(),
            "minecraft:air" | "minecraft:cave_air" | "minecraft:void_air"
        ) {
            return Self::Air;
        }
        let state = BlockState {
            name: entry.name,
            properties: entry.properties,
        };
        registry.resolve(&state).map_or(Self::Unknown, Self::Known)
    }
}

type Pos = [i32; 3];
type Placement = (Pos, BlockStateId);

pub(super) struct Guide {
    dimension: Dim,
    minimum: Pos,
    size: [usize; 3],
    layer: usize,
    palette: Vec<Target>,
    indices: Vec<u16>,
    pending: Vec<Placement>,
}

impl Guide {
    fn new(plan: Plan, dimension: Dim, registry: &BlockRegistry) -> Self {
        Self {
            dimension,
            minimum: plan.minimum,
            size: plan.size,
            layer: plan.layer,
            palette: plan
                .palette
                .into_iter()
                .map(|entry| Target::resolve(entry, registry))
                .collect(),
            indices: plan.indices,
            pending: Vec::new(),
        }
    }

    fn cells(&self, center: Pos, radius: i32) -> impl Iterator<Item = (Pos, Target)> + '_ {
        let [x, y, z] = self.minimum;
        let [width, _, depth] = self.size;
        let left = x.max(center[0] - radius);
        let right = (x + width as i32).min(center[0] + radius + 1);
        let front = z.max(center[2] - radius);
        let back = (z + depth as i32).min(center[2] + radius + 1);
        (front..back).flat_map(move |pz| {
            let start = (self.layer * depth + (pz - z) as usize) * width;
            (left..right).filter_map(move |px| {
                let target = self.palette[self.indices[start + (px - x) as usize] as usize];
                (target != Target::Air).then_some(([px, y + self.layer as i32, pz], target))
            })
        })
    }

    fn select(&mut self, args: &[&str], feet: Pos) -> Result<(), &'static str> {
        self.pending.clear();
        let layer = match args {
            ["here"] => {
                self.minimum = feet;
                return Ok(());
            }
            ["up"] => self.layer + 1,
            ["down"] => self.layer.saturating_sub(1),
            ["layer", number] => number
                .parse::<usize>()
                .ok()
                .and_then(|n| n.checked_sub(1))
                .ok_or("Use a layer number starting at 1.")?,
            ["status"] => return Ok(()),
            _ => return Err(HELP),
        };
        if layer >= self.size[1] {
            return Err("Layer outside this region.");
        }
        self.layer = layer;
        Ok(())
    }
}

#[derive(Debug, PartialEq)]
enum Difference {
    Missing(BlockStateId),
    Wrong,
    Unknown,
    Match,
}

fn compare(target: Target, actual: BlockStateId, air: bool) -> Difference {
    match target {
        Target::Known(id) if id == actual => Difference::Match,
        Target::Known(id) if air => Difference::Missing(id),
        Target::Known(_) => Difference::Wrong,
        Target::Unknown => Difference::Unknown,
        Target::Air => Difference::Match,
    }
}

fn draw_cell(g: &mut Gizmos, pos: Pos, difference: Difference) {
    let color = match difference {
        Difference::Missing(_) => 0xbb48e8ff,
        Difference::Wrong => 0xfffc5668,
        Difference::Unknown => 0xffffba42,
        Difference::Match => return,
    };
    g.cuboid(
        pos.map(|n| n as f64 - 0.005),
        pos.map(|n| n as f64 + 1.005),
        color,
        1.5,
    );
}

use flate2::read::GzDecoder;
use horizon_world::nbt::{self, Limits, Tag};
use std::{
    cell::RefCell,
    path::{Path, PathBuf},
};

const SCHEMATICS: &str = "schematics";
const NBT_LIMIT: usize = 32 << 20;
const NO_FILES: &str =
    "Put a .litematic in this profile's schematics folder, or stage a region in Herps.";
type Checked<T> = Result<T, &'static str>;

fn files(folder: &Path) -> Checked<Vec<PathBuf>> {
    match fs::symlink_metadata(folder) {
        Err(err) if err.kind() == std::io::ErrorKind::NotFound => return Ok(vec![]),
        Ok(meta) if meta.is_dir() && !linked(&meta) => (),
        _ => return Err("Use a regular schematics directory."),
    }
    let mut paths = Vec::new();
    for item in fs::read_dir(folder).map_err(|_| "Cannot read schematics directory.")? {
        let entry = item.map_err(|_| "Cannot read schematic entry.")?;
        let path = entry.path();
        if path
            .extension()
            .and_then(|v| v.to_str())
            .is_some_and(|s| s.eq_ignore_ascii_case("litematic"))
            && entry.file_type().is_ok_and(|t| t.is_file())
        {
            if paths.len() == 256 {
                return Err("Keep at most 256 files in schematics.");
            }
            paths.push(path);
        }
    }
    paths.sort();
    Ok(paths)
}

fn linked(meta: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        meta.file_attributes() & 0x400 != 0
    }
    #[cfg(not(windows))]
    {
        meta.is_symlink()
    }
}

fn string(tag: &Tag) -> Checked<String> {
    match tag {
        Tag::String(s) if s.0.len() <= 256 => s.to_string().map_err(|_| "Invalid palette string."),
        _ => Err("Invalid block state string."),
    }
}

fn unpack(words: &[i64], count: usize, palette: usize) -> Checked<Vec<u16>> {
    if !(1..=65536).contains(&palette) || !(1..=1_048_576).contains(&count) {
        return Err("Invalid volume or palette size.");
    }
    let bits = (usize::BITS - (palette - 1).leading_zeros()).max(2) as usize;
    if words.len() != (count * bits).div_ceil(64) {
        return Err("Wrong BlockStates length.");
    }
    let mut indices = Vec::with_capacity(count);
    let mask = (1u64 << bits) - 1;
    for i in 0..count {
        let bit = i * bits;
        let offset = bit % 64;
        let mut value = (words[bit / 64] as u64) >> offset;
        if offset + bits > 64 {
            value |= (words[bit / 64 + 1] as u64) << (64 - offset);
        }
        let index = (value & mask) as usize;
        if index >= palette {
            return Err("Block index outside palette.");
        }
        indices.push(index as u16);
    }
    Ok(indices)
}

fn read_region(path: &Path, region: usize, feet: Pos) -> Checked<(Plan, String)> {
    let meta = fs::symlink_metadata(path).map_err(|_| "Cannot inspect schematic.")?;
    if !meta.is_file() || linked(&meta) || meta.len() > NBT_LIMIT as u64 {
        return Err("Choose a regular schematic up to 32 MiB.");
    }
    let input = fs::File::open(path).map_err(|_| "Cannot open schematic.")?;
    let mut raw = Vec::new();
    GzDecoder::new(input.take(NBT_LIMIT as u64))
        .take(NBT_LIMIT as u64 + 1)
        .read_to_end(&mut raw)
        .map_err(|_| "Invalid gzip schematic.")?;
    if raw.len() > NBT_LIMIT {
        return Err("Expanded schematic exceeds 32 MiB.");
    }
    let (root, consumed) = nbt::read_named(
        &raw,
        Limits {
            max_bytes: NBT_LIMIT,
            max_nodes: 500_000,
            max_depth: 48,
        },
    )
    .map_err(|_| "Invalid or oversized NBT.")?;
    if consumed != raw.len() || !matches!(root.tag.get("Version"), Some(Tag::Int(4..=7))) {
        return Err("Expected Litematica format 4 to 7.");
    }
    let Some(Tag::Compound(regions)) = root.tag.get("Regions") else {
        return Err("Missing Regions.");
    };
    let (name, data) = regions.iter().nth(region).ok_or("Region does not exist.")?;
    let size_tag = data.get("Size").ok_or("Missing Size.")?;
    let mut size = [0usize; 3];
    // The first cell in a Litematica palette stream is the minimum corner,
    // even when the original selection was made backwards.
    for (slot, axis) in size.iter_mut().zip(["x", "y", "z"]) {
        let Some(Tag::Int(n)) = size_tag.get(axis) else {
            return Err("Invalid dimensions.");
        };
        *slot = n.unsigned_abs() as usize;
    }
    let volume = volume(size)?;
    let Some(Tag::List(entries)) = data.get("BlockStatePalette") else {
        return Err("Missing palette.");
    };
    let Some(Tag::LongArray(words)) = data.get("BlockStates") else {
        return Err("Missing BlockStates.");
    };
    let indices = unpack(words, volume, entries.len())?;
    let mut palette = Vec::with_capacity(entries.len());
    for entry in entries {
        let name = string(entry.get("Name").ok_or("Missing block name.")?)?;
        let mut properties = BTreeMap::new();
        if let Some(tag) = entry.get("Properties") {
            let Tag::Compound(map) = tag else {
                return Err("Invalid Properties.");
            };
            for (key, val) in map {
                properties.insert(
                    key.to_string().map_err(|_| "Invalid property name.")?,
                    string(val)?,
                );
            }
        }
        palette.push(Entry { name, properties });
    }
    let title = format!(
        "{} ({}/{}).",
        name.to_string_lossy()
            .chars()
            .filter(|c| !c.is_control())
            .take(48)
            .collect::<String>(),
        region + 1,
        regions.len()
    );
    Ok((
        Plan {
            version: 1,
            minimum: feet,
            size,
            layer: 0,
            palette,
            indices,
        },
        title,
    ))
}

fn volume([w, h, d]: [usize; 3]) -> Checked<usize> {
    if [w, h, d].iter().any(|n| !(1..=4096).contains(n)) || w * d > 262144 || w * d * h > 1_048_576
    {
        return Err("Invalid dimensions or region exceeds 1,048,576 cells.");
    }
    Ok(w * h * d)
}

// The integrated server runs on another thread. Never pass a client plan to it.
thread_local! {
    static ACTIVE: RefCell<Option<Guide>> = const { RefCell::new(None) };
}

pub(super) fn reset() {
    ACTIVE.with_borrow_mut(|slot| *slot = None);
}

pub(super) fn draw(game: &Game<'_>, camera: [f64; 3], lines: &mut Gizmos) {
    ACTIVE.with_borrow(|slot| {
        if let Some(guide) = slot {
            game.hn_draw(lines, camera, guide);
        }
    });
}

fn args(message: &str) -> Option<Vec<&str>> {
    let mut words = message.split_whitespace();
    match words.next()? {
        "/lite" | "/schem" => Some(words.collect()),
        _ => None,
    }
}

pub(super) fn command(game: &mut Game<'_>, message: &str) -> bool {
    let Some(args) = args(message) else {
        return false;
    };
    run(game, &args);
    true
}

pub(super) fn key(game: &mut Game<'_>, key: &str) {
    let loaded = ACTIVE.with_borrow(|slot| slot.is_some());
    match key {
        "key.keyboard.m" if loaded => run(game, &["off"]),
        "key.keyboard.m" => run(game, &["open"]),
        "key.keyboard.page.up" if loaded => run(game, &["up"]),
        "key.keyboard.page.down" if loaded => run(game, &["down"]),
        _ => (),
    }
}

fn run(game: &mut Game<'_>, args: &[&str]) {
    let reply = ACTIVE
        .with_borrow_mut(|slot| game.hn_action(slot, args))
        .unwrap_or_else(String::from);
    game.native_chat(&format!("[Litematica] {reply}"));
}

fn index(value: &str) -> Checked<usize> {
    value
        .parse::<usize>()
        .ok()
        .and_then(|n| n.checked_sub(1))
        .ok_or("Numbers start at 1.")
}

fn choose(args: &[&str], feet: Pos) -> Checked<(Plan, String)> {
    if args == ["staged"] {
        return Ok((Plan::load()?, "Staged.".into()));
    }
    let paths = files(Path::new(SCHEMATICS))?;
    if paths.is_empty() && args.len() == 1 {
        if !Path::new(FILE).try_exists().unwrap_or(false) {
            return Err(NO_FILES);
        }
        let mut plan = Plan::load()?;
        if args == ["open"] {
            plan.minimum = feet;
            plan.layer = 0;
        }
        return Ok((plan, "Staged.".into()));
    }
    let (file, region) = match args {
        [_] if paths.len() == 1 => (0, 0),
        [_] => return Err("Multiple files. Use /schem list then /schem load N."),
        [_, n] => (index(n)?, 0),
        [_, n, r] => (index(n)?, index(r)?),
        _ => return Err("Use /schem load FILE_NUMBER [REGION_NUMBER]."),
    };
    let path = paths
        .get(file)
        .ok_or("Schematic number not found. Use /schem list.")?;
    read_region(path, region, feet)
}

impl Game<'_> {
    fn hn_lite_difference(&self, [x, y, z]: Pos, target: Target) -> Option<Difference> {
        if x.unsigned_abs() >= 30_000_000
            || z.unsigned_abs() >= 30_000_000
            || y < self.world.shape.min_y
            || y >= self.world.shape.max_y()
            || !self.world.chunks.contains_key(&(x >> 4, z >> 4))
        {
            return None;
        }
        let actual = self.world.block(x, y, z);
        Some(compare(target, actual, self.res.facts().is_air(actual)))
    }

    fn hn_draw(&self, g: &mut Gizmos, camera: [f64; 3], guide: &Guide) {
        if self.ui.hide_gui || guide.dimension != self.dim {
            return;
        }
        let center = camera.map(|v| v.floor() as i32);
        for (pos, target) in guide.cells(center, 16) {
            if let Some(difference) = self.hn_lite_difference(pos, target) {
                draw_cell(g, pos, difference);
            }
        }
    }

    fn hn_action(&mut self, slot: &mut Option<Guide>, args: &[&str]) -> Checked<String> {
        if let Some(guide) = slot {
            if args != ["paste", "confirm"] {
                guide.pending.clear();
            }
        }
        if args == ["off"] {
            *slot = None;
            return Ok("Guide off.".into());
        }
        if args.is_empty() || args == ["help"] {
            return Ok(HELP.into());
        }
        if let ["list", tail @ ..] = args {
            let paths = files(Path::new(SCHEMATICS))?;
            if paths.is_empty() {
                return Err(NO_FILES);
            }
            let page = match tail {
                [] => 0,
                [p] => index(p)?,
                _ => return Err("Use /schem list [page]."),
            };
            if page >= paths.len().div_ceil(6) {
                return Err("Page does not exist.");
            }
            for (i, path) in paths.iter().enumerate().skip(page * 6).take(6) {
                let name = path
                    .file_name()
                    .unwrap()
                    .to_string_lossy()
                    .chars()
                    .filter(|c| !c.is_control())
                    .take(90)
                    .collect::<String>();
                self.native_chat(&format!("{}. {name}", i + 1));
            }
            return Ok(format!(
                "Page {}/{}. Use /schem load N [region].",
                page + 1,
                paths.len().div_ceil(6)
            ));
        }
        let p = self.player.as_ref().ok_or("Join a world first.")?.position;
        let feet = [p.x, p.y, p.z].map(|v| v.floor() as i32);
        let loading = matches!(args, ["load", ..] | ["staged"] | ["open"]);
        if loading {
            let (plan, name) = choose(args, feet)?;
            *slot = Some(Guide::new(plan, self.dim, &self.pack.assets.registry));
            self.native_chat(&format!(
                "Loaded {name} Page Up/Down changes layer. M hides the guide."
            ));
        }
        let guide = slot.as_mut().ok_or("Press M or use /schem load.")?;
        if guide.dimension != self.dim {
            *slot = None;
            return Err("Dimension changed. Press M to reload.");
        }
        if args == ["paste", "confirm"] {
            let pending = std::mem::take(&mut guide.pending);
            if pending.is_empty() {
                return Err("Preview with /lite paste before confirming.");
            }
            if pending
                .iter()
                .any(|(pos, _)| (0..3).any(|i| pos[i].abs_diff(feet[i]) > 16))
            {
                return Err("You moved away. Preview the current area with /lite paste.");
            }
            return self.hn_lite_paste(pending);
        }
        let paste = args == ["paste"];
        if paste {
            guide.pending.clear();
        }
        if !paste && !loading {
            guide.select(args, feet)?;
        }

        let [x, y, z] = guide.minimum;
        let (mut missing, mut wrong, mut unknown, mut matched) = (Vec::new(), 0, 0, 0);
        for (pos, target) in guide.cells(feet, 16) {
            match self.hn_lite_difference(pos, target) {
                Some(Difference::Missing(id)) => missing.push((pos, id)),
                Some(Difference::Wrong) => wrong += 1,
                Some(Difference::Unknown) => unknown += 1,
                Some(Difference::Match) => matched += 1,
                None => (),
            }
        }
        let layer_y = y + guide.layer as i32;
        let status = format!(
            "Layer {}/{} at {x} {layer_y} {z}. Nearby: {} missing (cyan), {wrong} wrong (red), {unknown} unknown (gold), {matched} matched.",
            guide.layer + 1,
            guide.size[1],
            missing.len()
        );
        if !paste {
            return Ok(status);
        }
        self.check_hn_lite_access()?;
        if layer_y.abs_diff(feet[1]) > 16 {
            return Err("Move within 16 blocks of the layer.");
        }
        if missing.is_empty() {
            return Ok(status);
        }
        let count = missing.len();
        guide.pending = missing;
        Ok(format!(
            "{status} /lite paste confirm requests {count} blocks in air in this world. No entity data or undo."
        ))
    }

    fn check_hn_lite_access(&self) -> Result<(), &'static str> {
        if !can_build(self.creative, self.ui.registries.permission) {
            return Err("Paste needs Creative mode and command permission level 2.");
        }
        if self
            .remote
            .as_ref()
            .is_some_and(|remote| !remote.quiet_commands)
        {
            return Err(
                "This server does not support Horizon placement batches. Guide remains available.",
            );
        }
        Ok(())
    }

    fn hn_lite_paste(&mut self, blocks: Vec<Placement>) -> Result<String, &'static str> {
        self.check_hn_lite_access()?;
        // Generate commands only from states resolved by the game registry.
        // Refuse overlong lines before the quiet protocol can truncate them.
        let lines = blocks
            .into_iter()
            .map(|(pos, id)| placement_line(self.dim, pos, &self.state_string(id)))
            .collect::<Result<Vec<_>, _>>()?;
        let count = lines.len();
        if self.remote.is_some() {
            for data in horizon_protocol::quiet::encode(MOD_ID, &lines) {
                self.send(horizon_protocol::packets::play::Serverbound::CustomPayload(
                    horizon_protocol::packets::configuration::CustomPayload {
                        channel: horizon_protocol::quiet::CHANNEL.into(),
                        data,
                    },
                ));
            }
            Ok(format!(
                "Requested {count} placements from the server. Use /lite status after it updates."
            ))
        } else {
            for line in lines {
                self.run_command_quietly(&line);
            }
            Ok(format!(
                "Processed {count} placement requests. Use /lite status to verify the layer."
            ))
        }
    }
}

pub(super) fn can_build(creative: bool, permission: u8) -> bool {
    creative && permission >= 2
}

fn placement_line(dim: Dim, [x, y, z]: Pos, state: &str) -> Result<String, &'static str> {
    // Conditions run on the authoritative world when each queued command executes.
    // Strict mode preserves the selected states while adjacent blocks are assembled.
    let line = format!(
        "execute if dimension {} if entity @s[gamemode=creative] if block {x} {y} {z} minecraft:air run setblock {x} {y} {z} {state} strict",
        dim.id()
    );
    if line.chars().count() > horizon_protocol::quiet::MAX_LINE {
        return Err("A block state exceeds the server command limit. No batch sent.");
    }
    Ok(line)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn server_batch_requires_creative_permission_and_parses_as_the_player() {
        use horizon_client::command::{Registries, vanilla};
        use horizon_protocol::quiet;
        assert!(!can_build(false, 4));
        assert!(!can_build(true, 1));
        assert!(can_build(true, 2));
        let line =
            placement_line(Dim::Overworld, [1, 65, -3], "minecraft:oak_log[axis=z]").unwrap();
        assert!(line.contains("if block 1 65 -3 minecraft:air run setblock 1 65 -3"));
        assert!(placement_line(Dim::End, [1; 3], &"x".repeat(256)).is_err());
        let lines = vec![line; 350];
        let packets = quiet::encode(MOD_ID, &lines);
        assert!(packets.len() >= 2);
        let mut decoded = Vec::new();
        for packet in packets {
            let batch = quiet::decode(&packet).unwrap();
            assert_eq!(batch.mod_id, MOD_ID);
            decoded.extend(batch.lines);
        }
        assert_eq!(lines, decoded);
        let mut r = Registries::default();
        r.dimensions.push("minecraft:overworld".into());
        r.blocks.insert("minecraft:air".into(), vec![]);
        r.blocks.insert(
            "minecraft:oak_log".into(),
            vec![("axis".into(), vec!["z".into()])],
        );
        let dispatcher = vanilla::game_dispatcher();
        r.permission = 0;
        assert!(dispatcher.parse(&decoded[0], &r).executable().is_err());
        r.permission = 2;
        dispatcher.parse(&decoded[0], &r).executable().unwrap();
    }

    #[test]
    fn invalid_dimensions_and_palette_references_fail_closed() {
        let mut value = serde_json::json!({
            "version":1, "minimum":[-1,60,4], "size":[1,2,1], "layer":0,
            "palette":[{"name":"minecraft:stone","properties":{}}],"indices":[0,0]
        });
        assert!(Plan::parse(value.to_string().as_bytes()).is_ok());
        for (key, bad) in [
            ("size", serde_json::json!([4096, 4096, 4096])),
            ("indices", serde_json::json!([0, 1])),
            ("layer", serde_json::json!(2)),
        ] {
            let good = value[key].take();
            value[key] = bad;
            assert!(Plan::parse(value.to_string().as_bytes()).is_err());
            value[key] = good;
        }
    }

    #[test]
    fn layers_are_x_then_z_and_changing_layer_revokes_paste() {
        let mut guide = Guide {
            dimension: Dim::Overworld,
            minimum: [-2, 60, 4],
            size: [2, 2, 2],
            layer: 0,
            palette: vec![Target::Air, Target::Known(BlockStateId(7))],
            indices: vec![0, 1, 0, 0, 0, 0, 1, 0],
            pending: vec![([-1, 60, 4], BlockStateId(7))],
        };
        assert_eq!(guide.cells([0, 60, 0], 16).next().unwrap().0, [-1, 60, 4]);
        guide.select(&["up"], [0; 3]).unwrap();
        assert!(guide.pending.is_empty());
        assert_eq!(guide.cells([0, 60, 0], 16).next().unwrap().0, [-2, 61, 5]);
        assert_eq!(guide.cells([0, 60, 0], 1).count(), 0);
        assert!(guide.select(&["layer", "0"], [0; 3]).is_err());
        assert!(guide.select(&["up"], [0; 3]).is_err());
        guide.select(&["here"], [10, 70, 10]).unwrap();
        assert_eq!(
            guide.cells([10, 70, 10], 16).next().unwrap().0,
            [10, 71, 11]
        );
    }

    #[test]
    fn only_known_missing_cells_can_be_placed_and_matches_draw_nothing() {
        let air = BlockStateId(0);
        let stone = BlockStateId(1);
        let target = Target::Known(stone);
        let mut g = Gizmos::default();
        draw_cell(&mut g, [0; 3], compare(target, stone, false));
        assert!(g.lines.is_empty());
        assert_eq!(compare(target, BlockStateId(2), false), Difference::Wrong);
        assert_eq!(compare(Target::Unknown, air, true), Difference::Unknown);
        let missing = compare(target, air, true);
        assert_eq!(missing, Difference::Missing(stone));
        draw_cell(&mut g, [2, 60, 1], missing);
        assert_eq!(g.lines.len(), 12);
        assert!(g.lines.iter().all(|line| line.color == 0xbb48e8ff));
    }

    #[test]
    fn resolve_states_including_defaults_and_unsupported_properties() {
        let json = br#"{"defaults":{"minecraft:stone":0,"minecraft:oak_log":1},
          "states":[["minecraft:stone",false,false,"","minecraft:stone"],
          ["minecraft:oak_log",false,false,"",{"id":"minecraft:oak_log","properties":{"axis":"y"}}],
          ["minecraft:oak_log",false,false,"",{"id":"minecraft:oak_log","properties":{"axis":"z"}}]]}"#;
        let registry = BlockRegistry::from_facts_json(&json[..]).unwrap();
        let entry = |axis: &str| Entry {
            name: "minecraft:oak_log".into(),
            properties: [("axis".into(), axis.into())].into(),
        };
        assert_eq!(
            Target::resolve(entry("z"), &registry),
            Target::Known(BlockStateId(2))
        );
        assert_eq!(Target::resolve(entry("bad"), &registry), Target::Unknown);
        assert_eq!(
            Target::resolve(
                Entry {
                    name: "minecraft:oak_log".into(),
                    properties: BTreeMap::new()
                },
                &registry
            ),
            Target::Known(BlockStateId(1))
        );
    }

    #[test]
    fn command_aliases_and_cross_word_indices() {
        assert_eq!(args("/lite load"), Some(vec!["load"]));
        assert_eq!(args("/schem layer 2"), Some(vec!["layer", "2"]));
        assert_eq!(args("/literally"), None);
        assert_eq!(args("hello"), None);
        assert!(index("0").is_err());
        assert!(index("../1").is_err());
        assert_eq!(unpack(&[i64::MIN, 1], 22, 5).unwrap()[21], 3);
        assert!(unpack(&[0], 22, 5).is_err());
        assert!(unpack(&[7], 1, 5).is_err());
        assert!(volume([4096, 4096, 4096]).is_err());
    }

    #[test]
    #[ignore = "requires a matching .litematic and staged JSON"]
    fn compare_with_staged_region() {
        let direct = std::env::var_os("HERPS_SCHEMATIC").unwrap();
        let path = std::env::var_os("HERPS_TEST_LITEMATIC_PLAN").unwrap();
        let staged = Plan::parse(&fs::read(path).unwrap()).unwrap();
        let (loaded, _) = read_region(Path::new(&direct), 0, [1, 65, -1]).unwrap();
        assert_eq!(loaded.size, staged.size);
        assert_eq!(loaded.minimum, [1, 65, -1]);
        assert_eq!(loaded.indices, staged.indices);
        assert_eq!(loaded.palette.len(), staged.palette.len());
        for (a, b) in loaded.palette.iter().zip(&staged.palette) {
            assert_eq!(a.name, b.name);
            assert_eq!(a.properties, b.properties);
        }
        println!(
            "Matched {} cells and {} block states.",
            loaded.indices.len(),
            loaded.palette.len()
        );
    }
}
