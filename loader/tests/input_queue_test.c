// The engine stops reading its input for a while (a loading screen) and the player goes on: when it reads again,
// nothing may be held that the player has let go. Only the file descriptors, the looper and the gamepads are mocked.
#include "../src/input.c"

int g_log_level;
bool g_window_mouse;
void log_msg(int level, const char *tag, const char *fmt, ...) {}
void window_size(int *w, int *h) { *w = 1280; *h = 720; }
void *window_hwnd(void) { return NULL; }
bool gamepad_connect(int pad) { return false; }
void gamepad_disconnect(int pad) {}
static int signals;  // the count that the eventfd holds
int shim_eventfd_create(unsigned init, int flags) { return 1; }
int64_t shim_fd_read(int fd, void *buf, size_t n) { signals--; return 8; }
int64_t shim_fd_write(int fd, const void *buf, size_t n) { signals++; return 8; }
int android_looper_add_fd(void *l, int fd, int ident, void *cb, void *data) { return 1; }
int android_looper_remove_fd(void *l, int fd) { return 1; }

#define CHECK(e) do { if (!(e)) { printf("failed line %d: %s\n", __LINE__, #e); return 1; } } while (0)

int main(void) {
    in_event *e;
    g_queue_live = 1;

    // A drag with the mouse as a finger: 2000 movements, two seconds of an ordinary mouse.
    input_touch(0, 10, 10);
    for (int i = 0; i < 2000; i++) input_touch(2, 11 + i, 12);
    input_touch(1, 2010, 12);
    CHECK(!sh_AInputQueue_getEvent(&g_queue, &e) && e->action == 0 && e->x[0] == 10);
    free(e);
    CHECK(!sh_AInputQueue_getEvent(&g_queue, &e) && e->action == 2 && e->x[0] == 2010);
    free(e);
    CHECK(!sh_AInputQueue_getEvent(&g_queue, &e) && e->action == 1 && e->x[0] == 2010);
    free(e);
    CHECK(!g_queue.head && !g_queue.pending && !signals);

    // A key that is held repeats until the queue is full: its release must still arrive.
    input_key(51, true, 0);
    for (int i = 1; i < 2000; i++) input_key(51, true, i);
    input_key(51, false, 0);
    bool held = false;
    while (g_queue.head) {
        CHECK(!sh_AInputQueue_getEvent(&g_queue, &e));
        held = e->action == 0;
        free(e);
    }
    CHECK(!held && !g_queue.pending && !signals);

    // A second finger taps while the first one drags and the queue is full: both events of the tap, or none.
    input_touch(0, 10, 10);
    for (int i = 0; i < 2000; i++) input_key(51, true, i);
    finger(2, 0, 50, 60);
    finger(2, 1, 50, 60);
    input_touch(1, 10, 10);
    input_key(51, false, 0);
    int down = 0, most = 0;
    while (g_queue.head) {
        CHECK(!sh_AInputQueue_getEvent(&g_queue, &e));
        if (e->type == 2) {
            int action = e->action & 0xff;
            if (action == 0 || action == 5) down++;
            CHECK(e->npointers == down);
            if (action == 1 || action == 6) down--;
            if (e->npointers > most) most = e->npointers;
        }
        free(e);
    }
    CHECK(!down && most == 2 && !g_queue.pending && !signals);

    printf("ok\n");
    return 0;
}
