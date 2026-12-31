# prepare.py [--loader DRLOADER.EXE] [--dump DIR] [--fresh] [--show]: makes all that the emulator reads from your own copy of the game,
# without anybody at the keyboard: people, enemies, shops and the first mission (tools/gamedata.py says what). The launcher runs it.
#
# It does twice what gamedata.py asks for: start the emulator and the game, log in, stand in Haven, take the files. The second
# time the emulator has the client load the level scripts and the skills of the enemies (DRGATE_LEVELS=1). It plays with a save
# of its own, runtime/prepare/save.json, so those of the player stay as they are. It takes about twenty minutes. The game runs without a
# window and without sound; --show shows it.
#
# All is made in runtime/prepare/next and takes the place of the files in use only when it is whole (generation.py, docs/prepare.md):
#   - the files in use are whole and of this copy of the game: nothing to do, and the game does not start. --fresh makes them again
#   - some of them are missing or changed: only the time that brings those
#   - it was stopped: what is done of it is not done again
#
# For the launcher each new step is a line "step N OF TEXT". Before them can come "resumed" (a part was done already) or "repaired"
# (only what was missing). The end is "reused" (nothing to do), "done", or "failed TEXT" and exit code 1.
import argparse, contextlib, json, msvcrt, os, shutil, socket, subprocess, sys, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)
import generation  # noqa: E402
from generation import FIRST, SECOND  # noqa: E402
ROOT = os.path.dirname(HERE)
RUNTIME = os.path.join(ROOT, 'runtime')
WORK = os.path.join(RUNTIME, 'prepare')
# A project folder in small. The modules of the server read ../runtime, seen from where they are: a copy of them here reads the new files,
# while those in use stay as they are
NEXT = os.path.join(WORK, 'next')
MAKING, GOOD = os.path.join(NEXT, 'runtime'), os.path.join(NEXT, 'good')  # what is worked on, and as it was after the last time that went well
STATE = 'state.json'  # in both: whose files they are, what is still to do. It comes last into a folder that is whole
STEPS = 6
IN_USE = 'the new files are ready, but the old ones are in use: close the game and its server, and try again'
QUESTS = 'Universal.UData.TaskFlowData.*'  # as in gamedata.py
QUIET = subprocess.CREATE_NO_WINDOW
PORTS = range(47001, 49152)  # behind the one of the launcher, below those that Windows gives out
TAPS = range(35, 180, 7)  # seconds: "Tap Anywhere to Start" comes sooner or later, as fast as the disk is
IN_HAVEN = 'Space.OnTeleportDoneSec('
LOADED = 'DRGATE_LEVELS: the client has loaded everything'
QUESTS_LOADED = 'DRGATE_LEVELS: the client has the scripts of the quests'


class Failed(Exception): pass


def step(number, text): print(f'step {number} {STEPS} {text}', flush=True)


def free_port():
    """One that is free for TCP and UDP. Not one that Windows picks: it counts up from 49152, and there it can have hundreds in a row
    that are free for TCP and reserved for UDP (netsh interface ipv4 show excludedportrange udp)."""
    for port in PORTS:
        with socket.socket() as tcp, socket.socket(type=socket.SOCK_DGRAM) as udp:
            try: tcp.bind(('127.0.0.1', port)), udp.bind(('127.0.0.1', port))
            except OSError: continue
            return port
    raise Failed('no free port')


def ready(port):
    """The emulator opens its UDP port last."""
    with socket.socket(type=socket.SOCK_DGRAM) as udp:
        try: udp.bind(('127.0.0.1', port))
        except OSError: return True
    return False


def wait(what, limit, there, *running):
    end = time.monotonic() + limit
    while not there():
        for process in running:
            if process.poll() == 0 and process is running[-1]: raise Failed('the game was closed before the end')
            if process.poll() is not None: raise Failed(f'{what}: a program ended before that ({os.path.basename(process.args[0])}, {process.returncode})')
        if time.monotonic() > end: raise Failed(f'{what}: not within {limit} seconds')
        time.sleep(.5)


