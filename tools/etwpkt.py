# etwpkt.py file.etl out.pkl: reads a pktmon .etl with the Windows ETW consumer API (which also
# decompresses compressed traces) and keeps the raw IPv4 packets of the PktMon packet events, without
# needing the pktmon formatter. Output: a pickle of (filetime, ip_packet_bytes), one per unique packet.
import ctypes, ctypes.wintypes as w, pickle, struct, sys

class GUID(ctypes.Structure):
    _fields_ = [('d1', ctypes.c_uint32), ('d2', ctypes.c_uint16), ('d3', ctypes.c_uint16), ('d4', ctypes.c_ubyte * 8)]
class EVENT_DESCRIPTOR(ctypes.Structure):
    _fields_ = [('Id', ctypes.c_uint16), ('Version', ctypes.c_ubyte), ('Channel', ctypes.c_ubyte), ('Level', ctypes.c_ubyte),
                ('Opcode', ctypes.c_ubyte), ('Task', ctypes.c_uint16), ('Keyword', ctypes.c_uint64)]
class EVENT_HEADER(ctypes.Structure):
    _fields_ = [('Size', ctypes.c_uint16), ('HeaderType', ctypes.c_uint16), ('Flags', ctypes.c_uint16), ('EventProperty', ctypes.c_uint16),
                ('ThreadId', ctypes.c_uint32), ('ProcessId', ctypes.c_uint32), ('TimeStamp', ctypes.c_int64), ('ProviderId', GUID),
                ('EventDescriptor', EVENT_DESCRIPTOR), ('ProcessorTime', ctypes.c_uint64), ('ActivityId', GUID)]
class EVENT_RECORD(ctypes.Structure):
    _fields_ = [('EventHeader', EVENT_HEADER), ('BufferContext', ctypes.c_uint32), ('ExtendedDataCount', ctypes.c_uint16),
                ('UserDataLength', ctypes.c_uint16), ('ExtendedData', ctypes.c_void_p), ('UserData', ctypes.c_void_p), ('UserContext', ctypes.c_void_p)]
class SYSTEMTIME(ctypes.Structure):
    _fields_ = [('f', ctypes.c_uint16 * 8)]
class TIME_ZONE_INFORMATION(ctypes.Structure):
    _fields_ = [('Bias', ctypes.c_long), ('StandardName', ctypes.c_wchar * 32), ('StandardDate', SYSTEMTIME), ('StandardBias', ctypes.c_long),
                ('DaylightName', ctypes.c_wchar * 32), ('DaylightDate', SYSTEMTIME), ('DaylightBias', ctypes.c_long)]
class TRACE_LOGFILE_HEADER(ctypes.Structure):
    _fields_ = [('BufferSize', ctypes.c_ulong), ('Version', ctypes.c_ulong), ('ProviderVersion', ctypes.c_ulong), ('NumberOfProcessors', ctypes.c_ulong),
                ('EndTime', ctypes.c_int64), ('TimerResolution', ctypes.c_ulong), ('MaximumFileSize', ctypes.c_ulong), ('LogFileMode', ctypes.c_ulong),
                ('BuffersWritten', ctypes.c_ulong), ('LogInstanceGuid', GUID), ('LoggerName', ctypes.c_void_p), ('LogFileName', ctypes.c_void_p),
                ('TimeZone', TIME_ZONE_INFORMATION), ('BootTime', ctypes.c_int64), ('PerfFreq', ctypes.c_int64), ('StartTime', ctypes.c_int64),
                ('ReservedFlags', ctypes.c_ulong), ('BuffersLost', ctypes.c_ulong)]
class EVENT_TRACE_HEADER(ctypes.Structure):
    _fields_ = [('raw', ctypes.c_ubyte * 48)]
class EVENT_TRACE(ctypes.Structure):
    _fields_ = [('Header', EVENT_TRACE_HEADER), ('InstanceId', ctypes.c_ulong), ('ParentInstanceId', ctypes.c_ulong), ('ParentGuid', GUID),
                ('MofData', ctypes.c_void_p), ('MofLength', ctypes.c_ulong), ('ClientContext', ctypes.c_ulong)]
CALLBACK = ctypes.WINFUNCTYPE(None, ctypes.POINTER(EVENT_RECORD))
BUFCB = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
class EVENT_TRACE_LOGFILEW(ctypes.Structure):
    _fields_ = [('LogFileName', ctypes.c_wchar_p), ('LoggerName', ctypes.c_wchar_p), ('CurrentTime', ctypes.c_int64), ('BuffersRead', ctypes.c_ulong),
                ('ProcessTraceMode', ctypes.c_ulong), ('CurrentEvent', EVENT_TRACE), ('LogfileHeader', TRACE_LOGFILE_HEADER),
                ('BufferCallback', BUFCB), ('BufferSize', ctypes.c_ulong), ('Filled', ctypes.c_ulong), ('EventsLost', ctypes.c_ulong),
                ('EventRecordCallback', CALLBACK), ('IsKernelTrace', ctypes.c_ulong), ('Context', ctypes.c_void_p)]

adv = ctypes.WinDLL('advapi32')
adv.OpenTraceW.restype = ctypes.c_uint64
adv.OpenTraceW.argtypes = [ctypes.POINTER(EVENT_TRACE_LOGFILEW)]
adv.ProcessTrace.argtypes = [ctypes.POINTER(ctypes.c_uint64), ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
adv.CloseTrace.argtypes = [ctypes.c_uint64]

PKTMON = (0x4d4f80d9, 0xc8bd, 0x4d73)
packets, seen, stats = [], set(), {'events': 0, 'pktmon': 0}
def on_event(rec):
    r = rec.contents; h = r.EventHeader
    stats['events'] += 1
    if (h.ProviderId.d1, h.ProviderId.d2, h.ProviderId.d3) != PKTMON or not r.UserDataLength: return
    stats['pktmon'] += 1
    ud = ctypes.string_at(r.UserData, r.UserDataLength)
    # The frame is at the end of the event; find the IPv4 header after an Ethernet type 0x0800.
    i = ud.find(b'\x08\x00\x45', 20)
    if i < 0: return
    ip = ud[i + 2:]
    if len(ip) < 20: return
    tot = struct.unpack_from('>H', ip, 2)[0]
    ip = ip[:tot]
    key = (ip[4:6], ip[12:20], ip[20:40], len(ip))
    if key in seen: return
    seen.add(key)
    packets.append((h.TimeStamp, ip))
cb = CALLBACK(on_event)
lf = EVENT_TRACE_LOGFILEW()
lf.LogFileName = sys.argv[1]
lf.ProcessTraceMode = 0x10000000  # PROCESS_TRACE_MODE_EVENT_RECORD
lf.EventRecordCallback = cb
hnd = adv.OpenTraceW(ctypes.byref(lf))
if hnd in (0xFFFFFFFFFFFFFFFF, 0x00000000FFFFFFFF):
    sys.exit(f'OpenTrace failed: {ctypes.GetLastError()}')
hh = ctypes.c_uint64(hnd)
rc = adv.ProcessTrace(ctypes.byref(hh), 1, None, None)
adv.CloseTrace(hnd)
pickle.dump(packets, open(sys.argv[2], 'wb'))
print(f'ProcessTrace rc={rc}; events {stats["events"]}, pktmon {stats["pktmon"]}, unique ipv4 packets {len(packets)}')
