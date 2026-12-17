import hashlib
import os
from pathlib import Path
import sys
import tempfile

original = {'world_picker.py': None, 'modded_host.py': '273619cde2ad036bca9344d2d8a3f87719a35ec4bdef8b1dcd7b433ae9bca67b', 'app.py': '8fa215d580bf8829bab3d203e6ec3a28e13d8890450c0adee5e780fce96edefe', '__init__.py': '2a7ae5c5034f45a0e4587055f5d8e971b7df12668681332cc1ca4b0ee7a28632', 'preview_runtime.py': 'f5e8368d2fb94c08b54d892005e7eed23f1717c8bfe9b01cd2db840eb8526056'}
updated = {'world_picker.py': '3a57ef69c6404b77795987584d4c932051341858b9ffbf7e0f5fc6951e9d7b50', 'modded_host.py': '708280770e93366d640e63a90e5fb6788eaf0a98124d90f21d329a4b0311ce5b', 'app.py': '00f2c297a5e2398a7f4e89045b79bb2a1d1c62d4869d4d7b6c7f229abfcb63f8', '__init__.py': '03bdae8277c299bd302bdc3008ad9b1c1ea620f25c661a4bc46cd81e395284c5', 'preview_runtime.py': '6ca6ad35e45ec6a3d383d2835184c3e49e3712aa5a47e064b5c7b52903be2ce2'}

def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None

def write(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(data)
    os.replace(f.name,path)

def install(base,undo):
    folder=base/'launcher'/'herps_launcher'
    backup=base/'WorldPicker-402-backup'
    payload=Path(__file__).resolve().parent
    if not (base/'Herps Launcher.exe').is_file() or not folder.is_dir():
        raise ValueError("Choose the Herps 4 folder containing Herps Launcher.exe.")
    for path in (folder,folder.parent,backup):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Linked folder. Use a separate portable copy.")
    old={}
    new={}
    for name in updated:
        target=folder/name
        if target.is_symlink() or (backup/name).is_symlink():
            raise ValueError("Linked launcher file.")
        old[name]=target.read_bytes() if target.exists() else None
        if digest(old[name])!=(updated if undo else original)[name]:
            raise ValueError(f"Unexpected {name}. Use an unchanged Herps 4.0.1 Windows installation for Install, or an updated one for Restore.")
        new[name]=(None if undo and original[name] is None else
                   ((backup if undo else payload)/name).read_bytes())
        if digest(new[name])!=(original if undo else updated)[name]:
            raise ValueError(f"Invalid update or backup for {name}")
    if not undo:
        backup.mkdir(exist_ok=True)
        for name,data in old.items():
            if data is not None:write(backup/name,data)
    try:
        for name,data in new.items():write(folder/name,data)
    except BaseException:
        for name,data in old.items():write(folder/name,data)
        raise
    print('Original launcher restored.' if undo else 'Installed. Open Herps > Multiplayer > Host performance server > Choose world.')

if __name__=='__main__':
    try:install(Path(sys.argv[1]),sys.argv[2]=='restore')
    except Exception as exc:print('Stopped:',exc);sys.exit(1)
