# prepare.py [--loader DRLOADER.EXE] [--dump DIR] [--show]: makes all that the emulator reads from your own copy of the game, without
# anybody at the keyboard: people, enemies, shops and the first mission (tools/gamedata.py says what). The launcher runs it.
#
# It does twice what gamedata.py asks for: start the emulator and the game, log in, stand in Haven, take the files. The second
# time the emulator has the client load the level scripts and the skills of the enemies (DRGATE_LEVELS=1). It plays with a save
# of its own, runtime/prepare/save.json, so those of the player stay as they are. It takes about a quarter of an hour. If it stops
# in the second time, it goes on there when it is started again. The game runs without a window and without sound; --show shows it.
#
# For the launcher each new step is a line "step N OF TEXT". The end is "done", or "failed TEXT" and exit code 1.
import argparse, json, os, re, socket, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUNTIME = os.path.join(ROOT, 'runtime')
WORK = os.path.join(RUNTIME, 'prepare')
HALF = os.path.join(WORK, 'half.txt')  # there while only the first time is done; says for which game
STEPS = 6
QUESTS = 'Universal.UData.TaskFlowData.*'  # as in gamedata.py
QUIET = subprocess.CREATE_NO_WINDOW
TAPS = range(35, 180, 7)  # seconds: "Tap Anywhere to Start" comes sooner or later, as fast as the disk is
IN_HAVEN = 'Space.OnTeleportDoneSec('
LOADED = 'DRGATE_LEVELS: the client has loaded everything'
QUESTS_LOADED = 'DRGATE_LEVELS: the client has the scripts of the quests'


class Failed(Exception): pass


def step(number, text): print(f'step {number} {STEPS} {text}', flush=True)


def free_port():
    for _ in range(50):
        with socket.socket() as tcp, socket.socket(type=socket.SOCK_DGRAM) as udp:
            tcp.bind(('127.0.0.1', 0))
            try: udp.bind(tcp.getsockname())
            except OSError: continue
            return tcp.getsockname()[1]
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


def take(first, args):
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
    env.update(DRGATE_DB=save, **({'DRGATE_LEVELS': '1'} if first > 1 else {}))
    server = game = None
    try:
        step(first, 'start')
        with open(os.path.join(WORK, 'server.out.txt'), 'wb') as out:
            server = subprocess.Popen([sys.executable, '-I', os.path.join(ROOT, 'server', 'drserver.py'), '--port', str(port), '--log', log],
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
        if first > 1:
            step(first + 1, 'load')
            # The scripts of the quests name more level scripts. Saved now, the emulator still has the client load those as well
            wait('the scripts of the quests', 300, lambda: said(QUESTS_LOADED), server, game)
            time.sleep(10)
            with open(os.path.join(WORK, 'quests.txt'), 'wb') as out:  # if it does not work, gamedata.py reads them at the end
                subprocess.run([sys.executable, '-I', os.path.join(HERE, 'livetable.py'), str(game.pid), QUESTS, '--out', os.path.join(RUNTIME, 'tables')],
                               cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=QUIET)
            wait('the level scripts', 900, lambda: said(LOADED), server, game)
        step(first + (2 if first > 1 else 1), 'read')
        with open(os.path.join(WORK, f'gamedata{first}.txt'), 'wb') as out:
            code = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'gamedata.py'), str(game.pid), '--dump', dump], cwd=ROOT,
                                  stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=QUIET).returncode
        if code: raise Failed(f'gamedata.py ended with {code}, see runtime/prepare/gamedata{first}.txt')
    finally:
        for process in (game, server):
            if process and process.poll() is None: process.kill()
            if process: process.wait()


def same_game():
    """Tells one version of the game from another."""
    file = os.stat(os.path.join(args.dump, 'apk', 'lib', 'x86_64', 'libGame.so'))
    return f'{file.st_size} {file.st_mtime_ns}'


def half_done():
    try:
        with open(HALF, encoding='ascii') as f: return f.read() == same_game()
    except FileNotFoundError: return False


def check():
    """What the emulator cannot do without. gamedata.py says the rest."""
    for name in ('tables/SpaceData.json', 'tables/BasePrefab/NpcPrefab.json', 'tables/BasePrefab/MonsterPrefab.json', 'rpc_names.json', 'opmap.json', 'levels'):
        there = os.path.join(RUNTIME, *name.split('/'))
        if not os.path.exists(there) or os.path.isdir(there) and len(os.listdir(there)) < 100: raise Failed(f'{name} is still missing')


ap = argparse.ArgumentParser()
ap.add_argument('--loader', default=os.path.join(ROOT, 'build', 'loader', 'drloader.exe'))
ap.add_argument('--dump', default=os.path.join(ROOT, 'dump'))
ap.add_argument('--show', action='store_true', help='show the window of the game, to see where it stops')
args = ap.parse_args()
try:
    if not half_done():
        take(1, args)
        with open(HALF, 'w', encoding='ascii') as f: f.write(same_game())
    take(3, args)
    step(6, 'check')
    check()
    os.remove(HALF)
except (Failed, OSError) as e:
    print(f'failed {e}', flush=True)
    sys.exit(1)
print('done', flush=True)
