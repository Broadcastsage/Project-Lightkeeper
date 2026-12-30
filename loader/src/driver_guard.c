// AMD's Windows driver can fault while it builds a pipeline (amdvlk64.dll, RX 9060 XT in Haven, RX 7600 while preparing). Nobody outside the driver can
// mend that, so on AMD:
//  1. The driver is asked for its older shader compiler (AMD_ENABLE_LLPC=0, only for this process): the new one, LLPC, is the one that
//     faults in the reports for RDNA 4 (GPUOpen-Drivers/AMD-Gfx-Drivers issue 161). --amd-llpc keeps the driver's choice.
//  2. Pipelines are built one at a time. Several at once are known to fault on the same cards (FableFlight pull request 152).
//  3. What an earlier run left in the game's pipeline cache is not given to the driver: it may be the other compiler's work.
//  4. A fault while a pipeline is built is caught. The shaders go to runtime\driver_crash, and the game gets a pipeline that draws
//     nothing in its place: something is invisible, but the game goes on.
// --no-driver-guard turns all of it off, --driver-guard turns 2 to 4 on for other cards as well.
#include "driver_guard.h"
#include "elf.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

bool g_guard_off, g_guard_any, g_guard_llpc;
static bool g_on;
static SRWLOCK g_build = SRWLOCK_INIT;  // one pipeline at a time
static volatile LONG g_faults;
enum { FAULTS = 200 };  // then the driver is beyond help, and the crash is reported as before

// driver_guard_asm.S. Not setjmp: that of clang does not bring the frame back on Windows, and that of Windows unwinds through the driver.
typedef struct { uint64_t kept[30]; } guard_state;
int guard_enter(guard_state *s, void (*fn)(void *), void *arg);
void guard_resume(void);
static _Thread_local struct { guard_state state; bool armed; DWORD code; uintptr_t at, address; } t;

// ---- the driver ----
void guard_before_driver(void) {
    if (g_guard_off || g_guard_llpc || getenv("AMD_ENABLE_LLPC")) return;
    _putenv_s("AMD_ENABLE_LLPC", "0");  // for the C runtime and for Windows: the driver may ask either. Other drivers do not know it.
}
void guard_device(VkPhysicalDevice pd, VkInstance inst, PFN_vkGetInstanceProcAddr gipa) {
    VkPhysicalDeviceDriverProperties dp = { VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES };
    VkPhysicalDeviceProperties2 p = { VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, &dp };
    PFN_vkGetPhysicalDeviceProperties2 props = (void *)gipa(inst, "vkGetPhysicalDeviceProperties2");
    if (!props) props = (void *)gipa(inst, "vkGetPhysicalDeviceProperties2KHR");
    if (props) props(pd, &p);
    g_on = !g_guard_off && (g_guard_any || p.properties.vendorID == 0x1002);
    LOGI("vulkan: driver \"%s\" %s, version %#x, guard %s", dp.driverName, dp.driverInfo, p.properties.driverVersion, g_on ? "on" : "off");
}

// ---- the shaders, to save those of a pipeline that faults ----
typedef struct module { struct module *next; VkShaderModule handle; size_t size; uint32_t code[]; } module;
static module *g_modules[4096];
static SRWLOCK g_modules_lock = SRWLOCK_INIT;
static PFN_vkCreateShaderModule real_module;
static PFN_vkDestroyShaderModule real_unmodule;
static PFN_vkCreatePipelineCache real_cache;

