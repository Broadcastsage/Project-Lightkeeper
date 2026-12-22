// Read-only access to the APK (ZIP): central directory index + a small inflate implementation.
#include "common.h"
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct { char *name; uint64_t local_off, data_off; uint32_t csize, usize; uint16_t method; } apk_entry;
static apk_entry *g_ent;
static size_t g_nent;
static HANDLE g_apk = INVALID_HANDLE_VALUE;
static SRWLOCK g_apk_lock = SRWLOCK_INIT;

static bool read_at(uint64_t off, void *buf, size_t n) {
    OVERLAPPED ov = { 0 };
    ov.Offset = (DWORD)off; ov.OffsetHigh = (DWORD)(off >> 32);
    DWORD got = 0;
    return ReadFile(g_apk, buf, (DWORD)n, &got, &ov) && got == n;
}

static int cmp_ent(const void *a, const void *b) { return strcmp(((const apk_entry *)a)->name, ((const apk_entry *)b)->name); }

bool apk_open(const char *path) {
    wchar_t w[1100];
    utf8_to_w(path, w, 1100);
    g_apk = CreateFileW(w, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_FLAG_RANDOM_ACCESS, NULL);
    if (g_apk == INVALID_HANDLE_VALUE) { LOGE("apk: cannot open %s", path); return false; }
    LARGE_INTEGER sz;
    GetFileSizeEx(g_apk, &sz);
    // End of central directory: last 64 KB + 22 bytes
    size_t tail = (size_t)(sz.QuadPart < 65558 ? sz.QuadPart : 65558);
    uint8_t *t = malloc(tail);
    read_at((uint64_t)sz.QuadPart - tail, t, tail);
    long eocd = -1;
    for (long i = (long)tail - 22; i >= 0; i--) if (!memcmp(t + i, "PK\5\6", 4)) { eocd = i; break; }
    if (eocd < 0) { LOGE("apk: no end of central directory"); free(t); return false; }
    uint16_t n; uint32_t cd_size, cd_off;
    memcpy(&n, t + eocd + 10, 2); memcpy(&cd_size, t + eocd + 12, 4); memcpy(&cd_off, t + eocd + 16, 4);
    free(t);
    uint8_t *cd = malloc(cd_size);
    read_at(cd_off, cd, cd_size);
    g_ent = calloc(n, sizeof *g_ent);
    size_t p = 0;
    for (uint16_t i = 0; i < n && p + 46 <= cd_size; i++) {
        if (memcmp(cd + p, "PK\1\2", 4)) break;
        apk_entry *e = &g_ent[g_nent++];
        uint16_t nl, xl, cl;
        memcpy(&e->method, cd + p + 10, 2); memcpy(&e->csize, cd + p + 20, 4); memcpy(&e->usize, cd + p + 24, 4);
        memcpy(&nl, cd + p + 28, 2); memcpy(&xl, cd + p + 30, 2); memcpy(&cl, cd + p + 32, 2);
        uint32_t lo; memcpy(&lo, cd + p + 42, 4);
        e->local_off = lo;
        e->name = malloc(nl + 1);
        memcpy(e->name, cd + p + 46, nl);
        e->name[nl] = 0;
        p += 46 + nl + xl + cl;
    }
    free(cd);
    qsort(g_ent, g_nent, sizeof *g_ent, cmp_ent);
    LOGI("apk: %s, %zu entries", path, g_nent);
    return true;
}

HANDLE apk_handle(void) { return g_apk; }

static apk_entry *find(const char *name) {
    apk_entry key = { (char *)name };
    return bsearch(&key, g_ent, g_nent, sizeof key, cmp_ent);
}

static uint64_t data_offset(apk_entry *e) {
    if (!e->data_off) {
        uint8_t lh[30];
        read_at(e->local_off, lh, 30);
        uint16_t nl, xl;
        memcpy(&nl, lh + 26, 2); memcpy(&xl, lh + 28, 2);
        e->data_off = e->local_off + 30 + nl + xl;
    }
    return e->data_off;
}

// ---- inflate (RFC 1951) ----
typedef struct { const uint8_t *in; size_t inlen, inpos; uint32_t bitbuf; int bitcnt; uint8_t *out; size_t outlen, outpos; } inf_state;
typedef struct { uint16_t count[16], symbol[288]; } huff;

