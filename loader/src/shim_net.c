// Networking. The loader never contacts the official servers.
//  - Default: OFF. Every attempt is logged (with the host name) and fails cleanly.
//  - With --server PORT (M5): sockets are real Winsock sockets, but only loopback is reachable.
//    Every host name resolves to a private fake address 127.77.x.y (one per name). A TCP connection
//    to such an address goes to our local server emulator at 127.0.0.1:PORT, which first receives
//    one line "DRLOADER <host> <port>\n" saying what the game meant to reach. Other loopback
//    addresses are reached directly (the game gate we hand out). A TCP connection to a literal public
//    address (the client's own server list) is redirected the same way.
//  - UDP (the game gate is KCP over UDP): datagrams for a public IPv4 address or a fake address go to
//    the emulator's UDP port (the same PORT on 127.0.0.1) with a 6-byte prefix, the intended
//    destination (4 address bytes, 2 port bytes, network order). Replies carry the same prefix, which
//    is removed again and reported to the game as the sender. Anything else is refused, so even a
//    hard-coded official IP cannot be reached.
#include "common.h"
#include <winsock2.h>
#include <ws2tcpip.h>
#include <stdio.h>
#include <stdlib.h>

enum {
    L_EPIPE = 32, L_EMSGSIZE = 90, L_ENOPROTOOPT = 92,
    L_EAFNOSUPPORT = 97, L_EADDRINUSE = 98, L_EADDRNOTAVAIL = 99, L_ENETUNREACH = 101, L_ECONNABORTED = 103,
    L_ECONNRESET = 104, L_EISCONN = 106, L_ENOTCONN = 107, L_ECONNREFUSED = 111,
    L_EALREADY = 114, L_EINPROGRESS = 115, L_ENOTSOCK = 88,
};
enum { L_AF_UNSPEC = 0, L_AF_UNIX = 1, L_AF_INET = 2, L_AF_INET6 = 10 };
enum { L_EAI_NONAME = 8, L_EAI_FAMILY = 5, L_EAI_SERVICE = 9 };
#define L_SOCK_NONBLOCK 04000
#define L_O_NONBLOCK 04000

int g_net_server_port;  // 0 = networking disabled

int shim_fd_new_socket(uintptr_t s, int flags);
uintptr_t shim_fd_socket(int fd, int *flags);
int shim_fd_poll_bits(int fd);

static void net_log(const char *what, const char *detail) {
    static volatile long n;
    long k = InterlockedIncrement(&n);
    if (k <= 64 || !(k & (k - 1))) LOGW("network disabled: %s(%s) refused [#%ld]", what, detail ? detail : "", k);
}

static int errno_from_wsa(int w) {
    switch (w) {
    case WSAEWOULDBLOCK: return L_EAGAIN;
    case WSAEINPROGRESS: return L_EINPROGRESS;
    case WSAEALREADY: return L_EALREADY;
    case WSAECONNREFUSED: return L_ECONNREFUSED;
    case WSAECONNRESET: return L_ECONNRESET;
    case WSAECONNABORTED: return L_ECONNABORTED;
    case WSAENOTCONN: return L_ENOTCONN;
    case WSAEISCONN: return L_EISCONN;
    case WSAETIMEDOUT: return L_ETIMEDOUT;
    case WSAEADDRINUSE: return L_EADDRINUSE;
    case WSAEADDRNOTAVAIL: return L_EADDRNOTAVAIL;
    case WSAENETUNREACH: case WSAEHOSTUNREACH: return L_ENETUNREACH;
    case WSAESHUTDOWN: return L_EPIPE;
    case WSAEMSGSIZE: return L_EMSGSIZE;
    case WSAENOTSOCK: return L_ENOTSOCK;
    case WSAEINTR: return L_EINTR;
    case WSAENOPROTOOPT: return L_ENOPROTOOPT;
    case WSAEAFNOSUPPORT: return L_EAFNOSUPPORT;
    }
    return L_EINVAL;
}
static void set_wsa_errno(void) { SET_ERRNO(errno_from_wsa(WSAGetLastError())); }

static void wsa_init(void) {
    static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
    BOOL pending;
    if (InitOnceBeginInitialize(&once, 0, &pending, NULL) && pending) {
        WSADATA d;
        WSAStartup(MAKEWORD(2, 2), &d);
        InitOnceComplete(&once, 0, NULL);
    }
}

// ---- fake host addresses: 127.77.x.y, one per host name ----
#define MAX_HOSTS 1024
static char *g_hosts[MAX_HOSTS];
static int g_nhosts;
static SRWLOCK g_host_lock = SRWLOCK_INIT;
static uint32_t fake_ip_for(const char *host) {  // network byte order
    AcquireSRWLockExclusive(&g_host_lock);
    int i = 0;
    for (; i < g_nhosts; i++) if (!_stricmp(g_hosts[i], host)) break;
    if (i == g_nhosts && g_nhosts < MAX_HOSTS) {
        g_hosts[g_nhosts++] = _strdup(host);
        LOGI("net: %s -> 127.77.%d.%d (local server emulator)", host, (i + 1) >> 8, (i + 1) & 0xff);
    }
    ReleaseSRWLockExclusive(&g_host_lock);
    uint8_t b[4] = { 127, 77, (uint8_t)((i + 1) >> 8), (uint8_t)((i + 1) & 0xff) };
    uint32_t v;
    memcpy(&v, b, 4);
    return v;
}
static const char *host_for_fake_ip(const uint8_t *b) {
    int i = (b[2] << 8 | b[3]) - 1;
    const char *h = NULL;
    AcquireSRWLockShared(&g_host_lock);
    if (b[0] == 127 && b[1] == 77 && i >= 0 && i < g_nhosts) h = g_hosts[i];
    ReleaseSRWLockShared(&g_host_lock);
    return h;
}

