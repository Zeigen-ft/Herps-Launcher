//! Reader and pose evaluator for the Herps Studio model interchange.
#[path = "../../animation/mod.rs"]
pub mod skeletal;
use glam::{Mat4, Vec3, Vec3A};
use serde::Deserialize;
use std::{
    collections::{HashMap, HashSet},
    io::{self, Cursor, Read},
    path::Path,
};

type Result<T> = io::Result<T>;
fn check(ok: bool, why: &str) -> Result<()> {
    if ok {
        Ok(())
    } else {
        Err(io::Error::new(io::ErrorKind::InvalidData, why))
    }
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Document {
    schema: u32,
    id: String,
    texture: String,
    texture_size: [u32; 2],
    bones: Vec<Bone>,
    clips: Vec<Clip>,
    creature: Option<Creature>,
    scale: Option<f32>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Creature {
    phase_multiplier: f32,
    look_bone: String,
    look: [f32; 2],
    hide_for_baby: Vec<String>,
    baby_layer: Option<BabyLayer>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct BabyLayer {
    head_root: String,
    head_scale: f32,
    head_offset: [f32; 3],
    body_scale: f32,
    body_offset: [f32; 3],
}
#[derive(Clone, Copy)]
pub struct CreaturePose {
    pub speed: f32,
    pub phase: f32,
    pub age: f32,
    pub pitch: f32,
    pub head_yaw: f32,
    pub baby: bool,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Bone {
    name: String,
    parent: Option<String>,
    pivot: [f32; 3],
    rotation: [f32; 3],
    cubes: Vec<Cube>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Cube {
    origin: [f32; 3],
    size: [f32; 3],
    uv: [f32; 2],
    inflate: Option<f32>,
    mirror: Option<bool>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Clip {
    name: String,
    seconds: f32,
    #[serde(rename = "loop")]
    looping: bool,
    tracks: Vec<Track>,
    interpolation: Option<Interpolation>,
}
#[derive(Clone, Copy, Deserialize)]
#[serde(rename_all = "snake_case")]
enum Interpolation {
    Linear,
    SineOut,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Track {
    bone: String,
    rotation: Vec<Key>,
    translation: Option<Vec<Key>>,
    #[serde(skip)]
    index: usize,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Key {
    time: f32,
    value: [f32; 3],
}
fn part(s: &str) -> bool {
    !matches!(s, "" | "." | "..")
        && s.bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b"._-".contains(&b))
}
fn resource(id: &str) -> Result<(&str, &str)> {
    let (ns, path) = id.split_once(':').unwrap_or_default();
    check(
        id.len() <= 256 && part(ns) && path.split('/').all(part),
        "invalid resource id",
    )?;
    Ok((ns, path))
}
fn bounded(a: [f32; 3]) -> bool {
    a.iter().all(|x| x.abs() <= 65536.)
}
fn read(root: &Path, path: &Path, max: u64) -> Result<Vec<u8>> {
    let file = root.join(path).canonicalize()?;
    check(
        file.starts_with(root) && file.is_file(),
        "asset outside export folder or not a file",
    )?;
    let mut bytes = Vec::new();
    std::fs::File::open(file)?
        .take(max + 1)
        .read_to_end(&mut bytes)?;
    check(bytes.len() as u64 <= max, "asset too large")?;
    Ok(bytes)
}
pub struct Model {
    rig: Option<std::sync::Arc<skeletal::Rig>>,
    doc: Document,
    order: Vec<(usize, Option<usize>)>,
    faces: Vec<Face>,
    rgba: Vec<u8>,
}
struct Face {
    bone: usize,
    points: [Vec3; 4],
    uv: [[f32; 2]; 4],
}
#[derive(Clone, Copy, Debug)]
pub struct Vertex {
    pub pos: [f32; 3],
    pub uv: [f32; 2],
    pub normal: [i8; 4],
}

impl Model {
    pub fn id(&self) -> &str {
        &self.doc.id
    }
    pub fn texture(&self) -> ([u32; 2], &[u8]) {
        (self.doc.texture_size, &self.rgba)
    }
    pub fn load(folder: &Path) -> Result<Self> {
        let root = folder.canonicalize()?;
        let model_json = read(&root, Path::new("model.json"), 4 << 20)?;
        let doc: Document = serde_json::from_slice(&model_json)?;
        resource(&doc.id)?;
        check(
            doc.scale.is_none_or(|scale| scale > 0. && scale <= 16.),
            "invalid renderer scale",
        )?;
        let (ns, path) = resource(&doc.texture)?;
        check(
            matches!(doc.schema, 1 | 2)
                && (doc.schema != 1 || (doc.creature.is_none() && doc.scale.is_none()))
                && (1..=512).contains(&doc.bones.len())
                && doc.clips.len() <= 256,
            "unsupported schema or model limits",
        )?;
        check(
            doc.texture_size.iter().all(|v| (1..=4096).contains(v)),
            "invalid texture size",
        )?;
        let bytes = read(
            &root,
            Path::new(&format!("assets/{ns}/textures/{path}.png")),
            32 << 20,
        )?;
        let mut decoder = png::Decoder::new(Cursor::new(bytes));
        decoder.set_transformations(
            png::Transformations::normalize_to_color8() | png::Transformations::ALPHA,
        );
        let mut reader = decoder.read_info()?;
        let info = reader.info();
        check(
            [info.width, info.height] == doc.texture_size && info.animation_control.is_none(),
            "texture dimensions mismatch or animated PNG",
        )?;
        let mut rgba = vec![
            0;
            reader
                .output_buffer_size()
                .ok_or_else(|| io::Error::other("texture overflow"))?
        ];
        let frame = reader.next_frame(&mut rgba)?;
        if frame.color_type == png::ColorType::GrayscaleAlpha {
            rgba = rgba
                .chunks_exact(2)
                .flat_map(|p| [p[0], p[0], p[0], p[1]])
                .collect();
        } else {
            check(
                frame.color_type == png::ColorType::Rgba,
                "unsupported texture",
            )?;
        }
        reader.finish()?;
        let mut model = Self::build(doc, rgba)?;
        if !model.doc.clips.is_empty() && model.doc.creature.is_none() {
            model.rig = skeletal::Rig::decode(&model_json)
                .ok()
                .map(std::sync::Arc::new);
        }
        Ok(model)
    }
    fn build(mut doc: Document, rgba: Vec<u8>) -> Result<Self> {
        let mut names = HashMap::new();
        let mut faces = Vec::new();
        let mut boxes = 0;
        for (i, b) in doc.bones.iter().enumerate() {
            check(
                !b.name.is_empty() && b.name.len() <= 256 && names.insert(&b.name, i).is_none(),
                "invalid or duplicate bone",
            )?;
            check(bounded(b.pivot) && bounded(b.rotation), "invalid bind pose")?;
            for cube in &b.cubes {
                boxes += 1;
                check(boxes <= 4096, "too many cubes")?;
                if doc.schema == 2 {
                    cube.bake_java(i, doc.texture_size, &mut faces)?;
                } else {
                    check(
                        cube.inflate.is_none() && cube.mirror.is_none(),
                        "v2 cube fields in v1 export",
                    )?;
                    cube.bake(i, doc.texture_size, &mut faces)?;
                }
            }
        }
        check(!faces.is_empty(), "empty model")?;
        if let Some(creature) = &doc.creature {
            check(
                creature.phase_multiplier.is_finite()
                    && creature.phase_multiplier > 0.
                    && creature.phase_multiplier <= 1024.
                    && creature.look.iter().all(|value| value.abs() <= 10.)
                    && names.contains_key(&creature.look_bone)
                    && creature.hide_for_baby.len() <= names.len()
                    && creature
                        .hide_for_baby
                        .iter()
                        .all(|name| names.contains_key(name)),
                "invalid creature pose",
            )?;
            if let Some(layer) = &creature.baby_layer {
                check(
                    names
                        .get(&layer.head_root)
                        .is_some_and(|&i| doc.bones[i].parent.is_none())
                        && [layer.head_scale, layer.body_scale]
                            .into_iter()
                            .all(|v| v > 0. && v <= 16.)
                        && bounded(layer.head_offset)
                        && bounded(layer.body_offset),
                    "invalid baby model layer",
                )?;
            }
        }
        let mut order = Vec::new();
        let mut ready = vec![false; doc.bones.len()];
        while order.len() < ready.len() {
            let before = order.len();
            for (i, b) in doc.bones.iter().enumerate() {
                if ready[i] {
                    continue;
                }
                let parent = match &b.parent {
                    None => None,
                    Some(p) => Some(
                        *names
                            .get(p)
                            .ok_or_else(|| io::Error::other("missing parent bone"))?,
                    ),
                };
                if parent.is_none_or(|p| ready[p]) {
                    ready[i] = true;
                    order.push((i, parent));
                }
            }
            check(order.len() > before, "cyclic bone hierarchy")?;
        }
        let mut clips = HashSet::new();
        for clip in &mut doc.clips {
            check(
                !clip.name.is_empty()
                    && clips.insert(&clip.name)
                    && clip.seconds.is_finite()
                    && clip.seconds > 0.
                    && (doc.schema == 2 || clip.interpolation.is_none()),
                "invalid clip",
            )?;
            let mut seen = HashSet::new();
            for track in &mut clip.tracks {
                track.index = *names
                    .get(&track.bone)
                    .ok_or_else(|| io::Error::other("unknown track bone"))?;
                check(
                    seen.insert(track.index) && !track.rotation.is_empty(),
                    "duplicate or empty track",
                )?;
                check(
                    doc.schema == 2 || track.translation.is_none(),
                    "translated v1 track",
                )?;
                validate_keys(&track.rotation, clip.seconds)?;
                if let Some(translation) = &track.translation {
                    validate_keys(translation, clip.seconds)?;
                }
            }
        }
        Ok(Self {
            rig: None,
            doc,
            order,
            faces,
            rgba,
        })
    }
    /// Emit consecutive groups of four vertices. Reuse the buffer across frames.
    pub fn draw(
        &self,
        clip: Option<&str>,
        seconds: f32,
        pose: Mat4,
        out: &mut Vec<Vertex>,
    ) -> Result<()> {
        self.draw_pose(clip, seconds, pose, None, out)
    }

    /// Stateless clip sampling. Each render thread reuses one player and
    /// explicit simulation time, so two mobs never share transition state.
    pub fn draw_skeletal(
        &self,
        name: &str,
        time: f32,
        pose: Mat4,
        out: &mut Vec<Vertex>,
    ) -> Result<()> {
        use skeletal::{Controls, Player, Rig, State};
        use std::{cell::RefCell, sync::Arc};
        let Some((rig, clip)) = self
            .rig
            .as_ref()
            .and_then(|rig| rig.clip(name).map(|i| (rig, i)))
        else {
            return self.draw(Some(name), time, pose, out);
        };
        check(time.is_finite() && time >= 0., "invalid clip time")?;
        thread_local! {
            static PLAYER: RefCell<Option<(Arc<Rig>,Player)>>=const{RefCell::new(None)};
        }
        PLAYER.with_borrow_mut(|slot| {
            if slot.as_ref().is_none_or(|(old, _)| !Arc::ptr_eq(old, rig)) {
                let player = Player::new(
                    rig.clone(),
                    State {
                        clip,
                        start: 0.,
                        sequence: 0,
                    },
                )
                .ok_or_else(|| io::Error::other("clip"))?;
                *slot = Some((rig.clone(), player));
            }
            let (_, player) = slot.as_mut().unwrap();
            let state = player.snapshot();
            if state.clip != clip {
                player.transition(
                    State {
                        clip,
                        start: 0.,
                        sequence: state.sequence + 1,
                    },
                    0.,
                );
            }
            let matrices = player
                .pose(time.into(), 0., 1., &Controls::default())
                .ok_or_else(|| io::Error::other("pose"))?;
            self.draw_matrices(matrices, pose, out)
        })
    }

    pub fn has_baby_layer(&self) -> bool {
        self.doc
            .creature
            .as_ref()
            .is_some_and(|c| c.baby_layer.is_some())
    }

    pub fn draw_creature(
        &self,
        state: CreaturePose,
        pose: Mat4,
        out: &mut Vec<Vertex>,
    ) -> Result<()> {
        let phase = self
            .doc
            .creature
            .as_ref()
            .map_or(state.phase, |c| state.phase * c.phase_multiplier);
        let (clip, time) = if self.doc.creature.is_some() && state.speed > 0. {
            self.locomotion(1., phase, state.age)
        } else {
            self.locomotion(state.speed, phase, state.age)
        };
        self.draw_pose(clip, time, pose, Some(state), out)
    }

    fn draw_pose(
        &self,
        clip: Option<&str>,
        seconds: f32,
        pose: Mat4,
        state: Option<CreaturePose>,
        out: &mut Vec<Vertex>,
    ) -> Result<()> {
        out.clear();
        check(
            seconds.is_finite() && seconds >= 0. && pose.is_finite(),
            "invalid time or transform",
        )?;
        let mut angles = [Vec3::ZERO; 512];
        let mut translations = [Vec3::ZERO; 512];
        if let Some(name) = clip {
            let c = self
                .doc
                .clips
                .iter()
                .find(|c| c.name == name)
                .ok_or_else(|| io::Error::other("unknown clip"))?;
            let time = if c.looping {
                seconds % c.seconds
            } else {
                seconds.min(c.seconds)
            };
            for track in &c.tracks {
                angles[track.index] = sample_keys(&track.rotation, time, c.interpolation);
                if let Some(translation) = &track.translation {
                    translations[track.index] = sample_keys(translation, time, c.interpolation);
                }
            }
        }
        let creature = self.doc.creature.as_ref().zip(state);
        let baby_layer = creature
            .and_then(|(creature, state)| creature.baby_layer.as_ref().filter(|_| state.baby));
        let mut hidden = [false; 512];
        let mut world = [Mat4::IDENTITY; 512];
        let base = pose * Mat4::from_scale(Vec3::splat(self.doc.scale.unwrap_or(1.) / 16.));
        for &(i, parent) in &self.order {
            let b = &self.doc.bones[i];
            let p = Vec3::from(b.pivot);
            if let Some((settings, state)) = creature {
                if clip == Some("walk") {
                    angles[i] *= state.speed;
                    translations[i] *= state.speed;
                }
                if b.name == settings.look_bone {
                    angles[i].x += state.pitch * settings.look[0];
                    angles[i].y += state.head_yaw * settings.look[1];
                }
                hidden[i] = state.baby
                    && (parent.is_some_and(|j| hidden[j])
                        || settings.hide_for_baby.contains(&b.name));
            }
            let a = (Vec3::from(b.rotation) + angles[i]) * std::f32::consts::PI / 180.;
            let parent_pose = match (parent, baby_layer) {
                (Some(j), _) => world[j],
                (None, Some(layer)) => {
                    let (scale, offset) = if b.name == layer.head_root {
                        (layer.head_scale, layer.head_offset)
                    } else {
                        (layer.body_scale, layer.body_offset)
                    };
                    base * Mat4::from_translation(Vec3::from(offset))
                        * Mat4::from_scale(Vec3::splat(scale))
                }
                (None, None) => base,
            };
            world[i] = parent_pose
                * Mat4::from_translation(p + translations[i])
                * Mat4::from_rotation_z(a.z)
                * Mat4::from_rotation_y(a.y)
                * Mat4::from_rotation_x(a.x)
                * Mat4::from_translation(-p);
        }
        self.emit_faces(&world, &hidden, out)
    }

    /// Adult pose matrices in document order, before root scaling.
    pub fn draw_matrices(
        &self,
        matrices: &[Mat4],
        pose: Mat4,
        out: &mut Vec<Vertex>,
    ) -> Result<()> {
        out.clear();
        check(
            matrices.len() == self.doc.bones.len() && pose.is_finite(),
            "invalid skeleton",
        )?;
        let base = pose * Mat4::from_scale(Vec3::splat(self.doc.scale.unwrap_or(1.) / 16.));
        let mut world = [Mat4::IDENTITY; 512];
        for (dst, local) in world.iter_mut().zip(matrices) {
            *dst = base * *local;
            check(dst.is_finite(), "invalid matrix")?;
        }
        self.emit_faces(&world, &[false; 512], out)
    }

    fn emit_faces(&self, world: &[Mat4], hidden: &[bool], out: &mut Vec<Vertex>) -> Result<()> {
        out.reserve(self.faces.len() * 4);
        for face in &self.faces {
            if hidden[face.bone] {
                continue;
            }
            let transform = world[face.bone];
            let points = face.points.map(|p| transform.transform_point3a(p.into()));
            let n = (points[1] - points[0])
                .cross(points[2] - points[0])
                .normalize_or_zero()
                * 127.;
            let normal = pack_normal(n);
            for (p, uv) in points.into_iter().zip(face.uv) {
                out.push(Vertex {
                    pos: p.to_array(),
                    uv,
                    normal,
                });
            }
        }
        Ok(())
    }
}
// Vector round can use ties-to-even on some targets. Match f32::round
// (half away from zero) even for values just below the half step.
#[inline]
fn pack_normal(n: Vec3A) -> [i8; 4] {
    let magnitude = n.abs();
    let whole = magnitude.floor();
    let increment = Vec3A::select(
        (magnitude - whole).cmpge(Vec3A::splat(0.5)),
        Vec3A::ONE,
        Vec3A::ZERO,
    );
    let signed = (whole + increment).copysign(n);
    [signed.x as i8, signed.y as i8, signed.z as i8, -127]
}

#[cfg(test)]
#[test]
fn normal_packing_matches_scalar_at_every_half_step() {
    for step in -127..127 {
        let mid = step as f32 + 0.5;
        let v = Vec3A::new(mid.next_down(), mid, mid.next_up());
        let [x, y, z] = v.to_array().map(|f| f.round() as i8);
        assert_eq!(pack_normal(v), [x, y, z, -127]);
    }
    assert_eq!(pack_normal(Vec3A::ZERO), [0, 0, 0, -127]);
}

fn validate_keys(keys: &[Key], seconds: f32) -> Result<()> {
    check(!keys.is_empty(), "empty animation channel")?;
    let mut previous = -1.;
    for key in keys {
        check(
            key.time >= 0. && key.time > previous && key.time <= seconds && bounded(key.value),
            "invalid animation key",
        )?;
        previous = key.time;
    }
    Ok(())
}

fn sample_keys(keys: &[Key], time: f32, interpolation: Option<Interpolation>) -> Vec3 {
    let i = keys.partition_point(|k| k.time <= time);
    if i == 0 {
        return keys[0].value.into();
    }
    if i == keys.len() {
        return keys[i - 1].value.into();
    }
    let (a, b) = (&keys[i - 1], &keys[i]);
    let t = (time - a.time) / (b.time - a.time);
    let fraction = match interpolation {
        Some(Interpolation::SineOut) => (t * std::f32::consts::FRAC_PI_2).sin(),
        Some(Interpolation::Linear) | None => t,
    };
    Vec3::from(a.value).lerp(b.value.into(), fraction)
}

impl Cube {
    fn bake_java(&self, bone: usize, texture: [u32; 2], out: &mut Vec<Face>) -> Result<()> {
        let [w, h, d] = self.size;
        let [u, v] = self.uv;
        let [tw, th] = texture.map(|x| x as f32);
        let inflate = self.inflate.unwrap_or(0.);
        check(
            bounded(self.origin)
                && self.size.iter().all(|x| (0. ..=65536.).contains(x))
                && self.size.iter().filter(|&&x| x > 0.).count() >= 2
                && inflate.abs() <= 65536.
                && self.size.iter().all(|x| x + 2. * inflate >= 0.)
                // A flat XZ plane has no side faces. Its first sampled U is u+d.
                && (u >= 0. || (h == 0. && inflate == 0. && u + d >= 0.))
                && v >= 0.
                && u + 2. * (d + w) <= tw
                && v + d + h <= th,
            "invalid Java box or UV bounds",
        )?;
        let lo = Vec3::from(self.origin) - Vec3::splat(inflate);
        let hi = Vec3::from(self.origin) + Vec3::from(self.size) + Vec3::splat(inflate);
        // Source vertices after reversing both X and Y. Texture dimensions
        // come from the undeformed box even when its geometry is inflated.
        let mirrored = self.mirror.unwrap_or(false);
        let (left_x, right_x) = if mirrored { (lo.x, hi.x) } else { (hi.x, lo.x) };
        let p = [
            Vec3::new(left_x, hi.y, lo.z),
            Vec3::new(right_x, hi.y, lo.z),
            Vec3::new(right_x, lo.y, lo.z),
            Vec3::new(left_x, lo.y, lo.z),
            Vec3::new(left_x, hi.y, hi.z),
            Vec3::new(right_x, hi.y, hi.z),
            Vec3::new(right_x, lo.y, hi.z),
            Vec3::new(left_x, lo.y, hi.z),
        ];
        let u1 = u + d;
        let u2 = u1 + w;
        let u3 = u2 + w;
        let u4 = u2 + d;
        let u5 = u4 + w;
        let v1 = v + d;
        let v2 = v1 + h;
        for (indices, left, top, right, bottom) in [
            ([5, 4, 0, 1], u1, v, u2, v1),
            ([2, 3, 7, 6], u2, v1, u3, v),
            ([0, 4, 7, 3], u, v1, u1, v2),
            ([1, 0, 3, 2], u1, v1, u2, v2),
            ([5, 1, 2, 6], u2, v1, u4, v2),
            ([4, 5, 6, 7], u4, v1, u5, v2),
        ] {
            let mut points = indices.map(|index| p[index]);
            if (points[1] - points[0])
                .cross(points[3] - points[0])
                .length_squared()
                == 0.
            {
                continue;
            }
            let (l, t, r, b) = (left / tw, top / th, right / tw, bottom / th);
            let mut uv = [[r, t], [l, t], [l, b], [r, b]];
            if mirrored {
                points.reverse();
                uv.reverse();
            }
            out.push(Face { bone, points, uv });
        }
        Ok(())
    }

    fn bake(&self, bone: usize, texture: [u32; 2], out: &mut Vec<Face>) -> Result<()> {
        let [w, h, d] = self.size;
        let [u, v] = self.uv;
        let [tw, th] = texture.map(|x| x as f32);
        check(
            bounded(self.origin)
                && self.size.iter().all(|x| *x > 0.)
                && u >= 0.
                && v >= 0.
                && u + 2. * (d + w) <= tw
                && v + d + h <= th,
            "invalid cube or UV bounds",
        )?;
        let o = Vec3::from(self.origin);
        let (x, y, z) = (Vec3::X * w, Vec3::Y * h, Vec3::Z * d);
        // Bottom left corner, right and up vectors, then pixel offsets in the box net.
        for (corner, right, up, s, t) in [
            (o, z, y, 0., d),
            (o + z, x, y, d, d),
            (o + x + z, -z, y, d + w, d),
            (o + x, -x, y, 2. * d + w, d),
            (o + y + z, x, -z, d, 0.),
            (o, x, z, d + w, 0.),
        ] {
            let (l, r, b, t) = (
                (u + s) / tw,
                (u + s + right.length()) / tw,
                (v + t + up.length()) / th,
                (v + t) / th,
            );
            out.push(Face {
                bone,
                points: [corner, corner + right, corner + right + up, corner + up],
                uv: [[l, b], [r, b], [r, t], [l, t]],
            });
        }
        Ok(())
    }
}

impl Model {
    /// Map the engine's accumulated limb motion to one walk cycle per full turn.
    /// Idle clips use elapsed game seconds. Unanimated exports keep the bind pose.
    pub fn locomotion(&self, speed: f32, phase: f32, age: f32) -> (Option<&'static str>, f32) {
        if speed > 0.01
            && let Some(walk) = self.doc.clips.iter().find(|c| c.name == "walk")
        {
            let fraction = phase.rem_euclid(std::f32::consts::TAU) / std::f32::consts::TAU;
            return (Some("walk"), fraction * walk.seconds);
        }
        if self.doc.clips.iter().any(|c| c.name == "idle") {
            return (Some("idle"), age);
        }
        (None, 0.)
    }
}
