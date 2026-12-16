"""Apply only to the disposable pinned Round 21 source tree."""
from pathlib import Path
import shutil

def install(tree, replace):
    client=tree/'crates/horizon-client/src'
    renderer=tree/'crates/horizon-client-render/src'
    shutil.copyfile(Path(__file__).with_name('wearables.rs'),renderer/'wearables.rs')
    replace(renderer/'lib.rs','pub mod hud;', 'pub mod hud;\npub mod wearables;')
    replace(renderer/'hud.rs','        // The minimap extra\'s image (game/extras.rs).', '''        if let Some(data) = crate::wearables::get() {
            images.extend(data.images.iter().cloned());
        }
        // The minimap extra's image (game/extras.rs).''')
    replace(client/'mobs.rs','    fn parse(name: &str, v: &Value) -> Self {','''    pub fn wearables() -> HashMap<String, (String, Part)> {
        let mut result = HashMap::new();
        if let Some(data) = horizon_client_render::wearables::get() {
            for (id, doc) in data.items.as_object().unwrap() {
                let sprite = format!("herps/worn/{}", doc["texture"].as_str().unwrap());
                result.insert(id.clone(), (sprite, Part::parse(id, doc)));
            }
        }
        result
    }
    fn parse(name: &str, v: &Value) -> Self {''')
    stands=client/'game/armor_stands.rs'
    replace(stands,'pub(super) struct ArmorStandAssets {','''pub(super) struct ArmorStandAssets {
    wearables: HashMap<String, (String, Part)>,''')
    replace(stands,'            main: load("minecraft:armor_stand#main"),','''            wearables: Part::wearables(),
            main: load("minecraft:armor_stand#main"),''')
    replace(stands,'            for (i, (texture, undyed)) in layers.iter().enumerate() {\n                let Some(r) = self.gui.atlas.sprites.get(texture.as_str()) else {','''            if let Some((key, custom)) = assets.wearables.get(item)
                && let Some(r) = self.gui.atlas.sprites.get(key.as_str())
            {
                out.push((custom, [r.u0, r.v0, r.u1, r.v1], 0xFFFF_FFFF, overlay));
            } else {
            for (i, (texture, undyed)) in layers.iter().enumerate() {
                let Some(r) = self.gui.atlas.sprites.get(texture.as_str()) else {''')
    replace(stands,'            if let Some(r) = stack\n                .and_then(|s| assets.trim_texture','''            }
            if let Some(r) = stack
                .and_then(|s| assets.trim_texture''')
    replace(stands,'            for (i, (texture, undyed)) in layers.iter().enumerate() {\n                let Some(uv) = uv_of(texture) else {','''            if let Some((key, custom)) = assets.wearables.get(stack.item.as_ref())
                && let Some(uv) = uv_of(key)
            {
                horizon_client::mobs::render::draw(custom, base, &layer_poses, uv,
                    0xFFFF_FFFF, packed, overlay, out);
            } else {
            for (i, (texture, undyed)) in layers.iter().enumerate() {
                let Some(uv) = uv_of(texture) else {''')
    replace(stands,'            // EquipmentLayerRenderer: the trim layer over the armour.', '''            }
            // EquipmentLayerRenderer: the trim layer over the armour.''')
    replace(client/'mobs/anim.rs','    pub fn pose(&self, part: &Part) -> [f32; 9] {','''    pub(super) fn armor_wings(&mut self, angles: [f32; 3]) {
        for (key, x, sign) in [("cm_left_wing",6.,1.), ("cm_right_wing",-5.,-1.)] {
            self.map.insert(key.to_owned(), [x,0.,1.5,angles[0],sign*angles[1],sign*angles[2],1.,1.,1.]);
        }
    }
    pub fn pose(&self, part: &Part) -> [f32; 9] {''')
    replace(client/'mobs/render.rs','    let draw_body = |out: &mut Vec<Vertex>| {','''    if extra.iter().any(|(part, ..)| part.name == "cataclysm:ignitium_elytra_chestplate") {
        poses.armor_wings(m.extra.elytra.angles(alpha));
    }
    let draw_body = |out: &mut Vec<Vertex>| {''')
    with (client/'mobs.rs').open('ab') as dst:
        dst.write(b'\n'+Path(__file__).with_name('mesh_tests.rs').read_bytes())
