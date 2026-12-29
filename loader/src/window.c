// The game window: a Win32 HWND owned by its own thread (message pump). It backs the ANativeWindow
// the engine receives, and the Vulkan bridge turns it into a VkSurfaceKHR.
#include "common.h"
#include <windows.h>
#include <windowsx.h>
#include <stdio.h>
#include <stdlib.h>

void render_upscale_change(void);
void input_touch(int action, float x, float y);
void input_scroll(float x, float y, float vscroll);
void input_key(int keycode, bool down, int repeat);
int input_keycode_from_vk(unsigned vk);
bool input_touch_key(unsigned vk, bool down);
bool text_input_active(void);
void text_input_char(uint32_t codepoint);
void text_input_key(unsigned vk);

static HWND g_hwnd;
static HANDLE g_ready;
static volatile LONG g_closed;
static volatile LONG g_cw, g_ch;
static volatile LONG g_resize_pending;
static int g_req_w = 1280, g_req_h = 720;
static int g_draw_w, g_draw_h;  // --draw-size: the size at which the game draws, whatever that of the window is
static bool g_fullscreen;
static WINDOWPLACEMENT g_windowed_placement = { sizeof g_windowed_placement };
static DWORD g_windowed_style;

static void set_fullscreen(HWND h, bool fullscreen) {
    if (fullscreen == g_fullscreen) return;
    if (fullscreen) {
        MONITORINFO mi = { sizeof mi };
        g_windowed_style = (DWORD)GetWindowLongPtrW(h, GWL_STYLE) | WS_VISIBLE;  // --fullscreen comes before the window is shown
        GetWindowPlacement(h, &g_windowed_placement);
        if (!IsWindowVisible(h)) g_windowed_placement.showCmd = SW_SHOWNORMAL;  // for the way back
        GetMonitorInfoW(MonitorFromWindow(h, MONITOR_DEFAULTTONEAREST), &mi);
        SetWindowLongPtrW(h, GWL_STYLE, GetWindowLongPtrW(h, GWL_STYLE) & ~WS_OVERLAPPEDWINDOW);
        SetWindowPos(h, HWND_TOP, mi.rcMonitor.left, mi.rcMonitor.top,
                     mi.rcMonitor.right - mi.rcMonitor.left, mi.rcMonitor.bottom - mi.rcMonitor.top,
                     SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
    } else {
        SetWindowLongPtrW(h, GWL_STYLE, g_windowed_style);
        SetWindowPlacement(h, &g_windowed_placement);
        SetWindowPos(h, NULL, 0, 0, 0, 0,
                     SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
    }
    g_fullscreen = fullscreen;
    LOGI("window: %s", fullscreen ? "borderless fullscreen" : "windowed");
}

bool window_draw_size(const char *spec) {
    int w, h, end = 0;
    if (sscanf(spec, "%dx%d%n", &w, &h, &end) != 2 || spec[end] || w < 320 || h < 180 || w > 7680 || h > 4320) return false;
    g_draw_w = w; g_draw_h = h;
    return true;
}
// Where the picture of the game is in a window of this size: all of it, or as large as fits, in the middle
void window_picture(int cw, int ch, int *x, int *y, int *w, int *h) {
    *w = cw; *h = ch;
    if (g_draw_w && abs(cw * g_draw_h - ch * g_draw_w) > max(g_draw_w, g_draw_h)) {  // more than one pixel off
        if ((int64_t)cw * g_draw_h > (int64_t)ch * g_draw_w) *w = MulDiv(ch, g_draw_w, g_draw_h);
        else *h = MulDiv(cw, g_draw_h, g_draw_w);
    }
    *x = (cw - *w) / 2; *y = (ch - *h) / 2;
}
typedef struct { float x, y; } place;
static place in_game(float x, float y) {  // from the window to the picture of the game
    int px, py, pw, ph;
    if (!g_draw_w || g_cw <= 0 || g_ch <= 0) return (place){ x, y };
    window_picture(g_cw, g_ch, &px, &py, &pw, &ph);
    return (place){ (x - px) * g_draw_w / pw, (y - py) * g_draw_h / ph };
}
static void touch_at(int action, LPARAM lp) {
    place p = in_game((float)GET_X_LPARAM(lp), (float)GET_Y_LPARAM(lp));
    input_touch(action, p.x, p.y);
}

// A key for the game: a finger on the touch control it stands for (--touch-keys), or the key itself.
static void game_key(unsigned vk, bool down, bool repeat) {
    if (!input_touch_key(vk, down)) input_key(input_keycode_from_vk(vk), down, repeat);
}

// ---- --mouse: a real mouse for the game's own PC controls, instead of a finger ----
bool g_window_mouse;
bool g_window_hidden;  // --hidden: the game runs as usual, but nobody sees its window
void input_mouse(int action, float x, float y, int buttons);
void input_mouse_relative(float dx, float dy, int buttons);
#define WM_LOCK_CURSOR (WM_APP + 1)
static bool g_locked;       // window thread only
static bool g_raw_mouse;    // WM_INPUT works: without it a captured cursor could not aim
static bool g_clipped;      // the clip of the cursor is ours; another program may have its own
static int g_mouse_held;    // buttons reported as held: 1 left, 2 right, 4 middle
static POINT g_mouse_at;

void window_lock_cursor(bool lock) { if (g_window_mouse && g_hwnd) PostMessageW(g_hwnd, WM_LOCK_CURSOR, lock, 0); }

static void clip_cursor(HWND h, bool on) {
    RECT r;
    if (!on || !GetClientRect(h, &r)) {
        if (g_clipped) ClipCursor(NULL);
        g_clipped = false;
        return;
    }
    MapWindowPoints(h, NULL, (POINT *)&r, 2);
    if (ClipCursor(&r)) g_clipped = true;
}

static void tell_mouse(int action) {
    place p = in_game((float)g_mouse_at.x, (float)g_mouse_at.y);
    input_mouse(action, p.x, p.y, g_mouse_held);
}

static void mouse_button(HWND h, int button, bool down) {
    if (down == !!(g_mouse_held & button)) return;
    if (down && !g_mouse_held) SetCapture(h);
    g_mouse_held ^= button;
    tell_mouse(down ? 11 : 12);
    if (!g_mouse_held) ReleaseCapture();
}

static bool mouse_message(HWND h, UINT msg, WPARAM wp, LPARAM lp, LRESULT *res) {
    *res = 0;
    switch (msg) {
    case WM_LBUTTONDOWN: case WM_RBUTTONDOWN: case WM_MBUTTONDOWN:
    case WM_LBUTTONUP: case WM_RBUTTONUP: case WM_MBUTTONUP:
        if (!g_locked) g_mouse_at = (POINT){ GET_X_LPARAM(lp), GET_Y_LPARAM(lp) };
        mouse_button(h, msg == WM_LBUTTONDOWN || msg == WM_LBUTTONUP ? 1 : msg == WM_RBUTTONDOWN || msg == WM_RBUTTONUP ? 2 : 4,
                     msg == WM_LBUTTONDOWN || msg == WM_RBUTTONDOWN || msg == WM_MBUTTONDOWN);
        return true;
    case WM_XBUTTONDOWN: case WM_XBUTTONUP: {
        // the side buttons: Android has them as the keys BACK and FORWARD, and the engine makes mouse buttons of these again
        static bool held[2];
        int side = GET_XBUTTON_WPARAM(wp) == XBUTTON2;
        bool down = msg == WM_XBUTTONDOWN;
        if (held[side] != down) input_key(side ? 125 : 4, held[side] = down, 0);
        *res = TRUE;
        return true;
    }
    case WM_MOUSEMOVE:
        if (g_locked) return true;  // WM_INPUT has the movement
        if (g_mouse_at.x == GET_X_LPARAM(lp) && g_mouse_at.y == GET_Y_LPARAM(lp)) return true;
        g_mouse_at = (POINT){ GET_X_LPARAM(lp), GET_Y_LPARAM(lp) };
        tell_mouse(g_mouse_held ? 2 : 7);
        return true;
    case WM_CAPTURECHANGED:
        for (int b = 1; b <= 4; b <<= 1) {
            if (!(g_mouse_held & b)) continue;
            g_mouse_held &= ~b;
            tell_mouse(12);
        }
        return true;
    case WM_INPUT: {
        RAWINPUT ri;
        UINT n = sizeof ri;
        if (g_locked && GetForegroundWindow() == h &&
            GetRawInputData((HRAWINPUT)lp, RID_INPUT, &ri, &n, sizeof(RAWINPUTHEADER)) != (UINT)-1 &&
            ri.header.dwType == RIM_TYPEMOUSE && !(ri.data.mouse.usFlags & MOUSE_MOVE_ABSOLUTE) &&
            (ri.data.mouse.lLastX || ri.data.mouse.lLastY))
            input_mouse_relative((float)ri.data.mouse.lLastX, (float)ri.data.mouse.lLastY, g_mouse_held);
        return false;  // DefWindowProc frees the raw input
    }
    case WM_LOCK_CURSOR:
        if (g_locked == !!wp || (wp && !g_raw_mouse)) return true;
        g_locked = !!wp;
        LOGI("window: cursor %s", g_locked ? "captured by the game" : "released");
        clip_cursor(h, g_locked && GetForegroundWindow() == h);
        SetCursor(g_locked ? NULL : LoadCursorW(NULL, (LPCWSTR)IDC_ARROW));
        return true;
    case WM_SETCURSOR:
        if (!g_locked || LOWORD(lp) != HTCLIENT || GetForegroundWindow() != h) return false;
        SetCursor(NULL);
        *res = TRUE;
        return true;
    case WM_SETFOCUS:
        if (g_locked) clip_cursor(h, true);
        return false;
    case WM_WINDOWPOSCHANGED:  // moved, resized or fullscreen: the rectangle to stay in is another one
        if (g_locked && GetForegroundWindow() == h) clip_cursor(h, true);
        return false;
    case WM_KILLFOCUS: clip_cursor(h, false); if (g_mouse_held) ReleaseCapture(); return false;
    }
    return false;
}

static LRESULT CALLBACK wndproc(HWND h, UINT msg, WPARAM wp, LPARAM lp) {
    // A key belongs to the game or to the text field from its press to its release. WM_CHAR only names the
    // key by its scan code (0 = unknown, for example a character sent by another program).
    static bool game_down[256], game_scan[512];
    static uint32_t high;
    LRESULT res;
    if (g_window_mouse && mouse_message(h, msg, wp, lp, &res)) return res;
    switch (msg) {
    case WM_KILLFOCUS:
        high = 0;
        for (unsigned vk = 0; vk < 256; ++vk) {
            if (game_down[vk]) game_key(vk, false, false);
            game_down[vk] = false;
        }
        memset(game_scan, 0, sizeof game_scan);
        break;
    case WM_CHAR: {
        // TranslateMessage delivers UTF-16 code units to a Unicode window.
        uint32_t c = (uint16_t)wp, prev = high;
        high = 0;
        if (!text_input_active()) break;
        if (game_scan[lp >> 16 & 0x1ff]) return 0;  // held since before the field opened
        if (c >= 0xd800 && c <= 0xdbff) {
            high = c;
            return 0;
        }
        if (c >= 0xdc00 && c <= 0xdfff) {
            if (!prev) return 0;
            c = 0x10000 + ((prev - 0xd800) << 10) + (c - 0xdc00);
        }
        if (c >= 0x20 && (c < 0x7f || c >= 0xa0))
            for (unsigned n = LOWORD(lp); n; --n) text_input_char(c);
        return 0;
    }
    case WM_SIZE:
        if (wp == SIZE_MINIMIZED || !LOWORD(lp) || !HIWORD(lp)) return 0;  // keep the last real size
        InterlockedExchange(&g_cw, LOWORD(lp));
        InterlockedExchange(&g_ch, HIWORD(lp));
        InterlockedExchange(&g_resize_pending, 1);
        return 0;
    case WM_DPICHANGED:
        if (!g_fullscreen) {
            RECT *suggested = (RECT *)lp;
            SetWindowPos(h, NULL, suggested->left, suggested->top,
                         suggested->right - suggested->left, suggested->bottom - suggested->top,
                         SWP_NOZORDER | SWP_NOACTIVATE);
        }
        LOGI("window: DPI changed to %u", HIWORD(wp));
        return 0;
    case WM_CLOSE:
        LOGI("window: close requested");
        clip_cursor(h, false);
        InterlockedExchange(&g_closed, 1);
        return 0;
    case WM_APP + 66: { extern volatile LONG g_frame_generation_pause; g_frame_generation_pause ^= 1; return 0; }  // tests: --frame-generation off and on again
    case WM_APP + 65: render_upscale_change(); return 0;  // tests: --upscale-next
    case WM_APP + 64: {
        extern volatile LONG g_vk_capture_now;
        InterlockedExchange(&g_vk_capture_now, 1);
        return 0;
    }
    case WM_ERASEBKGND: {
        extern volatile LONG g_presents;
        if (!g_presents) break;  // black until the game's first picture, which takes some seconds
        return 1;  // Vulkan presents the whole client area
    }
    // ---- input (M4): the mouse is one finger on the touchscreen ----
    case WM_LBUTTONDOWN:
        SetCapture(h);
        touch_at(0, lp);
        return 0;
    case WM_MOUSEMOVE:
        if (wp & MK_LBUTTON) touch_at(2, lp);
        return 0;
    case WM_LBUTTONUP:
        touch_at(1, lp);
        ReleaseCapture();
        return 0;
    case WM_CAPTURECHANGED:
        input_touch(1, -1, -1);  // ignored unless a touch is active: lifts the finger if capture is lost
        return 0;
    case WM_MOUSEWHEEL: {
        POINT pt = { GET_X_LPARAM(lp), GET_Y_LPARAM(lp) };
        ScreenToClient(h, &pt);
        place p = in_game((float)pt.x, (float)pt.y);
        input_scroll(p.x, p.y, (float)GET_WHEEL_DELTA_WPARAM(wp) / WHEEL_DELTA);
        return 0;
    }
    case WM_SYSKEYDOWN:
        if (wp == VK_RETURN && !(lp & (1u << 30))) {
            set_fullscreen(h, !g_fullscreen);
            return 0;
        }
        // fall through
    case WM_KEYDOWN:
    case WM_KEYUP: case WM_SYSKEYUP: {
        bool down = msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN;
        if (wp == VK_F4 && (GetKeyState(VK_MENU) & 0x8000)) break;  // keep Alt+F4
        if (wp >= 256) break;
        bool repeat = down && (lp & (1 << 30));
        unsigned scan = lp >> 16 & 0x1ff;
        // A field may open or close between a key press and its release.
        if (down && text_input_active()) {
            high = 0;
            if (game_down[wp]) {
                if (repeat) return 0;
                game_key((unsigned)wp, false, false);  // a new press: its release was missed
                game_down[wp] = false;
            }
            game_scan[scan] = false;
            if (wp == VK_BACK || (!repeat && (wp == VK_RETURN || wp == VK_ESCAPE)))
                text_input_key((unsigned)wp);
            return 0;
        }
        if (!down) game_scan[scan] = false;
        if ((!down || repeat) && !game_down[wp]) return 0;
        game_down[wp] = down;
        if (scan) game_scan[scan] = down;
        game_key((unsigned)wp, down, repeat);
        return 0;
    }
    }
    return DefWindowProcW(h, msg, wp, lp);
}

typedef struct { int w, h; bool fullscreen; } win_args;

static DWORD WINAPI window_thread(void *p) {
    win_args *a = p;
    WNDCLASSEXW wc = { sizeof wc };
    wc.style = CS_HREDRAW | CS_VREDRAW;
    wc.lpfnWndProc = wndproc;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    wc.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH);
    wc.lpszClassName = L"DrLoaderWindow";
    RegisterClassExW(&wc);
    RECT r = { 0, 0, a->w, a->h };
    DWORD style = WS_OVERLAPPEDWINDOW;
    AdjustWindowRect(&r, style, FALSE);
    g_hwnd = CreateWindowExW(0, wc.lpszClassName, L"Destiny Rising (drloader)", style, CW_USEDEFAULT, CW_USEDEFAULT,
                             r.right - r.left, r.bottom - r.top, NULL, NULL, wc.hInstance, NULL);
    if (g_hwnd) {
        RECT c;
        GetClientRect(g_hwnd, &c);
        g_cw = c.right; g_ch = c.bottom;
        if (a->fullscreen && !g_window_hidden) set_fullscreen(g_hwnd, true);  // before it is seen, else it is small for a moment
        if (!g_window_hidden) {
            ShowWindow(g_hwnd, SW_SHOWNORMAL);  // the first call may follow STARTUPINFO (e.g. minimized)
            ShowWindow(g_hwnd, SW_SHOWNORMAL);
        }
        GetClientRect(g_hwnd, &c);
        g_cw = c.right; g_ch = c.bottom;
    }
    if (g_hwnd && g_window_mouse) {
        RAWINPUTDEVICE mouse = { 1, 2, 0, g_hwnd };  // generic desktop, mouse
        g_raw_mouse = RegisterRawInputDevices(&mouse, 1, sizeof mouse);
        if (!g_raw_mouse) LOGW("window: no raw mouse input (%lu), the cursor stays free", GetLastError());
    }
    SetEvent(g_ready);
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    return 0;
}

// Without --width and --height a picture of a size of its own gets a window of its shape, as large as fits on the screen
static void fit(int *w, int *h) {
    RECT work, frame = { 0 };
    *w = g_draw_w; *h = g_draw_h;
    AdjustWindowRect(&frame, WS_OVERLAPPEDWINDOW, FALSE);
    if (!SystemParametersInfoW(SPI_GETWORKAREA, 0, &work, 0)) return;
    int most_w = work.right - work.left - (frame.right - frame.left), most_h = work.bottom - work.top - (frame.bottom - frame.top);
    if (*w > most_w) { *h = MulDiv(*h, most_w, *w); *w = most_w; }
    if (*h > most_h) { *w = MulDiv(*w, most_h, *h); *h = most_h; }
}

bool window_open(int w, int h, bool fullscreen) {
    static win_args a;
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    if (g_draw_w && !w && !h) fit(&w, &h);
    if (w <= 0) w = 1280;
    if (h <= 0) h = 720;
    a.w = w; a.h = h; a.fullscreen = fullscreen;
    g_req_w = w; g_req_h = h;
    g_ready = CreateEventW(NULL, TRUE, FALSE, NULL);
    CloseHandle(CreateThread(NULL, 0, window_thread, &a, 0, NULL));
    WaitForSingleObject(g_ready, INFINITE);
    if (!g_hwnd) { LOGE("window: CreateWindow failed (%lu)", GetLastError()); return false; }
    LOGI("window: %dx%d client area, HWND %p", (int)g_cw, (int)g_ch, (void *)g_hwnd);
    return true;
}
void *window_hwnd(void) { return g_hwnd; }
void window_client_size(int *w, int *h) {
    *w = g_cw > 0 ? g_cw : g_req_w;
    *h = g_ch > 0 ? g_ch : g_req_h;
}
void window_size(int *w, int *h) {  // for the game: that of its picture
    window_client_size(w, h);
    if (g_draw_w) { *w = g_draw_w; *h = g_draw_h; }
}
bool window_closed(void) { return g_closed != 0; }
bool window_take_resize(void) { return InterlockedExchange(&g_resize_pending, 0) != 0; }
