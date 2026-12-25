// --dump-frame SEC: finds what a temporal upscaler needs (colour, depth, motion vectors, constants) where the engine's own temporal
// scaler gets it, and saves three frames in a row to <data root>/frames for tools/check_vectors.py. See docs/fsr3.md.
// Only for looking: the picture does not change. Without the option the game gets the driver's functions.
#include "common.h"
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>

double g_frame_dump_at[4];
int g_frame_dump_n;

enum { FRAMES = 3, SLOTS = 5, ATTACHMENTS = 9, NOTHING = -1 };
enum { COLOUR, LINEAR_DEPTH, VELOCITY, DEPTH, OUTPUT, PICTURES };
static const char *const g_names[PICTURES] = { "colour", "linear_depth", "velocity", "depth", "output" };

// ---- what the game made: handle -> description. Handles come back after being destroyed; the new description replaces the old one. ----
typedef struct { uint64_t key; void *value; } entry;
typedef struct { entry *e; uint32_t cap, n; } table;
typedef struct { VkFormat format; uint32_t w, h, mips, layers; VkImageUsageFlags usage; } image_info;
typedef struct { VkImage image; VkFormat format; uint32_t mip, layer; } view_info;
typedef struct { uint32_t n; VkFormat format[ATTACHMENTS]; VkImageLayout last[ATTACHMENTS]; VkAttachmentStoreOp store[ATTACHMENTS]; } pass_info;
typedef struct { uint32_t n; VkImageView view[ATTACHMENTS]; } target_info;
typedef struct { VkDescriptorType type; VkImageView view; VkImageLayout layout; VkBuffer buffer; VkDeviceSize offset; } slot_info;
typedef struct { slot_info s[SLOTS]; uint64_t dynamic; } set_info;
static table g_images, g_views, g_passes, g_targets, g_sets, g_modules, g_pipes;
static SRWLOCK g_lock = SRWLOCK_INIT;

static entry *find(table *t, uint64_t key) {  // the entry of key, or the free one where it would go
    uint32_t i = (uint32_t)((key * 0x9E3779B97F4A7C15ull) >> 32) & (t->cap - 1);
    while (t->e[i].key && t->e[i].key != key) i = (i + 1) & (t->cap - 1);
    return &t->e[i];
}
static void *put(table *t, uint64_t key, size_t size) {  // under g_lock; the value is kept if there is one
    if (t->n * 2 >= t->cap) {
        table b = { calloc(t->cap ? t->cap * 2 : 1024, sizeof(entry)), t->cap ? t->cap * 2 : 1024, t->n };
        for (uint32_t i = 0; i < t->cap; i++) if (t->e[i].key) *find(&b, t->e[i].key) = t->e[i];
        free(t->e);
        *t = b;
    }
    entry *e = find(t, key);
    if (!e->key) { e->key = key; e->value = calloc(1, size); t->n++; }
    return e->value;
}
static bool get(table *t, uint64_t key, void *out, size_t size) {
    AcquireSRWLockShared(&g_lock);
    entry *e = t->cap && key ? find(t, key) : NULL;
    bool ok = e && e->key;
    if (ok) memcpy(out, e->value, size);
    ReleaseSRWLockShared(&g_lock);
    return ok;
}
#define SET(t, handle, info) do { AcquireSRWLockExclusive(&g_lock); memcpy(put(&t, (uint64_t)(handle), sizeof(info)), &(info), sizeof(info)); ReleaseSRWLockExclusive(&g_lock); } while (0)

// ---- the next function: the loader's own hook (System V) or the driver's ----
#define FUNCTIONS(X) X(CreateImage) X(CreateBuffer) X(CreateImageView) X(CreateShaderModule) X(CreateGraphicsPipelines) X(CreateRenderPass) \
    X(CreateRenderPass2KHR) X(CreateFramebuffer) X(UpdateDescriptorSets) X(CmdBindPipeline) X(CmdBindDescriptorSets) X(CmdBeginRenderPass) \
    X(CmdDraw) X(CmdDrawIndexed) X(CmdEndRenderPass)
