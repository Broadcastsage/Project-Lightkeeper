# udpdump.py packets.pkl ip port [n]: UDP datagrams to/from ip:port, in time order
import pickle, struct, sys, datetime
pk = pickle.load(open(sys.argv[1], 'rb')); rip = bytes(map(int, sys.argv[2].split('.'))); rport = int(sys.argv[3])
n = int(sys.argv[4]) if len(sys.argv) > 4 else 60; skip = int(sys.argv[5]) if len(sys.argv) > 5 else 0
def ft(t): return (datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=t / 10)).strftime('%H:%M:%S.%f')[:-3]
rows = []
for t, ip in pk:
    if len(ip) < 28 or ip[9] != 17: continue
    sp, dp = struct.unpack_from('>HH', ip, 20)
    if ip[16:20] == rip and dp == rport: rows.append((t, 'out', sp, ip[28:]))
    elif ip[12:16] == rip and sp == rport: rows.append((t, 'in ', dp, ip[28:]))
rows.sort(key=lambda r: r[0])
for t, d, lp, pl in rows[skip:skip + n]:
    print(ft(t), d, lp, f'{len(pl):5}', pl[:64].hex())