static module **slot(VkShaderModule m) { return &g_modules[((uint64_t)m * 0x9E3779B97F4A7C15ull) >> 52]; }
static void forget(VkShaderModule m) {  // under the lock
    for (module **p = slot(m); *p; p = &(*p)->next) if ((*p)->handle == m) { module *gone = *p; *p = gone->next; free(gone); return; }
}
static VKAPI_ATTR VkResult VKAPI_CALL w_CreateShaderModule(VkDevice d, const VkShaderModuleCreateInfo *ci, const VkAllocationCallbacks *a, VkShaderModule *out) {
    VkResult r = real_module(d, ci, a, out);
    if (r != VK_SUCCESS || !g_on) return r;
    module *m = malloc(sizeof *m + ci->codeSize);
    if (!m) return r;
    m->handle = *out; m->size = ci->codeSize; memcpy(m->code, ci->pCode, ci->codeSize);
    AcquireSRWLockExclusive(&g_modules_lock);
    forget(*out);
    m->next = *slot(*out); *slot(*out) = m;
    ReleaseSRWLockExclusive(&g_modules_lock);
    return r;
}
static VKAPI_ATTR void VKAPI_CALL w_DestroyShaderModule(VkDevice d, VkShaderModule m, const VkAllocationCallbacks *a) {
    if (g_on && m) { AcquireSRWLockExclusive(&g_modules_lock); forget(m); ReleaseSRWLockExclusive(&g_modules_lock); }
    real_unmodule(d, m, a);
}
static VKAPI_ATTR VkResult VKAPI_CALL w_CreatePipelineCache(VkDevice d, const VkPipelineCacheCreateInfo *ci, const VkAllocationCallbacks *a, VkPipelineCache *out) {
    VkPipelineCacheCreateInfo c = *ci;
    if (g_on && c.initialDataSize) {
        LOGI("driver guard: %zu bytes of an old pipeline cache are not used", c.initialDataSize);
        c.initialDataSize = 0; c.pInitialData = NULL;
    }
    return real_cache(d, &c, a, out);
}
void *guard_inner(const char *name, void *fn) {
    if (!fn || g_guard_off) return fn;
#define INNER(n, var) if (!strcmp(name, "vk" #n)) { var = (PFN_vk##n)fn; return (void *)w_##n; }
    INNER(CreateShaderModule, real_module)
    INNER(DestroyShaderModule, real_unmodule)
    INNER(CreatePipelineCache, real_cache)
    return fn;
}
static void save(LONG number, const VkPipelineShaderStageCreateInfo *s) {
    char path[1200];
    snprintf(path, sizeof path, "%s\\driver_crash", g_opt.data_root);
    CreateDirectoryA(path, NULL);
    AcquireSRWLockShared(&g_modules_lock);
    module *m = *slot(s->module);
    while (m && m->handle != s->module) m = m->next;
    LOGW("driver guard:   stage %#x \"%s\", %zu bytes of SPIR-V, flags %#x%s", s->stage, s->pName, m ? m->size : 0, s->flags, s->pSpecializationInfo ? ", with constants" : "");
    if (m) {
        snprintf(path, sizeof path, "%s\\driver_crash\\%03ld_%x.spv", g_opt.data_root, number, s->stage);
        FILE *f = fopen(path, "wb");
        if (f) { fwrite(m->code, 1, m->size, f); fclose(f); }
    }
    ReleaseSRWLockShared(&g_modules_lock);
}

// ---- the calls into the driver ----
bool guard_crash(EXCEPTION_POINTERS *ep) {
    DWORD code = ep->ExceptionRecord->ExceptionCode;
    CONTEXT *c = ep->ContextRecord;
    if (!t.armed || (code != EXCEPTION_ACCESS_VIOLATION && code != EXCEPTION_ILLEGAL_INSTRUCTION && code != EXCEPTION_INT_DIVIDE_BY_ZERO)) return false;
    if (elf_find_by_addr(c->Rip) || InterlockedIncrement(&g_faults) > FAULTS) return false;
    t.armed = false;
    t.code = code; t.at = c->Rip;
    t.address = code == EXCEPTION_ACCESS_VIOLATION ? ep->ExceptionRecord->ExceptionInformation[1] : 0;
    c->Rip = (DWORD64)(uintptr_t)guard_resume;
    c->Rcx = (DWORD64)(uintptr_t)&t.state;
    return true;
}
// One call. *fault: the driver faulted, and the result means nothing. What the driver held at that moment (memory, a lock) stays so.
typedef struct { void *real; bool compute; VkDevice d; VkPipelineCache cache; const void *ci; const VkAllocationCallbacks *a; VkPipeline *out; VkResult r; } job;
static void build(void *arg) {
    job *j = arg;
    j->r = j->compute ? ((PFN_vkCreateComputePipelines)j->real)(j->d, j->cache, 1, j->ci, j->a, j->out) : ((PFN_vkCreateGraphicsPipelines)j->real)(j->d, j->cache, 1, j->ci, j->a, j->out);
}
static VkResult call(void *real, bool compute, VkDevice d, VkPipelineCache cache, const void *ci, const VkAllocationCallbacks *a, VkPipeline *out, bool *fault) {
    job j = { real, compute, d, cache, ci, a, out, VK_ERROR_UNKNOWN };
    t.armed = true;
    *fault = guard_enter(&t.state, build, &j) != 0;
    t.armed = false;
    return *fault ? VK_ERROR_UNKNOWN : j.r;
}
static LONG report(const char *what) {
    static volatile LONG count;
    LONG number = InterlockedIncrement(&count);
    char name[MAX_PATH] = "?";
    HMODULE m = NULL;
    if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, (LPCSTR)t.at, &m)) GetModuleFileNameA(m, name, sizeof name);
    const char *base = strrchr(name, '\\');
    LOGW("driver guard: fault %ld, %#lx in %s+%#llx (address %#llx) while the driver built a %s", number, t.code, base ? base + 1 : name,
         (unsigned long long)(t.at - (uintptr_t)m), (unsigned long long)t.address, what);
    return number;
}

