"""What tools/prepare.py has made from the player's copy of the game: from which copy, whether it is whole, and how a new one takes its place.

A generation is PARTS in runtime/, and beside them RECORD (runtime/prepared.json): the game and the tools that made them, which groups are
complete, and the size and SHA-256 of each file. A new one is made in another folder and moved in when it is whole (activate). The one before
stays in runtime/prepare/previous. docs/prepare.md has the whole story."""
import contextlib
import hashlib
import json
import os
import re
import shutil
import time
import zipfile

import gamedata

FORMAT = 1  # of RECORD
# Raise it when older files cannot be used any more, because the tools now write them in another way. Not for a table that is new in gamedata.py:
# that one is missed by its name, and only what brings it is done again
OUTPUT = 1
PARTS = 'tables', 'levels', 'rpc_names.json', 'opmap.json'
RECORD = 'prepared.json'
JOURNAL = 'activate.json'  # in runtime/prepare: there while the parts are moved
TOOLS = 'prepare.py', 'generation.py', 'gamedata.py', 'pydump.py', 'tables.py', 'livetable.py', 'rpcnames.py', 'opmap.py', 'cpython311.json.gz'
PACKAGE = 'com.netease.g108na'
FIRST, SECOND = 1, 3  # the two times that the game runs, by the number of their first step
CORE = 'tables/SpaceData.json', 'tables/BasePrefab/NpcPrefab.json', 'tables/BasePrefab/MonsterPrefab.json', 'rpc_names.json', 'opmap.json'
CHANGED = 'tables/ActivityRuleData.json', 'tables/FlashEventData.json'  # the server changes rows of these in the running client (hotfix.rows)
LEAST = {'levels/': 100, 'tables/taskData_': gamedata.FEW, f'tables/{gamedata.SKILLS}/': 1}  # so many files with such a name


# ---- whose files they are ----
def game(dump):
    """What tells one copy of the game from another. Not the times of the files, which change when one copies them, and not the .mpkinfo, which
    the game itself writes again when it starts. `client` and `data` are only for people: `data` is what the last download asked for."""
    apk, library = os.path.join(dump, 'apk', 'base.apk'), os.path.join(dump, 'apk', 'lib', 'x86_64', 'libGame.so')
    patches = os.path.join(dump, 'data', PACKAGE, 'files', 'LocalData', 'Patch')
    with zipfile.ZipFile(apk) as z:
        contents = sorted((entry.filename, entry.file_size, entry.CRC) for entry in z.infolist())
        try: found = re.search(rb'\d+\.\d+\.\d{6,}', z.read('AndroidManifest.xml').replace(b'\0', b''))  # as in mumudump.py
        except KeyError: found = None
    with open(library, 'rb') as f: library = hashlib.file_digest(f, 'sha256').hexdigest()
    sizes = sorted((name, os.path.getsize(os.path.join(patches, name))) for name in os.listdir(patches) if name.endswith('.mpk')) \
        if os.path.isdir(patches) else []
    try:
        with open(os.path.join(patches, 'orbit.txt'), encoding='utf-8', errors='replace') as f: data = max(re.findall(r'\d{12}', f.read()), default='')
    except OSError: data = ''
    return {'client': found[0].decode() if found else '', 'data': data, 'apk': digest(contents), 'library': library, 'patches': digest(sizes)}


def digest(things): return hashlib.sha256(json.dumps(things).encode()).hexdigest()


def same(one, other):
    return bool(one and other) and all(one.get(key) and one.get(key) == other.get(key) for key in ('apk', 'library', 'patches'))


def tool():
    """`output` decides whether files can be used; `sha256` only says which tools they were."""
    here, whole = os.path.dirname(os.path.abspath(__file__)), hashlib.sha256()
    for name in TOOLS:
        with open(os.path.join(here, name), 'rb') as f: whole.update(f.read().replace(b'\r\n', b'\n'))
    return {'output': OUTPUT, 'sha256': whole.hexdigest()}


# ---- what belongs to one ----
def wanted():
    """{path: its group}: all that has a name in gamedata.py."""
    paths = {f'tables/{name}.json': group for group, names in gamedata.TABLES.items() for name in names.split()}
    paths.update({f'levels/{name}.json': 'level scripts' for name in gamedata.LATER})
    paths[f'tables/{gamedata.SKILLS}/{gamedata.WALKER}.json'] = 'skills of the enemies'
    paths['rpc_names.json'], paths['opmap.json'] = 'names of the calls', 'numbers of the instructions'
    return paths


