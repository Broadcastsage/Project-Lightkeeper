// A body of the player's own over that of a character: see own_body.c. Without the player's file nothing of this is there.
#pragma once
#include "vk_follow.h"
// A pipeline: its shaders (FNV-1a of their words), how many pictures it writes, the vertex streams, and ours in its place
// (over: for what is only light, laid over the rest).
typedef struct { uint32_t vertex, fragment, colors, stride, streams; bool culls; VkPipeline ours, over; } look;
enum { BOUND_SETS = 4, BOUND_DYNAMIC = 12, STREAMS = 3 };
typedef struct {  // what is bound for the next draw
    VkCommandBuffer cb;
    VkPipeline pipe;
    look l;
    bool have_look, have_set;
    set_info set, skin;    // sets 0 and 1: the first binding of each has constants, with the bones and of the material
    struct { VkPipelineLayout layout; VkDescriptorSet set; uint32_t n, dynamic[BOUND_DYNAMIC]; } s[BOUND_SETS];
    VkBuffer vertices[STREAMS], indices;
    VkDeviceSize vertices_at[STREAMS], indices_at;
    VkIndexType type;
    bool viewed;
    VkViewport view;
} bound_now;
bool own_body_on(void);
void own_body_features(VkPhysicalDevice pd, VkInstance inst, PFN_vkGetInstanceProcAddr gipa, VkDeviceCreateInfo *c);  // before the device is made
void own_body_device(VkPhysicalDevice pd, VkDevice dev, VkInstance inst, PFN_vkGetInstanceProcAddr gipa, PFN_vkGetDeviceProcAddr gdpa);
void own_body_frame(void);  // before each picture is shown
uint32_t own_body_shader(const VkShaderModuleCreateInfo *ci);
void own_body_pipeline(VkDevice d, const VkGraphicsPipelineCreateInfo *ci, look *l);  // l has the shaders
bool own_body_draw(const bound_now *b, uint32_t indices, uint32_t instances, uint32_t first, int32_t base, uint32_t first_instance);  // true: the game's own is left out
bool own_body_preview_effect(const bound_now *b, uint32_t count, bool indexed);
bool own_body_backdrop(const bound_now *b, uint32_t count);  // the light and the haze behind him on the character screen