#define X(n) static struct { void *fn; bool sysv; } next_##n;
FUNCTIONS(X)
#undef X
#define NEXT(n, ...) (next_##n.sysv ? ((__typeof__(h_##n) *)next_##n.fn)(__VA_ARGS__) : ((PFN_vk##n)next_##n.fn)(__VA_ARGS__))

// ---- our own calls ----
#define OWN(X) X(CreateBuffer) X(GetBufferMemoryRequirements) X(AllocateMemory) X(BindBufferMemory) X(MapMemory) X(DestroyBuffer) X(FreeMemory) \
    X(CmdPipelineBarrier) X(CmdCopyImageToBuffer) X(CmdCopyBuffer)
#define X(n) static PFN_vk##n own_##n;
OWN(X)
#undef X
static VkDevice g_dev;
static VkPhysicalDeviceMemoryProperties g_mem;

void frame_dump_device(VkPhysicalDevice pd, VkDevice dev, VkInstance inst, PFN_vkGetInstanceProcAddr gipa, PFN_vkGetDeviceProcAddr gdpa) {
    if (!g_frame_dump_n) return;
    ((PFN_vkGetPhysicalDeviceMemoryProperties)gipa(inst, "vkGetPhysicalDeviceMemoryProperties"))(pd, &g_mem);
#define X(n) own_##n = (PFN_vk##n)gdpa(dev, "vk" #n);
    OWN(X)
#undef X
    g_dev = dev;
}

// ---- the three frames ----
typedef struct { bool there; uint32_t w, h; VkFormat format; VkImageUsageFlags usage; VkImageLayout layout; VkDeviceSize at, size; uint64_t image; } picture;
static struct { picture p[PICTURES]; bool constants; } g_frame[FRAMES];
enum { IDLE, ARMED, RUNNING, FULL };
static volatile LONG g_state = IDLE;
static int g_k, g_wait, g_round;
static struct { VkBuffer buffer; VkDeviceMemory memory; uint8_t *map; VkDeviceSize used; } g_out;
enum { OUT_SIZE = 160 << 20, CONSTANTS = 164 };

