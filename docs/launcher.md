# One program to play: `lightkeeper.exe`

`launcher/` is a small Rust program that replaces the two terminals. A double click opens a window
with the options and the saves. **Play** starts the server, waits until it is ready, starts the game, and stops the
server when you close the game. Errors after that appear in a message box.

## The window

It is in Spanish if Windows is, and in English otherwise; **Settings** has the choice, which also counts for the error
messages. This is not the language of the game. What you choose is kept in `runtime\launcher.ini`.

There are five pages: **Play** (what is there and what is missing, and the button), **Saves**, **Graphics**, **Mods** and
**Settings**.

### The first start

While `dump\` lacks the game, **Play** asks for the player's own copy of it. The program neither has nor downloads it.

- **The APK** is copied to `dump\apk\base.apk`, and its x86_64 libraries are taken out into `dump\apk\lib\x86_64` with the
  `tar.exe` of Windows. An APK without them is refused. That of a phone, or the `base.apk` of a Google Play install, which
  is only a part, may lack them.
- **The data folder**, `Android\data\com.netease.g108na`, is about 20 GB, so it is not copied:
  `dump\data\com.netease.g108na` becomes a link (a junction) to it. The loader only reads there. The folder has to stay
  where it is; if it is gone, the program asks again. It has to be on a disk of this computer, and to hold patches
  (`files\LocalData\Patch\*.mpk`), so the game must have downloaded its files. A folder above it can be chosen too.

Nothing is deleted: what is in the way in `dump\` gets a name that ends in `.old1`, and the patch indexes that the game
wrote for other data go to `runtime\old-patch-indexes` (see `CONTRIBUTING.md`, 3.2). Settings can change the link, but
not a real folder in `dump\`. `tools\mumudump.py` is still the way for a game in MuMu Player.

### People, enemies and shops

The server reads them from the player's copy. While they are missing, the button of **Play** is **Prepare**: `tools\prepare.py`
starts the game by itself, without a window or sound (`--hidden`, `window.md`), enters Haven with a save of its own (`runtime\prepare\save.json`), has `tools\gamedata.py` read them, and does
it a second time with `DRGATE_LEVELS=1` for the places and the enemies. It takes about twenty minutes, the window shows how far it is, and
**Cancel** or closing the launcher ends its game and its server too. **Not now** plays without them: then Haven is empty and there is
no first mission.

After an update of the game, press **Check** in **Settings**. It compares the files with the copy of the game: if they are whole and of this version, it says so and the game
does not start; if some are missing, only what brings them is done; if the version is another one, all is made again. The new files take the
place of the old ones only when they are whole. If it is stopped or fails, the launcher says at which step, the old ones stay in use, and the next try goes on with what was finished. [prepare.md](prepare.md) has
the details, and which logs to look at.

To check exploration without starting the game, run `python -I tools/exploration_status.py` from the project root.
The same report appears in `runtime/prepare/gamedata3.txt` after the second pass. It counts each referenced script
once per destination, distinguishing missing files from invalid JSON or an invalid Entities section. A readable
level can still lack markers. The report checks quest and photo keys against their expected entity types and
lists scripts with mismatches. Matching markers do not guarantee that their prompts display correctly.
Missing or unreadable source tables make the counts incomplete.

Two things it cannot get, because the client loads them only when one opens their page: the decks of Shadowshaper Duels and the cards of
Mutated Shield. For those, open the page in the game and run `tools\gamedata.py`, which says what is missing.

While it loads the enemies, `drloader.log` has some `game report`: enemies far below the player show all their blows one after the other,
which they never do in a fight. That is only in this run.

### Settings and saves

- **Graphics:** the resolution, up to 1920x1080, 2K (2560x1440) and 4K (3840x2160), and full screen, which is a window
  without borders. The window and full screen each have their own resolution; full screen starts with that of the
  monitor. The game can draw more, or less, than the screen has: then the launcher passes `--draw-size` (see
  `window.md`), also for a window that would not fit. With a loader without that option only the sizes that fit can be
  chosen, and full screen has that of the monitor. Alt+Enter changes between both in the game, and keeps `--draw-size`.
- **Graphics, VSync:** on by default. Off passes `--no-vsync` (see `window.md`). Frame generation needs it, so with that the switch is grey and on, and
  the choice is kept for later. A loader without the option makes it grey too.
- **Graphics, upscaler:** none, FSR 3.1, FSR 1, SGSR or DLSS (`drloader --upscale MODE`). See below.
- **Graphics, frame generation:** off by default, and marked as experimental (`drloader --frame-generation`, see
  `frame_generation.md`). Only with FSR 3.1: with another upscaler it is grey, and the choice is kept but not passed on.
  The loader turns it on and off by itself while one plays; the page says between which frame rates, from the rate of the
  main monitor (`frame_gen_policy.h` has the limits), or that a monitor of less than 120 Hz is not enough. A loader
  without the option makes it grey too. `--frame-generation-always` is for tests, and not offered.
- **Controls:** the game's own mouse and keyboard controls (`--mouse`, see `mouse.md`), or its touch controls
  (`--touch-keys`, see `window.md`).
- **Saves:** you play with the selected one. You can make a new one, back up, delete and restore.

The main save is `runtime\gate_db.json`, the one that `drserver.py` uses by itself. The others are
`runtime\saves\NAME.json`; the server gets the chosen one in `DRGATE_DB`. Backups are
`runtime\saves\backups\NAME\TIME.json` (`gate_db` for the main one). The window never removes a save: **Delete** moves
it to the backups, and **Restore** first moves there what the save has now. Backups are small and are never deleted; you
can do that by hand. A save holds what the server knows (characters, items, progress); the settings of the game itself
are the same for all.

The server keeps the save in its memory and writes all of it again, so backing up, deleting and restoring are refused
while the window of a game is open or the port of the server is taken.

The **upscalers** and their **qualities** are `UPSCALERS` and `QUALITIES` in `launcher/src/settings.rs`; together they
make the mode, such as `fsr3-balanced` (see `upscaling.md`). The program looks for the names of the modes in the
loader that was built: one that is there can be chosen, and the others are grey. So a new loader is enough to turn one
on, if it uses these names. A slider has the qualities, with the size at which the game then draws: performance (half
of the width and of the height), balanced (0.6), quality (two thirds) and, only for FSR 3.1, native. Another upscaler
keeps the quality if it has it. Two of FSR 3.1 have their own text: performance makes at most 1.7 times the size that is
drawn (1632x918 on a 1920x1080 screen) and the game enlarges the rest, and native only smooths the edges and is heavier
than no upscaler (`fsr3.md`). A loader has the modes of DLSS only if
you built it with your own copy of NVIDIA's SDK (`dlss.md`); without a card for it, FSR 3.1 takes its place. The window does not offer `dlss-native`. A choice that the loader does not know is kept, but not passed on.

Tab, Enter and Escape work too: Enter plays from the first page.

The design is that of the launcher of [Project Solstice](https://github.com/KIexster/ProjectSolstice) (GPL-3.0): the bar
with the pages, the panels, the buttons in four corners, the field of dots that the mouse moves, and the opening. The
code is new, and the colours are those of `images/banner.webp`: black, blue and white. The lettering
(`launcher/assets/wordmark.png`) is cut out of that banner.

### Mods

There is one so far: **Osiris** as a character (`osiris.md`). He is in the game only while his mod is there and on: then the
server gets `DRGATE_OSIRIS=1`, and otherwise the launcher takes that variable out of its environment. **Import** adds the mod
from a `.zip` and turns him on. Without it the page does not list him, the game does not have him among the characters, and a save
where he was chosen starts with Wolf. Nothing is downloaded: the project has no models and
must not give any away, so each player makes the zip from files of their own:

```powershell
python -I tools\osiris_mod.py runtime\osiris\body.osm runtime\osiris\preview.dat Osiris.zip pictures.zip
```

| In the zip | What |
|---|---|
| `mod.json` | `{"format": "lightkeeper-mod-1", "id": "osiris", "name": "Osiris"}`; another format or id is refused |
| `osiris/body.osm` | his body, as `osiris.md` describes it |
| `osiris/preview.dat` | his idle on the character screen; may be missing |
| `osiris/portrait.dat` | his pictures in the game's own format (osiris.md); may be missing (leave out `pictures.zip`) |
| `osiris/mark.dat` | his mark on an enemy with the weak point (osiris.md); may be missing |
| `osiris/signature.dat` | his signature on the page where he ascends (osiris.md); may be missing |
| `osiris/texts.json` | his texts in the languages of the game (osiris.md); without it they are English |

A mod is data only. `launcher/src/mods.rs` takes just these seven names out of the zip, through a pipe, so a zip can neither
bring a program nor write elsewhere. It checks the numbers at the start of the files and their exact size, as the loader does,
in `runtime\mod.new`, and only then replaces what is in `runtime\osiris`. The loader still looks at every vertex when it starts.
**Remove** deletes files that came from a zip; files that the player put there by hand get a name that ends in `.old1`,
also when a zip replaces them. Both are refused while a game is open.

The page says so if `runtime\opmap.json` is missing (without it the client never hears of him), or if the loader that was built is
too old to draw his body.

Checked on 2026-12-27: a real zip was added by the same code as in the window (`cargo test real_zip -- --ignored`, with
`LIGHTKEEPER_MOD` and `LIGHTKEEPER_RUNTIME`), and the game, started by the launcher, showed him with it.

## The logo

The tree in the ring is `launcher/assets/mark.png`, white with a transparent ground: the opening and the title bar draw it. The icon of the
program, `icon.ico`, is made from it with ten sizes. For another logo, white on a dark ground (needs Pillow):

```powershell
python -I tools\app_icon.py PICTURE.png
```

`launcher/build.rs` writes the icon as a `.res` file, which the linker takes, so no resource compiler is needed. The window, the task bar and the
Explorer show the same icon.

## Build

With Rust (`rustup`, the stable MSVC toolchain):

```powershell
cargo build --release --manifest-path launcher\Cargo.toml
```

The program is `launcher\target\release\lightkeeper.exe`. It looks for the project's folder upwards from where it is, so
it works anywhere inside it; from elsewhere, use `--root`. It has no dependencies besides the standard library and
Windows itself.

It does not build the loader. After you change or update `loader/`, build it as before (`loader\run.ps1`, or
`cmake --build build\loader`).

## Options

| Option | What |
|---|---|
| `--play` | start the game at once, with what was chosen in the window the last time |
| `--root DIR` | the project's folder |
| `--port N` | the port of the server; without it 47000, or the next free one if that is taken |
| `--check` | only look whether everything is there |
| `--no-dialogs` | errors go to the terminal and the log only |
| `--touch` | only the mouse, as a finger, as with `loader\run.ps1` |
| anything else | goes to `drloader`: `--fullscreen`, `--width 1920`, `--touch-keys`, ... |

Options for the game (the last two rows) also start it at once, and win over what was chosen in the window. The
`DRGATE_...` variables of its environment reach the server, but not `DRGATE_OSIRIS`, which is on the page **Mods**; `DRGATE_DB` only without the window, which chooses the save.

## How it works

- The window draws itself: `ui.rs` has the pages and gets events, `canvas.rs` draws with GDI+, `backdrop.rs` makes the
  field of dots, and `window.rs` is the only part that knows the window of Windows. `game.rs` puts the copy of
  the game in its place, and `pick.rs` is the dialog of Windows to choose it. So the tests press the buttons
  without one.

- It needs `build\loader\drloader.exe`, the copy of the game in `dump\`, and a Python with `compression.zstd` (3.14):
  that of a release (`python\`), that of `tools\venv`, `py -3.14` or `python`, in this order. It lists all that is missing at once.
- `py.exe`, and the `python.exe` of a virtual environment, only start another process. The launcher asks for the real
  one (`sys._base_executable`), so that the process it stops is the server. The server only uses the standard library.
- The server opens its UDP port last, when its keys are ready. That is the sign that it is ready.
- Server and game are in a job object of Windows: they end with the launcher, also when it is killed. Stopping the
  server at any time is safe for the save, which is written to a second file that then replaces the first.
- Only one launcher runs at a time. It does not notice a game that was started by hand on the same `runtime\`.
- Its log is `runtime\launcher.log`, and the output of the server `runtime\server.out.txt`.

## Tests

`cargo test --manifest-path launcher\Cargo.toml` checks the options, `launcher.ini`, the saves (new, delete, restore,
broken files, names), the search for the folder and the choice of the port.

On 2026-12-24 the program ran with the real server and a stand-in for `drloader` that asks the server for its key:
normal end, an error of the game, a server that dies, a taken port, a second launcher, and a launcher that is killed (no
server stays behind).

The tests also press the buttons of the window, with made-up saves. To look at the pages, set `LIGHTKEEPER_PICTURES` to a
folder: they write pictures there. `cargo test --release speed -- --ignored --nocapture` measures the drawing: about 5 ms
a picture on a Ryzen 7 5800XT.

On 2026-12-25 the first start was done in the real window, for an empty `dump\`: the APK (about 6 s for 423 MB; the copy
and the libraries were the same as those made by hand), the dialogs, and the link to the data folder.

Not tested yet: the game itself started from the window, the game with a linked data folder, and a screen with a scale other than 100 %.
