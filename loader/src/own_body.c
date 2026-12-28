// A body of the player's own over that of a character (Osiris over Tan-2's, docs/osiris.md). It comes from the player's own file,
// osiris/body.osm in the data root; it is never in the repository, and without it nothing here runs. The game's body stays with everybody
// else: it changes only while the emulator says that the player is h113 (/player-role), and only for the body that the camera follows.
// Which draws are the body, its constants, the bones of each draw and how to put the game's state back: after the CN Character Lab by
// criersjs7030-ux (github.com/criersjs7030-ux/Lightkeeper-CN-Character-Lab, AGPL-3.0), profiles/h113/lightkeeper. Seen the same in our client.
#include "own_body.h"
#include "own_body_spv.h"
#include <windows.h>
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void window_size(int *w, int *h);

enum { MAGIC = 0x314D534F, VERSION = 2, BONES = 68, SIDE = 1024, MOST = 1 << 20, LEVELS = 11, WHOLE = 1398101 };  // WHOLE: the texels of a picture with its smaller ones
enum { ACTORS = 128, ACTOR = 4096, CONSTANTS = 6340, SHADOW_CONSTANTS = 6256, LIGHT = 212 * 4, LIGHT_CONSTANTS = 288, CLOCK = 254 * 4, OVER = 4096, HELMET = 32768, SWORD = 65536 };  // the last three of a vertex' picture: light over the rest; what the player can take off; his sword
enum { SKIN = 0x3e207b6e, SKIN_NEAR = 0xa0257461, SKIN_COLOUR = 0x76e5588e, FIRE = 0x36644d17, FIRE_COLOUR = 0x09bb9647, SHADE = 0x57328f53, SHADE_COLOUR = 0xf2be3069, OUTLINE_COLOUR = 0xf8c24a6f };
enum { BLADE = 0x241f254f, BLADE_COLOUR = 0x0b1ed367, BLADE_INDICES = 24264, BLADE_CONSTANTS = 6320 };  // Tan-2's sword, as she holds it
typedef struct { uint32_t magic, version, vertices, indices, bones, stride, pictures, side; } header;
typedef struct { float at[3], normal[3], uv[2]; uint8_t bone[4], weight[4]; uint32_t picture; } vertex;
typedef struct { VkBuffer b; VkDeviceMemory m; uint8_t *at; } buffer;

// The bones of the body from afar (27153 indices) and of the shadow (3342), by the number that they have in the body from nearby
static const uint8_t g_far[BONES] = { 39, 8, 15, 50, 30, 21, 24, 6, 25, 52, 2, 49, 41, 48, 19, 62, 9, 65, 42, 26, 13, 59, 57, 27, 43, 1, 29, 3, 55, 16, 44, 7, 11, 63,
    28, 12, 60, 38, 56, 46, 47, 61, 58, 53, 37, 54, 18, 10, 22, 20, 51, 17, 31, 32, 23, 33, 45, 40, 5, 35, 36, 64, 4, 0, 67, 14, 34, 66 };
static const uint8_t g_shade[BONES] = { 72, 63, 36, 5, 50, 57, 78, 28, 9, 28, 68, 31, 30, 43, 14, 82, 48, 70, 81, 2, 53, 55, 8, 71, 79, 84, 51, 91, 90, 6, 75, 37, 16, 86,
    4, 64, 1, 69, 59, 47, 79, 85, 61, 62, 83, 22, 60, 89, 34, 12, 26, 62, 0, 11, 54, 80, 88, 17, 58, 15, 23, 10, 5, 25, 73, 19, 13, 65 };
// First person: the hands (17229) have these bones from the fifth on; the sleeves (12024) have the upper arms and the twist of the wrists
static const uint8_t g_hand[34] = { 52, 27, 16, 0, 10, 24, 3, 26, 40, 62, 58, 14, 46, 36, 17, 18, 64, 21, 25, 55, 2, 23, 7, 51, 47, 9, 43, 1, 19, 50, 31, 15, 34, 54 };
static const uint8_t g_sleeve[4][2] = { { 49, 4 }, { 22, 1 }, { 61, 3 }, { 57, 9 } };

// The film of the most valuable player and the results screen have the body of the menus, in more pieces with bones of their own. Which piece
// (g_stage_piece) and which of its bones ours is; found like the joints of the skeleton (docs/osiris.md)
static const uint32_t g_stage_piece[3] = { 15762, 16899, 17814 };
static const uint8_t g_stage[BONES][2] = { {0, 30}, {0, 17}, {0, 10}, {0, 33}, {0, 0}, {1, 15}, {1, 12}, {0, 12}, {1, 0}, {0, 15}, {0, 31}, {2, 7}, {0, 4}, {1, 21}, {0, 38}, {0, 21}, {0, 29},
    {0, 41}, {0, 42}, {0, 18}, {2, 1}, {0, 7}, {0, 6}, {0, 11}, {0, 32}, {0, 8}, {0, 34}, {0, 28}, {0, 1}, {1, 9}, {1, 7}, {0, 20}, {1, 19}, {2, 5},
    {0, 22}, {2, 12}, {0, 40}, {1, 3}, {2, 11}, {2, 2}, {0, 35}, {2, 6}, {0, 2}, {0, 16}, {1, 1}, {1, 10}, {0, 39}, {0, 14}, {1, 17}, {0, 26}, {0, 19},
    {0, 13}, {0, 27}, {1, 8}, {0, 23}, {0, 9}, {1, 20}, {0, 24}, {0, 37}, {0, 5}, {2, 9}, {0, 44}, {0, 36}, {0, 25}, {0, 43}, {1, 14}, {0, 3}, {1, 23} };

static char g_path[1100], g_preview_path[1100], g_preview_data_path[1100];
static VkDevice g_dev;
static VkPhysicalDeviceMemoryProperties g_memory;
static PFN_vkGetDeviceProcAddr g_gdpa;
static bool g_blends;
static buffer g_mesh, g_actors, g_pictures, g_dawnblade;
// Indices: all, then those of the arms, then the solid ones again from both sides. In each what is only light comes last, and before it, in
// the first and the third, the pieces of the helmet. In the first his sword is after all that
static uint32_t g_vertices, g_indices, g_bare, g_solid, g_over, g_sword, g_arms, g_arms_over;
static VkDeviceSize g_at_indices, g_at_streams[STREAMS], g_at_far, g_at_shade;
static VkShaderModule g_vert, g_frag;
static VkDescriptorSetLayout g_set_layout;
static VkPipelineLayout g_layout;
static VkDescriptorSet g_set;
static volatile LONG g_ready, g_osiris, g_bare_there, g_bare_here, g_preview_osiris, g_staged, g_frame, g_slot;
static volatile LONG g_like_him, g_like_him_now;  // how many bodies as his the last picture of a film had
static SRWLOCK g_preview_pose_lock = SRWLOCK_INIT;
static float g_preview_pose[BONES][12];
static bool g_have_preview_pose, g_idle_crystal;
static float (*g_idle)[BONES][12];
static uint32_t g_idle_frames, g_idle_fps, g_blade_indices;
static VkDeviceSize g_blade_index_offset;
static volatile LONG g_preview_frame;
static ULONGLONG g_preview_started;
static SRWLOCK g_last_lock = SRWLOCK_INIT;  // where his body was drawn last, and in which light
static struct { LONG frame; float at[3], light[LIGHT_CONSTANTS / 4]; } g_last = { .frame = -9 };
static volatile LONG g_sword_frame = -9;
static SRWLOCK g_nearest_lock = SRWLOCK_INIT;
static float g_nearest = 1e9f, g_nearest_now = 1e9f;

