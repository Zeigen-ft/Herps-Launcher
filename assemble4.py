from pathlib import Path
import hashlib,zipfile,shutil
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
    with get(inputs,'*Armor*.zip','fcdc1f38af9418cfa85c6e683aec4353ef3fce14f888a1b03d40c8c505d8b9ea') as z:
        copy(z,'',('horizon-client.exe','runtime.json'),launcher/'engine')
    digest=hashlib.sha256((dest/'litematica/horizon-client.exe').read_bytes()).hexdigest()
    (launcher/'herps_litematica_payload.py').write_text(f'SHA256="{digest}"\n')
    (launcher/'bin').mkdir()
    for tool in ['horizon-port-pack.exe','cargo-horizon-mod.exe']:
        shutil.copyfile(inputs/tool,launcher/'bin'/tool)
    shutil.copyfile(ROOT/'FIRST-RUN.txt',dest/'START HERE.txt')
    shutil.copytree(ROOT/'setup22/source',dest/'licenses/Vantage-source',ignore=shutil.ignore_patterns('__pycache__'))
    assert not list(dest.rglob('*.jar')) and not list(dest.rglob('herps-armor.json'))
if __name__=='__main__': assemble(Path('inputs'),Path('bundle/Herps 4'))
