import struct
def _class_metadata_readable(data: bytes, symbols=None, *, methods=None) -> bool:
    """Validate structure and reference kinds and optionally collect method code.

    Deliberately limited to class-file versions through Java 25, the pinned
    preparer's major version. Newer/preview formats require separate evidence.
    """
    cursor = 0

    def take(n):
        nonlocal cursor
        if n < 0 or cursor + n > len(data):
            raise ValueError("truncated class")
        value = data[cursor:cursor + n]
        cursor += n
        return value

    def u2():
        return int.from_bytes(take(2), "big")

    try:
        if take(4) != b"\xca\xfe\xba\xbe":
            return False
        minor, major = u2(), u2()
        if not 45 <= major <= 69 or minor == 65535 or (major >= 56 and minor != 0):
            return False
        count = u2()
        if count < 2:
            return False
        pool = [None] * count
        index = 1
        while index < count:
            tag = take(1)[0]
            if tag == 1:
                # Modified UTF-8 is not ordinary UTF-8. Keep bytes: structural
                # validation needs no string decoding or interpretation.
                value = take(u2())
                if symbols is not None and len(symbols) < 4096 and len(value) <= 512:
                    if re.search(rb"Event|Listener|Render|Shader|Registr|Register|Mixin", value):
                        symbols.add(value.decode("utf-8", errors="replace"))
            elif tag in (3, 4):
                value = take(4)
            elif tag in (5, 6):
                value = take(8)
            elif tag in (7, 8, 16, 19, 20):
                value = u2()
            elif tag in (9, 10, 11, 12, 17, 18):
                value = (u2(), u2())
            elif tag == 15:
                value = (take(1)[0], u2())
            else:
                return False
            pool[index] = (tag, value)
            if tag in (5, 6):
                index += 1
                if index >= count:
                    return False
            index += 1

        def ref(index, tags):
            if not 0 < index < count or pool[index] is None or pool[index][0] not in tags:
                raise ValueError("invalid constant-pool reference")

        for entry in pool[1:]:
            if entry is None:
                continue
            tag, value = entry
            if tag in (7, 8, 16, 19, 20):
                ref(value, (1,))
            elif tag in (9, 10, 11):
                ref(value[0], (7,))
                ref(value[1], (12,))
            elif tag == 12:
                ref(value[0], (1,))
                ref(value[1], (1,))
            elif tag in (17, 18):
                ref(value[1], (12,))
            elif tag == 15:
                if not 1 <= value[0] <= 9:
                    return False
                ref(value[1], (9, 10, 11))

        def attributes(code=None):
            for _ in range(u2()):
                index = u2()
                ref(index, (1,))
                body = take(int.from_bytes(take(4), "big"))
                if code is not None and pool[index][1] == b"Code":
                    if code or len(body) < 12:
                        raise ValueError("invalid Code attribute")
                    length = int.from_bytes(body[4:8], "big")
                    if not 0 < length <= 65535 or length + 12 > len(body):
                        raise ValueError("invalid code length")
                    code.append(body[8:8 + length])

        u2()  # access_flags
        ref(u2(), (7,))
        super_class = u2()
        if super_class:
            ref(super_class, (7,))
        for _ in range(u2()):
            ref(u2(), (7,))
        collected = {}
        for collect in (False, methods is not None):  # fields, then methods
            for _ in range(u2()):
                u2()
                name, descriptor = u2(), u2()
                ref(name, (1,))
                ref(descriptor, (1,))
                code = [] if collect else None
                attributes(code)
                if code:
                    key = (pool[name][1], pool[descriptor][1])
                    if key in collected:
                        raise ValueError("duplicate method")
                    collected[key] = code[0]
        attributes()
        if cursor != len(data):
            return False
        if methods is not None:
            methods.update(pool=pool, code=collected)
        return True
    except (ValueError, IndexError, struct.error):
        return False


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