static VkResult graphics(PFN_vkCreateGraphicsPipelines real, VkDevice d, VkPipelineCache cache, const VkGraphicsPipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out) {
    bool fault;
    VkResult r = call((void *)real, false, d, cache, ci, a, out, &fault);
    if (!fault) return r;
    LONG number = report("graphics pipeline");
    const VkPipelineColorBlendStateCreateInfo *b = ci->pColorBlendState;
    LOGW("driver guard:   %u stages, flags %#x, %u colour targets, %u samples", ci->stageCount, ci->flags, b ? b->attachmentCount : 0, ci->pMultisampleState ? ci->pMultisampleState->rasterizationSamples : 0);
    for (uint32_t i = 0; b && b->pAttachments && i < b->attachmentCount; i++) {
        const VkPipelineColorBlendAttachmentState *s = &b->pAttachments[i];
        if (s->blendEnable) LOGW("driver guard:   target %u blends: colour %d, %d, alpha %d, %d", i, s->srcColorBlendFactor, s->dstColorBlendFactor, s->srcAlphaBlendFactor, s->dstAlphaBlendFactor);
    }
    for (uint32_t i = 0; i < ci->stageCount; i++) save(number, &ci->pStages[i]);
    *out = VK_NULL_HANDLE;
    // The same without the pixel shader, and nothing is drawn: valid wherever the game binds it
    VkPipelineShaderStageCreateInfo stages[8];
    VkGraphicsPipelineCreateInfo c = *ci;
    VkPipelineRasterizationStateCreateInfo raster;
    if (!ci->pRasterizationState || ci->stageCount > 8 || ci->flags & VK_PIPELINE_CREATE_LIBRARY_BIT_KHR) return VK_ERROR_UNKNOWN;
    raster = *ci->pRasterizationState;
    raster.rasterizerDiscardEnable = VK_TRUE;
    c.pRasterizationState = &raster;
    c.stageCount = 0;
    for (uint32_t i = 0; i < ci->stageCount; i++) if (ci->pStages[i].stage != VK_SHADER_STAGE_FRAGMENT_BIT) stages[c.stageCount++] = ci->pStages[i];
    c.pStages = stages;
    r = c.stageCount ? call((void *)real, false, d, VK_NULL_HANDLE, &c, a, out, &fault) : VK_ERROR_UNKNOWN;
    if (fault || r != VK_SUCCESS) { *out = VK_NULL_HANDLE; LOGW("driver guard:   no pipeline in its place either (%d)", fault ? -1000 : r); return VK_ERROR_UNKNOWN; }
    LOGW("driver guard:   one that draws nothing is in its place; the game goes on");
    return VK_SUCCESS;
}
// #version 450 / void main() {}
static const uint32_t g_nothing[] = {
    0x07230203, 0x00010000, 0, 6, 0, 0x00020011, 1, 0x0003000E, 0, 1, 0x0005000F, 5, 4, 0x6E69616D, 0,
    0x00060010, 4, 17, 1, 1, 1, 0x00020013, 2, 0x00030021, 3, 2, 0x00050036, 2, 4, 0, 3, 0x000200F8, 5, 0x000100FD, 0x00010038 };
