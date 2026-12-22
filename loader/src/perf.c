// Measuring build for issue #16. Not meant for merging as it is. Everything here is off unless LK_PERF=1 is set.
//
// Writes to drloader.log:
// - Once a second: frames, file opens and bytes read (shows when loading ends).
// - Per interval: frame times, how long Sleep(1) really takes, the busiest threads with their CPU share, and what they
//   called in the loader: calls, total time and, for waits that ran into their timeout, asked and actual time.
// - File calls by path that take longer than 2 ms, by name.
// At the end it samples the busiest threads (addresses only) into <data root>\perf_samples.txt.
//
// Environment (seconds since the start):
//   LK_PERF=1             switch it on
//   LK_FIRST_MODE=M       mode until LK_MODE_START
//   LK_MODES=0,2,6,0,2,6  then one mode after the other, LK_MODE_LEN seconds each (default 15), from LK_MODE_START
//                         (default 95). A mode is a sum of: 1 = 1 ms Windows timer period, 2 = edge-triggered epoll,
//                         4 = epoll waits end exactly on time and at once when another thread wakes them
//   LK_RUN_FROM, LK_RUN_TO  with any --pad option: hold the left stick forward and turn, so the player runs in circles
//
// For example, with the emulator running on port 47000 and a saved character:
//   $env:LK_PERF = 1; $env:LK_MODES = '0,2,6,0,2,6'; $env:LK_MODE_START = 88; $env:LK_MODE_LEN = 12
//   .\loader\run.ps1 --server 47000 --run-seconds 175 --tap 45,640,466
#include "common.h"
#include <windows.h>
#include <timeapi.h>
#include <tlhelp32.h>
#include <stdio.h>
#include <stdlib.h>

int64_t shim_clock_ns(int clk);
void shim_sleep_ns(int64_t ns);
volatile LONG g_exp;  // the candidate fixes that are on (read by shim_fs.c)
static bool g_on;

#define FNS(X) \
    X(pthread_cond_wait) X(pthread_cond_timedwait) X(pthread_rwlock_rdlock) X(pthread_rwlock_wrlock) \
    X(pthread_join) X(sem_wait) X(sem_timedwait) X(syscall) X(nanosleep) X(usleep) X(sleep) X(sched_yield) \
    X(epoll_wait) X(epoll_pwait) X(poll) X(select) X(ALooper_pollOnce) X(ALooper_pollAll) \
    X(read) X(pread) X(pread64) X(readv) X(fread) X(write) X(pwrite) X(open) X(__open_2) X(openat) X(fopen) X(close) X(fclose) X(lseek) X(lseek64) \
    X(stat) X(fstat) X(lstat) X(access) X(opendir) X(readdir) X(mmap) X(mmap64) X(munmap) X(mprotect) \
    X(recv) X(recvfrom) X(recvmsg) X(send) X(sendto) X(sendmsg) X(connect) X(getaddrinfo) X(clock_gettime)
#define VKS(X) \
    X(vkWaitForFences) X(vkAcquireNextImageKHR) X(vkQueueSubmit) X(vkQueueWaitIdle) X(vkDeviceWaitIdle) X(vkGetFenceStatus) \
    X(vkCreateGraphicsPipelines) X(vkCreateComputePipelines) X(vkCreateShaderModule) X(vkCreateImage) X(vkCreateBuffer) \
    X(vkAllocateMemory) X(vkFreeMemory) X(vkMapMemory) X(vkFlushMappedMemoryRanges) X(vkGetQueryPoolResults) X(vkUpdateDescriptorSets)
enum {
#define X(n) F_##n,
    FNS(X) VKS(X) F_mutex, F_present, F_COUNT
#undef X
};
static const char *const g_name[] = {
#define X(n) #n,
    FNS(X) VKS(X) "pthread_mutex_lock (had to wait)", "vkQueuePresentKHR"
#undef X
};

