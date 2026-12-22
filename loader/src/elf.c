// Minimal ELF64 x86_64 loader for Android shared objects.
#include "elf.h"
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>

#define MAX_LIBS 32
static elf_lib *g_libs[MAX_LIBS];
static int g_nlibs;

void *stub_make_func(const char *lib, const char *name);
void *stub_make_data(const char *lib, const char *name, size_t size);

int elf_count(void) { return g_nlibs; }
elf_lib *elf_get(int i) { return (i >= 0 && i < g_nlibs) ? g_libs[i] : NULL; }
const char *elf_name(elf_lib *l) { return l->name; }
uintptr_t elf_base(elf_lib *l) { return (uintptr_t)l->base; }

elf_lib *elf_find_by_addr(uintptr_t a) {
    for (int i = 0; i < g_nlibs; i++)
        if (a >= (uintptr_t)g_libs[i]->base && a < (uintptr_t)g_libs[i]->base + g_libs[i]->span) return g_libs[i];
    return NULL;
}

elf_lib *elf_find_by_name(const char *name) {
    const char *b = strrchr(name, '/');
    b = b ? b + 1 : name;
    for (int i = 0; i < g_nlibs; i++)
        if (!strcmp(g_libs[i]->name, b)) return g_libs[i];
    return NULL;
}

static int cmp_export_name(const void *a, const void *b) {
    return strcmp(((const elf_export *)a)->name, ((const elf_export *)b)->name);
}
static int cmp_export_addr(const void *a, const void *b) {
    uintptr_t x = ((const elf_export *)a)->addr, y = ((const elf_export *)b)->addr;
    return x < y ? -1 : x > y;
}

void *elf_sym(elf_lib *l, const char *name) {
    elf_export key = { name, 0 };
    elf_export *e = bsearch(&key, l->exports, l->nexports, sizeof *e, cmp_export_name);
    return e ? (void *)e->addr : NULL;
}

const char *elf_nearest_symbol(elf_lib *l, uintptr_t addr, uintptr_t *sym_addr) {
    size_t lo = 0, hi = l->nby_addr;
    while (lo < hi) {  // last entry with addr <= target
        size_t mid = (lo + hi) / 2;
        if (l->by_addr[mid].addr <= addr) lo = mid + 1; else hi = mid;
    }
    if (lo == 0) return NULL;
    if (sym_addr) *sym_addr = l->by_addr[lo - 1].addr;
    return l->by_addr[lo - 1].name;
}

static size_t count_syms_gnu_hash(const uint32_t *h) {
    uint32_t nbuckets = h[0], symoffset = h[1], bloom_size = h[2];
    const uint64_t *bloom = (const uint64_t *)(h + 4);
    const uint32_t *buckets = (const uint32_t *)(bloom + bloom_size);
    const uint32_t *chain = buckets + nbuckets;
    uint32_t last = 0;
    for (uint32_t i = 0; i < nbuckets; i++) if (buckets[i] > last) last = buckets[i];
    if (last < symoffset) return symoffset;
    while (!(chain[last - symoffset] & 1)) last++;
    return last + 1;
}