// ---- sockaddr: bionic and Winsock layouts match except the AF_INET6 value ----
typedef union { struct sockaddr sa; struct sockaddr_in in; struct sockaddr_in6 in6; struct sockaddr_storage ss; } any_addr;
static int addr_from_linux(const void *a, uint32_t len, any_addr *out) {
    if (!a || len < 2) return -1;
    uint16_t fam;
    memcpy(&fam, a, 2);
    memset(out, 0, sizeof *out);
    if (fam == L_AF_INET && len >= sizeof(struct sockaddr_in)) {
        memcpy(&out->in, a, sizeof out->in);
        out->in.sin_family = AF_INET;
        return (int)sizeof out->in;
    }
    if (fam == L_AF_INET6 && len >= 28) {
        memcpy(&out->in6, a, 28);
        out->in6.sin6_family = AF_INET6;
        return (int)sizeof out->in6;
    }
    return -1;
}
static void addr_to_linux(const any_addr *in, int inlen, void *a, uint32_t *len) {
    if (!a || !len) return;
    uint8_t tmp[28] = { 0 };
    uint32_t n = 0;
    if (in->sa.sa_family == AF_INET) { memcpy(tmp, &in->in, 16); n = 16; tmp[0] = L_AF_INET; tmp[1] = 0; }
    else if (in->sa.sa_family == AF_INET6) { memcpy(tmp, &in->in6, 28); n = 28; tmp[0] = L_AF_INET6; tmp[1] = 0; }
    memcpy(a, tmp, *len < n ? *len : n);
    *len = n;
}
static bool is_loopback(const any_addr *a) {
    if (a->sa.sa_family == AF_INET) return ((const uint8_t *)&a->in.sin_addr)[0] == 127;
    if (a->sa.sa_family == AF_INET6) return IN6_IS_ADDR_LOOPBACK(&a->in6.sin6_addr);
    return false;
}
static void addr_str(const any_addr *a, char *out, size_t n) {
    char ip[64] = "?";
    if (a->sa.sa_family == AF_INET) inet_ntop(AF_INET, &a->in.sin_addr, ip, sizeof ip);
    else if (a->sa.sa_family == AF_INET6) inet_ntop(AF_INET6, &a->in6.sin6_addr, ip, sizeof ip);
    snprintf(out, n, "%s:%u", ip, ntohs(a->in.sin_port));
}
// Loopback-only policy for every destination the game uses (connect, sendto).
static bool allowed_dest(const any_addr *a, const char *what) {
    if (is_loopback(a)) return true;
    char s[96];
    addr_str(a, s, sizeof s);
    LOGW("net: %s to %s blocked (only the local server emulator is reachable)", what, s);
    SET_ERRNO(L_ENETUNREACH);
    return false;
}

// ---- UDP redirection to the emulator ----
// Per fd: whether the socket talks to the emulator (then every datagram carries the 6-byte prefix)
// and, for a connected socket, the destination the game connected to.
#define UDP_MAX_FD 4096
static struct { volatile long on; uint8_t peer[6]; } g_udp[UDP_MAX_FD];
static bool v4_mapped_public(const any_addr *a) {
    const uint8_t *b = a->in6.sin6_addr.s6_addr;
    static const uint8_t pre[12] = { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0xff, 0xff };
    return a->sa.sa_family == AF_INET6 && !memcmp(b, pre, 12) && b[12] != 127;
}
// Is this a destination we redirect (public IPv4, IPv4-mapped IPv6 or fake host)? Fills the prefix.
static bool udp_redirect_target(const any_addr *a, uint8_t pre[6]) {
    if (a->sa.sa_family == AF_INET) {
        const uint8_t *ip = (const uint8_t *)&a->in.sin_addr;
        if (ip[0] == 127 && !host_for_fake_ip(ip)) return false;  // real loopback: direct
        memcpy(pre, ip, 4);
        memcpy(pre + 4, &a->in.sin_port, 2);
        return true;
    }
    if (v4_mapped_public(a)) {
        memcpy(pre, a->in6.sin6_addr.s6_addr + 12, 4);
        memcpy(pre + 4, &a->in6.sin6_port, 2);
        return true;
    }
    return false;
}
// The emulator's UDP endpoint, in the socket's own family.
static int emu_udp_addr(int family, any_addr *out) {
    memset(out, 0, sizeof *out);
    if (family == AF_INET6) {
        out->in6.sin6_family = AF_INET6;
        out->in6.sin6_port = htons((u_short)g_net_server_port);
        out->in6.sin6_addr.s6_addr[10] = out->in6.sin6_addr.s6_addr[11] = 0xff;
        out->in6.sin6_addr.s6_addr[12] = 127;
        out->in6.sin6_addr.s6_addr[15] = 1;
        return (int)sizeof out->in6;
    }
    out->in.sin_family = AF_INET;
    out->in.sin_port = htons((u_short)g_net_server_port);
    out->in.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    return (int)sizeof out->in;
}
static void log_udp_redirect(int fd, const uint8_t pre[6], const char *how) {
    static volatile long logged;
    if (InterlockedIncrement(&logged) > 40) return;
    LOGI("net: udp fd %d %s %u.%u.%u.%u:%u (via server emulator)", fd, how, pre[0], pre[1], pre[2], pre[3], pre[4] << 8 | pre[5]);
}

// ---- socket fds ----
static SOCKET sock_of(int fd, int *flags) {
    uintptr_t s = shim_fd_socket(fd, flags);
    return s == (uintptr_t)-1 ? INVALID_SOCKET : (SOCKET)s;
}
// wait until the socket has one of the poll bits in want (blocking fds)
static bool wait_ready(SOCKET s, short want, int timeout_ms) {
    WSAPOLLFD p = { s, want, 0 };
    int r = WSAPoll(&p, 1, timeout_ms);
    return r > 0;
}

