"""python -I tools/test_fulminator.py: the mines, the storm, the skiff, how Vanok gets away and what he can do in the strike Fulminator (server/mines.py,
storm.py, courses.py, fulminator.py), without the game."""
import asyncio
import math
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402  (first: it puts server/ on the path)
import combat  # noqa: E402
import courses  # noqa: E402
import enemies  # noqa: E402
import fulminator  # noqa: E402
import mines  # noqa: E402
import missions  # noqa: E402
import storm  # noqa: E402
from simfight import check, clock  # noqa: E402

DUNGEON = 300205
if not missions.script(DUNGEON):
    sys.exit("No level script of the strike (JSS1): tools/gamedata.py makes it from your own copy of the game.")
timers = []  # (when, function, arguments)


class Loop:
    """What the server asks for later, by the clock of the tests."""
    def call_later(self, wait, what, *args):
        timers.append((clock[0] + wait, what, args))

    call_soon = lambda self, what, *args: self.call_later(0, what, *args)  # noqa: E731


asyncio.get_running_loop = Loop


def wait(seconds):
    end = clock[0] + seconds
    while due := [one for one in timers if one[0] <= end]:
        one = min(due, key=lambda timer: timer[0])
        timers.remove(one)
        clock[0] = max(clock[0], one[0])
        one[1](*one[2])
    clock[0] = end


def player():
    timers.clear()
    s = simfight.session()
    s.dungeon = s.mission = DUNGEON
    s.space_id = "test"
    s.guids[s.avatar_id] = 1
    s.arrived, s.position, s.last_seen = True, (-55.0, 22.0, 195.0), math.inf
    s.calls, s.props, s.kinds = [], {}, {}
    s.entity_call = lambda name, *args, eid=None: s.calls.append((name, args, eid))
    s.set_props = lambda eid, props: s.props.setdefault(eid, {}).update(props)
    s.set_attr = lambda eid, path, value, *kind: s.calls.append(("attr", (path, value), eid))
    s.call = lambda *args, **kwargs: None
    make = s.create_in_space

    def create(cls, props, position, eid=None):
        eid = make(cls, props, position, eid)
        s.kinds[eid], s.props[eid] = cls, dict(props)
        return eid
    s.create_in_space = create
    s.combat.refresh() if hasattr(s.combat, "refresh") else None
    s.combat.full, s.combat.life = {"hp": 1000.0, "shield": 500.0}, {"hp": 1000.0, "shield": 500.0}
    s.strikes.data = s.create_in_space("DungeonStrikeDataEntity", {}, s.position)
    return s


def there(s, kind):
    return [eid for eid, cls in s.kinds.items() if cls == kind and eid in s.guids]


story = missions.plan(DUNGEON)
things = missions.script(DUNGEON)

# the music
parts = [step["tune"][1][-2:] for step in story if "tune" in step]
check("the parts of the music in their order", parts == ["16", *(f"{n:02}" for n in range(1, 13))], True)

# the mines
s = player()
s.acts.begin(story[0])
laid = there(s, "TripMine")
check("ten mines", len(laid), 10)
first = next(eid for eid in laid if things[s.props[eid]["entityKey"]]["Edit"]["editName"] == "红线地雷1")
check("a beam goes where its mine looks", math.dist(s.props[first]["infaredEndpoint"], (-10.4, 19.0, 152.97)), 0.0, 0.05)
wait(1)
check("nobody has stepped into one", len(there(s, "TripMine")), 10)
s.position = (-10.4, 18.3, 156.9)  # both beams cross there
wait(0.3)
check("he has", s.props[first]["Status_state"], 3)
check("and it hurt", s.combat.life["shield"] < 500, True)
wait(2)
check("two are gone", len(there(s, "TripMine")), 8)
s.position = (0.0, 200.0, 0.0)
s.combat.life = {"hp": 1000.0, "shield": 500.0}
left = there(s, "TripMine")[0]
check("he can shoot at one", s.acts.hit(left, lambda kind: 1.0), True)
check("it does not hurt from afar", s.combat.life["shield"], 500.0)
check("but not twice", s.acts.hit(left, lambda kind: 1.0), False)
s.acts.begin(story[2])
wait(2)
check("the others stay for the next steps", len(there(s, "TripMine")), 7)

# Vanok gets away
s = player()
s.position = (100.0, 27.0, 180.0)
number = next(i for i, step in enumerate(story) if "flees" in step)
s.next_step(number)
vanok = s.helpers[0]
check("nothing hurts him, and he hurts nobody", s.enemies.find(vanok).led and s.enemies.find(vanok).immune, True)
wait(5.9)
check("he stays a while", not s.enemies.find(vanok).way and s.step == number, True)
wait(0.2)
check("he runs", len(s.enemies.find(vanok).way) == 4 and vanok not in s.helpers, True)
wait(1.5)
check("the player can go on meanwhile", s.step == number + 1 and vanok in s.guids, True)
wait(8)
check("he is gone", vanok in s.guids, False)

