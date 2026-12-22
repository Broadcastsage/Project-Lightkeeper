#pragma once
#include "common.h"

typedef uint64_t Elf64_Addr, Elf64_Off, Elf64_Xword;
typedef int64_t Elf64_Sxword;
typedef uint32_t Elf64_Word;
typedef uint16_t Elf64_Half;

typedef struct {
    unsigned char e_ident[16];
    Elf64_Half e_type, e_machine;
    Elf64_Word e_version;
    Elf64_Addr e_entry;
    Elf64_Off e_phoff, e_shoff;
    Elf64_Word e_flags;
    Elf64_Half e_ehsize, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx;
} Elf64_Ehdr;

typedef struct {
    Elf64_Word p_type, p_flags;
    Elf64_Off p_offset;
    Elf64_Addr p_vaddr, p_paddr;
    Elf64_Xword p_filesz, p_memsz, p_align;
} Elf64_Phdr;

typedef struct { Elf64_Sxword d_tag; Elf64_Xword d_val; } Elf64_Dyn;

typedef struct {
    Elf64_Word st_name;
    unsigned char st_info, st_other;
    Elf64_Half st_shndx;
    Elf64_Addr st_value;
    Elf64_Xword st_size;
} Elf64_Sym;

typedef struct { Elf64_Addr r_offset; Elf64_Xword r_info; Elf64_Sxword r_addend; } Elf64_Rela;

enum { PT_LOAD = 1, PT_DYNAMIC = 2, PT_PHDR = 6, PT_TLS = 7 };
enum { PF_X = 1, PF_W = 2, PF_R = 4 };
enum {
    DT_NULL = 0, DT_NEEDED = 1, DT_PLTRELSZ = 2, DT_HASH = 4, DT_STRTAB = 5, DT_SYMTAB = 6,
    DT_RELA = 7, DT_RELASZ = 8, DT_INIT = 12, DT_FINI = 13, DT_SONAME = 14, DT_JMPREL = 23,
    DT_INIT_ARRAY = 25, DT_FINI_ARRAY = 26, DT_INIT_ARRAYSZ = 27, DT_FINI_ARRAYSZ = 28,
    DT_GNU_HASH = 0x6ffffef5,
};
enum { R_X86_64_NONE = 0, R_X86_64_64 = 1, R_X86_64_GLOB_DAT = 6, R_X86_64_JUMP_SLOT = 7, R_X86_64_RELATIVE = 8 };
enum { STB_LOCAL = 0, STB_GLOBAL = 1, STB_WEAK = 2 };
enum { STT_NOTYPE = 0, STT_OBJECT = 1, STT_FUNC = 2, STT_TLS = 6, STT_GNU_IFUNC = 10 };
#define ELF64_R_SYM(i) ((uint32_t)((i) >> 32))
#define ELF64_R_TYPE(i) ((uint32_t)(i))
#define ELF64_ST_BIND(i) ((i) >> 4)
#define ELF64_ST_TYPE(i) ((i) & 0xf)

typedef struct { const char *name; uintptr_t addr; } elf_export;

typedef struct elf_lib {
    char name[128];
    char path[1024];
    uint8_t *base;
    size_t span;
    const Elf64_Phdr *phdr;
    int phnum;
    const Elf64_Dyn *dyn;
    const Elf64_Sym *dynsym;
    size_t nsyms;
    const char *dynstr;
    uintptr_t text_start, text_end;     // executable segment
    uintptr_t init_func;
    uintptr_t *init_array; size_t init_count;
    uintptr_t *fini_array; size_t fini_count;
    char needed[16][128]; int nneeded;
    elf_export *exports; size_t nexports; // sorted by name
    elf_export *by_addr; size_t nby_addr; // functions sorted by address (for symbolization)
    // statistics
    size_t n_rel, n_imports, n_imports_shim, n_imports_lib, n_imports_stub, n_imports_weak_null;
    size_t n_fs_canary, n_fs_self;
    bool initialized;
} elf_lib;

// Loads, relocates and patches the library (does not run constructors).
elf_lib *elf_load(const char *path);
// Runs DT_INIT and DT_INIT_ARRAY.
void elf_run_init(elf_lib *l);
// Rewrites bionic TLS accesses (fs:[0x28], fs:[0]) in a code range; see elf.c.
void elf_patch_fs_range(uint8_t *start, uint8_t *stop, size_t *n_canary, size_t *n_self);
