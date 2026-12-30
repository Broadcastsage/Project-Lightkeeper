// For driver_guard.c. Windows convention.
.intel_syntax noprefix
.text

// int guard_enter(guard_state *s, void (*fn)(void *), void *arg): calls fn(arg) and returns 0. After a fault below it the crash handler goes on
// at guard_resume with s in rcx, and then guard_enter returns 1, with all registers that a function has to keep as they were.
.globl guard_enter
.p2align 4
.seh_proc guard_enter
guard_enter:
    mov [rcx], rsp
    mov [rcx+8], rbx
    mov [rcx+16], rbp
    mov [rcx+24], rsi
    mov [rcx+32], rdi
    mov [rcx+40], r12
    mov [rcx+48], r13
    mov [rcx+56], r14
    mov [rcx+64], r15
    stmxcsr [rcx+72]
    fnstcw [rcx+76]
    movups [rcx+80], xmm6
    movups [rcx+96], xmm7
    movups [rcx+112], xmm8
    movups [rcx+128], xmm9
    movups [rcx+144], xmm10
    movups [rcx+160], xmm11
    movups [rcx+176], xmm12
    movups [rcx+192], xmm13
    movups [rcx+208], xmm14
    movups [rcx+224], xmm15
    sub rsp, 40
    .seh_stackalloc 40
    .seh_endprologue
    mov rcx, r8
    call rdx
    xor eax, eax
    add rsp, 40
    ret
.seh_endproc

.globl guard_resume
.p2align 4
guard_resume:
    cld
    mov rsp, [rcx]
    mov rbx, [rcx+8]
    mov rbp, [rcx+16]
    mov rsi, [rcx+24]
    mov rdi, [rcx+32]
    mov r12, [rcx+40]
    mov r13, [rcx+48]
    mov r14, [rcx+56]
    mov r15, [rcx+64]
    ldmxcsr [rcx+72]
    fninit
    fldcw [rcx+76]
    movups xmm6, [rcx+80]
    movups xmm7, [rcx+96]
    movups xmm8, [rcx+112]
    movups xmm9, [rcx+128]
    movups xmm10, [rcx+144]
    movups xmm11, [rcx+160]
    movups xmm12, [rcx+176]
    movups xmm13, [rcx+192]
    movups xmm14, [rcx+208]
    movups xmm15, [rcx+224]
    mov eax, 1
    ret                             // to the caller of guard_enter
