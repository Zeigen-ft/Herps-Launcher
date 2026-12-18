"""Update only launcher code in the checksum-verified 4.0.4 payloads."""
from pathlib import Path
import platform
import plistlib
import shutil
import zipfile

def overlay(launcher):
    for name in ['app.py','__init__.py','preview_runtime.py','quick_pack.py']:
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
    shutil.copyfile('desktop/herps.ico', launcher / 'herps.ico')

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
