"""Prepare without the game: python -I tools/test_prepare.py. A made-up copy of the game, and a client that only writes the files."""
import json
import os
import shutil
import socket
import sys
import tempfile
import zipfile
from types import SimpleNamespace

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import gamedata  # noqa: E402
import generation  # noqa: E402
import prepare  # noqa: E402
from generation import FIRST, SECOND  # noqa: E402

ROOT = tempfile.mkdtemp(prefix='prepare-')
RUNTIME, WORK, DUMP = (os.path.join(ROOT, *name.split('/')) for name in ('runtime', 'runtime/prepare', 'dump'))
SAVE = b'{"avatars": {"1000000001": {"name": "Mine", "teamLevel": 42}}}'
plays, said = [], []  # the times that the game ran; the lines for the launcher
LATE = 'DestinyCardGroupData', 'MutatedShieldSkillItemData'  # only when the player has opened a page


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f: f.write(text)


def get(path):
    with open(path, 'rb') as f: return f.read()


def make_dump(version):
    put(os.path.join(DUMP, 'apk', 'lib', 'x86_64', 'libGame.so'), f'library {version}')
    put(os.path.join(DUMP, 'data', generation.PACKAGE, 'files', 'LocalData', 'Patch', 'Patch.mpk'), 'x' * version)
    put(os.path.join(DUMP, 'data', generation.PACKAGE, 'files', 'LocalData', 'Patch', 'orbit.txt'), f'Global/big3_20261222225{version}/s_0,-1')
    with zipfile.ZipFile(os.path.join(DUMP, 'apk', 'base.apk'), 'w') as z: z.writestr('AndroidManifest.xml', f'1.{version}.61482375'.encode('utf-16-le'))


def client(first, args):
    """What the game brings in each of the two times. Its version is in the files."""
    plays.append(first)
    assert os.path.exists(os.path.join(prepare.NEXT, 'server', 'drserver.py'))
    prepare.step(first, 'start')
    of, there = json.dumps({'1': {'of': get(os.path.join(DUMP, 'apk', 'lib', 'x86_64', 'libGame.so')).decode()}}), prepare.MAKING
    for path in generation.wanted():
        if generation.time_of(path) == FIRST and not path.endswith(tuple(name + '.json' for name in LATE)): put(os.path.join(there, path), of)
    if first == SECOND:
        assert os.path.exists(os.path.join(there, 'tables', 'SpaceData.json')), 'the server of the second time reads the tables of the first'
        prepare.step(4, 'load')
        for path in generation.wanted():
            if generation.time_of(path) == SECOND: put(os.path.join(there, path), of)
        for n in range(120): put(os.path.join(there, 'levels', f'level_{args.version}_{n}.json'), of)
        for n in range(60): put(os.path.join(there, 'tables', f'taskData_{n}.json'), of)


def check(what, right):
    print(f'{"ok   " if right else "WRONG"} {what}')
    if not right: sys.exit(1)


def run(version=1, play=client, fresh=False):
    """(the last line, the kind, which times the game ran)"""
    plays.clear(), said.clear()
    prepare.play = play
    try:
        with prepare.alone(): end = prepare.prepare(SimpleNamespace(dump=DUMP, fresh=fresh, version=version))
    except (prepare.Failed, OSError) as e: end = f'failed {e}'
    return end, next((line for line in said if ' ' not in line), ''), [*plays]


def stopped(at, how):
    """A client that goes on until the middle of a time."""
    def play(first, args):
        client(first, args)
        if first == at:
            put(os.path.join(prepare.MAKING, 'tables', 'SpaceData.json'), '{"half')  # a file that was being written
            raise how
    return play


def in_use(): return {path: get(os.path.join(RUNTIME, path)) for path in generation.files(RUNTIME)}
def whole(): return not generation.problems(RUNTIME) and not generation.missing(RUNTIME, generation.current(RUNTIME))


