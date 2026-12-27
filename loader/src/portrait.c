// Osiris' portrait, from the player's own osiris/portrait.dat (tools/osiris_mod.py makes it). See docs/osiris.md.
//
// The game has none for him, and finds a picture only by the names in its own index. So the server gives him the names of four pictures
// that nothing in the game shows any more (server/osiris.py), and here they are recognised on their way to the GPU, as the logo is.
#include "portrait.h"
#include "common.h"
#include "title_logo.h"
#include <windows.h>
#include <stdio.h>
#include <string.h>

enum { BIG = 148, SMALL = 52, BIG_BYTES = BIG * BIG, SMALL_BYTES = SMALL * SMALL };  // BC7: a byte for each texel
// In the order of the file, after its 4 letters
static const struct { uint64_t hash; uint32_t side; const char *what; } g_game[] = {
    { 0x68477217b257dd5c, BIG, "role_head_centurion" },
    { 0x430c5e29db8f124a, BIG, "role_h403" },
    { 0x82a243fba1d97ae1, BIG, "role_h402" },
    { 0xe4ed15cb7cc3c8c1, SMALL, "icon_creation_305" },
};
static uint8_t g_file[4 + 3 * BIG_BYTES + SMALL_BYTES + 1];  // one more, to see that the file ends

static BOOL CALLBACK start(PINIT_ONCE o, PVOID p, PVOID *c) {
    char path[MAX_PATH * 2];
    snprintf(path, sizeof path, "%s\\osiris\\portrait.dat", g_opt.data_root);
    FILE *f = fopen(path, "rb");
    if (!f) return TRUE;
    *(bool *)p = fread(g_file, 1, sizeof g_file, f) == sizeof g_file - 1 && !memcmp(g_file, "OPT1", 4);
    fclose(f);
    if (!*(bool *)p) LOGW("portrait: %s is not one", path);
    return TRUE;
}
static bool ready(void) {
    static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
    static bool on;
    InitOnceExecuteOnce(&once, start, &on, NULL);
    return on;
}

size_t portrait_bytes(uint32_t w, uint32_t h) {
    return w == h && (w == BIG || w == SMALL) && ready() ? (size_t)w * w : 0;
}

bool portrait_draw(uint8_t *px, uint32_t w, uint32_t h) {
    size_t n = portrait_bytes(w, h);
    if (!n) return false;
    uint64_t have = picture_hash(px, n);
    const uint8_t *from = g_file + 4;
    for (size_t i = 0; i < sizeof g_game / sizeof *g_game; from += g_game[i].side * g_game[i].side, i++) {
        if (g_game[i].hash != have || g_game[i].side != w) continue;
        memcpy(px, from, n);
        LOGI("portrait: Osiris in the place of %s", g_game[i].what);
        return true;
    }
    return false;
}
