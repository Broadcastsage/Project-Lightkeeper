# xref.py lib.so target_hex : rip-relative references to an address (any instruction whose disp32 ends right before next instr)
import sys, struct
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
f = open(sys.argv[1], 'rb'); e = ELFFile(f)
t = int(sys.argv[2], 16)
text = e.get_section_by_name('.text'); base = text['sh_addr']; data = text.data()
md = Cs(CS_ARCH_X86, CS_MODE_64)
for p in range(0, len(data) - 4):
    d = struct.unpack_from('<i', data, p)[0]
    for tail in (0, 1, 4):
        if base + p + 4 + tail + d == t:
            for back in range(2, 5):
                s = p - back
                ins = next(md.disasm(data[s:s + 16], base + s), None)
                if ins and ins.size == back + 4 + tail and 'rip' in ins.op_str:
                    print(hex(ins.address), ins.mnemonic, ins.op_str)