int64_t net_fd_read(uintptr_t s, void *buf, size_t n, bool nonblock) {
    for (;;) {
        int r = recv((SOCKET)s, buf, (int)(n > 0x7fffffff ? 0x7fffffff : n), 0);
        if (r >= 0) return r;
        int w = WSAGetLastError();
        if (w == WSAEWOULDBLOCK && !nonblock) { wait_ready((SOCKET)s, POLLRDNORM, -1); continue; }
        if (w == WSAECONNRESET || w == WSAECONNABORTED) return 0;  // reads as EOF
        SET_ERRNO(errno_from_wsa(w));
        return -1;
    }
}
int64_t net_fd_write(uintptr_t s, const void *buf, size_t n, bool nonblock) {
    for (;;) {
        int r = send((SOCKET)s, buf, (int)(n > 0x7fffffff ? 0x7fffffff : n), 0);
        if (r >= 0) return r;
        int w = WSAGetLastError();
        if (w == WSAEWOULDBLOCK && !nonblock) { wait_ready((SOCKET)s, POLLWRNORM, -1); continue; }
        SET_ERRNO(w == WSAECONNRESET || w == WSAECONNABORTED ? L_EPIPE : errno_from_wsa(w));
        return -1;
    }
}
int net_fd_ready(uintptr_t s) {
    WSAPOLLFD p = { (SOCKET)s, POLLRDNORM | POLLWRNORM, 0 };
    if (WSAPoll(&p, 1, 0) <= 0) return 0;
    int bits = 0;
    if (p.revents & (POLLRDNORM | POLLRDBAND)) bits |= 1;
    if (p.revents & POLLWRNORM) bits |= 4;
    if (p.revents & POLLERR) bits |= 8;
    if (p.revents & POLLHUP) bits |= 0x10 | 1;  // EOF is readable
    if (p.revents & POLLNVAL) bits |= 0x20;
    return bits;
}
void net_fd_close(uintptr_t s) { closesocket((SOCKET)s); }
int net_fd_ioctl(uintptr_t s, int req, uint64_t arg, int *flags) {
    if (req == 0x5421) {  // FIONBIO: the Winsock socket is always non-blocking; only the fd flag changes
        int on = arg ? *(int *)(uintptr_t)arg : 0;
        if (on) *flags |= L_O_NONBLOCK; else *flags &= ~L_O_NONBLOCK;
        return 0;
    }
    if (req == 0x541B) {  // FIONREAD
        u_long avail = 0;
        if (ioctlsocket((SOCKET)s, FIONREAD, &avail)) { set_wsa_errno(); return -1; }
        *(int *)(uintptr_t)arg = (int)avail;
        return 0;
    }
    SET_ERRNO(L_EINVAL);
    return -1;
}

static SYSV int sh_socket(int domain, int type, int proto) {
    if (!g_net_server_port) {
        char d[64];
        snprintf(d, sizeof d, "domain %d, type %d", domain, type & 0xf);
        net_log("socket", d);
        SET_ERRNO(L_EAFNOSUPPORT);
        return -1;
    }
    int af = domain == L_AF_INET ? AF_INET : domain == L_AF_INET6 ? AF_INET6 : -1;
    int st = type & 0xf;
    if (af < 0 || (st != SOCK_STREAM && st != SOCK_DGRAM)) {
        LOGD("socket(domain %d, type %d): unsupported", domain, st);
        SET_ERRNO(L_EAFNOSUPPORT);
        return -1;
    }
    wsa_init();
    SOCKET s = socket(af, st, proto);
    if (s == INVALID_SOCKET) { set_wsa_errno(); return -1; }
    u_long one = 1;
    ioctlsocket(s, FIONBIO, &one);
    int fd = shim_fd_new_socket((uintptr_t)s, (type & L_SOCK_NONBLOCK) ? L_O_NONBLOCK : 0);
    if (fd < 0) { closesocket(s); return -1; }
    if (fd < UDP_MAX_FD) g_udp[fd].on = 0;
    if (af == AF_INET6) {  // IPv4-mapped destinations (the emulator) must be reachable from v6 sockets
        DWORD off = 0;
        setsockopt(s, IPPROTO_IPV6, IPV6_V6ONLY, (const char *)&off, sizeof off);
    }
    LOGD("socket(%s, %s) = fd %d", af == AF_INET ? "inet" : "inet6", st == SOCK_STREAM ? "tcp" : "udp", fd);
    return fd;
}
static SYSV int sh_socketpair(int d, int t, int p, int sv[2]) { net_log("socketpair", NULL); SET_ERRNO(L_EAFNOSUPPORT); return -1; }

