// The small Vulkan backend that AMD's ffx_fsr3upscaler.cpp needs (AMD's own serves all its effects and wants its shader compiler).
// Our images stay in VK_IMAGE_LAYOUT_GENERAL, and every job waits for the one before.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <new>
#define VK_NO_PROTOTYPES
#include "fsr3_vk.h"
#include <FidelityFX/host/ffx_fsr3upscaler.h>
#include "ffx_fsr3upscaler_private.h"
#include "fsr3_spv.h"

#define INSTANCE_FUNCTIONS(X) X(GetPhysicalDeviceMemoryProperties) X(GetPhysicalDeviceProperties)
#define DEVICE_FUNCTIONS(X) X(CreateImage) X(DestroyImage) X(GetImageMemoryRequirements) X(BindImageMemory) X(CreateImageView) X(DestroyImageView) \
    X(CreateBuffer) X(DestroyBuffer) X(GetBufferMemoryRequirements) X(BindBufferMemory) X(AllocateMemory) X(FreeMemory) X(MapMemory) \
    X(CreateSampler) X(DestroySampler) X(CreateShaderModule) X(DestroyShaderModule) X(CreateDescriptorSetLayout) X(DestroyDescriptorSetLayout) \
    X(CreatePipelineLayout) X(DestroyPipelineLayout) X(CreateComputePipelines) X(DestroyPipeline) X(CreateDescriptorPool) X(DestroyDescriptorPool) \
    X(ResetDescriptorPool) X(AllocateDescriptorSets) X(UpdateDescriptorSets) X(CmdPipelineBarrier) X(CmdClearColorImage) \
    X(CmdCopyBufferToImage) X(CmdBindPipeline) X(CmdBindDescriptorSets) X(CmdDispatch)

namespace {
enum { RESOURCES = 160, FIRST_GUEST = 128, MIPS = 13, JOBS = 40, SLOTS = 8, CONSTANTS = 16384, UPLOAD = 4096, SETS = 16 };
struct resource {
    VkImage image; VkDeviceMemory memory; VkImageView view, mips[MIPS]; VkImageLayout layout;
    FfxResourceDescription d;
    uint32_t upload_at, upload_size;  // first contents, waiting in the upload buffer
};
struct pipeline { VkPipeline pipe; VkPipelineLayout layout; VkDescriptorSetLayout set; };
struct mapped { VkBuffer buffer; VkDeviceMemory memory; uint8_t *at; };
struct slot { VkDescriptorPool pool; mapped constants; uint32_t used; };
}
struct fsr3 {
#define X(n) PFN_vk##n n;
    INSTANCE_FUNCTIONS(X) DEVICE_FUNCTIONS(X)
#undef X
    VkDevice device; VkPhysicalDeviceMemoryProperties memory; uint32_t align;
    void (*message)(const char *);
    FfxFsr3UpscalerContext context; bool made;
    resource r[RESOURCES]; uint32_t nguests;
    int shared[3];  // the three textures that AMD's code leaves to the caller
    VkSampler samplers[2];
    mapped upload; uint32_t upload_used; bool fresh;
    slot slots[SLOTS]; uint32_t nslots, now;
    FfxGpuJobDescription jobs[JOBS]; uint32_t njobs;
    bool failed;
    fsr3_size world, out;
};
static FfxErrorCode fail(fsr3 *f, const char *what, int code) {
    char t[160];
    snprintf(t, sizeof t, "%s (%d)", what, code);
    if (f->message && !f->failed) f->message(t);
    f->failed = true;
    return FFX_ERROR_BACKEND_API_ERROR;
}
#define TRY(call) do { VkResult r_ = f->call; if (r_ != VK_SUCCESS) return fail(f, #call, r_); } while (0)
static fsr3 *self(FfxInterface *b) { return (fsr3 *)b->scratchBuffer; }

