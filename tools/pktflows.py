# pktflows.py packets.pkl: flows (by remote ip:port and protocol) in a packet pickle from etwpkt.py
import pickle, struct, sys, collections, datetime
pk = pickle.load(open(sys.argv[1], 'rb'))
def ft(t): return datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=t / 10)
LOCAL = '192.168.'
fl = collections.defaultdict(lambda: [0, 0, 0, 0, None, None])
for t, ip in pk:
    if len(ip) < 24 or ip[9] not in (6, 17): continue
    src = '.'.join(map(str, ip[12:16])); dst = '.'.join(map(str, ip[16:20]))
    sp, dp = struct.unpack_from('>HH', ip, 20)
    pr = 'tcp' if ip[9] == 6 else 'udp'
    hl = (ip[0] & 15) * 4
    plen = len(ip) - hl - ((ip[hl + 12] >> 4) * 4 if pr == 'tcp' else 8)
    out = src.startswith(LOCAL)
    key = (pr, dst if out else src, dp if out else sp)
    f = fl[key]; f[0 if out else 1] += 1; f[2 if out else 3] += max(plen, 0)
    f[4] = min(f[4] or t, t); f[5] = max(f[5] or t, t)
for k, f in sorted(fl.items(), key=lambda x: -(x[1][2] + x[1][3]))[:30]:
    print(f'{k[0]} {k[1]}:{k[2]:<6} out {f[0]:5} pk {f[2]:8} B | in {f[1]:5} pk {f[3]:8} B | {ft(f[4]).strftime("%H:%M:%S")}-{ft(f[5]).strftime("%H:%M:%S")}')
