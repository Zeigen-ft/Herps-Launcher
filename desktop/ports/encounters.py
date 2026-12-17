"""Structure entity compatibility for the four pinned input archives."""
from pathlib import Path
import json
from gameplay import save
import gzip
import io
import re
import nbtlib as n

# Only use existing entity types. Spawning is controlled by world generation,
# with no polling, commands, ticking scripts, or edits to existing chunks.
MOBS = {
    'incomplete_wither':'wither_skeleton','giddy_blaze':'blaze','reinforced_blaze':'blaze',
    'nether_keeper':'piglin_brute','propulk':'shulker','shulker_cannon':'shulker',
    'shelterer':'shulker','shelterer_without_armor':'endermite','nether_wart_cocoon':'magma_cube',
    'koboleton':'skeleton','deepling':'drowned','deepling_angler':'drowned',
    'deepling_brute':'drowned','deepling_priest':'guardian','draugr':'stray',
    'sentry':'shulker','golem':'enderman','kobolediator':'husk','wadjet':'husk',
    'aptrgangr':'vindicator','mimic':'silverfish','revenant':'blaze',
    'elite_draugr':'stray','remnant':'ravager','royal_draugr':'vindicator',
    'drowned_host':'drowned','hippocamtus':'guardian','cindaria':'squid',
    'the_prowler':'ravager','netherite_monstrosity':'ravager','amethyst_crab':'spider',
    'clawdian':'guardian','urchinkin':'pufferfish','scylla':'elder_guardian',
    'netherite_ministrosity':'magma_cube','the_harbinger':'blaze','the_watcher':'blaze',
}



# Java spawn predicates cannot run inside the content API. Use one-time
# encounters on new terrain. Tags and minimum group sizes follow SpawnInit.
ADVENTURE = {
    'orc': ('vindicator','#minecraft:has_structure/village_plains',2),
    'mammoth': ('polar_bear','#minecraft:has_structure/igloo',2),
    'deer': ('cow','#minecraft:is_forest',2),
    'skunk': ('fox','#minecraft:is_forest',1),
    'iguana': ('rabbit','#minecraft:is_badlands',1),
    'desert_rhino': ('ravager','#minecraft:has_structure/desert_pyramid',1),
    'shaman': ('witch','#minecraft:has_structure/swamp_hut',1),
    'enderwarthog': ('zoglin','minecraft:end_highlands',1),
    'ender_whale': ('phantom','minecraft:end_midlands',1),
    'crystal_beetle': ('endermite','minecraft:end_highlands',2),
    'terracotta_golem': ('husk','#minecraft:is_badlands',1),
    'brown_fungus': ('mooshroom','minecraft:mushroom_fields',2),
    'red_fungus': ('mooshroom','minecraft:mushroom_fields',2),
}
ALTARS = {'altar_of_fire':'ignis','altar_of_void':'ender_guardian',
          'altar_of_abyss':'the_leviathan','cursed_tombstone':'maledictus'}
MOBS.update({k:v[0] for k,v in ADVENTURE.items()})
MOBS.update(ignis='wither_skeleton',ender_guardian='ravager',the_leviathan='elder_guardian',
            maledictus='wither_skeleton')
STATS = json.loads(Path(__file__).with_name('attributes.json').read_bytes())
ALIASES = {'remnant':'ancient_remnant','golem':'ender_golem','revenant':'ignited_revenant'}
# Equipment drops expose materials without changing the global vanilla loot tables.
# Chance and quantity are approximations, not Java loot condition evaluation.
EXTRA_ADVENTURE = {
    'amethyst_golem':'iron_golem','blackstone_golem':'ravager','blaze_guardian':'blaze',
    'dragon':'phantom','dubious_pumpkin':'husk','mini_blackstone_golem':'magma_cube',
    'necromancer':'evoker','nightmare':'skeleton_horse','piglin_beast':'piglin_brute',
    'skeleton_vanguard':'skeleton','soul_reaper':'wither_skeleton','summoner':'evoker',
    'the_eye':'phantom','void_fragment':'endermite','void_shade':'enderman',
    'void_shadow':'enderman','wither_puppet':'wither_skeleton',
}
STALWART = {'awful_ghast','nether_keeper','shelterer','shelterer_without_armor','shulker_cannon',
            'giddy_blaze','reinforced_blaze','incomplete_wither','propulk'}
MOBS.update(EXTRA_ADVENTURE)
MOBS.update(awful_ghast='ghast',ancient_remnant='ravager',ender_golem='enderman',
            ignited_revenant='blaze',ignited_berserker='wither_skeleton',
            endermaptera='endermite',coral_golem='guardian',deepling_warlock='drowned',
            lionfish='pufferfish',symbiocto='squid',coralssus='elder_guardian',
            modern_remnant='husk',ignited_sword='blaze',the_baby_leviathan='guardian')


def namespace_for(key):
    if key in ADVENTURE or key in EXTRA_ADVENTURE:
        return 'adventurez'
    return 'stalwart_dungeons' if key in STALWART else 'cataclysm'