static int bytes_of(VkFormat f, bool *depth) {
    *depth = false;
    switch (f) {
    case VK_FORMAT_B10G11R11_UFLOAT_PACK32: case VK_FORMAT_R16G16_SFLOAT: case VK_FORMAT_R32_SFLOAT: case VK_FORMAT_R8G8B8A8_UNORM: return 4;
    case VK_FORMAT_R16G16B16A16_SFLOAT: return 8;
    case VK_FORMAT_R16_SFLOAT: return 2;
    case VK_FORMAT_D32_SFLOAT: case VK_FORMAT_D32_SFLOAT_S8_UINT: *depth = true; return 4;
    default: return 0;
    }
}
static bool make_out(void) {
    if (g_out.map) return true;
    VkBufferCreateInfo ci = { VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = OUT_SIZE, .usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT };
    if (!g_dev || own_CreateBuffer(g_dev, &ci, NULL, &g_out.buffer) != VK_SUCCESS) return false;
    VkMemoryRequirements r;
    own_GetBufferMemoryRequirements(g_dev, g_out.buffer, &r);
    for (int pass = 0; pass < 2; pass++) {
        VkMemoryPropertyFlags want = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT | (pass ? 0 : VK_MEMORY_PROPERTY_HOST_CACHED_BIT);
        for (uint32_t i = 0; i < g_mem.memoryTypeCount; i++) {
            if (!(r.memoryTypeBits >> i & 1) || (g_mem.memoryTypes[i].propertyFlags & want) != want) continue;
            VkMemoryAllocateInfo ai = { VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, r.size, i };
            if (own_AllocateMemory(g_dev, &ai, NULL, &g_out.memory) != VK_SUCCESS) continue;
            return own_BindBufferMemory(g_dev, g_out.buffer, g_out.memory, 0) == VK_SUCCESS && own_MapMemory(g_dev, g_out.memory, 0, VK_WHOLE_SIZE, 0, (void **)&g_out.map) == VK_SUCCESS;
        }
    }
    return false;
}
static void copy_picture(VkCommandBuffer cb, int which, VkImageView view, VkImageLayout layout) {
    picture *p = &g_frame[g_k].p[which];
    view_info v; image_info im; bool depth;
    if (!get(&g_views, (uint64_t)view, &v, sizeof v) || !get(&g_images, (uint64_t)v.image, &im, sizeof im)) { LOGW("frame dump: %s: an unknown image", g_names[which]); return; }
    int bytes = bytes_of(im.format, &depth);
    uint32_t w = im.w >> v.mip ? im.w >> v.mip : 1, h = im.h >> v.mip ? im.h >> v.mip : 1;
    VkDeviceSize size = (VkDeviceSize)w * h * bytes, at = (g_out.used + 255) & ~255ull;
    if (!bytes || layout == VK_IMAGE_LAYOUT_UNDEFINED || !(im.usage & VK_IMAGE_USAGE_TRANSFER_SRC_BIT) || at + size > OUT_SIZE) {
        LOGW("frame dump: %s: format %d, layout %d, usage 0x%x, %ux%u cannot be copied", g_names[which], im.format, layout, im.usage, w, h);
        return;
    }
    VkImageAspectFlags all = !depth ? VK_IMAGE_ASPECT_COLOR_BIT : im.format == VK_FORMAT_D32_SFLOAT ? VK_IMAGE_ASPECT_DEPTH_BIT : VK_IMAGE_ASPECT_DEPTH_BIT | VK_IMAGE_ASPECT_STENCIL_BIT;
    VkImageMemoryBarrier b = { VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, NULL, VK_ACCESS_MEMORY_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT, layout, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
        VK_QUEUE_FAMILY_IGNORED, VK_QUEUE_FAMILY_IGNORED, v.image, { all, v.mip, 1, v.layer, 1 } };
    own_CmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &b);
    VkBufferImageCopy c = { .bufferOffset = at, .imageSubresource = { depth ? VK_IMAGE_ASPECT_DEPTH_BIT : VK_IMAGE_ASPECT_COLOR_BIT, v.mip, v.layer, 1 }, .imageExtent = { w, h, 1 } };
    own_CmdCopyImageToBuffer(cb, v.image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, g_out.buffer, 1, &c);
    b.srcAccessMask = 0; b.dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT;
    b.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL; b.newLayout = layout;
    own_CmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 0, NULL, 0, NULL, 1, &b);
    *p = (picture){ true, w, h, im.format, im.usage, layout, at, size, (uint64_t)v.image };
    g_out.used = at + size;
}
static VkDeviceSize constants_at(int k) { return (VkDeviceSize)k * 256; }  // the first bytes of the buffer

// ---- recording. The engine records a command buffer on one thread. ----
static _Thread_local struct {
    VkCommandBuffer cb; bool scaler; set_info set; bool have_set; VkDeviceSize dynamic;  // set 1, as the scaler's shader wants it
    pass_info pass; target_info target; bool in_pass, drawn;
} t;

