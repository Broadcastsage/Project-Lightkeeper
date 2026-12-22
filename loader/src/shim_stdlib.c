// stdlib.h: number parsing, sorting, random numbers, environment, exit handlers.
// Note: bionic "long" is 64-bit; on Windows it is 32-bit, so int64_t is used everywhere.
#include "common.h"
#include <windows.h>
#include <stdlib.h>
#include <stdio.h>

static SYSV int64_t sh_strtol(const char *s, char **e, int b) { return strtoll(s, e, b); }
static SYSV int64_t sh_strtoll(const char *s, char **e, int b) { return strtoll(s, e, b); }
static SYSV uint64_t sh_strtoul(const char *s, char **e, int b) { return strtoull(s, e, b); }
static SYSV uint64_t sh_strtoull(const char *s, char **e, int b) { return strtoull(s, e, b); }
static SYSV int64_t sh_strtoimax(const char *s, char **e, int b) { return strtoll(s, e, b); }
static SYSV int64_t sh_strtoll_l(const char *s, char **e, int b, void *l) { return strtoll(s, e, b); }
static SYSV uint64_t sh_strtoull_l(const char *s, char **e, int b, void *l) { return strtoull(s, e, b); }
SYSV double shc_strtod(const char *s, char **e) { return strtod(s, e); }
static SYSV double sh_strtod(const char *s, char **e) { return strtod(s, e); }
static SYSV float sh_strtof(const char *s, char **e) { return strtof(s, e); }
static SYSV int sh_atoi(const char *s) { return atoi(s); }
static SYSV int64_t sh_atoll(const char *s) { return atoll(s); }
static SYSV double sh_atof(const char *s) { return atof(s); }

typedef struct { int quot, rem; } l_div_t;
static SYSV l_div_t sh_div(int a, int b) { return (l_div_t){ a / b, a % b }; }

// qsort with a SysV comparator: adapt through qsort_s and a context pointer.
typedef int (SYSV *sysv_cmp)(const void *, const void *);
static int __cdecl qsort_adapter(void *ctx, const void *a, const void *b) { return ((sysv_cmp)ctx)(a, b); }
static SYSV void sh_qsort(void *base, size_t n, size_t sz, sysv_cmp cmp) { qsort_s(base, n, sz, qsort_adapter, (void *)cmp); }

// ---- random ----
static uint64_t g_rand_state = 1;
static SYSV void sh_srand(unsigned s) { g_rand_state = s; }
static SYSV int sh_rand(void) {
    g_rand_state = g_rand_state * 6364136223846793005ULL + 1442695040888963407ULL;
    return (int)((g_rand_state >> 33) & 0x7fffffff);
}
static SYSV void sh_srandom(unsigned s) { g_rand_state = s; }
static SYSV int64_t sh_random(void) { return sh_rand(); }

// ---- environment ----
#define MAX_ENV 128
static char *g_env_storage[MAX_ENV + 1];
char **g_shim_environ = g_env_storage;
static SRWLOCK g_env_lock = SRWLOCK_INIT;

static int env_find(const char *name, size_t nl) {
    for (int i = 0; g_env_storage[i]; i++)
        if (!strncmp(g_env_storage[i], name, nl) && g_env_storage[i][nl] == '=') return i;
    return -1;
}
static SYSV char *sh_getenv(const char *name) {
    AcquireSRWLockShared(&g_env_lock);
    int i = env_find(name, strlen(name));
    char *v = i >= 0 ? g_env_storage[i] + strlen(name) + 1 : NULL;
    ReleaseSRWLockShared(&g_env_lock);
    LOGD("getenv(%s) = %s", name, v ? v : "(null)");
    return v;
}
static SYSV int sh_setenv(const char *name, const char *val, int overwrite) {
    size_t nl = strlen(name);
    AcquireSRWLockExclusive(&g_env_lock);
    int i = env_find(name, nl);
    if (i >= 0 && !overwrite) { ReleaseSRWLockExclusive(&g_env_lock); return 0; }
    char *kv = shim_malloc(nl + strlen(val) + 2);
    sprintf(kv, "%s=%s", name, val);
    if (i < 0) {
        for (i = 0; g_env_storage[i]; i++) {}
        if (i >= MAX_ENV) { ReleaseSRWLockExclusive(&g_env_lock); shim_free(kv); SET_ERRNO(L_ENOMEM); return -1; }
        g_env_storage[i + 1] = NULL;
    }
    g_env_storage[i] = kv;  // old string intentionally leaked (callers may still hold it)
    ReleaseSRWLockExclusive(&g_env_lock);
    return 0;
}
static SYSV int sh_unsetenv(const char *name) {
    AcquireSRWLockExclusive(&g_env_lock);
    int i = env_find(name, strlen(name));
    if (i >= 0) for (; g_env_storage[i]; i++) g_env_storage[i] = g_env_storage[i + 1];
    ReleaseSRWLockExclusive(&g_env_lock);
    return 0;
}

