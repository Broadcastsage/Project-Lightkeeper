// printf/scanf family. The game passes SysV va_lists, so formatting is done by our own engine,
// delegating individual conversions to the CRT with fixed-size arguments.
#include "common.h"
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

// ---- SysV va_list access ----
uint64_t sysv_va_gp(sysv_va *va) {
    uint64_t v;
    if (va->gp_offset < 48) { memcpy(&v, va->reg_save_area + va->gp_offset, 8); va->gp_offset += 8; }
    else { memcpy(&v, va->overflow_arg_area, 8); va->overflow_arg_area += 8; }
    return v;
}
double sysv_va_fp(sysv_va *va) {
    double v;
    if (va->fp_offset < 176) { memcpy(&v, va->reg_save_area + va->fp_offset, 8); va->fp_offset += 16; }
    else { memcpy(&v, va->overflow_arg_area, 8); va->overflow_arg_area += 8; }
    return v;
}
static double x87_to_double(const uint8_t *p) {
    uint64_t mant; uint16_t se;
    memcpy(&mant, p, 8); memcpy(&se, p + 8, 2);
    int sign = se >> 15, exp = se & 0x7fff;
    double r;
    if (exp == 0 && mant == 0) r = 0.0;
    else if (exp == 0x7fff) r = (mant << 1) ? NAN : INFINITY;
    else r = ldexp((double)mant, exp - 16383 - 63);
    return sign ? -r : r;
}
double sysv_va_ld(sysv_va *va) {
    uintptr_t p = ((uintptr_t)va->overflow_arg_area + 15) & ~(uintptr_t)15;
    va->overflow_arg_area = (uint8_t *)p + 16;
    return x87_to_double((const uint8_t *)p);
}

const char *shim_strerror_str(int e);

// ---- formatting engine ----
static void pad(fmt_sink out, void *ctx, char c, int n) {
    char buf[64];
    memset(buf, c, sizeof buf);
    while (n > 0) { int k = n < 64 ? n : 64; out(ctx, buf, k); n -= k; }
}
static int emit_padded(fmt_sink out, void *ctx, const char *s, int len, int width, bool left) {
    int padn = width > len ? width - len : 0;
    if (!left) pad(out, ctx, ' ', padn);
    out(ctx, s, len);
    if (left) pad(out, ctx, ' ', padn);
    return len + padn;
}

