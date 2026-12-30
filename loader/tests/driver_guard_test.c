// driver_guard.c with a stand-in for the driver that faults while it builds a pipeline: the call has to come back with a pipeline that
// draws nothing, the shaders have to be saved, and only one pipeline may be built at a time. No graphics card is needed.
#include "../src/driver_guard.h"
#include <process.h>
#include <stdio.h>

options_t g_opt;
void crash_install(void);

static int checks, failed;
#define CHECK(x) (checks++, (x) ? 0 : (failed++, printf("failed line %d: %s\n", __LINE__, #x)))

// ---- the driver ----
enum { FINE, FAULTS_WITH_PIXEL_SHADER, FAULTS_DEEP_IN_THE_STACK, ALWAYS_FAULTS };
static int g_mode;
static volatile LONG g_inside, g_most;  // how many threads are in the driver, and were at most
static size_t g_given;                  // bytes of an old pipeline cache
#define PIPELINE ((VkPipeline)(uintptr_t)0x1111)
#define DRAWS_NOTHING ((VkPipeline)(uintptr_t)0x2222)
#define COMPUTE ((VkPipeline)(uintptr_t)0x3333)
#define BAD_SHADER ((VkShaderModule)(uintptr_t)0x77)

static __attribute__((noinline)) int deep(int n) {
    volatile char room[4096];
    room[n & 4095] = (char)n;
    return n ? deep(n - 1) + room[1] : *(volatile int *)8;
}
static VKAPI_ATTR VkResult VKAPI_CALL drv_graphics(VkDevice d, VkPipelineCache c, uint32_t n, const VkGraphicsPipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out) {
    LONG in = InterlockedIncrement(&g_inside);
    if (in > g_most) g_most = in;
    Sleep(1);
    InterlockedDecrement(&g_inside);
    bool pixel = false;
    for (uint32_t i = 0; i < ci->stageCount; i++) pixel |= ci->pStages[i].stage == VK_SHADER_STAGE_FRAGMENT_BIT;
    if (g_mode == ALWAYS_FAULTS || (g_mode == FAULTS_WITH_PIXEL_SHADER && pixel)) *(volatile int *)8;
    if (g_mode == FAULTS_DEEP_IN_THE_STACK && pixel) deep(60);
    if (g_mode != FINE) CHECK(ci->pRasterizationState->rasterizerDiscardEnable && c == VK_NULL_HANDLE);
    *out = pixel ? PIPELINE : DRAWS_NOTHING;
    return VK_SUCCESS;
}
static VKAPI_ATTR VkResult VKAPI_CALL drv_compute(VkDevice d, VkPipelineCache c, uint32_t n, const VkComputePipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out) {
    if (g_mode != FINE && ci->stage.module == BAD_SHADER) *(volatile int *)16;
    *out = COMPUTE;
    return VK_SUCCESS;
}
static VKAPI_ATTR VkResult VKAPI_CALL drv_module(VkDevice d, const VkShaderModuleCreateInfo *ci, const VkAllocationCallbacks *a, VkShaderModule *out) {
    static LONG next = 0x100;
    *out = (VkShaderModule)(uintptr_t)InterlockedIncrement(&next);
    return VK_SUCCESS;
}
static VKAPI_ATTR void VKAPI_CALL drv_unmodule(VkDevice d, VkShaderModule m, const VkAllocationCallbacks *a) {}
static VKAPI_ATTR VkResult VKAPI_CALL drv_cache(VkDevice d, const VkPipelineCacheCreateInfo *ci, const VkAllocationCallbacks *a, VkPipelineCache *out) {
    g_given = ci->initialDataSize;
    return VK_SUCCESS;
}
static VKAPI_ATTR void VKAPI_CALL drv_properties(VkPhysicalDevice pd, VkPhysicalDeviceProperties2 *p) {
    p->properties.vendorID = 0x1002;
    strcpy(((VkPhysicalDeviceDriverProperties *)p->pNext)->driverName, "stand-in");
}
static VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL drv_address(VkInstance i, const char *name) { return (PFN_vkVoidFunction)drv_properties; }

static VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL drv_device_address(VkDevice d, const char *name) {
    return !strcmp(name, "vkCreateComputePipelines") ? (PFN_vkVoidFunction)drv_compute : !strcmp(name, "vkCreateGraphicsPipelines") ? (PFN_vkVoidFunction)drv_graphics : (PFN_vkVoidFunction)drv_unmodule;
}

// ---- the game ----
static VkPipelineShaderStageCreateInfo g_stages[2];
static VkPipelineRasterizationStateCreateInfo g_raster;
static VkGraphicsPipelineCreateInfo g_graphics = { .stageCount = 2, .pStages = g_stages, .pRasterizationState = &g_raster, .basePipelineIndex = -1 };

static VkResult one(VkPipeline *p) {
    *p = VK_NULL_HANDLE;
    return guard_graphics(drv_graphics, NULL, (VkPipelineCache)(uintptr_t)5, 1, &g_graphics, NULL, p);
}
static volatile LONG g_wrong;
static PFN_vkCreateGraphicsPipelines g_own;  // as the loader's own parts call it
static unsigned __stdcall many(void *arg) {
    VkPipeline p;
    for (int i = 0; i < 10; i++) if (one(&p) != VK_SUCCESS || p != DRAWS_NOTHING) InterlockedIncrement(&g_wrong);
    for (int i = 0; i < 10; i++) if (g_own(NULL, VK_NULL_HANDLE, 1, &g_graphics, NULL, &p) != VK_ERROR_UNKNOWN || p) InterlockedIncrement(&g_wrong);
    return 0;
}

