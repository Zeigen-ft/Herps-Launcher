"""Private data conversion of the reviewed 3.33 archive. No Java execution."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
from zipfile import ZipFile
from tempfile import TemporaryDirectory

from build_content import write
import encounters
import gameplay

SHA256 = '371956d0c2e3b56729ee93b955e936875d210e372fe734cdb74326d89ef79875'
HEIGHTS = {'Burning_Arena':22, 'RuinedCitadel':9, 'Sunken_City':-18, 'Cursed_Pyramid':-42}
TRIPLE = struct.Struct('>iii')
POS = b'\x09\x00\x03pos\x03\x00\x00\x00\x03'


def translate(src, offset):
    # The hash-pinned multipart templates have empty entity lists and one
    # integer pos per block. Reject unfamiliar layouts before rewriting.
    buf = bytearray(gzip.decompress(src.read_bytes()))
    if (buf[:15] != b'\x0a\0\0\x09\0\x04size\x03\0\0\0\x03' or
            buf[27:53] != b'\x09\0\x08entities\0\0\0\0\0\x09\0\x06blocks\x0a'):
        raise ValueError(src)
    size = TRIPLE.unpack_from(buf,15)
    dx,dy,dz = offset
    TRIPLE.pack_into(buf,15,size[0]+dx,size[1]+dy,size[2]+dz)
    count = 0
    for marker in re.finditer(POS,buf):
        x,y,z = TRIPLE.unpack_from(buf,marker.end())
        if not (0<=x<size[0] and 0<=y<size[1] and 0<=z<size[2]):
            raise ValueError((src,x,y,z))
        TRIPLE.pack_into(buf,marker.end(),x+dx,y+dy,z+dz)
        count += 1
    if count != struct.unpack_from('>i',buf,53)[0]:
        raise ValueError((src,count))
    return gzip.compress(buf,compresslevel=4,mtime=0)


def structures(src,root):
    wg = root/'worldgen'
    shutil.copytree(src/'worldgen',wg)
    for p in (wg/'structure_set').glob('*.json'):
        doc = json.loads(p.read_bytes())
        place = doc['placement']
        place.update(type='minecraft:random_spread',salt=place['salt'] & 0x7fffffff)
        place.pop('super_exclusion_zone',None)
        write(p,doc)
    for p in (wg/'structure').glob('*.json'):
        doc = json.loads(p.read_bytes())
        doc.update(type='minecraft:jigsaw',spawn_overrides={})
        doc.setdefault('use_expansion_hack',False)
        write(p,doc)
    for p in (wg/'template_pool').rglob('*.json'):
        doc = json.loads(p.read_bytes())
        for entry in doc['elements']:
            part = entry['element']
            if 'location' in part:
                part['processors'] = {'processors':[]}
                name = part['location'].split(':')[1]+'.nbt'
                write(root/'structure'/name,(src/'structure'/name).read_bytes())
        write(p,doc)
    # A rigid list places every piece at a common origin. Bake the relative
    # offsets into each NBT, preserving the spacing through rotation.
    layouts = json.loads(Path(__file__).with_name('cataclysm').joinpath('layouts.json').read_bytes())
    for group,parts in layouts.items():
        name = 'ruined_citadel' if group=='RuinedCitadel' else group.lower()
        lower = list(map(min,zip(*parts.values())))
        elements = []
        for part,coords in parts.items():
            file = Path('structure')/(part+'.nbt')
            write(root/file,translate(src/file,[v-m for v,m in zip(coords,lower)]))
            elements.append(dict(element_type='minecraft:single_pool_element',
                                 projection='rigid',processors={'processors':[]},location='cataclysm:'+part))
        pool = name+'/start_pool'
        element = dict(element_type='minecraft:list_pool_element',projection='rigid',elements=elements)
        write(wg/'template_pool'/(pool+'.json'),dict(fallback='minecraft:empty',
                                                   elements=[dict(weight=1,element=element)]))
        p = wg/'structure'/(name+'.json')
        doc = json.loads(p.read_bytes())
        doc.update(start_pool='cataclysm:'+pool,size=0,max_distance_from_center=160,
                   start_height={'absolute':HEIGHTS[group]})
        write(p,doc)


def convert(carry,folder, *, native_coral=False):
    shutil.copy2(carry/'horizon-mod.toml',folder)
    assets = folder/'assets/cataclysm'
    root = folder/'data/cataclysm'
    src = carry/'data/cataclysm'
    for kind in ('blockstates','items','lang','models','textures'):
        shutil.copytree(carry/'assets/cataclysm'/kind,assets/kind,
                        ignore=shutil.ignore_patterns('*_spawn_egg.*'))
    for kind in ('horizon','tags/worldgen/biome','tags/block','tags/item','loot_table/blocks','loot_table/chests','loot_table/archaeology'):
        shutil.copytree(src/kind,root/kind,ignore=shutil.ignore_patterns('*_spawn_egg.json'))
    for kind in ('item','block'):
        shutil.copytree(carry/'data/minecraft/tags'/kind,folder/'data/minecraft/tags'/kind)
    write(root/'tags/worldgen/biome/has_structure/ancient_factory_biomes.json',
          dict(values=['minecraft:dripstone_caves','minecraft:lush_caves','minecraft:deep_dark']))
    for p in (assets/'models/item').glob('*.json'):
        if 'builtin/entity' not in p.read_text():
            continue
        name = p.stem.replace('assault','assualt').replace('wrath_of_the_desert','wrath_of_desert')
        if (assets/'textures/item'/(name+'.png')).exists():
            texture = 'cataclysm:item/'+name
        elif (assets/'models/block'/p.name).exists():
            write(p,dict(parent='cataclysm:block/'+p.stem))
            continue
        elif name.endswith(('_head','_skull')):
            write(p,dict(parent='minecraft:block/soul_sand'))
            continue
        else:
            texture = json.loads(p.read_bytes()).get('textures',{}).get('particle')
            if not texture:
                continue
        write(p,dict(parent='minecraft:item/generated',textures={'layer0':texture}))
    for name,texture in [('cataclysm_skull','minecraft:block/soul_sand'),
                         ('door_of_seal','cataclysm:block/dungeon_block')]:
        write(assets/'models/block'/(name+'.json'),
              dict(parent='minecraft:block/cube_all',textures={'all':texture}))
    pillar = 'chiseled_azure_seastone_pillar.json'
    p = assets/'blockstates'/pillar
    p.write_text(p.read_text().replace('top=','powered='))
    write(root/'horizon/block'/pillar,dict(template='minecraft:observer'))
    write(root/'horizon/block/pointed_icicle.json',dict(template='minecraft:pointed_dripstone'))
    items = []
    for p in (root/'horizon').glob('*/*.json'):
        if not (assets/'items'/p.name).exists():
            if p.parent.name!='block':
                raise ValueError(p)
            write(p,dict(json.loads(p.read_bytes()),item=False))
            continue
        items.append('cataclysm:'+p.stem)
        if p.parent.name=='item':
            suffix = p.stem.split('_')[-1]
            if suffix in 'helmet chestplate leggings boots pickaxe sword shovel hoe axe'.split():
                metal = 'iron' if p.stem.startswith('black_steel') else 'netherite'
                write(p,dict(template='minecraft:'+metal+'_'+suffix))
            elif suffix in ('shield','targe'):
                write(p,dict(template='minecraft:shield'))
            elif p.stem.endswith('_smithing_template'):
                write(p,dict(template='minecraft:netherite_upgrade_smithing_template'))
    write(root/'horizon/creative_tab/main.json',dict(title='Cataclysm',icon='cataclysm:ignitium_ingot',
                                                     items=sorted(items)))
    for p in (src/'recipe').rglob('*.json'):
        recipe = json.loads(p.read_bytes())
        if recipe['type'].startswith('minecraft:'):
            write(root/p.relative_to(src),recipe)
    gameplay.cataclysm(root,src)
    structures(src,root)
    for path in (root/'structure').rglob('*.nbt'):
        write(path,encounters.cataclysm(path.read_bytes(), native_coral=native_coral))
    encounters.practice(root, native_coral=native_coral)
    if native_coral:
        from build_coral_preview import add_loot, FRAGMENT
        if not (root / f"horizon/item/{FRAGMENT}.json").is_file():
            raise ValueError("Missing crystallized coral fragment item")
        add_loot(root)
        write(root / "horizon/mob_effect/blazing_brand.json",
              {"category": "harmful", "color": 14423100})
        write(root / "horizon/mob_effect/ghost_form.json",
              {"category": "beneficial", "color": 3789490})
        write(root / "horizon/mob_effect/stun.json",
              {"category": "harmful", "color": 16747520})
        write(root / "horizon/mob_effect/ghost_sickness.json",
              {"category": "harmful", "color": 9722673})


def complete_recipes(source, root):
    # The first conversion pass omits recipes for the manually restored pillar.
    prefix = "data/cataclysm/recipe/"
    pillar = "chiseled_azure_seastone_pillar"
    with ZipFile(source) as jar:
        names = {n[len(prefix):] for n in jar.namelist() if n.startswith(prefix) and n.endswith(".json")}
        for name in (pillar + ".json", f"stonecutting/{pillar}_from_stonecutting.json"):
            recipe = json.loads(jar.read(prefix + name))
            if "key" in recipe:
                recipe["key"] = {k: v["item"] for k, v in recipe["key"].items()}
            else:
                recipe["ingredient"] = [v["item"] for v in recipe["ingredient"]]
            write(root / "recipe" / name, recipe)
        for name in sorted(names):
            target = json.loads((root / "recipe" / name).read_bytes())
            if target.get("result") != json.loads(jar.read(prefix + name)).get("result"):
                raise ValueError(f"Recipe output changed during conversion for {name}")
        print(f"Verified all {len(names)} recipe outputs against the pinned archive")


def boss_loot(source, root):
    # Guardian has its own delayed payout on the final death frame.
    with ZipFile(source) as jar:
        for key in sorted(encounters.BOSSES - {"ender_guardian"}):
            path = f"loot_table/entities/{key}.json"
            table = json.loads(jar.read("data/cataclysm/" + path))
            for pool in table["pools"]:
                pool.pop("name", None)
                conditions = pool.pop("conditions", [])
                if len(conditions) > 1:
                    raise ValueError("Unexpected compound loot condition")
                for condition in conditions:
                    if (condition["condition"] != "minecraft:random_chance_with_enchanted_bonus"
                            or condition["unenchanted_chance"] != condition["enchanted_chance"]):
                        raise ValueError("Unexpected boss reward condition")
                    chance = condition["unenchanted_chance"]
                    pool["condition"] = dict(type="minecraft:random_chance", chance=chance)
                for item in pool["entries"]:
                    if "functions" in item:
                        item["modifier"] = item.pop("functions")
                        for modifier in item["modifier"]:
                            modifier["type"] = modifier.pop("function")
                    name = item["name"].removeprefix("cataclysm:")
                    if not any((root / "horizon" / kind / f"{name}.json").is_file()
                               for kind in ("item", "block")):
                        raise ValueError("Unregistered reward " + name)
            table.update(type="minecraft:entity", random_sequence=f"cataclysm:entities/{key}")
            write(root / path, table)


def main():
    parser = argparse.ArgumentParser()
    for arg in ('jar','tool','backend','output'):
        parser.add_argument('--'+arg,type=Path,required=True)
    parser.add_argument("--native-coral", action="store_true", help="Requires matching staged native engine")
    args = parser.parse_args()
    # The backend writes the input basename into the package manifest. Match
    # Round 11 on every host and read the same verified bytes throughout.
    with TemporaryDirectory(prefix="herps-cat-") as temporary:
        jar = Path(temporary) / "cat.jar"
        shutil.copyfile(args.jar, jar)
        if hashlib.sha256(jar.read_bytes()).hexdigest() != SHA256:
            raise ValueError('Expected the reviewed Cataclysm 1.21.1-3.33 JAR')
        args.output.mkdir(parents=True)
        folder = args.output/'cataclysm'
        folder.mkdir()
        subprocess.run([args.backend, 'check', jar, args.output/'review'], check=True)
        convert(args.output/'review/carry', folder, native_coral=args.native_coral)
        from repair_models import repair
        print("Model audit", repair(jar, folder))
        complete_recipes(jar, folder / "data/cataclysm")
        if args.native_coral:
            boss_loot(jar, folder / "data/cataclysm")
    tool = args.tool.resolve()
    subprocess.run([tool,'build'],cwd=folder,check=True)
    package = folder/'target/horizon-mod/cataclysm.hmod'
    subprocess.run([tool,'check',package],check=True)
    shutil.copy2(package,args.output)


if __name__=='__main__':
    main()
