#[cfg(test)]
mod herps_wearable_tests {
    use super::{Part, anim::Poses, render};

    #[test]
    fn wing_angles_are_mirrored() {
        let mut poses = Poses::default();
        poses.armor_wings([0.1, 0.2, -0.7]);
        assert_eq!(&poses.get("cm_left_wing")[3..6], &[0.1, 0.2, -0.7]);
        assert_eq!(&poses.get("cm_right_wing")[3..6], &[0.1, -0.2, 0.7]);
    }

    #[test]
    #[ignore = "local conversion beside the test executable"]
    fn draw_private_armor() {
        let gear = Part::wearables();
        assert_eq!(gear.len(), 13);
        let data = horizon_client_render::wearables::get().unwrap();
        for (key, (tex, part)) in gear {
            assert!(data.images.iter().any(|(s, ..)| *s == tex));
            let draw = |pose: &Poses| {
                let mut out = vec![];
                render::draw(
                    &part,
                    glam::Mat4::IDENTITY,
                    pose,
                    [0., 0., 1., 1.],
                    0xffffffff,
                    240,
                    render::ARMOR_GLINT,
                    &mut out,
                );
                assert!(out.len() >= 48);
                for v in &out {
                    assert!(v.pos.iter().all(|n| n.is_finite()));
                    assert!(v.uv.iter().all(|n| (0.0..=1.0).contains(n)));
                    assert_eq!(v.layer, render::ARMOR_GLINT);
                }
                out.into_iter().map(|v| v.pos).collect::<Vec<_>>()
            };
            let mut pose = Poses::new(&part);
            let before = draw(&pose);
            if key.ends_with("elytra_chestplate") {
                pose.armor_wings([0.3, 0., -1.5]);
            } else {
                pose.get(&part.children[0].name)[3] += 0.6;
            }
            assert_ne!(draw(&pose), before, "{key}");
        }
    }
}