#define VKF(n) ((PFN_vk##n)g_gdpa(g_dev, "vk" #n))

static BOOL CALLBACK start(PINIT_ONCE o, void *p, void **c) {
    snprintf(g_path, sizeof g_path, "%s\\osiris\\body.osm", g_opt.data_root);
    snprintf(g_preview_path, sizeof g_preview_path, "%s\\sdcard\\lightkeeper-preview-role", g_opt.data_root);
    snprintf(g_preview_data_path, sizeof g_preview_data_path, "%s\\osiris\\preview.dat", g_opt.data_root);
    *(bool *)p = GetFileAttributesA(g_path) != INVALID_FILE_ATTRIBUTES;
    if (*(bool *)p) DeleteFileA(g_preview_path);
    return TRUE;
}
bool own_body_on(void) {
    static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
    static bool on;
    InitOnceExecuteOnce(&once, start, &on, NULL);
    return on;
}

static bool host_buffer(buffer *o, VkDeviceSize n, VkBufferUsageFlags use) {
    VkBufferCreateInfo ci = { VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = n, .usage = use };
    if (VKF(CreateBuffer)(g_dev, &ci, NULL, &o->b)) return false;
    VkMemoryRequirements r;
    VKF(GetBufferMemoryRequirements)(g_dev, o->b, &r);
    const VkMemoryPropertyFlags host = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    for (int pass = 0; pass < 2; pass++)  // on the GPU itself if it lets us write there
        for (uint32_t i = 0; i < g_memory.memoryTypeCount; i++) {
            VkMemoryPropertyFlags want = pass ? host : host | VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT;
            if (!(r.memoryTypeBits >> i & 1) || (g_memory.memoryTypes[i].propertyFlags & want) != want) continue;
            VkMemoryAllocateInfo a = { VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = r.size, .memoryTypeIndex = i };
            if (VKF(AllocateMemory)(g_dev, &a, NULL, &o->m)) continue;
            return !VKF(BindBufferMemory)(g_dev, o->b, o->m, 0) && !VKF(MapMemory)(g_dev, o->m, 0, VK_WHOLE_SIZE, 0, (void **)&o->at);
        }
    return false;
}

