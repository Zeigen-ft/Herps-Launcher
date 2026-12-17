"""Component adaptations based on the supplied versions' item registrations."""
import json
import shutil
from pathlib import Path

FOOD = {
    'adventurez': {
        'mammoth_meat': (3,.3), 'cooked_mammoth_meat': (8,.8),
        'rhino_meat': (3,.3), 'cooked_rhino_meat': (8,.8),
        'iguana_meat': (2,.3,('hunger',600,.3)), 'cooked_iguana_meat': (6,.6),
        'ender_whale_meat': (3,.3,('blindness',100,.5)),
        'cooked_ender_whale_meat': (8,.9,('slow_falling',600,1)),
        'raw_venison': (3,.3), 'cooked_venison': (6,.8),
        'warthog_meat': (3,.3), 'cooked_warthog_meat': (6,.8,('speed',600,1)),
        'skunk_meat': (2,.3), 'cooked_skunk_meat': (4,.8),
    },
    'cataclysm': {
        'lionfish': (1,.1,('poison',60,1),('nausea',60,1),('water_breathing',4800,1)),
        'amethyst_crab_meat': (6,1.2,('regeneration',100,1)),
        'blessed_amethyst_crab_meat': (6,1.2,('regeneration',100,1)),
    },
}


def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,indent=2)+'\n')


def update(root,name,template=None,**changes):
    p = root/'horizon/item'/(name+'.json')
    data = json.loads(p.read_bytes())
    if template:
        data['template'] = 'minecraft:'+template
    if changes:
        data.setdefault('components',{}).update({'minecraft:'+k:v for k,v in changes.items()})
    if 'max_damage' in changes:
        data['max_stack_size'] = 1
    save(p,data)


def food(root):
    for name,(points,mult,*effects) in FOOD[root.name].items():
        spec = dict(nutrition=points,saturation=round(2*points*mult,3),
                    can_always_eat=name=='blessed_amethyst_crab_meat')
        consume = dict(on_consume_effects=[
            dict(type='minecraft:apply_effects',probability=chance,
                 effects=[dict(id='minecraft:'+effect,duration=ticks,amplifier=0)])
            for effect,ticks,chance in effects])
        update(root,name,'beef',food=spec,consumable=consume)


def armor(root,assets,metal,defense,durability,toughness,enchantability):
    material = root.name+':'+metal
    layers = {}
    for i,kind in enumerate(('humanoid','humanoid_leggings'),1):
        if root.name=='stalwart_dungeons':
            src = assets/'textures/models/armor'/f'{metal}_layer_{i}.png'
            target = assets/'textures/entity/equipment'/kind/(metal+'.png')
            target.parent.mkdir(parents=True,exist_ok=True)
            if kind == "humanoid":
                from PySide6.QtGui import QImage
                armor = QImage(str(src)).convertToFormat(QImage.Format_ARGB32)
                helmet = QImage(str(assets / "textures/entities" / (metal+"_helmet_texture.png")))
                if any((im.width(),im.height()) != (64,32) for im in (armor,helmet)):
                    raise ValueError("Unexpected original armor dimensions")
                for x in range(32):
                    for y in range(16):
                        if armor.pixelColor(x,y).alpha():
                            raise ValueError("Unexpected occupied helmet region")
                        armor.setPixelColor(x,y,helmet.pixelColor(x,y+16))
                if not armor.save(str(target),"PNG"):
                    raise ValueError("Could not write helmet texture")
            else:
                shutil.copy2(src,target)
        layers[kind] = [dict(texture=material)]
    save(assets/'equipment'/(metal+'.json'),dict(layers=layers))
    for slot,part,base,points in zip(('feet','legs','chest','head'),
                                      ('boots','leggings','chestplate','helmet'),
                                      (13,15,16,11),defense):
        name = ('chorundum_armor' if metal=='chorundum' else metal)+'_'+part
        attrs = [dict(type='minecraft:'+attr,id='minecraft:armor.'+slot,
                      amount=value,operation='add_value',slot=slot)
                 for attr,value in [('armor',points),('armor_toughness',toughness),
                                    ('knockback_resistance',.1)]]
        update(root,name,max_damage=durability*base,attribute_modifiers=attrs,
               enchantable=dict(value=enchantability),equippable=dict(slot=slot,asset_id=material))


def adventure(root,assets):
    armor(root,assets,'gilded_netherite',(3,6,8,3),37,3.5,25)
    food(root)
    for name,damage in [('prime_eye',64),('ender_flute',32),('chorus_fruit_on_a_stick',100),
                        ('blackstone_golem_arm',2506)]:
        update(root,name,max_damage=damage,damage=0)


def stalwart(root,assets):
    for metal in ('tungsten','warted_tungsten'):
        armor(root,assets,metal,(4,7,8,4),25,1,9)
    armor(root,assets,'chorundum',(4,8,9,4),35,2,18)
    for metal,base,uses,ench in [('tungsten','diamond',750,2),('chorundum','netherite',2021,28)]:
        for kind in ('axe','pickaxe','sword','hoe','shovel'):
            update(root,metal+'_'+kind,base+'_'+kind,max_damage=uses,enchantable=dict(value=ench))
    for metal in ('wooden','stone','iron','golden','diamond','netherite'):
        update(root,metal+'_hammer',metal+'_pickaxe')
    update(root,'teleporter_pearl','ender_pearl')
    update(root,'awful_dagger','iron_sword')


def cataclysm(root,src):
    food(root)
    for base,names in {
        'bow':'wrath_of_the_desert cursed_bow',
        'shield':'bulwark_of_the_flame',
        'netherite_helmet':'monstrous_helm',
        'netherite_chestplate':'bloom_stone_pauldrons',
        'netherite_sword':'zweiender khopesh the_incinerator final_fractal soul_render',
        'netherite_axe':'coral_bardiche the_annihilator the_immolator',
        'netherite_pickaxe':'infernal_forge void_forge',
        'trident':'coral_spear astrape brontes',
        'arrow':'void_scatter_arrow',
    }.items():
        for name in names.split():
            update(root,name,base)
    # Round 21 rejects the whole pack for keys absent from vanilla item defaults.
    # Keep the supported glider component and the armor templates' durability.
    if (root/'horizon/item/ignitium_elytra_chestplate.json').is_file():
        update(root,'ignitium_elytra_chestplate',glider={})
    for p in (src/'recipe').rglob('*.json'):
        r = json.loads(p.read_bytes())
        if r['type']=='cataclysm:weapon_fusion':
            inputs = [r[k]['item'] for k in ('base','addition')]
        elif r['type']=='cataclysm:amethyst_bless':
            inputs = [r['ingredient']['item'],'minecraft:amethyst_shard']
        else:
            continue
        save(root/p.relative_to(src),dict(type='minecraft:crafting_shapeless',
                                         ingredients=inputs,result=r['result']))