int fmt_format(fmt_sink out, void *ctx, const char *f, sysv_va *va) {
    int total = 0;
    char tmp[512];
    while (*f) {
        if (*f != '%') {
            const char *s = f;
            while (*f && *f != '%') f++;
            out(ctx, s, f - s);
            total += (int)(f - s);
            continue;
        }
        f++;
        if (*f == '%') { out(ctx, "%", 1); total++; f++; continue; }
        char spec[48]; int sp = 0;
        spec[sp++] = '%';
        bool left = false;
        while (*f && strchr("-+ #0'", *f)) {
            if (*f == '-') left = true;
            if (*f != '\'' && sp < 10) spec[sp++] = *f;
            f++;
        }
        int width = -1, prec = -1;
        if (*f == '*') {
            width = (int)sysv_va_gp(va); f++;
            if (width < 0) { width = -width; left = true; spec[sp++] = '-'; }
        } else if (*f >= '0' && *f <= '9') {
            width = 0;
            while (*f >= '0' && *f <= '9') width = width * 10 + (*f++ - '0');
        }
        if (*f == '.') {
            f++; prec = 0;
            if (*f == '*') { prec = (int)sysv_va_gp(va); f++; }
            else while (*f >= '0' && *f <= '9') prec = prec * 10 + (*f++ - '0');
        }
        if (width >= 0) sp += snprintf(spec + sp, sizeof spec - sp, "%d", width);
        if (prec >= 0) sp += snprintf(spec + sp, sizeof spec - sp, ".%d", prec);
        // length modifier: 0 int, 1 char, 2 short, 3 64-bit, 4 long double
        int len = 0;
        if (f[0] == 'h' && f[1] == 'h') { len = 1; f += 2; }
        else if (*f == 'h') { len = 2; f++; }
        else if (f[0] == 'l' && f[1] == 'l') { len = 3; f += 2; }
        else if (*f == 'l') { len = 5; f++; }  // 'l': 64-bit integers, wide chars/strings
        else if (*f == 'j' || *f == 'z' || *f == 't' || *f == 'q') { len = 3; f++; }
        else if (*f == 'L') { len = 4; f++; }
        char conv = *f ? *f++ : 0;
        switch (conv) {
        case 'd': case 'i': {
            uint64_t raw = sysv_va_gp(va);
            int64_t v = len == 1 ? (signed char)raw : len == 2 ? (short)raw : (len == 3 || len == 5) ? (int64_t)raw : (int)raw;
            spec[sp] = 'l'; spec[sp + 1] = 'l'; spec[sp + 2] = conv; spec[sp + 3] = 0;
            int n = snprintf(tmp, sizeof tmp, spec, (long long)v);
            out(ctx, tmp, n < (int)sizeof tmp ? n : (int)sizeof tmp - 1); total += n;
            break;
        }
        case 'u': case 'o': case 'x': case 'X': {
            uint64_t raw = sysv_va_gp(va);
            uint64_t v = len == 1 ? (unsigned char)raw : len == 2 ? (unsigned short)raw : (len == 3 || len == 5) ? raw : (unsigned)raw;
            spec[sp] = 'l'; spec[sp + 1] = 'l'; spec[sp + 2] = conv; spec[sp + 3] = 0;
            int n = snprintf(tmp, sizeof tmp, spec, (unsigned long long)v);
            out(ctx, tmp, n < (int)sizeof tmp ? n : (int)sizeof tmp - 1); total += n;
            break;
        }
        case 'p': {
            uint64_t v = sysv_va_gp(va);
            int n = snprintf(tmp, sizeof tmp, "0x%llx", (unsigned long long)v);
            total += emit_padded(out, ctx, tmp, n, width, left);
            break;
        }
        case 'c': {
            uint32_t c = (uint32_t)sysv_va_gp(va);
            int n = 1;
            if (len == 5 && c >= 0x80) n = w_to_utf8((wchar_t[]){ (wchar_t)c, 0 }, tmp, sizeof tmp);
            else tmp[0] = (char)c;
            total += emit_padded(out, ctx, tmp, n, width, left);
            break;
        }
        case 's': {
            const void *p = (const void *)(uintptr_t)sysv_va_gp(va);
            if (!p) { total += emit_padded(out, ctx, "(null)", prec >= 0 && prec < 6 ? prec : 6, width, left); break; }
            if (len == 5) {  // UTF-32 string
                const uint32_t *w = p;
                char *buf = NULL; size_t cap = 0, n = 0;
                for (size_t i = 0; w[i] && (prec < 0 || (int)i < prec); i++) {
                    if (n + 4 >= cap) { cap = cap ? cap * 2 : 64; buf = realloc(buf, cap); }
                    uint32_t c = w[i];
                    if (c < 0x80) buf[n++] = (char)c;
                    else if (c < 0x800) { buf[n++] = (char)(0xC0 | (c >> 6)); buf[n++] = (char)(0x80 | (c & 0x3F)); }
                    else if (c < 0x10000) { buf[n++] = (char)(0xE0 | (c >> 12)); buf[n++] = (char)(0x80 | ((c >> 6) & 0x3F)); buf[n++] = (char)(0x80 | (c & 0x3F)); }
                    else { buf[n++] = (char)(0xF0 | (c >> 18)); buf[n++] = (char)(0x80 | ((c >> 12) & 0x3F)); buf[n++] = (char)(0x80 | ((c >> 6) & 0x3F)); buf[n++] = (char)(0x80 | (c & 0x3F)); }
                }
                total += emit_padded(out, ctx, buf ? buf : "", (int)n, width, left);
                free(buf);
            } else {
                const char *s = p;
                int n = prec >= 0 ? (int)strnlen(s, prec) : (int)strlen(s);
                total += emit_padded(out, ctx, s, n, width, left);
            }
            break;
        }
        case 'f': case 'F': case 'e': case 'E': case 'g': case 'G': case 'a': case 'A': {
            double v = len == 4 ? sysv_va_ld(va) : sysv_va_fp(va);
            spec[sp] = conv; spec[sp + 1] = 0;
            int n = snprintf(tmp, sizeof tmp, spec, v);
            if (n >= (int)sizeof tmp) {
                char *big = malloc(n + 1);
                snprintf(big, n + 1, spec, v);
                out(ctx, big, n);
                free(big);
            } else out(ctx, tmp, n);
            total += n;
            break;
        }
        case 'n': {
            void *p = (void *)(uintptr_t)sysv_va_gp(va);
            if (len == 1) *(signed char *)p = (signed char)total;
            else if (len == 2) *(short *)p = (short)total;
            else if (len == 3 || len == 5) *(int64_t *)p = total;
            else *(int *)p = total;
            break;
        }
        case 'm': {
            const char *s = shim_strerror_str(*shim_errno_ptr());
            total += emit_padded(out, ctx, s, (int)strlen(s), width, left);
            break;
        }
        default:  // unknown conversion: print it literally
            out(ctx, "%", 1); total++;
            if (conv) { out(ctx, &conv, 1); total++; }
            break;
        }
    }
    return total;
}