static int memory_type(fsr3 *f, uint32_t bits, VkMemoryPropertyFlags want) {
    for (uint32_t i = 0; i < f->memory.memoryTypeCount; i++)
        if ((bits >> i & 1) && (f->memory.memoryTypes[i].propertyFlags & want) == want) return (int)i;
    return -1;
}
static FfxErrorCode make_mapped(fsr3 *f, mapped *m, VkDeviceSize size, VkBufferUsageFlags usage) {
    VkBufferCreateInfo ci = { VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO };
    ci.size = size; ci.usage = usage;
    TRY(CreateBuffer(f->device, &ci, NULL, &m->buffer));
    VkMemoryRequirements q;
    f->GetBufferMemoryRequirements(f->device, m->buffer, &q);
    int type = memory_type(f, q.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    if (type < 0) return fail(f, "no memory for a buffer", 0);
    VkMemoryAllocateInfo ai = { VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, q.size, (uint32_t)type };
    TRY(AllocateMemory(f->device, &ai, NULL, &m->memory));
    TRY(BindBufferMemory(f->device, m->buffer, m->memory, 0));
    TRY(MapMemory(f->device, m->memory, 0, VK_WHOLE_SIZE, 0, (void **)&m->at));
    return FFX_OK;
}
static VkFormat format_of(FfxSurfaceFormat s) {
    switch (s) {
    case FFX_SURFACE_FORMAT_R32G32B32A32_FLOAT: return VK_FORMAT_R32G32B32A32_SFLOAT;
    case FFX_SURFACE_FORMAT_R16G16B16A16_FLOAT: return VK_FORMAT_R16G16B16A16_SFLOAT;
    case FFX_SURFACE_FORMAT_R32G32_FLOAT: return VK_FORMAT_R32G32_SFLOAT;
    case FFX_SURFACE_FORMAT_R8_UINT: return VK_FORMAT_R8_UINT;
    case FFX_SURFACE_FORMAT_R32_UINT: return VK_FORMAT_R32_UINT;
    case FFX_SURFACE_FORMAT_R8G8B8A8_UNORM: return VK_FORMAT_R8G8B8A8_UNORM;
    case FFX_SURFACE_FORMAT_R16G16_FLOAT: return VK_FORMAT_R16G16_SFLOAT;
    case FFX_SURFACE_FORMAT_R16_FLOAT: return VK_FORMAT_R16_SFLOAT;
    case FFX_SURFACE_FORMAT_R16_SNORM: return VK_FORMAT_R16_SNORM;
    case FFX_SURFACE_FORMAT_R8_UNORM: return VK_FORMAT_R8_UNORM;
    case FFX_SURFACE_FORMAT_R8G8_UNORM: return VK_FORMAT_R8G8_UNORM;
    case FFX_SURFACE_FORMAT_R32_FLOAT: return VK_FORMAT_R32_SFLOAT;
    default: return VK_FORMAT_UNDEFINED;
    }
}
static uint32_t full_chain(uint32_t w, uint32_t h) { uint32_t n = 1; for (uint32_t m = w > h ? w : h; m > 1; m >>= 1) n++; return n; }

static FfxVersionNumber b_version(FfxInterface *) { return FFX_SDK_MAKE_VERSION(1, 1, 4); }
static FfxErrorCode b_usage(FfxInterface *, FfxUInt32, FfxEffectMemoryUsage *u) { memset(u, 0, sizeof *u); return FFX_OK; }
static FfxErrorCode b_context(FfxInterface *, FfxEffect, FfxEffectBindlessConfig *, FfxUInt32 *id) { *id = 0; return FFX_OK; }
static FfxErrorCode b_context_end(FfxInterface *, FfxUInt32) { return FFX_OK; }
static FfxErrorCode b_caps(FfxInterface *, FfxDeviceCapabilities *c) {
    memset(c, 0, sizeof *c);
    c->maximumSupportedShaderModel = FFX_SHADER_MODEL_5_1;
    c->waveLaneCountMin = 32; c->waveLaneCountMax = 64;  // makes AMD's code choose the table for Lanczos: what fsr3_spv.h has
    return FFX_OK;
}
static FfxErrorCode b_create(FfxInterface *b, const FfxCreateResourceDescription *c, FfxUInt32, FfxResourceInternal *out) {
    fsr3 *f = self(b);
    // AMD's code takes the number after a texture's own for its upload copy. Here that one is always empty.
    int i = 2;
    while (i < FIRST_GUEST && f->r[i].image) i += 2;
    if (i >= FIRST_GUEST) return fail(f, "too many textures", i);
    resource *r = &f->r[i];
    r->d = c->resourceDescription;
    if (r->d.type != FFX_RESOURCE_TYPE_TEXTURE2D) return fail(f, "a resource that is not a texture", r->d.type);
    if (!r->d.mipCount) r->d.mipCount = full_chain(r->d.width, r->d.height);
    r->layout = VK_IMAGE_LAYOUT_GENERAL;
    bool written = r->d.usage != FFX_RESOURCE_USAGE_READ_ONLY;
    VkImageCreateInfo ci = { VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO };
    ci.imageType = VK_IMAGE_TYPE_2D; ci.format = format_of(r->d.format);
    ci.extent = { r->d.width, r->d.height, 1 }; ci.mipLevels = r->d.mipCount; ci.arrayLayers = 1; ci.samples = VK_SAMPLE_COUNT_1_BIT;
    ci.usage = VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT | (written ? VK_IMAGE_USAGE_STORAGE_BIT : 0);
    if (!ci.format || ci.mipLevels > MIPS) return fail(f, "a texture of an unknown kind", r->d.format);
    TRY(CreateImage(f->device, &ci, NULL, &r->image));
    VkMemoryRequirements q;
    f->GetImageMemoryRequirements(f->device, r->image, &q);
    int type = memory_type(f, q.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    if (type < 0) return fail(f, "no memory for a texture", 0);
    VkMemoryAllocateInfo ai = { VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, q.size, (uint32_t)type };
    TRY(AllocateMemory(f->device, &ai, NULL, &r->memory));
    TRY(BindImageMemory(f->device, r->image, r->memory, 0));
    VkImageViewCreateInfo vi = { VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO };
    vi.image = r->image; vi.viewType = VK_IMAGE_VIEW_TYPE_2D; vi.format = ci.format;
    vi.subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, ci.mipLevels, 0, 1 };
    TRY(CreateImageView(f->device, &vi, NULL, &r->view));
    vi.subresourceRange.levelCount = 1;
    for (uint32_t m = 0; written && m < ci.mipLevels; m++) {
        vi.subresourceRange.baseMipLevel = m;
        TRY(CreateImageView(f->device, &vi, NULL, &r->mips[m]));
    }
    const FfxResourceInitData *d = &c->initData;
    if (d->type == FFX_RESOURCE_INIT_DATA_TYPE_BUFFER || d->type == FFX_RESOURCE_INIT_DATA_TYPE_VALUE) {
        if (f->upload_used + d->size > UPLOAD || r->d.height != 1) return fail(f, "first contents too big", (int)d->size);
        r->upload_at = f->upload_used; r->upload_size = (uint32_t)d->size;
        if (d->type == FFX_RESOURCE_INIT_DATA_TYPE_BUFFER) memcpy(f->upload.at + r->upload_at, d->buffer, d->size);
        else memset(f->upload.at + r->upload_at, d->value, d->size);
        f->upload_used += ((uint32_t)d->size + 15) & ~15u;
    }
    out->internalIndex = i;
    return FFX_OK;
}
static FfxErrorCode b_register(FfxInterface *b, const FfxResource *in, FfxUInt32, FfxResourceInternal *out) {
    fsr3 *f = self(b);
    out->internalIndex = 0;
    if (!in->resource) return FFX_OK;
    resource *own = (resource *)in->resource;
    if (own >= f->r && own < f->r + FIRST_GUEST) { out->internalIndex = (int32_t)(own - f->r); return FFX_OK; }  // one of the shared three
    if (f->nguests >= RESOURCES - FIRST_GUEST) return fail(f, "too many textures from outside", 0);
    int i = FIRST_GUEST + (int)f->nguests++;
    const fsr3_image *g = (const fsr3_image *)in->resource;
    resource *r = &f->r[i];
    memset(r, 0, sizeof *r);
    r->view = r->mips[0] = g->view; r->layout = g->layout; r->d = in->description;
    out->internalIndex = i;
    return FFX_OK;
}
static FfxErrorCode b_unregister(FfxInterface *b, FfxCommandList, FfxUInt32) { self(b)->nguests = 0; return FFX_OK; }
static FfxResourceDescription b_describe(FfxInterface *b, FfxResourceInternal r) { return self(b)->r[r.internalIndex].d; }
static FfxErrorCode b_destroy(FfxInterface *b, FfxResourceInternal n, FfxUInt32) {
    fsr3 *f = self(b);
    if (n.internalIndex <= 0 || n.internalIndex >= FIRST_GUEST) return FFX_OK;
    resource *r = &f->r[n.internalIndex];
    for (VkImageView v : r->mips) if (v) f->DestroyImageView(f->device, v, NULL);
    if (r->view) f->DestroyImageView(f->device, r->view, NULL);
    if (r->image) f->DestroyImage(f->device, r->image, NULL);
    if (r->memory) f->FreeMemory(f->device, r->memory, NULL);
    memset(r, 0, sizeof *r);
    return FFX_OK;
}
static FfxErrorCode b_constants(FfxInterface *b, void *data, FfxUInt32 size, FfxConstantBuffer *out) {
    fsr3 *f = self(b);
    slot *s = &f->slots[f->now];
    if (s->used + size > CONSTANTS) return fail(f, "too many constants", (int)size);
    out->data = (uint32_t *)(s->constants.at + s->used);
    out->num32BitEntries = size / 4;
    memcpy(out->data, data, size);
    s->used += (size + f->align - 1) & ~(f->align - 1);
    return FFX_OK;
}
static FfxErrorCode b_pipeline(FfxInterface *b, FfxEffect, FfxPass pass, uint32_t options, const FfxPipelineDescription *d, FfxUInt32, FfxPipelineState *out) {
    fsr3 *f = self(b);
    memset(out, 0, sizeof *out);
    wcscpy_s(out->name, d->name);
    out->passId = pass;
    const fsr3_shader *s = NULL;
    for (const fsr3_shader &k : fsr3_shaders) if (k.pass == pass) s = &k;
    if (!s) return FFX_OK;  // the debug view and the automatic mask: never scheduled here
    uint32_t sharpen = pass == FFX_FSR3UPSCALER_PASS_ACCUMULATE_SHARPEN ? FSR3UPSCALER_SHADER_PERMUTATION_ENABLE_SHARPENING : 0;
    if (options != (sharpen | FSR3UPSCALER_SHADER_PERMUTATION_USE_LANCZOS_TYPE | FSR3UPSCALER_SHADER_PERMUTATION_LOW_RES_MOTION_VECTORS | FSR3UPSCALER_SHADER_PERMUTATION_DEPTH_INVERTED))
        return fail(f, "a variant that fsr3_spv.h does not have", (int)options);
    VkDescriptorSetLayoutBinding l[18] = {};
    uint32_t n = 0;
    for (const fsr3_binding &k : s->bindings) {
        if (!k.name) break;
        l[n].binding = k.slot; l[n].descriptorCount = 1; l[n].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
        l[n++].descriptorType = k.kind == 0 ? VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE : k.kind == 1 ? VK_DESCRIPTOR_TYPE_STORAGE_IMAGE : VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;
        FfxResourceBinding *to = k.kind == 0 ? &out->srvTextureBindings[out->srvTextureCount++] : k.kind == 1 ? &out->uavTextureBindings[out->uavTextureCount++] : &out->constantBufferBindings[out->constCount++];
        to->slotIndex = k.slot;
        wcscpy_s(to->name, k.name);
    }
    for (uint32_t i = 0; i < 2; i++, n++) {
        l[n].binding = 1000 + i; l[n].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLER; l[n].descriptorCount = 1;
        l[n].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT; l[n].pImmutableSamplers = &f->samplers[i];
    }
    pipeline *p = new (std::nothrow) pipeline();
    if (!p) return FFX_ERROR_OUT_OF_MEMORY;
    out->pipeline = (FfxPipeline)p;
    VkDescriptorSetLayoutCreateInfo sl = { VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, NULL, 0, n, l };
    TRY(CreateDescriptorSetLayout(f->device, &sl, NULL, &p->set));
    VkPipelineLayoutCreateInfo pl = { VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO };
    pl.setLayoutCount = 1; pl.pSetLayouts = &p->set;
    TRY(CreatePipelineLayout(f->device, &pl, NULL, &p->layout));
    VkShaderModuleCreateInfo mi = { VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, s->size, s->code };
    VkShaderModule m;
    TRY(CreateShaderModule(f->device, &mi, NULL, &m));
    VkComputePipelineCreateInfo ci = { VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO };
    ci.stage = { VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_COMPUTE_BIT, m, "main", NULL };
    ci.layout = p->layout;
    VkResult r = f->CreateComputePipelines(f->device, VK_NULL_HANDLE, 1, &ci, NULL, &p->pipe);
    f->DestroyShaderModule(f->device, m, NULL);
    return r == VK_SUCCESS ? FFX_OK : fail(f, "vkCreateComputePipelines", r);
}
static FfxErrorCode b_pipeline_end(FfxInterface *b, FfxPipelineState *s, FfxUInt32) {
    fsr3 *f = self(b);
    pipeline *p = (pipeline *)s->pipeline;
    if (!p) return FFX_OK;
    if (p->pipe) f->DestroyPipeline(f->device, p->pipe, NULL);
    if (p->layout) f->DestroyPipelineLayout(f->device, p->layout, NULL);
    if (p->set) f->DestroyDescriptorSetLayout(f->device, p->set, NULL);
    delete p;
    s->pipeline = NULL;
    return FFX_OK;
}
static FfxErrorCode b_job(FfxInterface *b, const FfxGpuJobDescription *j) {
    fsr3 *f = self(b);
    if (f->njobs == JOBS) return fail(f, "too many jobs", JOBS);
    f->jobs[f->njobs++] = *j;
    return FFX_OK;
}
static void wait(fsr3 *f, VkCommandBuffer cb) {
    const VkPipelineStageFlags s = VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT | VK_PIPELINE_STAGE_TRANSFER_BIT;
    VkMemoryBarrier m = { VK_STRUCTURE_TYPE_MEMORY_BARRIER, NULL, VK_ACCESS_SHADER_WRITE_BIT | VK_ACCESS_TRANSFER_WRITE_BIT,
                          VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT | VK_ACCESS_TRANSFER_WRITE_BIT };
    f->CmdPipelineBarrier(cb, s, s, 0, 1, &m, 0, NULL, 0, NULL);
}
static void first_use(fsr3 *f, VkCommandBuffer cb) {
    for (int i = 2; i < FIRST_GUEST; i += 2) {
        resource *r = &f->r[i];
        if (!r->image) continue;
        VkImageMemoryBarrier m = { VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, NULL, 0, VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT | VK_ACCESS_TRANSFER_WRITE_BIT,
            VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL, VK_QUEUE_FAMILY_IGNORED, VK_QUEUE_FAMILY_IGNORED, r->image, { VK_IMAGE_ASPECT_COLOR_BIT, 0, r->d.mipCount, 0, 1 } };
        f->CmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT | VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &m);
        VkImageSubresourceRange all = { VK_IMAGE_ASPECT_COLOR_BIT, 0, r->d.mipCount, 0, 1 };
        VkClearColorValue zero = {};
        if (!r->upload_size) { f->CmdClearColorImage(cb, r->image, VK_IMAGE_LAYOUT_GENERAL, &zero, 1, &all); continue; }
        VkBufferImageCopy c = {};
        c.bufferOffset = r->upload_at; c.imageSubresource = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1 }; c.imageExtent = { r->d.width, r->d.height, 1 };
        f->CmdCopyBufferToImage(cb, f->upload.buffer, r->image, VK_IMAGE_LAYOUT_GENERAL, 1, &c);
    }
    f->fresh = false;
}
static FfxErrorCode compute(fsr3 *f, VkCommandBuffer cb, const FfxComputeJobDescription *j) {
    pipeline *p = (pipeline *)j->pipeline.pipeline;
    slot *s = &f->slots[f->now];
    if (!p) return fail(f, "a pass without a shader", (int)j->pipeline.passId);
    VkDescriptorSetAllocateInfo ai = { VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, NULL, s->pool, 1, &p->set };
    VkDescriptorSet set;
    TRY(AllocateDescriptorSets(f->device, &ai, &set));
    VkDescriptorImageInfo im[16]; VkDescriptorBufferInfo bu[FFX_MAX_NUM_CONST_BUFFERS]; VkWriteDescriptorSet w[16] = {};
    uint32_t n = 0;
    for (uint32_t i = 0; i < j->pipeline.srvTextureCount + j->pipeline.uavTextureCount; i++, n++) {
        bool written = i >= j->pipeline.srvTextureCount;
        uint32_t k = written ? i - j->pipeline.srvTextureCount : i;
        const resource *r = &f->r[written ? j->uavTextures[k].resource.internalIndex : j->srvTextures[k].resource.internalIndex];
        VkImageView v = written ? r->mips[j->uavTextures[k].mip < MIPS ? j->uavTextures[k].mip : 0] : r->view;
        if (!v) return fail(f, "a pass without one of its textures", (int)j->pipeline.passId * 100 + (int)i);
        im[n] = { VK_NULL_HANDLE, v, r->layout };
        w[n].dstBinding = (written ? j->pipeline.uavTextureBindings : j->pipeline.srvTextureBindings)[k].slotIndex;
        w[n].descriptorType = written ? VK_DESCRIPTOR_TYPE_STORAGE_IMAGE : VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE;
        w[n].pImageInfo = &im[n];
    }
    for (uint32_t i = 0; i < j->pipeline.constCount; i++, n++) {
        bu[i] = { s->constants.buffer, (VkDeviceSize)((uint8_t *)j->cbs[i].data - s->constants.at), j->cbs[i].num32BitEntries * 4ull };
        w[n].dstBinding = j->pipeline.constantBufferBindings[i].slotIndex;
        w[n].descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;
        w[n].pBufferInfo = &bu[i];
    }
    for (uint32_t i = 0; i < n; i++) { w[i].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET; w[i].dstSet = set; w[i].descriptorCount = 1; }
    f->UpdateDescriptorSets(f->device, n, w, 0, NULL);
    f->CmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, p->pipe);
    f->CmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, p->layout, 0, 1, &set, 0, NULL);
    f->CmdDispatch(cb, j->dimensions[0], j->dimensions[1], j->dimensions[2]);
    return FFX_OK;
}
static FfxErrorCode b_execute(FfxInterface *b, FfxCommandList list, FfxUInt32) {
    fsr3 *f = self(b);
    VkCommandBuffer cb = (VkCommandBuffer)list;
    if (f->fresh) first_use(f, cb);
    for (uint32_t i = 0; i < f->njobs && !f->failed; i++) {
        const FfxGpuJobDescription *j = &f->jobs[i];
        if (j->jobType == FFX_GPU_JOB_DISCARD) continue;
        // clears in a row do not need to wait for each other, but AMD's code clears one texture twice
        wait(f, cb);
        if (j->jobType == FFX_GPU_JOB_COMPUTE) { if (compute(f, cb, &j->computeJobDescriptor) != FFX_OK) break; continue; }
        if (j->jobType != FFX_GPU_JOB_CLEAR_FLOAT) { fail(f, "an unknown job", j->jobType); break; }
        const resource *r = &f->r[j->clearJobDescriptor.target.internalIndex];
        if (!r->image) { fail(f, "clearing a texture that does not exist", j->clearJobDescriptor.target.internalIndex); break; }
        VkClearColorValue v;
        memcpy(&v, j->clearJobDescriptor.color, sizeof v);
        VkImageSubresourceRange all = { VK_IMAGE_ASPECT_COLOR_BIT, 0, r->d.mipCount, 0, 1 };
        f->CmdClearColorImage(cb, r->image, VK_IMAGE_LAYOUT_GENERAL, &v, 1, &all);
    }
    f->njobs = 0;
    return f->failed ? FFX_ERROR_BACKEND_API_ERROR : FFX_OK;
}

