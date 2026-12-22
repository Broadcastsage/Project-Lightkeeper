# dexstr.py apk class_prefix [dex...]: for each class under the prefix, list the strings its methods load (const-string)
# Heuristic: scans each method's code units for const-string/const-string-jumbo opcodes (0x1a/0x1b).
import sys, zipfile, struct
sys.stdout.reconfigure(encoding="utf-8")
def uleb(d, p):
    r = s = 0
    while True:
        b = d[p]; p += 1; r |= (b & 0x7f) << s; s += 7
        if b < 0x80: return r, p
def load(d):
    sid_sz, sid_off, tid_sz, tid_off = struct.unpack_from('<4I', d, 0x38)
    mid_sz, mid_off = struct.unpack_from('<2I', d, 0x58)
    cd_sz, cd_off = struct.unpack_from('<2I', d, 0x60)
    def string(i):
        p = struct.unpack_from('<I', d, sid_off + 4 * i)[0]; _, p = uleb(d, p)
        return d[p:d.index(b'\0', p)].decode('utf-8', 'replace')
    def typ(i): return string(struct.unpack_from('<I', d, tid_off + 4 * i)[0])
    def meth(i):
        cls, proto, name = struct.unpack_from('<HHI', d, mid_off + 8 * i); return string(name)
    return sid_sz, cd_sz, cd_off, string, typ, meth
apk = zipfile.ZipFile(sys.argv[1]); pref = sys.argv[2]
for dn in sys.argv[3:]:
    d = apk.read(dn); nstr, cd_sz, cd_off, string, typ, meth = load(d)
    for c in range(cd_sz):
        cidx, _, sup, _, _, _, cdata, _ = struct.unpack_from('<8I', d, cd_off + 32 * c)
        name = typ(cidx)
        if not name.startswith(pref) or not cdata: continue
        p = cdata; sf, p = uleb(d, p); inf, p = uleb(d, p); dm, p = uleb(d, p); vm, p = uleb(d, p)
        for _ in range(sf + inf): _, p = uleb(d, p); _, p = uleb(d, p)
        out = []
        mi = 0
        for k in range(dm + vm):
            if k == dm: mi = 0
            diff, p = uleb(d, p); mi += diff; _, p = uleb(d, p); code, p = uleb(d, p)
            if not code: continue
            n = struct.unpack_from('<I', d, code + 12)[0]; ins = code + 16; ss = []
            for u in range(n):
                op = d[ins + 2 * u]
                if op == 0x1a and u + 1 < n:
                    i = struct.unpack_from('<H', d, ins + 2 * u + 2)[0]
                    if i < nstr: ss.append(string(i))
                elif op == 0x1b and u + 2 < n:
                    i = struct.unpack_from('<I', d, ins + 2 * u + 2)[0]
                    if i < nstr: ss.append(string(i))
            if ss: out.append(f'  {meth(mi)}: ' + ' | '.join(repr(s) for s in ss)[:1500])
        if out: print(f'== {name} ({dn})'); print('\n'.join(out))