prepare.ROOT, prepare.RUNTIME, prepare.WORK, prepare.NEXT = ROOT, RUNTIME, WORK, os.path.join(WORK, 'next')
prepare.MAKING, prepare.GOOD = os.path.join(prepare.NEXT, 'runtime'), os.path.join(prepare.NEXT, 'good')
prepare.print = lambda *text, **_: said.append(' '.join(map(str, text)))
try:
    put(os.path.join(ROOT, 'server', 'drserver.py'), '')
    make_dump(1)
    put(os.path.join(RUNTIME, 'gate_db.json'), SAVE.decode())
    put(os.path.join(RUNTIME, 'saves', 'Second.json'), SAVE.decode())

    check('the first time, from nothing', run() == ('done', '', [1, 3]) and whole())
    made = generation.current(RUNTIME)
    check('the record names the game and its data', (made['game']['client'], made['game']['data']) == ('1.1.61482375', '202612222251'))
    check('the record names the groups', made['groups']['shops'] == 'complete' and 'DestinyCardGroupData' in made['groups']['Shadowshaper Duels'])
    check('nothing is left behind', not os.path.exists(prepare.NEXT) and not os.path.exists(os.path.join(WORK, 'previous')))

    before = in_use()
    check('once more: the game does not start', run() == ('reused', '', []) and in_use() == before)
    for at, _, names in os.walk(DUMP):
        for name in names: os.utime(os.path.join(at, name), (1, 1))
    check('the same copy with other times of its files', run() == ('reused', '', []))

    # what is missing decides which time the game runs
    os.remove(os.path.join(RUNTIME, 'tables', 'SpaceData.json'))
    check('a table is gone: only the first time', run() == ('done', 'repaired', [1]) and in_use() == before)
    shutil.rmtree(os.path.join(RUNTIME, 'levels'))
    check('the level scripts are gone: only the second time', run() == ('done', 'repaired', [3]) and in_use() == before)
    put(os.path.join(RUNTIME, 'opmap.json'), '{"half')
    os.remove(os.path.join(RUNTIME, 'tables', 'taskData_7.json'))
    check('a file is half and a script of a quest is gone: both', run() == ('done', 'repaired', [1, 3]) and in_use() == before)
    gamedata.TABLES['something new'] = 'BrandNewData'
    check('the tools want a table that they did not know', run() == ('done', 'repaired', [1]) and 'tables/BrandNewData.json' in in_use())
    del gamedata.TABLES['something new']

    # until 2026-12-30 the server changed a row of a table in the client before it was read (hotfix.rows)
    rules, record = os.path.join(RUNTIME, 'tables', 'ActivityRuleData.json'), os.path.join(RUNTIME, generation.RECORD)
    before = in_use()
    put(rules, '{"3000202": {"gameplayType": 7}, "78": [301102]}')
    old = generation.record(RUNTIME, generation.current(RUNTIME)['game'])
    generation.write(record, old)  # the record says that this is how it was made
    for text in ('[]', '{}', 'null', '{"1": [2]}'):
        put(os.path.join(ROOT, 'odd.json'), text)
        check(f'{text} is no table', not generation.is_whole(os.path.join(ROOT, 'odd.json')))
    check('a changed table is noticed', any('ActivityRuleData' in one for one in generation.problems(RUNTIME)))
    check('and made again', run() == ('done', 'repaired', [1]) and in_use() == before)
    del old['unchanged']
    old['files'] = generation.measure(RUNTIME)
    generation.write(record, old)
    check('what was absent in a record of that time is looked for once more', run() == ('done', 'repaired', [1]) and run() == ('reused', '', []))

    # gamedata.py by hand, after the player has opened a page
    late = os.path.join(RUNTIME, 'tables', 'DestinyCardGroupData.json')
    put(late, '{"deck": 1}')
    generation.refresh(RUNTIME, DUMP)
    check('gamedata.py by hand is written down', run() == ('reused', '', []) and 'tables/DestinyCardGroupData.json' in generation.current(RUNTIME)['files'])
    check('--fresh makes all again and keeps the late table', run(fresh=True) == ('done', '', [1, 3]) and get(late) == b'{"deck": 1}')

    # another version of the game: it is stopped in the first time, then in the second one, then it goes on
    before = in_use()
    make_dump(2)
    check('it is stopped in the first time', run(2, stopped(1, OSError('no disk')))[0] == 'failed no disk' and in_use() == before and whole())
    check('it is stopped in the second time', run(2, stopped(3, prepare.Failed('no Haven'))) == ('failed no Haven', '', [1, 3]) and in_use() == before)
    try: run(2, stopped(3, KeyboardInterrupt()))
    except KeyboardInterrupt: pass
    check('it is cancelled in the second time, which begins again', plays == [3] and in_use() == before)
    check('it goes on in the second time', run(2) == ('done', 'resumed', [3]) and whole())
    after = in_use()
    check('nothing of the other version is left', all(b'library 2' in text for text in after.values()) and not any('level_1_' in path for path in after))
    previous = os.path.join(WORK, 'previous')
    check('the one before is still there', {path: get(os.path.join(previous, path)) for path in generation.files(previous)} == before)

    # one time that brings too little
    def poor(first, args):
        client(first, args)
        if first == SECOND: shutil.rmtree(os.path.join(prepare.MAKING, 'levels'))
    make_dump(3)
    check('too few level scripts are not put to use', run(3, poor)[0].startswith('failed level scripts: only 0') and in_use() == after)
    check('and only the second time is done again', run(3) == ('done', 'resumed', [3]))
    make_dump(4)
    run(4, stopped(3, prepare.Failed('no Haven')))
    make_dump(5)
    check('what was begun with another version is not used', run(5) == ('done', '', [1, 3]))

    # it is stopped between any two moves while the new ones take their place
    before, real, version, number = in_use(), generation.move, 5, 0

    class Off(BaseException): pass
    while True:
        number, version, moves = number + 1, version + 1, 0

        def move(old, new):
            global moves
            if new.startswith(RUNTIME) and prepare.NEXT not in new:
                moves += 1
                if moves == number: raise Off
            real(old, new)
        make_dump(version)
        generation.move = move
        try: ended = run(version)[0]
        except Off: ended = None
        generation.move = real
        if ended: break
        journal = os.path.exists(os.path.join(WORK, generation.JOURNAL))
        if not journal or run(version) != ('reused', '', []) or not whole() or f'library {version}'.encode() not in in_use()['tables/SpaceData.json']:
            check(f'the power is off before move {number}', False)
    check(f'the power is off before each of the {number - 1} moves: the next try ends it', number > 9)

    # the files are in use: all goes back
    before, moves = in_use(), 0

    def busy(old, new):
        if old == os.path.join(RUNTIME, 'levels'): raise PermissionError('in use')
        real(old, new)
    make_dump(version + 1)
    generation.move = busy
    check('a file is in use: the old ones go back', run(version + 1)[0].startswith('failed the new files are ready') and in_use() == before and generation.current(RUNTIME))
    generation.move = real
    check('and the game does not start again for that', run(version + 1) == ('done', 'resumed', []) and whole())

    # files of somebody else in the folders that are exchanged
    put(os.path.join(RUNTIME, 'tables', 'mine.txt'), 'notes')
    make_dump(version + 2), run(version + 2)
    make_dump(version + 3), run(version + 3)
    kept = [os.path.join(at, name) for at, _, names in os.walk(WORK) for name in names if name == 'mine.txt']
    check('a file of the player in tables/ is set aside, not deleted', len(kept) == 1 and '.old1' in kept[0])

    # Windows can reserve hundreds of ports in a row for UDP only
    class Socket(socket.socket):
        def bind(self, address):
            if self.type == socket.SOCK_DGRAM and address[1] < prepare.PORTS[600]: raise PermissionError(10013, 'reserved')
            super().bind(address)
    prepare.socket = SimpleNamespace(socket=Socket, SOCK_DGRAM=socket.SOCK_DGRAM)
    try: check('600 ports in a row that are free for TCP but not for UDP are passed over', prepare.free_port() >= prepare.PORTS[600])
    finally: prepare.socket = socket

    # files from before there were records
    os.remove(os.path.join(RUNTIME, generation.RECORD))
    check('files without a record are made again', run(version + 3) == ('done', '', [1, 3]))
    with prepare.alone(): check('only one at a time', run()[0] == 'failed it is being prepared already')
    os.remove(os.path.join(DUMP, 'apk', 'base.apk'))
    before = in_use()
    check('no copy of the game', run()[0].startswith('failed the copy of the game cannot be read') and in_use() == before)
    check('the saves are as they were', get(os.path.join(RUNTIME, 'gate_db.json')) == get(os.path.join(RUNTIME, 'saves', 'Second.json')) == SAVE)
finally: shutil.rmtree(ROOT)
print('all right')
