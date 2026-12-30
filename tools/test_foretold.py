"""The end of M13 (server/foretold.py), without the game: the arena, the two dreams and the way out."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402  (it loads the server's modules in the right order)
import foretold  # noqa: E402
import missions  # noqa: E402


def check(name, got, want):
    simfight.check(name, float(got), float(want))


things = missions.script(604701)
if not things:
    print("the level script is missing: nothing to test")
    sys.exit(0)
plan = missions.plan(604701)
films = [step["movie"] for step in plan if "movie" in step]
check("each film is there once, in order", films == ["gc_iec_m13_intro", foretold.FILMS[0], foretold.GRAB, foretold.FILMS[1], foretold.OUTRO], True)
arena = next(step for step in plan if step.get("enemies") and step["enemies"][0][0] == foretold.PUPPET)
check("the puppet has the six groups of soldiers", [bool(group) for _, group, _ in arena["wards"]] == [True] * 6, True)
check("they come left and right in turn", all((group[0][1][2] > -46) == (at % 2 == 0) for at, (_, group, _) in enumerate(arena["wards"])), True)
last = plan[plan.index(arena):]
check("the first dream comes before the second", [step["take"][0][1] > 400 for step in last if "take" in step][:2] == [True, False], True)
check("each dream ends with something to take, and then a film", all("movie" in plan[plan.index(step) + 1] for step in last if "gathers" in step) and
      sum("gathers" in step for step in last) == 2, True)
check("Harrow is there in the second dream, and gone after it", [len(step["people"]) for step in last if "people" in step] == [1, 0], True)
check("eight puppets in the end", max(sum(enemy[0] != foretold.PHANTOM for enemy in step.get("stands", ())) for step in last), 8)
check("nobody has to kill the phantom", not any(enemy[0] == foretold.PHANTOM for step in plan for enemy in step.get("enemies", ())), True)
check("the circle is shot at the very end", "breaks" in plan[-2], True)
check("he falls only below where he comes back to life", all(step["floor"] < step["back"][0][1] for step in last if "back" in step), True)
check("the directions in which he gets up are radians", all(abs(step["back"][1]) <= 3.2 for step in plan if "back" in step), True)

# It can always be finished
general = [{"movie": "gc_iec_m13_intro"}, {"go": "", "at": (0.0, 0.0, 0.0)}, {"movie": foretold.OUTRO}]
names = foretold.named(things)
for name in (foretold.HARROW, foretold.EGG, foretold.TAKES[0], foretold.SOLDIERS[0]):
    less = {key: thing for key, thing in things.items() if key != names[name]}
    check(f"without {name} it stays the general course", foretold.story(general, less) == general, True)
check("without a level script, too", foretold.story(general, {}) == general, True)
check("the three statues are there from the start", sum(names[name] in missions.platforms(604701) for name in foretold.STATUES), 3)
check("what one takes or shoots does not hold him up for ever", all(step["hold"] <= 180.0 for step in last if "hold" in step), True)
session = simfight.session()
session.dungeon = session.mission = 604701
session.position = (0.0, 0.0, 0.0)
moved = []
session.teleport = lambda spot, yaw: moved.append(tuple(spot))
for name in ("set_props", "entity_call", "pick", "say", "end_node", "start_node"):
    setattr(session, name, lambda *what, **more: None)
stuck = []
for number, step in enumerate(plan):
    if number > plan.index(arena) and "back" in step:
        session.step, session.back = number, step["back"]
        session.combat.dead = False
        session.combat.die(None, session.back)
        session.combat.revive()
        where = step.get("at") or step["enemies"][0][1]
        if session.combat.dead or abs(moved[-1][1] - where[1]) > 25.0 or session.step != number:
            stuck.append(number)
check(f"whoever dies gets up in the same part, and goes on {stuck}", len(stuck), 0)
simfight.done()
