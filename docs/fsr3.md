# FSR 3.1 (AMD) as an upscaler

State: works in a program of our own. **Not connected to the game yet.** Upscaling only; frame generation is not included.
Why FSR 3.1 and what the engine offers: `docs/upscaling.md`.

## What is here

- `loader/fsr3/amd/`: AMD's code from the FidelityFX SDK 1.1.4 (MIT, `NOTICE.md`), only the files the upscaler needs.
- `loader/fsr3/fsr3_vk.cpp`, `fsr3_vk.h`: a small Vulkan backend of our own under AMD's `ffx_fsr3upscaler.cpp`. AMD's backend serves
  all its effects and wants its own shader compiler; ours has the few things this effect uses. It works on a device that
  belongs to somebody else (the game's).
- `loader/shaders/build_fsr3.py`: compiles AMD's nine passes with `glslc`, checks them with `spirv-val` and writes
  `loader/fsr3/fsr3_spv.h` with the bindings by name. One variant: colour after tone mapping, depth with near = 1, vectors at
  the size of the world and without jitter.
- `loader/tests/fsr3_test.cpp`, `fsr3_scene.comp`: the test below. `cmake --build build/loader --target fsr3_test`.

## Conventions, checked with the test

- Jitter in pixels of the world: the point seen at the centre of pixel p is `p + 0.5 - jitter`. With the sign turned: -6 dB.
- Vectors are "where it was minus where it is". With the sign turned -5 dB in movement, without vectors -7 dB.
- A new scene needs `reset`.

## Measured without the game

RX 5700 XT, 1280x720 to 1920x1080, 160 frames of a scene of our own (thin wires, a fence, leaves, bricks, a turning fan, a moving
ball), against the same scene at 1920x1080 with 64 samples per pixel. PSNR in dB, average of the last 16 frames of each part.
"4x" means that the 1280x720 picture had 4 samples per pixel, which is better than the game's SMAA: the best case for scalers
that see one frame only.

| Scaler | Still | Camera moves | Only objects move | GPU time |
|---|---|---|---|---|
| drawn at 1920x1080, no antialiasing | 30.4 | 30.3 | 30.3 | - |
| SGSR | 26.3 | 26.2 | 26.2 | 0.06 ms |
| SGSR, 4x | 28.0 | 27.9 | 27.9 | 0.06 ms |
| FSR 1 (EASU) | 27.4 | 27.2 | 27.2 | 0.17 ms |
| FSR 1 (EASU), 4x | 29.0 | 29.0 | 29.0 | 0.17 ms |
| the engine's temporal scaler | 19.8 to 28.2 | 21.8 to 26.9 | 21.8 to 27.5 | 0.15 ms |
| FSR 3.1 | 32.5 | 28.9 | 30.8 | 0.88 ms |
| FSR 3.1 with sharpening 0.5 | **33.2** | **29.2** | **31.3** | 0.95 ms |
| FSR 3.1 with the game's 4 jitter positions | 31.1 | 28.8 | 30.3 | 0.88 ms |

- The gain is large in a still picture and small while the whole picture moves: there it is level with FSR 1 on a perfectly
  smoothed input, and about 1.7 dB better than FSR 1 on the same input.
- FSR 3.1 costs about 0.7 ms more than FSR 1. At 120 fps a frame has 8.3 ms.
- AMD recommends 18 jitter positions at this scale; the game has 4. That costs about 1.4 dB in a still picture, less in movement.
- The engine's scaler was run locally with the game's own shader (not in the repository). Its three blend settings were not read
  from the game, so nine combinations were tried; the range is what they gave. The ones that keep the picture calm are the
  blurry ones. It reads the new frame with a plain bilinear filter and does not take the jitter out, which fits the blur seen in
  the game.

## Finding the game's textures (`--dump-frame SEC`, `loader/src/frame_dump.c`)

**Not run with the game yet.** Seen in the runs of 2026-12-25 (`EnableTemporalUpsampling`, SMAA off): the engine's temporal scaler
is one draw at 1920x1080 right after tone mapping, and the vectors have a pass of their own at 1280x720 (R16G16F and D32S8) that
only moving objects write. So everything FSR 3.1 needs can be found from these two passes:

| Needed | Where |
|---|---|
| colour | the scaler's set 1, binding 1 (`sScreenSampler`) |
| depth, near = 1 | the depth attachment of the pass of the vectors |
| vectors of objects | the first attachment of that pass; 9 or more means "not a moving object" |
| vectors of the camera | from the scaler's constants: `CameraPos`, `vWBasisX/Y/Z`, `lastViewProjTex` and binding 4, the distance |
| jitter | the constants, `cJitterSamples` |
| output | the first attachment of the scaler's pass |

- The scaler is known by the names in its shader; images, views, passes and descriptor sets are followed from their creation. No
  memory of the game is read or changed. Render targets are made with "can be copied" added, only with this option.
- After SEC seconds (repeatable, up to 4 times) it copies these pictures of three frames in a row to `runtime/frames`. They are
  pictures of the game: they stay on the user's computer.
- `python tools/check_vectors.py runtime/frames/0.json` looks every pixel up in the frame before it, with several readings of the
  vectors and the jitter (sign, axis, with or without the camera). The right reading gives the smallest difference. It also gives
  the angle of the lens and the near and far planes, which FSR 3.1 asks for. The camera must be moving.
- `loader/tests/frame_dump_test.cpp` draws our scene with the same passes and checks all of it without the game
  (`--target frame_dump_test`): the tool finds the right reading, 60 degrees, near 0.1 and far 500, as drawn, and Vulkan's
  validation layer has no complaints.

Next: one run with the game for these frames, then the pass that joins both kinds of vectors, then FSR 3.1 in the place of the
engine's scaler. The output needs "can be written by compute shaders" when it is made, or a copy.
