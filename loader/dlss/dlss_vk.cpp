// See dlss_vk.h. NGX is NVIDIA's name for the library that loads nvngx_dlss.dll, which has to lie beside drloader.exe.
#include <stdio.h>
#include <string.h>
#include <windows.h>
#include "dlss_vk.h"
#include <nvsdk_ngx_helpers_vk.h>

static const char PROJECT[] = "6b1f3c52-9a0e-4d57-8e24-c1d7a35f0b98";  // made up for this project; NVIDIA only asks for a GUID
static void (*g_message)(const char *);
static NVSDK_NGX_Parameter *g_params;
static VkDevice g_device;
struct dlss { uint32_t w, h, ow, oh; NVSDK_NGX_Handle *handle; };

static bool fail(const char *what, NVSDK_NGX_Result r) {
    char t[160];
    snprintf(t, sizeof t, "%s (0x%08x)", what, (unsigned)r);
    if (g_message) g_message(t);
    return false;
}
static const wchar_t *folder() {  // that of drloader.exe
    static wchar_t path[MAX_PATH];
    if (!*path) {
        GetModuleFileNameW(NULL, path, MAX_PATH - 1);
        wchar_t *end = wcsrchr(path, L'\\');
        if (end) *end = 0;
    }
    return path;
}
static const NVSDK_NGX_FeatureCommonInfo *common() {
    static const wchar_t *paths[1];
    static NVSDK_NGX_FeatureCommonInfo c = {};
    paths[0] = folder();
    c.PathListInfo.Path = paths;
    c.PathListInfo.Length = 1;
    c.LoggingInfo.MinimumLoggingLevel = NVSDK_NGX_LOGGING_LEVEL_OFF;
    return &c;
}
extern "C" uint32_t dlss_extensions(VkInstance instance, VkPhysicalDevice gpu, const char **names, uint32_t room, void (*message)(const char *)) {
    g_message = message;
    NVSDK_NGX_FeatureDiscoveryInfo d = {};
    d.SDKVersion = NVSDK_NGX_Version_API;
    d.FeatureID = NVSDK_NGX_Feature_SuperSampling;
    d.Identifier.IdentifierType = NVSDK_NGX_Application_Identifier_Type_Project_Id;
    d.Identifier.v.ProjectDesc = { PROJECT, NVSDK_NGX_ENGINE_TYPE_CUSTOM, "1.0" };
    d.ApplicationDataPath = folder();
    d.FeatureInfo = common();
    uint32_t n = 0;
    VkExtensionProperties *e = NULL;
    NVSDK_NGX_Result r = instance ? NVSDK_NGX_VULKAN_GetFeatureDeviceExtensionRequirements(instance, gpu, &d, &n, &e)
                                  : NVSDK_NGX_VULKAN_GetFeatureInstanceExtensionRequirements(&d, &n, &e);
    if (NVSDK_NGX_FAILED(r)) { fail("NVIDIA's library does not say which extensions it needs", r); return 0; }
    if (n > room) n = room;
    for (uint32_t i = 0; i < n && e; i++) names[i] = e[i].extensionName;
    return e ? n : 0;
}
extern "C" bool dlss_start(PFN_vkGetInstanceProcAddr gipa, VkInstance instance, VkPhysicalDevice gpu, PFN_vkGetDeviceProcAddr gdpa, VkDevice device,
                           void (*message)(const char *)) {
    g_message = message;
    g_device = device;
    NVSDK_NGX_Result r = NVSDK_NGX_VULKAN_Init_with_ProjectID(PROJECT, NVSDK_NGX_ENGINE_TYPE_CUSTOM, "1.0", folder(), instance, gpu, device, gipa, gdpa,
                                                                common(), NVSDK_NGX_Version_API);
    if (NVSDK_NGX_FAILED(r)) return fail("NVIDIA's library does not start on this GPU", r);
    r = NVSDK_NGX_VULKAN_GetCapabilityParameters(&g_params);
    if (NVSDK_NGX_FAILED(r) || !g_params) return fail("NVIDIA's library does not say what it can do", r);
    int there = 0, why = 0;
    g_params->Get(NVSDK_NGX_Parameter_SuperSampling_Available, &there);
    g_params->Get(NVSDK_NGX_Parameter_SuperSampling_FeatureInitResult, &why);
    return there ? true : fail("DLSS is not available: no RTX card, an old driver, or nvngx_dlss.dll is not beside drloader.exe", (NVSDK_NGX_Result)why);
}
extern "C" dlss *dlss_create(uint32_t w, uint32_t h, uint32_t ow, uint32_t oh) { return g_params ? new dlss{ w, h, ow, oh, NULL } : NULL; }
static NVSDK_NGX_Resource_VK resource(const dlss_image &i, bool write) {
    return NVSDK_NGX_Create_ImageView_Resource_VK(i.view, i.image, { VK_IMAGE_ASPECT_COLOR_BIT, i.mip, 1, i.layer, 1 }, i.format, i.w, i.h, write);
}
extern "C" bool dlss_record(dlss *d, VkCommandBuffer cb, const dlss_frame *f) {
    if (!d->handle) {
        const float scale = (float)d->ow / (float)d->w;
        NVSDK_NGX_DLSS_Create_Params c = {};
        c.Feature.InWidth = d->w; c.Feature.InHeight = d->h; c.Feature.InTargetWidth = d->ow; c.Feature.InTargetHeight = d->oh;
        c.Feature.InPerfQualityValue = scale < 1.05f ? NVSDK_NGX_PerfQuality_Value_DLAA : scale < 1.6f ? NVSDK_NGX_PerfQuality_Value_MaxQuality :
                                       scale < 1.9f ? NVSDK_NGX_PerfQuality_Value_Balanced : NVSDK_NGX_PerfQuality_Value_MaxPerf;
        c.InFeatureCreateFlags = NVSDK_NGX_DLSS_Feature_Flags_MVLowRes | NVSDK_NGX_DLSS_Feature_Flags_DepthInverted;  // the colour is after tone mapping
        NVSDK_NGX_Result r = NGX_VULKAN_CREATE_DLSS_EXT1(g_device, cb, 1, 1, &d->handle, g_params, &c);
        if (NVSDK_NGX_FAILED(r)) { d->handle = NULL; return fail("DLSS could not be made", r); }
    }
    NVSDK_NGX_Resource_VK color = resource(f->color, false), depth = resource(f->depth, false), motion = resource(f->motion, false), out = resource(f->output, true);
    NVSDK_NGX_VK_DLSS_Eval_Params e = {};
    e.Feature.pInColor = &color; e.Feature.pInOutput = &out; e.pInDepth = &depth; e.pInMotionVectors = &motion;
    e.InJitterOffsetX = f->jitter_x; e.InJitterOffsetY = f->jitter_y; e.InMVScaleX = f->motion_x; e.InMVScaleY = f->motion_y;
    e.InRenderSubrectDimensions = { d->w, d->h }; e.InReset = f->reset; e.InFrameTimeDeltaInMsec = f->frame_ms;
    NVSDK_NGX_Result r = NGX_VULKAN_EVALUATE_DLSS_EXT(cb, d->handle, g_params, &e);
    return NVSDK_NGX_FAILED(r) ? fail("DLSS reported an error", r) : true;
}
extern "C" void dlss_destroy(dlss *d) {
    if (!d) return;
    if (d->handle) NVSDK_NGX_VULKAN_ReleaseFeature(d->handle);
    delete d;
}
