// --debug: a minimal debugger. Re-launches drloader as a debuggee and reports first-chance
// exceptions with registers and stack contents. The kernel notifies a debugger before it tries to
// deliver an exception in user mode, so this also catches faults the in-process handler never sees
// (for example when rsp is corrupt). Output goes to stderr and <data_root>\debugger.log.
#include "common.h"
#include <windows.h>
#include <psapi.h>
#include <stdarg.h>
#include <stdio.h>

static FILE *g_out;
static void out(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    char buf[2048];
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    fputs(buf, stderr);
    if (g_out) { fputs(buf, g_out); fflush(g_out); }
}

static void module_of(HANDLE proc, uintptr_t a, char *name, size_t n, uintptr_t *base) {
    MEMORY_BASIC_INFORMATION mbi;
    *base = 0;
    snprintf(name, n, "?");
    if (!VirtualQueryEx(proc, (void *)a, &mbi, sizeof mbi)) return;
    *base = (uintptr_t)mbi.AllocationBase;
    wchar_t w[MAX_PATH];
    if (mbi.Type == MEM_IMAGE && GetMappedFileNameW(proc, (void *)a, w, MAX_PATH)) {
        const wchar_t *b = wcsrchr(w, L'\\');
        w_to_utf8(b ? b + 1 : w, name, n);
    } else {
        snprintf(name, n, "%s alloc", mbi.Type == MEM_PRIVATE ? "private" : mbi.Type == MEM_MAPPED ? "mapped" : "image");
    }
}