static SYSV int sh_connect(int fd, const void *a, uint32_t l) {
    if (!g_net_server_port) { net_log("connect", NULL); SET_ERRNO(L_ENETUNREACH); return -1; }
    {
        uint16_t fam = 0;
        if (a && l >= 2) memcpy(&fam, a, 2);
        LOGD("connect(fd %d, family %u, len %u)", fd, fam, l);
    }
    int flags;
    SOCKET s = sock_of(fd, &flags);
    if (s == INVALID_SOCKET) return -1;
    any_addr dst;
    int dlen = addr_from_linux(a, l, &dst);
    if (dlen < 0) { SET_ERRNO(L_EAFNOSUPPORT); return -1; }
    const char *host = dst.sa.sa_family == AF_INET ? host_for_fake_ip((const uint8_t *)&dst.in.sin_addr) : NULL;
    int type = 0, tl = sizeof type;
    getsockopt(s, SOL_SOCKET, SO_TYPE, (char *)&type, &tl);
    char ipname[64];
    if (!host && type == SOCK_STREAM && dst.sa.sa_family == AF_INET && !is_loopback(&dst)) {
        // A literal public address (the game servers come from the client's own server list).
        // It never leaves this machine: the emulator gets the connection and the intended ip:port.
        inet_ntop(AF_INET, &dst.in.sin_addr, ipname, sizeof ipname);
        host = ipname;
    }
    uint8_t pre[6];
    if (type == SOCK_DGRAM && fd < UDP_MAX_FD && udp_redirect_target(&dst, pre)) {
        // connected UDP socket: connect it to the emulator, remember where the game meant to go
        memcpy(g_udp[fd].peer, pre, 6);
        g_udp[fd].on = 1;
        log_udp_redirect(fd, pre, "connect ->");
        dlen = emu_udp_addr(dst.sa.sa_family, &dst);
        host = NULL;
    } else if (type == SOCK_DGRAM && fd < UDP_MAX_FD) {
        g_udp[fd].on = 0;
    }
    if (type == SOCK_STREAM && !host && !allowed_dest(&dst, "connection")) return -1;
    if (type != SOCK_STREAM && !allowed_dest(&dst, "udp connection")) return -1;
    if (host && type == SOCK_STREAM) {
        // A named host: connect to the emulator (loopback, immediate) and tell it the intended target.
        any_addr emu = { 0 };
        emu.in.sin_family = AF_INET;
        emu.in.sin_port = htons((u_short)g_net_server_port);
        emu.in.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        int r = connect(s, &emu.sa, sizeof emu.in);
        if (r && WSAGetLastError() != WSAEWOULDBLOCK) { set_wsa_errno(); return -1; }
        if (!wait_ready(s, POLLWRNORM, 3000)) { SET_ERRNO(L_ECONNREFUSED); return -1; }
        int err = 0, el = sizeof err;
        getsockopt(s, SOL_SOCKET, SO_ERROR, (char *)&err, &el);
        if (err) {
            LOGW("net: %s:%u -> server emulator on port %d not reachable (is it running?)", host, ntohs(dst.in.sin_port), g_net_server_port);
            SET_ERRNO(errno_from_wsa(err));
            return -1;
        }
        char line[600];
        int n = snprintf(line, sizeof line, "DRLOADER %s %u\n", host, ntohs(dst.in.sin_port));
        for (int off = 0; off < n;) {
            int k = send(s, line + off, n - off, 0);
            if (k > 0) off += k;
            else if (WSAGetLastError() == WSAEWOULDBLOCK) wait_ready(s, POLLWRNORM, 1000);
            else { set_wsa_errno(); return -1; }
        }
        LOGI("net: tcp fd %d -> %s:%u (via server emulator)", fd, host, ntohs(dst.in.sin_port));
        return 0;
    }
    int r = connect(s, &dst.sa, dlen);
    if (!r) return 0;
    int w = WSAGetLastError();
    if (w == WSAEWOULDBLOCK) {
        if (flags & L_O_NONBLOCK) { SET_ERRNO(L_EINPROGRESS); return -1; }
        wait_ready(s, POLLWRNORM, -1);
        int err = 0, el = sizeof err;
        getsockopt(s, SOL_SOCKET, SO_ERROR, (char *)&err, &el);
        if (err) { SET_ERRNO(errno_from_wsa(err)); return -1; }
        return 0;
    }
    SET_ERRNO(errno_from_wsa(w));
    return -1;
}
static SYSV int sh_bind(int fd, const void *a, uint32_t l) {
    LOGD("bind(fd %d, len %u)", fd, l);
    SOCKET s = sock_of(fd, NULL);
    if (s == INVALID_SOCKET) return -1;
    any_addr b;
    int bl = addr_from_linux(a, l, &b);
    if (bl < 0) { SET_ERRNO(L_EAFNOSUPPORT); return -1; }
    // never listen on real interfaces: any-address binds become loopback binds
    if (b.sa.sa_family == AF_INET && b.in.sin_addr.s_addr == htonl(INADDR_ANY)) b.in.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (b.sa.sa_family == AF_INET6 && IN6_IS_ADDR_UNSPECIFIED(&b.in6.sin6_addr)) b.in6.sin6_addr = in6addr_loopback;
    if (!is_loopback(&b)) { SET_ERRNO(L_EADDRNOTAVAIL); return -1; }
    if (bind(s, &b.sa, bl)) { set_wsa_errno(); return -1; }
    return 0;
}
static SYSV int sh_listen(int fd, int backlog) {
    SOCKET s = sock_of(fd, NULL);
    if (s == INVALID_SOCKET) return -1;
    if (listen(s, backlog)) { set_wsa_errno(); return -1; }
    return 0;
}
static SYSV int sh_accept4(int fd, void *a, uint32_t *l, int f) {
    int flags;
    SOCKET s = sock_of(fd, &flags);
    if (s == INVALID_SOCKET) return -1;
    for (;;) {
        any_addr peer;
        int pl = sizeof peer;
        SOCKET c = accept(s, &peer.sa, &pl);
        if (c != INVALID_SOCKET) {
            u_long one = 1;
            ioctlsocket(c, FIONBIO, &one);
            addr_to_linux(&peer, pl, a, l);
            return shim_fd_new_socket((uintptr_t)c, (f & L_SOCK_NONBLOCK) ? L_O_NONBLOCK : 0);
        }
        if (WSAGetLastError() == WSAEWOULDBLOCK && !(flags & L_O_NONBLOCK)) { wait_ready(s, POLLRDNORM, -1); continue; }
        set_wsa_errno();
        return -1;
    }
}
static SYSV int sh_accept(int fd, void *a, uint32_t *l) { return sh_accept4(fd, a, l, 0); }

