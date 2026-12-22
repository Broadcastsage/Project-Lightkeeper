// dlopen/dlsym/dladdr/dl_iterate_phdr over our loaded ELF libraries and virtual system libraries.
#include "common.h"
#include "elf.h"
#include <windows.h>
#include <stdio.h>

// Handles: elf_lib* for real libraries, or one of these markers for system libraries we emulate.
static char g_virtual_lib;                 // libc/libm/libdl/liblog/libandroid/...: resolved from the shim table
#define VIRTUAL_HANDLE ((void *)&g_virtual_lib)
static char g_vulkan_lib;                  // libvulkan.so: bridged to vulkan-1.dll (vulkan.c)
#define VULKAN_HANDLE ((void *)&g_vulkan_lib)
bool vulkan_available(void);
void *vulkan_dlsym(const char *name);
static _Thread_local char t_dlerr[512];
static _Thread_local bool t_dlerr_set;

static void set_err(const char *fmt, const char *a) {
    snprintf(t_dlerr, sizeof t_dlerr, fmt, a);
    t_dlerr_set = true;
}

// System libraries implemented by the shim table. Graphics and audio stay unavailable until M3/M4,
// so the engine falls back or fails explicitly instead of calling half-implemented APIs.
static const char *const g_virtual_names[] = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so", "libstdc++.so", "libz.so", "libOpenSLES.so",
};
static const char *const g_unavailable[] = { "libGLESv3.so", "libGLESv2.so", "libEGL.so", "libaaudio.so" };

static SYSV void *sh_dlopen(const char *name, int flags) {
    if (!name) return VIRTUAL_HANDLE;  // dlopen(NULL): the main program (global scope)
    const char *b = strrchr(name, '/');
    b = b ? b + 1 : name;
    elf_lib *l = elf_find_by_name(b);
    if (l) { LOGD("dlopen(%s) -> loaded ELF", name); return l; }
    for (size_t i = 0; i < sizeof g_virtual_names / sizeof *g_virtual_names; i++)
        if (!strcmp(b, g_virtual_names[i])) { LOGD("dlopen(%s) -> virtual", name); return VIRTUAL_HANDLE; }
    if (!strcmp(b, "libvulkan.so") || !strcmp(b, "libvulkan.so.1")) {
        if (vulkan_available()) { LOGI("dlopen(%s) -> Vulkan bridge", name); return VULKAN_HANDLE; }
        set_err("dlopen failed: library \"%s\" not found", name);
        return NULL;
    }
    for (size_t i = 0; i < sizeof g_unavailable / sizeof *g_unavailable; i++)
        if (!strcmp(b, g_unavailable[i])) {
            LOGI("dlopen(%s): not provided (the engine uses Vulkan; audio comes in M4)", name);
            set_err("dlopen failed: library \"%s\" not found", name);
            return NULL;
        }
    LOGW("dlopen(%s, %#x): unknown library", name, flags);
    set_err("dlopen failed: library \"%s\" not found", name);
    return NULL;
}
static SYSV void *sh_android_dlopen_ext(const char *name, int flags, const void *info) { return sh_dlopen(name, flags); }

static SYSV void *sh_dlsym(void *h, const char *sym) {
    void *p = NULL;
    if (h == VULKAN_HANDLE) {
        p = vulkan_dlsym(sym);
        if (!p) set_err("undefined symbol: %s", sym);
        return p;
    }
    if (h && h != VIRTUAL_HANDLE && h != (void *)-1 /* RTLD_NEXT */) {
        p = elf_sym((elf_lib *)h, sym);
    } else {
        p = shim_lookup(sym);
        for (int i = 0; !p && i < elf_count(); i++) p = elf_sym(elf_get(i), sym);
    }
    if (!p) {
        LOGD("dlsym(%s, %s) = NULL", h == VIRTUAL_HANDLE ? "virtual" : h ? elf_name((elf_lib *)h) : "default", sym);
        set_err("undefined symbol: %s", sym);
    }
    return p;
}
static SYSV int sh_dlclose(void *h) { return 0; }
static SYSV char *sh_dlerror(void) {
    if (!t_dlerr_set) return NULL;
    t_dlerr_set = false;
    return t_dlerr;
}

typedef struct { const char *dli_fname; void *dli_fbase; const char *dli_sname; void *dli_saddr; } l_Dl_info;
static char g_fname[32][256];
static SYSV int sh_dladdr(const void *addr, l_Dl_info *info) {
    elf_lib *l = elf_find_by_addr((uintptr_t)addr);
    if (!l) return 0;
    int idx = 0;
    for (int i = 0; i < elf_count(); i++) if (elf_get(i) == l) idx = i;
    if (!g_fname[idx][0]) snprintf(g_fname[idx], sizeof g_fname[idx], "/data/app/com.netease.g108na/lib/x86_64/%s", l->name);
    uintptr_t sa = 0;
    const char *sn = elf_nearest_symbol(l, (uintptr_t)addr, &sa);
    info->dli_fname = g_fname[idx];
    info->dli_fbase = l->base;
    info->dli_sname = sn;
    info->dli_saddr = (void *)sa;
    return 1;
}

typedef struct {
    uint64_t dlpi_addr;
    const char *dlpi_name;
    const Elf64_Phdr *dlpi_phdr;
    uint16_t dlpi_phnum;
    uint64_t dlpi_adds, dlpi_subs, dlpi_tls_modid;
    void *dlpi_tls_data;
} l_dl_phdr_info;
typedef int (SYSV *phdr_cb)(l_dl_phdr_info *, size_t, void *);

// Used by libunwind (C++ exceptions) to find .eh_frame_hdr.
static SYSV int sh_dl_iterate_phdr(phdr_cb cb, void *data) {
    int r = 0;
    for (int i = 0; i < elf_count() && !r; i++) {
        elf_lib *l = elf_get(i);
        l_dl_phdr_info info = { 0 };
        info.dlpi_addr = (uint64_t)(uintptr_t)l->base;
        info.dlpi_name = l->path;
        info.dlpi_phdr = l->phdr;
        info.dlpi_phnum = (uint16_t)l->phnum;
        info.dlpi_adds = (uint64_t)elf_count();
        r = cb(&info, sizeof info, data);
    }
    return r;
}

const shim_entry shims_dl[] = {
    SHIM(dlopen), SHIM(android_dlopen_ext), SHIM(dlsym), SHIM(dlclose), SHIM(dlerror), SHIM(dladdr),
    SHIM(dl_iterate_phdr),
    { 0 }
};
