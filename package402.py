"""Update only launcher code in the checksum-verified 4.0.1 payloads."""
from pathlib import Path
import hashlib
import platform
import plistlib
import shutil
import zipfile

def overlay(launcher):
    for name in ['app.py','__init__.py','modded_host.py','world_picker.py','preview_runtime.py']:
        rel = Path('herps_launcher') / name
        (launcher / rel).write_bytes((Path('desktop') / rel).read_bytes().replace(b'\r\n',b'\n'))

def windows():
    with zipfile.ZipFile('base.zip') as archive:
        archive.extractall('bundle')
    root = Path('bundle/Herps 4')
    launcher = root / 'launcher'
    overlay(launcher)
    shutil.copyfile('FIRST-RUN.txt',root / 'START HERE.txt')
    assert not list(root.rglob('*.jar')) and not list(root.rglob('herps-armor.json'))
    update = Path('update')
    update.mkdir()
    for name in ['app.py','__init__.py','modded_host.py','world_picker.py','preview_runtime.py']:
        shutil.copyfile(launcher / 'herps_launcher' / name, update / name)
    for name in ['Install.cmd','Restore.cmd','update.py']:
        shutil.copyfile(Path('patch402') / name,update / name)
    import subprocess
    python = root / 'runtime/python.exe'
    with zipfile.ZipFile('base.zip') as archive:
        for name in [p.name for p in update.glob('*.py') if p.name != 'update.py']:
            path=launcher / 'herps_launcher' / name
            if name=='world_picker.py':
                path.unlink()
            else:
                path.write_bytes(archive.read(path.relative_to('bundle').as_posix()))
    for action in ['install','restore','install']:
        subprocess.run([python,'-I','-B',update / 'update.py',root,action],check=True)
    shutil.rmtree(root / 'WorldPicker-402-backup')
    Path('dist').mkdir(exist_ok=True)
    shutil.make_archive('dist/Herps-4.0.2-Windows-x64-Update','zip',update)

def mac():
    from mac401.package import run, sign, verify, __version__
    volume = Path('volume').resolve()
    app = volume / 'Herps Launcher.app'
    contents = app / 'Contents'
    launcher = contents / 'Resources/launcher'
    overlay(launcher)
    shutil.copyfile('mac401/mac_start.py',launcher / 'mac_start.py')
    shutil.copyfile('mac401/START-HERE.txt',volume / 'START-HERE.txt')
    info = contents / 'Info.plist'
    values = plistlib.loads(info.read_bytes())
    values.update(CFBundleVersion=__version__, CFBundleShortVersionString=__version__)
    info.write_bytes(plistlib.dumps(values))
    sign(app)
    label = {'arm64':'Apple-Silicon','x86_64':'Intel'}[platform.machine()]
    image = Path(f'Herps-Launcher-{__version__}-macOS-{label}.dmg').resolve()
    run('hdiutil','create','-volname','Herps Launcher 4','-srcfolder',volume,'-format','UDZO',image)
    verify(image,app.name)

if __name__ == '__main__':
    if platform.system() == 'Darwin':
        mac()
    else:
        windows()
