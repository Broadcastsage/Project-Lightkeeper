# FSR 3.1 (AMD) as an upscaler

State: `--upscale fsr3-quality` (off by default) works in the game, one run of 132 s. In that scene it **does not save GPU load**
(below). `fsr3-balanced` and `fsr3-performance` are only tested with a scene of our own. Upscaling only; frame generation is not included.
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
- With validation on, AMD's `luma_instability` pass names the format rgba8 for a texture that its own C++ makes as RGBA16F.
  `build_fsr3.py` compiles it with rgba16f; the pictures are the same on this GPU.
- The engine's scaler was run locally with the game's own shader (not in the repository). Its three blend settings were not read
  from the game, so nine combinations were tried; the range is what they gave. The ones that keep the picture calm are the
  blurry ones. It reads the new frame with a plain bilinear filter and does not take the jitter out, which fits the blur seen in
  the game.

## Finding the game's textures (`--dump-frame SEC`, `loader/src/frame_dump.c`)

Seen in the runs of 2026-12-25 (`EnableTemporalUpsampling`, SMAA off): the engine's temporal scaler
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

- The scaler is known by the names in its shader; images, views, passes and descriptor sets are followed from their creation
  (`vk_follow.c`, shared with `fsr3_game.c`). Render targets are made with "can be copied" added, only with these options.
- After SEC seconds (repeatable, up to 4 times) it copies these pictures of three frames in a row to `runtime/frames`. They are
  pictures of the game: they stay on the user's computer.
- `python -I tools/check_vectors.py runtime/frames/0.json` looks every pixel up in the frame before it, with several readings of the
  vectors and the jitter (sign, axis, with or without the camera). The right reading gives the smallest difference. It also gives
  the angle of the lens and the near and far planes, which FSR 3.1 asks for. The camera must be moving.
- `loader/tests/frame_dump_test.cpp` draws our scene with the same passes and checks all of it without the game
  (`--target frame_dump_test`): the tool finds the right reading, 60 degrees, near 0.1 and far 500, as drawn, and Vulkan's
  validation layer has no complaints.

### Read from the game (2026-12-25, `ScreenScale=0.6667`, two times three frames in a row, the player running)

- The vectors, the jitter and the camera read as in the table in the four pairs of frames: the tool says OK. The vectors of
  objects are the whole movement (camera included), in texture coordinates, was minus is, without jitter.
- The distance goes along the view and is 1 at the far plane: 1500 units. Near is 0.04, the angle 62.5 degrees.
- Moving objects cover 7.5 to 8.3 % of the pixels. The rest has the value 10.
- The engine's blend settings: 0.999 and 0.001, and 0.671 for the still picture.
- `TAASamples` is 4. The type `ETAASamples` also has `8X` and `16X`.
- No image can be written by compute shaders. The output alternates between two images, B10G11R11 like the colour.

## In the game (`loader/src/fsr3_game.c`)

| Mode | Scale | At 1920x1080 | Tested in the game |
|---|---|---|---|
| `fsr3-quality` | 0.6667 | 1280x720 | yes, one run |
| `fsr3-balanced` | 0.6 | 1152x648 | no |
| `fsr3-performance` | 0.5 | 960x540 | no |

A mode sets `EnableTSAA`, `EnableTemporalUpsampling` and `EnableVBuffer` on, `EnableSMAA` and `EnableSGSR` off, `JitterOffset` 0.25 and
`TAASamples` 16X, so the engine makes everything for its temporal scaler. Then, per frame:

1. After the pass of the vectors, they are copied: the engine may use that image for something else later.
2. The scaler's one draw is left out.
3. When its pass ends, `fsr3_inputs.comp` joins the vectors of the camera and of objects, and makes depth with near = 1 from the distance.
4. FSR 3.1 runs, into an image of our own, which is copied to the pass's target. The HUD is drawn later, at full size, as before.
5. What the engine had bound for compute is bound again.

`--sharpen` adds RCAS at 0.5. The history is dropped at the start, after half a second without a frame, and when the camera jumps
more than 10 units.

The jitter must be known when the commands are recorded, so the constants are read where the game has them mapped. That they were
already complete then is checked: for the first 300 frames the GPU copies the jitter that it really gets, and it is compared 16 frames
later. In the run with the game all of them were right.

### When something does not fit

- One frame (sizes, an image or constants that are not as expected): the engine's own scaler draws it.
- From the start or for good: `EnableTSAA`, `EnableTemporalUpsampling` and `EnableVBuffer` go off, `EnableSMAA` and `EnableSGSR` on, and FSR 1 scales
  from the same size (`docs/upscaling.md`). The log says `fsr3: ...; going over to FSR 1`. The reasons: the GPU lacks the storage
  formats, FSR 3.1 cannot be made or reports an error, the engine's scaler does not fit for 600 frames, the constants change after
  being read 5 times, or the loader was built without a C++ compiler.
- Not noticed: a client whose temporal scaler has other names. Then the engine's own scaler stays.

### Tested without the game

- `frame_dump_test` with `FSR3=1`: our scene through all of it, at the three sizes, no complaint of the validation layer. With `FSR3=late`
  the constants change after the draw, and it goes over to FSR 1. `render_options_test` checks the options of both ways.
- `REPLAY=FILE`: the frames saved from the game, back and forth, 40 frames, so that the history fills. Edges and fine detail are cleaner than
  with the engine's scaler, and less jagged than with FSR 1 on the same frames. Those frames have no SMAA, so this is worse for FSR 1
  than the game is. In the frames in their real order the player is clean; backwards the vectors of objects are only approximate.

### Run with the game, 2026-12-25

`fsr3-quality`, RX 5700 XT, 1920x1080 at 120 Hz, the same taps, save and walk as the runs in `docs/upscaling.md`.

| Run | Load standing / running | Frames per second |
|---|---|---|
| normal, 1920x1080 | 25.0 % / 24.3 % | 120 (the limit) |
| SGSR | 16.2 % / 16.1 % | 120 |
| FSR 1 | 17.3 % / 17.5 % | 120 |
| FSR 3.1 | 26.0 % / 26.3 % (averages) | 120 |

- FSR 3.1 stayed from the first frame of the world (35.9 s) to the end: no frame left to the engine's scaler, no error, no game
  report. All seven options were accepted, `TAASamples` 16X too. The only frames over 40 ms after loading are the five captures.
- **The load is that of drawing at 1920x1080.** Compared with FSR 1 it is about 9 points more, some 0.7 ms at 120 fps, as measured in our
  own program. That cost is fixed, and Haven is light to draw. A heavier scene, or a higher resolution, may still gain; not measured.
  The clock of the GPU was not recorded.
- Standing: the smoothest edges of the three scalers and natural hair, more detail in leaves and flowers than FSR 1, without SGSR's
  steps and blotches. Softer than SGSR and than the normal picture, which is still the best. The thin lines on the far stairs are lost
  in all three.
- Running: no trails behind the player in two times three frames in a row nor in two captures. The walk does not end at the same place in
  every run, so the running pictures are not of the same view, and there is none with FSR 1.
- The HUD is as sharp as without scaling. The pond and the waterfall look normal in one picture; their movement was not judged.
- Not seen: particles, combat, menus over the world, teleports, and the change of scene itself (the first capture is 4 s after it).