// Linux MSG_* flags that matter: PEEK 2, DONTWAIT 0x40, OOB 1; NOSIGNAL 0x4000 has no meaning here.
static int64_t do_send(int fd, const void *b, size_t n, int f, const void *to, uint32_t tl) {
    int flags;
    SOCKET s = sock_of(fd, &flags);
    if (s == INVALID_SOCKET) return -1;
    any_addr dst;
    int dl = 0;
    const uint8_t *pre = NULL;  // the emulator prefix, when redirected
    uint8_t pre_to[6];
    if (to) {
        dl = addr_from_linux(to, tl, &dst);
        if (dl < 0) { SET_ERRNO(L_EAFNOSUPPORT); return -1; }
        if (fd < UDP_MAX_FD && udp_redirect_target(&dst, pre_to)) {
            if (!g_udp[fd].on) log_udp_redirect(fd, pre_to, "sendto");
            g_udp[fd].on = 1;
            pre = pre_to;
            dl = emu_udp_addr(dst.sa.sa_family, &dst);
        } else if (!allowed_dest(&dst, "datagram")) return -1;
    } else if (fd < UDP_MAX_FD && g_udp[fd].on) {
        pre = g_udp[fd].peer;
    }
    const void *out = b;
    size_t outn = n;
    char stackbuf[2048];
    char *heap = NULL;
    if (pre) {
        char *p = n + 6 <= sizeof stackbuf ? stackbuf : (heap = malloc(n + 6));
        if (!p) { SET_ERRNO(L_EMSGSIZE); return -1; }
        memcpy(p, pre, 6);
        memcpy(p + 6, b, n);
        out = p;
        outn = n + 6;
    }
    bool nb = (flags & L_O_NONBLOCK) || (f & 0x40);
    for (;;) {
        int r = to ? sendto(s, out, (int)outn, f & 1, &dst.sa, dl) : send(s, out, (int)outn, f & 1);
        if (r >= 0) { free(heap); return pre ? (r >= 6 ? r - 6 : 0) : r; }
        int w = WSAGetLastError();
        if (w == WSAEWOULDBLOCK && !nb) { wait_ready(s, POLLWRNORM, -1); continue; }
        free(heap);
        SET_ERRNO(w == WSAECONNRESET || w == WSAECONNABORTED ? L_EPIPE : errno_from_wsa(w));
        return -1;
    }
}
static int64_t do_recv(int fd, void *b, size_t n, int f, void *from, uint32_t *fl) {
    int flags;
    SOCKET s = sock_of(fd, &flags);
    if (s == INVALID_SOCKET) return -1;
    bool nb = (flags & L_O_NONBLOCK) || (f & 0x40);
    bool red = fd < UDP_MAX_FD && g_udp[fd].on;
    for (;;) {
        any_addr src;
        int sl = sizeof src;
        if (red) {  // datagram from the emulator: strip the prefix, report it as the sender
            char stackbuf[2048];
            char *p = n + 6 <= sizeof stackbuf ? stackbuf : malloc(n + 6);
            if (!p) { SET_ERRNO(L_EMSGSIZE); return -1; }
            int r = recvfrom(s, p, (int)(n + 6), f & 3, &src.sa, &sl);
            if (r >= 6) {
                int k = r - 6;
                memcpy(b, p + 6, k);
                if (from) {
                    any_addr peer;
                    memset(&peer, 0, sizeof peer);
                    if (src.sa.sa_family == AF_INET6) {
                        peer.in6.sin6_family = AF_INET6;
                        peer.in6.sin6_addr.s6_addr[10] = peer.in6.sin6_addr.s6_addr[11] = 0xff;
                        memcpy(peer.in6.sin6_addr.s6_addr + 12, p, 4);
                        memcpy(&peer.in6.sin6_port, p + 4, 2);
                        sl = sizeof peer.in6;
                    } else {
                        peer.in.sin_family = AF_INET;
                        memcpy(&peer.in.sin_addr, p, 4);
                        memcpy(&peer.in.sin_port, p + 4, 2);
                        sl = sizeof peer.in;
                    }
                    addr_to_linux(&peer, sl, from, fl);
                }
                if (p != stackbuf) free(p);
                return k;
            }
            if (p != stackbuf) free(p);
            if (r >= 0) continue;  // runt datagram: drop
        } else {
            int r = from ? recvfrom(s, b, (int)n, f & 3, &src.sa, &sl) : recv(s, b, (int)n, f & 3);
            if (r >= 0) {
                if (from) addr_to_linux(&src, sl, from, fl);
                return r;
            }
        }
        int w = WSAGetLastError();
        if (w == WSAEWOULDBLOCK && !nb) { wait_ready(s, POLLRDNORM, -1); continue; }
        if (w == WSAECONNRESET && (from || red)) {  // UDP: ICMP port unreachable from an earlier send
            if (nb) { SET_ERRNO(L_EAGAIN); return -1; }
            continue;
        }
        if ((w == WSAECONNRESET || w == WSAECONNABORTED) && !from) return 0;
        if (w == WSAEMSGSIZE) return (int64_t)n;  // datagram truncated: Linux returns the truncated size
        SET_ERRNO(errno_from_wsa(w));
        return -1;
    }
}
static SYSV int64_t sh_send(int fd, const void *b, size_t n, int f) { return do_send(fd, b, n, f, NULL, 0); }
static SYSV int64_t sh_recv(int fd, void *b, size_t n, int f) { return do_recv(fd, b, n, f, NULL, NULL); }
static SYSV int64_t sh_sendto(int fd, const void *b, size_t n, int f, const void *a, uint32_t l) { return do_send(fd, b, n, f, a, l); }
static SYSV int64_t sh_recvfrom(int fd, void *b, size_t n, int f, void *a, uint32_t *l) { return do_recv(fd, b, n, f, a, l); }

typedef struct { void *base; size_t len; } l_iovec;
typedef struct { void *name; uint32_t namelen; l_iovec *iov; size_t iovlen; void *control; size_t controllen; int flags; } l_msghdr;
static SYSV int64_t sh_sendmsg(int fd, const l_msghdr *m, int f) {
    size_t total = 0;
    for (size_t i = 0; i < m->iovlen; i++) total += m->iov[i].len;
    char *buf = malloc(total ? total : 1);
    size_t off = 0;
    for (size_t i = 0; i < m->iovlen; i++) { memcpy(buf + off, m->iov[i].base, m->iov[i].len); off += m->iov[i].len; }
    int64_t r = do_send(fd, buf, total, f, m->name, m->namelen);
    free(buf);
    return r;
}
static SYSV int64_t sh_recvmsg(int fd, l_msghdr *m, int f) {
    size_t total = 0;
    for (size_t i = 0; i < m->iovlen; i++) total += m->iov[i].len;
    char *buf = malloc(total ? total : 1);
    int64_t r = do_recv(fd, buf, total, f, m->name, m->name ? &m->namelen : NULL);
    if (r > 0) {
        size_t off = 0;
        for (size_t i = 0; i < m->iovlen && off < (size_t)r; i++) {
            size_t k = m->iov[i].len < (size_t)r - off ? m->iov[i].len : (size_t)r - off;
            memcpy(m->iov[i].base, buf + off, k);
            off += k;
        }
    }
    m->controllen = 0;
    m->flags = 0;
    free(buf);
    return r;
}

