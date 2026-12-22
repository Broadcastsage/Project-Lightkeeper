// string.h / strings.h, including the bionic _FORTIFY_SOURCE (_chk) variants.
#include "common.h"
#include <stdlib.h>
#include <stdio.h>

static SYSV size_t sh_strlen(const char *s) { return strlen(s); }
static SYSV size_t sh_strnlen(const char *s, size_t n) { return strnlen(s, n); }
static SYSV int sh_strcmp(const char *a, const char *b) { return strcmp(a, b); }
static SYSV int sh_strncmp(const char *a, const char *b, size_t n) { return strncmp(a, b, n); }
static int lc(int c) { return (c >= 'A' && c <= 'Z') ? c + 32 : c; }
static SYSV int sh_strcasecmp(const char *a, const char *b) {
    for (;; a++, b++) {
        int x = lc((unsigned char)*a), y = lc((unsigned char)*b);
        if (x != y || !x) return x - y;
    }
}
static SYSV int sh_strncasecmp(const char *a, const char *b, size_t n) {
    for (; n; n--, a++, b++) {
        int x = lc((unsigned char)*a), y = lc((unsigned char)*b);
        if (x != y || !x) return x - y;
    }
    return 0;
}
static SYSV char *sh_strcpy(char *d, const char *s) { return strcpy(d, s); }
static SYSV char *sh_strncpy(char *d, const char *s, size_t n) { return strncpy(d, s, n); }
static SYSV char *sh_strcat(char *d, const char *s) { return strcat(d, s); }
static SYSV char *sh_strncat(char *d, const char *s, size_t n) { return strncat(d, s, n); }
static SYSV size_t sh_strlcpy(char *d, const char *s, size_t n) {
    size_t l = strlen(s);
    if (n) { size_t c = l < n - 1 ? l : n - 1; memcpy(d, s, c); d[c] = 0; }
    return l;
}
static SYSV char *sh_strchr(const char *s, int c) { return strchr(s, c); }
static SYSV char *sh_strrchr(const char *s, int c) { return strrchr(s, c); }
static SYSV char *sh_strstr(const char *a, const char *b) { return strstr(a, b); }
static SYSV char *sh_strpbrk(const char *a, const char *b) { return strpbrk(a, b); }
static SYSV size_t sh_strspn(const char *a, const char *b) { return strspn(a, b); }
static SYSV size_t sh_strcspn(const char *a, const char *b) { return strcspn(a, b); }
static SYSV char *sh_strdup(const char *s) { return shim_strdup(s); }
static SYSV char *sh_strtok_r(char *s, const char *delim, char **save) {
    if (!s) s = *save;
    s += strspn(s, delim);
    if (!*s) { *save = s; return NULL; }
    char *e = s + strcspn(s, delim);
    if (*e) *e++ = 0;
    *save = e;
    return s;
}
static _Thread_local char *t_strtok;
static SYSV char *sh_strtok(char *s, const char *d) { return sh_strtok_r(s, d, &t_strtok); }
static SYSV int sh_strcoll(const char *a, const char *b) { return strcmp(a, b); }
static SYSV int sh_strcoll_l(const char *a, const char *b, void *l) { return strcmp(a, b); }
static SYSV size_t sh_strxfrm_l(char *d, const char *s, size_t n, void *l) {
    size_t len = strlen(s);
    if (n) { size_t c = len < n - 1 ? len : n - 1; memcpy(d, s, c); d[c] = 0; }
    return len;
}

// ---- Linux error strings ----
static const char *const g_errstr[] = {
    [0] = "Success", [1] = "Operation not permitted", [2] = "No such file or directory", [3] = "No such process",
    [4] = "Interrupted system call", [5] = "I/O error", [9] = "Bad file descriptor", [11] = "Try again",
    [12] = "Out of memory", [13] = "Permission denied", [14] = "Bad address", [16] = "Device or resource busy",
    [17] = "File exists", [20] = "Not a directory", [21] = "Is a directory", [22] = "Invalid argument",
    [24] = "Too many open files", [28] = "No space left on device", [29] = "Illegal seek",
    [34] = "Numerical result out of range", [38] = "Function not implemented", [39] = "Directory not empty",
    [95] = "Operation not supported", [104] = "Connection reset by peer", [110] = "Connection timed out",
    [111] = "Connection refused",
};
static _Thread_local char t_errbuf[64];
static const char *errstr(int e) {
    if (e >= 0 && e < (int)(sizeof g_errstr / sizeof *g_errstr) && g_errstr[e]) return g_errstr[e];
    return NULL;
}
static SYSV char *sh_strerror(int e) {
    const char *s = errstr(e);
    if (s) return (char *)s;
    snprintf(t_errbuf, sizeof t_errbuf, "Unknown error %d", e);
    return t_errbuf;
}
const char *shim_strerror_str(int e) { return sh_strerror(e); }
static SYSV int sh_strerror_r(int e, char *buf, size_t n) {
    const char *s = sh_strerror(e);
    if (n) { snprintf(buf, n, "%s", s); }
    return 0;
}
static SYSV char *sh_strsignal(int sig) {
    snprintf(t_errbuf, sizeof t_errbuf, "Signal %d", sig);
    return t_errbuf;
}

// ---- _FORTIFY_SOURCE variants ----
static SYSV size_t sh___strlen_chk(const char *s, size_t n) { return strlen(s); }
static SYSV char *sh___strcpy_chk(char *d, const char *s, size_t dl) {
    if (strlen(s) >= dl) shim_abort("__strcpy_chk overflow");
    return strcpy(d, s);
}
static SYSV char *sh___strcat_chk(char *d, const char *s, size_t dl) { return strcat(d, s); }
static SYSV char *sh___strncat_chk(char *d, const char *s, size_t n, size_t dl) { return strncat(d, s, n); }
static SYSV char *sh___strncpy_chk(char *d, const char *s, size_t n, size_t dl) {
    if (n > dl) shim_abort("__strncpy_chk overflow");
    return strncpy(d, s, n);
}
static SYSV char *sh___strncpy_chk2(char *d, const char *s, size_t n, size_t dl, size_t sl) {
    if (n > dl) shim_abort("__strncpy_chk2 overflow");
    return strncpy(d, s, n);
}
static SYSV char *sh___strchr_chk(const char *s, int c, size_t n) { return strchr(s, c); }
static SYSV char *sh___strrchr_chk(const char *s, int c, size_t n) { return strrchr(s, c); }

const shim_entry shims_string[] = {
    SHIM(strlen), SHIM(strnlen), SHIM(strcmp), SHIM(strncmp), SHIM(strcasecmp), SHIM(strncasecmp),
    SHIM(strcpy), SHIM(strncpy), SHIM(strcat), SHIM(strncat), SHIM(strlcpy), SHIM(strchr), SHIM(strrchr),
    SHIM(strstr), SHIM(strpbrk), SHIM(strspn), SHIM(strcspn), SHIM(strdup), SHIM(strtok), SHIM(strtok_r),
    SHIM(strcoll), SHIM(strcoll_l), SHIM(strxfrm_l), SHIM(strerror), SHIM(strerror_r), SHIM(strsignal),
    SHIM(__strlen_chk), SHIM(__strcpy_chk), SHIM(__strcat_chk), SHIM(__strncat_chk), SHIM(__strncpy_chk),
    SHIM(__strncpy_chk2), SHIM(__strchr_chk), SHIM(__strrchr_chk),
    { 0 }
};
