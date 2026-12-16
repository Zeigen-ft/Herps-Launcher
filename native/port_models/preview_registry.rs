// Appended to the model module only in an opt-in preview build.
pub fn previews() -> &'static [(Model, String)] {
    static MODELS: std::sync::OnceLock<Vec<(Model, String)>> = std::sync::OnceLock::new();
    MODELS.get_or_init(|| {
        let Some(folder) = std::env::var_os("HERPS_MODEL_PREVIEW_DIR").filter(|p| !p.is_empty())
        else {
            return Vec::new();
        };
        let folder = std::path::PathBuf::from(folder);
        match load_previews(&folder) {
            Ok(models) => models,
            Err(error) => {
                eprintln!("Herps preview disabled: {error}");
                Vec::new()
            }
        }
    })
}

fn load_previews(root: &Path) -> Result<Vec<(Model, String)>> {
    let folders = if root.join("model.json").is_file() {
        vec![root.to_owned()]
    } else {
        let mut folders = Vec::new();
        // The atlas limits this opt-in directory to 16 immediate exports.
        for (index, entry) in std::fs::read_dir(root)?.enumerate() {
            check(index < 64, "Herps preview directory has too many entries")?;
            let entry = entry?;
            let folder = entry.path();
            if entry.file_type()?.is_dir() && folder.join("model.json").is_file() {
                folders.push(folder);
                check(folders.len() <= 16, "too many Herps preview exports")?;
            }
        }
        folders.sort();
        folders
    };
    let mut models = Vec::new();
    let mut ids = HashSet::new();
    for folder in folders {
        let model = Model::load(&folder)?;
        check(
            model.doc.texture_size.iter().all(|&axis| axis <= 512),
            "Herps preview texture exceeds 512 pixels per side",
        )?;
        let id = model.id().to_owned();
        check(ids.insert(id.clone()), "duplicate Herps preview entity ID")?;
        models.push((model, format!("herps_preview/{id}")));
    }
    Ok(models)
}

pub fn preview(entity_id: &str) -> Option<&'static (Model, String)> {
    previews().iter().find(|(model, _)| model.id() == entity_id)
}
