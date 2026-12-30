"""The end of the mission M11 (server/lethe.py), without the game: python -I tools/test_lethe_rooms.py [TABLES]
It needs runtime/levels, too."""
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import lethe  # noqa: E402
import missions  # noqa: E402

plan = missions.plan(604601)
if not plan:
    sys.exit("No level script of 604601 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got):
    simfight.check(name, float(bool(got)), 1.0)


last = max(number for number, step in enumerate(plan) if "enemies" in step)
end = plan[last + 1:]
check("the great sword is the last fight", plan[last]["enemies"][0][0].endswith("Boss_D"))
check("the rooms come after it, and then the film", [next(key for key in ("go", "hold", "movie") if key in step) for step in end] == ["go"] * 4 + ["hold"] + ["go"] * 4 + ["movie"])
check("they are below the arena", all(step["at"][1] < plan[last]["enemies"][0][1][1] - 150 for step in end[:-1]))
check("who falls comes back to somewhere near", all(abs(step["back"][0][1] - step["at"][1]) < 40 for step in end[:-1]))
check("and is not taken for fallen where he should be", all(step["floor"] < min(step["at"][1], step["back"][0][1]) - 10 for step in end[:-1]))
check("three bridges grow", sum(missions.script(604601)[key]["Type"] == "M11CrystalBridge" for step in end for key, _ in step.get("sets", ())) == 3)

session = simfight.session()
waits, props, dies, held = [], [], [], []
session.dungeon, session.step, session.back = 604601, 0, ((1.0, 2.0, 3.0), 0.0)
session.later = lambda wait, step, what: waits.append((wait, what))
session.held = lambda: held.append(1)
session.combat.die = lambda killer, back, fallen=False: dies.append(back) or session.acts.dead()
session.create_in_space = lambda cls, known, spot, *more: props.append(known) or session.guids.setdefault(cls.encode(), 0) or cls.encode()
session.set_props = lambda eid, known: props.append(known)
key, acts = end[4]["walls"], session.acts
acts.step = end[4]
acts.room = room = lethe.Room(session, key)
check("the walls begin to move", props[-1]["Status_state"] == lethe.ACTIVE and props[-1]["startTime"] > 1e9)
for _ in range(5):  # the client says so with every picture
    session.cs_MovingWallResult(b"room", False)
check("the time is up: he dies once", len(dies) == 1 and not held)
check("and the walls go back", props[-1] == {"Status_state": lethe.NOT_ACTIVE, "startTime": 0.0})
acts.revived()
waits.pop()[1]()
check("he is back: once more", props[-1]["Status_state"] == lethe.ACTIVE and room.runs)
session.cs_MovingWallResult(b"room", True)
session.cs_MovingWallResult(b"room", False)
check("he is out, and nothing can take that back", len(dies) == 1 and not held and waits[-1][0] == lethe.OUT)
waits.pop()[1]()
check("then it goes on", len(held) == 1)
held.clear()
acts.room = room = lethe.Room(session, key)
for number in range(lethe.TRIES):
    session.cs_MovingWallResult(b"room", False)
    if room.lost < lethe.TRIES:
        acts.revived()
        waits.pop()[1]()
check("the third time he gets out in any case", len(held) == 1 and len(dies) == 1 + lethe.TRIES - 1)
held.clear()
waits.clear()
acts.room = room = lethe.Room(session, key)
quiet = next(what for wait, what in waits if wait == lethe.SILENT)
quiet()
check("the client says nothing: he goes on", len(held) == 1 and not room.runs)
quiet()
check("but only once", len(held) == 1)
acts.room = None
session.cs_MovingWallResult(b"room", False)
check("nothing happens when there is no such room", len(held) == 1)
simfight.done()
