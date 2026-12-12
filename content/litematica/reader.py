"""Read block layers from gzip-compressed Litematica NBT without loading a JVM."""
from __future__ import annotations

from array import array
from collections import Counter
from dataclasses import dataclass
import gzip
import io
import json
import math
from pathlib import Path
import re
import struct
import zlib

from herps_launcher.core import atomic


MAX_VOLUME = 8_000_000
MAX_BYTES = 32 << 20
AIR = {"minecraft:air", "minecraft:cave_air", "minecraft:void_air"}


class _NBT:
    """Bound both binary data and the number of Python objects built from it."""

    def __init__(self, data: bytes):
        self.stream = io.BytesIO(data)
        self.remaining = 500_000

    def read(self, size):
        value = self.stream.read(size)
        if len(value) != size:
            raise ValueError("Truncated NBT data")
        return value

    def string(self):
        size = int.from_bytes(self.read(2))
        # Java's modified UTF-8 uses a two-byte encoding for NUL and surrogate
        # pairs for non-BMP characters. Allow ordinary UTF-8 writers as well.
        text = self.read(size).replace(b"\xc0\x80", b"\0").decode("utf8", "surrogatepass")
        return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le")

    def length(self):
        size = int.from_bytes(self.read(4), signed=True)
        if size < 0:
            raise ValueError("Negative NBT length")
        return size

    def tag(self, kind, depth=0):
        self.remaining -= 1
        if self.remaining < 0 or depth > 64:
            raise ValueError("Schematic exceeds NBT complexity limits")
        if 1 <= kind <= 6:
            fmt = ">" + "bhiqfd"[kind - 1]
            return struct.unpack(fmt, self.read(struct.calcsize(fmt)))[0]
        if kind == 8:
            return self.string()
        if kind == 9:
            child = self.read(1)[0]
            count = self.length()
            if count > self.remaining or child > 12 or (child == 0 and count):
                raise ValueError("Invalid or oversized NBT list")
            return [self.tag(child, depth + 1) for _ in range(count)]
        if kind == 10:
            result = {}
            while child := self.read(1)[0]:
                key = self.string()
                if key in result:
                    raise ValueError("Duplicate NBT field")
                result[key] = self.tag(child, depth + 1)
            return result
        if kind in (7, 11, 12):
            width = {7: 1, 11: 4, 12: 8}[kind]
            count = self.length()
            if count > MAX_BYTES // width:
                raise ValueError("Oversized NBT array")
            data = self.read(count * width)
            # Only TAG_Long_Array can hold the packed palette indices.
            return data if kind == 12 else None
        raise ValueError("Unknown NBT tag")

    def root(self):
        if self.read(1) != b"\x0a":
            raise ValueError("Expected a compound NBT root")
        self.string()
        result = self.tag(10)
        if self.stream.read(1):
            raise ValueError("Trailing data after schematic")
        return result


@dataclass(frozen=True)
class BlockState:
    name: str
    properties: dict[str, str]

    def __str__(self):
        fields = ", ".join(f"{k}={v}" for k, v in sorted(self.properties.items()))
        return f"{self.name}[{fields}]" if fields else self.name


@dataclass
class Region:
    name: str
    minimum: tuple[int, int, int]
    size: tuple[int, int, int]
    palette: list[BlockState]
    indices: array
    counts: Counter[str]

    def layer(self, y: int) -> array:
        width, height, length = self.size
        if not 0 <= y < height:
            raise ValueError("Layer outside region")
        area = width * length
        return self.indices[y * area:(y + 1) * area]


@dataclass
class Schematic:
    name: str
    author: str
    version: int
    data_version: int
    regions: list[Region]


def _vector(value):
    if not isinstance(value, dict) or any(type(value.get(k)) is not int for k in "xyz"):
        raise ValueError("Expected integer X, Y and Z coordinates")
    return tuple(value[k] for k in "xyz")


def _state(entry):
    if not isinstance(entry, dict):
        raise ValueError("Invalid palette entry")
    name = entry.get("Name")
    properties = entry.get("Properties", {})
    if not isinstance(name, str) or len(name) > 256 or not re.fullmatch(r"[a-z0-9_.-]+:[a-z0-9_./-]+", name):
        raise ValueError("Invalid block identifier")
    if not isinstance(properties, dict) or not all(isinstance(v, str) for v in properties.values()):
        raise ValueError("Invalid block properties")
    return BlockState(name, properties)