static void end_of_pass(VkCommandBuffer cb) {
    if (g_state != ARMED && g_state != RUNNING) return;
    int velocity = NOTHING, depth = NOTHING;
    for (uint32_t i = 0; i < t.pass.n && i < t.target.n; i++) {
        bool d;
        bytes_of(t.pass.format[i], &d);
        if (d) depth = (int)i; else if (t.pass.format[i] == VK_FORMAT_R16G16_SFLOAT && i == 0) velocity = (int)i;
    }
    if (velocity >= 0 && depth >= 0) {
        if (!make_out()) { LOGW("frame dump: no memory for the copies"); g_state = IDLE; return; }
        if (g_state == ARMED) { memset(g_frame, 0, sizeof g_frame); g_out.used = 256 * FRAMES; g_k = 0; g_state = RUNNING; }
        if (t.pass.store[velocity] != VK_ATTACHMENT_STORE_OP_STORE || t.pass.store[depth] != VK_ATTACHMENT_STORE_OP_STORE)
            LOGW("frame dump: the pass of the vectors does not keep them (%d) or the depth (%d)", t.pass.store[velocity], t.pass.store[depth]);
        copy_picture(cb, VELOCITY, t.target.view[velocity], t.pass.last[velocity]);
        copy_picture(cb, DEPTH, t.target.view[depth], t.pass.last[depth]);
    }
    if (!t.drawn || g_state != RUNNING) return;
    copy_picture(cb, COLOUR, t.set.s[1].view, t.set.s[1].layout);
    copy_picture(cb, LINEAR_DEPTH, t.set.s[4].view, t.set.s[4].layout);
    if (t.target.n) copy_picture(cb, OUTPUT, t.target.view[0], t.pass.last[0]);
    const slot_info *c = &t.set.s[0];
    if (c->buffer) {
        VkMemoryBarrier m = { VK_STRUCTURE_TYPE_MEMORY_BARRIER, NULL, VK_ACCESS_MEMORY_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT };
        own_CmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 1, &m, 0, NULL, 0, NULL);
        VkBufferCopy r = { c->offset + (c->type == VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC ? t.dynamic : 0), constants_at(g_k), CONSTANTS };
        own_CmdCopyBuffer(cb, c->buffer, g_out.buffer, 1, &r);
        g_frame[g_k].constants = true;
    } else LOGW("frame dump: the scaler's constants were not found");
    if (++g_k == FRAMES) { g_wait = 12; g_state = FULL; }  // the GPU has finished with them 12 frames later
}

static SYSV VkResult h_CreateImage(VkDevice d, const VkImageCreateInfo *ci, const VkAllocationCallbacks *a, VkImage *out) {
    VkImageCreateInfo c = *ci;
    if (ci->usage & (VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT))
        c.usage = (c.usage | VK_IMAGE_USAGE_TRANSFER_SRC_BIT) & ~(VkImageUsageFlags)VK_IMAGE_USAGE_TRANSIENT_ATTACHMENT_BIT;
    VkResult r = NEXT(CreateImage, d, &c, a, out);
    if (r == VK_SUCCESS) { image_info i = { ci->format, ci->extent.width, ci->extent.height, ci->mipLevels, ci->arrayLayers, c.usage }; SET(g_images, *out, i); }
    return r;
}
static SYSV VkResult h_CreateBuffer(VkDevice d, const VkBufferCreateInfo *ci, const VkAllocationCallbacks *a, VkBuffer *out) {
    VkBufferCreateInfo c = *ci;
    if (c.usage & VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT) c.usage |= VK_BUFFER_USAGE_TRANSFER_SRC_BIT;
    return NEXT(CreateBuffer, d, &c, a, out);
}
static SYSV VkResult h_CreateImageView(VkDevice d, const VkImageViewCreateInfo *ci, const VkAllocationCallbacks *a, VkImageView *out) {
    VkResult r = NEXT(CreateImageView, d, ci, a, out);
    if (r == VK_SUCCESS) { view_info v = { ci->image, ci->format, ci->subresourceRange.baseMipLevel, ci->subresourceRange.baseArrayLayer }; SET(g_views, *out, v); }
    return r;
}
static bool contains(const uint8_t *p, size_t n, const char *s) {
    size_t k = strlen(s);
    for (const uint8_t *end = p + n; (size_t)(end - p) >= k && (p = memchr(p, s[0], (size_t)(end - p) - k + 1)); p++)
        if (!memcmp(p, s, k)) return true;
    return false;
}
// The scaler's shader keeps the names of its constants. Its interface is in docs/fsr3.md.
static SYSV VkResult h_CreateShaderModule(VkDevice d, const VkShaderModuleCreateInfo *ci, const VkAllocationCallbacks *a, VkShaderModule *out) {
    VkResult r = NEXT(CreateShaderModule, d, ci, a, out);
    if (r != VK_SUCCESS) return r;
    const uint8_t *p = (const uint8_t *)ci->pCode;
    bool yes = contains(p, ci->codeSize, "cTemporalBlendParameter") && contains(p, ci->codeSize, "lastViewProjTex") && contains(p, ci->codeSize, "sDepthBufferSampler");
    if (yes) LOGI("frame dump: the shader of the temporal scaler was made");
    SET(g_modules, *out, yes);
    return r;
}
static SYSV VkResult h_CreateGraphicsPipelines(VkDevice d, VkPipelineCache c, uint32_t n, const VkGraphicsPipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *out) {
    VkResult r = NEXT(CreateGraphicsPipelines, d, c, n, ci, a, out);
    for (uint32_t i = 0; r == VK_SUCCESS && i < n; i++) {
        bool yes = false, m;
        for (uint32_t s = 0; s < ci[i].stageCount; s++) yes |= get(&g_modules, (uint64_t)ci[i].pStages[s].module, &m, sizeof m) && m;
        SET(g_pipes, out[i], yes);
    }
    return r;
}
#define PASS(ci) pass_info p = { 0 }; \
    for (uint32_t i = 0; i < (ci)->attachmentCount && i < ATTACHMENTS; i++, p.n++) { p.format[i] = (ci)->pAttachments[i].format; p.last[i] = (ci)->pAttachments[i].finalLayout; p.store[i] = (ci)->pAttachments[i].storeOp; } \
    SET(g_passes, *out, p)
