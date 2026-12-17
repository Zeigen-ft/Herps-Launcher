"""Local-only data ports for the two reviewed builds. Never executes JAR code."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile

import nbtlib
import encounters
import gameplay

ADVENTURE = 'f88e8f763b989a5bda9e37d247a3f308b63f9b670ed03c22a15aeee4c03cfd03'
STALWART = 'c0b967220e751629da248151a30d8d21f9cf3afc6c92da0aa8bd838a05f8fd7a'


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(obj if isinstance(obj,bytes) else json.dumps(obj,indent=2).encode())


def tab(root, name, icon):
    items = sorted(root.name+':'+p.stem for kind in ('block','item')
                   for p in (root/'horizon'/kind).glob('*.json'))
    write(root/'horizon/creative_tab/main.json',dict(title=name,icon=root.name+':'+icon,items=items))


def adventure(jar, out, backend):
    subprocess.run([backend,'check',jar,out/'review'],check=True)
    carry=out/'review/carry'
    folder=out/'adventurez'
    root=folder/'data/adventurez'
    # No inert spawn eggs or unsupported potion recipes. Keep only resource paths
    # used by the item and block subset.
    for kind in ('items','models','textures','blockstates','lang'):
        path=Path('assets/adventurez')/kind
        shutil.copytree(carry/path,folder/path)
    for kind in ('horizon','recipe','loot_table/blocks'):
        shutil.copytree(carry/'data/adventurez'/kind,root/kind,ignore=shutil.ignore_patterns('brewing','spawn_*.json','template_spawn_egg.json'))
    (folder/'horizon-mod.toml').write_text((carry/'horizon-mod.toml').read_text().replace('name = "AdventureZ"','name = "AdventureZ • items and recipes (partial)"'))
    for p in (root/'horizon/item').glob('*.json'):
        name=p.stem
        if name.startswith('gilded_netherite_') and not name.endswith('fragment'):
            template=name.removeprefix('gilded_')
        elif name.endswith('_meat') or name.endswith('venison'):
            template='cooked_beef' if name.startswith('cooked_') else 'beef'
        else:
            template={'ivory_arrow':'arrow','handbook':'book','dragon_saddle':'saddle','gilded_upgrade_smithing_template':'netherite_upgrade_smithing_template'}.get(name)
        if template:
            write(p,dict(template='minecraft:'+template))
    write(folder/'assets/adventurez/items/blackstone_golem_arm.json',
          dict(model=dict(type='minecraft:model',model='adventurez:item/blackstone_golem_arm')))
    gameplay.adventure(root,folder/'assets/adventurez')
    encounters.adventure(root)
    tab(root,'AdventureZ','blackstone_golem_heart')
    encounters.practice(root)
    return folder


def ingredient(value):
    if isinstance(value,list):
        return [ingredient(i) for i in value]
    if isinstance(value,str):
        return value
    return value['item'] if 'item' in value else '#'+value['tag']


def recipe(r):
    if 'key' in r:
        r['key']={k:ingredient(v) for k,v in r['key'].items()}
    for k in ('ingredient','ingredients','base','template','addition'):
        if k in r:
            if k=='template' and not r[k]:
                # The station requires three stacks even for legacy two-input recipes.
                r[k]='minecraft:netherite_upgrade_smithing_template'
            else:
                r[k]=ingredient(r[k])
    result=r['result']
    if isinstance(result,str):
        r['result']={'id':result,'count':r.pop('count',1)}
    else:
        result['id']=result.pop('item')
    return r


def structure(root,z,name,index):
    nbt=nbtlib.File.parse(io.BytesIO(gzip.decompress(z.read('data/stalwart_dungeons/structures/'+name+'.nbt'))))
    encounters.stalwart(nbt)
    buf=io.BytesIO()
    nbt.write(buf)
    write(root/'structure'/f'{name}.nbt',gzip.compress(buf.getvalue(),mtime=0))
    key='stalwart_dungeons:'+name
    nether=index<2
    biomes=['nether_wastes','soul_sand_valley','crimson_forest','warped_forest','basalt_deltas'] if nether else ['end_highlands','end_midlands']
    wg=root/'worldgen'
    write(root/'tags/worldgen/biome'/f'{name}.json',dict(values=['minecraft:'+b for b in biomes]))
    config=dict(type='minecraft:jigsaw',biomes='#'+key,step='surface_structures',spawn_overrides={},
                start_pool=key,size=1,start_height={'absolute':56 if nether else -2},
                max_distance_from_center=80,use_expansion_hack=False,terrain_adaptation='none')
    if not nether:
        config['project_start_to_heightmap']='WORLD_SURFACE_WG'
    write(wg/'structure'/f'{name}.json',config)
    write(wg/'template_pool'/f'{name}.json',dict(fallback='minecraft:empty',elements=[
        dict(weight=1,element=dict(element_type='minecraft:single_pool_element',location=key,
                                   projection='rigid',processors='minecraft:empty'))]))
    write(wg/'structure_set'/f'{name}.json',dict(structures=[dict(structure=key,weight=1)],
          placement=dict(type='minecraft:random_spread',spacing=38,separation=14,salt=3489021+index)))


def stalwart(jar,out):
    mod='stalwart_dungeons'
    folder=out/mod
    root=folder/'data'/mod
    assets=folder/'assets'/mod
    folder.mkdir()
    (folder/'horizon-mod.toml').write_text('''id = "stalwart_dungeons"
name = "Stalwart Dungeons • structures and crafting (partial)"
version = "1.2.8"
authors = ["Furti_Two", "Zezer_123"]
description = "Local adaptation. Original buildings with new placement rules, vanilla templates and no custom AI."
api = "0.2"
side = "both"
capabilities = ["registries"]
''', encoding='utf-8')
    with ZipFile(jar) as z:
        for file in z.namelist():
            if not re.fullmatch('[a-z0-9_./-]+',file) or '..' in file.split('/') or file.endswith('/'):
                continue
            if file.startswith('assets/stalwart_dungeons/') and file.endswith(('.png','.json','.mcmeta')):
                write(folder/file,z.read(file))
            if file.startswith('data/stalwart_dungeons/recipes/') and file.endswith('.json'):
                write(root/'recipe'/Path(file).name,recipe(json.loads(z.read(file))))
        for i,name in enumerate(['awful_dungeon','keeping_castle','shell_globe','sheltrerer_dungeons']):
            structure(root,z,name,i)
    blocks={p.stem for p in (assets/'blockstates').glob('*.json')}
    for name in blocks:
        template='stone_bricks'
        for suffix in ('slab','stairs','wall'):
            if name.endswith('_'+suffix):
                template='stone_brick_'+suffix
        if name in ('giddy_statue','pusher','spore_vaporizer','teleporter'):
            template='carved_pumpkin'
        if name.endswith('_ore'):
            template='iron_ore'
        write(root/'horizon/block'/f'{name}.json',dict(template='minecraft:'+template))
        drop={'tungsten_ore':'raw_tungsten','chorundum_ore':'chorundum'}.get(name,name)
        write(root/'loot_table/blocks'/f'{name}.json',dict(type='minecraft:block',pools=[
            dict(rolls=1,entries=[dict(type='minecraft:item',name=mod+':'+drop)])]))
    for p in (assets/'models/item').glob('*.json'):
        name=p.stem
        if name.endswith('_spawn_egg') or name in ('levitationprojectile','logo_stalwart_dungeons','stalwart_dungeons_end_icon'):
            continue
        if name not in blocks:
            suffix=name.split('_')[-1]
            template='stick'
            if suffix in ('boots','helmet','chestplate','leggings','axe','pickaxe','shovel','hoe','sword'):
                template=('netherite_' if name.startswith('warted_') else 'iron_')+suffix
            if suffix=='shield':
                template='shield'
            if suffix=='hammer':
                template='iron_pickaxe'
            write(root/'horizon/item'/p.name,dict(template='minecraft:'+template))
        write(assets/'items'/p.name,dict(model=dict(type='minecraft:model',model=mod+':item/'+name)))
    gameplay.stalwart(root,assets)
    tab(root,'Stalwart Dungeons','tungsten_ingot')
    encounters.practice(root)
    return folder


def main():
    parser=argparse.ArgumentParser()
    for option in ('adventure','stalwart','backend','tool','output'):
        parser.add_argument('--'+option,type=Path,required=True)
    args=parser.parse_args()
    for jar,expected in [(args.adventure,ADVENTURE),(args.stalwart,STALWART)]:
        if hashlib.sha256(jar.read_bytes()).hexdigest()!=expected:
            raise ValueError('Unexpected input build: '+jar.name)
    args.output.mkdir(parents=True,exist_ok=False)
    for folder in (adventure(args.adventure,args.output,args.backend),stalwart(args.stalwart,args.output)):
        from repair_models import repair
        print("Model audit", repair(args.adventure if folder.name == "adventurez" else args.stalwart, folder))
        tool=args.tool.resolve()
        subprocess.run([tool,'build'],cwd=folder,check=True)
        package=folder/'target/horizon-mod'/(folder.name+'.hmod')
        subprocess.run([tool,'check',package],check=True)
        shutil.copy2(package,args.output)


if __name__=='__main__':
    main()
