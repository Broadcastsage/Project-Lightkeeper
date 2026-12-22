"""List DT_NEEDED, imported symbols (grouped by library guess) and JNI exports of Android .so files."""
import sys, collections, json
from pathlib import Path
from elftools.elf.elffile import ELFFile
from elftools.elf.dynamic import DynamicSection

def analyze(path):
    with open(path, 'rb') as f:
        elf = ELFFile(f)
        needed, imports, exports = [], [], []
        for sec in elf.iter_sections():
            if isinstance(sec, DynamicSection):
                needed += [t.needed for t in sec.iter_tags() if t.entry.d_tag == 'DT_NEEDED']
        dynsym = elf.get_section_by_name('.dynsym')
        if dynsym:
            for s in dynsym.iter_symbols():
                if not s.name:
                    continue
                if s['st_shndx'] == 'SHN_UNDEF':
                    imports.append(s.name)
                elif s['st_info']['bind'] in ('STB_GLOBAL', 'STB_WEAK'):
                    exports.append(s.name)
        return dict(arch=elf['e_machine'], needed=needed, imports=sorted(set(imports)), exports=exports)

if __name__ == '__main__':
    out = {}
    for p in sys.argv[2:]:
        r = analyze(p)
        out[Path(p).name] = r
        jni = [e for e in r['exports'] if e.startswith('Java_') or e in ('JNI_OnLoad', 'ANativeActivity_onCreate', 'android_main')]
        print(f"== {Path(p).name}  [{r['arch']}]  imports={len(r['imports'])} exports={len(r['exports'])}")
        print("   NEEDED:", ', '.join(r['needed']))
        print("   JNI/entry:", len(jni), jni[:8])
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1))
