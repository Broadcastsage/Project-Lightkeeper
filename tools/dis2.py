# dis2.py lib.so start_hex len_hex : like dis.py but annotates rip-relative lea with the C string there (if printable)
import sys, re
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
f = open(sys.argv[1], 'rb'); e = ELFFile(f)
start = int(sys.argv[2], 16); n = int(sys.argv[3], 16)
segs = [s for s in e.iter_segments() if s['p_type'] == 'PT_LOAD']
def rd(a, k):
    for s in segs:
        if s['p_vaddr'] <= a < s['p_vaddr'] + s['p_filesz']:
            f.seek(s['p_offset'] + a - s['p_vaddr']); return f.read(k)
    return b''
md = Cs(CS_ARCH_X86, CS_MODE_64)
for i in md.disasm(rd(start, n), start):
    extra = ''
    m = re.search(r'\[rip ([+-]) (0x[0-9a-f]+)\]', i.op_str)
    if m:
        t = i.address + i.size + (int(m.group(2), 16) * (1 if m.group(1) == '+' else -1))
        b = rd(t, 80).split(b'\0')[0]
        if len(b) >= 3 and all(32 <= c < 127 for c in b): extra = '   ; "%s"' % b.decode()
        else: extra = '   ; %x' % t
    print(hex(i.address), i.mnemonic, i.op_str, extra)