int debugger_main(int argc, char **argv, const char *data_root) {
    char logp[1200];
    snprintf(logp, sizeof logp, "%s\\debugger.log", data_root);
    g_out = fopen(logp, "w");
    // Command line for the child: same exe and arguments minus --debug.
    wchar_t exe[MAX_PATH];
    GetModuleFileNameW(NULL, exe, MAX_PATH);
    wchar_t cmd[32768];
    int o = _snwprintf(cmd, 32768, L"\"%ls\"", exe);
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--debug")) continue;
        wchar_t a[4096];
        utf8_to_w(argv[i], a, 4096);
        o += _snwprintf(cmd + o, 32768 - o, L" \"%ls\"", a);
    }
    STARTUPINFOW si = { sizeof si };
    PROCESS_INFORMATION pi;
    if (!CreateProcessW(exe, cmd, NULL, NULL, FALSE, DEBUG_ONLY_THIS_PROCESS, NULL, NULL, &si, &pi)) {
        out("debugger: CreateProcess failed (%lu)\n", GetLastError());
        return 1;
    }
    out("debugger: child pid %lu\n", pi.dwProcessId);
    int reported = 0;
    DWORD exit_code = 0;
    for (;;) {
        DEBUG_EVENT ev;
        if (!WaitForDebugEvent(&ev, INFINITE)) break;
        DWORD cont = DBG_CONTINUE;
        if (ev.dwDebugEventCode == EXCEPTION_DEBUG_EVENT) {
            EXCEPTION_RECORD *er = &ev.u.Exception.ExceptionRecord;
            DWORD code = er->ExceptionCode;
            bool interesting = code == EXCEPTION_ACCESS_VIOLATION || code == EXCEPTION_STACK_OVERFLOW ||
                               code == EXCEPTION_ILLEGAL_INSTRUCTION || code == EXCEPTION_PRIV_INSTRUCTION ||
                               code == STATUS_STACK_BUFFER_OVERRUN || code == EXCEPTION_INT_DIVIDE_BY_ZERO ||
                               code == 0xC0000374 /* heap corruption */;
            if (code == EXCEPTION_BREAKPOINT) {
                // the initial loader breakpoint
            } else if (interesting && reported < 4) {
                reported++;
                HANDLE th = OpenThread(THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION, FALSE, ev.dwThreadId);
                CONTEXT c = { 0 };
                c.ContextFlags = CONTEXT_FULL;
                GetThreadContext(th, &c);
                char mod[256];
                uintptr_t base;
                module_of(pi.hProcess, (uintptr_t)er->ExceptionAddress, mod, sizeof mod, &base);
                out("\n==== %s-chance exception %#lx in thread %lu at %p (%s +%#llx)\n", ev.u.Exception.dwFirstChance ? "first" : "second",
                    code, ev.dwThreadId, er->ExceptionAddress, mod, (unsigned long long)((uintptr_t)er->ExceptionAddress - base));
                if (code == EXCEPTION_ACCESS_VIOLATION && er->NumberParameters >= 2)
                    out("  %s address %#llx\n", er->ExceptionInformation[0] == 0 ? "read" : er->ExceptionInformation[0] == 1 ? "write" : "execute",
                        (unsigned long long)er->ExceptionInformation[1]);
                out("  rax=%016llx rbx=%016llx rcx=%016llx rdx=%016llx\n", c.Rax, c.Rbx, c.Rcx, c.Rdx);
                out("  rsi=%016llx rdi=%016llx rbp=%016llx rsp=%016llx\n", c.Rsi, c.Rdi, c.Rbp, c.Rsp);
                out("  r8 =%016llx r9 =%016llx r10=%016llx r11=%016llx\n", c.R8, c.R9, c.R10, c.R11);
                out("  r12=%016llx r13=%016llx r14=%016llx r15=%016llx\n", c.R12, c.R13, c.R14, c.R15);
                uint8_t code_bytes[16];
                SIZE_T got = 0;
                if (ReadProcessMemory(pi.hProcess, er->ExceptionAddress, code_bytes, 16, &got) && got == 16) {
                    out("  code:");
                    for (int i = 0; i < 16; i++) out(" %02x", code_bytes[i]);
                    out("\n");
                }
                uint64_t stack[48];
                if (ReadProcessMemory(pi.hProcess, (void *)c.Rsp, stack, sizeof stack, &got)) {
                    for (size_t i = 0; i < got / 8; i++) {
                        char m2[256];
                        uintptr_t b2;
                        module_of(pi.hProcess, stack[i], m2, sizeof m2, &b2);
                        if (strcmp(m2, "?")) out("  [rsp+%#05zx] %016llx  %s +%#llx\n", i * 8, (unsigned long long)stack[i], m2,
                                                 (unsigned long long)(stack[i] - b2));
                    }
                } else out("  stack at rsp is unreadable\n");
                CloseHandle(th);
                out("  (offsets inside 'private alloc' regions are relative to the ELF base printed in drloader.log)\n");
            }
            if (code != EXCEPTION_BREAKPOINT && code != 0x4000001F /* WOW64 bp */) cont = DBG_EXCEPTION_NOT_HANDLED;
        } else if (ev.dwDebugEventCode == CREATE_PROCESS_DEBUG_EVENT) {
            if (ev.u.CreateProcessInfo.hFile) CloseHandle(ev.u.CreateProcessInfo.hFile);
        } else if (ev.dwDebugEventCode == LOAD_DLL_DEBUG_EVENT) {
            if (ev.u.LoadDll.hFile) CloseHandle(ev.u.LoadDll.hFile);
        } else if (ev.dwDebugEventCode == OUTPUT_DEBUG_STRING_EVENT) {
            // ignored
        } else if (ev.dwDebugEventCode == EXIT_PROCESS_DEBUG_EVENT) {
            exit_code = ev.u.ExitProcess.dwExitCode;
            out("debugger: child exited with code %#lx\n", exit_code);
            ContinueDebugEvent(ev.dwProcessId, ev.dwThreadId, DBG_CONTINUE);
            break;
        }
        ContinueDebugEvent(ev.dwProcessId, ev.dwThreadId, cont);
    }
    if (g_out) fclose(g_out);
    return (int)exit_code;
}
