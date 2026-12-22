# Finds RIP-relative instructions (mov/lea/cmp, 7-byte forms) whose target is one of the given addresses.
import sys, re
from elftools.elf.elffile import ELFFile
path = sys.argv[1]; targets = {int(a, 16) for a in sys.argv[2:]}
f = open(path, 'rb'); elf = ELFFile(f)
for seg in elf.iter_segments():
    if seg['p_type'] != 'PT_LOAD' or not (seg['p_flags'] & 1): continue
    data = seg.data(); base = seg['p_vaddr']
    for m in re.finditer(rb'[\x48\x4c\x49\x4d]?[\x89\x8b\x8d\x39\x3b\xc7\x83\x80]([\x05\x0d\x15\x1d\x25\x2d\x35\x3d])', data):
        i = m.end()
        if i + 4 > len(data): continue
        disp = int.from_bytes(data[i:i+4], 'little', signed=True)
        extra = 0
        op = data[m.end()-2]
        if op == 0xc7: extra = 4
        elif op in (0x83, 0x80): extra = 1
        nxt = base + i + 4 + extra
        if nxt + disp in targets:
            print(hex(base + m.start()), data[m.start():i+4+extra].hex(), '->', hex(nxt + disp))
