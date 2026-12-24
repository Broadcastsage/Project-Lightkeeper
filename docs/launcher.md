# One program to play: `lightkeeper.exe`

`launcher/` is a small Rust program that replaces the two terminals. Start it with a double click: it starts the
server, waits until it is ready, starts the game, and stops the server when you close the game. It has no window of
its own; errors appear in a message box.

## Build

With Rust (`rustup`, the stable MSVC toolchain):

```powershell
cargo build --release --manifest-path launcher\Cargo.toml
```

The program is `launcher\target\release\lightkeeper.exe`. It looks for the project's folder upwards from where it is, so
it works anywhere inside it; from elsewhere, use `--root`. It has no dependencies besides the standard library.

It does not build the loader. After you change or update `loader/`, build it as before (`loader\run.ps1`, or
`cmake --build build\loader`).

## Options

| Option | What |
|---|---|
| `--root DIR` | the project's folder |
| `--port N` | the port of the server; without it 47000, or a free one if that is taken |
| `--check` | only look whether everything is there |
| `--no-dialogs` | errors go to the terminal and the log only |
| `--touch` | the mouse is a finger, as with `loader\run.ps1` |
| anything else | goes to `drloader`: `--fullscreen`, `--width 1920`, `--touch-keys`, ... |

Unlike `run.ps1`, it turns on the game's own mouse and keyboard controls (`--mouse`, see `mouse.md`), unless `--touch`
or `--touch-keys` is given. The `DRGATE_...` variables of its environment reach the server.

## How it works

- It needs `build\loader\drloader.exe`, the copy of the game in `dump\`, and a Python with `compression.zstd` (3.14):
  that of `tools\venv`, `py -3.14` or `python`, in this order. It lists all that is missing at once.
- `py.exe`, and the `python.exe` of a virtual environment, only start another process. The launcher asks for the real
  one (`sys._base_executable`), so that the process it stops is the server. The server only uses the standard library.
- The server opens its UDP port last, when its keys are ready. That is the sign that it is ready.
- Server and game are in a job object of Windows: they end with the launcher, also when it is killed. Stopping the
  server at any time is safe for the save, which is written to a second file that then replaces the first.
- Only one launcher runs at a time. It does not notice a game that was started by hand on the same `runtime\`.
- Its log is `runtime\launcher.log`, and the output of the server `runtime\server.out.txt`.

## Tests

`cargo test --manifest-path launcher\Cargo.toml` checks the options, the search for the folder and the choice of the
port. On 2026-12-24 the program ran with the real server and a stand-in for `drloader` that asks the server for its
key: normal end, an error of the game, a server that dies, a taken port, a second launcher, and a launcher that is
killed (no server stays behind). Not tested yet: the game itself started this way.