static int bits(inf_state *s, int need) {
    uint32_t v = s->bitbuf;
    while (s->bitcnt < need) {
        if (s->inpos >= s->inlen) return -1;
        v |= (uint32_t)s->in[s->inpos++] << s->bitcnt;
        s->bitcnt += 8;
    }
    s->bitbuf = v >> need;
    s->bitcnt -= need;
    return (int)(v & ((1u << need) - 1));
}
static int decode(inf_state *s, const huff *h) {
    int code = 0, first = 0, index = 0;
    for (int len = 1; len < 16; len++) {
        int b = bits(s, 1);
        if (b < 0) return -1;
        code |= b;
        int count = h->count[len];
        if (code - count < first) return h->symbol[index + (code - first)];
        index += count; first += count; first <<= 1; code <<= 1;
    }
    return -2;
}
static void build(huff *h, const uint16_t *len, int n) {
    uint16_t offs[16];
    memset(h->count, 0, sizeof h->count);
    for (int i = 0; i < n; i++) h->count[len[i]]++;
    h->count[0] = 0;
    offs[1] = 0;
    for (int i = 1; i < 15; i++) offs[i + 1] = offs[i] + h->count[i];
    for (int i = 0; i < n; i++) if (len[i]) h->symbol[offs[len[i]]++] = (uint16_t)i;
}
static const uint16_t LBASE[29] = { 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258 };
static const uint16_t LEXT[29] = { 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0 };
static const uint16_t DBASE[30] = { 1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577 };
static const uint16_t DEXT[30] = { 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13 };

static int codes(inf_state *s, const huff *lc, const huff *dc) {
    for (;;) {
        int sym = decode(s, lc);
        if (sym < 0) return -1;
        if (sym < 256) { if (s->outpos >= s->outlen) return -2; s->out[s->outpos++] = (uint8_t)sym; }
        else if (sym == 256) return 0;
        else {
            sym -= 257;
            if (sym >= 29) return -3;
            int e = bits(s, LEXT[sym]); if (e < 0) return -1;
            int len = LBASE[sym] + e;
            int ds = decode(s, dc); if (ds < 0 || ds >= 30) return -3;
            e = bits(s, DEXT[ds]); if (e < 0) return -1;
            size_t dist = DBASE[ds] + e;
            if (dist > s->outpos || s->outpos + len > s->outlen) return -4;
            for (int i = 0; i < len; i++, s->outpos++) s->out[s->outpos] = s->out[s->outpos - dist];
        }
    }
}
static int inflate_raw(const uint8_t *in, size_t inlen, uint8_t *out, size_t outlen) {
    inf_state s = { in, inlen, 0, 0, 0, out, outlen, 0 };
    int last;
    do {
        last = bits(&s, 1);
        int type = bits(&s, 2);
        if (last < 0 || type < 0) return -1;
        if (type == 0) {  // stored
            s.bitbuf = 0; s.bitcnt = 0;
            if (s.inpos + 4 > inlen) return -1;
            uint16_t len = (uint16_t)(in[s.inpos] | in[s.inpos + 1] << 8);
            s.inpos += 4;
            if (s.inpos + len > inlen || s.outpos + len > outlen) return -1;
            memcpy(out + s.outpos, in + s.inpos, len);
            s.inpos += len; s.outpos += len;
        } else if (type == 1) {  // fixed Huffman
            static huff lc, dc; static bool init;
            if (!init) {
                uint16_t l[288];
                int i = 0;
                for (; i < 144; i++) l[i] = 8;
                for (; i < 256; i++) l[i] = 9;
                for (; i < 280; i++) l[i] = 7;
                for (; i < 288; i++) l[i] = 8;
                build(&lc, l, 288);
                for (i = 0; i < 30; i++) l[i] = 5;
                build(&dc, l, 30);
                init = true;
            }
            if (codes(&s, &lc, &dc)) return -1;
        } else if (type == 2) {  // dynamic Huffman
            static const uint8_t order[19] = { 16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15 };
            int nlen = bits(&s, 5) + 257, ndist = bits(&s, 5) + 1, ncode = bits(&s, 4) + 4;
            uint16_t lengths[320] = { 0 };
            for (int i = 0; i < ncode; i++) lengths[order[i]] = (uint16_t)bits(&s, 3);
            huff lc, dc;
            build(&lc, lengths, 19);
            int i = 0;
            while (i < nlen + ndist) {
                int sym = decode(&s, &lc);
                if (sym < 0) return -1;
                if (sym < 16) lengths[i++] = (uint16_t)sym;
                else {
                    int rep, val = 0;
                    if (sym == 16) { if (!i) return -1; val = lengths[i - 1]; rep = 3 + bits(&s, 2); }
                    else if (sym == 17) rep = 3 + bits(&s, 3);
                    else rep = 11 + bits(&s, 7);
                    if (i + rep > nlen + ndist) return -1;
                    while (rep--) lengths[i++] = (uint16_t)val;
                }
            }
            build(&lc, lengths, nlen);
            build(&dc, lengths + nlen, ndist);
            if (codes(&s, &lc, &dc)) return -1;
        } else return -1;
    } while (!last);
    return (int)s.outpos;
}

