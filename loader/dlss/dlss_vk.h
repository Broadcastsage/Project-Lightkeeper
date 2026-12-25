// NVIDIA's DLSS Super Resolution on a Vulkan device that belongs to somebody else. Only built with the user's own copy of NVIDIA's SDK
// (docs/dlss.md); nothing of NVIDIA is in the repository. Same conventions as fsr3_vk.h, which says what the inputs are.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <vulkan/vulkan.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct dlss dlss;
typedef struct { VkImage image; VkImageView view; VkFormat format; uint32_t mip, layer, w, h; } dlss_image;
typedef struct {
    dlss_image color, depth, motion;  // in VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL
    dlss_image output;                // storage image, VK_IMAGE_LAYOUT_GENERAL
    float jitter_x, jitter_y, motion_x, motion_y, frame_ms;
    bool reset;
} dlss_frame;
// The extensions that DLSS asks for: of the instance if instance is NULL, else of the device. The number of names.
uint32_t dlss_extensions(VkInstance instance, VkPhysicalDevice gpu, const char **names, uint32_t room, void (*message)(const char *));
// Once per device. False if this GPU, driver or copy of nvngx_dlss.dll cannot do it (the reason goes to message).
bool dlss_start(PFN_vkGetInstanceProcAddr gipa, VkInstance instance, VkPhysicalDevice gpu, PFN_vkGetDeviceProcAddr gdpa, VkDevice device, void (*message)(const char *));
dlss *dlss_create(uint32_t w, uint32_t h, uint32_t ow, uint32_t oh);
// Outside a render pass. It changes what is bound for compute. The first time it also makes the scaler. The caller waits before and after.
bool dlss_record(dlss *d, VkCommandBuffer cb, const dlss_frame *f);
void dlss_destroy(dlss *d);  // when the GPU has finished with it
#ifdef __cplusplus
}
#endif