static uint8_t *read_file(const char *path, size_t *size) {
    wchar_t w[1100];
    utf8_to_w(path, w, 1100);
    HANDLE h = CreateFileW(w, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (h == INVALID_HANDLE_VALUE) return NULL;
    LARGE_INTEGER sz;
    GetFileSizeEx(h, &sz);
    uint8_t *buf = VirtualAlloc(NULL, (size_t)sz.QuadPart, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    size_t done = 0;
    while (buf && done < (size_t)sz.QuadPart) {
        DWORD chunk = (DWORD)min((size_t)sz.QuadPart - done, (size_t)1 << 30), got = 0;
        if (!ReadFile(h, buf + done, chunk, &got, NULL) || !got) { VirtualFree(buf, 0, MEM_RELEASE); buf = NULL; break; }
        done += got;
    }
    CloseHandle(h);
    *size = (size_t)sz.QuadPart;
    return buf;
}

// Resolves an undefined symbol. Order: shim table -> other loaded libraries -> weak NULL -> logging stub.
static uintptr_t resolve_import(elf_lib *l, const Elf64_Sym *s) {
    const char *name = l->dynstr + s->st_name;
    void *p = shim_lookup(name);
    if (p) { l->n_imports_shim++; return (uintptr_t)p; }
    for (int i = 0; i < g_nlibs; i++) {
        if (g_libs[i] == l) continue;
        if ((p = elf_sym(g_libs[i], name))) { l->n_imports_lib++; return (uintptr_t)p; }
    }
    if (ELF64_ST_BIND(s->st_info) == STB_WEAK) {
        l->n_imports_weak_null++;
        LOGD("%s: weak import %s -> NULL", l->name, name);
        return 0;
    }
    l->n_imports_stub++;
    if (ELF64_ST_TYPE(s->st_info) == STT_OBJECT) {
        LOGW("%s: data import %s has no shim, using a zeroed block", l->name, name);
        return (uintptr_t)stub_make_data(l->name, name, s->st_size ? s->st_size : 256);
    }
    return (uintptr_t)stub_make_func(l->name, name);
}

static uintptr_t sym_value(elf_lib *l, uint32_t idx, uintptr_t *cache) {
    if (cache[idx]) return cache[idx] == 1 ? 0 : cache[idx];
    const Elf64_Sym *s = &l->dynsym[idx];
    uintptr_t v;
    if (s->st_shndx != 0) {
        v = (uintptr_t)l->base + s->st_value;  // defined in this library
    } else {
        l->n_imports++;
        v = resolve_import(l, s);
    }
    cache[idx] = v ? v : 1;  // 1 marks "resolved to NULL"
    return v;
}

static bool apply_rela(elf_lib *l, const Elf64_Rela *r, size_t n, uintptr_t *cache) {
    for (size_t i = 0; i < n; i++) {
        uint32_t type = ELF64_R_TYPE(r[i].r_info), si = ELF64_R_SYM(r[i].r_info);
        uint64_t *where = (uint64_t *)(l->base + r[i].r_offset);
        switch (type) {
        case R_X86_64_NONE: break;
        case R_X86_64_RELATIVE: *where = (uintptr_t)l->base + r[i].r_addend; break;
        case R_X86_64_64: *where = sym_value(l, si, cache) + r[i].r_addend; break;
        case R_X86_64_GLOB_DAT:
        case R_X86_64_JUMP_SLOT: *where = sym_value(l, si, cache); break;
        default:
            LOGE("%s: unsupported relocation type %u at %#llx", l->name, type, (unsigned long long)r[i].r_offset);
            return false;
        }
    }
    l->n_rel += n;
    return true;
}

// Rewrites bionic TLS accesses so they work on Windows:
//   mov reg, fs:[0x28]  (stack canary)  -> mov reg, gs:[0x28]  (NT_TIB.ArbitraryUserPointer, free per-thread slot)
//   op  reg, fs:[0]     (TLS self ptr)  -> op  reg, gs:[0x30]  (NT_TIB.Self, unique per thread)
// The byte patterns were checked against a full disassembly (tools/fsscan.py): exact match.
void elf_patch_fs_range(uint8_t *start, uint8_t *stop, size_t *n_canary, size_t *n_self) {
    uint8_t *p = start, *end = stop - 9;
    for (; p <= end; p++) {
        if (p[0] != 0x64 || (p[1] != 0x48 && p[1] != 0x4c)) continue;
        uint8_t op = p[2], modrm = p[3];
        if ((modrm & 0xC7) != 0x04 || p[4] != 0x25) continue;   // mod=00 rm=100 + SIB disp32 (absolute)
        uint32_t disp; memcpy(&disp, p + 5, 4);
        if (op == 0x8b && disp == 0x28) { p[0] = 0x65; (*n_canary)++; p += 8; }
        else if ((op == 0x8b || op == 0x3b) && disp == 0) {
            p[0] = 0x65; disp = 0x30; memcpy(p + 5, &disp, 4); (*n_self)++; p += 8;
        }
    }
}

static void patch_fs(elf_lib *l) {
    elf_patch_fs_range((uint8_t *)l->text_start, (uint8_t *)l->text_end, &l->n_fs_canary, &l->n_fs_self);
}

static void build_exports(elf_lib *l) {
    l->exports = calloc(l->nsyms, sizeof(elf_export));
    l->by_addr = calloc(l->nsyms, sizeof(elf_export));
    for (size_t i = 1; i < l->nsyms; i++) {
        const Elf64_Sym *s = &l->dynsym[i];
        int bind = ELF64_ST_BIND(s->st_info), type = ELF64_ST_TYPE(s->st_info);
        if (!s->st_shndx || !s->st_name) continue;
        elf_export e = { l->dynstr + s->st_name, (uintptr_t)l->base + s->st_value };
        if (bind == STB_GLOBAL || bind == STB_WEAK) l->exports[l->nexports++] = e;
        if (type == STT_FUNC) l->by_addr[l->nby_addr++] = e;
    }
    qsort(l->exports, l->nexports, sizeof(elf_export), cmp_export_name);
    qsort(l->by_addr, l->nby_addr, sizeof(elf_export), cmp_export_addr);
}

elf_lib *elf_load(const char *path) {
    if (g_nlibs >= MAX_LIBS) return NULL;
    size_t fsize;
    uint8_t *file = read_file(path, &fsize);
    if (!file) { LOGE("cannot read %s", path); return NULL; }
    const Elf64_Ehdr *eh = (const Elf64_Ehdr *)file;
    if (fsize < sizeof *eh || memcmp(eh->e_ident, "\x7f" "ELF", 4) || eh->e_ident[4] != 2 || eh->e_machine != 62) {
        LOGE("%s: not an ELF64 x86_64 file", path);
        VirtualFree(file, 0, MEM_RELEASE);
        return NULL;
    }
    elf_lib *l = calloc(1, sizeof *l);
    snprintf(l->path, sizeof l->path, "%s", path);
    const char *b = strrchr(path, '/'), *b2 = strrchr(path, '\\');
    if (b2 > b) b = b2;
    snprintf(l->name, sizeof l->name, "%s", b ? b + 1 : path);

    const Elf64_Phdr *ph = (const Elf64_Phdr *)(file + eh->e_phoff);
    uint64_t span = 0;
    for (int i = 0; i < eh->e_phnum; i++)
        if (ph[i].p_type == PT_LOAD && ph[i].p_vaddr + ph[i].p_memsz > span) span = ph[i].p_vaddr + ph[i].p_memsz;
    span = (span + 0xFFFF) & ~0xFFFFull;
    l->span = span;
    l->base = VirtualAlloc(NULL, span, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!l->base) { LOGE("%s: cannot reserve %llu bytes", l->name, (unsigned long long)span); return NULL; }

    for (int i = 0; i < eh->e_phnum; i++) {
        if (ph[i].p_type == PT_TLS) LOGW("%s: has PT_TLS (ELF TLS not supported yet)", l->name);
        if (ph[i].p_type != PT_LOAD) continue;
        memcpy(l->base + ph[i].p_vaddr, file + ph[i].p_offset, ph[i].p_filesz);
        if (ph[i].p_flags & PF_X) {
            l->text_start = (uintptr_t)l->base + ph[i].p_vaddr;
            l->text_end = l->text_start + ph[i].p_memsz;
        }
    }
    l->phnum = eh->e_phnum;
    l->phdr = (const Elf64_Phdr *)(l->base + eh->e_phoff);  // first PT_LOAD covers the headers (offset 0)
    for (int i = 0; i < eh->e_phnum; i++) {
        if (ph[i].p_type == PT_PHDR) l->phdr = (const Elf64_Phdr *)(l->base + ph[i].p_vaddr);
        if (ph[i].p_type == PT_DYNAMIC) l->dyn = (const Elf64_Dyn *)(l->base + ph[i].p_vaddr);
    }
    VirtualFree(file, 0, MEM_RELEASE);
    if (!l->dyn) { LOGE("%s: no PT_DYNAMIC", l->name); return NULL; }

    const Elf64_Rela *rela = NULL, *jmprel = NULL;
    size_t relasz = 0, pltrelsz = 0;
    const uint32_t *hash = NULL, *gnuhash = NULL;
    uint64_t needed_off[16]; int nneeded = 0;
    for (const Elf64_Dyn *d = l->dyn; d->d_tag != DT_NULL; d++) {
        uint8_t *p = l->base + d->d_val;
        switch (d->d_tag) {
        case DT_STRTAB: l->dynstr = (const char *)p; break;
        case DT_SYMTAB: l->dynsym = (const Elf64_Sym *)p; break;
        case DT_HASH: hash = (const uint32_t *)p; break;
        case DT_GNU_HASH: gnuhash = (const uint32_t *)p; break;
        case DT_RELA: rela = (const Elf64_Rela *)p; break;
        case DT_RELASZ: relasz = d->d_val; break;
        case DT_JMPREL: jmprel = (const Elf64_Rela *)p; break;
        case DT_PLTRELSZ: pltrelsz = d->d_val; break;
        case DT_INIT: l->init_func = (uintptr_t)p; break;
        case DT_INIT_ARRAY: l->init_array = (uintptr_t *)p; break;
        case DT_INIT_ARRAYSZ: l->init_count = d->d_val / 8; break;
        case DT_FINI_ARRAY: l->fini_array = (uintptr_t *)p; break;
        case DT_FINI_ARRAYSZ: l->fini_count = d->d_val / 8; break;
        case DT_NEEDED: if (nneeded < 16) needed_off[nneeded++] = d->d_val; break;
        case 0x6000000f: /* DT_ANDROID_REL */ case 0x60000011: /* DT_ANDROID_RELA */ case 0x24: /* DT_RELR */
            LOGE("%s: packed relocations (tag %#llx) not supported yet", l->name, (unsigned long long)d->d_tag);
            return NULL;
        }
    }
    for (int i = 0; i < nneeded; i++) snprintf(l->needed[i], 128, "%s", l->dynstr + needed_off[i]);
    l->nneeded = nneeded;
    l->nsyms = hash ? hash[1] : gnuhash ? count_syms_gnu_hash(gnuhash) : 0;
    build_exports(l);

    g_libs[g_nlibs++] = l;  // registered before relocating so dladdr/crash reports can see it

    uintptr_t *cache = calloc(l->nsyms ? l->nsyms : 1, sizeof(uintptr_t));
    bool ok = apply_rela(l, rela, relasz / sizeof(Elf64_Rela), cache) &&
              apply_rela(l, jmprel, pltrelsz / sizeof(Elf64_Rela), cache);
    free(cache);
    if (!ok) return NULL;

    patch_fs(l);

    // Executable segment: RX. Everything else stays RW (RELRO not enforced).
    DWORD old;
    uintptr_t ts = l->text_start & ~0xFFFull, te = (l->text_end + 0xFFF) & ~0xFFFull;
    VirtualProtect((void *)ts, te - ts, PAGE_EXECUTE_READ, &old);
    FlushInstructionCache(GetCurrentProcess(), (void *)ts, te - ts);

    LOGI("loaded %s at %p (span %.1f MB): %zu relocs, %zu imports [shim %zu, lib %zu, stub %zu, weak-null %zu], "
         "fs patches: canary %zu, self %zu, %zu exports, %zu constructors",
         l->name, l->base, span / 1048576.0, l->n_rel, l->n_imports, l->n_imports_shim, l->n_imports_lib,
         l->n_imports_stub, l->n_imports_weak_null, l->n_fs_canary, l->n_fs_self, l->nexports, l->init_count);
    return l;
}

typedef void (SYSV *init_fn)(int, char **, char **);
extern char **g_shim_environ;

void elf_run_init(elf_lib *l) {
    if (l->initialized) return;
    l->initialized = true;
    static char *argv[] = { "app_process", NULL };
    if (l->init_func) {
        LOGD("%s: DT_INIT %p", l->name, (void *)l->init_func);
        ((init_fn)l->init_func)(1, argv, g_shim_environ);
    }
    for (size_t i = 0; i < l->init_count; i++) {
        uintptr_t f = l->init_array[i];
        if (!f || f == (uintptr_t)-1) continue;
        LOGT("%s: constructor %zu/%zu at +%#llx", l->name, i + 1, l->init_count, (unsigned long long)(f - (uintptr_t)l->base));
        ((init_fn)f)(1, argv, g_shim_environ);
    }
    LOGI("%s: %zu constructors executed", l->name, l->init_count);
}