int main(void) {
    g_log_level = LOG_ERR;
    snprintf(g_opt.data_root, sizeof g_opt.data_root, "driver_guard_test");
    CreateDirectoryA(g_opt.data_root, NULL);

    char v[8] = "";
    guard_before_driver();
    GetEnvironmentVariableA("AMD_ENABLE_LLPC", v, sizeof v);
    CHECK(!strcmp(v, "0") && getenv("AMD_ENABLE_LLPC") && !strcmp(getenv("AMD_ENABLE_LLPC"), "0"));
    guard_device(NULL, NULL, drv_address);
    crash_install();

    PFN_vkCreateShaderModule module = guard_inner("vkCreateShaderModule", drv_module);
    PFN_vkDestroyShaderModule unmodule = guard_inner("vkDestroyShaderModule", drv_unmodule);
    PFN_vkCreatePipelineCache cache = guard_inner("vkCreatePipelineCache", drv_cache);
    CHECK(guard_inner("vkCmdDraw", drv_unmodule) == (void *)drv_unmodule);  // the rest is left alone

    uint32_t code[4] = { 0x07230203, 1, 2, 3 };
    VkPipelineCacheCreateInfo old = { .initialDataSize = sizeof code, .pInitialData = code };
    VkPipelineCache pc;
    g_given = 1;
    cache(NULL, &old, NULL, &pc);
    CHECK(g_given == 0);

    VkShaderModuleCreateInfo mi = { .codeSize = sizeof code, .pCode = code };
    VkShaderModule vertex, pixel;
    module(NULL, &mi, NULL, &vertex);
    module(NULL, &mi, NULL, &pixel);
    g_stages[0] = (VkPipelineShaderStageCreateInfo){ .stage = VK_SHADER_STAGE_VERTEX_BIT, .module = vertex, .pName = "main" };
    g_stages[1] = (VkPipelineShaderStageCreateInfo){ .stage = VK_SHADER_STAGE_FRAGMENT_BIT, .module = pixel, .pName = "main" };

    VkPipeline p;
    g_mode = FINE;
    CHECK(one(&p) == VK_SUCCESS && p == PIPELINE);
    g_mode = FAULTS_WITH_PIXEL_SHADER;
    CHECK(one(&p) == VK_SUCCESS && p == DRAWS_NOTHING);
    g_mode = FAULTS_DEEP_IN_THE_STACK;
    CHECK(one(&p) == VK_SUCCESS && p == DRAWS_NOTHING);
    g_mode = ALWAYS_FAULTS;
    CHECK(one(&p) == VK_ERROR_UNKNOWN && p == VK_NULL_HANDLE);
    g_mode = FINE;
    CHECK(one(&p) == VK_SUCCESS && p == PIPELINE);

    g_mode = FAULTS_WITH_PIXEL_SHADER;
    VkComputePipelineCreateInfo ci = { .stage = { .stage = VK_SHADER_STAGE_COMPUTE_BIT, .module = BAD_SHADER, .pName = "main" } };
    CHECK(guard_compute(drv_compute, NULL, VK_NULL_HANDLE, 1, &ci, NULL, &p) == VK_SUCCESS && p == COMPUTE);
    VkGraphicsPipelineCreateInfo two[2] = { g_graphics, g_graphics };
    VkPipeline ps[2] = { 0 };
    CHECK(guard_graphics(drv_graphics, NULL, VK_NULL_HANDLE, 2, two, NULL, ps) == VK_SUCCESS && ps[0] == DRAWS_NOTHING && ps[1] == DRAWS_NOTHING);

    // the loader's own: an error, so that they turn themselves off
    PFN_vkGetDeviceProcAddr gdpa = guard_gdpa(drv_device_address);
    CHECK(gdpa(NULL, "vkCmdDraw") == (PFN_vkVoidFunction)drv_unmodule);
    PFN_vkCreateComputePipelines own_compute = (PFN_vkCreateComputePipelines)gdpa(NULL, "vkCreateComputePipelines");
    g_own = (PFN_vkCreateGraphicsPipelines)gdpa(NULL, "vkCreateGraphicsPipelines");
    CHECK(own_compute(NULL, VK_NULL_HANDLE, 1, &ci, NULL, &p) == VK_ERROR_UNKNOWN && p == VK_NULL_HANDLE);
    g_mode = FINE;
    CHECK(own_compute(NULL, VK_NULL_HANDLE, 1, &ci, NULL, &p) == VK_SUCCESS && p == COMPUTE);
    g_mode = FAULTS_WITH_PIXEL_SHADER;

    uint32_t back[4] = { 0 };
    FILE *f = fopen("driver_guard_test\\driver_crash\\001_10.spv", "rb");  // the first fault, the pixel shader
    CHECK(f && fread(back, 1, sizeof back, f) == sizeof back && !memcmp(back, code, sizeof code));
    if (f) fclose(f);

    HANDLE threads[8];
    g_most = 0;
    for (int i = 0; i < 8; i++) threads[i] = (HANDLE)_beginthreadex(NULL, 0, many, NULL, 0, NULL);
    WaitForMultipleObjects(8, threads, TRUE, INFINITE);
    CHECK(g_most == 1 && !g_wrong);

    unmodule(NULL, vertex, NULL);
    unmodule(NULL, pixel, NULL);
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