// ---- the file ----
static bool sound(const header *h, const vertex *v, const uint32_t *index) {  // a wrong index would make the GPU read past the end
    for (uint32_t k = 0; k < h->vertices; k++) {
        uint32_t sum = 0;
        for (int j = 0; j < 4; j++) { sum += v[k].weight[j]; if (v[k].bone[j] >= BONES) return false; }
        if (sum != 255 || (v[k].picture & 255) * 2 + 1 >= h->pictures) return false;
    }
    for (uint32_t k = 0; k < h->indices; k++) if (index[k] >= h->vertices) return false;
    return true;
}
static bool of_arm(const vertex *v) {  // most of its weight is below the elbow: the upper arm would be right in front of the eye
    static const uint8_t more[] = { 61, 57 };
    int sum = 0;
    for (int j = 0; j < 4; j++) sum += v->weight[j] * (memchr(g_hand, v->bone[j], sizeof g_hand) || memchr(more, v->bone[j], sizeof more));
    return sum > 127;
}
static void smaller(uint32_t *to) {  // each level from the one before
    for (int side = SIDE; side > 1; side /= 2) {
        const uint8_t *from = (const uint8_t *)to;
        to += side * side;
        uint8_t *o = (uint8_t *)to;
        for (int y = 0; y < side / 2; y++) for (int x = 0; x < side / 2; x++) for (int c = 0; c < 4; c++)
            *o++ = (uint8_t)((from[(2 * y * side + 2 * x) * 4 + c] + from[(2 * y * side + 2 * x + 1) * 4 + c] + from[((2 * y + 1) * side + 2 * x) * 4 + c] + from[((2 * y + 1) * side + 2 * x + 1) * 4 + c] + 2) / 4);
    }
}
static int16_t snorm(float f) { return (int16_t)(fmaxf(-1, fminf(1, f)) * 32767); }
static int part_of(const vertex *v) { return v->picture & SWORD ? 3 : v->picture & OVER ? 2 : v->picture & HELMET ? 1 : 0; }
static uint32_t solid(bool bare) { return bare ? g_bare : g_solid; }
static bool place(const header *h, const vertex *v, const uint32_t *index) {  // the mesh as our shader wants it, and once more as the game's fire and shadow do
    const VkDeviceSize n = h->vertices, i = (VkDeviceSize)h->indices * 4;
    g_vertices = h->vertices; g_indices = h->indices;
    g_at_indices = n * sizeof *v;
    VkDeviceSize at = g_at_indices + i * 4;
    static const uint32_t stride[STREAMS] = { 24, 16, 8 };
    for (int s = 0; s < STREAMS; s++) { g_at_streams[s] = at; at += n * stride[s]; }
    g_at_far = at; g_at_shade = at + n * 8;
    if (!host_buffer(&g_mesh, at + n * 16, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT | VK_BUFFER_USAGE_INDEX_BUFFER_BIT)) return false;
    memcpy(g_mesh.at, v, n * sizeof *v);
    uint32_t *o = (uint32_t *)(g_mesh.at + g_at_indices);
    for (int part = 0, at_ = 0, arm = 0; part < 4; part++) {  // the body, the helmet, the light, the sword
        for (uint32_t k = 0; k < h->indices; k += 3) {
            const vertex *a = &v[index[k]];
            if (part_of(a) != part) continue;
            memcpy(o + at_, index + k, 12); at_ += 3;
            // Without what glows but is solid: so near, it hides the arm
            if (part < 3 && !(a->picture & 256) && of_arm(a) && of_arm(&v[index[k + 1]]) && of_arm(&v[index[k + 2]])) { memcpy(o + h->indices + arm, index + k, 12); arm += 3; }
        }
        if (part == 0) g_bare = at_;
        if (part == 1) { g_solid = at_; g_arms = arm; }
        if (part == 2) { g_over = at_ - g_solid; g_arms_over = arm - g_arms; }
        if (part == 3) g_sword = at_ - g_solid - g_over;
    }
    o += 2 * (size_t)h->indices;
    for (int part = 0; part < 2; part++) for (uint32_t k = 0; k < h->indices; k += 3) if (part_of(&v[index[k]]) == part) { o[0] = o[3] = index[k]; o[1] = o[5] = index[k + 1]; o[2] = o[4] = index[k + 2]; o += 6; }
    for (uint32_t k = 0; k < h->vertices; k++) {
        struct { float at[3]; uint8_t colour[4]; float uv[2]; } a = { { v[k].at[0], v[k].at[1], v[k].at[2] }, { 255, 255, 255, 255 }, { v[k].uv[0], v[k].uv[1] } };
        const float *m = v[k].normal, along = fabsf(m[1]) < .9f ? 1.f : 0.f;
        float t[3] = { along ? m[2] : 0, along ? 0 : -m[2], along ? -m[0] : m[1] }, len = sqrtf(t[0] * t[0] + t[1] * t[1] + t[2] * t[2]);
        if (len < 1e-6f) len = 1;
        const int16_t b[8] = { snorm(m[0]), snorm(m[1]), snorm(m[2]), 32767, snorm(t[0] / len), snorm(t[1] / len), snorm(t[2] / len), 32767 };
        uint8_t c[8], f[8], s[8];
        memcpy(c, v[k].weight, 4); memcpy(f, v[k].weight, 4); memcpy(s, v[k].weight, 4);
        for (int j = 0; j < 4; j++) { c[4 + j] = v[k].bone[j]; f[4 + j] = g_far[v[k].bone[j]]; s[4 + j] = g_shade[v[k].bone[j]]; }
        memcpy(g_mesh.at + g_at_streams[0] + (size_t)k * 24, &a, 24);
        memcpy(g_mesh.at + g_at_streams[1] + (size_t)k * 16, b, 16);
        memcpy(g_mesh.at + g_at_streams[2] + (size_t)k * 8, c, 8);
        memcpy(g_mesh.at + g_at_far + (size_t)k * 8, f, 8);
        memcpy(g_mesh.at + g_at_shade + (size_t)k * 8, s, 8);
    }
    return true;
}
// A local, sampled clip and a separate rigid mesh for the right hand. Neither is required to load a body.
static bool read_preview(uint32_t pictures, uint32_t *level) {
    FILE *f = fopen(g_preview_data_path, "rb");
    if (!f) return false;
    uint32_t h[5] = {0};
    bool ok = fread(h, sizeof h, 1, f) == 1 && (h[0] == 0x3157504f || h[0] == 0x3257504f || (h[0] == 0x3357504f && pictures <= 60)) &&
        h[1] >= 2 && h[1] <= 600 && h[2] >= 1 && h[2] <= 60 &&
        h[3] && h[3] <= MOST && h[4] && h[4] <= 4 * MOST && h[4] % 3 == 0;
    float (*poses)[BONES][12] = NULL;
    vertex *verts = NULL;
    uint32_t *indices = NULL;
    if (ok) {
        poses = malloc((size_t)h[1] * sizeof *poses);
        verts = malloc((size_t)h[3] * sizeof *verts);
        indices = malloc((size_t)h[4] * sizeof *indices);
        ok = poses && verts && indices && fread(poses, sizeof *poses, h[1], f) == h[1] &&
            fread(verts, sizeof *verts, h[3], f) == h[3] &&
            fread(indices, sizeof *indices, h[4], f) == h[4];
        for (uint32_t i = 0; i < (h[0] == 0x3357504f ? 3u : 2u) && ok; i++) {
            if (h[0] != 0x3157504f) ok = fread(level, 4, SIDE * SIDE, f) == SIDE * SIDE;
            else for (int k = 0; k < SIDE * SIDE; k++) level[k] = i ? 0xc0598080 : 0xff498dd5;
            if (ok) {
                smaller(level);
                memcpy(g_pictures.at + (size_t)(pictures + i) * WHOLE * 4, level, (size_t)WHOLE * 4);
            }
        }
        ok = ok && fgetc(f) == EOF;
    }
    fclose(f);
    for (uint32_t i = 0; ok && i < h[1]; i++)
        for (int b = 0; b < BONES && ok; b++)
            for (int j = 0; j < 12; j++)
                if (!isfinite(poses[i][b][j]) || fabsf(poses[i][b][j]) > 10) { ok = false; break; }
    bool crystals = false;
    for (uint32_t i = 0; ok && i < h[3]; i++) {
        for (int j = 0; j < 3; j++)
            if (!isfinite(verts[i].at[j]) || !isfinite(verts[i].normal[j])) ok = false;
        const bool crystal = verts[i].picture == 2048 && verts[i].bone[0] == 27;
        crystals |= crystal;
        verts[i].bone[0] = crystal ? 27 : 25;
        for (int j = 1; j < 4; j++) verts[i].bone[j] = verts[i].weight[j] = 0;
        verts[i].weight[0] = 255;
        if (!isfinite(verts[i].uv[0]) || !isfinite(verts[i].uv[1])) ok = false;
        verts[i].picture = pictures / 2 | (crystal ? 2048u : h[0] == 0x3357504f ? 1024u : 0u);
    }
    for (uint32_t i = 0; ok && i < h[4]; i++) ok = indices[i] < h[3];
    if (ok) {
        const size_t vb = (size_t)h[3] * sizeof *verts, ib = (size_t)h[4] * sizeof *indices;
        ok = host_buffer(&g_dawnblade, vb + ib, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT | VK_BUFFER_USAGE_INDEX_BUFFER_BIT);
        if (ok) {
            memcpy(g_dawnblade.at, verts, vb);
            memcpy(g_dawnblade.at + vb, indices, ib);
            g_blade_index_offset = vb;
            g_blade_indices = h[4];
            g_idle_frames = h[1];
            g_idle_fps = h[2];
            g_idle_crystal = crystals;
            g_idle = poses;
            LOGI("own body: preview idle %u samples at %u FPS, %u triangles of what he holds", h[1], h[2], h[4] / 3);
        }
    }
    if (!ok) { free(poses); LOGW("own body: invalid optional preview data"); }
    free(verts); free(indices);
    return ok;
}

