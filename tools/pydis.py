# pydis.py DUMP.json OPMAP.json PATTERN [--file]: disassembles the game's Python 3.11 code objects
# (from tools/pydump.py) with the opcode table rebuilt by tools/opmap.py. PATTERN matches the
# qualname (substring, '|' for several); with --file it matches the filename instead. Output looks
# like CPython's dis: offset, opcode, argument and what it refers to. Specialised instructions
# (functions the game already ran several times) show as their base opcode with a '*'.
import json, sys
args = [a for a in sys.argv[1:] if not a.startswith('--')]
dump, opmap, pattern = args[:3]
BY_FILE = '--file' in sys.argv
sys.stdout.reconfigure(encoding='utf-8')
M = json.load(open(opmap, encoding='utf-8'))
OPN = {int(k, 16): v for k, v in M['opnames'].items()}
BASE = {int(k, 16): int(v, 16) for k, v in M['base'].items()}
CACHES = {int(k, 16): v for k, v in M['caches'].items()}
C = json.load(open(dump, encoding='utf-8'))
BY_ADDR = {c['addr']: c for c in C}

NAME_OPS = {'LOAD_NAME', 'STORE_NAME', 'DELETE_NAME', 'LOAD_ATTR', 'STORE_ATTR', 'DELETE_ATTR', 'IMPORT_NAME',
            'IMPORT_FROM', 'LOAD_METHOD', 'STORE_GLOBAL', 'DELETE_GLOBAL'}
LOCAL_OPS = {'LOAD_FAST', 'STORE_FAST', 'DELETE_FAST', 'LOAD_CLOSURE', 'LOAD_DEREF', 'STORE_DEREF', 'DELETE_DEREF',
             'LOAD_CLASSDEREF', 'MAKE_CELL'}
FWD = {'JUMP_FORWARD', 'POP_JUMP_FORWARD_IF_FALSE', 'POP_JUMP_FORWARD_IF_TRUE', 'POP_JUMP_FORWARD_IF_NONE',
       'POP_JUMP_FORWARD_IF_NOT_NONE', 'JUMP_IF_FALSE_OR_POP', 'JUMP_IF_TRUE_OR_POP', 'FOR_ITER', 'SEND'}
BACK = {'JUMP_BACKWARD', 'JUMP_BACKWARD_NO_INTERRUPT', 'POP_JUMP_BACKWARD_IF_FALSE', 'POP_JUMP_BACKWARD_IF_TRUE',
        'POP_JUMP_BACKWARD_IF_NONE', 'POP_JUMP_BACKWARD_IF_NOT_NONE'}
CMP = ['<', '<=', '==', '!=', '>', '>=']
NB = ['+', '&', '//', '<<', '@', '*', '%', '|', '**', '>>', '-', '/', '^']
NB = NB + [o + '=' for o in NB]

def cval(v, depth=0):
    (k, x), = v.items()
    if k == 'str': return repr(x)
    if k in ('int', 'float', 'bool'): return repr(x)
    if k == 'none': return 'None'
    if k == 'ellipsis': return '...'
    if k == 'bytes': return f"b<{x}>" if x is not None else 'b<?>'
    if k == 'tuple': return '(' + ', '.join(cval(i, depth + 1) for i in x) + (',)' if len(x) == 1 else ')')
    if k == 'code':
        c = BY_ADDR.get(x); return f'<code {c["qualname"]}>' if c else '<code>'
    return f'<{k} {x}>'

def varint(b, i):
    v = b[i] & 63
    while b[i] & 64:
        i += 1; v = (v << 6) | (b[i] & 63)
    return v, i + 1

def disassemble(c):
    print(f'== {c["qualname"]}  ({c["filename"]}:{c["firstlineno"]})  args {c["argcount"]}, locals '
          f'{c["localsplusnames"]}, flags {c["flags"]:#x}, warmup {c["warmup"]}')
    b = bytes.fromhex(c['code'])
    jumps = set(); ext = 0; out = []
    i = 0
    while i < len(b):
        op, arg = b[i], b[i + 1] | ext
        name = OPN.get(op, f'<{op:#04x}>'); base = OPN.get(BASE.get(op, op), name).rstrip('*')
        nxt = i + 2 + 2 * CACHES.get(BASE.get(op, op), 0)
        if base == 'EXTENDED_ARG':
            ext = arg << 8; i = nxt; continue
        ext = 0
        note = ''
        try:
            if base == 'LOAD_CONST': note = cval(c['consts'][arg])
            elif base == 'LOAD_GLOBAL': note = ('NULL + ' if arg & 1 else '') + str(c['names'][arg >> 1])
            elif base in NAME_OPS: note = str(c['names'][arg])
            elif base in LOCAL_OPS: note = str(c['localsplusnames'][arg])
            elif base == 'COMPARE_OP': note = CMP[arg] if arg < 6 else str(arg)
            elif base == 'BINARY_OP': note = NB[arg] if arg < len(NB) else str(arg)
            elif base in FWD: t = i + 2 + 2 * arg; jumps.add(t); note = f'to {t}'
            elif base in BACK: t = i + 2 - 2 * arg; jumps.add(t); note = f'to {t}'
        except IndexError:
            note = '?'
        out.append((i, name, arg, note)); i = nxt
    for off, name, arg, note in out:
        print(f'  {">>" if off in jumps else "  "}{off:5} {name:28} {arg:<4} {note}')
    et = bytes.fromhex(c['exceptiontable'] or '')
    j = 0
    while j < len(et):
        start, j = varint(et, j); length, j = varint(et, j); target, j = varint(et, j); dl, j = varint(et, j)
        print(f'  except {2 * start}..{2 * (start + length)} -> {2 * target} depth {dl >> 1}{" lasti" if dl & 1 else ""}')

pats = pattern.split('|')
for c in C:
    key = c['filename'] if BY_FILE else c['qualname']
    if key and c['code'] and any(p in key for p in pats): disassemble(c)