# the storm
s = player()
fight = next(i for i, step in enumerate(story) if "storm" in step)
s.position = story[fight]["back"][0]
s.next_step(fight)
wait(3)
tower, = there(s, "AnimationEntity")
volume, = there(s, "WeatherVolume")
check("the tower opens", s.props[tower]["action"] == "AnimationOpen", True)
check("it rains on him", ("attr", (["Weather_weather", volume.decode()], storm.RAIN), s.avatar_id) in s.calls, True)
check("the cables", sum(things[key]["Edit"]["editName"] in storm.CABLES for key in s.acts.scene), 4)
boss = s.fight[0]
s.enemies.find(boss).arrival = None

# the skiff
others = [enemy for _, wave, *_ in story[fight]["help"] for enemy in wave]
crew = s.acts.carry(others)
check("those on the deck come by ship", len(others) - len(crew), 4)
skiff, = there(s, "SpawnShip")
check("nobody can hurt it", skiff in s.monsters, False)
wait(4)
check("they are not there yet", len(s.helpers), 0)
wait(4)
check("they are", len(s.helpers), 4)
check("on the ground", all(abs(s.enemies.find(e).arrival[0][enemies.BORN_TO][1] - fulminator.FLOOR[1]) < 0.1 for e in s.helpers), True)
wait(6)
check("the ship has left", len(there(s, "SpawnShip")), 0)

s.next_step(fight + 1)
wait(1)
check("the same storm in the next step", len(there(s, "WeatherVolume")), 1)
s.next_step(fight)  # as if he had come back
wait(1)
check("and only one", len(there(s, "AnimationEntity")), 1)
s.acts.finished()
wait(0.1)
check("the tower closes", s.props[tower]["action"] == "AnimationClosing", True)
check("the music of the end", any(name == "Audio.PlayAudioByBank" and args[:2] == storm.MUSIC for name, args, _ in s.calls), True)
wait(5)
check("the rain is over", ("attr", (["Weather_weather", volume.decode()], storm.DRY), s.avatar_id) in s.calls, True)
check("no lightning is left", len(there(s, "SceneEffect")), 0)
wait(4)
check("no tower", len(there(s, "AnimationEntity")), 0)

# Leaving while the delayed end sequence is queued, before Acts is replaced.
s = player()
s.acts.begin(story[fight])
wait(2)
s.acts.finished()
wait(0.1)
s.acts.over()
late = []
s.list_append = lambda *args: late.append(args)
before = len(s.calls)
wait(10)
check("no weather updates after teardown", len(late) + len(s.calls) - before, 0)

s = player()
s.acts.begin(story[fight])
wait(2)
s.props[s.avatar_id] = {}
s.acts.over()
check("it does not rain on who has left", s.props[s.avatar_id].get("Weather_weather") == {}, True)
s.acts = courses.Acts(s)
before = len(s.calls)
wait(20)
check("and nothing of it happens later", len(s.calls), before)

# his blows, and the Marauders
blows = combat.secret("RG-Strike1_ThunderCaptain_Final")[1]
check("what he can do", len(blows), 4)
check("in the control room he only roars", list(combat.secret("RG-Strike1_ThunderCaptain_ControlRoom")[1]) == [fulminator.ROARS[0]], True)
s = player()
eid = s.enemies.add("RG-Strike1_ThunderCaptain_Final", (s.position[0] + 20.0, *s.position[1:]))
s.enemies.ready(eid)
vanok = s.enemies.find(eid)
vanok.sees, vanok.sure = enemies.IN_SIGHT, 0.0
hurts = []
s.combat.wound = lambda enemy, amount, *rest, **more: hurts.append(amount)
for skill, away, many in (("MS_Captain_Strike1_04", 5.0, 1), ("MS_Captain_Strike1_04", 9.0, 0)):
    s.enemies.put(vanok, (s.position[0] + away, *s.position[1:]))
    hurts.clear()
    vanok.strike.clear()
    s.combat.strike(vanok, skill, 0.0)
    s.combat.go_on(vanok, 60.0)
    check(f"his storm at {away} m", len(hurts), many)
    check("and costs twice as much as his blow", sum(hurts), 2 * many * max(vanok.blows["MS_Captain_Strike1_07"].damage.values()), 1.0)
s.enemies.put(vanok, (s.position[0] + 20.0, *s.position[1:]))
vanok.strike.clear()
s.combat.strike(vanok, "MS_Captain_06", 0.0)
s.combat.go_on(vanok, 60.0)
check("he leaps to the player, not into him", round(math.dist(vanok.pos, s.position), 1), combat.REACH)
s = player()
for kind, many in (("Common_Fallen_Marauder_Blade_Normal", 2), ("Common_Fallen_Dreg_Pistol_Normal", 0)):
    s.calls.clear()
    eid = s.enemies.add(kind, s.position)
    s.enemies.ready(eid)
    wait(2)
    check(kind, sum(name == "WorkFlow.StartEntityWorkFlow" for name, *_ in s.calls), many)

check("beside a beam", mines.beside((0.0, 1.0, 5.0), (0.0, 0.0, 0.0), (0.0, 0.0, 10.0)), 1.0)
simfight.done()
