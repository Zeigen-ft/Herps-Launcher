"""Write only the verified wearable data beside the new engine executable."""
from pathlib import Path
from tempfile import NamedTemporaryFile
import hashlib
import sys
from convert import convert, JAR

EXPECTED = "1276e836fa91e64b32a4ac95e9dbd2c9f7413fc06dcb410db4e20aa38749f743"

def setup(folder, candidates):
    target = folder / "herps-armor.json"
    if not (folder / "runtime.json").is_file() or not (folder / "horizon-client.exe").is_file():
        raise ValueError("Extract the entire armor engine ZIP before running setup.")
    if target.exists():
        if hashlib.sha256(target.read_bytes()).hexdigest() == EXPECTED:
            print("Wearables already verified.")
            return
        raise ValueError("Existing data differs. Extract to a fresh folder.")
    for path in candidates:
        if not path.is_file() or path.suffix.lower() != '.jar':
            continue
        with path.open("rb") as f:
            if hashlib.file_digest(f, 'sha256').hexdigest() != JAR:
                continue
        data=convert(path)
        if hashlib.sha256(data).hexdigest()!=EXPECTED:
            raise ValueError("Unexpected conversion output. No changes made.")
        with NamedTemporaryFile(dir=folder,delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).rename(target)
        print("Verified 13 wearable items. Keep herps-armor.json private and beside this engine.")
        print("Select this file in Mods > Select preview engine:")
        print(folder / "runtime.json")
        return
    raise ValueError("Drag the original Cataclysm 1.21.1-3.33 JAR onto Setup-Armor.cmd.")

if __name__=='__main__':
    root=Path(sys.argv[0]).resolve().parent
    candidates=[Path(p) for p in sys.argv[1:]]
    if not candidates:
        for folder in (root,Path('D:/HERPS KIT'),Path.home()/'Downloads'):
            candidates.extend(folder.glob('*cataclysm*.jar'))
    try:
        setup(root,candidates)
    except (ValueError,OSError) as e:
        sys.exit(str(e))
