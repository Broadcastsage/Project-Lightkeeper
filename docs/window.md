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
