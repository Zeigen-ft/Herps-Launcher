// The pinned AdventureZ forest entry, applied to prepared biomes in deer builds.
use horizon_world::worldgen::tags::TagDefinitions;

fn apply_deer_spawns(root: &Path, biomes: &mut [BiomeInfo]) -> Result<()> {
    if !root.join("horizon-content-blocks").is_file()
        || !root
            .join("data/adventurez/loot_table/entities/deer.json")
            .is_file()
    {
        return Ok(());
    }
    let mut definitions = TagDefinitions::default();
    let directory = root.join("data/minecraft/tags/worldgen/biome");
    let mut pending = vec![directory.clone()];
    let mut files = Vec::new();
    while let Some(folder) = pending.pop() {
        match fs::read_dir(folder) {
            Ok(entries) => {
                for entry in entries {
                    let entry = entry?;
                    if entry.file_type()?.is_dir() {
                        pending.push(entry.path());
                    } else if entry.path().extension().is_some_and(|ext| ext == "json") {
                        files.push(entry.path());
                    }
                }
            }
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(()),
            Err(error) => return Err(error.into()),
        }
    }
    files.sort();
    for path in files {
        let relative = path.strip_prefix(&directory)?.with_extension("");
        let name = relative.to_string_lossy().replace('\\', "/");
        definitions.apply_json(
            &format!("minecraft:{name}"),
            "prepared biomes",
            &fs::read_to_string(path)?,
        )?;
    }
    let known: std::collections::HashSet<_> =
        biomes.iter().map(|biome| biome.name.as_str()).collect();
    let mut tags = definitions.build(|name, _| known.contains(name).then(|| name.to_owned()))?;
    if let Some(forest) = tags.tags.remove("minecraft:is_forest") {
        for biome in biomes
            .iter_mut()
            .filter(|biome| forest.contains(&biome.name))
        {
            let entries = biome.spawns.entry("creature".to_owned()).or_default();
            if entries
                .iter()
                .all(|entry| entry.entity != "adventurez:deer")
            {
                entries.push(SpawnEntry {
                    entity: "adventurez:deer".to_owned(),
                    weight: 6,
                    min: 2,
                    max: 3,
                    constant: false,
                });
            }
        }
    }
    Ok(())
}