def play(first, args):
    """One time: `first` is the number of its first step."""
    os.makedirs(WORK, exist_ok=True)
    save, log = os.path.join(WORK, 'save.json'), os.path.join(RUNTIME, 'prepare.log')  # beside it are the emulator's keys, as for a player
    with open(save, 'w', encoding='utf-8') as f:  # a character who is made and is past the first mission
        json.dump({'avatars': {'1000000001': {'roleid': '1000000001', 'name': 'Lightkeeper', 'login_step': 30}}}, f)
    if os.path.exists(log): os.remove(log)

    def said(text):
        try:
            with open(log, encoding='utf-8', errors='replace') as f: return text in f.read()
        except FileNotFoundError: return False
    port = free_port()
    env = {name: value for name, value in os.environ.items() if not name.startswith('DRGATE_')}
    env.update(DRGATE_DB=save, DRGATE_PREPARE='1', **({'DRGATE_LEVELS': '1'} if first == SECOND else {}))
    server = game = None
    try:
        step(first, 'start')
        with open(os.path.join(WORK, 'server.out.txt'), 'wb') as out:
            server = subprocess.Popen([sys.executable, '-I', os.path.join(NEXT, 'server', 'drserver.py'), '--port', str(port), '--log', log,
                                       '--root', ROOT, '--dump', args.dump],
                                      cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out, creationflags=QUIET)
        wait('the emulator', 60, lambda: ready(port), server)
        dump = args.dump
        game = subprocess.Popen(
            [args.loader, '--lib-dir', os.path.join(dump, 'apk', 'lib', 'x86_64'), '--data-root', RUNTIME, '--dump-root', dump,
             '--apk', os.path.join(dump, 'apk', 'base.apk'), '--server', str(port), '--run-seconds', '3600', '--width', '960', '--height', '540',
             *([] if args.show else ['--hidden']),
             *(word for at in TAPS for word in ('--tap', f'{at},480,300'))],
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=QUIET)
        wait('Haven', 300, lambda: said(IN_HAVEN), server, game)
        time.sleep(20)  # the client goes on loading for a while
        if first == SECOND:
            step(first + 1, 'load')
            # The scripts of the quests name more level scripts. Saved now, the emulator still has the client load those as well
            wait('the scripts of the quests', 300, lambda: said(QUESTS_LOADED), server, game)
            time.sleep(10)
            with open(os.path.join(WORK, 'quests.txt'), 'wb') as out:  # if it does not work, gamedata.py reads them at the end
                subprocess.run([sys.executable, '-I', os.path.join(HERE, 'livetable.py'), str(game.pid), QUESTS, '--out', os.path.join(MAKING, 'tables')],
                               cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=QUIET)
            wait('the level scripts', 900, lambda: said(LOADED), server, game)
        step(first + (2 if first == SECOND else 1), 'read')
        with open(os.path.join(WORK, f'gamedata{first}.txt'), 'wb') as out:
            code = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'gamedata.py'), str(game.pid), '--dump', dump, '--out', MAKING,
                                   '--server', os.path.join(NEXT, 'server')], cwd=ROOT,
                                  stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=QUIET).returncode
        if code: raise Failed(f'gamedata.py ended with {code}, see runtime/prepare/gamedata{first}.txt')
    finally:
        for process in (game, server):
            if process and process.poll() is None: process.kill()
            if process: process.wait()


def clear(folder):
    """Only what this program makes, below runtime/prepare/next."""
    if os.path.exists(folder): shutil.rmtree(folder)


def begun(copy, lacks):
    """The state of what was made before for the same reason and is still good, or None."""
    for folder in (MAKING, GOOD):  # it was stopped before the one took the place of the other
        state = generation.read(os.path.join(folder, STATE))
        if not state or not generation.same(state.get('game'), copy) or state.get('output') != generation.OUTPUT: continue
        if state.get('lacks') != lacks or generation.lost(folder, state['files']): continue
        if folder == MAKING: keep()
        return state
    return None


def keep():
    clear(GOOD)
    generation.move(MAKING, GOOD)


def save_state(copy, lacks, todo, finished):
    generation.write(os.path.join(MAKING, STATE), {'game': copy, 'output': generation.OUTPUT, 'lacks': lacks, 'todo': todo, 'finished': finished,
                                                   'files': generation.measure(MAKING)})
    keep()