static VkResult compute(PFN_vkCreateComputePipelines real, VkDevice d, VkPipelineCache cache, const VkComputePipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out) {
    bool fault;
    VkResult r = call((void *)real, true, d, cache, ci, a, out, &fault);
    if (!fault) return r;
    LONG number = report("compute pipeline");
    save(number, &ci->stage);
    *out = VK_NULL_HANDLE;
    if (!real_module) return VK_ERROR_UNKNOWN;
    VkShaderModuleCreateInfo mi = { VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, sizeof g_nothing, g_nothing };
    VkShaderModule m;
    if (real_module(d, &mi, NULL, &m) != VK_SUCCESS) return VK_ERROR_UNKNOWN;
    VkComputePipelineCreateInfo c = { VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO };
    c.stage = (VkPipelineShaderStageCreateInfo){ VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_COMPUTE_BIT, m, "main", NULL };
    c.layout = ci->layout; c.basePipelineIndex = -1;
    r = call((void *)real, true, d, VK_NULL_HANDLE, &c, a, out, &fault);
    if (real_unmodule) real_unmodule(d, m, NULL);
    if (fault || r != VK_SUCCESS) { *out = VK_NULL_HANDLE; LOGW("driver guard:   no pipeline in its place either (%d)", fault ? -1000 : r); return VK_ERROR_UNKNOWN; }
    LOGW("driver guard:   one that does nothing is in its place; the game goes on");
    return VK_SUCCESS;
}

#define EACH(kind, info) \
    if (!g_on) return real(d, c, n, ci, a, out); \
    VkResult result = VK_SUCCESS; \
    for (uint32_t i = 0; i < n; i++) { \
        info one = ci[i]; \
        if (n > 1 && one.basePipelineIndex >= 0) { one.flags &= ~(VkPipelineCreateFlags)VK_PIPELINE_CREATE_DERIVATIVE_BIT; one.basePipelineIndex = -1; }  /* only a hint */ \
        AcquireSRWLockExclusive(&g_build); \
        VkResult r = kind(real, d, c, &one, a, &out[i]); \
        ReleaseSRWLockExclusive(&g_build); \
        if (r != VK_SUCCESS && result >= 0) result = r; \
    } \
    return result
VkResult guard_graphics(PFN_vkCreateGraphicsPipelines real, VkDevice d, VkPipelineCache c, uint32_t n, const VkGraphicsPipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out) {
    EACH(graphics, VkGraphicsPipelineCreateInfo);
}
VkResult guard_compute(PFN_vkCreateComputePipelines real, VkDevice d, VkPipelineCache c, uint32_t n, const VkComputePipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out) {
    EACH(compute, VkComputePipelineCreateInfo);
}

// ---- the pipelines of the loader itself (FSR 3.1, frame generation, own_body.c) ----
// They take their turn as well. After a fault they get an error and not a pipeline that does nothing: they know how to turn themselves off.
static PFN_vkGetDeviceProcAddr real_gdpa;
static PFN_vkCreateGraphicsPipelines real_graphics;
static PFN_vkCreateComputePipelines real_compute;
static VkResult own(void *real, bool compute, VkDevice d, VkPipelineCache c, const void *ci, const VkAllocationCallbacks *a, VkPipeline *out) {
    bool fault;
    AcquireSRWLockExclusive(&g_build);
    VkResult r = call(real, compute, d, c, ci, a, out, &fault);
    ReleaseSRWLockExclusive(&g_build);
    if (fault) { *out = VK_NULL_HANDLE; report("pipeline of the loader"); }
    return r;
}
#define OWN(real, compute) \
    VkResult result = VK_SUCCESS; \
    for (uint32_t i = 0; i < n; i++) { VkResult r = own((void *)real, compute, d, c, &ci[i], a, &out[i]); if (r != VK_SUCCESS) result = r; } \
    return result
static VKAPI_ATTR VkResult VKAPI_CALL w_own_graphics(VkDevice d, VkPipelineCache c, uint32_t n, const VkGraphicsPipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out) {
    OWN(real_graphics, false);
}
static VKAPI_ATTR VkResult VKAPI_CALL w_own_compute(VkDevice d, VkPipelineCache c, uint32_t n, const VkComputePipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out) {
    OWN(real_compute, true);
}
static VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL w_gdpa(VkDevice d, const char *name) {
    PFN_vkVoidFunction f = real_gdpa(d, name);
    if (f && !strcmp(name, "vkCreateGraphicsPipelines")) { real_graphics = (PFN_vkCreateGraphicsPipelines)f; return (PFN_vkVoidFunction)w_own_graphics; }
    if (f && !strcmp(name, "vkCreateComputePipelines")) { real_compute = (PFN_vkCreateComputePipelines)f; return (PFN_vkVoidFunction)w_own_compute; }
    return f;
}
PFN_vkGetDeviceProcAddr guard_gdpa(PFN_vkGetDeviceProcAddr gdpa) {
    if (!g_on) return gdpa;
    real_gdpa = gdpa;
    return w_gdpa;
}