// Linux SOL_SOCKET (1) option numbers -> Winsock
static int map_sockopt(int lv, int o, int *wlv, int *wo) {
    if (lv == 1) {
        *wlv = SOL_SOCKET;
        switch (o) {
        case 2: *wo = SO_REUSEADDR; return 0;
        case 3: *wo = SO_TYPE; return 0;
        case 4: *wo = SO_ERROR; return 0;
        case 6: *wo = SO_BROADCAST; return 0;
        case 7: *wo = SO_SNDBUF; return 0;
        case 8: *wo = SO_RCVBUF; return 0;
        case 9: *wo = SO_KEEPALIVE; return 0;
        case 13: *wo = SO_LINGER; return 0;
        }
        return -1;
    }
    if (lv == 6 && o == 1) { *wlv = IPPROTO_TCP; *wo = TCP_NODELAY; return 0; }
    return -1;
}
static SYSV int sh_setsockopt(int fd, int lv, int o, const void *v, uint32_t l) {
    SOCKET s = sock_of(fd, NULL);
    if (s == INVALID_SOCKET) return -1;
    int wlv, wo;
    if (map_sockopt(lv, o, &wlv, &wo)) { LOGD("setsockopt(fd %d, %d, %d): ignored", fd, lv, o); return 0; }  // timeouts, priorities, TOS...
    int r;
    if (wo == SO_LINGER) {
        struct linger lg = { (u_short)((const int *)v)[0], (u_short)((const int *)v)[1] };
        r = setsockopt(s, wlv, wo, (const char *)&lg, sizeof lg);
    } else
        r = setsockopt(s, wlv, wo, v, (int)l);
    if (r) { LOGD("setsockopt(fd %d, %d, %d, len %u) failed: wsa %d", fd, lv, o, l, WSAGetLastError()); set_wsa_errno(); return -1; }
    return 0;
}
static SYSV int sh_getsockopt(int fd, int lv, int o, void *v, uint32_t *l) {
    SOCKET s = sock_of(fd, NULL);
    if (s == INVALID_SOCKET) return -1;
    int wlv, wo;
    if (map_sockopt(lv, o, &wlv, &wo)) {
        if (v && l && *l >= 4) { memset(v, 0, 4); *l = 4; }
        return 0;
    }
    int val = 0, vl = sizeof val;
    if (getsockopt(s, wlv, wo, (char *)&val, &vl)) { set_wsa_errno(); return -1; }
    if (wo == SO_ERROR) val = val ? errno_from_wsa(val) : 0;
    if (wo == SO_TYPE) val = val == SOCK_STREAM ? 1 : 2;
    if (v && l && *l >= 4) { memcpy(v, &val, 4); *l = 4; }
    return 0;
}
static SYSV int sh_getsockname(int fd, void *a, uint32_t *l) {
    SOCKET s = sock_of(fd, NULL);
    if (s == INVALID_SOCKET) return -1;
    any_addr x;
    int xl = sizeof x;
    if (getsockname(s, &x.sa, &xl)) { set_wsa_errno(); return -1; }
    addr_to_linux(&x, xl, a, l);
    return 0;
}
static SYSV int sh_getpeername(int fd, void *a, uint32_t *l) {
    SOCKET s = sock_of(fd, NULL);
    if (s == INVALID_SOCKET) return -1;
    any_addr x;
    int xl = sizeof x;
    if (getpeername(s, &x.sa, &xl)) { set_wsa_errno(); return -1; }
    addr_to_linux(&x, xl, a, l);
    return 0;
}
static SYSV int sh_shutdown(int fd, int how) {
    SOCKET s = sock_of(fd, NULL);
    if (s == INVALID_SOCKET) return -1;
    return shutdown(s, how) ? (set_wsa_errno(), -1) : 0;
}
// select over our fds (bionic fd_set: 1024-bit array of longs)
static SYSV int sh_select(int n, uint64_t *r, uint64_t *w, uint64_t *e, int64_t *tv) {
    uint64_t want_r[16] = { 0 }, want_w[16] = { 0 }, want_e[16] = { 0 };
    if (n > 1024) n = 1024;
    if (r) memcpy(want_r, r, (size_t)(n + 63) / 64 * 8);
    if (w) memcpy(want_w, w, (size_t)(n + 63) / 64 * 8);
    if (e) memcpy(want_e, e, (size_t)(n + 63) / 64 * 8);
    ULONGLONG deadline = tv ? GetTickCount64() + (ULONGLONG)(tv[0] * 1000 + tv[1] / 1000) : 0;
    for (;;) {
        int ready = 0;
        for (int fd = 0; fd < n; fd++) {
            uint64_t bit = 1ull << (fd & 63);
            int word = fd >> 6;
            if (!((want_r[word] | want_w[word] | want_e[word]) & bit)) continue;
            int bits = shim_fd_poll_bits(fd);
            if (bits & 0x20) { SET_ERRNO(L_EBADF); return -1; }
            if (r) { if ((want_r[word] & bit) && (bits & (1 | 0x10))) { r[word] |= bit; ready++; } else r[word] &= ~bit; }
            if (w) { if ((want_w[word] & bit) && (bits & (4 | 8))) { w[word] |= bit; ready++; } else w[word] &= ~bit; }
            if (e) { if ((want_e[word] & bit) && (bits & 8)) { e[word] |= bit; ready++; } else e[word] &= ~bit; }
        }
        if (ready || (tv && GetTickCount64() >= deadline)) return ready;
        Sleep(1);
    }
}

