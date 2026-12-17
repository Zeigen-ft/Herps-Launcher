"""Local four-pack builder for an existing Herps 3.1 R21 Windows kit."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
TARGET = 'x86_64-pc-windows-msvc'
INPUTS = {
    'adventurez-fabric-1.6.2-26.3.jar': 'f88e8f763b989a5bda9e37d247a3f308b63f9b670ed03c22a15aeee4c03cfd03',
    'stalwart-dungeons-1.20.1-1.2.8.jar': 'c0b967220e751629da248151a30d8d21f9cf3afc6c92da0aa8bd838a05f8fd7a',
}
ENGINE = {
    'horizon-client.exe': '09ff8b6d410ee170b0ac260e4ef64d465d1187d7a9ae929d111bd8ffdc16e1a4',
    'runtime.json': '350f4d244fdaa068d946aefc18b9aaa0cff74c7ea9709780102ed9b90feaf137',
    'herps-armor.json': '1276e836fa91e64b32a4ac95e9dbd2c9f7413fc06dcb410db4e20aa38749f743',
}

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def locate(folders, name, expected):
    for base in folders:
        for p in [base / name, *base.glob(name.split('-')[0]+'*.jar')]:
            if p.is_file() and digest(p) == expected:
                return p.resolve()
    raise ValueError('Place the exact original '+name+' beside Setup-22.cmd and retry.')

def build(root, engine, folders, tools, dest):
    src = root / 'src'
    require((src/'ports/build_native_previews.py').is_file(), 'Round 21 source missing from '+str(src))
    require(not dest.exists() and not dest.is_symlink(), 'Output already exists. Keep it and use a new output path.')
    sys.path.insert(0, str(src))
    from herps_launcher import core, port_lock, preview_runtime
    from ports.gameplay_round7.probe import exercise
    fixed = root/'Cataclysm-Fixed'
    old = fixed/'packages/cataclysm.hmod'
    oldlock = port_lock.read_lock(fixed/'packages'/port_lock.LOCK_NAME)
    port_lock.verify_side(oldlock,[old],'client')
    preview_runtime.verified_models(fixed/'models',oldlock)
    require(set(oldlock['packages']) == {'cataclysm'}, 'Expected the working Cataclysm-Fixed set.')
    for name, sha in ENGINE.items():
        require(digest(engine/name)==sha,'Wrong armor engine file '+name)
    hud = HERE/'vantage_hud.hmod'
    require(digest(hud)=='5b6bc29be039306a313e7a3aedb7c45bd715ec390c6772e807175295c5df7f85','Changed Vantage module')
    adventure, stalwart = [locate(folders,n,h) for n,h in INPUTS.items()]
    ext = '.exe' if os.name == 'nt' else ''
    tool, backend = [tools/(n+ext) for n in ('cargo-horizon-mod','horizon-port-pack')]
    require(tool.is_file() and backend.is_file(),'Missing R21 tools in '+str(tools))
    env = dict(os.environ, PYTHONUTF8='1', PYTHONPATH=str(src), PATH=str(tools)+os.pathsep+os.environ['PATH'])
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        out = Path(tmp)/'pack'
        subprocess.run([sys.executable,'-m','ports.build_native_previews',
                        '--adventure',adventure,'--stalwart',stalwart,'--vantage',hud,
                        '--tool',tool,'--backend',backend,'--output',out],cwd=src,env=env,check=True)
        packs = out/'packages'
        shutil.copyfile(old,packs/old.name)
        for name in preview_runtime.BOSS_MODELS+('coral',):
            shutil.copytree(fixed/'models'/name,out/'models'/name)
        files = sorted(packs.glob('*.hmod'))
        ids = {'adventurez','stalwart_dungeons','cataclysm','vantage_hud'}
        lock = port_lock.build_lock(files,{key:{} for key in ids})
        require(set(lock['packages'])==ids,'Missing package')
        port_lock.verify_side(lock,files,'client')
        server = []
        for p in files:
            mod = core.inspect_mod(p)
            subprocess.run([tool,'check',p],env=env,check=True)
            with zipfile.ZipFile(p) as z:
                require(not z.testzip(),'Damaged package')
                for f in z.namelist():
                    if '/horizon/item/' in f:
                        require('minecraft:unbreakable' not in json.loads(z.read(f)).get('components',{}),f)
            if mod.id=='vantage_hud':
                continue
            server.append(p)
            require(preview_runtime.native_tables(mod)==set(preview_runtime.PACKS[mod.id][1]),mod.id+' activation data missing')
            single=Path(tmp)/mod.id
            single.mkdir()
            shutil.copyfile(p,single/p.name)
            core.json_write(single/port_lock.LOCK_NAME,port_lock.build_lock([p],{mod.id:{}}))
            exercise(single)
        port_lock.verify_side(lock,server,'server')
        core.json_write(packs/port_lock.LOCK_NAME,lock)
        require(len(preview_runtime.verified_models(out/'models',lock))==24,'Expected 12 model and texture pairs')
        runtime=out/'runtimes'/TARGET
        runtime.mkdir(parents=True)
        for name,sha in ENGINE.items():
            shutil.copy2(engine/name,runtime/name)
            require(digest(runtime/name)==sha,'Engine copy failed')
        shutil.copyfile(HERE/'README.txt',out/'README.txt')
        sums=out/'SHA256SUMS'
        rows=[digest(f)+'  '+f.relative_to(out).as_posix() for f in sorted(out.rglob('*')) if f.is_file() and f!=sums]
        sums.write_bytes(('\n'.join(rows)+'\n').encode())
        out.rename(dest)
    print('Verified four packages and 12 model pairs. Keep the output private.')
    print('In a NEW empty test profile choose Mods > Install locked packages:')
    print(dest/'packages'/port_lock.LOCK_NAME)

if __name__=='__main__':
    try:
        work=Path(sys.argv[1]).resolve()
        root=work/'build'
        engine=Path(sys.argv[2] if len(sys.argv)>2 else 'D:/HERPS KIT').resolve()
        folders=[HERE,engine,Path.home()/'Downloads']
        build(root,engine,folders,root/'engine/target/release',root/'Herps22')
        if os.name=='nt':
            os.startfile(str(root/'Herps22/packages'))
    except (OSError,ValueError,subprocess.CalledProcessError) as error:
        sys.exit('Setup stopped. '+str(error))
