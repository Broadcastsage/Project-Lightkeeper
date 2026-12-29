# test_finalchoice.py: the mission Final Choice (server/finalchoice.py) and the two kinds of steps that it brought: things to use, and pictures
# in two halves. Needs runtime/tables and the level script Estela_Quest03_LOOP; without them it says so and ends.
import asyncio, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server'))
import gate, combat, courses, finalchoice, missions

# The lines that the client has shown when it was told to (DialogData has none of them)
HEARD = ('01 03 04 05 06 06_1 07 09 10 11 14 15 16 17 18 18_1 20 21 21_1 22 23 24 25').split()
fails = passed = 0


def check(name, got, want):
    global fails, passed
    if got == want:
        passed += 1
    else:
        fails += 1
        print(f'FAIL {name}: {got!r}, not {want!r}')


story = missions.plan(finalchoice.MISSION)
if not story:
    print('the level script Estela_Quest03_LOOP is missing: nothing tested'); sys.exit(0)
script = missions.script(finalchoice.MISSION)


class Session:
    """What a step needs of prologue.Prologue."""
    dungeon, avatar_id, position, spaceno, step = finalchoice.MISSION, b'me', (0.0, 0.0, 0.0), 6037, 0

    def __init__(self):
        self.guids, self.monsters, self.fight, self.helpers, self.made, self.props, self.over, self.story = {}, {}, [], [], {}, [], 0, story

    def create_in_space(self, cls, props, spot):
        eid = b'e%d' % len(self.made)
        self.made[eid] = self.guids[eid] = cls, props
        return eid

    def remove_entity(self, eid): del self.guids[eid]
    def set_props(self, eid, props): self.props.append((eid, props))
    def later(self, wait, step, act): act()
    def held(self): self.over += 1
    def say(self, line): pass
    def entity_call(self, *args, **more): pass
    def create_character(self, npc, *rest): return None


def only(step, *keys):
    return {key: step[key] for key in keys}


async def run():
    gathers = [step for step in story if 'gathers' in step]
    check('things to use', [len(step['gathers'][1]) for step in gathers], [1, 5, 1, 1, 1, 1])
    session = Session(); acts = courses.Acts(session)
    wood = gathers[1]
    acts.begin(only(wood, 'gathers'))
    there = list(acts.gathers)
    check('five pieces lie there', len(there), 5)
    check('each has a button', [session.guids[eid][1]['Interact_cfgs'][0]['interactID'] for eid in there], [finalchoice.TAKE] * 5)
    acts.use(b'other')
    for eid in there[:4]:
        acts.use(eid)
    check('one is left', (len(acts.gathers), session.over, len(session.guids)), (1, 0, 1))
    acts.use(there[0])
    check('a second time does nothing', len(acts.gathers), 1)
    acts.use(there[4])
    check('with the last one it goes on', (session.over, len(session.guids)), (1, 0))
    acts.begin(only(wood, 'gathers'))
    acts.begin({})
    check('too late: they are gone', (len(acts.gathers), len(session.guids)), (0, 0))

    pictures = [step for step in story if 'aligns' in step]
    check('four pictures', len({step['aligns'] for step in pictures}), 4)
    for step in pictures:
        session = Session(); acts = courses.Acts(session)
        acts.begin(only(step, 'aligns'))
        kinds = sorted(cls for cls, _ in session.guids.values())
        check('two halves and the puzzle', kinds, ['SceneEffectJigsawPuzzleEntity', 'SceneModelEffect', 'SceneModelEffect'])
        puzzle = script[step['aligns']]['Property']
        check('the halves have their keys', {props['entityKey'] for cls, props in session.guids.values() if cls == 'SceneModelEffect'},
              {puzzle['leftEff'], puzzle['rightEff']})
        acts.solve(b'other')
        check('another one', session.over, 0)
        eid = acts.aligns
        acts.solve(eid)
        acts.solve(eid)
        check('solved, once', (session.over, session.props), (1, [(eid, {'isFinish': True})]))
    session = Session(); session.acts = acts = courses.Acts(session)
    acts.begin(only(pictures[0], 'aligns'))
    acts.begin(only(pictures[1], 'aligns'))
    check('not found in time: the next one', len(session.guids), 3)

    heard = {'side_char_Estela_quest03_' + name for name in HEARD}
    check('lines that the client has', {line for step in story for _, line in step.get('lines', ())} - heard, set())
    check('conversations, too', {step['chat'] for step in story if 'chat' in step} - heard, set())
    check('what a target takes', finalchoice.WEAK in combat.table('BasePrefab/MonsterPrefab'), True)
    check('the call of the client', callable(getattr(gate.GateSession, 'cs_Finish', None)), True)

asyncio.run(run())
print(f'{passed} passed, {fails} failed')
sys.exit(bool(fails))