// ---- name resolution: every name maps to the local emulator; nothing is looked up for real ----
static bool parse_v4(const char *s, uint8_t out[4]);
typedef struct l_addrinfo {  // bionic layout (BSD order: canonname before addr)
    int flags, family, socktype, protocol;
    uint32_t addrlen;
    char *canonname;
    void *addr;
    struct l_addrinfo *next;
} l_addrinfo;
static SYSV int sh_getaddrinfo(const char *node, const char *service, const l_addrinfo *hints, l_addrinfo **res) {
    char d[512];
    snprintf(d, sizeof d, "%s%s%s", node ? node : "(null)", service ? ":" : "", service ? service : "");
    if (res) *res = NULL;
    if (!g_net_server_port) { net_log("getaddrinfo", d); return L_EAI_NONAME; }
    int fam = hints ? hints->family : 0;
    if (fam != L_AF_UNSPEC && fam != L_AF_INET) return L_EAI_FAMILY;  // IPv4 only: the game falls back
    uint16_t port = 0;
    if (service) {
        char *end;
        long p = strtol(service, &end, 10);
        if (*end) {
            if (!strcmp(service, "https")) p = 443;
            else if (!strcmp(service, "http")) p = 80;
            else return L_EAI_SERVICE;
        }
        port = (uint16_t)p;
    }
    uint8_t ip[4];
    uint32_t v;
    if (!node || (hints && (hints->flags & 1 /* AI_PASSIVE */) && !node)) { uint8_t lo[4] = { 127, 0, 0, 1 }; memcpy(&v, lo, 4); }
    else if (parse_v4(node, ip)) memcpy(&v, ip, 4);  // literal: kept as is (connect() enforces loopback)
    else if (!_stricmp(node, "localhost")) { uint8_t lo[4] = { 127, 0, 0, 1 }; memcpy(&v, lo, 4); }
    else v = fake_ip_for(node);
    static const int types[2][2] = { { 1, 6 }, { 2, 17 } };  // stream/tcp, dgram/udp
    l_addrinfo *head = NULL, **tail = &head;
    for (int i = 0; i < 2; i++) {
        if (hints && hints->socktype && hints->socktype != types[i][0]) continue;
        l_addrinfo *ai = calloc(1, sizeof *ai + 16);
        uint8_t *sa = (uint8_t *)(ai + 1);
        sa[0] = L_AF_INET;
        sa[2] = (uint8_t)(port >> 8);
        sa[3] = (uint8_t)port;
        memcpy(sa + 4, &v, 4);
        ai->family = L_AF_INET;
        ai->socktype = types[i][0];
        ai->protocol = types[i][1];
        ai->addrlen = 16;
        ai->addr = sa;
        if (hints && (hints->flags & 2 /* AI_CANONNAME */) && node) ai->canonname = _strdup(node);
        *tail = ai;
        tail = &ai->next;
    }
    *res = head;
    LOGD("getaddrinfo(%s) -> local emulator", d);
    return 0;
}
static SYSV void sh_freeaddrinfo(l_addrinfo *r) {
    while (r) {
        l_addrinfo *n = r->next;
        free(r->canonname);
        free(r);
        r = n;
    }
}
static SYSV const char *sh_gai_strerror(int e) { return g_net_server_port ? "name resolution failed" : "network disabled in drloader"; }
static SYSV int sh_getnameinfo(const void *a, uint32_t l, char *h, uint32_t hl, char *s, uint32_t sl, int f) {
    any_addr x;
    if (addr_from_linux(a, l, &x) < 0) return L_EAI_FAMILY;
    if (h && hl) {
        const char *name = x.sa.sa_family == AF_INET && !(f & 1 /* NI_NUMERICHOST */) ? host_for_fake_ip((const uint8_t *)&x.in.sin_addr) : NULL;
        if (name) snprintf(h, hl, "%s", name);
        else if (x.sa.sa_family == AF_INET) inet_ntop(AF_INET, &x.in.sin_addr, h, hl);
        else inet_ntop(AF_INET6, &x.in6.sin6_addr, h, hl);
    }
    if (s && sl) snprintf(s, sl, "%u", ntohs(x.in.sin_port));
    return 0;
}
static int g_h_errno;
typedef struct { char *name; char **aliases; int addrtype, length; char **addr_list; } l_hostent;
static SYSV l_hostent *sh_gethostbyname(const char *name) {
    if (!g_net_server_port) { net_log("gethostbyname", name); g_h_errno = 1; return NULL; }
    static _Thread_local l_hostent he;
    static _Thread_local char hname[256], *aliases[1], *list[2];
    static _Thread_local uint32_t addr;
    uint8_t ip[4];
    if (parse_v4(name, ip)) memcpy(&addr, ip, 4);
    else if (!_stricmp(name, "localhost")) { uint8_t lo[4] = { 127, 0, 0, 1 }; memcpy(&addr, lo, 4); }
    else addr = fake_ip_for(name);
    snprintf(hname, sizeof hname, "%s", name);
    aliases[0] = NULL;
    list[0] = (char *)&addr;
    list[1] = NULL;
    he = (l_hostent){ hname, aliases, L_AF_INET, 4, list };
    return &he;
}
static SYSV void *sh_gethostbyaddr(const void *a, uint32_t l, int t) { net_log("gethostbyaddr", NULL); g_h_errno = 1; return NULL; }
static SYSV int *sh___get_h_errno(void) { return &g_h_errno; }
static SYSV const char *sh_hstrerror(int e) { return g_net_server_port ? "host not found" : "network disabled in drloader"; }
static SYSV void *sh_getservbyname(const char *n, const char *p) { return NULL; }
static SYSV void *sh_getservbyport(int port, const char *p) { return NULL; }
static SYSV void *sh_getprotobyname(const char *n) { return NULL; }
static SYSV unsigned sh_if_nametoindex(const char *n) { return 0; }
static SYSV char *sh_if_indextoname(unsigned i, char *buf) { return NULL; }

