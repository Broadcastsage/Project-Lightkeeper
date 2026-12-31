"""The rooms at the end of the mission M11 (server/lethe.py), without the game: python -I tools/test_lethe_rooms.py [TABLES]
It needs runtime/levels, too."""
import os
import sys
import types
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import courses  # noqa: E402
import lethe  # noqa: E402
import missions  # noqa: E402

plan = missions.plan(604601)
if not plan:
    sys.exit("No level script of 604601 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got):
    simfight.check(name, float(bool(got)), 1.0)


things = missions.script(604601)
last = max(number for number, step in enumerate(plan) if "enemies" in step)
film, end = plan[last + 1], plan[last + 2:]
parts = [film, *end, *(what for step in end for _, what in step.get("soon", ()))]
check("the last film comes after the fight, and then the rooms", film.get("movie") == "iec_m11_outro" and not any("movie" in step for step in end))
check("the mission ends where one leaves", "go" in end[-1] and end[-1]["at"][0] < 880)
check("the rooms are below the arena", all(step["at"][1] < plan[last]["enemies"][0][1][1] - 150 for step in end))
check("who falls comes back to somewhere near, or above the shaft", all(-40 < step["back"][0][1] - step["at"][1] < 140 for step in end))
check("and is not taken for fallen where he should be", all(step["floor"] < min(step["at"][1], step["back"][0][1]) - 10 for step in end))
check("three bridges grow", sum(things[key]["Type"] == "M11CrystalBridge" for step in parts for key, _ in step.get("sets", ())) == 3)
walls = next(number for number, step in enumerate(end) if "walls" in step)
check("the map gets the walls with the small room, and loses them after it",
      end[walls]["levels"] == lethe.SMALL and end[walls + 1]["veils"] == lethe.SMALL)
there = set()
for step in end:
    for what in (step, *(what for _, what in step.get("soon", ()))):
        there |= {key for key, _ in what.get("sets", ())}
        check("only what is there moves", {key for key, _ in what.get("moves", ())} <= there)
check("whoever moves scenery says which", all(state.get("controlName") for step in end for key, state in step.get("sets", ())
                                             if things[key]["Type"] == "MovingLevelEntity"))


def session_():
    """A session that writes down what it would send."""
    session = simfight.session()
    session.waits, session.props, session.made, session.dies, session.over, session.attrs = [], [], [], [], [], []
    session.dungeon, session.step, session.back = 604601, 0, ((1.0, 2.0, 3.0), 0.0)
    session.later = lambda wait, step, what: session.waits.append((wait, what))
    session.held = lambda: session.over.append(1)
    session.say = lambda line=None: None
    session.combat.die = lambda killer, back, fallen=False: session.dies.append(back)

    def create(cls, known, spot, *more):
        eid = f"{cls}{len(session.made)}".encode()
        session.made.append((eid, cls, known))
        session.guids[eid] = len(session.made)
        return eid

    session.create_in_space = create
    session.remove_entity = lambda eid: session.guids.pop(eid, None)
    session.set_props = lambda eid, known: session.props.append((eid, known))
    session.set_attr = lambda eid, path, value, oper=None: session.attrs.append((path, value))
    return session


def run(session, wait):
    """What was to happen after so many seconds."""
    due = [one for one in session.waits if one[0] == wait]
    session.waits = [one for one in session.waits if one[0] != wait]
    for _, what in due:
        what()


session = session_()
room = session.acts.room = lethe.Room(session, *end[walls]["walls"])
check("the room is there, and nothing moves yet", [cls for _, cls, _ in session.made] == ["M11MovingWall"] and not session.props)
run(session, lethe.BEGINS)
check("the walls begin to move", session.props[-1][1]["Status_state"] == lethe.ACTIVE and session.props[-1][1]["startTime"] > 1e9)
run(session, lethe.DARK)
check("something looks at him", session.made[-1][1] == "SceneEffect")
for _ in range(5):  # the client says so with every picture
    session.cs_MovingWallResult(b"room", False)
check("the time is up", session.props[-1][1]["Status_state"] == lethe.LOST and [wait for wait, _ in session.waits].count(lethe.DIES) == 1)
run(session, lethe.DIES)
session.acts.dead()
check("he dies once", len(session.dies) == 1 and not session.over)
session.acts.revived()
check("he is back in a new room", session.made[-1][1] == "M11MovingWall" and not room.runs)
run(session, lethe.SILENT)
check("the clock of the first time means nothing now", not session.over)
run(session, lethe.AGAIN)
check("once more", room.runs and room.tries == 2)
session.cs_MovingWallResult(b"room", True)
session.cs_MovingWallResult(b"room", False)
check("he is out, and nothing can take that back", session.props[-1][1]["Status_state"] == lethe.WON and len(session.dies) == 1)
run(session, lethe.OUT)
check("then it goes on", len(session.over) == 1)

session = session_()
room = session.acts.room = lethe.Room(session, *end[walls]["walls"])
run(session, lethe.BEGINS)
for number in range(lethe.TRIES):
    session.cs_MovingWallResult(b"room", False)
    run(session, lethe.DIES)
    if number < lethe.TRIES - 1:
        session.acts.revived()
        run(session, lethe.AGAIN)
check("the third time he gets out in any case", session.props[-1][1]["Status_state"] == lethe.WON and len(session.dies) == lethe.TRIES - 1)
session.cs_MovingWallResult(b"room", False)
run(session, lethe.OUT)
check("but not before the client has shown it: it still needs the walls", not session.over)
session.cs_MovingWallResult(b"room", True)
session.cs_MovingWallResult(b"room", True)
run(session, lethe.OUT)
check("then it goes on, once", len(session.over) == 1)
check("also if the client never says so", [wait for wait, _ in session.waits].count(lethe.FREED) == 1)

session = session_()
room = session.acts.room = lethe.Room(session, *end[walls]["walls"])
run(session, lethe.BEGINS)
run(session, lethe.SILENT)
check("the client says nothing: he goes on", len(session.over) == 1 and not room.runs)
session.acts.room = None
session.cs_MovingWallResult(b"room", False)
check("nothing happens when there is no such room", len(session.over) == 1)

# all of it, one step after the other
session = session_()
session.mission, session.position = 604601, end[0]["at"]
session.call = lambda *what, **more: None
for name in ("start_node", "end_node", "entity_call", "reinforce"):
    setattr(session, name, lambda *what, **more: None)
real, courses.asyncio = courses.asyncio, types.SimpleNamespace(get_running_loop=lambda: types.SimpleNamespace(call_later=lambda *what: None))
for number, step in enumerate([film, *end]):
    session.step = number
    session.waits.clear()
    session.acts.begin(step)
    for _, what in sorted(session.waits, key=lambda one: one[0]):
        what()
courses.asyncio = real
state = {path[1]: value["state"] for path, value in session.attrs if path[0] == "SceneLevelVisibleData"}
check("at the end only these are left of the map", {name for name, one in state.items() if one == courses.SHOW} == {
    "10_final_a", "10_final_b_ets", "10_final_c_03_out", "10_final_c_03_island"})
kinds = {cls for _, cls, _ in session.made}
check("everything has been there", {"M11MovingWall", "M11RoomEnvController", "M11AnimationStatuaEntity", "MovingLevelEntity", "InteractEntity", "Door",
                                    "DungeonDataEntity", "M11CrystalBridge", "ProgressParabolaLauncherPad"} <= kinds)

# something that moves
session, timers, sent = session_(), [], []
session.call = lambda name, body, quiet=False: sent.append(name)
courses.asyncio = types.SimpleNamespace(get_running_loop=lambda: types.SimpleNamespace(call_later=lambda wait, what, *more: timers.append(what)))
now = [100.0]
courses.time = types.SimpleNamespace(monotonic=lambda: now[0], time=lambda: 1.7e9)
key, state = next((key, state) for step in end for key, state in step.get("sets", ()) if things[key]["Type"] == "MovingLevelEntity" and
                  things[key]["MovingEnt"]["moveTotalTime"] == 20.0)
session.acts.set(key, state)
check("the client gets no more of it than from the live server", not {"Type", "SHSampleOffsetVec3"} & session.made[-1][2].keys())
session.acts.change({"moves": [(key, None)]})
check("it starts", session.props[-1][1]["MovingEnt_state"] == courses.MOVES and len(sent) == 1)
now[0] += 10
timers.pop()()
check("it is on its way after half of the time", len(sent) == 2 and len(timers) == 1)
now[0] += 11
timers.pop()()
check("and then it stands", session.props[-1][1] == {"MovingEnt_curMovingDestPos": [], "MovingEnt_state": courses.STANDS} and not timers)
session.acts.data = b"data"
session.acts.change({"levels": ["one"], "veils": ["two"]})
check("parts of the map come and go", [(path[1], value["state"]) for path, value in session.attrs] == [("one", courses.SHOW), ("two", courses.HIDE)])
# a step with a key that means something else to the prologue did not begin: the last film never came
session, waits = simfight.session(), []
session.later = lambda wait, step, what: waits.append(wait)
for step in (film, *end):
    session.place_zev(step)
check("what the map hides is not taken for the Ghost", film["veils"] and not waits)
simfight.done()
