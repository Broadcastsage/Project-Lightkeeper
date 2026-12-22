# Checking Wwise playback

Use `--log-level 3` and look for `audio stats` in the local loader log. Each OpenSL ES player
reports roughly every five seconds. The diagnostics store counts and a peak value, no audio.

- `submitted` counts buffers accepted by the loader. `completed` counts drained buffers outside
  resets. `queued` is the current queue depth. Check for the no-device warning first because
  the fallback also drains buffers, without sending sound to Windows.
- `empty` counts transitions to an empty queue during playback before the refill callback.
  A callback can refill immediately, so this counter alone cannot prove audible glitches.
- `errors` counts buffers with a waveOut preparation or write failure.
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
