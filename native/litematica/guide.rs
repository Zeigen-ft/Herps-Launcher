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
const HELP: &str = "M opens menu. /schem all | rotate | mirror x/z | move X Y Z | materials | verify | hide | show | opacity 10-100 | pos1 | pos2 | save NAME. /schem list | load [file] [region] | staged | here | layer N | up | down | status | paste | off";
pub(super) const MOD_ID: &str = "herps_litematic";

#[derive(Deserialize, serde::Serialize, Clone)]
#[serde(deny_unknown_fields)]
struct Entry {
    name: String,
    properties: BTreeMap<String, String>,
}

#[derive(Deserialize, serde::Serialize, Clone)]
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
    display: Display,
    labels: Vec<Entry>,
}

impl Guide {
    fn new(plan: Plan, dimension: Dim, registry: &BlockRegistry) -> Self {
        Self {
            dimension,
            minimum: plan.minimum,
            size: plan.size,
            layer: plan.layer,
            labels: plan.palette.clone(),
            display: Display::default(),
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

fn read_region(path: &Path, region: Option<usize>, feet: Pos) -> Checked<(Plan, String)> {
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

    if region.is_none() && regions.len() > 1 {
        let mut parts = Vec::new();
        let mut total = 0;
        if regions.len() > 256 {
            return Err("Choose an individual region (over 256 regions).");
        }
        for data in regions.values() {
            let part = decode_part(data)?;
            total += part.indices.len();
            if total > 1_048_576 {
                return Err("Choose an individual region (over 1M cells).");
            }
            parts.push(part);
        }
        return Ok((combine(parts, feet)?, format!("{} regions.", regions.len())));
    }
    let region = region.unwrap_or(0);
    let (name, data) = regions.iter().nth(region).ok_or("Region does not exist.")?;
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

    let mut part = decode_part(data)?;
    part.minimum = feet;
    Ok((part, title))
}
fn decode_part(data: &Tag) -> Checked<Plan> {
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

    let mut minimum = [0; 3];
    for (i, axis) in ["x", "y", "z"].into_iter().enumerate() {
        let start = match data.get("Position").and_then(|t| t.get(axis)) {
            Some(Tag::Int(v)) if v.unsigned_abs() <= 30_000_000 => *v,
            None => 0,
            _ => return Err("Invalid region position."),
        };
        minimum[i] = start
            + if matches!(size_tag.get(axis),Some(Tag::Int(v)) if *v<0) {
                1 - size[i] as i32
            } else {
                0
            };
    }
    Ok(Plan {
        version: 1,
        minimum,
        size,
        layer: 0,
        palette,
        indices,
    })
}
fn combine(parts: Vec<Plan>, feet: Pos) -> Checked<Plan> {
    if parts.is_empty() {
        return Err("Missing regions.");
    }
    let mut lo = [i32::MAX; 3];
    let mut hi = [i32::MIN; 3];
    for p in &parts {
        for i in 0..3 {
            lo[i] = lo[i].min(p.minimum[i]);
            hi[i] = hi[i].max(p.minimum[i] + p.size[i] as i32);
        }
    }
    let size = std::array::from_fn(|i| (hi[i] - lo[i]) as usize);
    let mut indices = vec![0; volume(size)?];
    let mut palette = vec![Entry {
        name: "minecraft:air".into(),
        properties: BTreeMap::new(),
    }];
    let mut lookup = BTreeMap::new();
    for p in parts {
        let mut ids = vec![];
        for e in p.palette {
            if matches!(
                e.name.as_str(),
                "minecraft:air" | "minecraft:cave_air" | "minecraft:void_air"
            ) {
                ids.push(0);
                continue;
            }
            let key = (e.name.clone(), e.properties.clone());
            if let Some(id) = lookup.get(&key) {
                ids.push(*id);
                continue;
            }
            let id =
                u16::try_from(palette.len()).map_err(|_| "Too many states. Load one region.")?;
            lookup.insert(key, id);
            palette.push(e);
            ids.push(id);
        }
        let [w, _, d] = p.size;
        let [x, y, z]: [usize; 3] = std::array::from_fn(|i| (p.minimum[i] - lo[i]) as usize);
        for (i, id) in p.indices.into_iter().enumerate() {
            let id = ids[id as usize];
            if id == 0 {
                continue;
            }
            indices[((y + i / w / d) * size[2] + z + i / w % d) * size[0] + x + i % w] = id;
        }
    }
    Ok(Plan {
        version: 1,
        minimum: feet,
        size,
        layer: 0,
        palette,
        indices,
    })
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
    UI.with_borrow_mut(|ui| *ui = Ui::default());
}

pub(super) fn draw(game: &Game<'_>, camera: [f64; 3], lines: &mut Gizmos) {
    ACTIVE.with_borrow(|slot| {
        if let Some(guide) = slot {
            if !guide.display.hidden {
                game.hn_draw(lines, camera, guide);
            }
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
    if key == "key.keyboard.m" {
        UI.with_borrow_mut(|ui| {
            ui.menu = if ui.menu.is_some() {
                None
            } else {
                Some(Panel::Main)
            };
            ui.row = 0;
        });
        return;
    }
    if UI.with_borrow(|ui| ui.menu.is_some()) {
        menu_key(game, key);
        return;
    }
    if !ACTIVE.with_borrow(|slot| slot.is_some()) {
        return;
    }
    match key {
        "key.keyboard.page.up" => run(game, &["up"]),
        "key.keyboard.page.down" => run(game, &["down"]),
        "key.keyboard.comma" => run(game, &["pick"]),
        "key.keyboard.home" => run(game, &["all"]),
        "key.keyboard.end" => run(game, &["toggle"]),
        _ => (),
    }
}

fn run(game: &mut Game<'_>, args: &[&str]) {
    let reply = ACTIVE
        .with_borrow_mut(|slot| game.hn_action(slot, args))
        .unwrap_or_else(String::from);
    UI.with_borrow_mut(|ui| ui.message = reply.clone());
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
        [_] if paths.len() == 1 => (0, None),
        [_] => return Err("Multiple files. Use /schem list then /schem load N."),
        [_, n] => (index(n)?, None),
        [_, n, r] => (index(n)?, Some(index(r)?)),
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
        for (pos, target) in guide.visible(center) {
            if let Some(difference) = self.hn_lite_difference(pos, target) {
                if guide.display.wire
                    || matches!(difference, Difference::Wrong | Difference::Unknown)
                {
                    draw_cell(g, pos, difference);
                    if g.lines.len() >= 98_304 {
                        break;
                    }
                }
            }
        }
    }

    fn hn_action(&mut self, slot: &mut Option<Guide>, args: &[&str]) -> Checked<String> {
        if let Some(guide) = slot {
            if args != ["paste", "confirm"] {
                guide.pending.clear();
            }
        }
        if args == ["menu"] {
            UI.with_borrow_mut(|ui| {
                ui.menu = Some(Panel::Main);
                ui.row = 0;
            });
            return Ok("Use arrows and Enter. M closes.".into());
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
        if let Some(result) = self.schematic_selection(args, feet) {
            return result;
        }
        if let ["restore", name] = args {
            let (plan, display) = restore(self, name)?;
            let mut guide = Guide::new(plan, self.dim, &self.pack.assets.registry);
            guide.display = display;
            *slot = Some(guide);
            return Ok(format!("Restored {name}. Use /schem here to reposition."));
        }
        let loading = matches!(args, ["load", ..] | ["staged"] | ["open"]);
        if loading {
            let (plan, name) = choose(args, feet)?;
            *slot = Some(Guide::new(plan, self.dim, &self.pack.assets.registry));
            self.native_chat(&format!(
                "Loaded {name} M opens menu. Home shows all. End toggles preview."
            ));
        }
        let guide = slot.as_mut().ok_or("Press M or use /schem load.")?;
        if guide.dimension != self.dim {
            *slot = None;
            return Err("Dimension changed. Press M to reload.");
        }
        if let ["remember", name] = args {
            return guide.remember(self, name);
        }
        if args == ["pick"] {
            let (_, _, idx, _) = guide.aim(self).ok_or("Aim at a schematic block.")?;
            let item = &guide.labels[idx].name;
            if let Some(i) = (0..9).find(|&i| {
                self.inventory[i]
                    .as_ref()
                    .is_some_and(|s| &*s.item == item.as_str())
            }) {
                self.selected = i;
                return Ok(format!("Selected {item}."));
            }
            return Err("Put the matching block in your hotbar first.");
        }
        if let Some(result) = guide.controls(self, args) {
            return result;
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
            if matches!(args, ["up"] | ["down"] | ["layer", _]) {
                guide.display.all = false;
            }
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
            "{} {}/{} at {x} {layer_y} {z}. Nearby: {} missing (cyan), {wrong} wrong (red), {unknown} unknown (gold), {matched} matched.",
            if guide.display.all {
                "All layers. Build layer"
            } else {
                "Layer"
            },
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
            display: Display::default(),
            labels: vec![],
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
        let (loaded, _) = read_region(Path::new(&direct), Some(0), [1, 65, -1]).unwrap();
        assert_eq!(loaded.size, staged.size);
        assert_eq!(loaded.minimum, [1, 65, -1]);
        assert_eq!(loaded.indices, staged.indices);
        let exported =
            encode_region("test", loaded.size, &loaded.palette, &loaded.indices).unwrap();
        let mut raw = vec![];
        GzDecoder::new(&exported[..]).read_to_end(&mut raw).unwrap();
        let (root, _) = nbt::read_named(&raw, Limits::saved()).unwrap();
        let decoded = decode_part(root.tag.get("Regions").unwrap().get("test").unwrap()).unwrap();
        assert_eq!(decoded.indices, staged.indices);
        for (a, b) in decoded.palette.iter().zip(&staged.palette) {
            assert_eq!(a.name, b.name);
            assert_eq!(a.properties, b.properties);
        }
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

use horizon_client::{hud::HudBatch, mesher::Vertex};
use horizon_world::worldgen::structure::{Mirror, Rotation};

#[derive(serde::Serialize, Deserialize, Clone)]
struct Display {
    all: bool,
    hidden: bool,
    wire: bool,
    opacity: u8,
}
impl Default for Display {
    fn default() -> Self {
        Self {
            all: true,
            hidden: false,
            wire: false,
            opacity: 55,
        }
    }
}
#[derive(Default)]
struct Ui {
    menu: Option<Panel>,
    row: usize,
    items: Vec<String>,
    message: String,
    corners: [Option<Pos>; 2],
}
#[derive(Clone, Copy, PartialEq)]
enum Panel {
    Main,
    Files,
    Materials,
    Verify,
    Move,
}
thread_local! { static UI:RefCell<Ui>=RefCell::new(Ui::default()); }

impl Guide {
    fn offset(&self, [x, y, z]: Pos) -> Option<usize> {
        let [a, b, c] = self.minimum;
        let [w, h, d] = self.size;
        let (i, j, k) = ((x - a) as usize, (y - b) as usize, (z - c) as usize);
        if i >= w || j >= h || k >= d {
            return None;
        }
        Some((j * d + k) * w + i)
    }
    fn target(&self, p: Pos) -> Target {
        self.offset(p)
            .map_or(Target::Air, |i| self.palette[self.indices[i] as usize])
    }
    fn position(&self, i: usize) -> Pos {
        let [x, y, z] = self.minimum;
        let [w, _, d] = self.size;
        [
            x + (i % w) as i32,
            y + (i / w / d) as i32,
            z + ((i / w) % d) as i32,
        ]
    }
    fn visible(&self, center: Pos) -> impl Iterator<Item = (Pos, Target)> + '_ {
        let [x, y, z] = self.minimum;
        let [w, h, d] = self.size;
        let clip = |i: usize, start: i32, n: usize| {
            (center[i] - 64).max(start)..(center[i] + 65).min(start + n as i32)
        };
        let ys = if self.display.all {
            clip(1, y, h)
        } else {
            y + self.layer as i32..y + self.layer as i32 + 1
        };
        let xs = clip(0, x, w);
        let zs = clip(2, z, d);
        ys.flat_map(move |py| {
            let xs = xs.clone();
            zs.clone().flat_map(move |pz| {
                let base = ((py - y) as usize * d + (pz - z) as usize) * w;
                xs.clone().filter_map(move |px| {
                    let t = self.palette[self.indices[base + (px - x) as usize] as usize];
                    (t != Target::Air).then_some(([px, py, pz], t))
                })
            })
        })
    }
    fn transform(&mut self, op: &str, map: impl Fn(BlockStateId) -> BlockStateId) {
        let [w, h, d] = self.size;
        let mut next = vec![0; self.indices.len()];
        for (i, &id) in self.indices.iter().enumerate() {
            let (x, z) = (i % w, i / w % d);
            let local = match op {
                "x" => z * w + w - 1 - x,
                "z" => (d - 1 - z) * w + x,
                _ => x * d + d - 1 - z,
            };
            next[(i / w / d) * w * d + local] = id;
        }
        if op == "rotate" {
            self.size = [d, h, w];
        }
        self.indices = next;
        for t in &mut self.palette {
            if let Target::Known(id) = t {
                *id = map(*id);
            }
        }
        self.pending.clear();
    }
    fn controls(&mut self, game: &Game<'_>, args: &[&str]) -> Option<Checked<String>> {
        match args {
            ["rotate"] | ["mirror", "x" | "z"] => {
                let Some(table) = game.state_transforms() else {
                    return Some(Err("Missing structure-blocks.json in prepared resources."));
                };
                let op = args.last().unwrap();
                self.transform(op, |id| match *op {
                    "x" => table.mirror(id, Mirror::FrontBack),
                    "z" => table.mirror(id, Mirror::LeftRight),
                    _ => table.rotate(id, Rotation::Clockwise90),
                });
            }
            ["move", x, y, z] => {
                let mut dest = self.minimum;
                for (i, value) in [x, y, z].iter().enumerate() {
                    let Some(v) = value
                        .parse::<i32>()
                        .ok()
                        .and_then(|v| dest[i].checked_add(v))
                        .filter(|v| v.unsigned_abs() <= 30_000_000)
                    else {
                        return Some(Err("Use /schem move X Y Z with valid integer offsets."));
                    };
                    dest[i] = v;
                }
                self.minimum = dest;
            }
            ["opacity", s] => {
                let Ok(n @ 10..=100) = s.parse::<u8>() else {
                    return Some(Err("Use /schem opacity 10 to 100."));
                };
                self.display.opacity = n;
            }
            ["wire"] => self.display.wire = !self.display.wire,
            ["all"] => {
                self.display.all = true;
                self.display.hidden = false;
            }
            ["single"] => {
                self.display.all = false;
                self.display.hidden = false;
            }
            ["hide"] => self.display.hidden = true,
            ["show"] => self.display.hidden = false,
            ["toggle"] => self.display.hidden = !self.display.hidden,
            ["materials"] | ["verify"] => {
                let materials = args[0] == "materials";
                let rows = self.report(game, materials);
                UI.with_borrow_mut(|ui| {
                    ui.menu = Some(if materials {
                        Panel::Materials
                    } else {
                        Panel::Verify
                    });
                    ui.row = 0;
                    ui.items = rows;
                });
                return Some(Ok("Up/down scrolls. Backspace returns. M closes.".into()));
            }
            _ => return None,
        }
        Some(Ok(format!(
            "{} / {} / {}   {} x {} x {}   {}%   {}",
            self.minimum[0],
            self.minimum[1],
            self.minimum[2],
            self.size[0],
            self.size[1],
            self.size[2],
            self.display.opacity,
            if self.display.hidden {
                "Hidden"
            } else if self.display.all {
                "All layers"
            } else {
                "Single layer"
            }
        )))
    }
    fn report(&self, game: &Game<'_>, materials: bool) -> Vec<String> {
        let mut counts = BTreeMap::<&str, [usize; 5]>::new();
        let mut errors = vec![];
        let mut totals = [0usize; 6];
        for (i, &index) in self.indices.iter().enumerate() {
            let pos = self.position(i);
            let target = self.palette[index as usize];
            if materials && target == Target::Air {
                continue;
            }
            let category = if target == Target::Air {
                if game.hn_lite_difference(pos, target).is_none() {
                    4
                } else if !game
                    .res
                    .facts()
                    .is_air(game.world.block(pos[0], pos[1], pos[2]))
                {
                    5
                } else {
                    continue;
                }
            } else {
                match game.hn_lite_difference(pos, target) {
                    Some(Difference::Match) => 0,
                    Some(Difference::Missing(_)) => 1,
                    Some(Difference::Wrong) => 2,
                    Some(Difference::Unknown) => 3,
                    None => 4,
                }
            };
            totals[category] += 1;
            let name = self.labels[index as usize]
                .name
                .trim_start_matches("minecraft:");
            if materials {
                counts.entry(name).or_default()[category] += 1;
            } else if matches!(category, 1 | 2 | 3 | 5) && errors.len() < 512 {
                errors.push(format!(
                    "{} {} {}   {}  {}",
                    pos[0],
                    pos[1],
                    pos[2],
                    ["", "Missing", "Wrong", "Unknown", "", "Extra"][category],
                    name
                ));
            }
        }
        if materials {
            let mut rows = counts
                .into_iter()
                .map(|(name, n)| {
                    let total = n.iter().sum::<usize>();
                    (
                        total,
                        format!("{} / {} / {}   {name}", n[1] + n[2], total, n[3] + n[4]),
                    )
                })
                .collect::<Vec<_>>();
            rows.sort_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1)));
            rows.into_iter().map(|r| r.1).collect()
        } else {
            errors.insert(
                0,
                format!(
                    "{} match  {} missing  {} wrong",
                    totals[0], totals[1], totals[2]
                ),
            );
            errors.insert(
                1,
                format!(
                    "{} unknown  {} unchecked  {} extra",
                    totals[3], totals[4], totals[5]
                ),
            );
            errors
        }
    }
}

fn ghost_vertex(mut v: Vertex, delta: glam::Vec3, alpha: u32) -> Vertex {
    v.pos = (glam::Vec3::from_array(v.pos) + delta).to_array();
    v.color = v.color & 0xffffff | alpha;
    v
}
fn boundary(q: &[Vertex]) -> Option<(usize, i32)> {
    for axis in 0..3 {
        for (edge, step) in [(0., -1), (1., 1)] {
            if q.iter().all(|v| (v.pos[axis] - edge).abs() < 0.0001) {
                return Some((axis, step));
            }
        }
    }
    None
}
pub(super) fn models(game: &Game<'_>, camera: glam::DVec3, out: &mut Vec<Vertex>) {
    ACTIVE.with_borrow(|slot| {
        let Some(g) = slot else { return };
        if g.dimension != game.dim || g.display.hidden || g.display.wire || game.ui.hide_gui {
            return;
        }
        let start = out.len();
        game.mark_translucent_entity(start, "minecraft:block_display");
        let mut cache = std::collections::HashMap::new();
        let table = game.state_transforms();
        // entity.wgsl discards alpha below 0.1. Round up at the minimum.
        let alpha = (g.display.opacity as u32 * 255).div_ceil(100) << 24;
        let mut visible = Vec::new();
        let eye = camera.to_array();
        for (pos, t) in g.visible(eye.map(|c| c.floor() as i32)) {
            let Target::Known(id) = t else { continue };
            if !matches!(
                game.hn_lite_difference(pos, t),
                Some(Difference::Missing(_))
            ) {
                continue;
            }
            let mut mask = 0u8;
            if let Some(tab) = table.filter(|tab| tab.full_block(id)) {
                for axis in 0..3 {
                    if axis == 1 && !g.display.all {
                        continue;
                    }
                    for step in [-1, 1] {
                        let mut p = pos;
                        p[axis] += step;
                        if let Target::Known(next) = g.target(p) {
                            if tab.full_block(next) {
                                mask |= 1 << (axis * 2 + usize::from(step > 0));
                            }
                        }
                    }
                }
            }
            if mask == 63 {
                continue;
            }
            let delta = glam::DVec3::from_array(pos.map(|v| v as f64)) - camera;
            visible.push((
                (delta + glam::DVec3::splat(0.5)).length_squared() as u32,
                id,
                delta.as_vec3(),
                mask,
            ));
        }
        visible.sort_unstable_by_key(|v| v.0);
        // Reserve the closest ghosts first. Send those models far to near for alpha blending.
        let mut budget = 400_000usize;
        let mut packets = Vec::new();
        for (_, id, delta, mask) in visible.into_iter().take(32768) {
            let faces = cache.entry(id.0).or_insert_with(|| {
                let mut model = vec![];
                game.block_model_vertices(id, 42, glam::Mat4::IDENTITY, 0xf0f0, false, &mut model);
                if model.is_empty() {
                    game.special_block_model(id, glam::Mat4::IDENTITY, 255, &mut model);
                }
                model
                    .chunks_exact(4)
                    .map(|q| {
                        let flag = boundary(q)
                            .map_or(0u8, |(axis, step)| 1 << (axis * 2 + usize::from(step > 0)));
                        (flag, [q[0], q[1], q[2], q[3]])
                    })
                    .collect::<Vec<_>>()
            });
            let cost = faces.iter().filter(|(flag, _)| flag & mask == 0).count() * 4;
            if cost > budget {
                break;
            }
            budget -= cost;
            packets.push((id, delta, mask));
        }
        for (id, delta, mask) in packets.into_iter().rev() {
            for (flag, quad) in &cache[&id.0] {
                if flag & mask != 0 {
                    continue;
                }

                out.extend(quad.map(|v| ghost_vertex(v, delta, alpha)));
            }
        }
    });
}

const MENU: &[(&str, &str)] = &[
    ("Load schematic", "files"),
    ("Show / hide preview", "toggle"),
    ("Move placement", "move"),
    ("Rotate clockwise 90 degrees", "rotate"),
    ("Mirror X", "mirror x"),
    ("Mirror Z", "mirror z"),
    ("All layers", "all"),
    ("Single layer", "single"),
    ("Material list", "materials"),
    ("Verify placement", "verify"),
    ("Opacity", "opacity"),
    ("Wireframe on / off", "wire"),
    ("Set selection corner 1", "pos1"),
    ("Set selection corner 2", "pos2"),
    ("Unload placement", "off"),
];
const MOVE: &[(&str, &str)] = &[
    ("Move here", "here"),
    ("East  +X", "move 1 0 0"),
    ("West  -X", "move -1 0 0"),
    ("Up  +Y", "move 0 1 0"),
    ("Down  -Y", "move 0 -1 0"),
    ("South  +Z", "move 0 0 1"),
    ("North  -Z", "move 0 0 -1"),
];
impl Ui {
    fn len(&self) -> usize {
        match self.menu {
            Some(Panel::Main) => MENU.len(),
            Some(Panel::Move) => MOVE.len(),
            _ => self.items.len(),
        }
    }
    fn action(&mut self, key: &str) -> Option<String> {
        let panel = self.menu?;
        let n = self.len().max(1);
        match key {
            "key.keyboard.up" => self.row = (self.row + n - 1) % n,
            "key.keyboard.down" => self.row = (self.row + 1) % n,
            "key.keyboard.page.up" => self.row = self.row.saturating_sub(6),
            "key.keyboard.page.down" => self.row = (self.row + 6).min(n - 1),
            "key.keyboard.left" | "key.keyboard.backspace" => {
                self.menu = if panel == Panel::Main {
                    None
                } else {
                    Some(Panel::Main)
                };
                self.row = 0;
            }
            "key.keyboard.right" | "key.keyboard.enter" => {
                let action = match panel {
                    Panel::Main => MENU[self.row].1,
                    Panel::Move => MOVE[self.row].1,
                    Panel::Files => {
                        let i = self.row + 1;
                        self.menu = None;
                        return Some(format!("load {i}"));
                    }
                    _ => return None,
                };
                match action {
                    "files" => {
                        self.items = match files(Path::new(SCHEMATICS)) {
                            Ok(paths) if paths.is_empty() => {
                                self.menu = None;
                                return Some("open".into());
                            }
                            Ok(paths) => paths
                                .iter()
                                .map(|p| p.file_stem().unwrap().to_string_lossy().into_owned())
                                .collect(),
                            Err(e) => {
                                self.message = e.into();
                                return None;
                            }
                        };
                        self.menu = Some(Panel::Files);
                        self.row = 0;
                    }
                    "move" => {
                        self.menu = Some(Panel::Move);
                        self.row = 0;
                    }
                    "opacity" => {
                        return Some(ACTIVE.with_borrow(|g| {
                            format!(
                                "opacity {}",
                                g.as_ref().map_or(55, |g| match g.display.opacity {
                                    0..=34 => 35,
                                    35..=54 => 55,
                                    55..=74 => 75,
                                    75..=99 => 100,
                                    _ => 20,
                                })
                            )
                        }));
                    }
                    _ => return Some(action.into()),
                }
            }
            _ => (),
        }
        None
    }
}
fn menu_key(game: &mut Game<'_>, key: &str) {
    let action = UI.with_borrow_mut(|ui| ui.action(key));
    if let Some(action) = action {
        run(game, &action.split_whitespace().collect::<Vec<_>>());
    }
}
fn clipped(game: &Game<'_>, s: &str, width: f32) -> String {
    let mut result = String::new();
    for ch in s.chars().filter(|c| !c.is_control()).take(80) {
        result.push(ch);
        if game.native_text_width(&result) > width {
            result.pop();
            break;
        }
    }
    result
}
pub(super) fn hud(game: &Game<'_>, b: &mut HudBatch) {
    if !game.native_playing() || !game.native_window() {
        return;
    }
    UI.with_borrow(|ui| {
        ACTIVE.with_borrow(|slot| {
            let Some(panel) = ui.menu else {
                let Some(g) = slot else { return };
                if g.display.hidden || g.dimension != game.dim {
                    return;
                }
                let title = format!(
                    "Litematica  |  {}  |  {}%  |  M",
                    if g.display.all {
                        "All layers".into()
                    } else {
                        format!("Layer {} / {}", g.layer + 1, g.size[1])
                    },
                    g.display.opacity
                );
                let width = game.native_text_width(&title) + 12.;
                game.native_fill(b, [5., 5., width, 16.], 0xd51a2334);
                game.native_text(b, &title, [11., 9.], 0x68e2de, true);
                if let Some((p, t, index, diff)) = g.aim(game) {
                    let label = match t {
                        Target::Known(id) => game.state_string(id),
                        _ => g.labels[index].name.clone(),
                    };
                    let status = match diff {
                        Difference::Match => "Correct",
                        Difference::Wrong => "Wrong",
                        Difference::Missing(_) => "Missing",
                        Difference::Unknown => "Unknown",
                    };
                    let info = clipped(
                        game,
                        &format!("{status}  {}", label.trim_start_matches("minecraft:")),
                        b.width - 25.,
                    );
                    game.native_fill(
                        b,
                        [5., 22., game.native_text_width(&info) + 12., 15.],
                        0xd51a2334,
                    );
                    game.native_text(b, &info, [11., 25.], 0xffffff, true);
                    if diff == Difference::Wrong {
                        let actual = clipped(
                            game,
                            &format!(
                                "Found  {}",
                                game.state_string(game.world.block(p[0], p[1], p[2]))
                            ),
                            b.width - 25.,
                        );
                        game.native_fill(
                            b,
                            [5., 38., game.native_text_width(&actual) + 12., 15.],
                            0xd51a2334,
                        );
                        game.native_text(b, &actual, [11., 41.], 0xff9787, true);
                    }
                }
                return;
            };
            let title = match panel {
                Panel::Main => "Litematica",
                Panel::Files => "Load schematic",
                Panel::Move => "Move placement",
                Panel::Materials => "Materials   Need / Total / Unverified",
                Panel::Verify => "Verifier   First 512 differences",
            };
            let w = (b.width - 10.).min(274.);
            let x = (b.width - w) * 0.5;
            let rows = (((b.height - 80.) / 13.) as usize).clamp(1, 10);
            let h = 66. + rows as f32 * 13.;
            let y = (b.height - h) * 0.5;
            game.native_fill(b, [x, y, w, h], 0xf5101929);
            game.native_fill(b, [x, y, w, 2.], 0xff56d9c9);
            game.native_text(b, title, [x + 8., y + 8.], 0x70e1d3, true);
            let n = ui.len();
            let start = (ui.row / rows) * rows;
            for i in start..(start + rows).min(n) {
                let text = match panel {
                    Panel::Main => MENU[i].0,
                    Panel::Move => MOVE[i].0,
                    _ => &ui.items[i],
                };
                let sy = y + 23. + (i - start) as f32 * 13.;
                let selected = ui.row == i;
                if selected {
                    game.native_fill(b, [x + 5., sy - 2., w - 10., 12.], 0xff226960);
                }
                game.native_text(
                    b,
                    &clipped(game, text, w - 24.),
                    [x + 11., sy],
                    if selected { 0xffffff } else { 0xc2cee0 },
                    true,
                );
            }
            let status = if n == 0 { "No entries" } else { &ui.message };
            game.native_text(
                b,
                &clipped(game, status, w - 18.),
                [x + 8., y + h - 39.],
                0xffd491,
                true,
            );
            game.native_text(
                b,
                &format!(
                    "{}/{}   Up/Down   Enter select",
                    if n == 0 { 0 } else { ui.row + 1 },
                    n
                ),
                [x + 8., y + h - 25.],
                0xffffff,
                true,
            );
            game.native_text(
                b,
                "Backspace back    M close",
                [x + 8., y + h - 13.],
                0x9caec9,
                true,
            );
        })
    });
}

impl Game<'_> {
    fn schematic_selection(&self, args: &[&str], feet: Pos) -> Option<Checked<String>> {
        match args {
            ["pos1"] | ["pos2"] => {
                UI.with_borrow_mut(|ui| ui.corners[usize::from(args[0] == "pos2")] = Some(feet));
                Some(Ok(format!(
                    "{} at {} {} {}. /schem save NAME",
                    args[0], feet[0], feet[1], feet[2]
                )))
            }
            ["save", name] => Some(self.export_region(name)),
            _ => None,
        }
    }
    fn export_region(&self, name: &str) -> Checked<String> {
        use std::io::Write;
        if name.is_empty()
            || name.len() > 60
            || !name
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || b"_-".contains(&c))
        {
            return Err("Use a short name with letters, numbers, _ or -.");
        }
        let [Some(a), Some(b)] = UI.with_borrow(|ui| ui.corners) else {
            return Err("Set /schem pos1 and /schem pos2 at opposite corners first.");
        };
        let min: Pos = std::array::from_fn(|i| a[i].min(b[i]));
        let size: [usize; 3] = std::array::from_fn(|i| a[i].abs_diff(b[i]) as usize + 1);
        let n = volume(size)?;
        let mut indices = Vec::with_capacity(n);
        let mut palette = vec![Entry {
            name: "minecraft:air".into(),
            properties: BTreeMap::new(),
        }];
        let mut ids = std::collections::HashMap::new();
        for i in 0..n {
            let [w, _, d] = size;
            let pos = [
                min[0] + (i % w) as i32,
                min[1] + (i / w / d) as i32,
                min[2] + (i / w % d) as i32,
            ];
            if self.hn_lite_difference(pos, Target::Air).is_none() {
                return Err("Selection reaches unloaded chunks or outside world.");
            }
            let id = self.world.block(pos[0], pos[1], pos[2]);
            let index = if self.res.facts().is_air(id) {
                0
            } else if let Some(id) = ids.get(&id.0) {
                *id
            } else {
                let s = self
                    .pack
                    .assets
                    .registry
                    .state(id)
                    .ok_or("Unregistered block.")?;
                let index = u16::try_from(palette.len()).map_err(|_| "Too many states.")?;
                palette.push(Entry {
                    name: s.name.clone(),
                    properties: s.properties.clone(),
                });
                ids.insert(id.0, index);
                index
            };
            indices.push(index);
        }
        let bytes = encode_region(name, size, &palette, &indices)?;
        let dir = Path::new(SCHEMATICS);
        if !dir.exists() {
            fs::create_dir(dir).map_err(|_| "Could not create schematics directory.")?;
        }
        if files(dir)?.len() >= 256 {
            return Err("Schematic folder full.");
        }
        let mut file = fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(dir.join(format!("{name}.litematic")))
            .map_err(|_| "Could not create file. Choose a new name.")?;
        file.write_all(&bytes)
            .map_err(|_| "Write failed. Check available disk space.")?;
        Ok(format!("Saved {name}.litematic ({n} cells, blocks only)."))
    }
}
fn encode_region(
    name: &str,
    size: [usize; 3],
    palette: &[Entry],
    indices: &[u16],
) -> Checked<Vec<u8>> {
    use std::io::Write;
    let vector = |v: [usize; 3]| {
        Tag::compound([
            ("x", Tag::Int(v[0] as i32)),
            ("y", Tag::Int(v[1] as i32)),
            ("z", Tag::Int(v[2] as i32)),
        ])
    };
    let bits = (usize::BITS - (palette.len() - 1).leading_zeros()).max(2) as usize;
    let mut words = vec![0i64; (indices.len() * bits).div_ceil(64)];
    for (i, &index) in indices.iter().enumerate() {
        let at = i * bits;
        let off = at % 64;
        words[at / 64] |= (index as i64) << off;
        if off + bits > 64 {
            words[at / 64 + 1] |= (index as i64) >> (64 - off);
        }
    }
    let entries = palette
        .iter()
        .map(|e| {
            let properties = Tag::compound(
                e.properties
                    .iter()
                    .map(|(k, v)| (k.as_str(), Tag::String(v.as_str().into()))),
            );
            Tag::compound([
                ("Name", Tag::String(e.name.as_str().into())),
                ("Properties", properties),
            ])
        })
        .collect();
    let region = Tag::compound([
        ("Position", vector([0; 3])),
        ("Size", vector(size)),
        ("BlockStatePalette", Tag::List(entries)),
        ("BlockStates", Tag::LongArray(words)),
        ("Entities", Tag::List(vec![])),
        ("TileEntities", Tag::List(vec![])),
        ("PendingBlockTicks", Tag::List(vec![])),
        ("PendingFluidTicks", Tag::List(vec![])),
    ]);
    let metadata = Tag::compound([
        ("Name", Tag::String(name.into())),
        ("Author", Tag::String("Herps".into())),
        ("RegionCount", Tag::Int(1)),
        ("EnclosingSize", vector(size)),
        ("TotalVolume", Tag::Int(indices.len() as i32)),
        (
            "TotalBlocks",
            Tag::Int(indices.iter().filter(|&&v| v != 0).count() as i32),
        ),
    ]);
    let tag = Tag::compound([
        ("Version", Tag::Int(6)),
        (
            "MinecraftDataVersion",
            Tag::Int(horizon_world::DATA_VERSION),
        ),
        ("SubVersion", Tag::Int(1)),
        ("Metadata", metadata),
        ("Regions", Tag::compound([(name, region)])),
    ]);
    let raw = nbt::write_named(
        &nbt::NamedTag {
            name: "".into(),
            tag,
        },
        Limits {
            max_nodes: 500000,
            max_depth: 48,
            max_bytes: NBT_LIMIT,
        },
    )
    .map_err(|_| "Cannot encode selection.")?;
    let mut gzip = flate2::write::GzEncoder::new(Vec::new(), flate2::Compression::fast());
    gzip.write_all(&raw).map_err(|_| "Compression failed.")?;
    gzip.finish().map_err(|_| "Compression failed.")
}

#[cfg(test)]
mod preview_tests {
    use super::*;
    #[test]
    fn textured_faces_preserve_uv_shading_and_camera_offset() {
        let v = Vertex {
            pos: [1., 0., 0.],
            normal: [0; 4],
            uv: [0.75, 0.25],
            layer: 0,
            light: 0xf0f0,
            color: 0xff123456,
            glint_uv: [0.; 2],
        };
        let mut face = [v; 4];
        face[1].pos = [1., 1., 0.];
        face[2].pos = [1., 1., 1.];
        face[3].pos = [1., 0., 1.];
        assert_eq!(boundary(&face), Some((0, 1)));
        let p = ghost_vertex(v, glam::Vec3::new(-2., 4., 1.5), 0x8d000000);
        assert_eq!(p.pos, [-1., 4., 1.5]);
        assert_eq!(p.uv, v.uv);
        assert_eq!(p.color, 0x8d123456);
    }
    fn sample() -> Guide {
        Guide {
            dimension: Dim::Overworld,
            minimum: [-5, 70, 10],
            size: [3, 2, 2],
            layer: 0,
            palette: vec![
                Target::Air,
                Target::Known(BlockStateId(1)),
                Target::Known(BlockStateId(2)),
            ],
            indices: vec![1, 0, 0, 0, 0, 2, 0, 2, 0, 1, 0, 0],
            pending: vec![([0; 3], BlockStateId(1))],
            display: Display::default(),
            labels: vec![],
        }
    }
    #[test]
    fn transformations_preserve_layers_and_anchor() {
        let mut g = sample();
        let original = g.indices.clone();
        assert_eq!(g.visible(g.minimum).count(), 4);
        g.display.all = false;
        assert_eq!(g.visible(g.minimum).count(), 2);
        g.transform("rotate", |id| BlockStateId(id.0 + 5));
        assert_eq!(g.size, [2, 2, 3]);
        assert!(g.pending.is_empty());
        assert_eq!(g.target([-4, 70, 10]), Target::Known(BlockStateId(6)));
        assert_eq!(g.target([-5, 70, 12]), Target::Known(BlockStateId(7)));
        for _ in 0..3 {
            g.transform("rotate", |id| id);
        }
        assert_eq!(g.indices, original);
        for axis in ["x", "z"] {
            g.transform(axis, |id| id);
            assert_ne!(g.indices, original);
            g.transform(axis, |id| id);
            assert_eq!(g.indices, original);
        }
    }
    #[test]
    fn negative_regions_keep_relative_offsets() {
        let vector =
            |x| Tag::compound([("x", Tag::Int(x)), ("y", Tag::Int(1)), ("z", Tag::Int(1))]);
        let part = |x| {
            decode_part(&Tag::compound([
                ("Size", vector(-2)),
                ("Position", vector(x)),
                ("BlockStates", Tag::LongArray(vec![1])),
                (
                    "BlockStatePalette",
                    Tag::List(vec![
                        Tag::compound([("Name", Tag::String("minecraft:air".into()))]),
                        Tag::compound([("Name", Tag::String("minecraft:stone".into()))]),
                    ]),
                ),
            ]))
            .unwrap()
        };
        assert_eq!(part(-1).minimum, [-2, 1, 1]);
        let plan = combine(vec![part(-1), part(2)], [10, 60, 30]).unwrap();
        assert_eq!(plan.indices, vec![1, 0, 0, 1, 0]);
        assert_eq!(plan.palette.len(), 2);
        assert_eq!(plan.minimum, [10, 60, 30]);
    }
    #[test]
    fn menu_navigation_wraps_and_selects_actions() {
        let mut ui = Ui {
            menu: Some(Panel::Main),
            ..Ui::default()
        };
        ui.action("key.keyboard.up");
        assert_eq!(ui.row, MENU.len() - 1);
        ui.action("key.keyboard.down");
        ui.row = 2;
        ui.action("key.keyboard.enter");
        assert!(ui.menu == Some(Panel::Move));
        ui.action("key.keyboard.down");
        assert_eq!(
            ui.action("key.keyboard.enter").as_deref(),
            Some("move 1 0 0")
        );
        ui.action("key.keyboard.backspace");
        assert!(ui.menu == Some(Panel::Main));
    }
    #[test]
    fn exported_states_and_packed_words_round_trip() {
        let palette = (0..9)
            .map(|n| Entry {
                name: format!("minecraft:test_{n}"),
                properties: [("axis".into(), "x".into())].into(),
            })
            .collect::<Vec<_>>();
        let indices = (0..66).map(|n| n % 9).collect::<Vec<_>>();
        let bytes = encode_region("demo", [11, 3, 2], &palette, &indices).unwrap();
        let mut raw = vec![];
        GzDecoder::new(&bytes[..]).read_to_end(&mut raw).unwrap();
        let (named, _) = nbt::read_named(&raw, Limits::saved()).unwrap();
        let plan = decode_part(named.tag.get("Regions").unwrap().get("demo").unwrap()).unwrap();
        assert_eq!(plan.indices, indices);
        assert_eq!(plan.palette[8].properties["axis"], "x");
    }
}

impl Guide {
    fn aim(&self, game: &Game<'_>) -> Option<(Pos, Target, usize, Difference)> {
        if self.display.hidden || game.dim != self.dimension {
            return None;
        }
        let eye = game.eye_position()?;
        let dir = game.interaction_direction();
        for i in 0..=128 {
            let p = std::array::from_fn(|a| (eye[a] + i as f64 / 8. * dir[a]).floor() as i32);
            let Some(index) = self.offset(p) else {
                continue;
            };
            if !self.display.all && p[1] != self.minimum[1] + self.layer as i32 {
                continue;
            }
            let t = self.target(p);
            if t != Target::Air
                && let Some(diff) = game.hn_lite_difference(p, t)
            {
                return Some((p, t, self.indices[index] as usize, diff));
            }
        }
        None
    }
    fn remember(&self, game: &Game<'_>, name: &str) -> Checked<String> {
        use std::io::Write;
        let path = placement_path(game, name)?;
        let mut palette = self.labels.clone();
        for (slot, t) in palette.iter_mut().zip(&self.palette) {
            if let Target::Known(id) = t
                && let Some(state) = game.pack.assets.registry.state(*id)
            {
                slot.name = state.name.clone();
                slot.properties = state.properties.clone();
            }
        }
        let plan = Plan {
            version: 1,
            minimum: self.minimum,
            size: self.size,
            layer: self.layer,
            palette,
            indices: self.indices.clone(),
        };
        let bytes = serde_json::to_vec(&(self.dimension.id(), plan, self.display.clone()))
            .map_err(|_| "Cannot serialize placement.")?;
        if bytes.len() > MAX_BYTES as usize {
            return Err("Placement exceeds 8 MiB.");
        }
        let mut f = fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(path)
            .map_err(|_| "Use a new placement name.")?;
        f.write_all(&bytes).map_err(|_| "Placement write failed.")?;
        Ok(format!("Saved placement. /schem restore {name}"))
    }
}
fn placement_path(game: &Game<'_>, name: &str) -> Checked<PathBuf> {
    if name.is_empty()
        || name.len() > 48
        || !name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
    {
        return Err("Use 1-48 letters, numbers, - or _.");
    }
    let dir = game.native_data_dir(MOD_ID);
    fs::create_dir_all(&dir).map_err(|_| "Could not access placement folder.")?;
    if !fs::symlink_metadata(&dir).is_ok_and(|m| m.is_dir() && !linked(&m)) {
        return Err("Expected a regular placement folder.");
    }
    Ok(dir.join(format!("placement-{name}.json")))
}
fn restore(game: &Game<'_>, name: &str) -> Checked<(Plan, Display)> {
    let path = placement_path(game, name)?;
    if !fs::symlink_metadata(&path)
        .is_ok_and(|m| m.is_file() && !linked(&m) && m.len() <= MAX_BYTES)
    {
        return Err("Missing or invalid placement.");
    }
    let mut data = vec![];
    fs::File::open(path)
        .and_then(|f| f.take(MAX_BYTES + 1).read_to_end(&mut data))
        .map_err(|_| "Could not read placement.")?;
    let (dimension, plan, display): (String, Plan, Display) =
        serde_json::from_slice(&data).map_err(|_| "Invalid placement.")?;
    if dimension != game.dim.id() {
        return Err("Switch to the saved dimension first.");
    }
    if !(10..=100).contains(&display.opacity) {
        return Err("Invalid opacity.");
    }
    Ok((
        Plan::parse(&serde_json::to_vec(&plan).map_err(|_| "Invalid placement.")?)?,
        display,
    ))
}
