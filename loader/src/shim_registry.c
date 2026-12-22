// Central table of implemented imports. Each shim_*.c exports a NULL-terminated table.
#include "common.h"
#include <stdlib.h>

extern const shim_entry shims_mem[], shims_string[], shims_stdlib[], shims_math[], shims_ctype_wchar[],
    shims_printf[], shims_stdio[], shims_fs[], shims_pthread[], shims_time[], shims_dl[], shims_system[],
    shims_android[], shims_net[], shims_input[], shims_audio[];

static const shim_entry *const g_tables[] = {
    shims_mem, shims_string, shims_stdlib, shims_math, shims_ctype_wchar, shims_printf, shims_stdio,
    shims_fs, shims_pthread, shims_time, shims_dl, shims_system, shims_android, shims_net, shims_input, shims_audio,
};

static shim_entry *g_sorted;
static size_t g_count;

static int cmp_name(const void *a, const void *b) {
    return strcmp(((const shim_entry *)a)->name, ((const shim_entry *)b)->name);
}

static void build(void) {
    size_t n = 0;
    for (size_t t = 0; t < sizeof g_tables / sizeof *g_tables; t++)
        for (const shim_entry *e = g_tables[t]; e->name; e++) n++;
    g_sorted = malloc(n * sizeof *g_sorted);
    for (size_t t = 0; t < sizeof g_tables / sizeof *g_tables; t++)
        for (const shim_entry *e = g_tables[t]; e->name; e++) g_sorted[g_count++] = *e;
    qsort(g_sorted, g_count, sizeof *g_sorted, cmp_name);
    for (size_t i = 1; i < g_count; i++)
        if (!strcmp(g_sorted[i].name, g_sorted[i - 1].name)) LOGW("shim %s registered twice", g_sorted[i].name);
    LOGI("shim table: %zu functions/objects", g_count);
}

void *shim_lookup(const char *name) {
    if (!g_sorted) build();
    shim_entry key = { name, NULL };
    shim_entry *e = bsearch(&key, g_sorted, g_count, sizeof key, cmp_name);
    void *perf_import(const char *, void *);
    return e ? perf_import(name, e->addr) : NULL;
}
