// Keeps a fault in the graphics driver's shader compiler from ending the game. See driver_guard.c.
#pragma once
#include "common.h"
#include <windows.h>
#include <vulkan/vulkan.h>

extern bool g_guard_off, g_guard_any, g_guard_llpc;  // --no-driver-guard, --driver-guard, --amd-llpc

void guard_before_driver(void);  // before vulkan-1.dll is loaded
void guard_device(VkPhysicalDevice pd, VkInstance inst, PFN_vkGetInstanceProcAddr gipa);  // before vkCreateDevice
void *guard_inner(const char *name, void *fn);  // what the loader's hooks call in the place of the driver's fn (Windows convention)
VkResult guard_graphics(PFN_vkCreateGraphicsPipelines real, VkDevice d, VkPipelineCache c, uint32_t n, const VkGraphicsPipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out);
VkResult guard_compute(PFN_vkCreateComputePipelines real, VkDevice d, VkPipelineCache c, uint32_t n, const VkComputePipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out);
PFN_vkGetDeviceProcAddr guard_gdpa(PFN_vkGetDeviceProcAddr gdpa);  // after guard_device: for the parts of the loader that build pipelines of their own
bool guard_crash(EXCEPTION_POINTERS *ep);  // from the crash handler: true if the fault was the driver's, in here; then the program goes on
