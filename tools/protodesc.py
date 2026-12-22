# protodesc.py lib.so name.proto [...]: finds serialized FileDescriptorProto blobs embedded in a
# binary (by their file name) and prints them back as .proto-like text: messages, fields, enums,
# services and methods. Pure Python, no protobuf package needed.
import re, sys

def varint(b, i):
    v = s = 0
    while True:
        c = b[i]; i += 1
        v |= (c & 0x7f) << s; s += 7
        if not c & 0x80: return v, i

def fields(b):
    """Yields (field_number, wire_type, value) of a protobuf message; raises on malformed data."""
    i = 0
    while i < len(b):
        key, i = varint(b, i); fn, wt = key >> 3, key & 7
        if fn == 0: raise ValueError('field 0')
        if wt == 0: v, i = varint(b, i)
        elif wt == 2:
            n, i = varint(b, i); v = b[i:i + n]
            if len(v) != n: raise ValueError('truncated')
            i += n
        elif wt == 1: v = b[i:i + 8]; i += 8
        elif wt == 5: v = b[i:i + 4]; i += 4
        else: raise ValueError(f'wire type {wt}')
        yield fn, wt, v

def msg_len(d, start):
    """Length of the longest well-formed FileDescriptorProto starting at start."""
    i = start; last_ok = start
    allowed = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12}
    while i < len(d):
        try:
            key, j = varint(d, i); fn, wt = key >> 3, key & 7
            if fn not in allowed or wt not in (0, 2): break
            if wt == 0: _, j = varint(d, j)
            else:
                n, j = varint(d, j)
                if n > 1 << 20: break
                j += n
            if j > len(d): break
            i = j; last_ok = i
        except IndexError:
            break
    return last_ok - start

TYPES = {1: 'double', 2: 'float', 3: 'int64', 4: 'uint64', 5: 'int32', 6: 'fixed64', 7: 'fixed32', 8: 'bool', 9: 'string',
         10: 'group', 11: 'message', 12: 'bytes', 13: 'uint32', 14: 'enum', 15: 'sfixed32', 16: 'sfixed64', 17: 'sint32', 18: 'sint64'}
LABEL = {1: 'optional', 2: 'required', 3: 'repeated'}

def show_enum(b, ind):
    name = ''; vals = []
    for fn, wt, v in fields(b):
        if fn == 1: name = v.decode()
        elif fn == 2:
            vn = vv = None
            for f2, _, x in fields(v):
                if f2 == 1: vn = x.decode()
                elif f2 == 2: vv = x if x < 1 << 63 else x - (1 << 64)
            vals.append((vn, vv))
    print(f'{ind}enum {name} {{ ' + ', '.join(f'{a} = {b_}' for a, b_ in vals) + ' }')

def show_msg(b, ind=''):
    name = ''; body = []
    for fn, wt, v in fields(b):
        if fn == 1: name = v.decode()
        elif fn == 2:
            f = {}
            for f2, _, x in fields(v): f[f2] = x
            t = f.get(6, b'').decode() or TYPES.get(f.get(5), '?')
            body.append(f'{ind}  {LABEL.get(f.get(4), "")} {t} {f.get(1, b"?").decode()} = {f.get(3)};')
        elif fn == 3: body.append(('msg', v))
        elif fn == 4: body.append(('enum', v))
    print(f'{ind}message {name} {{')
    for x in body:
        if isinstance(x, tuple):
            (show_msg if x[0] == 'msg' else show_enum)(x[1], ind + '  ')
        else: print(x)
    print(f'{ind}}}')

def show_file(b):
    for fn, wt, v in fields(b):
        if fn == 1: print(f'// file {v.decode()}')
        elif fn == 2: print(f'package {v.decode()};')
        elif fn == 3: print(f'import "{v.decode()}";')
        elif fn == 4: show_msg(v)
        elif fn == 5: show_enum(v, '')
        elif fn == 6:
            sname = ''; methods = []
            for f2, _, x in fields(v):
                if f2 == 1: sname = x.decode()
                elif f2 == 2:
                    m = {}
                    for f3, _, y in fields(x): m[f3] = y
                    methods.append(f'  rpc {m.get(1, b"?").decode()}({m.get(2, b"").decode()}) returns ({m.get(3, b"").decode()});')
            print(f'service {sname} {{'); print('\n'.join(methods)); print('}')

d = open(sys.argv[1], 'rb').read()
for nm in sys.argv[2:]:
    for m in re.finditer(re.escape(nm.encode()), d):
        s = m.start() - 2  # 0x0a, length byte, name
        if d[s] != 0x0a or d[s + 1] != len(nm): continue
        n = msg_len(d, s)
        print(f'\n// ===== {nm} at {s:#x}, {n} bytes')
        try: show_file(d[s:s + n])
        except Exception as e: print('// parse error', e)
