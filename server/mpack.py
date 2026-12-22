"""Minimal msgpack (the subset the game's RPC arguments use): None, bool, int, float, str, bytes,
list/tuple, dict. pack() writes str as msgpack str and bytes as bin; unpack() returns str for str."""
import struct


def pack(o):
    if o is None:
        return b"\xc0"
    if o is True:
        return b"\xc3"
    if o is False:
        return b"\xc2"
    if isinstance(o, int):
        if 0 <= o < 0x80:
            return bytes([o])
        if -32 <= o < 0:
            return struct.pack("b", o)
        if 0 <= o:
            for fmt, tag in (("B", 0xcc), ("H", 0xcd), ("I", 0xce), ("Q", 0xcf)):
                if o < 1 << (8 * struct.calcsize(fmt)):
                    return bytes([tag]) + struct.pack(">" + fmt, o)
        for fmt, tag in (("b", 0xd0), ("h", 0xd1), ("i", 0xd2), ("q", 0xd3)):
            lim = 1 << (8 * struct.calcsize(fmt) - 1)
            if -lim <= o < lim:
                return bytes([tag]) + struct.pack(">" + fmt, o)
        raise OverflowError(o)
    if isinstance(o, float):
        return b"\xcb" + struct.pack(">d", o)
    if isinstance(o, str):
        b = o.encode()
        n = len(b)
        if n < 32:
            return bytes([0xa0 | n]) + b
        if n < 256:
            return b"\xd9" + bytes([n]) + b
        if n < 65536:
            return b"\xda" + struct.pack(">H", n) + b
        return b"\xdb" + struct.pack(">I", n) + b
    if isinstance(o, (bytes, bytearray)):
        n = len(o)
        if n < 256:
            return b"\xc4" + bytes([n]) + bytes(o)
        if n < 65536:
            return b"\xc5" + struct.pack(">H", n) + bytes(o)
        return b"\xc6" + struct.pack(">I", n) + bytes(o)
    if isinstance(o, (list, tuple)):
        n = len(o)
        head = bytes([0x90 | n]) if n < 16 else b"\xdc" + struct.pack(">H", n) if n < 65536 else b"\xdd" + struct.pack(">I", n)
        return head + b"".join(pack(x) for x in o)
    if isinstance(o, dict):
        n = len(o)
        head = bytes([0x80 | n]) if n < 16 else b"\xde" + struct.pack(">H", n) if n < 65536 else b"\xdf" + struct.pack(">I", n)
        return head + b"".join(pack(k) + pack(v) for k, v in o.items())
    raise TypeError(type(o))


def unpack(b):
    o, i = _unpack(b, 0)
    return o


def unpack_all(b):
    """Every object in b, in order (a stream of concatenated msgpack values)."""
    out, i = [], 0
    while i < len(b):
        o, i = _unpack(b, i)
        out.append(o)
    return out


def _unpack(b, i):
    c = b[i]; i += 1
    if c < 0x80:
        return c, i
    if c >= 0xe0:
        return c - 0x100, i
    if 0x80 <= c <= 0x8f:
        return _map(b, i, c & 15)
    if 0x90 <= c <= 0x9f:
        return _arr(b, i, c & 15)
    if 0xa0 <= c <= 0xbf:
        n = c & 31
        return _str(b[i:i + n]), i + n
    if c == 0xc0:
        return None, i
    if c == 0xc2:
        return False, i
    if c == 0xc3:
        return True, i
    if c in (0xc4, 0xc5, 0xc6):
        w = {0xc4: 1, 0xc5: 2, 0xc6: 4}[c]
        n = int.from_bytes(b[i:i + w], "big"); i += w
        return bytes(b[i:i + n]), i + n
    if c in (0xc7, 0xc8, 0xc9):  # ext: (type, data)
        w = {0xc7: 1, 0xc8: 2, 0xc9: 4}[c]
        n = int.from_bytes(b[i:i + w], "big"); i += w
        return ("ext", b[i], bytes(b[i + 1:i + 1 + n])), i + 1 + n
    if c == 0xca:
        return struct.unpack(">f", b[i:i + 4])[0], i + 4
    if c == 0xcb:
        return struct.unpack(">d", b[i:i + 8])[0], i + 8
    if 0xcc <= c <= 0xcf:
        w = 1 << (c - 0xcc)
        return int.from_bytes(b[i:i + w], "big"), i + w
    if 0xd0 <= c <= 0xd3:
        w = 1 << (c - 0xd0)
        return int.from_bytes(b[i:i + w], "big", signed=True), i + w
    if 0xd4 <= c <= 0xd8:  # fixext 1/2/4/8/16
        n = 1 << (c - 0xd4)
        return ("ext", b[i], bytes(b[i + 1:i + 1 + n])), i + 1 + n
    if c in (0xd9, 0xda, 0xdb):
        w = {0xd9: 1, 0xda: 2, 0xdb: 4}[c]
        n = int.from_bytes(b[i:i + w], "big"); i += w
        return _str(b[i:i + n]), i + n
    if c in (0xdc, 0xdd):
        w = 2 if c == 0xdc else 4
        return _arr(b, i + w, int.from_bytes(b[i:i + w], "big"))
    if c in (0xde, 0xdf):
        w = 2 if c == 0xde else 4
        return _map(b, i + w, int.from_bytes(b[i:i + w], "big"))
    raise ValueError(f"msgpack byte {c:#x} at {i - 1}")


def _str(raw):
    try:
        return bytes(raw).decode()
    except UnicodeDecodeError:
        return bytes(raw)


def _arr(b, i, n):
    out = []
    for _ in range(n):
        o, i = _unpack(b, i)
        out.append(o)
    return out, i


def _map(b, i, n):
    out = {}
    for _ in range(n):
        k, i = _unpack(b, i)
        v, i = _unpack(b, i)
        out[k if not isinstance(k, list) else tuple(k)] = v
    return out, i
