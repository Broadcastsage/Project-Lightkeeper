# Finds direct calls/jumps (E8/E9 rel32) to the given addresses and names the nearest exported symbol.
import sys, re, bisect
from elftools.elf.elffile import ELFFile
path = sys.argv[1]; targets = {int(a, 16) for a in sys.argv[2:]}
f = open(path, 'rb'); elf = ELFFile(f)
syms = sorted((s['st_value'], s.name) for s in elf.get_section_by_name('.dynsym').iter_symbols() if s['st_value'] and s['st_info']['type'] == 'STT_FUNC')
addrs = [a for a, _ in syms]
def near(a):
    i = bisect.bisect_right(addrs, a) - 1
    return f"{syms[i][1]}+{a - syms[i][0]:#x}" if i >= 0 else "?"
for t in targets: print(hex(t), '=', near(t))
for seg in elf.iter_segments():
    if seg['p_type'] != 'PT_LOAD' or not (seg['p_flags'] & 1): continue
    data = seg.data(); base = seg['p_vaddr']
    for m in re.finditer(rb'[\xe8\xe9]', data):
        i = m.start()
        if i + 5 > len(data): break
        tgt = base + i + 5 + int.from_bytes(data[i+1:i+5], 'little', signed=True)
        if tgt in targets: print('  ', 'call' if data[i] == 0xe8 else 'jmp', hex(base + i), 'in', near(base + i))