static SYSV VkResult h_CreateRenderPass(VkDevice d, const VkRenderPassCreateInfo *ci, const VkAllocationCallbacks *a, VkRenderPass *out) {
    VkResult r = NEXT(CreateRenderPass, d, ci, a, out);
    if (r == VK_SUCCESS) { PASS(ci); }
    return r;
}
static SYSV VkResult h_CreateRenderPass2KHR(VkDevice d, const VkRenderPassCreateInfo2 *ci, const VkAllocationCallbacks *a, VkRenderPass *out) {
    VkResult r = NEXT(CreateRenderPass2KHR, d, ci, a, out);
    if (r == VK_SUCCESS) { PASS(ci); }
    return r;
}
static SYSV VkResult h_CreateFramebuffer(VkDevice d, const VkFramebufferCreateInfo *ci, const VkAllocationCallbacks *a, VkFramebuffer *out) {
    VkResult r = NEXT(CreateFramebuffer, d, ci, a, out);
    if (r != VK_SUCCESS) return r;
    target_info f = { 0 };
    if (!(ci->flags & VK_FRAMEBUFFER_CREATE_IMAGELESS_BIT)) for (; f.n < ci->attachmentCount && f.n < ATTACHMENTS; f.n++) f.view[f.n] = ci->pAttachments[f.n];
    SET(g_targets, *out, f);
    return r;
}
static bool is_dynamic(VkDescriptorType y) { return y == VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC || y == VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC; }
static SYSV void h_UpdateDescriptorSets(VkDevice d, uint32_t n, const VkWriteDescriptorSet *w, uint32_t nc, const VkCopyDescriptorSet *c) {
    AcquireSRWLockExclusive(&g_lock);
    for (uint32_t i = 0; i < n; i++) {
        if (w[i].dstArrayElement) continue;
        for (uint32_t k = 0; k < w[i].descriptorCount; k++) {  // more than one: an array, or the next bindings; only the first is ours
            uint32_t b = w[i].dstBinding + k;
            if (k && b >= SLOTS) break;
            if (b >= 64) break;
            set_info *s = put(&g_sets, (uint64_t)w[i].dstSet, sizeof *s);
            s->dynamic = (s->dynamic & ~(1ull << b)) | (uint64_t)is_dynamic(w[i].descriptorType) << b;
            if (b >= SLOTS) break;
            slot_info *o = &s->s[b];
            memset(o, 0, sizeof *o);
            o->type = w[i].descriptorType;
            if (o->type <= VK_DESCRIPTOR_TYPE_STORAGE_IMAGE || o->type == VK_DESCRIPTOR_TYPE_INPUT_ATTACHMENT) { o->view = w[i].pImageInfo[k].imageView; o->layout = w[i].pImageInfo[k].imageLayout; }
            else if (o->type >= VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER && o->type <= VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC) { o->buffer = w[i].pBufferInfo[k].buffer; o->offset = w[i].pBufferInfo[k].offset; }
        }
    }
    for (uint32_t i = 0; i < nc; i++) {
        set_info from = *(set_info *)put(&g_sets, (uint64_t)c[i].srcSet, sizeof from), *to = put(&g_sets, (uint64_t)c[i].dstSet, sizeof *to);
        for (uint32_t k = 0; k < c[i].descriptorCount; k++) {
            uint32_t s = c[i].srcBinding + k, b = c[i].dstBinding + k;
            if (s >= 64 || b >= 64) break;
            to->dynamic = (to->dynamic & ~(1ull << b)) | (from.dynamic >> s & 1) << b;
            if (s < SLOTS && b < SLOTS) to->s[b] = from.s[s];
        }
    }
    ReleaseSRWLockExclusive(&g_lock);
    NEXT(UpdateDescriptorSets, d, n, w, nc, c);
}
static void same_buffer(VkCommandBuffer cb) { if (t.cb != cb) { memset(&t, 0, sizeof t); t.cb = cb; } }
static SYSV void h_CmdBindPipeline(VkCommandBuffer cb, VkPipelineBindPoint p, VkPipeline pipe) {
    if (g_state && p == VK_PIPELINE_BIND_POINT_GRAPHICS) { same_buffer(cb); if (!get(&g_pipes, (uint64_t)pipe, &t.scaler, sizeof t.scaler)) t.scaler = false; }
    NEXT(CmdBindPipeline, cb, p, pipe);
}
static SYSV void h_CmdBindDescriptorSets(VkCommandBuffer cb, VkPipelineBindPoint p, VkPipelineLayout l, uint32_t first, uint32_t n, const VkDescriptorSet *sets, uint32_t nd, const uint32_t *dyn) {
    if (g_state && p == VK_PIPELINE_BIND_POINT_GRAPHICS && first <= 1 && first + n > 1) {
        same_buffer(cb);
        uint32_t skip = 0;
        set_info s;
        if (first == 0 && get(&g_sets, (uint64_t)sets[0], &s, sizeof s)) skip = (uint32_t)__builtin_popcountll(s.dynamic);
        t.have_set = get(&g_sets, (uint64_t)sets[1 - first], &t.set, sizeof t.set);
        t.dynamic = skip < nd ? dyn[skip] : 0;
    }
    NEXT(CmdBindDescriptorSets, cb, p, l, first, n, sets, nd, dyn);
}
static SYSV void h_CmdBeginRenderPass(VkCommandBuffer cb, const VkRenderPassBeginInfo *bi, VkSubpassContents c) {
    if (g_state) {
        same_buffer(cb);
        t.drawn = false;
        t.in_pass = get(&g_passes, (uint64_t)bi->renderPass, &t.pass, sizeof t.pass) && get(&g_targets, (uint64_t)bi->framebuffer, &t.target, sizeof t.target);
    }
    NEXT(CmdBeginRenderPass, cb, bi, c);
}
static void drawn(VkCommandBuffer cb) { if (g_state && t.cb == cb && t.scaler && t.have_set) t.drawn = true; }
static SYSV void h_CmdDraw(VkCommandBuffer cb, uint32_t v, uint32_t i, uint32_t fv, uint32_t fi) { drawn(cb); NEXT(CmdDraw, cb, v, i, fv, fi); }
static SYSV void h_CmdDrawIndexed(VkCommandBuffer cb, uint32_t n, uint32_t i, uint32_t f, int32_t o, uint32_t fi) { drawn(cb); NEXT(CmdDrawIndexed, cb, n, i, f, o, fi); }
static SYSV void h_CmdEndRenderPass(VkCommandBuffer cb) {
    NEXT(CmdEndRenderPass, cb);
    if (g_state && t.cb == cb && t.in_pass) end_of_pass(cb);
    t.in_pass = false;
}

