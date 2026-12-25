# DLSS (NVIDIA) as an upscaler: a test

`--upscale dlss-quality`, `dlss-balanced`, `dlss-performance` and `dlss-native` (DLAA: nothing is scaled, only smooth edges). For RTX cards only.
Off by default, and **not in a normal build**: the loader has these modes only if it is built with your own copy of NVIDIA's SDK.
Super Resolution only, without NVIDIA's frame generation. The loader's own (`docs/frame_generation.md`) gets the same pictures from DLSS as from FSR 3.1,
but nobody has seen the two together yet (below).

## Why it is not in the normal build

- NVIDIA's license does not allow using the SDK in a way that puts it under a license like ours (AGPL-3.0), so nothing of NVIDIA is in the
  repository: no header, no library, no `nvngx_dlss.dll`. `loader/dlss/` is code of our own that calls the SDK.
- For the same reason a loader built with DLSS is **for your own PC. Do not pass it on.** This is our reading, not legal advice.
- FSR 3.1 needs none of this and runs on any card.

## Build it for yourself

1. Read [NVIDIA's license](https://github.com/NVIDIA/DLSS/blob/main/LICENSE.txt). Whoever uses the SDK accepts it.
2. Get the SDK from <https://github.com/NVIDIA/DLSS>, outside of the repository. Only `include/`, `lib/Windows_x86_64/x64/nvsdk_ngx_d.lib` and
   `lib/Windows_x86_64/rel/nvngx_dlss.dll` are needed (about 65 MB). Tried with 310.9.16.
3. Configure and build:

```powershell
. .\toolchain\env.ps1
cmake -S loader -B build\loader -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DDLSS_SDK=C:/path/to/DLSS
cmake --build build\loader
.\loader\run.ps1 --server 47000 --fullscreen --upscale dlss-quality
```

The build puts `nvngx_dlss.dll` beside `drloader.exe`, where it is looked for. The launcher finds the mode in the loader and offers DLSS by itself.
`-DDLSS_SDK=` (empty) builds without it again.

## How it works

DLSS wants the same things as FSR 3.1, which `fsr3_game.c` already makes from the engine's temporal scaler (`docs/fsr3.md`): colour after tone
mapping, depth with near = 1, vectors in pixels ("was minus is") and the jitter. So everything up to the scaler is shared, and only one call is another.

- `loader/dlss/dlss_vk.cpp` starts NVIDIA's library (NGX), asks which Vulkan extensions it needs, makes the scaler for a size and records it.
- The extensions are added when the game makes its device. On the RTX 3070 Laptop: `VK_NVX_binary_import`, `VK_NVX_image_view_handle`,
  `VK_KHR_buffer_device_address` and `VK_KHR_push_descriptor`.
- The scaler is made in the first frame that uses it, because that needs a command buffer outside a render pass.
- NVIDIA's own log is turned off. Its project id is a GUID made up for this project.
- `--sharpen` does nothing here: the SDK has no sharpening any more.
- If anything is missing (another card, an old driver, no DLL) or DLSS reports an error, FSR 3.1 takes its place and the log says why: `dlss: ...; FSR 3.1 takes its place`.
- With `--upscale-next`, start with a `dlss-*` mode: NVIDIA's library starts only then.

Found on the way, also for FSR 3.1: after two changes of the size right after each other the old scaler was never cleared away, and after 600 frames
FSR 3.1 was given up. Now frames without our scaler count as well.

## Tried with the game, 2026-12-25

RTX 3070 Laptop (driver 621.24), 1920x1080 window, client of 2026-12-22, local emulator, a test character standing in Haven, all in one run
with the same view. "Work" is the 3D load of the game times the clock of the GPU (a laptop changes its clock all the time, so the load alone says
nothing), median of 10 readings; two modes and "none" were measured twice.

| Mode | World to output | Work | Against no upscaler |
|---|---|---|---|
| none | 1920x1080 | 190, 208 | - |
| `dlss-quality` | 1280x720 to 1920x1080 | 256, 237 | about 24 % more |
| `dlss-balanced` | 1152x648 to 1920x1080 | 222 | about 12 % more |
| `dlss-performance` | 960x540 to 1632x918 (`docs/fsr3.md` says why) | 205 | about the same |
| `dlss-native` | 1920x1080 to 1920x1080 | 350 | about 76 % more |
| `fsr3-quality` | 1280x720 to 1920x1080 | 197, 181 | about 5 % less, within the error |
| `fsr3-native` | 1920x1080 to 1920x1080 | 334 | about 68 % more |

- **It works, and here it does not save anything.** Haven is light to draw and DLSS has a fixed cost, higher than that of FSR 3.1. The two readings of one mode are up to 9 %
  apart, so small differences mean nothing. All ran at 60 fps, more the game did not make in these runs. Higher resolutions and heavy fights may be another matter: not measured.
- Picture, standing: `dlss-quality` and `fsr3-quality` are hard to tell apart, with smoother edges than without an upscaler and a bit less fine detail in leaves
  and carvings. `dlss-native` has the cleanest picture of all. `dlss-performance` is visibly softer.
- While the camera turned (another run, one picture per mode, no `dlss-balanced`) no trails were seen behind the character. That is not a judgement of movement.
- No game reports, no crash. Changing between DLSS and FSR 3.1 while the game runs works (`--upscale-next`).
- SGSR, FSR 1 and all other modes were tried on this NVIDIA card too, except `sgsr-balanced` and the smaller two of FSR 1: no errors.
- With `--frame-generation` on a screen of 165 Hz: DLSS and FSR 3.1 run as before, and frame generation reports that it is ready, but it did not start,
  because the game made 60 frames a second there and it wants 72.
- `render_options_test` passes with and without `DR_DLSS`.

Not tried: other RTX cards, the way back to FSR 3.1 on a card without DLSS, full screen, fights and particles, starting it from the launcher's window, and `frame_dump_test` with this change.