def group_of(path):
    return wanted().get(path) or ('level scripts' if path.startswith('levels/') else 'skills of the enemies' if path.startswith(f'tables/{gamedata.SKILLS}/')
                                  else 'scripts of the quests' if path.startswith('tables/taskData_') else 'other')


def time_of(path):
    """In which of the two times the client has it. The second one also reads what the first one does, but needs it to begin."""
    return SECOND if path.startswith(('levels/', 'tables/taskData_', f'tables/{gamedata.SKILLS}/')) or path == 'tables/DialogData.json' else FIRST


def files(folder):
    """The paths of all files of its parts."""
    for part in PARTS:
        there = os.path.join(folder, part)
        if os.path.isfile(there): yield part
        for at, _, names in os.walk(there):
            for name in names: yield os.path.relpath(os.path.join(at, name), folder).replace(os.sep, '/')


def mark(path):
    """"SIZE SHA256". In one text, so that the launcher needs no numbers."""
    with open(path, 'rb') as f: return f'{os.path.getsize(path)} {hashlib.file_digest(f, "sha256").hexdigest()}'


def measure(folder): return {path: mark(os.path.join(folder, path)) for path in files(folder)}


def is_json(path):
    try:
        with open(path, encoding='utf-8') as f: return json.load(f) is not None
    except (OSError, ValueError, RecursionError): return False


def is_whole(path):
    """Until 2026-12-30, Prepare could read a table that the server had just changed in the client: one row was gone, with nonsense in its place."""
    try:
        with open(path, encoding='utf-8') as f: rows = json.load(f)
    except FileNotFoundError: return True  # that is said elsewhere
    except (OSError, ValueError, RecursionError): return False
    return isinstance(rows, dict) and bool(rows) and all(isinstance(row, dict) for row in rows.values())


def lost(folder, marks):
    """The files that are not as they were."""
    def fine(path, text):
        there = os.path.join(folder, path)
        try: return os.path.getsize(there) == int(text.split()[0]) and mark(there) == text
        except (OSError, ValueError): return False
    return sorted(path for path, text in marks.items() if not fine(path, text))


def problems(folder, until=SECOND):
    """Why the server could not work with these files. until=FIRST: only what the first time brings counts."""
    there, found = set(files(folder)), []
    found += [f'{path} is still missing' for path in CORE if path not in there]
    if until == SECOND:
        for start, least in LEAST.items():
            if (count := sum(path.startswith(start) for path in there)) < least:
                found.append(f'{group_of(start)}: only {count}, at least {least} are needed')
    return found + [f'{path} is not whole' for path in sorted(there) if not is_json(os.path.join(folder, path))] + [
        f'{path} has a row that is not one' for path in CHANGED if path in there and not is_whole(os.path.join(folder, path))]


def record(folder, copy, unchanged=True):
    """What RECORD says of these files. `absent`: the names that this copy did not bring, so that nobody looks for them again and again.
    unchanged: the client had its own tables (DRGATE_PREPARE), so what is absent is really not there."""
    marks, groups = measure(folder), {}
    for path, group in wanted().items(): groups.setdefault(group, []).extend([] if path in marks else [path])
    groups.setdefault('scripts of the quests', [])
    return {'format': FORMAT, 'made': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'game': copy, 'tool': tool(),
            'groups': {group: 'complete' if not missing else 'without ' + ', '.join(missing) for group, missing in groups.items()},
            'unchanged': unchanged,
            'absent': sorted(path for path in wanted() if path not in marks), 'files': marks}


def write(path, data):
    """All of it or nothing."""
    with open(path + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + '.tmp', path)


def read(path):
    try:
        with open(path, encoding='utf-8') as f: data = json.load(f)
    except (OSError, ValueError): return None
    return data if isinstance(data, dict) else None


def current(runtime):
    """The record of the generation in use. None: there is none, or it was made before there were records."""
    made = read(os.path.join(runtime, RECORD))
    return made if made and made.get('format') == FORMAT and all(isinstance(made.get(key), dict) for key in ('game', 'tool', 'files')) else None