// The function that the game gets instead of fn, or fn itself. sysv: fn is one of the loader's own.
void *frame_dump_hook(const char *name, void *fn, bool sysv) {
    if (!g_frame_dump_n || !fn) return fn;
#define X(n) if (!strcmp(name, "vk" #n)) { next_##n.fn = fn; next_##n.sysv = sysv; return (void *)h_##n; }
    FUNCTIONS(X)
#undef X
    if (!strcmp(name, "vkCreateRenderPass2")) { next_CreateRenderPass2KHR.fn = fn; next_CreateRenderPass2KHR.sysv = sysv; return (void *)h_CreateRenderPass2KHR; }
    return fn;
}

static void save(void) {
    char dir[1100], path[1200];
    snprintf(dir, sizeof dir, "%s\\frames", g_opt.data_root);
    CreateDirectoryA(dir, NULL);
    snprintf(path, sizeof path, "%s\\%d.json", dir, g_round);
    FILE *j = fopen(path, "wb");
    if (!j) { LOGW("frame dump: cannot write %s", path); return; }
    fprintf(j, "{\"frames\": [");
    for (int k = 0; k < FRAMES; k++) {
        const float *c = (const float *)(g_out.map + constants_at(k));
        fprintf(j, "%s\n {\"constants\": [", k ? "," : "");
        for (int i = 0; g_frame[k].constants && i < CONSTANTS / 4; i++) fprintf(j, "%s%.9g", i ? ", " : "", c[i] == c[i] && c[i] - c[i] == 0 ? c[i] : 0);
        fprintf(j, "]");
        for (int i = 0; i < PICTURES; i++) {
            const picture *p = &g_frame[k].p[i];
            if (!p->there) { LOGW("frame dump: frame %d has no %s", k, g_names[i]); continue; }
            fprintf(j, ", \"%s\": {\"file\": \"%d_%d_%s.raw\", \"width\": %u, \"height\": %u, \"format\": %d}", g_names[i], g_round, k, g_names[i], p->w, p->h, p->format);
            snprintf(path, sizeof path, "%s\\%d_%d_%s.raw", dir, g_round, k, g_names[i]);
            FILE *f = fopen(path, "wb");
            if (f) { fwrite(g_out.map + p->at, 1, p->size, f); fclose(f); }
            LOGI("frame dump: frame %d, %s: %ux%u, format %d, usage 0x%x, layout %d, image %llx", k, g_names[i], p->w, p->h, p->format, p->usage, p->layout, (unsigned long long)p->image);
        }
        fprintf(j, "}");
    }
    fprintf(j, "\n]}\n");
    fclose(j);
    LOGI("frame dump: %d frames saved in %s", FRAMES, dir);
}
// The thread that presents, after every frame.
void frame_dump_present(void) {
    static ULONGLONG t0, armed;
    if (!g_frame_dump_n) return;
    ULONGLONG now = GetTickCount64();
    if (!t0) t0 = now;
    if (g_state == FULL && --g_wait <= 0) {
        save();
        own_DestroyBuffer(g_dev, g_out.buffer, NULL);
        own_FreeMemory(g_dev, g_out.memory, NULL);
        memset(&g_out, 0, sizeof g_out);
        g_round++;
        g_state = IDLE;
    }
    if ((g_state == ARMED || g_state == RUNNING) && now - armed > 5000) {
        LOGW("frame dump: after 5 s there %s (%d frames)", g_state == ARMED ? "is no pass with vectors and depth" : "are vectors, but no draw of the temporal scaler", g_k);
        g_state = IDLE;
    }
    if (g_state == IDLE) for (int i = 0; i < g_frame_dump_n; i++)
        if (g_frame_dump_at[i] >= 0 && (double)(now - t0) / 1000 >= g_frame_dump_at[i]) { g_frame_dump_at[i] = -1; armed = now; g_state = ARMED; break; }
}
