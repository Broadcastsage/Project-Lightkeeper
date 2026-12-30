# AMD's driver faults while it builds a pipeline

On a Radeon RX 9060 XT the game ended in Haven after 160 seconds, with exit code 49374 (that is the loader's own, 0xC0DE, after a crash report). The fault is in the driver, on
one of the engine's threads that build pipelines:

```
==== exception 0xc0000005 at amdvlk64.dll+0x11fda8d
  read address 0x8
```

A player with a Radeon RX 7600 had the same fault, at the same place of the same driver (26.12.1), while the launcher prepared the game.

The loader cannot mend the driver. `loader/src/driver_guard.c` does what keeps the game going, and only on AMD cards (vendor 0x1002):

1. The driver is asked for its older shader compiler, with `AMD_ENABLE_LLPC=0` for this process only. LLPC, the new one, is the one that faults in the reports for RDNA 4.
   It has to be set before `vulkan-1.dll` is loaded, so it is set on every computer; other drivers do not know it. A value that is there already is kept.
2. Pipelines are built one at a time. Several at once are known to fault on the same cards. Those of the loader itself (FSR 3.1, frame generation, `own_body.c`) take their turn too:
   they get the calls from `guard_gdpa`.
3. What an earlier run left in the game's pipeline cache is not given to the driver: it may be the work of the other compiler. The first minutes can stutter more.
4. A fault while a pipeline is built is caught. Its shaders go to `runtime\driver_crash`, the log says which states it had, and the game gets a pipeline that draws nothing
   in its place. Something is invisible then, but the game goes on. What the driver held at that moment (memory, a lock) stays so. After 200 faults it is a crash as before.
   The loader's own pipelines get an error instead, and what needed them turns itself off.

A crash anywhere else is reported as always: the guard only takes faults outside the game's libraries, on a thread that is building a pipeline at that moment.

| Option | |
|---|---|
| `--no-driver-guard` | none of it |
| `--driver-guard` | 2 to 4 on other cards too |
| `--amd-llpc` | the choice of the compiler is left to the driver |

`guard_enter` and `guard_resume` are in assembly (`driver_guard_asm.S`): clang's `setjmp` does not bring the frame back on Windows, and that of the C runtime unwinds through the
driver.

The log says which compiler the driver has taken: `vulkan: driver "AMD proprietary driver" 26.12.1 (AMD proprietary shader compiler)`, or `(LLPC)`.

## Checked

- 2026-12-28 and 29, on that RX 9060 XT (driver 26.12.1): 2 h 18 min and 981,000 frames in one session, with no fault to catch. So 1 to 3 were enough there, and it is not known
  which of them it was.
- 2026-12-30, on an RX 5700 XT with the same driver: this card takes the older compiler by itself, and `AMD_ENABLE_LLPC` = 1 gives it LLPC. The fault did **not** come there, with either
  compiler and without the guard. So it is not known whether 1 changes anything on an RX 7600 or 9060 XT.
- `loader/tests/driver_guard_test.c`, with a stand-in for the driver: `cmake --build build/loader --target driver_guard_test`. It covers 4, which has not been needed in a game yet.