// ---- sinks ----
typedef struct { char *buf; size_t size, pos; } buf_sink;
static void buf_out(void *c, const char *s, size_t n) {
    buf_sink *b = c;
    if (b->size && b->pos < b->size - 1) {
        size_t k = b->size - 1 - b->pos;
        if (k > n) k = n;
        memcpy(b->buf + b->pos, s, k);
    }
    b->pos += n;
}
int fmt_vsnprintf(char *buf, size_t size, const char *fmt, sysv_va *va) {
    buf_sink b = { buf, size, 0 };
    int n = fmt_format(buf_out, &b, fmt, va);
    if (size) buf[b.pos < size ? b.pos : size - 1] = 0;
    return n;
}

typedef struct { char *buf; size_t cap, len; } dyn_sink;
static void dyn_out(void *c, const char *s, size_t n) {
    dyn_sink *d = c;
    if (d->len + n + 1 > d->cap) {
        while (d->len + n + 1 > d->cap) d->cap = d->cap ? d->cap * 2 : 256;
        d->buf = realloc(d->buf, d->cap);
    }
    memcpy(d->buf + d->len, s, n);
    d->len += n;
    d->buf[d->len] = 0;
}
// Formats into a malloc'd (CRT) string.
static char *fmt_alloc(const char *fmt, sysv_va *va, int *outlen) {
    dyn_sink d = { 0 };
    fmt_format(dyn_out, &d, fmt, va);
    if (!d.buf) d.buf = calloc(1, 1);
    if (outlen) *outlen = (int)d.len;
    return d.buf;
}

// stdio.c
void *stdio_stdout(void);
int stdio_write(void *fp, const char *s, size_t n);
typedef struct { void *fp; } file_sink;
static void file_out(void *c, const char *s, size_t n) { stdio_write(((file_sink *)c)->fp, s, n); }