def practice(root, *, native_coral=False, only=None):
    # An entity-only template for /place template. No new structure sets.
    for name in STATS:
        if namespace_for(name)!=root.name or (only and name != only):
            continue
        template = n.File({'size':n.List[n.Int]([1,1,1]),'DataVersion':n.Int(3955),
            'palette':n.List[n.Compound]([n.Compound({'Name':n.String('minecraft:structure_void')})]),
            'blocks':n.List[n.Compound](),'entities':n.List[n.Compound]([placed(name,0,0,0, native_coral=native_coral)])})
        path = root/'structure/practice'/(name+'.nbt')
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(gzip.compress(dump(template),mtime=0))


REWARDS = {
    'blackstone_golem':'blackstone_golem_heart gilded_netherite_fragment',
    'piglin_beast':'piglin_flag','awful_ghast':'awful_gun awful_crystal',
    'nether_keeper':'ancient_fire','reinforced_blaze':'blaze_armor_scrap',
    'shelterer':'void_crystal','shelterer_without_armor':'void_crystal',
    'ignited_berserker':'dying_ember','lionfish':'lionfish','deepling_warlock':'athame',
    'coral_golem':'crystallized_coral_fragments','modern_remnant':'remnant_skull',
    'coralssus':'coral_chunk','symbiocto':'lacrima','the_baby_leviathan':'abyssal_egg',

    'deer':'raw_venison','iguana':'iguana_meat iguana_hide','skunk':'skunk_meat',
    'mammoth':'mammoth_meat mammoth_fur mammoth_tusk','orc':'orc_skin',
    'desert_rhino':'rhino_meat rhino_leather','ender_whale':'ender_whale_meat ender_whale_skin',
    'enderwarthog':'warthog_meat warthog_shell_piece',
    'ignis':'ignitium_ingot ignitium_ingot ignitium_ingot',
    'ender_guardian':'gauntlet_of_guard','the_leviathan':'tidal_claws abyssal_egg',
    'ancient_remnant':'sandstorm_in_a_bottle ancient_metal_block remnant_skull',
    'netherite_monstrosity':'infernal_forge lava_power_cell monstrous_horn',
    'maledictus':'cursium_ingot cursium_ingot cursium_ingot',
    'scylla':'essence_of_the_storm lacrima','the_harbinger':'witherite_block',
    'ender_golem':'void_core','ignited_revenant':'burning_ashes',
    'koboleton':'ancient_metal_nugget koboleton_bone','kobolediator':'ancient_metal_ingot kobolediator_skull',
    'draugr':'black_steel_nugget','elite_draugr':'black_steel_ingot','royal_draugr':'black_steel_ingot',
    'aptrgangr':'strange_key black_steel_ingot','wadjet':'ancient_metal_ingot',
    'amethyst_crab':'amethyst_crab_meat amethyst_crab_shell','deepling_priest':'athame',
    'clawdian':'chitin_claw lacrima','drowned_host':'lacrima','netherite_ministrosity':'netherite_effigy',
}


BOSSES = frozenset(("ender_guardian", "netherite_monstrosity", "ignis", "the_harbinger",
                    "the_leviathan", "ancient_remnant", "maledictus", "scylla"))


def mob(name, *, native_coral=False):
    if native_coral and name == "coral_golem":
        return n.Compound(id=n.String("cataclysm:coral_golem"), PersistenceRequired=n.Byte(1))
    key = ALIASES.get(name,name)
    if native_coral and key in BOSSES:
        entity = n.Compound(id=n.String("cataclysm:" + key), PersistenceRequired=n.Byte(1))
        return entity
    label = key.replace('_',' ').title()+' (stand-in)'
    entity = n.Compound({'id':n.String('minecraft:'+MOBS[name]),
                         'CustomName':n.String(label),'PersistenceRequired':n.Byte(1)})
    if key in STATS:
        entity['Health'] = n.Float(STATS[key]['max_health'])
        entity['attributes'] = n.List[n.Compound]([
            n.Compound({'id':n.String('minecraft:'+attr),'base':n.Double(value)})
            for attr,value in STATS[key].items()])
    if key in REWARDS:
        namespace = namespace_for(key)
        eq = n.Compound()
        for slot,item in zip(('feet','legs','chest'),REWARDS[key].split(),strict=False):
            eq[slot] = n.Compound({'id':n.String(namespace+':'+item),'count':n.Int(1)})
        entity['equipment'] = eq
        entity['drop_chances'] = n.Compound({slot:n.Float(1) for slot in eq})
    return entity


def placed(name,x,y,z, *, native_coral=False):
    return n.Compound({'pos':n.List[n.Double]([x+.5,y,z+.5]),
                       'blockPos':n.List[n.Int]([x,y,z]),'nbt':mob(name, native_coral=native_coral)})


