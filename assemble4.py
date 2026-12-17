from pathlib import Path
import hashlib,zipfile,shutil,json
from herps_launcher import core, preview_runtime
ROOT=Path(__file__).resolve().parent
def get(folder,pattern,sha):
    p,=folder.glob(pattern)
    with p.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=sha: raise ValueError(p)
    return zipfile.ZipFile(p)
def copy(z,base,prefixes,dest):
    for member in z.namelist():
        if not member.startswith(base) or member.endswith('/'):continue
        rel=member[len(base):]
        if not rel.startswith(prefixes):continue
        out=dest/rel
        if not out.resolve().is_relative_to(dest.resolve()): raise ValueError(rel)
        out.parent.mkdir(parents=True,exist_ok=True)
        with z.open(member) as source,out.open('xb') as target: shutil.copyfileobj(source,target)
def assemble(inputs,dest):
    dest.mkdir(parents=True)
    with get(inputs,'*Portable.zip','8366e4b1cdb862e0a790eb31361c2248e40d867afae2c09c76edc44a2132d636') as z:
        copy(z,'Herps Launcher/',('game/','felled/','performance-server/','engine-source/','litematica/','Horizon-LICENSE.txt','Horizon-THIRD_PARTY_NOTICES.md','THIRD_PARTY_NOTICES.md'),dest)
    with get(inputs,'Herps-Launcher-3.1*.zip','70bc2dc0c1822cd9084109c1c964d86727c2d48c4adf9f51a13ecf128000249b') as z:
        copy(z,'Herps R21/',('runtime/','launcher/.cache/targeted-content/','LICENSE','licenses/'),dest)
    launcher=dest/'launcher'
    shutil.copytree(ROOT/'desktop',launcher,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.exe'))
    for variant, folder in (("game", "game/Herspers-Minecraft"),
                            ("felled", "felled/Herspers-Minecraft"),
                            ("performance-server", "performance-server")):
        root = dest / folder
        binary = root / "bin/horizon-client.exe"
        shutil.copyfile(inputs / variant / binary.name, binary)
        metadata = root / "build-metadata.json"
        data = json.loads(metadata.read_text())
        entry = data["binaries"][binary.name]
        entry["sha256"] = core.digest(binary)
        entry["size"] = binary.stat().st_size
        data["engine_source"]["villager_patch_sha256"] = core.digest(ROOT / "patches/villager-minecart.patch")
        core.json_write(metadata, data)
    shutil.copyfile(inputs / "litematica/horizon-client.exe", dest / "litematica/horizon-client.exe")
    engine = launcher / "engine"
    engine.mkdir()
    binary = engine / "horizon-client.exe"
    shutil.copyfile(inputs / "preview" / binary.name, binary)
    manifest = preview_runtime.receipt(binary, core.target())
    core.json_write(engine / "runtime.json", manifest)
    (launcher / "herps_engine_payload.py").write_text(f'ENGINE_SHA="{manifest["sha256"]}"\n')
    digest=hashlib.sha256((dest/'litematica/horizon-client.exe').read_bytes()).hexdigest()
    (launcher/'herps_litematica_payload.py').write_text(f'SHA256="{digest}"\n')
    (launcher/'bin').mkdir()
    for tool in ['horizon-port-pack.exe','cargo-horizon-mod.exe']:
        shutil.copyfile(inputs/tool,launcher/'bin'/tool)
    shutil.copyfile(ROOT/'FIRST-RUN.txt',dest/'START HERE.txt')
    shutil.copytree(ROOT/'setup22/source',dest/'licenses/Vantage-source',ignore=shutil.ignore_patterns('__pycache__'))
    assert not list(dest.rglob('*.jar')) and not list(dest.rglob('herps-armor.json'))
if __name__=='__main__': assemble(Path('inputs'),Path('bundle/Herps 4'))
