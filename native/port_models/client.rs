use horizon_client::mobs::Mob;
use horizon_client_render::herps_port_models;

pub(super) fn render(
    mob: &Mob,
    alpha: f32,
    camera: glam::DVec3,
    atlas: &horizon_client::hud::HudAtlas,
    light: u32,
    out: &mut Vec<Vertex>,
) -> bool {
    let deer = &*mob.kind.id == "adventurez:deer";
    let walker =
        &*mob.kind.id == "minecraft:pig" && mob.custom_name.as_deref() == Some("HerpsWalker");
    let giddy = mob.kind.id == "stalwart_dungeons:giddy_blaze";
    let reinforced = mob.kind.id == "stalwart_dungeons:reinforced_blaze";
    let coral = mob.kind.id == "cataclysm:coral_golem";
    if !(deer || walker || giddy || reinforced || coral) || !mob.alive() {
        return false;
    }
    let model_id = if walker {
        "herps_test:walker"
    } else {
        &mob.kind.id
    };
    let entry = herps_port_models::preview(model_id).or_else(|| {
        if deer {
            herps_port_models::preview("herps_test:walker")
        } else {
            None
        }
    });
    let Some((model, sprite_name)) = entry else {
        return false;
    };
    let Some(sprite) = atlas.sprites.get(sprite_name) else {
        return false;
    };
    let pos = |p: horizon_core::geometry::Vec3| glam::DVec3::new(p.x, p.y, p.z);
    let offset = pos(mob.previous).lerp(pos(mob.position), f64::from(alpha)) - camera;
    let delta = (mob.body_yaw - mob.previous_body_yaw + 180.).rem_euclid(360.) - 180.;
    let yaw = mob.previous_body_yaw + alpha * delta;
    let mesh_yaw = if model.id() != "herps_test:walker" {
        180. - yaw
    } else {
        -yaw
    };
    let pose = glam::Mat4::from_translation(offset.as_vec3())
        * glam::Mat4::from_rotation_y(mesh_yaw.to_radians());
    let pose = if deer && mob.is_baby() && !model.has_baby_layer() {
        pose * glam::Mat4::from_scale(glam::Vec3::splat(0.5))
    } else {
        pose
    };
    let speed = mob.previous_limb_speed + alpha * (mob.limb_speed - mob.previous_limb_speed);
    let phase = (mob.limb_position - mob.limb_speed * (1. - alpha)).max(0.);
    let head_delta = (mob.head_yaw - mob.previous_head_yaw + 180.).rem_euclid(360.) - 180.;
    let head_yaw =
        (mob.previous_head_yaw + alpha * head_delta - yaw + 180.).rem_euclid(360.) - 180.;
    let state = herps_port_models::CreaturePose {
        speed,
        phase,
        age: (mob.age as f32 + alpha) / 20.,
        pitch: mob.previous_head_pitch + alpha * (mob.head_pitch - mob.previous_head_pitch),
        head_yaw,
        baby: mob.is_baby(),
    };
    thread_local! {
        static SCRATCH: std::cell::RefCell<Vec<PortVertex>> = const { std::cell::RefCell::new(Vec::new()) };
    }
    SCRATCH.with_borrow_mut(|vertices| {
        let result = if coral {
            let (clip, time) = mob.coral.pose();
            static QUATERNIONS: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
            if let Some(name) = clip
                && *QUATERNIONS.get_or_init(|| std::env::var("HERPS_SKELETAL").as_deref() == Ok("1"))
            {
                model.draw_skeletal(name, time + alpha / 20., pose, vertices)
            } else {
                model.draw(clip, time + alpha / 20., pose, vertices)
            }
        } else {
            model.draw_creature(state, pose, vertices)
        };
        if result.is_err() {
            return false;
        }
        append_entity(out, vertices, sprite, light);
        true
    })
}