typedef struct { int64_t n, ns, max, out, asked, got, worst; } cell;  // out..worst: waits that ran into their timeout
typedef struct { DWORD tid; cell c[F_COUNT], p[F_COUNT]; } slot;
enum { MAX_SLOTS = 1024 };
static slot *volatile g_slots[MAX_SLOTS];
static volatile LONG g_nslots;
static _Thread_local slot *t_slot;
static volatile LONG64 g_opens, g_reads, g_bytes, g_read_ns;

static int64_t now(void) {
    static int64_t f;
    LARGE_INTEGER q;
    if (!f) { QueryPerformanceFrequency(&q); f = q.QuadPart; }
    QueryPerformanceCounter(&q);
    return q.QuadPart / f * 1000000000LL + q.QuadPart % f * 1000000000LL / f;
}
static slot *me(void) {
    if (!t_slot) {
        t_slot = calloc(1, sizeof *t_slot);
        t_slot->tid = GetCurrentThreadId();
        LONG i = InterlockedIncrement(&g_nslots) - 1;
        if (i < MAX_SLOTS) g_slots[i] = t_slot;
    }
    return t_slot;
}
static int64_t ts_ns(const int64_t *ts) { return ts[0] * 1000000000LL + ts[1]; }
// The timeout of a wait in ns, -1 when it has none.
static int64_t asked(int f, uint64_t a, uint64_t b, uint64_t c, uint64_t d, uint64_t e) {
    int ms = -1;
    switch (f) {
    case F_usleep: return (int64_t)(uint32_t)a * 1000;
    case F_nanosleep: return ts_ns((const int64_t *)(uintptr_t)a);
    case F_pthread_cond_timedwait: return ts_ns((const int64_t *)(uintptr_t)c) - shim_clock_ns(((const int32_t *)(uintptr_t)a)[2]);
    case F_sem_timedwait: return ts_ns((const int64_t *)(uintptr_t)b) - shim_clock_ns(0);
    case F_syscall: return a == 202 && ((c & 0x7f) == 0 || (c & 0x7f) == 9) && e ? ts_ns((const int64_t *)(uintptr_t)e) : -1;
    case F_epoll_wait: case F_epoll_pwait: ms = (int)d; break;
    case F_poll: ms = (int)c; break;
    case F_ALooper_pollOnce: case F_ALooper_pollAll: ms = (int)a; break;
    }
    return ms < 0 ? -1 : ms * 1000000LL;
}
static void account(int f, int64_t t0, int64_t want, int64_t r) {
    int64_t el = now() - t0;
    cell *k = &me()->c[f];
    k->n++;
    k->ns += el;
    if (el > k->max) k->max = el;
    if (want >= 0 && el >= want) {
        k->out++; k->asked += want; k->got += el;
        if (el - want > k->worst) k->worst = el - want;
    }
    if (f == F_open || f == F___open_2 || f == F_openat || f == F_fopen) InterlockedIncrement64(&g_opens);
    if (f == F_read || f == F_pread || f == F_pread64 || f == F_fread) {
        InterlockedIncrement64(&g_reads);
        InterlockedAdd64(&g_read_ns, el);
        if (r > 0) InterlockedAdd64(&g_bytes, r);
    }
}