def take(state, copy, args):
    """The next of the two times, on a copy of what there is. If it does not go well, that is as before."""
    now, *later = state['todo']
    clear(MAKING)
    os.makedirs(MAKING)
    generation.copy_files(GOOD, MAKING, state['files'])
    clear(os.path.join(NEXT, 'server'))
    shutil.copytree(os.path.join(ROOT, 'server'), os.path.join(NEXT, 'server'), ignore=shutil.ignore_patterns('__pycache__'))
    play(now, args)
    if generation.game(args.dump) != copy: raise Failed('the copy of the game has changed meanwhile')
    if wrong := generation.problems(MAKING, SECOND if not later else now): raise Failed('; '.join(wrong[:3]))
    save_state(copy, state['lacks'], later, [*state['finished'], now])


def prepare(args):
    try: generation.recover(RUNTIME, WORK)
    except OSError as e: raise Failed(f'{IN_USE} ({e})') from e
    with contextlib.suppress(FileNotFoundError): os.remove(os.path.join(WORK, 'half.txt'))  # of the versions that wrote into runtime/ itself
    try: copy = generation.game(args.dump)
    except (OSError, zipfile.BadZipFile) as e: raise Failed(f'the copy of the game cannot be read: {e}') from e
    made = generation.current(RUNTIME)
    if not generation.usable(made, copy): made = None
    lacks = generation.missing(RUNTIME, made) if made else []
    if made and not lacks and not args.fresh:
        with contextlib.suppress(OSError): clear(NEXT)
        return 'reused'
    state = None if args.fresh else begun(copy, lacks)
    if state and state['finished']: print('resumed', flush=True)
    else:
        clear(NEXT)
        os.makedirs(MAKING)
        todo = [FIRST, SECOND]
        if made and not args.fresh:
            print('repaired', flush=True)
            print('missing or changed:', ', '.join(lacks[:20]), file=sys.stderr)
            generation.copy_files(RUNTIME, MAKING, made['files'].keys() - {*lacks})
            todo = sorted({generation.time_of(path) for path in lacks})
        save_state(copy, lacks, todo, [])
    while (state := generation.read(os.path.join(GOOD, STATE)))['todo']: take(state, copy, args)
    step(6, 'check')
    if made:  # some tables only come when the player has opened a page: they are still those of this game
        generation.copy_files(RUNTIME, GOOD, [path for path in made['files'].keys() - {*lacks} if not os.path.exists(os.path.join(GOOD, path))])
    if wrong := generation.problems(GOOD):
        clear(NEXT)  # it was right after the last time, so the disk or somebody has changed it
        raise Failed('; '.join(wrong[:3]))
    generation.write(os.path.join(GOOD, generation.RECORD), generation.record(GOOD, copy))
    try: generation.activate(RUNTIME, GOOD, WORK)
    except OSError as e: raise Failed(f'{IN_USE} ({e})') from e
    with contextlib.suppress(OSError): clear(NEXT)  # it is not needed any more: another time will do
    return 'done'


@contextlib.contextmanager
def alone():
    """Two of them would write to the same folder. Windows lets go of the file when this program ends, however it ends."""
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, 'lock'), 'wb') as f:
        try: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as e: raise Failed('it is being prepared already') from e
        yield


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--loader', default=os.path.join(ROOT, 'build', 'loader', 'drloader.exe'))
    ap.add_argument('--dump', default=os.path.join(ROOT, 'dump'))
    ap.add_argument('--fresh', action='store_true', help='make all of it again, even if the files in use are whole')
    ap.add_argument('--show', action='store_true', help='show the window of the game, to see where it stops')
    args = ap.parse_args()
    args.dump, args.loader = os.path.abspath(args.dump), os.path.abspath(args.loader)
    try:
        with alone(): end = prepare(args)
    except (Failed, OSError) as e:
        print(f'failed {" ".join(str(e).split())}', flush=True)
        sys.exit(1)
    print(end, flush=True)


if __name__ == '__main__': main()
