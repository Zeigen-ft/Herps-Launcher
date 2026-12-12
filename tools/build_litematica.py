"""Build the same optional, checksum-pinned launcher extension for every OS."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def source():
    folder = ROOT / "content/litematica"
    files = (folder / "reader.py", folder / "view.py")
    return ("# SPDX-License-Identifier: GPL-3.0-only\n" +
            "\n".join(p.read_text(encoding="utf-8") for p in files)).encode("utf-8")


def build(output):
    from herps_launcher.litematica_addon import NAME, verify
    data = source()
    verify(data)
    output.mkdir(parents=True, exist_ok=True)
    package = output / NAME
    with package.open("xb") as stream:
        stream.write(data)
    return package


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT))
    print(build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist/addons"))
