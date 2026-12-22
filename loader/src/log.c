#include "common.h"
#include <windows.h>
#include <stdio.h>
#include <stdarg.h>

int g_log_level = LOG_INFO;
static FILE *g_log_file;
static SRWLOCK g_log_lock = SRWLOCK_INIT;
static LARGE_INTEGER g_t0, g_freq;

void log_init(const char *path) {
    QueryPerformanceFrequency(&g_freq);
    QueryPerformanceCounter(&g_t0);
    if (path && *path) g_log_file = fopen(path, "wb");
}

void log_raw(const char *s, size_t n) {
    AcquireSRWLockExclusive(&g_log_lock);
    fwrite(s, 1, n, stderr);
    if (g_log_file) { fwrite(s, 1, n, g_log_file); fflush(g_log_file); }
    ReleaseSRWLockExclusive(&g_log_lock);
}

void log_msg(int level, const char *tag, const char *fmt, ...) {
    static const char lv[] = "EWIDT";
    char buf[4096];
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    double t = (double)(now.QuadPart - g_t0.QuadPart) / (double)g_freq.QuadPart;
    int n = snprintf(buf, sizeof buf, "%9.3f %c %5lu %-10s ", t, lv[level < 5 ? level : 4],
                     GetCurrentThreadId(), tag);
    va_list ap;
    va_start(ap, fmt);
    int m = vsnprintf(buf + n, sizeof buf - n - 2, fmt, ap);
    va_end(ap);
    if (m < 0) m = 0;
    n += m;
    if (n > (int)sizeof buf - 2) n = sizeof buf - 2;
    if (n > 0 && buf[n - 1] != '\n') buf[n++] = '\n';
    log_raw(buf, n);
}