// File calls by path that take longer than 2 ms, by name (at most 200 lines).
static void slow(int f, uint64_t a, uint64_t b, uint64_t c, int64_t t0, int64_t r) {
    static volatile LONG n;
    int64_t el = now() - t0;
    if (el < 2000000 || InterlockedIncrement(&n) > 200) return;
    bool at = f == F_openat;
    const char *path = (const char *)(uintptr_t)(at ? b : a);
    LOGI("perf slow: %s(%s%s, %#llx) = %lld took %.1f ms", g_name[f], strlen(path) > 60 ? "..." : "", strlen(path) > 60 ? path + strlen(path) - 60 : path,
         f == F_fopen ? 0ull : (unsigned long long)(at ? c : b) & 0xffffff, (long long)r, (double)el / 1e6);
}
typedef uint64_t (SYSV *sysv_any)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
#define X(n) \
    static sysv_any o_##n; \
    static SYSV uint64_t w_##n(uint64_t a, uint64_t b, uint64_t c, uint64_t d, uint64_t e, uint64_t f, uint64_t g) { \
        int64_t want = asked(F_##n, a, b, c, d, e), t = now(); \
        uint64_t r = o_##n(a, b, c, d, e, f, g); \
        account(F_##n, t, want, F_##n == F_fread ? (int64_t)(r * b) : (int64_t)r); \
        if (F_##n == F_open || F_##n == F___open_2 || F_##n == F_openat || F_##n == F_fopen || F_##n == F_stat || F_##n == F_lstat || F_##n == F_access || F_##n == F_opendir) slow(F_##n, a, b, c, t, (int64_t)r); \
        return r; \
    }
FNS(X)
#undef X
// Taken a million times a second: only the calls that have to wait are timed.
static sysv_any o_mutex_lock, o_mutex_trylock;
static SYSV uint64_t w_mutex_lock(uint64_t m) {
    if (!(int)o_mutex_trylock(m, 0, 0, 0, 0, 0, 0)) return 0;
    int64_t t = now();
    uint64_t r = o_mutex_lock(m, 0, 0, 0, 0, 0, 0);
    account(F_mutex, t, -1, 0);
    return r;
}
typedef uint64_t (*ms_any)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
#define X(n) \
    static ms_any o_##n; \
    static uint64_t w_##n(uint64_t a, uint64_t b, uint64_t c, uint64_t d, uint64_t e, uint64_t f, uint64_t g, uint64_t h) { \
        int64_t t = now(); \
        uint64_t r = o_##n(a, b, c, d, e, f, g, h); \
        account(F_##n, t, -1, 0); \
        return r; \
    }
VKS(X)
#undef X
void *perf_import(const char *name, void *addr) {
    if (!g_on || !addr) return addr;
    if (!strcmp(name, "pthread_mutex_lock")) {
        o_mutex_trylock = (sysv_any)shim_lookup("pthread_mutex_trylock");
        o_mutex_lock = (sysv_any)addr;
        return (void *)w_mutex_lock;
    }
#define X(n) if (!strcmp(name, #n)) { o_##n = (sysv_any)addr; return (void *)w_##n; }
    FNS(X)
#undef X
    return addr;
}
void *perf_vk(const char *name, void *addr) {
    if (!g_on || !addr) return addr;
#define X(n) if (!strcmp(name, #n)) { o_##n = (ms_any)addr; return (void *)w_##n; }
    VKS(X)
#undef X
    return addr;
}

// ---- frames ----
enum { MAX_FT = 1 << 16 };
static float g_ft[MAX_FT];
static volatile LONG g_nft;
static LONG g_ft0, g_ft1;
static DWORD g_present_tid;
int64_t perf_present_begin(void) { return g_on ? now() : 0; }
void perf_present_end(int64_t t0) {
    static int64_t last;
    if (!g_on) return;
    account(F_present, t0, -1, 0);
    int64_t t = now();
    if (last && g_nft < MAX_FT) g_ft[g_nft] = (float)((t - last) / 1e6), InterlockedIncrement(&g_nft);
    last = t;
    g_present_tid = GetCurrentThreadId();
}
static int cmp_f(const void *a, const void *b) { float x = *(const float *)a, y = *(const float *)b; return (x > y) - (x < y); }

// ---- threads ----
typedef struct { DWORD tid; uint64_t cycles, kernel, user; double cpu, kshare; char name[32]; } thr;
static thr g_thr[1024];
static int g_nthr;
static uint64_t g_tsc;
static uint64_t ft64(FILETIME f) { return (uint64_t)f.dwHighDateTime << 32 | f.dwLowDateTime; }
static void threads_update(void) {
    static thr old[1024];
    int nold = g_nthr;
    memcpy(old, g_thr, sizeof old);
    static int64_t last;
    double ns = last ? (double)(now() - last) : 0;
    last = now();
    uint64_t tsc = __rdtsc(), dt = g_tsc ? tsc - g_tsc : 0;
    g_tsc = tsc;
    g_nthr = 0;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    THREADENTRY32 te = { sizeof te };
    for (BOOL ok = Thread32First(snap, &te); ok && g_nthr < 1024; ok = Thread32Next(snap, &te)) {
        if (te.th32OwnerProcessID != GetCurrentProcessId()) continue;
        HANDLE h = OpenThread(THREAD_QUERY_LIMITED_INFORMATION, FALSE, te.th32ThreadID);
        if (!h) continue;
        thr *t = &g_thr[g_nthr++];
        memset(t, 0, sizeof *t);
        t->tid = te.th32ThreadID;
        QueryThreadCycleTime(h, &t->cycles);
        FILETIME a, b, k = { 0 }, u = { 0 };
        GetThreadTimes(h, &a, &b, &k, &u);
        t->kernel = ft64(k); t->user = ft64(u);
        wchar_t *w = NULL;
        if (SUCCEEDED(GetThreadDescription(h, &w)) && w) { w_to_utf8(w, t->name, sizeof t->name); LocalFree(w); }
        CloseHandle(h);
        for (int i = 0; i < nold; i++)
            if (old[i].tid == t->tid && dt) {
                t->cpu = (double)(t->cycles - old[i].cycles) / (double)dt;
                double dk = (double)(t->kernel - old[i].kernel), du = (double)(t->user - old[i].user);
                t->kshare = dk + du > 0 ? dk / (dk + du) : 0;
                if (t->cycles == old[i].cycles && ns) t->cpu = (dk + du) * 100 / ns;  // no cycle counts here (Wine)
                break;
            }
    }
    CloseHandle(snap);
}
static int cmp_thr(const void *a, const void *b) { double x = ((const thr *)a)->cpu, y = ((const thr *)b)->cpu; return (x < y) - (x > y); }

static int64_t g_mark;
static void mark(void) {  // the next report starts here
    threads_update();
    for (LONG i = 0; i < g_nslots && i < MAX_SLOTS; i++) if (g_slots[i]) memcpy(g_slots[i]->p, g_slots[i]->c, sizeof g_slots[i]->p);
    g_ft0 = g_nft;
    g_mark = now();
}
static void report(const char *tag) {
    static float f[MAX_FT];
    double secs = (double)(now() - g_mark) / 1e9;
    g_ft1 = g_nft;
    int n = (int)(g_ft1 - g_ft0), over33 = 0, over50 = 0;
    memcpy(f, g_ft + g_ft0, n * sizeof *f);
    for (int i = 0; i < n; i++) { over33 += f[i] > 33.4f; over50 += f[i] > 50; }
    qsort(f, n, sizeof *f, cmp_f);
    int64_t s = 0;
    for (int i = 0; i < 5; i++) { int64_t t = now(); Sleep(1); s += now() - t; }
    typedef LONG (NTAPI *qtr_t)(ULONG *, ULONG *, ULONG *);
    ULONG lo = 0, hi = 0, cur = 0;
    qtr_t qtr = (qtr_t)(void *)GetProcAddress(GetModuleHandleW(L"ntdll"), "NtQueryTimerResolution");
    if (qtr) qtr(&lo, &hi, &cur);
    if (n > 1)
        LOGI("perf [%s] %.1f s: %.1f fps, frame ms: median %.1f, 95%% %.1f, 99%% %.1f, worst %.1f; over 33 ms: %d, over 50 ms: %d; Sleep(1) takes %.1f ms (system timer %.1f ms)",
             tag, secs, n / secs, f[n / 2], f[n * 95 / 100], f[n * 99 / 100], f[n - 1], over33, over50, s / 5e6, cur / 1e4);
    threads_update();
    static thr t[1024];
    int nt = g_nthr;
    memcpy(t, g_thr, sizeof t);
    qsort(t, nt, sizeof *t, cmp_thr);
    for (int i = 0; i < nt && i < 14; i++) {
        if (t[i].cpu < 0.01 && t[i].tid != g_present_tid) continue;
        char line[1200];
        int o = snprintf(line, sizeof line, "perf [%s]   %-18s %5lu %s cpu %3.0f%% (kernel %2.0f%%)", tag, t[i].name[0] ? t[i].name : "-", t[i].tid,
                         t[i].tid == g_present_tid ? "presents" : "", t[i].cpu * 100, t[i].kshare * 100);
        slot *sl = NULL;
        for (LONG k = g_nslots < MAX_SLOTS ? g_nslots : MAX_SLOTS; k-- > 0;) if (g_slots[k] && g_slots[k]->tid == t[i].tid) { sl = g_slots[k]; break; }
        bool done[F_COUNT] = { 0 };
        for (int top = 0; sl && top < 6; top++) {
            int best = -1;
            for (int k = 0; k < F_COUNT; k++)
                if (!done[k] && sl->c[k].n > sl->p[k].n && (best < 0 || sl->c[k].ns - sl->p[k].ns > sl->c[best].ns - sl->p[best].ns)) best = k;
            if (best < 0) break;
            done[best] = true;
            cell *c = &sl->c[best], *p = &sl->p[best];
            double tot = (double)(c->ns - p->ns) / 1e9;
            if (tot < secs * 0.002 && c->n - p->n < 1000) continue;
            o += snprintf(line + o, sizeof line - o, " | %s %lldx %.2f s", g_name[best], (long long)(c->n - p->n), tot);
            int64_t outs = c->out - p->out;
            if (outs) o += snprintf(line + o, sizeof line - o, " (%lld timed out: asked %.2f ms, took %.2f ms)", (long long)outs, (double)(c->asked - p->asked) / outs / 1e6, (double)(c->got - p->got) / outs / 1e6);
            if (o > 1000) break;
        }
        LOGI("%s", line);
    }
    mark();
}

// ---- samples of a thread: where it is, and the return addresses into the game or the loader on its stack ----
static int where(uintptr_t a, char *out, size_t n) {
    struct elf_lib *l = elf_find_by_addr(a);
    if (l) return snprintf(out, n, "%s+%#llx", elf_name(l), (unsigned long long)(a - elf_base(l)));
    HMODULE m = NULL;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, (LPCWSTR)a, &m)) return snprintf(out, n, "?");
    wchar_t w[MAX_PATH];
    char s[MAX_PATH];
    GetModuleFileNameW(m, w, MAX_PATH);
    wchar_t *b = wcsrchr(w, L'\\');
    w_to_utf8(b ? b + 1 : w, s, sizeof s);
    return snprintf(out, n, "%s+%#llx", s, (unsigned long long)(a - (uintptr_t)m));
}
static void sample(const thr *t, int count, FILE *f) {
    HANDLE h = OpenThread(THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT, FALSE, t->tid);
    if (!h) return;
    HMODULE self = GetModuleHandleW(NULL);
    for (int i = 0; i < count; i++) {
        uint64_t st[384] = { 0 };
        CONTEXT c = { 0 };
        c.ContextFlags = CONTEXT_CONTROL;
        if (SuspendThread(h) == (DWORD)-1) break;
        if (GetThreadContext(h, &c)) {
            MEMORY_BASIC_INFORMATION mbi;
            if (VirtualQuery((void *)c.Rsp, &mbi, sizeof mbi)) {
                size_t k = (uintptr_t)mbi.BaseAddress + mbi.RegionSize - c.Rsp;
                memcpy(st, (void *)c.Rsp, k < sizeof st ? k : sizeof st);
            }
        }
        ResumeThread(h);
        char line[1024];
        int o = snprintf(line, sizeof line, "%lu %s ", t->tid, t->name[0] ? t->name : "-");
        o += where(c.Rip, line + o, sizeof line - o);
        int found = 0;
        for (int k = 0; k < 384 && found < 8 && o < 900; k++) {
            uint64_t a = st[k];
            HMODULE m = NULL;
            if (a < 0x10000 || a >> 47) continue;
            if (!elf_find_by_addr(a) && !(GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, (LPCWSTR)a, &m) && m == self)) continue;
            MEMORY_BASIC_INFORMATION mbi;
            if (!VirtualQuery((void *)a, &mbi, sizeof mbi) || !(mbi.Protect & 0xf0)) continue;  // code only
            line[o++] = ' ';
            o += where(a, line + o, sizeof line - o);
            found++;
        }
        fprintf(f, "%s\n", line);
        shim_sleep_ns(1500000);
    }
    CloseHandle(h);
}

