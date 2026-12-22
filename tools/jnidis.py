"""Disassemble exported JNI functions and annotate calls through the JNIEnv / JavaVM tables.

usage: jnidis.py <lib.so> <out.txt> <symbol-regex>
Shows which argument registers are read (rdi=env, rsi=this/class, rdx, rcx, r8, r9 = Java args) and
which JNI functions are called (call [reg+off] with off/8 = table index). Follows direct calls one level.
"""
import sys, re
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

JNI = ("r0 r1 r2 r3 GetVersion DefineClass FindClass FromReflectedMethod FromReflectedField ToReflectedMethod "
       "GetSuperclass IsAssignableFrom ToReflectedField Throw ThrowNew ExceptionOccurred ExceptionDescribe "
       "ExceptionClear FatalError PushLocalFrame PopLocalFrame NewGlobalRef DeleteGlobalRef DeleteLocalRef "
       "IsSameObject NewLocalRef EnsureLocalCapacity AllocObject NewObject NewObjectV NewObjectA GetObjectClass "
       "IsInstanceOf GetMethodID").split()
TYPES = "Object Boolean Byte Char Short Int Long Float Double Void".split()
for pre in ("Call", "CallNonvirtual"):
    for t in TYPES:
        JNI += [f"{pre}{t}Method", f"{pre}{t}MethodV", f"{pre}{t}MethodA"]
JNI += ["GetFieldID"] + [f"Get{t}Field" for t in TYPES[:9]] + [f"Set{t}Field" for t in TYPES[:9]] + ["GetStaticMethodID"]
for t in TYPES:
    JNI += [f"CallStatic{t}Method", f"CallStatic{t}MethodV", f"CallStatic{t}MethodA"]
JNI += ["GetStaticFieldID"] + [f"GetStatic{t}Field" for t in TYPES[:9]] + [f"SetStatic{t}Field" for t in TYPES[:9]]
JNI += ("NewString GetStringLength GetStringChars ReleaseStringChars NewStringUTF GetStringUTFLength "
        "GetStringUTFChars ReleaseStringUTFChars GetArrayLength NewObjectArray GetObjectArrayElement "
        "SetObjectArrayElement").split()
PT = "Boolean Byte Char Short Int Long Float Double".split()
JNI += [f"New{t}Array" for t in PT] + [f"Get{t}ArrayElements" for t in PT] + [f"Release{t}ArrayElements" for t in PT]
JNI += [f"Get{t}ArrayRegion" for t in PT] + [f"Set{t}ArrayRegion" for t in PT]
JNI += ("RegisterNatives UnregisterNatives MonitorEnter MonitorExit GetJavaVM GetStringRegion GetStringUTFRegion "
        "GetPrimitiveArrayCritical ReleasePrimitiveArrayCritical GetStringCritical ReleaseStringCritical "
        "NewWeakGlobalRef DeleteWeakGlobalRef ExceptionCheck NewDirectByteBuffer GetDirectBufferAddress "
        "GetDirectBufferCapacity GetObjectRefType").split()
assert JNI.index("GetMethodID") == 33 and JNI.index("GetStaticMethodID") == 113 and JNI.index("RegisterNatives") == 215, len(JNI)

lib, out, pat = sys.argv[1], sys.argv[2], re.compile(sys.argv[3])
f = open(lib, 'rb'); elf = ELFFile(f)
data = open(lib, 'rb').read()
syms = {}
by_addr = {}
for s in elf.get_section_by_name('.dynsym').iter_symbols():
    if s['st_shndx'] != 'SHN_UNDEF' and s['st_info']['type'] == 'STT_FUNC':
        syms[s.name] = s['st_value']; by_addr[s['st_value']] = s.name
plt = {}
relaplt = elf.get_section_by_name('.rela.plt'); dynsym = elf.get_section_by_name('.dynsym')
pltsec = elf.get_section_by_name('.plt')
for i, r in enumerate(relaplt.iter_relocations()):  # PLT entry i+1 (16 bytes each, after PLT0)
    plt[pltsec['sh_addr'] + 16 * (i + 1)] = dynsym.get_symbol(r['r_info_sym']).name
md = Cs(CS_ARCH_X86, CS_MODE_64)

def strat(addr):
    try:
        e = data.index(b'\0', addr)
        s = data[addr:e]
        if 2 <= len(s) < 200 and all(32 <= c < 127 for c in s): return s.decode()
    except ValueError: pass
    return None

def dis(addr, w, depth=0, seen=None, limit=260):
    seen = seen if seen is not None else set()
    if addr in seen: return
    seen.add(addr)
    ind = '    ' * (depth + 1)
    n = 0
    for ins in md.disasm(data[addr:addr + 6000], addr):
        n += 1
        note = ''
        m = re.search(r'qword ptr \[(r\w+) \+ (0x[0-9a-f]+)\]', ins.op_str)
        if ins.mnemonic == 'call' and m:
            idx = int(m.group(2), 16) // 8
            note = f'   ; JNIEnv->{JNI[idx]}' if idx < len(JNI) else ''
            if idx in (4, 5, 6, 7) and not note: note = f'   ; JavaVM idx {idx}'
        elif ins.mnemonic == 'lea' and 'rip' in ins.op_str:
            mm = re.search(r'\[rip ([+-]) (0x[0-9a-f]+)\]', ins.op_str)
            if mm:
                tgt = ins.address + ins.size + (int(mm.group(2), 16) * (1 if mm.group(1) == '+' else -1))
                s = strat(tgt)
                if s: note = f'   ; "{s}"'
        elif ins.mnemonic in ('call', 'jmp') and ins.op_str.startswith('0x'):
            tgt = int(ins.op_str, 16)
            name = plt.get(tgt) or by_addr.get(tgt)
            note = f'   ; {name}' if name else ''
        w.write(f'{ind}{ins.address:#x}: {ins.mnemonic} {ins.op_str}{note}\n')
        if ins.mnemonic == 'call' and ins.op_str.startswith('0x') and depth < 1:
            tgt = int(ins.op_str, 16)
            if tgt not in plt and data[tgt:tgt + 1] != b'':
                dis(tgt, w, depth + 1, seen, 120)
        if ins.mnemonic in ('ret', 'jmp') and not (ins.mnemonic == 'jmp' and ins.op_str.startswith('0x') and int(ins.op_str, 16) > ins.address and int(ins.op_str, 16) - ins.address < 0x400):
            if ins.mnemonic == 'ret' or n > 30: break
        if n >= limit: break

with open(out, 'w') as w:
    for name in sorted(n for n in syms if pat.search(n)):
        w.write(f'\n=== {name} @ {syms[name]:#x}\n')
        dis(syms[name], w)
print('ok')
