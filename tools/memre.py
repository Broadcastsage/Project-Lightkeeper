# memre.py PID regex : unique regex matches (bytes) across a running process's readable private memory (read-only)
import ctypes, ctypes.wintypes as w, sys, re
k = ctypes.WinDLL('kernel32', use_last_error=True)
class MBI(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_void_p), ('AllocationBase', ctypes.c_void_p), ('AllocationProtect', w.DWORD),
                ('PartitionId', w.WORD), ('RegionSize', ctypes.c_size_t), ('State', w.DWORD), ('Protect', w.DWORD), ('Type', w.DWORD)]
k.OpenProcess.restype = w.HANDLE
k.VirtualQueryEx.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.POINTER(MBI), ctypes.c_size_t]
k.ReadProcessMemory.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
pid = int(sys.argv[1]); rx = re.compile(sys.argv[2].encode())
h = k.OpenProcess(0x0410, False, pid); addr = 0; m = MBI(); found = {}
while k.VirtualQueryEx(h, ctypes.c_void_p(addr), ctypes.byref(m), ctypes.sizeof(m)):
    base = m.BaseAddress or 0
    if m.State == 0x1000 and m.Type == 0x20000 and m.Protect & 0xEE and not m.Protect & 0x100 and m.RegionSize < 1 << 30:
        buf = ctypes.create_string_buffer(m.RegionSize); got = ctypes.c_size_t()
        if k.ReadProcessMemory(h, ctypes.c_void_p(base), buf, m.RegionSize, ctypes.byref(got)):
            for x in rx.findall(buf.raw[:got.value]): found[x] = found.get(x, 0) + 1
    addr = base + m.RegionSize
for x in sorted(found): print(x.decode('latin-1'))
