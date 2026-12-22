# Disassembles a range of an ELF: dis.py lib.so start_hex length_hex  (annotates calls to imports via PLT name if known)
import sys
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
f = open(sys.argv[1], 'rb'); e = ELFFile(f)
start = int(sys.argv[2], 16); n = int(sys.argv[3], 16)
def rd(a, k):
    for s in e.iter_segments():
        if s['p_type'] == 'PT_LOAD' and s['p_vaddr'] <= a < s['p_vaddr'] + s['p_filesz']:
            f.seek(s['p_offset'] + a - s['p_vaddr']); return f.read(k)
# PLT stub -> import name, via .rela.plt order
plt = {}
relplt = e.get_section_by_name('.rela.plt'); dynsym = e.get_section_by_name('.dynsym')
pltsec = e.get_section_by_name('.plt')
if relplt and pltsec:
    for i, r in enumerate(relplt.iter_relocations()):
        plt[pltsec['sh_addr'] + 16 * (i + 1)] = dynsym.get_symbol(r['r_info_sym']).name
md = Cs(CS_ARCH_X86, CS_MODE_64)
for i in md.disasm(rd(start, n), start):
    extra = ''
    if i.mnemonic in ('call', 'jmp') and i.op_str.startswith('0x'):
        t = int(i.op_str, 16)
        if t in plt: extra = '   ; ' + plt[t]
    print(hex(i.address), i.mnemonic, i.op_str, extra)