// ---- exported functions ----
static SYSV int sh_vsnprintf(char *b, size_t n, const char *fmt, sysv_va *va) { return fmt_vsnprintf(b, n, fmt, va); }
static SYSV int sh___vsnprintf_chk(char *b, size_t n, int flags, size_t bl, const char *fmt, sysv_va *va) {
    if (n > bl) shim_abort("__vsnprintf_chk overflow");
    return fmt_vsnprintf(b, n, fmt, va);
}
static SYSV int sh___vsprintf_chk(char *b, int flags, size_t bl, const char *fmt, sysv_va *va) {
    int n = fmt_vsnprintf(b, bl, fmt, va);
    if ((size_t)n >= bl) shim_abort("__vsprintf_chk overflow");
    return n;
}
static SYSV int sh_vfprintf(void *fp, const char *fmt, sysv_va *va) {
    file_sink s = { fp };
    return fmt_format(file_out, &s, fmt, va);
}
static SYSV int sh_vasprintf(char **out, const char *fmt, sysv_va *va) {
    int n;
    char *s = fmt_alloc(fmt, va, &n);
    *out = shim_strdup(s);
    free(s);
    return n;
}
SYSV int shv_printf(const char *fmt, sysv_va *va) { return sh_vfprintf(stdio_stdout(), fmt, va); }
SYSV int shv_fprintf(void *fp, const char *fmt, sysv_va *va) { return sh_vfprintf(fp, fmt, va); }
SYSV int shv_sprintf(char *b, const char *fmt, sysv_va *va) { return fmt_vsnprintf(b, (size_t)INT32_MAX, fmt, va); }
SYSV int shv_snprintf(char *b, size_t n, const char *fmt, sysv_va *va) { return fmt_vsnprintf(b, n, fmt, va); }
SYSV void shv_syslog(int prio, const char *fmt, sysv_va *va) {
    char *s = fmt_alloc(fmt, va, NULL);
    log_msg(LOG_INFO, "syslog", "%s", s);
    free(s);
}
SYSV int shv_swprintf(uint32_t *buf, size_t n, const uint32_t *wfmt, sysv_va *va) {
    char fmt[512];
    size_t i = 0;
    for (; i < sizeof fmt - 1 && wfmt[i]; i++) fmt[i] = (char)wfmt[i];
    fmt[i] = 0;
    char *s = fmt_alloc(fmt, va, NULL);
    size_t o = 0;
    const uint8_t *p = (const uint8_t *)s;
    while (*p && o + 1 < n) {  // UTF-8 -> UTF-32
        uint32_t c = *p++;
        if (c >= 0xF0) { c = ((c & 7) << 18) | ((p[0] & 63) << 12) | ((p[1] & 63) << 6) | (p[2] & 63); p += 3; }
        else if (c >= 0xE0) { c = ((c & 15) << 12) | ((p[0] & 63) << 6) | (p[1] & 63); p += 2; }
        else if (c >= 0xC0) { c = ((c & 31) << 6) | (p[0] & 63); p += 1; }
        buf[o++] = c;
    }
    bool fit = !*p;
    if (n) buf[o] = 0;
    free(s);
    return fit ? (int)o : -1;
}

// ---- Android log ----
static const char *prio_name(int p) {
    static const char *n[] = { "?", "?", "V", "D", "I", "W", "E", "F", "S" };
    return (p >= 0 && p <= 8) ? n[p] : "?";
}
static SYSV int sh___android_log_vprint(int prio, const char *tag, const char *fmt, sysv_va *va) {
    int n;
    char *s = fmt_alloc(fmt, va, &n);
    while (n > 0 && (s[n - 1] == '\n' || s[n - 1] == '\r')) s[--n] = 0;
    int lvl = prio >= 6 ? LOG_ERR : prio == 5 ? LOG_WARN : prio == 4 ? LOG_INFO : LOG_DEBUG;
    if (lvl <= g_log_level) log_msg(lvl, "game", "%s/%s: %s", prio_name(prio), tag ? tag : "", s);
    free(s);
    return n;
}
SYSV int shv_android_log_print(int prio, const char *tag, const char *fmt, sysv_va *va) {
    return sh___android_log_vprint(prio, tag, fmt, va);
}

