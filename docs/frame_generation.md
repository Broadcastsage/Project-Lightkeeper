# Frame generation (work in progress)

Nothing of this is in the loader yet. The idea: AMD's frame interpolation (FidelityFX SDK 1.1.4) makes a picture between two of the game,
and the loader presents both. AMD's own swapchain is not used, because it would take the place of the one that `vk_draw_size.c` and the repair
of failed acquires (`docs/window.md`) work with.

## How evenly the pictures come (`loader/tests/pace_test.cpp`)

2026-12-25, RX 5700 XT, screen of 120 Hz, a small window, FIFO as in the game, no interpolation: only plain colours, and time spent by the processor or the
card in place of a game. With "two", each frame is presented twice, one after the other on the same thread and queue. 4 s per line. The time of a
picture is that of the fence of the acquire that gets its image back.

**This is not quite the time on the screen.** Windows composes a small window, and lets go of a picture when it has taken it. One frame of 10 ms gave
10.1 ms between two, which a screen of 120 Hz cannot show. So the lines at the full rate tell that no picture was missing or late; the one below it only
tells when the pictures were handed over; and the delay lacks what Windows adds.

| Case | Made / shown a second | Time between two pictures, median and worst | From the start of a frame until it is taken |
|---|---|---|---|
| one, light | 121 / 121 | 8.3 / 8.6 ms | 33 ms |
| two, light, 3 images | 60 / 121 | 8.3 / 8.6 ms | 42 ms |
| two, light, 4 images | 61 / 121 | 8.3 / 8.6 ms | 50 ms |
| two, 14 ms of processor, 4 images | 60 / 121 | 8.3 / 8.5 ms | 50 ms |
| two, 6 to 14 ms, now and then 12 more, 4 images | 60 / 121 | 8.3 / 14.3 ms, 2 of 417 late | 50 ms |
| two, 20 ms of processor, 4 images | 49 / 98 | in pairs: 0.1 and 20 ms | 61 ms |

- FIFO alone keeps the pace while the game makes 60 frames a second or more: no thread and no second queue are needed. It also holds the
  game at half the rate of the screen.
- Below that the two pictures are handed over together, so they cannot be spread evenly. How it looks on the screen was not measured. Either it is off
  when a frame takes longer than two refreshes, or the second picture needs a thread that holds it back.
- 9 to 17 ms more delay than without, and 3 images are enough. It does not count the interpolation itself, which is not measured yet.
- Not tested: full screen, the real load of the game, other screens.

```powershell
cmake --build build/loader --target pace_test
.\build\loader\pace_test.exe
```
