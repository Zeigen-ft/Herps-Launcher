"""Install just the reviewed Litematica extension, outside the game and saves."""
import hashlib
from pathlib import Path
import sys
from types import ModuleType

from .core import atomic

NAME = "Herps-Litematica-0.2.0.herpsaddon"
SHA256 = "05e4566d2f8721920b4c5ba1de5f1b2de0db0ffc9932d55c2fb452029ccac7a3"
LIMIT = 128 * 1024


def verify(data: bytes):
    if len(data) > LIMIT or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError(f"Wrong or damaged add-on. Download {NAME} from the 0.2.0 update.")


def read(path: Path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError(f"Select a regular {NAME} file.")
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    verify(data)
    return data


def install(library, source: Path):
    destination = library.launcher.state / NAME
    library._safe(destination)
    atomic(destination, read(source))


def load(library):
    path = library.launcher.state / NAME
    library._safe(path)
    # Verify the exact bytes on every use. Never import from a writable path,
    # load a .pyc or accept a key/checksum supplied by an add-on.
    data = read(path)
    name = "herps_launcher._verified_litematica"
    if name not in sys.modules:
        module = ModuleType(name)
        sys.modules[name] = module
        try:
            exec(compile(data, NAME, "exec", dont_inherit=True), module.__dict__)
        except BaseException:
            sys.modules.pop(name, None)
            raise
    return sys.modules[name]
