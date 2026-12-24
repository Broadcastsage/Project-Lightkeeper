// malloc family, mem* functions and mmap/mprotect.
#include "common.h"
#include "elf.h"
#include "perf.h"
#include <windows.h>
#include <stdlib.h>

// ---- Allocator: header just before the user pointer so free/realloc/usable_size work for any alignment ----
typedef struct { void *raw; size_t size; } alloc_hdr;  // 16 bytes

static void *alloc_aligned(size_t size, size_t align) {
    if (align < 16) align = 16;
    size_t extra = sizeof(alloc_hdr) + (align > 16 ? align : 0);
    if (size > SIZE_MAX - extra) return NULL;
    uint8_t *raw = malloc(size + extra);
    if (!raw) { SET_ERRNO(L_ENOMEM); return NULL; }
    uintptr_t user = ((uintptr_t)raw + sizeof(alloc_hdr) + align - 1) & ~(uintptr_t)(align - 1);
    alloc_hdr *h = (alloc_hdr *)user - 1;
    h->raw = raw;
    h->size = size;
    return (void *)user;
}

void *shim_malloc(size_t n) { return alloc_aligned(n ? n : 1, 16); }
void shim_free(void *p) { if (p) free(((alloc_hdr *)p - 1)->raw); }
void *shim_calloc(size_t a, size_t b) {
    if (b && a > SIZE_MAX / b) { SET_ERRNO(L_ENOMEM); return NULL; }
    void *p = shim_malloc(a * b);
    if (p) memset(p, 0, a * b);
    return p;
}
void *shim_realloc(void *p, size_t n) {
    if (!p) return shim_malloc(n);
    if (!n) { shim_free(p); return NULL; }
    alloc_hdr *h = (alloc_hdr *)p - 1;
    if (n <= h->size && n >= h->size / 2) { h->size = n; return p; }
    void *q = shim_malloc(n);
    if (q) { memcpy(q, p, h->size < n ? h->size : n); shim_free(p); }
    return q;
}
char *shim_strdup(const char *s) {
    size_t n = strlen(s) + 1;
    char *d = shim_malloc(n);
    if (d) memcpy(d, s, n);
    return d;
}

static SYSV void *sh_malloc(size_t n) { return shim_malloc(n); }
static SYSV void sh_free(void *p) { shim_free(p); }
static SYSV void *sh_calloc(size_t a, size_t b) { return shim_calloc(a, b); }
static SYSV void *sh_realloc(void *p, size_t n) { return shim_realloc(p, n); }
static SYSV void *sh_memalign(size_t al, size_t n) { return alloc_aligned(n ? n : 1, al); }
static SYSV int sh_posix_memalign(void **out, size_t al, size_t n) {
    if (al < sizeof(void *) || (al & (al - 1))) return L_EINVAL;
    void *p = alloc_aligned(n ? n : 1, al);
    if (!p) return L_ENOMEM;
    *out = p;
    return 0;
}
static SYSV size_t sh_malloc_usable_size(void *p) { return p ? ((alloc_hdr *)p - 1)->size : 0; }

// ---- mem* ----
static SYSV void *sh_memcpy(void *d, const void *s, size_t n) { return memcpy(d, s, n); }
static SYSV void *sh_memmove(void *d, const void *s, size_t n) { return memmove(d, s, n); }
static SYSV void *sh_memset(void *d, int c, size_t n) { return memset(d, c, n); }
static SYSV int sh_memcmp(const void *a, const void *b, size_t n) { return memcmp(a, b, n); }
static SYSV void *sh_memchr(const void *s, int c, size_t n) { return memchr(s, c, n); }
static SYSV void *sh_memrchr(const void *s, int c, size_t n) {
    const uint8_t *p = (const uint8_t *)s + n;
    while (n--) if (*--p == (uint8_t)c) return (void *)p;
    return NULL;
}
static SYSV void *sh___memcpy_chk(void *d, const void *s, size_t n, size_t dl) {
    if (n > dl) shim_abort("__memcpy_chk overflow");
    return memcpy(d, s, n);
}
static SYSV void *sh___memmove_chk(void *d, const void *s, size_t n, size_t dl) {
    if (n > dl) shim_abort("__memmove_chk overflow");
    return memmove(d, s, n);
}
static SYSV void *sh___memset_chk(void *d, int c, size_t n, size_t dl) {
    if (n > dl) shim_abort("__memset_chk overflow");
    return memset(d, c, n);
}

// ---- mmap ----
enum { L_PROT_READ = 1, L_PROT_WRITE = 2, L_PROT_EXEC = 4 };
enum { L_MAP_SHARED = 1, L_MAP_PRIVATE = 2, L_MAP_FIXED = 0x10, L_MAP_ANONYMOUS = 0x20 };
#define L_MAP_FAILED ((void *)-1)

static DWORD prot_to_win(int prot) {
    if (prot & L_PROT_EXEC) return (prot & L_PROT_WRITE) ? PAGE_EXECUTE_READWRITE : (prot & L_PROT_READ) ? PAGE_EXECUTE_READ : PAGE_EXECUTE;
    if (prot & L_PROT_WRITE) return PAGE_READWRITE;
    if (prot & L_PROT_READ) return PAGE_READONLY;
    return PAGE_NOACCESS;
}

typedef struct { uint8_t *addr; size_t len; bool view; } map_region;
#define MAX_MAPS 4096
static map_region g_maps[MAX_MAPS];
static SRWLOCK g_maps_lock = SRWLOCK_INIT;

static void maps_add(void *a, size_t len, bool view) {
    AcquireSRWLockExclusive(&g_maps_lock);
    for (int i = 0; i < MAX_MAPS; i++)
        if (!g_maps[i].addr) { g_maps[i] = (map_region){ a, len, view }; break; }
    ReleaseSRWLockExclusive(&g_maps_lock);
}

