// Logging stubs for imports we do not implement yet.
// Each stub is a tiny thunk: mov rdi, <info>; mov rax, unimpl_called; jmp rax
#include "common.h"
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct stub_info {
    char lib[64];
    char name[96];
    volatile long calls;
} stub_info;

#define MAX_STUBS 4096
static stub_info *g_stubs[MAX_STUBS];
static int g_nstubs;
static uint8_t *g_code, *g_code_end, *g_code_cur;

static SYSV uint64_t unimpl_called(stub_info *s) {
    long n = InterlockedIncrement(&s->calls);
    void *ret = __builtin_return_address(0);
    if (n <= 3 || (n & (n - 1)) == 0) {  // first calls, then powers of two
        struct elf_lib *l = elf_find_by_addr((uintptr_t)ret);
        log_msg(LOG_WARN, "unimpl", "%s() [%s] call #%ld from %s+%#llx -> returns 0", s->name, s->lib, n,
                l ? elf_name(l) : "?", l ? (unsigned long long)((uintptr_t)ret - elf_base(l)) : (unsigned long long)(uintptr_t)ret);
    }
    if (g_opt.strict) shim_abort(s->name);
    return 0;
}

void *stub_make_func(const char *lib, const char *name) {
    if (!g_code) {
        g_code = VirtualAlloc(NULL, 1 << 20, MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE);
        g_code_cur = g_code;
        g_code_end = g_code + (1 << 20);
    }
    if (g_nstubs >= MAX_STUBS || g_code_cur + 32 > g_code_end) return NULL;
    stub_info *s = calloc(1, sizeof *s);
    snprintf(s->lib, sizeof s->lib, "%s", lib);
    snprintf(s->name, sizeof s->name, "%s", name);
    g_stubs[g_nstubs++] = s;
    uint8_t *c = g_code_cur;
    uint64_t a = (uint64_t)(uintptr_t)s, f = (uint64_t)(uintptr_t)unimpl_called;
    c[0] = 0x48; c[1] = 0xBF; memcpy(c + 2, &a, 8);   // mov rdi, imm64
    c[10] = 0x48; c[11] = 0xB8; memcpy(c + 12, &f, 8); // mov rax, imm64
    c[20] = 0xFF; c[21] = 0xE0;                        // jmp rax
    memset(c + 22, 0xCC, 10);
    g_code_cur += 32;
    LOGD("stub for %s (%s)", name, lib);
    return c;
}

void *stub_make_data(const char *lib, const char *name, size_t size) {
    return calloc(1, size < 64 ? 64 : size);
}

// Report of unimplemented functions that were actually called (sorted by call count).
static int cmp_calls(const void *a, const void *b) {
    long x = (*(stub_info **)a)->calls, y = (*(stub_info **)b)->calls;
    return (y > x) - (y < x);
}

void stub_report(void) {
    stub_info *called[MAX_STUBS];
    int n = 0;
    for (int i = 0; i < g_nstubs; i++) if (g_stubs[i]->calls) called[n++] = g_stubs[i];
    qsort(called, n, sizeof called[0], cmp_calls);
    LOGI("stubs: %d unimplemented imports, %d of them were called", g_nstubs, n);
    for (int i = 0; i < n; i++) LOGI("  %6ld x %s [%s]", called[i]->calls, called[i]->name, called[i]->lib);
}

void stub_list_all(FILE *f) {
    for (int i = 0; i < g_nstubs; i++) fprintf(f, "%s\t%s\t%ld\n", g_stubs[i]->lib, g_stubs[i]->name, g_stubs[i]->calls);
}
