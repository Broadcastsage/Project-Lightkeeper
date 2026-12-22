"""Print the ELF details the loader needs: segments, dynamic tags, relocation types, TLS and undefined symbol types."""
import sys, collections
from elftools.elf.elffile import ELFFile
from elftools.elf.dynamic import DynamicSection
from elftools.elf.relocation import RelocationSection

path = sys.argv[1]
with open(path, 'rb') as f:
    elf = ELFFile(f)
    print('== Program headers')
    for s in elf.iter_segments():
        h = s.header
        print(f"  {h.p_type:16} off={h.p_offset:#010x} vaddr={h.p_vaddr:#010x} filesz={h.p_filesz:#010x} memsz={h.p_memsz:#010x} flags={h.p_flags} align={h.p_align:#x}")
    print('== Dynamic tags')
    for sec in elf.iter_sections():
        if isinstance(sec, DynamicSection):
            for t in sec.iter_tags():
                if t.entry.d_tag not in ('DT_NEEDED',):
                    print(f"  {str(t.entry.d_tag):28} {t.entry.d_val:#x}")
    print('== Relocation sections / types')
    for sec in elf.iter_sections():
        if isinstance(sec, RelocationSection):
            c = collections.Counter()
            for r in sec.iter_relocations():
                c[r['r_info_type']] += 1
            print(f"  {sec.name:24} {sec['sh_type']:16} n={sum(c.values())}  types={dict(c)}")
        elif sec['sh_type'] not in ('SHT_PROGBITS', 'SHT_NOBITS', 'SHT_STRTAB', 'SHT_DYNSYM', 'SHT_SYMTAB', 'SHT_NOTE', 'SHT_NULL'):
            print(f"  [{sec['sh_type']}] {sec.name} size={sec['sh_size']:#x}")
    print('== Undefined symbol types')
    dynsym = elf.get_section_by_name('.dynsym')
    c = collections.Counter(); objs = []
    for s in dynsym.iter_symbols():
        if s.name and s['st_shndx'] == 'SHN_UNDEF':
            t = s['st_info']['type']; c[t] += 1
            if t in ('STT_OBJECT', 'STT_TLS'):
                objs.append(s.name)
    print('  ', dict(c))
    print('   data/TLS imports:', objs)
