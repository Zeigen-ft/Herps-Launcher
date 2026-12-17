"""First-run resource preparation and a self-contained local mod import."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request

from . import core, port_install, preview_runtime
from .port_lock import LOCK_NAME

BASE = Path(__file__).resolve().parents[1]
SERVER = '33680f5f2ac32864d6d7cf5e56a705fdb3e05f4c'
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

JAVAC = "bin/javac.exe" if os.name == "nt" else "bin/javac"


def java_home():
    possible = []
    if os.getenv('JAVA_HOME'):
        possible.append(Path(os.environ['JAVA_HOME']))
    if shutil.which('javac'):
        possible.append(Path(shutil.which('javac')).resolve().parents[1])
    if sys.platform == "darwin":
        for root in (Path("/Library"), Path.home() / "Library"):
            possible.extend((root / "Java/JavaVirtualMachines").glob("*/Contents/Home"))
    for vendor in ('Eclipse Adoptium','Java','Microsoft','Amazon Corretto','BellSoft','OpenJDK'):
        possible.extend((Path(os.environ.get('ProgramFiles','C:/Program Files'))/vendor).glob('*25*'))
    for p in possible:
        if (p / JAVAC).exists() and (p/'release').is_file() and 'JAVA_VERSION="25' in (p/'release').read_text(errors='ignore'):
            return p

def run(cmd, log, emit):
    with log.open('w',encoding='utf8') as f, subprocess.Popen(cmd,stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace',creationflags=FLAGS,
            cwd=BASE) as process:
        last = ''
        for line in process.stdout:
            f.write(line)
            if not line.strip():
                continue
            last = line.strip()
            try:
                event = json.loads(line)
                if 'fraction' in event:
                    emit(f"Preparing Minecraft 26.3 · {round(event['fraction']*100)}%")
                    continue
                last = event.get('error') or event.get('message') or last
            except (ValueError,TypeError,AttributeError):
                pass
            emit(last[:155])
        if process.wait():
            raise ValueError(last[:400]+f'\n\nDetails saved in {log}')

def check(app):
    inst = app.installation()
    cmd=[str(inst.binary('horizon-prepare')),'--root',str(inst.assets/'preparation'),
         '--output',str(app.support/'resources'/core.GAME)]
    ok=subprocess.run(cmd+['--check'],capture_output=True,creationflags=FLAGS,timeout=120).returncode==0
    return cmd,ok

def prepare_game(app, mc, java, jar, emit):
    app.acquire()
    try:
        cmd,ok=check(app)
        if ok: return
        with tempfile.TemporaryDirectory(dir=app.state) as tmp:
            local=Path(tmp)/'server.jar'
            if jar is None:
                emit('Downloading the official Java 26.3 server JAR from Mojang…')
                url='https://piston-data.mojang.com/v1/objects/'+SERVER+'/server.jar'
                try:
                    with urllib.request.urlopen(url,timeout=60) as r, local.open('xb') as f:
                        shutil.copyfileobj(r,f)
                except OSError as e:
                    raise ValueError('Download failed. Use Game setup again and choose a local server JAR. '+str(e)) from e
            else:
                shutil.copyfile(jar,local)
            with local.open('rb') as f:
                if hashlib.file_digest(f,'sha1').hexdigest()!=SERVER:
                    raise ValueError('The server JAR differs from the pinned Mojang 26.3 file. Choose the original server.jar.')
            run(cmd+['--prepare','--complete','--server-jar',str(local),'--minecraft-dir',str(mc),
                     '--java-home',str(java),'--progress','json'],app.state/'setup-4.log',emit)
            if not check(app)[1]:
                raise ValueError('Resource check failed. See setup-4.log in launcher data.')
    finally:
        app.release()

def next_profile(app):
    for i in range(1,10000):
        name='herps4' if i==1 else 'herps4_'+str(i)
        path=app.state/'profiles'/name
        if name not in app.config['profiles'] and not path.exists() and not path.is_symlink() and not (app.state/'packs4'/name).exists():
            return name
    raise ValueError('No fresh profile name available.')

def activate(app, name, dest):
    path=app.state/'profiles'/name
    if name in app.config['profiles'] or path.exists() or path.is_symlink():
        raise ValueError('Profile changed during setup.')
    old=app.config['profile']
    try:
        app.config['profile']=name
        path=dest/'packages'/LOCK_NAME
        lock,_=port_install.plan(app,path)
        port_install.install(app,path,lock,consent=True)
        receipt,models=preview_runtime.discover(app,path)
        reviewed=preview_runtime.snapshot(app,receipt,models)
        from herps_engine_payload import ENGINE_SHA
        if reviewed['runtime']['sha256'] != ENGINE_SHA:
            raise ValueError('Unexpected mod engine')
        preview_runtime.select(app,receipt,models,approved=reviewed)
        app.config['profiles'].append(name)
        app.save()
    except Exception:
        app.config['profile']=old
        if name in app.config['profiles']: app.config['profiles'].remove(name)
        raise

def convert(app, folder, dest, emit):
    exe=Path(sys.executable).with_name('python.exe') if os.name=='nt' else Path(sys.executable)
    run([str(exe),'-I','-X','utf8','-B',str(BASE/'four_pack.py'),str(folder),str(dest)],app.state/'four-pack.log',emit)
