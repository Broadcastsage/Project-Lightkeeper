# Checking Wwise playback

Use `--log-level 3` and look for `audio stats` in the local loader log. Each OpenSL ES player
reports roughly every five seconds. The diagnostics store counts and a peak value, no audio.

- `submitted` counts buffers accepted by the loader. `completed` counts drained buffers outside
  resets. `queued` is the current queue depth. Check for the no-device warning first because
  the fallback also drains buffers, without sending sound to Windows.
- `empty` counts transitions to an empty queue during playback before the refill callback.
  A callback can refill immediately, so this counter alone cannot prove audible glitches.
- `starved` counts the times the device ran out of sound that the game should have delivered. This is audible.
- `opened` counts the opened devices: more than 1 means that the default device changed or was lost.
- `peak16` is the largest absolute signed 16-bit sample since the previous report, from 0 to
  32768. Other formats report -1. All counts except queue depth are cumulative per player.

## Title screen on client 1.0.55905540

The 30-second offline launcher test presented a frame without starting a player. With the local
emulator, Wwise opened a 48 kHz stereo 16-bit PCM player about 13 seconds into a 90-second run.
A scripted tap at 40 seconds started login. The five-second interval containing the tap peaked
at 10339. Gate login remained blocked by issue #1.

All 15 intervals had nonzero peaks. At 88.2 seconds the player had submitted 3519 buffers,
completed 3515 and retained four. The queue never drained completely, Windows reported no
write errors and the silent fallback was inactive. This confirms delivery to waveOut.
Speaker output and sound quality still require a listening test.

These numbers are from the `waveOut` backend, which WASAPI replaced on 2026-12-24.

## The way to Windows: WASAPI

`audio_sl.c` is the OpenSL ES side (the queue of buffers, play states, the game's callback), `audio_out.c` the
Windows side: a shared-mode, event-driven WASAPI stream. Windows signals each period (10 ms), the thread of the
player fills what is free in the device buffer, and Windows converts the format to that of its mixer.

- The refill callback comes when the device has taken a buffer completely, not when it has been played. The
  difference is at most the device buffer (22 ms at 48 kHz on the PC where this was written).
- When another device becomes the default, or the current one disappears, the player opens the new default and goes
  on with the next sample of the queue. What the old device still held is lost.
- Without a device the buffers are consumed in real time, silently, and the player looks for a device every second.
  Before, it stayed silent until the game was restarted, and a removed device that kept its buffers without
  reporting an error would have stopped the game's mixer. The thread now looks at the device at least every 100 ms.
- A device that fails right after it was opened is tried again after a second, not in a loop.
- Only the player's thread uses the device. It runs with the "Audio" priority of Windows (MMCSS).

The sound of the videos (`video_player.c`) still goes to `waveOut`, without its volume control ([login_video.md](login_video.md)).

## Tests

`loader/tests/audio_test.c` runs the player against a pretended device: real-time pace, every sample once and in
order, pause, stop, another default device, no device, a device that always fails. It makes no sound and needs no
game files:

```powershell
clang loader/tests/audio_test.c -lole32 -o build/audio_test.exe
.\build\audio_test.exe
```

`drloader --test-audio` plays a tone on the real device.

In the game (client 1.3.61482375 with the emulator, 2026-12-24): 75 seconds of sound up to and in Haven, 3519 buffers,
`starved=0`, `empty=0`, one device opened. It sounds right to the ear.

Not tested yet: a real change of device while the game plays, and how the delay compares with `waveOut`.
