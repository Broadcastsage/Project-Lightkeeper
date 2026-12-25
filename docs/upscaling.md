# Upscaling: `--upscale` and `--render-option`

Both are off by default; without them the loader does nothing new.

```powershell
.\loader\run.ps1 --server 47000 --fullscreen --upscale fsr1-quality
.\loader\run.ps1 --server 47000 --render-option ScreenScale=0.6667 --render-option EnableSGSR=on
```

`--upscale MODE` renders with fewer pixels and turns on the engine's own FSR 1 options. An unknown mode ends the loader
with an error that lists the modes.

| Mode | `ScreenScale` | At 1920x1080 |
|---|---|---|
| `fsr1-quality` | 0.6667 | 1280x720 |
| `fsr1-balanced` | 0.6 | 1152x648 |
| `fsr1-performance` | 0.5 | 960x540 |

`--render-option NAME=VALUE` (repeatable) sets any plain option of the engine's `RenderOptions`: a number, or `on`/`off`.
It is for tests. If a name is given twice, also through `--upscale`, the later one counts.

**State on 2026-12-25: not yet tried with the game.** The code compiles, and its test runs it against a stand-in engine.

## How the values get to the engine

Client 1.3.61482375, addresses in `libGame.so`.

- `MRender.SetRenderOption(name, value)` (`0x34ffbf0`) looks the name up in the description of `RenderOptions`
  (variable `0x81617a0`), makes text of the value with `__str__` and stores what the option's type reads from the text.
- The object is in the engine (variable `0x7ae0880`) at `+0xc0`. `ScreenScale` is one of its fields too, at `+0x14`.
- For each option the engine (`+0x7d0`) keeps a list of values with a priority and a tag, and the highest priority counts
  (`0x3500400`). `SetRenderOption` has priority 0. `SetRenderOptionByTag` (`0x34ff240`) gives its own, through
  `0x34ff630(manager, option, text, priority, tag)`, which needs no Python.
- The game's `RenderOption.py` sets its values again whenever a setting or the place changes. Ours has priority 255 and
  tag 250, so it should stay.

`render_options.c` finds that function by its code, not by its address. If the code is not there exactly once, it says so
and sets nothing. No code of the game is changed. The values go in on the main thread after the first picture, and the
log tells for each one:

```
render options: ScreenScale = 0.6667 accepted (float, was 1, now 0.6667)
render options: the engine has no option "..."
render options: the game changed ScreenScale; it no longer has the value 0.6667
```

"Accepted" means that the engine's object holds the value afterwards. It does not mean that something on the screen uses it.

## What the engine does with them

Read in the code, not seen running:

| Option | Offset | Who reads it |
|---|---|---|
| `ScreenScale` | `0x14` | several places, among them the last pass, `TextureToScreen` |
| `EnableMergeAMDFSRSharpen` | `0x158` | `0x5b914c0`, for the last pass. Needs `ScreenScale` below 1 and no SGSR. Turns on the shader variant `MergeFSRSharpen`, whose constant `fsrCon0` is the one of RCAS (sharpness 0.5) |
| `EnableSGSR` | `0x134` | the same function. Needs `ScreenScale` below 1. Snapdragon GSR, which scales and sharpens in one step; wins over the FSR sharpening |
| `EnableTemporalUpsampling` | `0x25a` | `0x2e6bcf0`, only if the option at `+0` is off; also the constants of the frame |
| `EnableAMDFSR`, `EnableAMDFSREASU`, `EnableAMDFSRSharpen` | `0x150`-`0x152` | nobody found |

- **The scaling half of FSR 1 (EASU) may not be reachable.** The last pass has the code for it (variant `FSR`,
  `fsrCon0` to `fsrCon3`), but its switch, `+0x32b` of the pass, is set to 0 when the pass is made and no other write to it
  was found. A search in the code can miss a write through a copied structure. If that is how it is, the `fsr1` modes are a
  smaller picture, scaled the plain way and sharpened with RCAS. They switch on the other three options as well, in case
  the engine does read them.
- `Screen.cache` of the user's copy has two shaders with `fsrCon0`, and none with `fsrCon1` (EASU) or `sgsrParam0` (SGSR).
  The variants that are missing there may be in the packages; if not, SGSR shows a wrong picture or nothing changes.
- If EASU is out of reach, the way left is our own FSR 1 pass in `vulkan.c`, before the picture is presented.

## Tests to do with the game

Up to 4 runs of 2 minutes. Each needs the consent of the owner of the PC. This PC reaches its limit of 120 fps in Haven at
1280x720, so frames per second alone would show no difference: run at 1920x1080 and note the load of the GPU.

Preparation, once:

1. Close the game and the emulator. A test copy needs `dump` and `toolchain` as links to the real ones; remove the links
   before deleting such a folder. Copy `runtime\external` and `runtime\gate_db.json` to the `runtime` of a test copy. Never
   test with the real save. Start the emulator from the test copy, with `DRGATE_DB` at the copied save.
2. Start the emulator again before each run with a fresh copy of the save, so that all runs begin at the same place.
3. Let the PC rest, with nothing else on the screen. The order below, one after another.

Common part of the command:

```powershell
.\loader\run.ps1 --server 47000 --fullscreen --run-seconds 120 --perf --capture-at 90 --capture-at 110
```

plus the taps that enter with the character. The measured runs of docs/performance.md tapped (640,620) at 1280x720 every 4 s
from 20 to 76 s; at 1920x1080 that is `--tap 20,960,930 --tap 24,960,930` and so on.

| | Added to the command | Question |
|---|---|---|
| 1 | nothing | the reference |
| 2 | `--upscale fsr1-quality` | are the options accepted, do they stay, and is there RCAS or full FSR 1 |
| 3 | `--render-option ScreenScale=0.6667 --render-option EnableTSAA=on --render-option EnableTemporalUpsampling=on` | does the temporal upsampling work, and are there trails while moving |
| 4 | `--render-option ScreenScale=0.6667 --render-option EnableSGSR=on` | is there a shader for SGSR, as an alternative to EASU |

During seconds 90 to 115 of each run, the load of the GPU:

```powershell
(Get-Counter '\GPU Engine(*engtype_3D)\Utilization Percentage' -SampleInterval 1 -MaxSamples 25).CounterSamples | Group-Object Timestamp | ForEach-Object { ($_.Group | Measure-Object CookedValue -Sum).Sum } | Measure-Object -Average
```

For each run keep: the `render options:` lines, the last `perf` lines, any `sdk: game report`, the two pictures and the load.
Compare the pictures at full size: edges, thin lines, text of the HUD (is it as sharp
as in run 1?). A run counts as good with no new errors, all options accepted and kept, and less load than run 1. Stop after run 2 if
`ScreenScale` is not accepted: the other two depend on it.

## Test without the game

`loader/tests/render_options_test.c` runs the real code against a stand-in engine: the command line, a missing or double
match of the code, unknown options, values that the scripts set again, and an engine that refuses. From the repository root:

```powershell
clang loader/tests/render_options_test.c -o build/render_options_test.exe
.\build\render_options_test.exe
```