def adventure(root):
    for index,(name,(_,biome,count)) in enumerate(ADVENTURE.items()):
        key = 'adventurez:'+name
        template = n.File({'size':n.List[n.Int]([5,5,5]),'DataVersion':n.Int(3955),
            'palette':n.List[n.Compound]([n.Compound({'Name':n.String('minecraft:structure_void')})]),
            'blocks':n.List[n.Compound]([n.Compound({'pos':n.List[n.Int]([0,0,0]),'state':n.Int(0)})]),
            'entities':n.List[n.Compound]([placed(name,1+i*2,1 if name!='ender_whale' else 4,2)
                                           for i in range(count)])})
        path = root/'structure'/(name+'.nbt')
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(gzip.compress(dump(template),mtime=0))
        wg = root/'worldgen'
        save(wg/'structure'/(name+'.json'),dict(type='minecraft:jigsaw',biomes=biome,
            step='surface_structures',spawn_overrides={},start_pool=key,size=0,
            start_height={'absolute':0},project_start_to_heightmap='WORLD_SURFACE_WG',
            max_distance_from_center=32,use_expansion_hack=False))
        element = dict(element_type='minecraft:single_pool_element',location=key,
                       projection='rigid',processors='minecraft:empty')
        save(wg/'template_pool'/(name+'.json'),dict(fallback='minecraft:empty',
                                                   elements=[dict(weight=1,element=element)]))
        save(wg/'structure_set'/(name+'.json'),dict(structures=[dict(structure=key,weight=1)],
            placement=dict(type='minecraft:random_spread',spacing=14,separation=6,salt=783491+index)))


def stalwart(doc):
    doc['entities'] = n.List[n.Compound](doc['entities'])
    for e in doc['entities']:
        e['nbt'] = mob(str(e['nbt']['id']).split(':')[1])
    for b in doc['blocks']:
        block = str(doc['palette'][b['state']]['Name'])
        if block.startswith('stalwart_dungeons:') and block.endswith('_altar'):
            x,y,z = map(int,b['pos'])
            doc['entities'].append(placed(block.split(':')[1][:-6],x,y+1,z))
        spawner = b.get('nbt',{})
        if spawner.get('id')!='minecraft:mob_spawner':
            continue
        for data in [spawner.get('SpawnData',{})]+[v['data'] for v in spawner.get('SpawnPotentials',[])]:
            name = str(data.get('entity',{}).get('id',''))
            if name.startswith('stalwart_dungeons:'):
                data['entity'] = mob(name.split(':')[1])
                # Repeating spawners must allow ordinary mob despawn.
                del data['entity']['PersistenceRequired']


def dump(tag):
    stream = io.BytesIO()
    tag.write(stream)
    return stream.getvalue()


def cataclysm(compressed, *, native_coral=False):
    # Only parse the entity list and the marker compounds. Some of these
    # templates have hundreds of thousands of ordinary blocks.
    raw = gzip.decompress(compressed)
    start = raw.index(b'\x09\x00\x08entities')+11
    stream = io.BytesIO(raw)
    stream.seek(start)
    old = n.List.parse(stream)
    end = stream.tell()
    entities = n.List[n.Compound]()
    for e in old:
        name = str(e['nbt'].get('id',''))
        if name.startswith('cataclysm:'):
            e['nbt'] = mob(name.split(':')[1], native_coral=native_coral)
        if name:
            entities.append(e)
    for match in re.finditer(rb'\x08\x00\x02id..cataclysm:(altar_of_fire|altar_of_void|altar_of_abyss|cursed_tombstone)',raw,re.S):
        stream.seek(raw.rindex(b'\x0a\x00\x03nbt',end,match.start()))
        block = n.Compound.parse(stream)
        x,y,z = map(int,block['pos'])
        entities.append(placed(ALTARS[match.group(1).decode()],x,y+1,z, native_coral=native_coral))
    archaeology = []
    for match in re.finditer(b'\x08\x00\x08metadata',raw):
        offset = raw.rindex(b'\x0a\x00\x03nbt',end,match.start())
        stream.seek(offset)
        block = n.Compound.parse(stream)
        marker = str(block['nbt']['metadata'])
        if marker in ('sus','necklace'):
            archaeology.append((offset,stream.tell(),block,marker))
        elif marker:
            x,y,z = map(int,block['pos'])
            entities.append(n.Compound({'pos':n.List[n.Double]([x+.5,y,z+.5]),
                                        'blockPos':block['pos'],'nbt':mob(marker, native_coral=native_coral)}))
    if archaeology:
        pos = raw.index(b'\x09\x00\x07palette')+10
        stream.seek(pos)
        palette = n.List.parse(stream)
        new_state = n.Int(len(palette))
        palette.append(n.Compound({'Name':n.String('minecraft:suspicious_sand')}))
        raw = raw[:pos]+dump(palette)+raw[stream.tell():]
        for a,b,block,kind in reversed(archaeology):
            table = 'cataclysm:archaeology/cursed_pyramid'+('_necklace' if kind=='necklace' else '')
            block['state'] = new_state
            block['nbt'] = n.Compound({'id':n.String('minecraft:brushable_block'),'LootTable':n.String(table)})
            raw = raw[:a]+dump(block)+raw[b:]
    if not old and not entities and not archaeology:
        return compressed
    return gzip.compress(raw[:start]+dump(entities)+raw[end:],compresslevel=4,mtime=0)