def usable(made, copy): return bool(made) and same(made['game'], copy) and made['tool'].get('output') == OUTPUT


def missing(runtime, made):
    """What the generation in use lacks: files that are gone or changed, and names that these tools want and those that made it did not know."""
    # before `unchanged`, a changed table could also end tables.py, and those after it were absent: they are looked for once more
    absent = [path for path in made.get('absent', ()) if made.get('unchanged') or time_of(path) != FIRST]
    known = {*made['files'], *absent}
    return sorted({*lost(runtime, made['files']), *(path for path in wanted() if path not in known),
                   *(path for path in CHANGED if path in made['files'] and not is_whole(os.path.join(runtime, path)))})


def refresh(runtime, dump):
    """Somebody has run gamedata.py by hand, so the files in use are others now."""
    made = current(runtime)
    if not made: return
    try: copy = game(dump)
    except (OSError, zipfile.BadZipFile): copy = None
    if usable(made, copy) and all(is_json(os.path.join(runtime, path)) for path in files(runtime)): write(os.path.join(runtime, RECORD), record(runtime, copy, bool(made.get('unchanged'))))
    else: os.remove(os.path.join(runtime, RECORD))  # of two games, or not whole: Prepare makes all of it again


# ---- how a new one takes the place of the old one ----
def move(old, new):
    """A scanner can hold a folder for a moment."""
    for left in range(20, -1, -1):
        try: return os.replace(old, new)
        except PermissionError:
            if not left: raise
            time.sleep(.1)


def set_aside(folder):
    """Makes room for another previous generation. What it was made of goes, and what somebody has put there stays, with a name that ends in .oldN."""
    made = current(folder)
    if made:
        for path in made['files']:
            with contextlib.suppress(FileNotFoundError): os.remove(os.path.join(folder, path))
        os.remove(os.path.join(folder, RECORD))
    for at, _, _ in os.walk(folder, topdown=False):
        with contextlib.suppress(OSError): os.rmdir(at)  # only if it is empty
    if os.path.exists(folder):
        number = next(n for n in range(1, 10000) if not os.path.exists(f'{folder}.old{n}'))
        move(folder, f'{folder}.old{number}')


def activate(runtime, new, work):
    """Moves the generation in the folder `new` into runtime/. It is whole: from the journal on, whoever finds this half done goes on with it."""
    set_aside(os.path.join(work, 'previous'))
    write(os.path.join(work, JOURNAL), {'new': os.path.relpath(new, work)})
    moves = []
    try: swap(runtime, new, work, moves)
    except OSError:
        for old, there in reversed(moves): move(there, old)  # if that fails too, the journal stays
        os.remove(os.path.join(work, JOURNAL))
        raise


def swap(runtime, new, work, moves):
    previous = os.path.join(work, 'previous')
    os.makedirs(previous, exist_ok=True)

    def go(old, there):
        move(old, there)
        moves.append((old, there))
    # the record of the old one goes first and that of the new one comes last: in between nobody takes the files for a whole generation
    if os.path.exists(os.path.join(new, RECORD)):
        if os.path.exists(os.path.join(runtime, RECORD)): go(os.path.join(runtime, RECORD), os.path.join(previous, RECORD))
        for part in (*PARTS, RECORD):
            fresh, used = os.path.join(new, part), os.path.join(runtime, part)
            if not os.path.exists(fresh): continue  # it is there already
            if os.path.exists(used): go(used, os.path.join(previous, part))
            go(fresh, used)
    os.remove(os.path.join(work, JOURNAL))
    with contextlib.suppress(OSError): os.rmdir(previous)  # there was none before


def recover(runtime, work):
    """Ends what activate() has begun, if the computer or the launcher stopped it. Says whether there was something to end."""
    journal = os.path.join(work, JOURNAL)
    if not os.path.exists(journal): return False
    swap(runtime, os.path.join(work, (read(journal) or {}).get('new', os.path.join('next', 'runtime'))), work, [])
    return True


def copy_files(source, target, paths):
    """Real copies: the tools write over them."""
    for path in paths:
        os.makedirs(os.path.dirname(os.path.join(target, path)), exist_ok=True)
        shutil.copyfile(os.path.join(source, path), os.path.join(target, path))
