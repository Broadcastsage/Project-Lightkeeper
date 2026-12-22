# pymethods.py lib.so name [name...]: finds the PyMethodDef entries (ml_name, ml_meth) of native Python
# methods by name, through the R_X86_64_RELATIVE relocations of the method tables. Prints the C function.
import re, sys
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
f = open(sys.argv[1], 'rb'); e = ELFFile(f); d = open(sys.argv[1], 'rb').read()
def vaddr(off):
    for s in e.iter_segments():
        if s['p_type'] == 'PT_LOAD' and s['p_offset'] <= off < s['p_offset'] + s['p_filesz']:
            return s['p_vaddr'] + off - s['p_offset']
names = {}
for nm in sys.argv[2:]:
    for m in re.finditer(b'\x00' + re.escape(nm.encode()) + b'\x00', d):
        names[vaddr(m.start() + 1)] = nm
rel = {}
for sec in e.iter_sections():
    if isinstance(sec, RelocationSection):
        for r in sec.iter_relocations():
            if r['r_info_type'] == 8: rel[r['r_offset']] = r['r_addend']
for off, add in sorted(rel.items()):
    if add in names and off + 8 in rel:
        print(f'{names[add]}: PyMethodDef @ {off:#x} -> {rel[off + 8]:#x}')