def _indices(data, volume, palette_size):
    # Litematica packs contiguous indices, X fastest, then Z, then Y.
    # The low bits come first, even when a value straddles two big-endian longs.
    bits = max(2, (palette_size - 1).bit_length())
    if not isinstance(data, bytes) or len(data) != 8 * ((volume * bits + 63) // 64):
        raise ValueError("Packed block data length does not match region size")
    result = array("H")
    mask = (1 << bits) - 1
    buffer = available = 0
    for (word,) in struct.iter_unpack(">Q", data):
        buffer |= word << available
        available += 64
        while available >= bits and len(result) < volume:
            index = buffer & mask
            if index >= palette_size:
                raise ValueError("Block index outside the schematic palette")
            result.append(index)
            buffer >>= bits
            available -= bits
    return result


def _region(name, raw, remaining):
    if not isinstance(raw, dict):
        raise ValueError("Invalid schematic region")
    position = _vector(raw.get("Position"))
    signed = _vector(raw.get("Size"))
    size = tuple(map(abs, signed))
    volume = math.prod(size)
    if not 0 < volume <= remaining or size[0] * size[2] > 512 * 512 or max(size) > 4096:
        raise ValueError("Empty region or schematic exceeds the viewer size limits")
    # Negative sizes include the selected corner. Storage starts at the minimum.
    minimum = tuple(p + (s + 1 if s < 0 else 0) for p, s in zip(position, signed))
    entries = raw.get("BlockStatePalette")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 65536:
        raise ValueError("Missing or oversized block palette")
    palette = [_state(entry) for entry in entries]
    indices = _indices(raw.get("BlockStates"), volume, len(palette))
    counts = Counter()
    for index, count in Counter(indices).items():
        block = palette[index].name
        if block not in AIR:
            counts[block] += count
    return Region(name, minimum, size, palette, indices, counts)


def load_schematic(path: Path) -> Schematic:
    if path.suffix.lower() != ".litematic" or not path.is_file() or path.is_symlink():
        raise ValueError("Choose a regular .litematic file")
    with path.open("rb") as stream:
        compressed = stream.read(MAX_BYTES + 1)
    if len(compressed) > MAX_BYTES:
        raise ValueError("Schematic file exceeds 32 MiB")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
            data = stream.read(MAX_BYTES + 1)
    except (OSError, EOFError, zlib.error) as error:
        raise ValueError("Invalid or truncated gzip schematic") from error
    if len(data) > MAX_BYTES:
        raise ValueError("Expanded schematic exceeds 32 MiB")
    root = _NBT(data).root()
    version = root.get("Version")
    data_version = root.get("MinecraftDataVersion")
    if type(version) is not int or version not in range(4, 8) or type(data_version) is not int:
        raise ValueError("Expected Litematica format 4–7 with a Minecraft data version")
    metadata = root.get("Metadata", {})
    if not isinstance(metadata, dict) or not all(isinstance(metadata.get(k, ""), str) for k in ("Name", "Author")):
        raise ValueError("Invalid schematic metadata")
    raw_regions = root.get("Regions")
    if not isinstance(raw_regions, dict) or not 1 <= len(raw_regions) <= 256:
        raise ValueError("Expected between 1 and 256 schematic regions")
    regions = []
    remaining = MAX_VOLUME
    for name, raw in raw_regions.items():
        region = _region(name, raw, remaining)
        remaining -= len(region.indices)
        regions.append(region)
    return Schematic(metadata.get("Name") or path.stem, metadata.get("Author", ""),
                     version, data_version, regions)


def stage_region(path: Path, region: Region, origin: tuple[int, int, int], layer: int) -> None:
    """Publish one complete plan for /lite load. The client reads it on demand."""
    if len(region.indices) > 1_048_576:
        raise ValueError("In-game regions are limited to 1,048,576 cells")
    if not 0 <= layer < region.size[1]:
        raise ValueError("Choose a layer within this region")
    minimum = [n + offset for n, offset in zip(origin, region.minimum, strict=True)]
    if any(abs(n) > 30_000_000 for n in minimum):
        raise ValueError("Placement is outside world coordinates")
    plan = {
        "version": 1, "minimum": minimum, "size": region.size, "layer": layer,
        "palette": [{"name": state.name, "properties": state.properties} for state in region.palette],
        "indices": region.indices.tolist(),
    }
    data = json.dumps(plan, separators=(",", ":")).encode()
    if len(data) > 8 << 20:
        raise ValueError("In-game placement exceeds 8 MiB")
    atomic(path, data)