HANDLE fd_to_handle(int fd);  // shim_fs.c
HANDLE fd_to_handle_for_write(int fd);

static SYSV void *sh_mmap(void *addr, size_t len, int prot, int flags, int fd, int64_t off) {
    if (!len) { SET_ERRNO(L_EINVAL); return L_MAP_FAILED; }
    if (flags & L_MAP_ANONYMOUS) {
        void *p = NULL;
        if ((flags & L_MAP_FIXED) && addr) {
            p = VirtualAlloc(addr, len, MEM_COMMIT, prot_to_win(prot));  // inside an existing reservation
            if (p) memset(p, 0, len);
        } else {
            p = VirtualAlloc(NULL, len, MEM_RESERVE | MEM_COMMIT, prot_to_win(prot ? prot : L_PROT_READ));
            if (p && !prot) { DWORD o; VirtualProtect(p, len, PAGE_NOACCESS, &o); }
            if (p) maps_add(p, len, false);
        }
        if (!p) { SET_ERRNO(L_ENOMEM); return L_MAP_FAILED; }
        return p;
    }
    bool wr = (prot & L_PROT_WRITE) && (flags & L_MAP_SHARED);
    HANDLE fh = wr ? fd_to_handle_for_write(fd) : fd_to_handle(fd);
    if (fh == INVALID_HANDLE_VALUE) { SET_ERRNO(L_EBADF); return L_MAP_FAILED; }
    int64_t t = perf_start();
    HANDLE m = CreateFileMappingW(fh, NULL, wr ? PAGE_READWRITE : (prot & L_PROT_WRITE) ? PAGE_WRITECOPY : PAGE_READONLY, 0, 0, NULL);
    if (!m) { SET_ERRNO(errno_from_win32(GetLastError())); return L_MAP_FAILED; }
    DWORD access = wr ? FILE_MAP_WRITE : (prot & L_PROT_WRITE) ? FILE_MAP_COPY : FILE_MAP_READ;
    if (prot & L_PROT_EXEC) access |= FILE_MAP_EXECUTE;
    void *p = MapViewOfFile(m, access, (DWORD)((uint64_t)off >> 32), (DWORD)off, len);
    CloseHandle(m);
    if (!p) {
        LOGW("mmap(fd=%d, len=%zu, off=%lld) failed: %lu", fd, len, (long long)off, GetLastError());
        SET_ERRNO(errno_from_win32(GetLastError()));
        return L_MAP_FAILED;
    }
    perf_end(PERF_MAP, t, (int64_t)len);
    maps_add(p, len, true);
    return p;
}

static SYSV int sh_munmap(void *addr, size_t len) {
    AcquireSRWLockExclusive(&g_maps_lock);
    for (int i = 0; i < MAX_MAPS; i++) {
        map_region *r = &g_maps[i];
        if (!r->addr || (uint8_t *)addr < r->addr || (uint8_t *)addr >= r->addr + r->len) continue;
        if ((uint8_t *)addr == r->addr && len >= r->len) {
            if (r->view) UnmapViewOfFile(r->addr); else VirtualFree(r->addr, 0, MEM_RELEASE);
            r->addr = NULL;
        } else if (!r->view) {
            VirtualFree(addr, len, MEM_DECOMMIT);  // partial unmap: decommit only
        }
        break;
    }
    ReleaseSRWLockExclusive(&g_maps_lock);
    return 0;
}

static SYSV int sh_mprotect(void *addr, size_t len, int prot) {
    DWORD old;
    // Code that the game maps itself (it loads some libraries with its own loader) gets the same TLS
    // rewrite as the libraries we load: bionic reads the stack canary from fs:[0x28].
    if ((prot & L_PROT_EXEC) && !elf_find_by_addr((uintptr_t)addr)) {
        MEMORY_BASIC_INFORMATION mbi;
        if (VirtualQuery(addr, &mbi, sizeof mbi) && mbi.State == MEM_COMMIT &&
            VirtualProtect(addr, len, PAGE_READWRITE, &old)) {
            size_t canary = 0, self = 0;
            elf_patch_fs_range(addr, (uint8_t *)addr + len, &canary, &self);
            if (canary || self)
                LOGI("mprotect(%p, %zu, exec): run-time code, fs patches: canary %zu, self %zu", addr, len, canary, self);
        }
    }
    if (!VirtualProtect(addr, len, prot_to_win(prot), &old)) {
        // Decommitted range being re-enabled
        if (VirtualAlloc(addr, len, MEM_COMMIT, prot_to_win(prot))) return 0;
        SET_ERRNO(L_EINVAL);
        return -1;
    }
    return 0;
}
static SYSV int sh_madvise(void *a, size_t l, int adv) { return 0; }
static SYSV int sh_mlock(const void *a, size_t l) { return 0; }
static SYSV int sh_msync(void *a, size_t l, int f) { FlushViewOfFile(a, l); return 0; }
static SYSV int sh_mincore(void *a, size_t l, unsigned char *vec) {
    memset(vec, 1, (l + 4095) / 4096);
    return 0;
}

const shim_entry shims_mem[] = {
    SHIM(malloc), SHIM(free), SHIM(calloc), SHIM(realloc), SHIM(memalign), SHIM(posix_memalign),
    SHIM(malloc_usable_size),
    SHIM(memcpy), SHIM(memmove), SHIM(memset), SHIM(memcmp), SHIM(memchr), SHIM(memrchr),
    SHIM(__memcpy_chk), SHIM(__memmove_chk), SHIM(__memset_chk),
    SHIM(mmap), SHIM(munmap), SHIM(mprotect), SHIM(madvise), SHIM(mlock), SHIM(msync), SHIM(mincore),
    { 0 }
};
