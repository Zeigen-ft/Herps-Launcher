"""Build the private Herps 4.0 profile from three exact local archives."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from armor.convert import convert, JAR
from herps_launcher import core, port_lock, preview_runtime
from ports.build_native_previews import build

TARGET='x86_64-pc-windows-msvc'
EXPECTED={
    'adventure': ('AdventureZ 1.6.2 for 26.3','f88e8f763b989a5bda9e37d247a3f308b63f9b670ed03c22a15aeee4c03cfd03'),
    'stalwart': ('Stalwart Dungeons 1.2.8 for 1.20.1','c0b967220e751629da248151a30d8d21f9cf3afc6c92da0aa8bd838a05f8fd7a'),
    'cataclysm': ('Cataclysm 3.33 for 1.21.1',JAR)
}
ENGINE_SHA='09ff8b6d410ee170b0ac260e4ef64d465d1187d7a9ae929d111bd8ffdc16e1a4'
ARMOR_SHA='1276e836fa91e64b32a4ac95e9dbd2c9f7413fc06dcb410db4e20aa38749f743'

def inputs(folder):
    files={}
    for p in folder.iterdir():
        if p.suffix.lower()=='.jar' and p.is_file() and p.stat().st_size < 100<<20:
            h=core.digest(p)
            for k,(_,sha) in EXPECTED.items():
                if h==sha: files[k]=p
    missing=[name for k,(name,_) in EXPECTED.items() if k not in files]
    if missing: raise ValueError("Missing or different JAR version: "+", ".join(missing))
    return {k:files[k] for k in EXPECTED}

def prepare(folder,dest,tools,engine):
    if dest.exists() or dest.is_symlink():
        raise ValueError("This profile already has a prepared pack. Use Install locked packages or a new profile.")
    sources=inputs(folder)
    if core.digest(engine/'horizon-client.exe')!=ENGINE_SHA:
        raise ValueError("Bundled engine failed verification")
    hud=ROOT/'vantage_hud.hmod'
    if core.digest(hud)!='5b6bc29be039306a313e7a3aedb7c45bd715ec390c6772e807175295c5df7f85':
        raise ValueError('Bundled HUD failed verification')
    ext='.exe' if os.name=='nt' else ''
    os.environ.update(PYTHONUTF8='1',PYTHONPATH=str(ROOT),PYTHONDONTWRITEBYTECODE='1',PATH=str(tools)+os.pathsep+os.environ['PATH'])
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as work:
        out=Path(work)/'pack'
        build(out,sources,tools/('cargo-horizon-mod'+ext),tools/('horizon-port-pack'+ext),vantage=hud,full_cataclysm=True)
        packs=out/'packages'
        lock=port_lock.read_lock(packs/port_lock.LOCK_NAME)
        paths=list(packs.glob('*.hmod'))
        if set(lock['packages'])!=set(preview_runtime.PACKS)|{'vantage_hud'}:
            raise ValueError("Incomplete package list")
        port_lock.verify_side(lock,paths,'client')
        for path in paths:
            m=core.inspect_mod(path)
            if m.id in preview_runtime.PACKS and preview_runtime.native_tables(m)!=set(preview_runtime.PACKS[m.id][1]):
                raise ValueError("Missing entity data for "+m.id)
        if len(preview_runtime.verified_models(out/'models',lock))!=24:
            raise ValueError("Incomplete model set")
        runtime=out/'runtimes'/TARGET
        runtime.mkdir(parents=True)
        binary=runtime/'horizon-client.exe'
        shutil.copy2(engine/binary.name,binary)
        if core.digest(binary)!=ENGINE_SHA: raise ValueError('Engine copy failed')
        core.json_write(runtime/'runtime.json',preview_runtime.receipt(binary,TARGET))
        data=convert(sources['cataclysm'])
        if hashlib.sha256(data).hexdigest()!=ARMOR_SHA: raise ValueError('Wearable conversion failed')
        (runtime/'herps-armor.json').write_bytes(data)
        sums=out/'SHA256SUMS'
        rows=[core.digest(f)+'  '+f.relative_to(out).as_posix() for f in sorted(out.rglob('*')) if f.is_file() and f!=sums]
        sums.write_bytes(('\n'.join(rows)+'\n').encode())
        out.rename(dest)
    print('Verified four packages, 12 model pairs and 13 wearables.')

if __name__=='__main__':
    try:
        prepare(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).absolute(),ROOT/'bin',ROOT/'engine')
    except Exception as e:
        sys.exit(str(e))
