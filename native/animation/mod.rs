//! Absolute seconds on a shared simulation timeline. No renderer dependency.
use glam::{EulerRot, Mat4, Quat, Vec3};
use serde::Deserialize;
use std::{collections::HashMap, sync::Arc};

#[derive(Deserialize)]
struct Document {
    schema: u8,
    bones: Vec<Bone>,
    clips: Vec<Clip>,
}
#[derive(Deserialize)]
struct Bone {
    name: String,
    parent: Option<String>,
    pivot: [f32; 3],
    rotation: [f32; 3],
}
#[derive(Deserialize)]
struct Clip {
    name: String,
    seconds: f32,
    #[serde(rename = "loop")]
    looping: bool,
    tracks: Vec<Track>,
    interpolation: Option<String>,
    #[serde(default)]
    events: Vec<(f32, String)>,
}
#[derive(Deserialize)]
struct Track {
    bone: String,
    #[serde(skip)]
    index: usize,
    #[serde(default)]
    rotation: Vec<Key>,
    translation: Option<Vec<Key>>,
    scale: Option<Vec<Key>>,
}
#[derive(Deserialize)]
struct Key {
    time: f32,
    value: [f32; 3],
}
fn quat(v: Vec3) -> Quat {
    let v = v * std::f32::consts::PI / 180.;
    Quat::from_euler(EulerRot::ZYX, v.z, v.y, v.x)
}
fn sample<T: Copy>(
    keys: &[Key],
    time: f32,
    sine: bool,
    default: T,
    map: impl Fn(Vec3) -> T,
    mix: impl Fn(T, T, f32) -> T,
) -> T {
    if keys.is_empty() {
        return default;
    }
    let i = keys.partition_point(|k| k.time < time);
    let a = &keys[i.saturating_sub(1)];
    let b = &keys[i.min(keys.len() - 1)];
    let x = map(a.value.into());
    if a.time == b.time {
        return x;
    }
    let f = (time - a.time) / (b.time - a.time);
    mix(
        x,
        map(b.value.into()),
        if sine {
            (f * std::f32::consts::FRAC_PI_2).sin()
        } else {
            f
        },
    )
}
pub struct Rig {
    doc: Document,
    bind: Vec<Quat>,
    order: Vec<(usize, Option<usize>)>,
}
impl Rig {
    pub fn decode(bytes: &[u8]) -> Result<Self, String> {
        if bytes.len() > 16 << 20 {
            return Err("oversized".into());
        }
        let mut doc: Document = serde_json::from_slice(bytes).map_err(|e| e.to_string())?;
        let n = doc.bones.len();
        let mut ids = HashMap::new();
        let mut order = Vec::new();
        if !matches!(doc.schema, 1 | 2) || !(1..=512).contains(&n) {
            return Err("schema or bones".into());
        }
        while order.len() < n {
            let before = order.len();
            for (i, b) in doc.bones.iter().enumerate() {
                if ids.contains_key(&b.name) {
                    continue;
                }
                let parent = match &b.parent {
                    Some(name) => {
                        let Some(&p) = ids.get(name) else { continue };
                        Some(p)
                    }
                    None => None,
                };
                if b.name.is_empty() || b.pivot.iter().chain(&b.rotation).any(|v| v.abs() > 65536.)
                {
                    return Err("bone".into());
                }
                ids.insert(b.name.clone(), i);
                order.push((i, parent));
            }
            if before == order.len() {
                return Err("duplicate, missing or cyclic bone".into());
            }
        }
        let mut names = std::collections::HashSet::new();
        for c in &mut doc.clips {
            if !names.insert(&c.name)
                || !(0.0001..=86400.).contains(&c.seconds)
                || !matches!(
                    c.interpolation.as_deref(),
                    None | Some("linear" | "sine_out")
                )
                || c.events.iter().any(|(t, _)| !(0.0..=c.seconds).contains(t))
            {
                return Err("clip".into());
            }
            c.events.sort_by(|a, b| a.0.total_cmp(&b.0));
            let mut seen = vec![false; n];
            for t in &mut c.tracks {
                t.index = *ids.get(&t.bone).ok_or("unknown bone")?;
                if std::mem::replace(&mut seen[t.index], true) {
                    return Err("duplicate track".into());
                }
                for keys in [
                    &t.rotation[..],
                    t.translation.as_deref().unwrap_or_default(),
                    t.scale.as_deref().unwrap_or_default(),
                ] {
                    if keys.windows(2).any(|w| w[0].time >= w[1].time)
                        || keys.iter().any(|k| {
                            !(0.0..=c.seconds).contains(&k.time)
                                || k.value.iter().any(|v| v.abs() > 65536.)
                        })
                    {
                        return Err("key".into());
                    }
                }
            }
        }
        let bind = doc.bones.iter().map(|b| quat(b.rotation.into())).collect();
        Ok(Self { doc, order, bind })
    }
    pub fn bone(&self, name: &str) -> Option<usize> {
        self.doc.bones.iter().position(|b| b.name == name)
    }
    pub fn clip(&self, name: &str) -> Option<usize> {
        self.doc.clips.iter().position(|c| c.name == name)
    }
}
#[derive(Default)]
pub struct Cache(HashMap<Vec<u8>, Arc<Rig>>);
impl Cache {
    pub fn get(&mut self, data: &[u8]) -> Result<Arc<Rig>, String> {
        if let Some(r) = self.0.get(data) {
            return Ok(r.clone());
        }
        let r = Arc::new(Rig::decode(data)?);
        if self.0.len() >= 8 {
            self.0.clear()
        }
        self.0.insert(data.to_vec(), r.clone());
        Ok(r)
    }
}
#[derive(Clone, Copy, Debug, serde::Serialize, Deserialize)]
pub struct State {
    pub clip: usize,
    pub start: f64,
    pub sequence: u64,
}
#[derive(Clone, Copy)]
struct Local {
    r: Quat,
    t: Vec3,
    s: Vec3,
}
const REST: Local = Local {
    r: Quat::IDENTITY,
    t: Vec3::ZERO,
    s: Vec3::ONE,
};
impl Local {
    fn blend(self, b: Self, w: f32) -> Self {
        Self {
            r: self.r.slerp(b.r, w),
            t: self.t.lerp(b.t, w),
            s: self.s.lerp(b.s, w),
        }
    }
}
#[derive(Clone, Copy)]
pub enum Motion {
    Walk,
    Swim,
    Fly,
}
#[derive(Default)]
pub struct Controls<'a> {
    pub head: Option<(usize, f32, f32)>,
    pub limbs: &'a [(usize, Motion, f32)],
    pub layers: &'a [(State, f32)],
}
pub struct Player {
    rig: Arc<Rig>,
    state: State,
    previous: Option<(State, f64)>,
    last: f64,
    local: Vec<Local>,
    world: Vec<Mat4>,
    scratch: Vec<Local>,
}
fn apply(rig: &Rig, state: State, now: f64, out: &mut [Local], weight: f32) {
    let c = &rig.doc.clips[state.clip];
    let elapsed = (now - state.start).max(0.);
    let time = if c.looping {
        elapsed.rem_euclid(c.seconds as f64) as f32
    } else {
        elapsed as f32
    };
    let sine = c.interpolation.as_deref() == Some("sine_out");
    for t in &c.tracks {
        let old = out[t.index];
        let vec = |k: &[Key], d| sample(k, time, sine, d, |v| v, Vec3::lerp);
        let value = Local {
            r: sample(&t.rotation, time, sine, old.r, quat, Quat::slerp),
            t: vec(t.translation.as_deref().unwrap_or_default(), old.t),
            s: vec(t.scale.as_deref().unwrap_or_default(), old.s),
        };
        out[t.index] = if weight == 1. {
            value
        } else {
            old.blend(value, weight)
        };
    }
}
impl Player {
    pub fn new(rig: Arc<Rig>, state: State) -> Option<Self> {
        if state.clip >= rig.doc.clips.len() || !state.start.is_finite() {
            return None;
        }
        let n = rig.doc.bones.len();
        Some(Self {
            rig,
            state,
            previous: None,
            last: -1.,
            local: vec![REST; n],
            scratch: vec![REST; n],
            world: vec![Mat4::IDENTITY; n],
        })
    }
    pub fn snapshot(&self) -> State {
        self.state
    }
    pub fn transition(&mut self, next: State, fade: f64) -> bool {
        if next.sequence <= self.state.sequence
            || next.clip >= self.rig.doc.clips.len()
            || !next.start.is_finite()
            || !fade.is_finite()
            || fade < 0.
        {
            return false;
        }
        self.previous = Some((self.state, fade));
        self.state = next;
        self.last = -1.;
        true
    }
    /// Emit the latest 32 cycles at most after a long suspension.
    pub fn advance(&mut self, now: f64, mut emit: impl FnMut(&str)) {
        let end = now - self.state.start;
        if !end.is_finite() || end < 0. || end <= self.last {
            return;
        }
        let c = &self.rig.doc.clips[self.state.clip];
        let d = c.seconds as f64;
        let cycle = |t: f64| if c.looping { (t / d) as u64 } else { 0 };
        let last = cycle(end);
        if !c.events.is_empty() {
            for i in cycle(self.last).max(last.saturating_sub(31))..=last {
                for (t, name) in &c.events {
                    let at = i as f64 * d + *t as f64;
                    if at > self.last && at <= end {
                        emit(name)
                    }
                }
            }
        }
        self.last = end
    }
    pub fn pose(
        &mut self,
        now: f64,
        distance: f32,
        limit: f32,
        controls: &Controls,
    ) -> Option<&[Mat4]> {
        if !now.is_finite() || !(0.0..=limit).contains(&distance) {
            return None;
        }
        self.local.fill(REST);
        apply(&self.rig, self.state, now, &mut self.local, 1.);
        if let Some((old, d)) = self.previous {
            let dt = now - self.state.start;
            if dt < d {
                self.scratch.fill(REST);
                apply(&self.rig, old, now, &mut self.scratch, 1.);
                for (p, o) in self.local.iter_mut().zip(&self.scratch) {
                    *p = o.blend(*p, if d == 0. { 0. } else { (dt / d).max(0.) as f32 })
                }
            } else {
                self.previous = None
            }
        }
        for &(state, w) in controls.layers {
            if state.clip >= self.rig.doc.clips.len()
                || !state.start.is_finite()
                || !(0.0..=1.).contains(&w)
            {
                return None;
            }
            apply(&self.rig, state, now, &mut self.local, w)
        }
        if let Some((i, y, x)) = controls.head {
            self.local.get_mut(i)?.r *= Quat::from_rotation_y(y) * Quat::from_rotation_x(x)
        }
        for &(i, m, a) in controls.limbs {
            let axis = match m {
                Motion::Walk => Vec3::X,
                Motion::Swim => Vec3::Y,
                Motion::Fly => Vec3::Z,
            };
            self.local.get_mut(i)?.r *= Quat::from_axis_angle(axis, a * (now * 6.).sin() as f32)
        }
        for &(i, parent) in &self.rig.order {
            let b = &self.rig.doc.bones[i];
            let l = self.local[i];
            let p = Vec3::from(b.pivot);
            self.world[i] = parent.map_or(Mat4::IDENTITY, |j| self.world[j])
                * Mat4::from_scale_rotation_translation(l.s, self.rig.bind[i] * l.r, p + l.t)
                * Mat4::from_translation(-p);
        }
        Some(&self.world)
    }
}
