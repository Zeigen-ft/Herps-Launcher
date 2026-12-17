"""Passive, version-pinned Cataclysm wearables conversion. No Java execution."""
import hashlib
import json
import struct
import sys
from pathlib import Path
from zipfile import ZipFile
from .reader import instructions, methods

JAR = '371956d0c2e3b56729ee93b955e936875d210e372fe734cdb74326d89ef79875'
SLOTS = {'helmet': ['head'], 'chestplate': ['body','right_arm','left_arm'],
         'leggings': ['body','right_leg','left_leg'], 'boots': ['right_leg','left_leg']}
SETS = [
    ('Ignitium_Armor_Model','ignitium_armor', {'ignitium_'+s:s for s in SLOTS}),
    ('Cursium_Armor_Model','cursium_armor', {'cursium_'+s:s for s in SLOTS}),
    ('Bone_Reptile_Armor_Model','bone_reptile_armor', {'bone_reptile_'+s:s for s in ('helmet','chestplate')}),
    ('Ignitium_Elytra_chestplate_Model','ignitium_elytra_chestplate',{'ignitium_elytra_chestplate':'chestplate'}),
    ('MonstrousHelm_Model','monstrous_helm',{'monstrous_helm':'helmet'}),
    ('Bloom_Stone_Pauldrons_Model','bloom_stone_pauldrons',{'bloom_stone_pauldrons':'chestplate'}),
]
# HumanoidModel.createMesh anchors, origin, size, UV and handedness.
BASE = {
    'head': ((0,0,0),(-4,-8,-4,8,8,8),(0,0),False),
    'body': ((0,0,0),(-4,0,-2,8,12,4),(16,16),False),
    'right_arm': ((-5,2,0),(-3,-2,-2,4,12,4),(40,16),False),
    'left_arm': ((5,2,0),(-1,-2,-2,4,12,4),(40,16),True),
    'right_leg': ((-1.9,12,0),(-2,0,-2,4,12,4),(0,16),False),
    'left_leg': ((1.9,12,0),(-2,0,-2,4,12,4),(0,16),True),
}

def mesh(data):
    parsed = methods(data)
    signature, = [desc.decode() for name,desc in parsed['code'] if name==b'createArmorLayer']
    bones = {k:{} for k in BASE}
    local = {0:None}
    stack = []
    def pop(n):
        args=stack[-n:]
        del stack[-n:]
        return args
    for _,op,val in instructions(parsed,'createArmorLayer',signature):
        if op=='load': stack.append(local[val])
        elif op=='store': local[val]=stack.pop()
        elif op=='constant': stack.append(val)
        elif op=='pop': stack.pop()
        elif op=='new': stack.append([])
        elif op=='dup': stack.append(stack[-1])
        elif op=='areturn':
            if len(stack)!=1: raise ValueError('Invalid builder stack')
            return stack.pop()
        elif op in ('special','static','virtual'):
            owner,name,desc=val
            if name=='createMesh':
                pop(2)
                stack.append(bones)
            elif name=='getRoot': continue
            elif name=='getChild':
                parent,key=pop(2)
                stack.append(parent[key])
            elif name=='create' and desc.startswith('()'):
                stack.append(dict(boxes=[],mirror=False))
            elif name=='create':
                root,w,h=pop(3)
                stack.append((root,w,h))
            elif name=='texOffs':
                uv=pop(2)
                stack[-1]['uv']=uv
            elif name=='mirror':
                mirror=True if desc.startswith('()') else bool(stack.pop())
                stack[-1]['mirror']=mirror
            elif name=='<init>':
                target,amount=pop(2)
                target.append(amount)
            elif name=='addBox':
                *coords,inflate=pop(7)
                builder=stack[-1]
                builder['boxes'].append((coords,builder['uv'],builder['mirror'],inflate[0]))
            elif name in ('offset','offsetAndRotation'):
                stack.append(pop(3)+[0,0,0] if name=='offset' else pop(6))
            elif name=='addOrReplaceChild':
                parent,key,builder,pose=pop(4)
                kids={}
                parent['cm_'+key]=dict(pose=pose,boxes=builder['boxes'],children=kids)
                stack.append(kids)
            else: raise ValueError(name)
        else: raise ValueError(op)
    raise ValueError('Missing layer')

def faces(coords,uv,mirror,g,tw,th):
    x,y,z,w,h,d=coords
    x0,x1=x-g,x+w+g
    if mirror: x0,x1=x1,x0
    y0,y1,z0,z1=y-g,y+h+g,z-g,z+d+g
    pts=[(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),
         (x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]
    u,v=uv
    a,b,c,e,f,t=u+d,u+d+w,u+d+2*w,u+2*d+w,u+2*d+2*w,v+d
    for idx,l,top,r,bot in [('5401',a,v,b,t),('2376',b,t,c,v),('0473',u,t,a,t+h),
                             ('1032',a,t,b,t+h),('5126',b,t,e,t+h),('4567',e,t,f,t+h)]:
        quad=[[*pts[int(i)],s/tw,q/th] for i,(s,q) in zip(idx,[(r,top),(l,top),(l,bot),(r,bot)])]
        if mirror: quad.reverse()
        if len({tuple(p[:3]) for p in quad})==4: yield quad

def convert(jar):
    with open(jar,'rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=JAR:
            raise ValueError('Select the original Cataclysm 1.21.1-3.33 JAR.')
    textures={}
    items={}
    with ZipFile(jar) as z:
        for cls,tex,slots in SETS:
            bones,w,h=mesh(z.read('com/github/L_Ender/cataclysm/client/model/armor/'+cls+'.class'))
            def part(pose, boxes, children):
                return dict(pose=list(pose)+[1,1,1],
                            polygons=[q for box in boxes for q in faces(*box,w,h)],
                            children={key:part(**value) for key,value in children.items()})
            for item,slot in slots.items():
                sheet=tex+('_legs' if slot=='leggings' else '')
                png=z.read('assets/cataclysm/textures/armor/'+sheet+'.png')
                if struct.unpack('>II',png[16:24])!=(w,h): raise ValueError(sheet)
                textures[sheet]=png.hex()
                children={}
                for bone in SLOTS[slot]:
                    pos,coords,uv,mirror=BASE[bone]
                    inflate=0.5 if slot=='leggings' else 1.0
                    kids=bones[bone] if slot!='leggings' or bone!='body' else {}
                    children[bone]=part([*pos,0,0,0],[(coords,uv,mirror,inflate)],kids)
                items['cataclysm:'+item]=dict(texture=sheet,slot=slot,children=children)
    return json.dumps(dict(items=items,textures=textures),sort_keys=True,separators=(',',':'),allow_nan=False).encode()

if __name__=='__main__':
    data=convert(sys.argv[1])
    output=Path(sys.argv[2])
    output.write_bytes(data)
    print(hashlib.sha256(data).hexdigest(),len(data))