// ---- scanf: translate the format (Linux 'l' = 64-bit) and call the CRT with the collected pointers ----
#define MAX_SCAN_ARGS 24
static int scan_prepare(const char *fmt, char *out, size_t outsz, void **args, sysv_va *va) {
    int nargs = 0;
    size_t o = 0;
    for (const char *f = fmt; *f && o < outsz - 4;) {
        if (*f != '%') { out[o++] = *f++; continue; }
        out[o++] = *f++;
        if (*f == '%') { out[o++] = *f++; continue; }
        bool suppress = false;
        if (*f == '*') { suppress = true; out[o++] = *f++; }
        while (*f >= '0' && *f <= '9') out[o++] = *f++;
        if (f[0] == 'l' && f[1] == 'l') { f += 2; out[o++] = 'l'; out[o++] = 'l'; }
        else if (*f == 'l') {
            f++;
            if (strchr("diouxXn", *f)) { out[o++] = 'l'; out[o++] = 'l'; }  // 64-bit long
            else if (*f == 'f' || *f == 'e' || *f == 'g' || *f == 'a') out[o++] = 'l';
            else out[o++] = 'l';
        }
        else if (*f == 'h' || *f == 'j' || *f == 'z' || *f == 't') { out[o++] = *f++; if (*f == 'h') out[o++] = *f++; }
        else if (*f == 'L') { f++; }  // long double read as double (precision loss accepted)
        if (*f == '[') {
            out[o++] = *f++;
            if (*f == '^') out[o++] = *f++;
            if (*f == ']') out[o++] = *f++;
            while (*f && *f != ']' && o < outsz - 2) out[o++] = *f++;
            if (*f) out[o++] = *f++;
        } else if (*f) out[o++] = *f++;
        if (!suppress) {
            if (nargs >= MAX_SCAN_ARGS) { LOGW("scanf: too many conversions in \"%s\"", fmt); break; }
            args[nargs++] = (void *)(uintptr_t)sysv_va_gp(va);
        }
    }
    out[o] = 0;
    return nargs;
}
#define SCAN_CALL(fn, first, fmt, a)                                                                     \
    fn(first, fmt, a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7], a[8], a[9], a[10], a[11], a[12], a[13], \
       a[14], a[15], a[16], a[17], a[18], a[19], a[20], a[21], a[22], a[23])

static SYSV int sh_vsscanf(const char *s, const char *fmt, sysv_va *va) {
    char f2[1024];
    void *a[MAX_SCAN_ARGS] = { 0 };
    scan_prepare(fmt, f2, sizeof f2, a, va);
    return SCAN_CALL(sscanf, s, f2, a);
}
SYSV int shv_sscanf(const char *s, const char *fmt, sysv_va *va) { return sh_vsscanf(s, fmt, va); }
FILE *stdio_crt_file(void *fp);
SYSV int shv_fscanf(void *fp, const char *fmt, sysv_va *va) {
    FILE *f = stdio_crt_file(fp);
    if (!f) return -1;
    char f2[1024];
    void *a[MAX_SCAN_ARGS] = { 0 };
    scan_prepare(fmt, f2, sizeof f2, a, va);
    return SCAN_CALL(fscanf, f, f2, a);
}

// Defined in asm_sysv.S (variadic entry points)
extern void sh_printf(void), sh_fprintf(void), sh_sprintf(void), sh_snprintf(void), sh_sscanf(void),
    sh_fscanf(void), sh_syslog(void), sh_swprintf(void), sh___android_log_print(void);

const shim_entry shims_printf[] = {
    SHIM(printf), SHIM(fprintf), SHIM(sprintf), SHIM(snprintf), SHIM(vsnprintf), SHIM(vfprintf), SHIM(vasprintf),
    SHIM(__vsnprintf_chk), SHIM(__vsprintf_chk), SHIM(sscanf), SHIM(vsscanf), SHIM(fscanf), SHIM(syslog),
    SHIM(swprintf), SHIM(__android_log_print), SHIM(__android_log_vprint),
    { 0 }
};