// Pure address conversions work normally.
static bool parse_v4(const char *s, uint8_t out[4]) {
    unsigned a, b, c, d;
    char tail;
    if (sscanf(s, "%u.%u.%u.%u%c", &a, &b, &c, &d, &tail) != 4 || a > 255 || b > 255 || c > 255 || d > 255) return false;
    out[0] = (uint8_t)a; out[1] = (uint8_t)b; out[2] = (uint8_t)c; out[3] = (uint8_t)d;
    return true;
}
static SYSV int sh_inet_pton(int af, const char *src, void *dst) {
    if (af == L_AF_INET) return parse_v4(src, dst) ? 1 : 0;
    if (af == L_AF_INET6) return InetPtonA(AF_INET6, src, dst) == 1 ? 1 : 0;
    SET_ERRNO(L_EAFNOSUPPORT);
    return -1;
}
static SYSV const char *sh_inet_ntop(int af, const void *src, char *dst, uint32_t size) {
    if (af == L_AF_INET) {
        const uint8_t *b = src;
        snprintf(dst, size, "%u.%u.%u.%u", b[0], b[1], b[2], b[3]);
        return dst;
    }
    if (af == L_AF_INET6) return InetNtopA(AF_INET6, src, dst, size);
    SET_ERRNO(L_EAFNOSUPPORT);
    return NULL;
}
static SYSV uint32_t sh_inet_addr(const char *s) {
    uint8_t b[4];
    if (!parse_v4(s, b)) return 0xffffffffu;
    uint32_t v;
    memcpy(&v, b, 4);
    return v;
}
static SYSV int sh_inet_aton(const char *s, uint32_t *out) {
    uint8_t b[4];
    if (!parse_v4(s, b)) return 0;
    memcpy(out, b, 4);
    return 1;
}
static SYSV char *sh_inet_ntoa(uint32_t a) {
    static _Thread_local char buf[16];
    const uint8_t *b = (const uint8_t *)&a;
    snprintf(buf, sizeof buf, "%u.%u.%u.%u", b[0], b[1], b[2], b[3]);
    return buf;
}

const shim_entry shims_net[] = {
    SHIM(socket), SHIM(socketpair), SHIM(connect), SHIM(bind), SHIM(listen), SHIM(accept), SHIM(accept4), SHIM(send),
    SHIM(recv), SHIM(sendto), SHIM(recvfrom), SHIM(sendmsg), SHIM(recvmsg), SHIM(setsockopt), SHIM(getsockopt),
    SHIM(getsockname), SHIM(getpeername), SHIM(shutdown), SHIM(select), SHIM(getaddrinfo), SHIM(freeaddrinfo),
    SHIM(gai_strerror), SHIM(getnameinfo), SHIM(gethostbyname), SHIM(gethostbyaddr), SHIM(__get_h_errno),
    SHIM(hstrerror), SHIM(getservbyname), SHIM(getservbyport), SHIM(getprotobyname), SHIM(if_nametoindex),
    SHIM(if_indextoname), SHIM(inet_pton), SHIM(inet_ntop), SHIM(inet_addr), SHIM(inet_aton), SHIM(inet_ntoa),
    { 0 }
};

// ---- loader-side HTTP client (used by the emulated SDK downloader in sdk.c) ----
// GET http(s)://host/path through the local server emulator only (loopback, plain HTTP after the
// DRLOADER preamble). Returns the HTTP status (0 on connection failure); *body is malloc'ed.
int net_local_http_get(const char *url, char **body, size_t *len) {
    *body = NULL; *len = 0;
    if (!g_net_server_port) return 0;
    const char *h = strstr(url, "://");
    h = h ? h + 3 : url;
    const char *path = strchr(h, '/');
    char host[256];
    size_t hl = path ? (size_t)(path - h) : strlen(h);
    if (hl >= sizeof host) return 0;
    memcpy(host, h, hl); host[hl] = 0;
    char *colon = strchr(host, ':');
    int port = strncmp(url, "http://", 7) ? 443 : 80;
    if (colon) { port = atoi(colon + 1); *colon = 0; }
    if (!path) path = "/";
    wsa_init();
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) return 0;
    struct sockaddr_in sa = { 0 };
    sa.sin_family = AF_INET;
    sa.sin_port = htons((u_short)g_net_server_port);
    sa.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (connect(s, (struct sockaddr *)&sa, sizeof sa)) { closesocket(s); return 0; }
    char req[2048];
    int n = snprintf(req, sizeof req, "DRLOADER %s %d\nGET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: drloader-orbit\r\n"
                     "Connection: close\r\n\r\n", host, port, path, host);
    if (n <= 0 || n >= (int)sizeof req || send(s, req, n, 0) != n) { closesocket(s); return 0; }
    size_t cap = 1 << 16, got = 0;
    char *buf = malloc(cap);
    for (;;) {
        if (got + 65536 > cap) { cap *= 2; buf = realloc(buf, cap); }
        int r = recv(s, buf + got, 65536, 0);
        if (r <= 0) break;
        got += (size_t)r;
    }
    closesocket(s);
    int status = 0;
    char *hdr_end = NULL;
    for (size_t i = 0; i + 3 < got; i++)
        if (!memcmp(buf + i, "\r\n\r\n", 4)) { hdr_end = buf + i; break; }
    if (got < 12 || !hdr_end || sscanf(buf, "HTTP/%*s %d", &status) != 1) { free(buf); return 0; }
    size_t blen = got - (size_t)(hdr_end + 4 - buf);
    *body = malloc(blen + 1);
    memcpy(*body, hdr_end + 4, blen);
    (*body)[blen] = 0;
    *len = blen;
    free(buf);
    return status;
}
