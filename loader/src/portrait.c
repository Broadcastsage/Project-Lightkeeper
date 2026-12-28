// Osiris' pictures, from the player's own osiris/portrait.dat (tools/osiris_mod.py makes it). See docs/osiris.md.
//
// The game has none for him, and finds a picture only by the names in its own index. So the server gives him the names of pictures
// that nothing in the game shows any more (server/osiris.py), and here they are recognised on their way to the GPU, as the logo is.
#include "portrait.h"
#include "common.h"
#include "title_logo.h"
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// In the order of the file, after its 4 letters
static const struct { uint64_t hash; uint32_t w, h; const char *what; } g_game[] = {
    { 0x68477217b257dd5c, 148, 148, "role_head_centurion" },
    { 0x430c5e29db8f124a, 148, 148, "role_h403" },
    { 0x82a243fba1d97ae1, 148, 148, "role_h402" },
    { 0xe4ed15cb7cc3c8c1, 52, 52, "icon_creation_305" },
    { 0x72572d7a7830f3e4, 2048, 2048, "bg_et_cs_wp_share" },
    { 0xffc12cafe5315b02, 632, 1080, "cloth_yx_h303_t1_0001_xl" },
    { 0x18f42c40f327b39d, 1476, 1916, "card_l_Donovan17" },
    { 0x535432e51973aaca, 804, 956, "bg_event_reappearday_book01" },
    { 0x51d47aaf623f96ff, 624, 1272, "bg_clan_create_flag" },
    { 0x3aa0b4d66d3a01cd, 956, 1140, "bg_event_roletopic_yx_h312" },
    { 0x5afd21642c14346d, 312, 480, "card_Ata" },
    { 0x861b4063c26526d3, 324, 332, "icon_battlepass_advanced" },
    { 0x03ff33fcec45a31d, 340, 168, "bg_event_tab09" },
    { 0x34c21531f72adebf, 1476, 1916, "card_l_Pandora7" },
};
enum { PICTURES = sizeof g_game / sizeof *g_game };
static uint8_t *g_file;
static size_t bytes_of(size_t i) { return (size_t)g_game[i].w * g_game[i].h; }  // BC7: a byte for each texel

static BOOL CALLBACK start(PINIT_ONCE o, PVOID p, PVOID *c) {
    char path[MAX_PATH * 2];
    snprintf(path, sizeof path, "%s\\osiris\\portrait.dat", g_opt.data_root);
    FILE *f = fopen(path, "rb");
    if (!f) return TRUE;
    size_t size = 4;
    for (size_t i = 0; i < PICTURES; i++) size += bytes_of(i);
    g_file = malloc(size + 1);  // one more, to see that the file ends
    *(bool *)p = g_file && fread(g_file, 1, size + 1, f) == size && !memcmp(g_file, "OPT6", 4);
    fclose(f);
    if (!*(bool *)p) LOGW("portrait: %s has not the pictures of OPT6", path);
    return TRUE;
}
static bool ready(void) {
    static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
    static bool on;
    InitOnceExecuteOnce(&once, start, &on, NULL);
    return on;
}

size_t portrait_bytes(uint32_t w, uint32_t h) {
    for (size_t i = 0; i < PICTURES; i++)
        if (g_game[i].w == w && g_game[i].h == h) return ready() ? bytes_of(i) : 0;
    return 0;
}

bool portrait_draw(uint8_t *px, uint32_t w, uint32_t h) {
    size_t n = portrait_bytes(w, h);
    if (!n) return false;
    uint64_t have = picture_hash(px, n);
    const uint8_t *from = g_file + 4;
    for (size_t i = 0; i < PICTURES; from += bytes_of(i), i++) {
        if (g_game[i].hash != have || g_game[i].w != w || g_game[i].h != h) continue;
        memcpy(px, from, n);
        LOGI("portrait: Osiris in the place of %s", g_game[i].what);
        return true;
    }
    return false;
}