static bool setup(fsr3 *f, uint32_t in_flight) {
    VkSamplerCreateInfo si = { VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO };
    si.addressModeU = si.addressModeV = si.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    si.maxLod = VK_LOD_CLAMP_NONE;
    for (int i = 0; i < 2; i++) {
        si.magFilter = si.minFilter = i ? VK_FILTER_LINEAR : VK_FILTER_NEAREST;
        si.mipmapMode = i ? VK_SAMPLER_MIPMAP_MODE_LINEAR : VK_SAMPLER_MIPMAP_MODE_NEAREST;
        VkResult r = f->CreateSampler(f->device, &si, NULL, &f->samplers[i]);
        if (r) { fail(f, "vkCreateSampler", r); return false; }
    }
    if (make_mapped(f, &f->upload, UPLOAD, VK_BUFFER_USAGE_TRANSFER_SRC_BIT) != FFX_OK) return false;
    f->nslots = in_flight + 1 > SLOTS ? (uint32_t)SLOTS : in_flight + 1;
    for (uint32_t i = 0; i < f->nslots; i++) {
        if (make_mapped(f, &f->slots[i].constants, CONSTANTS, VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT) != FFX_OK) return false;
        VkDescriptorPoolSize ps[4] = { { VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, SETS * 10 }, { VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, SETS * 10 }, { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, SETS * 2 }, { VK_DESCRIPTOR_TYPE_SAMPLER, SETS * 2 } };
        VkDescriptorPoolCreateInfo pi = { VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, NULL, 0, SETS, 4, ps };
        VkResult r = f->CreateDescriptorPool(f->device, &pi, NULL, &f->slots[i].pool);
        if (r) { fail(f, "vkCreateDescriptorPool", r); return false; }
    }
    FfxFsr3UpscalerContextDescription d = {};
    d.flags = FFX_FSR3UPSCALER_ENABLE_DEPTH_INVERTED;
    d.maxRenderSize = { f->world.width, f->world.height };
    d.maxUpscaleSize = { f->out.width, f->out.height };
    FfxInterface *b = &d.backendInterface;
    b->fpGetSDKVersion = b_version; b->fpGetEffectGpuMemoryUsage = b_usage; b->fpCreateBackendContext = b_context;
    b->fpGetDeviceCapabilities = b_caps; b->fpDestroyBackendContext = b_context_end; b->fpCreateResource = b_create;
    b->fpRegisterResource = b_register; b->fpUnregisterResources = b_unregister; b->fpGetResourceDescription = b_describe;
    b->fpDestroyResource = b_destroy; b->fpStageConstantBufferDataFunc = b_constants; b->fpCreatePipeline = b_pipeline;
    b->fpDestroyPipeline = b_pipeline_end; b->fpScheduleGpuJob = b_job; b->fpExecuteGpuJobs = b_execute;
    b->scratchBuffer = f; b->scratchBufferSize = sizeof *f; b->device = (FfxDevice)f->device;
    f->fresh = f->made = true;
    FfxErrorCode e = ffxFsr3UpscalerContextCreate(&f->context, &d);
    if (e != FFX_OK) { fail(f, "ffxFsr3UpscalerContextCreate", e); return false; }
    FfxFsr3UpscalerSharedResourceDescriptions s;
    e = ffxFsr3UpscalerGetSharedResourceDescriptions(&f->context, &s);
    if (e != FFX_OK) { fail(f, "ffxFsr3UpscalerGetSharedResourceDescriptions", e); return false; }
    const FfxCreateResourceDescription *three[3] = { &s.dilatedDepth, &s.dilatedMotionVectors, &s.reconstructedPrevNearestDepth };
    for (int i = 0; i < 3; i++) {
        FfxResourceInternal n;
        if (b_create(b, three[i], 0, &n) != FFX_OK) return false;
        f->shared[i] = n.internalIndex;
    }
    return true;
}
fsr3 *fsr3_create(PFN_vkGetInstanceProcAddr gipa, VkInstance instance, VkPhysicalDevice gpu, PFN_vkGetDeviceProcAddr gdpa, VkDevice device,
                  fsr3_size world, fsr3_size out, uint32_t in_flight, void (*message)(const char *)) {
    fsr3 *f = (fsr3 *)calloc(1, sizeof *f);
    if (!f) return NULL;
    f->device = device; f->message = message; f->world = world; f->out = out;
    bool ok = true;
#define X(n) ok = (f->n = (PFN_vk##n)gipa(instance, "vk" #n)) && ok;
    INSTANCE_FUNCTIONS(X)
#undef X
#define X(n) ok = (f->n = (PFN_vk##n)gdpa(device, "vk" #n)) && ok;
    DEVICE_FUNCTIONS(X)
#undef X
    if (!ok) { if (message) message("a Vulkan function is missing"); free(f); return NULL; }
    f->GetPhysicalDeviceMemoryProperties(gpu, &f->memory);
    VkPhysicalDeviceProperties p;
    f->GetPhysicalDeviceProperties(gpu, &p);
    f->align = p.limits.minUniformBufferOffsetAlignment > 16 ? (uint32_t)p.limits.minUniformBufferOffsetAlignment : 16;
    if (setup(f, in_flight)) return f;
    fsr3_destroy(f);
    return NULL;
}
static FfxResource guest(const fsr3_image *i, fsr3_size s, FfxResourceStates state) {
    FfxResource r = {};
    r.resource = (void *)i; r.state = state;
    r.description.type = FFX_RESOURCE_TYPE_TEXTURE2D;
    r.description.width = s.width; r.description.height = s.height; r.description.depth = r.description.mipCount = 1;
    return r;
}
bool fsr3_record(fsr3 *f, VkCommandBuffer cb, const fsr3_frame *in) {
    if (f->failed) return false;
    slot *s = &f->slots[f->now];
    f->ResetDescriptorPool(f->device, s->pool, 0);
    s->used = 0;
    fsr3_image out = { in->output, VK_IMAGE_LAYOUT_GENERAL };
    FfxFsr3UpscalerDispatchDescription d = {};
    d.commandList = (FfxCommandList)cb;
    d.color = guest(&in->color, f->world, FFX_RESOURCE_STATE_COMPUTE_READ);
    d.depth = guest(&in->depth, f->world, FFX_RESOURCE_STATE_COMPUTE_READ);
    d.motionVectors = guest(&in->motion, f->world, FFX_RESOURCE_STATE_COMPUTE_READ);
    d.output = guest(&out, f->out, FFX_RESOURCE_STATE_UNORDERED_ACCESS);
    FfxResource *three[3] = { &d.dilatedDepth, &d.dilatedMotionVectors, &d.reconstructedPrevNearestDepth };
    for (int i = 0; i < 3; i++) { three[i]->resource = &f->r[f->shared[i]]; three[i]->description = f->r[f->shared[i]].d; three[i]->state = FFX_RESOURCE_STATE_UNORDERED_ACCESS; }
    d.jitterOffset = { in->jitter_x, in->jitter_y };
    d.motionVectorScale = { in->motion_x, in->motion_y };
    d.renderSize = { f->world.width, f->world.height };
    d.upscaleSize = { f->out.width, f->out.height };
    d.enableSharpening = in->sharpness >= 0; d.sharpness = in->sharpness > 0 ? in->sharpness : 0;
    d.frameTimeDelta = in->frame_ms; d.preExposure = 1; d.reset = in->reset;
    d.cameraNear = in->far_plane; d.cameraFar = in->near_plane;  // AMD's order for depth with near = 1
    d.cameraFovAngleVertical = in->fov_y; d.viewSpaceToMetersFactor = 1;
    FfxErrorCode e = ffxFsr3UpscalerContextDispatch(&f->context, &d);
    if (e != FFX_OK) fail(f, "ffxFsr3UpscalerContextDispatch", e);
    f->now = (f->now + 1) % f->nslots;
    return !f->failed;
}
void fsr3_destroy(fsr3 *f) {
    if (!f) return;
    if (f->made) ffxFsr3UpscalerContextDestroy(&f->context);
    FfxInterface b = {};
    b.scratchBuffer = f;
    for (int i = 1; i < FIRST_GUEST; i++) b_destroy(&b, { i }, 0);
    for (slot &s : f->slots) {
        if (s.pool) f->DestroyDescriptorPool(f->device, s.pool, NULL);
        if (s.constants.buffer) f->DestroyBuffer(f->device, s.constants.buffer, NULL);
        if (s.constants.memory) f->FreeMemory(f->device, s.constants.memory, NULL);
    }
    if (f->upload.buffer) f->DestroyBuffer(f->device, f->upload.buffer, NULL);
    if (f->upload.memory) f->FreeMemory(f->device, f->upload.memory, NULL);
    for (VkSampler s : f->samplers) if (s) f->DestroySampler(f->device, s, NULL);
    free(f);
}
