# Window handling

The loader starts in a resizable 1280x720 window by default. `--width` and `--height` select a
different initial client size, while `--fullscreen` starts in borderless fullscreen on the current
monitor. Alt+Enter switches between the saved window placement and borderless fullscreen.

The process uses per-monitor DPI awareness v2. A DPI change applies Windows' suggested window
rectangle, keeping the client area sharp when the window moves between monitors.

On a non-zero client-size change, `window.c` updates the dimensions returned by
`ANativeWindow_getWidth` and `ANativeWindow_getHeight`; minimized windows retain the last usable
size. The activity thread then delivers `onNativeWindowResized`. The Vulkan bridge reports an old
swapchain as `VK_ERROR_OUT_OF_DATE_KHR` when its extent differs from the current client area, and
uses the new client extent when the engine creates its replacement swapchain.

## Drawing at another size than that of the window

`--draw-size WxH` (from 320x180 to 7680x4320) makes the game draw at that size, and fits the picture to the window: 4K on
a screen of 1920x1080 for a sharper picture, or less than the screen has for a lighter one. If the shape is another one there are
black bars. Without `--width` and `--height` the window gets the shape of the picture, as large as fits on the screen.

- A swapchain of Windows always has the size of the window. So `vk_draw_size.c` gives the game images of its own as those
  of the swapchain, and at every present copies the picture into the real image, with a linear filter: at exactly half
  the size (4K to 1080p) every pixel is the average of four.
- `ANativeWindow_getWidth` and `_getHeight` and the surface tell the game the size that it draws. Touches, the mouse and
  the wheel are changed from the window to the picture (`in_game` in `window.c`). `--tap` counts in the picture, and
  `--capture-frame` saves it, before it is made smaller.
- The modes of `--upscale` are a part of this size: `fsr3-quality` at 3840x2160 draws the world at 2560x1440.
- With the same size as the window nothing is copied, as before.

`loader/tests/draw_size_test.c` runs this code on the real driver with a hidden window, without the game: it draws a pattern
and reads what is shown, with larger, smaller and other shapes, and counts what Vulkan's validation layer says (it needs the
SDK's layer):

```powershell
cmake --build build/loader --target draw_size_test
.\build\loader\draw_size_test.exe
```

2026-12-25, RX 5700 XT: all right, no complaints. Not tried in the game yet.

## Playing the touch controls with a keyboard

With `--touch-keys` some keys are fingers on the game's touch buttons, each its own finger, so one can walk, turn (drag
with the mouse), jump and shoot at the same time. It is a stopgap until the game's own PC controls (`--mouse`, see `mouse.md`) are
tested on every client. The two options exclude each other.

| Key | Button |
|---|---|
| W A S D | the stick |
| Space (again in the air: double jump) | jump |
| E | fire |
| F | melee |
| R | reload |
| Q | the other weapon |
| 1, 2 | abilities |
| X | super |

While a text field of the game is open, all keys type there (`docs/text_input.md`).

The buttons are at their default places; if you move them in the game's settings, the keys miss them.

For tests, the window message `WM_APP + 64` captures the next frame into `runtime\`, like `--capture-frame`.