void env_init(void) {
    // Environment of an Android app process (app_process).
    static const char *defaults[][2] = {
        { "PATH", "/product/bin:/apex/com.android.runtime/bin:/system/bin:/system/xbin" },
        { "ANDROID_ROOT", "/system" }, { "ANDROID_DATA", "/data" }, { "ANDROID_STORAGE", "/storage" },
        { "EXTERNAL_STORAGE", "/sdcard" }, { "ASEC_MOUNTPOINT", "/mnt/asec" },
        { "ANDROID_ART_ROOT", "/apex/com.android.art" }, { "ANDROID_I18N_ROOT", "/apex/com.android.i18n" },
        { "ANDROID_TZDATA_ROOT", "/apex/com.android.tzdata" },
        { "TMPDIR", "/data/user/0/com.netease.g108na/cache" },
    };
    for (size_t i = 0; i < sizeof defaults / sizeof *defaults; i++) sh_setenv(defaults[i][0], defaults[i][1], 1);
}

// ---- exit handlers (__cxa_atexit) ----
typedef void (SYSV *dtor_fn)(void *);
typedef struct { dtor_fn fn; void *arg; void *dso; } atexit_entry;
static atexit_entry *g_atexit;
static size_t g_natexit, g_capatexit;
static SRWLOCK g_atexit_lock = SRWLOCK_INIT;

static SYSV int sh___cxa_atexit(dtor_fn fn, void *arg, void *dso) {
    AcquireSRWLockExclusive(&g_atexit_lock);
    if (g_natexit == g_capatexit) {
        g_capatexit = g_capatexit ? g_capatexit * 2 : 1024;
        g_atexit = realloc(g_atexit, g_capatexit * sizeof *g_atexit);
    }
    g_atexit[g_natexit++] = (atexit_entry){ fn, arg, dso };
    ReleaseSRWLockExclusive(&g_atexit_lock);
    return 0;
}
static SYSV void sh___cxa_finalize(void *dso) {
    // Run in reverse order; entries are removed before being called.
    for (;;) {
        AcquireSRWLockExclusive(&g_atexit_lock);
        atexit_entry e = { 0 };
        for (size_t i = g_natexit; i-- > 0;) {
            if (g_atexit[i].fn && (!dso || g_atexit[i].dso == dso)) { e = g_atexit[i]; g_atexit[i].fn = NULL; break; }
        }
        ReleaseSRWLockExclusive(&g_atexit_lock);
        if (!e.fn) break;
        e.fn(e.arg);
    }
}
static SYSV int sh___cxa_thread_atexit_impl(dtor_fn fn, void *arg, void *dso) {
    return 0;  // TODO: thread_local destructors (run at thread exit). Leaking is harmless for now.
}

void stub_report(void);
static SYSV void sh_exit(int code) {
    LOGI("game called exit(%d)", code);
    sh___cxa_finalize(NULL);
    stub_report();
    ExitProcess(code);
}
static SYSV void sh__exit(int code) {
    LOGI("game called _exit(%d)", code);
    stub_report();
    ExitProcess(code);
}
static SYSV void sh_abort(void) { shim_abort("abort()"); }

const shim_entry shims_stdlib[] = {
    SHIM(strtol), SHIM(strtoll), SHIM(strtoul), SHIM(strtoull), SHIM(strtoimax), SHIM(strtoll_l), SHIM(strtoull_l),
    SHIM(strtod), SHIM(strtof), SHIM(atoi), SHIM(atoll), SHIM(atof), SHIM(div), SHIM(qsort),
    SHIM(srand), SHIM(rand), SHIM(srandom), SHIM(random),
    SHIM(getenv), SHIM(setenv), SHIM(unsetenv), SHIM_AS(environ, &g_shim_environ),
    SHIM(__cxa_atexit), SHIM(__cxa_finalize), SHIM(__cxa_thread_atexit_impl),
    SHIM(exit), SHIM(_exit), SHIM(abort),
    { 0 }
};