// ---- public API ----
typedef struct apk_file {
    apk_entry *e;
    uint8_t *mem;      // inflated content (deflated entries)
    uint64_t pos;
} apk_file;

apk_file *apk_file_open(const char *name) {
    apk_entry *e = find(name);
    if (!e) return NULL;
    apk_file *f = calloc(1, sizeof *f);
    f->e = e;
    AcquireSRWLockExclusive(&g_apk_lock);
    uint64_t off = data_offset(e);
    ReleaseSRWLockExclusive(&g_apk_lock);
    if (e->method == 8) {
        uint8_t *comp = malloc(e->csize ? e->csize : 1);
        f->mem = malloc(e->usize ? e->usize : 1);
        if (!read_at(off, comp, e->csize) || inflate_raw(comp, e->csize, f->mem, e->usize) != (int)e->usize)
            LOGW("apk: inflate failed for %s", name);
        free(comp);
    } else if (e->method != 0) {
        LOGW("apk: %s uses unsupported compression %u", name, e->method);
    }
    return f;
}
int64_t apk_file_read(apk_file *f, void *buf, size_t n) {
    uint64_t left = f->e->usize - f->pos;
    if (n > left) n = (size_t)left;
    if (!n) return 0;
    if (f->mem) memcpy(buf, f->mem + f->pos, n);
    else if (!read_at(data_offset(f->e) + f->pos, buf, n)) return -1;
    f->pos += n;
    return (int64_t)n;
}
int64_t apk_file_seek(apk_file *f, int64_t off, int whence) {
    int64_t base = whence == 0 ? 0 : whence == 1 ? (int64_t)f->pos : (int64_t)f->e->usize;
    if (base + off < 0 || base + off > (int64_t)f->e->usize) return -1;
    f->pos = (uint64_t)(base + off);
    return (int64_t)f->pos;
}
uint64_t apk_file_length(apk_file *f) { return f->e->usize; }
uint64_t apk_file_remaining(apk_file *f) { return f->e->usize - f->pos; }
// Stored (uncompressed) entries can be read directly from the APK file at an offset.
bool apk_file_span(apk_file *f, uint64_t *start, uint64_t *len) {
    if (f->e->method != 0) return false;
    *start = data_offset(f->e);
    *len = f->e->usize;
    return true;
}
const void *apk_file_buffer(apk_file *f) {
    if (!f->mem) {
        f->mem = malloc(f->e->usize ? f->e->usize : 1);
        read_at(data_offset(f->e), f->mem, f->e->usize);
    }
    return f->mem;
}
void apk_file_close(apk_file *f) { free(f->mem); free(f); }

// Directory listing under assets/: returns the next direct child name after *cursor.
const char *apk_dir_next(const char *dir, size_t *cursor) {
    size_t dl = strlen(dir);
    for (; *cursor < g_nent; (*cursor)++) {
        const char *n = g_ent[*cursor].name;
        if (strncmp(n, dir, dl) || (dl && n[dl] != '/')) continue;
        const char *rest = n + dl + (dl ? 1 : 0);
        if (!*rest || strchr(rest, '/')) continue;  // only files directly inside
        (*cursor)++;
        return rest;
    }
    return NULL;
}
