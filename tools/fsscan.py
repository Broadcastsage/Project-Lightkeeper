"""Disassemble executable segments and classify every fs-segment memory access.

Linear sweep over .text-like sections (sections are code-only in clang output, so this is reliable
enough for statistics). Writes a CSV of every fs access: offset,mnemonic,op_str,length.
"""
import sys, collections, csv
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_REG_FS, X86_OP_MEM

path, out_csv = sys.argv[1], sys.argv[2]
md = Cs(CS_ARCH_X86, CS_MODE_64)
md.detail = True
md.skipdata = True

kinds = collections.Counter()
rows = []
with open(path, 'rb') as f:
    elf = ELFFile(f)
    for sec in elf.iter_sections():
        if not (sec['sh_flags'] & 0x4) or sec['sh_type'] != 'SHT_PROGBITS':
            continue  # only SHF_EXECINSTR
        data = sec.data(); base = sec['sh_addr']
        print(f"scanning {sec.name} {base:#x} size={len(data):#x}", file=sys.stderr)
        for ins in md.disasm(data, base):
            if ins.id == 0 or b'\x64' not in ins.bytes[:4]:
                continue
            for op in ins.operands:
                if op.type == X86_OP_MEM and op.mem.segment == X86_REG_FS:
                    m = op.mem
                    key = (ins.mnemonic, 'base' if m.base else 'abs', m.disp if not m.base else 'reg')
                    kinds[key] += 1
                    rows.append((hex(ins.address), ins.mnemonic, ins.op_str, ins.size, ins.bytes.hex()))
                    break

with open(out_csv, 'w', newline='') as f:
    csv.writer(f).writerows([('addr', 'mnemonic', 'operands', 'size', 'bytes')] + rows)
print(f"total fs accesses: {len(rows)}")
for (mn, mode, disp), n in kinds.most_common(40):
    print(f"  {n:7}  {mn:8} {mode:4} disp={disp if isinstance(disp,str) else hex(disp)}")