static void apply(int mode) {
    static int cur;
    if ((mode ^ cur) & 1) { if (mode & 1) timeBeginPeriod(1); else timeEndPeriod(1); }
    cur = mode;
    g_exp = mode;
}
static int env_int(const char *n, int d) { const char *v = getenv(n); return v ? atoi(v) : d; }
static DWORD WINAPI reporter(void *arg) {
    SetThreadDescription(GetCurrentThread(), L"perf");
    SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_HIGHEST);
    int modes[32], nm = 0, start = env_int("LK_MODE_START", 95), len = env_int("LK_MODE_LEN", 15);
    for (const char *s = getenv("LK_MODES"); s && *s && nm < 32; s = strchr(s, ',') ? strchr(s, ',') + 1 : "") modes[nm++] = atoi(s);
    apply(env_int("LK_FIRST_MODE", 0));
    int64_t t0 = now();
    int64_t op = 0, rd = 0, by = 0, rn = 0;
    LONG fr = 0;
    mark();
    for (int sec = 1;; sec++) {
        int64_t left = t0 + sec * 1000000000LL - now();
        if (left > 0) shim_sleep_ns(left);
        int64_t op1 = g_opens, rd1 = g_reads, by1 = g_bytes, rn1 = g_read_ns;
        LONG fr1 = g_nft;
        LOGI("perf io %3d s: %3ld frames, %4lld opens, %6lld reads, %7.2f MB, %5.1f ms per read, %4.0f ms reading", sec, fr1 - fr, (long long)(op1 - op), (long long)(rd1 - rd),
             (by1 - by) / 1048576.0, rd1 > rd ? (rn1 - rn) / 1e6 / (rd1 - rd) : 0.0, (rn1 - rn) / 1e6);
        op = op1; rd = rd1; by = by1; rn = rn1; fr = fr1;
        int rel = sec - start, k = rel >= 0 && len ? rel / len : -1;
        if (!nm || rel < 0) { if (sec % 10 == 0) report("start"); }
        if (nm && rel >= 0 && k <= nm && rel % len == 0) {
            char tag[32];
            if (k) { snprintf(tag, sizeof tag, "mode %d", modes[k - 1]); report(tag); }
            if (k < nm) apply(modes[k]);
            else {
                char path[1200];
                snprintf(path, sizeof path, "%s\\perf_samples.txt", g_opt.data_root);
                FILE *f = fopen(path, "w");
                apply(0);
                static thr t[1024];
                memcpy(t, g_thr, sizeof t);
                int nt = g_nthr;
                qsort(t, nt, sizeof *t, cmp_thr);
                for (int i = 0; f && i < nt && i < 6; i++) if (t[i].tid != GetCurrentThreadId()) sample(&t[i], 700, f);
                if (f) fclose(f);
                LOGI("perf: samples written");
            }
        }
        if (nm && rel >= 0 && k < nm && rel % len == 2) mark();
    }
    return 0;
}
void perf_init(void) {
    g_on = env_int("LK_PERF", 0) != 0;
    if (g_on) CloseHandle(CreateThread(NULL, 0, reporter, NULL, 0, NULL));
}
