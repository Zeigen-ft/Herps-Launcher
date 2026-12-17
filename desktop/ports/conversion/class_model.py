"""Read only the Java model-builder instructions understood by the adapters."""
import struct

from herps_launcher.javamods.metadata import _class_metadata_readable


def methods(data):
    result = {}
    if len(data) > 256 << 10 or not _class_metadata_readable(data, methods=result):
        raise ValueError("Invalid or oversized Java class")
    return result


def instructions(parsed, name, descriptor, *, class_literals=False):
    code = parsed["code"].get((name.encode(), descriptor.encode()))
    if code is None:
        raise ValueError(f"Missing method {name}{descriptor}")
    pool = parsed["pool"]
    offset = 0

    def read(size):
        nonlocal offset
        if offset + size > len(code):
            raise ValueError("Truncated bytecode operand")
        operand = code[offset:offset + size]
        offset += size
        return operand

    def constant(index, allowed):
        if not 0 < index < len(pool) or pool[index] is None or pool[index][0] not in allowed:
            raise ValueError("Unexpected bytecode constant")
        tag, value = pool[index]
        if tag == 1:
            return value.decode("ascii")
        if tag == 3:
            return struct.unpack(">i", value)[0]
        if tag == 4:
            return struct.unpack(">f", value)[0]
        if tag == 6:
            return struct.unpack(">d", value)[0]
        if tag in (7, 8):
            return constant(value, (1,))
        if tag == 12:
            return tuple(constant(part, (1,)) for part in value)
        owner, signature = value
        return (constant(owner, (7,)), *constant(signature, (12,)))

    while offset < len(code):
        start = offset
        op = read(1)[0]
        value = None
        if 2 <= op <= 8:
            op, value = "constant", op - 3
        elif op in (14, 15):
            op, value = "constant", float(op - 14)
        elif 11 <= op <= 13:
            op, value = "constant", float(op - 11)
        elif op in (16, 17):
            op, value = "constant", int.from_bytes(read(op - 15), "big", signed=True)
        elif op in (18, 19):
            op, value = "constant", constant(int.from_bytes(read(op - 17), "big"), (3, 4, 7, 8) if class_literals else (3, 4, 8))
        elif op == 20:
            op, value = "constant", constant(int.from_bytes(read(2), "big"), (6,))
        elif op in (23, 25, 56, 58):
            op, value = ("load" if op < 56 else "store"), read(1)[0]
        elif 34 <= op <= 45 and not 38 <= op <= 41:
            op, value = "load", (op - 34) % 4
        elif 67 <= op <= 78 and not 71 <= op <= 74:
            op, value = "store", (op - 67) % 4
        elif op in (153, 167):
            op, value = ("ifeq" if op == 153 else "goto"), start + int.from_bytes(read(2), "big", signed=True)
        elif op == 192:
            op, value = "checkcast", constant(int.from_bytes(read(2), "big"), (7,))
        elif op in (178, 179, 180, 181, 182, 183, 184, 187):
            tags = (7,) if op == 187 else (9,) if op <= 181 else (10,)
            value = constant(int.from_bytes(read(2), "big"), tags)
            op = {178: "getstatic", 179: "putstatic", 180: "getfield", 181: "putfield",
                  182: "virtual", 183: "special", 184: "static", 187: "new"}[op]
        else:
            supported = {87: "pop", 89: "dup", 98: "add", 106: "multiply", 110: "divide", 141: "widen", 144: "narrow",
                         176: "areturn", 177: "return"}
            if op not in supported:
                raise ValueError(f"Unsupported Java model instruction 0x{op:02x} at {start}")
            op = supported[op]
        yield start, op, value