static bool read_body(void) {
    FILE *f = fopen(g_path, "rb");
    if (!f) return false;
    header h;
    vertex *v = NULL;
    uint32_t *index = NULL, *level = malloc((size_t)WHOLE * 4);  // the levels are made here: reading back from the GPU's memory is slow
    bool ok = level && fread(&h, sizeof h, 1, f) == 1 && h.magic == MAGIC && h.version == VERSION && h.bones == BONES && h.stride == sizeof(vertex) && h.side == SIDE
        && h.vertices && h.vertices <= MOST && h.indices && h.indices <= 4 * MOST && h.indices % 3 == 0 && h.pictures && h.pictures <= 64 && h.pictures % 2 == 0;
    if (ok) {
        v = malloc((size_t)h.vertices * sizeof *v); index = malloc((size_t)h.indices * 4);
        ok = v && index && fread(v, sizeof *v, h.vertices, f) == h.vertices && fread(index, 4, h.indices, f) == h.indices && sound(&h, v, index)
            && place(&h, v, index) && host_buffer(&g_actors, ACTORS * ACTOR, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT)
            && host_buffer(&g_pictures, (VkDeviceSize)(h.pictures + (h.pictures <= 60 ? 3 : h.pictures <= 62 ? 2 : 0)) * WHOLE * 4,
                           VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
        for (uint32_t k = 0; ok && k < h.pictures; k++) {
            ok = fread(level, 4, SIDE * SIDE, f) == SIDE * SIDE;
            if (ok) { smaller(level); memcpy(g_pictures.at + (size_t)k * WHOLE * 4, level, (size_t)WHOLE * 4); }
        }
        ok = ok && fgetc(f) == EOF;
        if (ok && h.pictures <= 62) read_preview(h.pictures, level);
    }
    fclose(f);
    free(v); free(index); free(level);
    if (ok) LOGI("own body: %u vertices, %u triangles (%u of the arms, %u of light, %u of the sword), %u pictures", g_vertices, g_indices / 3, g_arms / 3, g_over / 3, g_sword / 3, h.pictures);
    else LOGW("own body: %s is not a sound body, the game's own stays", g_path);
    return ok;
}

// ---- who plays: the emulator answers at once when it is somebody else than we think, or after some seconds ----
int net_local_http_get(const char *url, char **body, size_t *len);
static DWORD WINAPI work(void *p) {
    if (!read_body()) return 0;
    VkDescriptorBufferInfo b[2] = { { g_actors.b, 0, VK_WHOLE_SIZE }, { g_pictures.b, 0, VK_WHOLE_SIZE } };
    VkWriteDescriptorSet w[2];
    for (uint32_t i = 0; i < 2; i++) w[i] = (VkWriteDescriptorSet){ VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = g_set, .dstBinding = i, .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo = &b[i] };
    VKF(UpdateDescriptorSets)(g_dev, 2, w, 0, NULL);
    InterlockedExchange(&g_ready, 1);
    char role[16] = "";
    for (;;) {
        char url[96], *body = NULL;
        size_t n = 0;
        snprintf(url, sizeof url, "http://drloader.local/player-role?was=%s", role);
        bool ok = net_local_http_get(url, &body, &n) == 200 && n < sizeof role;
        char now[16] = "";
        if (ok) memcpy(now, body, n);
        free(body);
        for (char *c = now; *c; c++) if (!isalnum((unsigned char)*c) && *c != '-') *c = 0;
        if (strcmp(now, role)) LOGI("own body: the player is %s", *now ? now : "nobody");  // "h113-bare": without the helmet where he is; "-menu": on the character screen
        memcpy(role, now, sizeof role);
        InterlockedExchange(&g_osiris, !strcmp(role, "h113") || !strncmp(role, "h113-", 5));
        InterlockedExchange(&g_bare_there, strstr(role, "-bare") != NULL);
        InterlockedExchange(&g_bare_here, strstr(role, "-menu") != NULL);
        if (!ok) Sleep(2000);
    }
}
// Light laid over the rest changes two of the five pictures: that takes a feature which the game may not ask for
void own_body_features(VkPhysicalDevice pd, VkInstance inst, PFN_vkGetInstanceProcAddr gipa, VkDeviceCreateInfo *c) {
    static VkPhysicalDeviceFeatures f;
    if (!own_body_on()) return;
    VkPhysicalDeviceFeatures has;
    ((PFN_vkGetPhysicalDeviceFeatures)gipa(inst, "vkGetPhysicalDeviceFeatures"))(pd, &has);
    g_blends = has.independentBlend;
    if (!g_blends) { LOGW("own body: this GPU cannot lay light over the body"); return; }
    for (VkBaseOutStructure *p = (VkBaseOutStructure *)c->pNext; p; p = p->pNext)
        if (p->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2) { ((VkPhysicalDeviceFeatures2 *)p)->features.independentBlend = VK_TRUE; return; }  // the game's own list, for this call
    if (c->pEnabledFeatures) f = *c->pEnabledFeatures;
    f.independentBlend = VK_TRUE;
    c->pEnabledFeatures = &f;
}
void own_body_device(VkPhysicalDevice pd, VkDevice dev, VkInstance inst, PFN_vkGetInstanceProcAddr gipa, PFN_vkGetDeviceProcAddr gdpa) {
    if (!own_body_on() || g_dev) return;
    ((PFN_vkGetPhysicalDeviceMemoryProperties)gipa(inst, "vkGetPhysicalDeviceMemoryProperties"))(pd, &g_memory);
    VkPhysicalDeviceProperties props;
    ((PFN_vkGetPhysicalDeviceProperties)gipa(inst, "vkGetPhysicalDeviceProperties"))(pd, &props);
    if (props.limits.maxStorageBufferRange < 64u * WHOLE * 4) { LOGW("own body: this GPU cannot read so much at once, the game's own stays"); return; }
    g_gdpa = gdpa; g_dev = dev;
    VkShaderModuleCreateInfo v = { VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = sizeof own_body_vert, .pCode = own_body_vert }, f = v;
    f.codeSize = sizeof own_body_frag; f.pCode = own_body_frag;
    VkDescriptorSetLayoutBinding b[2] = { { 0, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT, NULL }, { 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL } };
    VkDescriptorSetLayoutCreateInfo s = { VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, .bindingCount = 2, .pBindings = b };
    VkPipelineLayoutCreateInfo l = { VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = 1, .pSetLayouts = &g_set_layout };
    VkDescriptorPoolSize size = { VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 2 };
    VkDescriptorPoolCreateInfo p = { VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, .maxSets = 1, .poolSizeCount = 1, .pPoolSizes = &size };
    VkDescriptorPool pool = VK_NULL_HANDLE;
    bool ok = !VKF(CreateShaderModule)(dev, &v, NULL, &g_vert) && !VKF(CreateShaderModule)(dev, &f, NULL, &g_frag) && !VKF(CreateDescriptorSetLayout)(dev, &s, NULL, &g_set_layout)
        && !VKF(CreatePipelineLayout)(dev, &l, NULL, &g_layout) && !VKF(CreateDescriptorPool)(dev, &p, NULL, &pool);
    VkDescriptorSetAllocateInfo a = { VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, .descriptorPool = pool, .descriptorSetCount = 1, .pSetLayouts = &g_set_layout };
    ok = ok && !VKF(AllocateDescriptorSets)(dev, &a, &g_set);
    HANDLE t = ok ? CreateThread(NULL, 0, work, NULL, 0, NULL) : NULL;
    if (t) CloseHandle(t);
    else { LOGW("own body: Vulkan refuses it, the game's own stays"); g_layout = VK_NULL_HANDLE; }
}
void own_body_frame(void) {
    if (g_ready && g_frame % 8 == 0) {
        char role[5];
        FILE *f = fopen(g_preview_path, "rb");
        const bool four = f && fread(role, 1, sizeof role, f) == 4, selected = four && !memcmp(role, "h113", 4);
        if (f) fclose(f);
        InterlockedExchange(&g_staged, four && !memcmp(role, "film", 4));  // hotfix.osiris_mark
        if (selected && !g_preview_osiris) g_preview_started = GetTickCount64();
        InterlockedExchange(&g_preview_osiris, selected);
    }
    if (!g_ready) return;
    InterlockedIncrement(&g_frame);
    InterlockedExchange(&g_like_him, InterlockedExchange(&g_like_him_now, 0));
    AcquireSRWLockExclusive(&g_nearest_lock);
    g_nearest = g_nearest_now; g_nearest_now = 1e9f;
    ReleaseSRWLockExclusive(&g_nearest_lock);
}

// ---- the pipelines ----
uint32_t own_body_shader(const VkShaderModuleCreateInfo *ci) {
    uint32_t h = 2166136261u;
    for (size_t k = 0; k < ci->codeSize / 4; k++) h = (h ^ ci->pCode[k]) * 16777619u;
    return h;
}
void own_body_pipeline(VkDevice d, const VkGraphicsPipelineCreateInfo *ci, look *l) {
    static const uint32_t stride[STREAMS] = { 24, 16, 8 };
    if (ci->pColorBlendState) l->colors = ci->pColorBlendState->attachmentCount;
    const VkPipelineVertexInputStateCreateInfo *in = ci->pVertexInputState;
    for (uint32_t i = 0; in && i < in->vertexBindingDescriptionCount; i++) {
        const VkVertexInputBindingDescription *b = &in->pVertexBindingDescriptions[i];
        if (!i) l->stride = b->stride;
        l->streams |= b->binding < STREAMS && b->stride == stride[b->binding] && b->inputRate == VK_VERTEX_INPUT_RATE_VERTEX ? 1u << b->binding : 1u << 31;
    }
    l->culls = ci->pRasterizationState && ci->pRasterizationState->cullMode != VK_CULL_MODE_NONE;
    if (!g_layout || d != g_dev || !(((l->vertex == SKIN || l->vertex == SKIN_NEAR) && l->fragment == SKIN_COLOUR) || (l->vertex == BLADE && l->fragment == BLADE_COLOUR)) || l->colors != 5 || !ci->pRasterizationState) return;
    const VkPipelineShaderStageCreateInfo stages[2] = {
        { VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_VERTEX_BIT, .module = g_vert, .pName = "main" },
        { VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_FRAGMENT_BIT, .module = g_frag, .pName = "main" } };
    const VkVertexInputBindingDescription b = { 0, sizeof(vertex), VK_VERTEX_INPUT_RATE_VERTEX };
    const VkVertexInputAttributeDescription a[6] = { { 0, 0, VK_FORMAT_R32G32B32_SFLOAT, 0 }, { 1, 0, VK_FORMAT_R32G32B32_SFLOAT, 12 }, { 2, 0, VK_FORMAT_R32G32_SFLOAT, 24 },
        { 3, 0, VK_FORMAT_R8G8B8A8_UINT, 32 }, { 4, 0, VK_FORMAT_R8G8B8A8_UNORM, 36 }, { 5, 0, VK_FORMAT_R32_UINT, 40 } };
    const VkPipelineVertexInputStateCreateInfo vi = { VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO, .vertexBindingDescriptionCount = 1, .pVertexBindingDescriptions = &b,
        .vertexAttributeDescriptionCount = 6, .pVertexAttributeDescriptions = a };
    VkPipelineRasterizationStateCreateInfo r = *ci->pRasterizationState;
    r.cullMode = VK_CULL_MODE_NONE;
    VkGraphicsPipelineCreateInfo c = *ci;
    c.flags = 0; c.stageCount = 2; c.pStages = stages; c.pVertexInputState = &vi; c.pRasterizationState = &r; c.layout = g_layout; c.basePipelineHandle = VK_NULL_HANDLE; c.basePipelineIndex = -1;
    if (VKF(CreateGraphicsPipelines)(d, VK_NULL_HANDLE, 1, &c, NULL, &l->ours)) l->ours = VK_NULL_HANDLE;
    // The same for what is only light: over the light and the colour that are there, and nothing else of the picture changes
    if (!g_blends || !ci->pDepthStencilState) return;
    VkPipelineColorBlendAttachmentState m[5];
    for (int i = 0; i < 5; i++) m[i] = (VkPipelineColorBlendAttachmentState){ .blendEnable = i == 0 || i == 2, .srcColorBlendFactor = VK_BLEND_FACTOR_ONE, .dstColorBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA,
        .srcAlphaBlendFactor = VK_BLEND_FACTOR_ZERO, .dstAlphaBlendFactor = VK_BLEND_FACTOR_ONE, .colorWriteMask = i == 0 || i == 2 ? 7 : 0 };
    VkPipelineColorBlendStateCreateInfo mix = *ci->pColorBlendState;
    VkPipelineDepthStencilStateCreateInfo deep = *ci->pDepthStencilState;
    mix.logicOpEnable = VK_FALSE; mix.pAttachments = m; deep.depthWriteEnable = VK_FALSE;
    // No mark either: in first person the world comes after the arms and stays out of what is marked, which would leave a hole of the sky's colour
    deep.front.passOp = deep.front.failOp = deep.front.depthFailOp = deep.back.passOp = deep.back.failOp = deep.back.depthFailOp = VK_STENCIL_OP_KEEP;
    c.pColorBlendState = &mix; c.pDepthStencilState = &deep;
    if (VKF(CreateGraphicsPipelines)(d, VK_NULL_HANDLE, 1, &c, NULL, &l->over)) l->over = VK_NULL_HANDLE;
}

// ---- the draws ----
static const float *constants(const bound_now *b, size_t n) {
    const slot_info *s = &b->set.s[0];
    if (!b->have_set || !s->buffer || s->range != n) return NULL;
    return follow_read(s->buffer, s->offset + ((b->set.dynamic & 1) && b->s[0].n ? b->s[0].dynamic[0] : 0), n);
}
// The light that the game gives to its own body, for ours. False: it is not known, and the game's own is drawn
static bool light(const bound_now *b, float *o) {
    const slot_info *s = &b->skin.s[0];
    if (!b->s[1].set || !s->buffer || (s->range != VK_WHOLE_SIZE && s->range < LIGHT_CONSTANTS)) return false;
    const float *u = follow_read(s->buffer, s->offset + ((b->skin.dynamic & 1) && b->s[1].n ? b->s[1].dynamic[0] : 0), LIGHT_CONSTANTS);
    if (u) memcpy(o + LIGHT, u, LIGHT_CONSTANTS);
    return u != NULL;
}
static void put_back(VkCommandBuffer cb, const bound_now *b) {
    VKF(CmdBindPipeline)(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, b->pipe);
    for (uint32_t i = 0; i < BOUND_SETS; i++) if (b->s[i].set && b->s[i].layout == b->s[0].layout)
        VKF(CmdBindDescriptorSets)(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, b->s[i].layout, i, 1, &b->s[i].set, b->s[i].n, b->s[i].dynamic);
}
static void vertices_back(VkCommandBuffer cb, const bound_now *b, uint32_t streams) {
    for (uint32_t i = 0; i < STREAMS; i++) if ((streams >> i & 1) && b->vertices[i]) VKF(CmdBindVertexBuffers)(cb, i, 1, &b->vertices[i], &b->vertices_at[i]);
    VKF(CmdBindIndexBuffer)(cb, b->indices, b->indices_at, b->type);
}
static float *actor(uint32_t *slot) { *slot = (uint32_t)InterlockedIncrement(&g_slot) % ACTORS; float *o = (float *)(g_actors.at + *slot * ACTOR); o[31] = 0; return o; }
// n solid indices, and as many as over of light from light on
static void draw(VkCommandBuffer cb, const bound_now *b, uint32_t slot, uint32_t first, uint32_t n, uint32_t light, uint32_t over, bool blade) {
    const VkDeviceSize zero = 0;
    ((float *)(g_actors.at + slot * ACTOR))[CLOCK] = (float)(GetTickCount64() % 20000) / 1000;  // what moves in the glass is back where it was after 20 s
    VKF(CmdBindPipeline)(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, b->l.ours);
    VKF(CmdBindDescriptorSets)(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, g_layout, 0, 1, &g_set, 0, NULL);
    VKF(CmdBindVertexBuffers)(cb, 0, 1, &g_mesh.b, &zero);
    VKF(CmdBindIndexBuffer)(cb, g_mesh.b, g_at_indices, VK_INDEX_TYPE_UINT32);
    VKF(CmdDrawIndexed)(cb, n, 1, first, 0, slot);
    if (blade && g_blade_indices) {
        VKF(CmdBindVertexBuffers)(cb, 0, 1, &g_dawnblade.b, &zero);
        VKF(CmdBindIndexBuffer)(cb, g_dawnblade.b, g_blade_index_offset, VK_INDEX_TYPE_UINT32);
        VKF(CmdDrawIndexed)(cb, g_blade_indices, 1, 0, 0, slot);
    }
    if (over && b->l.over) {
        VKF(CmdBindPipeline)(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, b->l.over);
        VKF(CmdBindVertexBuffers)(cb, 0, 1, &g_mesh.b, &zero);
        VKF(CmdBindIndexBuffer)(cb, g_mesh.b, g_at_indices, VK_INDEX_TYPE_UINT32);
        VKF(CmdDrawIndexed)(cb, over, 1, light, 0, slot);
    }
    put_back(cb, b);
    vertices_back(cb, b, 1);
}
// The body that the camera follows is the nearest one; the others are of other players and of people
static bool followed(const float *u) {
    const float x = u[1575] - u[4], y = u[1579] - u[5], z = u[1583] - u[6], d = sqrtf(x * x + y * y + z * z);
    AcquireSRWLockExclusive(&g_nearest_lock);
    if (d < g_nearest_now) g_nearest_now = d;
    const bool yes = d < 9 && d <= g_nearest + .5f;
    ReleaseSRWLockExclusive(&g_nearest_lock);
    return yes;
}
static void remember(const float *o) {
    AcquireSRWLockExclusive(&g_last_lock);
    g_last.frame = g_frame;
    for (int i = 0; i < 3; i++) g_last.at[i] = o[19 + 4 * i];
    memcpy(g_last.light, o + LIGHT, sizeof g_last.light);
    ReleaseSRWLockExclusive(&g_last_lock);
}
// First person: two draws, in any order, whose bones come together in ours
static bool arms(const bound_now *b, uint32_t n) {
    static _Thread_local struct { LONG frame; VkCommandBuffer cb; int have; float hand[34][12], sleeve[10][12]; } t;
    const float *u = constants(b, CONSTANTS);
    if (!u) return false;
    if (t.frame != g_frame || t.cb != b->cb) { t.frame = g_frame; t.cb = b->cb; t.have = 0; }
    if (n == 17229) { memcpy(t.hand, u + 36, sizeof t.hand); t.have |= 1; }
    else { memcpy(t.sleeve, u + 36, sizeof t.sleeve); t.have |= 2; }
    if (t.have != 3) return true;
    t.have = 0;
    uint32_t slot;
    float *o = actor(&slot);
    memset(o, 0, ACTOR);
    memcpy(o, u + 20, 16 * 4); memcpy(o + 16, u + 1572, 12 * 4); memcpy(o + 28, u + 4, 3 * 4);
    for (int i = 0; i < 34; i++) memcpy(o + 32 + 12 * g_hand[i], t.hand[i], 48);
    for (int i = 0; i < 4; i++) memcpy(o + 32 + 12 * g_sleeve[i][0], t.sleeve[g_sleeve[i][1]], 48);
    if (!light(b, o)) return false;
    draw(b->cb, b, slot, g_indices, g_arms, g_indices + g_arms, g_arms_over, false);
    return true;
}
// On the two screens after an activity: he does what the game's body does there. The three pieces come in any order
static bool staged(const bound_now *b, uint32_t n) {
    static _Thread_local struct { LONG frame; VkCommandBuffer cb; int have; float bones[3][50][12]; } t;
    const look *l = &b->l;
    const bool piece = n == 15762 || n == 16899 || n == 17814 || n == 1152 || n == 4656 || n == 17982;  // the last one has her head and braids where there is no 28440
    if (!piece && n != 28440) return false;
    if (l->vertex == SHADE || l->vertex == 0x7f790f83) return true;  // shadows of a body that is not there would lie on ours
    if (l->fragment == OUTLINE_COLOUR || n == 28440) return true;  // her outline, her braids
    if (l->vertex != SKIN || !l->ours) return false;
    const float *u = constants(b, CONSTANTS);
    if (!u) return false;
    if (n == g_stage_piece[0]) InterlockedIncrement(&g_like_him_now);
    if (!followed(u) && g_like_him > 1) return false;  // alone he may be far away, or suddenly further than before
    int k = 0;
    while (k < 3 && g_stage_piece[k] != n) k++;
    if (k == 3) return true;
    if (t.frame != g_frame || t.cb != b->cb) { t.frame = g_frame; t.cb = b->cb; t.have = 0; }
    memcpy(t.bones[k], u + 20, sizeof t.bones[k]);
    t.have |= 1 << k;
    if (t.have != 7) return true;
    t.have = 0;
    uint32_t slot;
    float *o = actor(&slot);
    if (!light(b, o)) return false;
    memcpy(o, u + 1556, 28 * 4); memcpy(o + 28, u + 4, 3 * 4);
    for (int i = 0; i < BONES; i++) memcpy(o + 32 + 12 * i, t.bones[g_stage[i][0]][g_stage[i][1]], 48);
    remember(o);
    draw(b->cb, b, slot, 0, solid(g_bare_there), g_solid, g_over, false);
    return true;
}
// With the game's own pipeline: the fire of the Super, and the shadow
static bool with_theirs(const bound_now *b, VkDeviceSize skin, uint32_t first, uint32_t n) {
    const VkDeviceSize at[STREAMS] = { g_at_streams[0], g_at_streams[1], skin };
    if ((b->l.streams & 5) != 5 || b->l.streams >> STREAMS) return false;
    for (uint32_t i = 0; i < STREAMS; i++) if (b->l.streams >> i & 1) { if (!b->vertices[i]) return false; }
    for (uint32_t i = 0; i < STREAMS; i++) if (b->l.streams >> i & 1) VKF(CmdBindVertexBuffers)(b->cb, i, 1, &g_mesh.b, &at[i]);
    VKF(CmdBindIndexBuffer)(b->cb, g_mesh.b, g_at_indices, VK_INDEX_TYPE_UINT32);
    VKF(CmdDrawIndexed)(b->cb, n, 1, first, 0, 0);
    vertices_back(b->cb, b, b->l.streams);
    return true;
}
// The sword of the Super and of the film: his own, where the game has Tan-2's. That of another player's Tan-2 is not near our body
static bool sword(const bound_now *b) {
    const look *l = &b->l;
    if (l->vertex != BLADE) {
        if (g_frame - g_sword_frame > 1) return false;
        if (l->fragment == OUTLINE_COLOUR) return true;
        return ((l->vertex == FIRE && l->fragment == FIRE_COLOUR) || (l->vertex == SHADE && l->fragment == SHADE_COLOUR)) && with_theirs(b, g_at_streams[2], g_solid + g_over, g_sword);
    }
    const float *u = l->ours ? constants(b, BLADE_CONSTANTS) : NULL;
    if (!u) return false;
    uint32_t slot;
    float *o = actor(&slot), far_ = 0;
    memcpy(o, u + 1552, 28 * 4); memcpy(o + 28, u, 3 * 4); memcpy(o + 32, u + 16, 48);
    AcquireSRWLockShared(&g_last_lock);
    for (int i = 0; i < 3; i++) far_ += (o[19 + 4 * i] - g_last.at[i]) * (o[19 + 4 * i] - g_last.at[i]);
    const bool his = g_frame - g_last.frame <= 1 && far_ < 9;
    memcpy(o + LIGHT, g_last.light, sizeof g_last.light);
    ReleaseSRWLockShared(&g_last_lock);
    if (!his) return false;
    draw(b->cb, b, slot, g_solid + g_over, g_sword, 0, 0, false);
    InterlockedExchange(&g_sword_frame, g_frame);
    return true;
}
// Frame the idle independently of the entrance camera. The framing is based on Character Lab's overview.
static void idle_camera(float *out) {
    int w, h;
    window_size(&w, &h);
    const float y = 7.59575f, x = y * (w > 0 && h > 0 ? (float)h / w : 9.f / 16.f);
    const float c = .9988061f, s = .0488498f;
    const float eye_y = 1.5f * c - 8.3f * s, eye_z = 1.5f * s + 8.3f * c;
    const float rows[32] = {
        -x, 0, 0, -x * .22f,
        0, y * c, y * s, -y * eye_y,
        0, .00719f * s, -.00719f * c, .20f - .00719f * eye_z,
        0, -s, c, eye_z,
        .96f, 0, 0, 0,  0, .96f, 0, 0,  0, 0, .96f, 0,
        -.22f, 1.5f, -8.3f, 1.f
    };
    memcpy(out, rows, sizeof rows);
}

// Where the crystal over his left hand is, for the shaders: how much of it there is, and whether it comes apart. From Character Lab's
// profiles/h113/presentation/idle.h (c12_place). While it comes apart it stays where the hand held it.
static float ramp(float a, float b, float t) { t = fminf(1, fmaxf(0, (t - a) / (b - a))); return t * t * (3 - 2 * t); }
static void lamp(float *o, float t) {  // t: of the last twelve seconds of the idle
    float *p = o + 252 * 4, there = ramp(3.19f, 4.17f, t);
    if (!g_idle_crystal || t < 0 || there < .001f || t >= 8.42f) { memset(p, 0, 32); return; }
    const float *held = g_idle[g_idle_frames - 12 * g_idle_fps + (uint32_t)(7.36f * g_idle_fps)][27], *hand = o + 32 + 12 * 27, let_go = ramp(7.14f, 7.58f, t);
    const float above[3] = { -.02f * there, .118f + there * (.064f + .009f * sinf(4.1f * t)), -.025f };
    for (int i = 0; i < 3; i++) {
        float now = hand[4 * i] * -.409f + hand[4 * i + 1] * 1.121f + hand[4 * i + 2] * -.351f + hand[4 * i + 3];
        float then = held[4 * i] * -.409f + held[4 * i + 1] * 1.121f + held[4 * i + 2] * -.351f + held[4 * i + 3];
        p[i] = now + let_go * (then - now) + above[i];
    }
    p[3] = there;
    p[4] = t >= 6.68f;
}

// What the game's stage has behind Tan-2 there, and for Osiris as well: the light on the floor, that of the horizon, and the haze. Her
// threads, beams and trails have the same shaders, so that it takes the count or the material to know them.
bool own_body_backdrop(const bound_now *b, uint32_t n) {
    if (!g_preview_osiris || !b->have_look || g_preview_frame <= 0 || g_frame - g_preview_frame > 1) return false;
    const uint32_t v = b->l.vertex, f = b->l.fragment;
    if ((v == 0x4a3adc11 && f == 0xf7fa2d2c && n == 6) || (v == 0x57dc2e3e && f == 0x54c92ac5 && n == 504)) return true;
    if ((v != 0x95a6416d && v != 0xea88678f) || f != 0x92fc2a6e) return false;
    const slot_info *s = &b->skin.s[0];
    const float *m = b->s[1].set && s->buffer && s->range == 100 ? follow_read(s->buffer, s->offset + ((b->skin.dynamic & 1) && b->s[1].n ? b->s[1].dynamic[0] : 0), 100) : NULL;
    return m && fabsf(m[11] - .2f) < .001f;  // how much of it is seen: 1 for her trails
}

// The replacement only owns these effects while the Osiris overview body is being drawn.
bool own_body_preview_effect(const bound_now *b, uint32_t n, bool indexed) {
    if (!g_preview_osiris || !b->have_look || g_preview_frame <= 0 || g_frame - g_preview_frame > 1)
        return false;
    if (own_body_backdrop(b, n)) return false;
    const look *l = &b->l;
    if (indexed && l->colors == 5) {
        if (l->vertex == SKIN && l->fragment == SKIN_COLOUR && (n == 17982 || n == 4656)) return true;
        if (n == 4560 && l->vertex == 0x1097c845 && l->fragment == 0xf89f0484) return true;
        if (n == 3600 && l->vertex == 0xccb9b6a3 && l->fragment == 0xfc14d0af) return true;
        if (n == 288 && l->vertex == 0xde6d2d75 &&
            (l->fragment == 0x3f74c628 || l->fragment == 0xc2a6c857 || l->fragment == 0x285448fd)) return true;
    }
    if (indexed && l->vertex == 0xcf8d1b62 && l->fragment == 0xf8c24a6f &&
        (n == 1152 || n == 15762 || n == 17982 || n == 17814 || n == 16899 || n == 4656)) return true;
    if (indexed && n == 402 && l->vertex == 0xedccf2cd && l->fragment == 0x69a0e456) return true;
    if (indexed && n == 6 && l->vertex == 0xde48701f && l->fragment == 0xa466d9dc) return true;
    if (l->colors != 1) return false;
    if (!indexed && l->stride == 24 && l->vertex == 0xab7f1ea9 && l->fragment == 0x567d29c0) return true;
    if (!indexed && n == 6 && l->stride == 24 && l->vertex == 0x536b6d5c && l->fragment == 0x103a48ff) return true;
    if (indexed && n == 6 && l->stride == 8 && l->fragment == 0x48c31a15 &&
        (l->vertex == 0xe065ef40 || l->vertex == 0x7712cbd1)) return true;
    switch (l->vertex) {
    case 0x4a3adc11: case 0x57dc2e3e: case 0x95a6416d: case 0xea88678f:
    case 0x491c9fbd: case 0x880fe6db: case 0x0e5c6838: case 0x6caa69a3:
    case 0x67178160: case 0x75fc0788: return true;
    default: return false;
    }
}

bool own_body_draw(const bound_now *b, uint32_t n, uint32_t instances, uint32_t first, int32_t base, uint32_t first_instance) {
    if (own_body_preview_effect(b, n, true)) return true;
    static volatile LONG body_frame;  // the last one with the body from nearby or from afar in it
    if ((!g_osiris && !g_preview_osiris) || !b->have_look || instances != 1 || first || base || first_instance || !b->vertices[0] || !b->indices || !b->s[0].set) return false;
    const look *l = &b->l;
    if (g_staged && g_osiris && staged(b, n)) return true;
    const bool preview_shown = g_preview_osiris && g_preview_frame > 0 && g_frame - g_preview_frame <= 1;
    if (n == BLADE_INDICES && g_osiris && g_sword && !preview_shown) return sword(b);
    if (preview_shown) {
        // Separate pieces of the stock character preview, identified by Character Lab.
        if (n == 24264 && (l->vertex == 0x241f254f || l->vertex == 0xcf8d1b62)) return true;
        if ((n == 10797 || n == 378) && (l->vertex == SKIN || l->vertex == 0xcf8d1b62 || l->vertex == 0xb9fdcb0c))
            return true;
        if ((n == 17814 || n == 16899 || n == 1152) && l->vertex == 0xcf8d1b62 && l->fragment == 0xf8c24a6f)
            return true;
    }
    if (l->ours && l->vertex != BLADE) {
        const bool preview = n == 15762 || n == 17814 || n == 16899 || n == 1152;
        if (preview) {
            if (!g_preview_osiris || l->vertex != SKIN) return false;
            const float *u = constants(b, CONSTANTS);
            if (!u) return false;
            if (n != 15762) return g_preview_frame > 0 && g_frame - g_preview_frame <= 1;
            uint32_t slot;
            float *o = actor(&slot);
            if (!light(b, o)) return false;
            memcpy(o, u + 1556, 28 * 4);
            memcpy(o + 28, u + 4, 3 * 4);
            // The menu uses a different palette layout even with the same shader.
            AcquireSRWLockShared(&g_preview_pose_lock);
            if (g_idle) {
                idle_camera(o);
                for (int channel = 0; channel < 3; channel++) o[LIGHT + channel] += .16f;
                uint64_t time = (GetTickCount64() - g_preview_started) * g_idle_fps;
                // The feathers have waves of twelve seconds, and the crystal comes in the last twelve
                const uint32_t turn = 12 * g_idle_fps;
                const bool lit = g_idle_frames % turn == 0;
                if (lit) o[31] = 1.f + (float)(time % ((uint64_t)turn * 1000)) / (1000.f * g_idle_fps);
                uint32_t a = (uint32_t)(time / 1000 % g_idle_frames);
                uint32_t z = (a + 1) % g_idle_frames;
                float blend = (float)(time % 1000) / 1000.f;
                for (int i = 0; i < BONES; i++)
                    for (int k = 0; k < 12; k++)
                        o[32 + 12 * i + k] = g_idle[a][i][k] + blend * (g_idle[z][i][k] - g_idle[a][i][k]);
                if (lit) lamp(o, a >= g_idle_frames - turn ? o[31] - 1 : -1);
            } else if (g_have_preview_pose) {
                memcpy(o + 32, g_preview_pose, sizeof g_preview_pose);
            } else {
                static const float identity[12] = { 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0 };
                for (int i = 0; i < BONES; i++) memcpy(o + 32 + 12 * i, identity, sizeof identity);
            }
            ReleaseSRWLockShared(&g_preview_pose_lock);
            draw(b->cb, b, slot, 0, solid(g_bare_here), g_solid, g_over, true);
            InterlockedExchange(&g_preview_frame, g_frame);
            return true;
        }
        if (!g_osiris) return false;
        if (n == 17229 || n == 12024) return arms(b, n);
        const bool far_ = n == 27153;
        if (n != 39021 && !far_ && n != 4656 && n != 17982 && n != 3360 && n != 6006) return false;
        const float *u = constants(b, CONSTANTS);
        if (!u || !followed(u)) return false;
        if (n != 39021 && !far_) return g_frame - body_frame <= 1;  // the rest of the body: ours is in one piece. The character screen has some of it as well
        uint32_t slot;
        float *o = actor(&slot);
        if (!light(b, o)) return false;
        InterlockedExchange(&body_frame, g_frame);
        memcpy(o, u + 1556, 28 * 4); memcpy(o + 28, u + 4, 3 * 4);
        for (int i = 0; i < BONES; i++) memcpy(o + 32 + 12 * i, u + 20 + 12 * (far_ ? g_far[i] : i), 48);
        remember(o);
        if (!g_preview_osiris) {
            AcquireSRWLockExclusive(&g_preview_pose_lock);
            memcpy(g_preview_pose, o + 32, sizeof g_preview_pose);
            g_have_preview_pose = true;
            ReleaseSRWLockExclusive(&g_preview_pose_lock);
        }
        draw(b->cb, b, slot, 0, solid(g_bare_there), g_solid, g_over, false);
        return true;
    }
    const bool shown = g_osiris && body_frame > 0 && g_frame - body_frame <= 1;
    if ((shown || preview_shown) && n == 28440 && ((l->vertex == 0x3589d9b4 && l->fragment == 0x5235bc33) || (l->vertex == 0x252515b5 && l->fragment == 0xf8c24a6f))) return true;  // her braids
    if (!g_osiris) return false;
    if (l->vertex == FIRE && l->fragment == FIRE_COLOUR) {
        if (!shown) return false;
        if (n == 39021) return with_theirs(b, g_at_streams[2], 0, solid(g_bare_there));
        if (n == 27153) return with_theirs(b, g_at_far, 0, solid(g_bare_there));
        return n == 4656 || n == 17982 || n == 3360 || n == 6006;
    }
    if (l->vertex == SHADE && l->fragment == SHADE_COLOUR && !l->colors && (n == 3342 || n == 312 || n == 5976)) {
        if (n == 5976) return shown;  // of the braids
        const float *u = l->streams == 7 ? constants(b, SHADOW_CONSTANTS) : NULL;
        if (!u) return false;
        for (int k = 0; k < 2; k++) {  // other things have as many indices: these bones have to be there, unscaled
            const float *r = u + 12 * (n == 3342 ? k ? 92 : 34 : k ? 34 : 13), s = r[0] * r[0] + r[1] * r[1] + r[2] * r[2];
            if (!(s > .9f && s < 1.03f)) return false;
        }
        return n == 312 || with_theirs(b, g_at_shade, l->culls ? 2 * g_indices : 0, solid(g_bare_there) * (l->culls ? 2 : 1));
    }
    return false;
}
