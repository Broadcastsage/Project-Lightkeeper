# memgrep.py PID needle [context_bytes]: search a running process's committed memory (read-only) for a byte string
import ctypes, ctypes.wintypes as w, sys
k = ctypes.WinDLL('kernel32', use_last_error=True)
class MBI(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_void_p), ('AllocationBase', ctypes.c_void_p), ('AllocationProtect', w.DWORD),
                ('PartitionId', w.WORD), ('RegionSize', ctypes.c_size_t), ('State', w.DWORD), ('Protect', w.DWORD), ('Type', w.DWORD)]
k.OpenProcess.restype = w.HANDLE
k.VirtualQueryEx.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.POINTER(MBI), ctypes.c_size_t]
k.ReadProcessMemory.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
pid = int(sys.argv[1]); needles = [n.encode() for n in sys.argv[2].split('|')]; ctx = int(sys.argv[3]) if len(sys.argv) > 3 else 600
h = k.OpenProcess(0x0410, False, pid)
addr = 0; m = MBI(); hits = 0
while k.VirtualQueryEx(h, ctypes.c_void_p(addr), ctypes.byref(m), ctypes.sizeof(m)) and hits < 12:
    base = m.BaseAddress or 0
    if m.State == 0x1000 and m.Protect & 0xEE and not m.Protect & 0x100 and m.RegionSize < 1 << 30:
        buf = ctypes.create_string_buffer(m.RegionSize); got = ctypes.c_size_t()
        if k.ReadProcessMemory(h, ctypes.c_void_p(base), buf, m.RegionSize, ctypes.byref(got)):
            data = buf.raw[:got.value]
            for nd in needles:
                p = data.find(nd)
                while p >= 0 and hits < 12:
                    hits += 1
                    seg = data[max(0, p - ctx):p + ctx]
                    print(f'== {nd.decode()} @ {base + p:x}')
                    print(' | '.join(s.decode('latin-1') for s in __import__('re').findall(rb'[\x20-\x7e]{3,}', seg)))
                    p = data.find(nd, p + 1)
    addr = base + m.RegionSize
