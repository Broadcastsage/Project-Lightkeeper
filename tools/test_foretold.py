"""The end of M13 (server/foretold.py), without the game: the arena, the two dreams and the way out."""
import math
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402  (it loads the server's modules in the right order)
import combat  # noqa: E402
import courses  # noqa: E402
import foretold  # noqa: E402
import missions  # noqa: E402
import prologue  # noqa: E402


def check(name, got, want):
    simfight.check(name, float(got), float(want))


things = missions.script(604701)
if not things:
    print("the level script is missing: nothing to test")
    sys.exit(0)
plan = missions.plan(604701)
films = [step["movie"] for step in plan if "movie" in step]
check("each film is there once, in order", films == [foretold.SPEECH, foretold.FILMS[0], foretold.GRAB, foretold.FILMS[1], foretold.OUTRO], True)
said = [line for step in plan for line in [*(name for _, name in step.get("lines", ())), *(ward[2] for ward in step.get("wards", ()) if ward[2])]]
every = sorted(row["id"] for row in combat.table("DialogData")["Data"].values() if row["id"].startswith("camp_ch03_M13_") and "IEC" not in row["id"])
check("he hears each line once, in the order of their numbers", said == every, True)
ahead = [step.get("at", (0.0,))[0] for step in plan[:[step.get("movie") for step in plan].index(foretold.SPEECH)] if "at" in step]
check("Zau'ul speaks right in front of the arena", foretold.WEST < ahead[-1] < -1800.0, True)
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

barred = next(at for at, step in enumerate(plan) if "breaks" in step)
wall = plan[barred - 1]["sets"][0][0]
check("a wall of magic bars the corridor, and goes when it is broken", plan[barred + 1]["sets"] == [(wall, courses.GONE)] and
      math.dist(missions.place(things[wall]), plan[barred]["at"]) < 10.0, True)
check("he does not wait for ever in front of it", plan[barred]["hold"] <= 180.0, True)

# Harrow's explanation is longer than the way on which he gives it
walker = simfight.session()
walker.dungeon = walker.mission = 604701
walker.position, heard = (0.0, 0.0, 0.0), []
for name in ("set_props", "entity_call", "end_node", "start_node", "teleport", "enter", "play_movie"):
    setattr(walker, name, lambda *what, **more: None)
walker.set_attr = lambda eid, path, value=None: heard.append(path[1][14:]) if path[0] == "Dialog_dialogData" and value else None
walker.create_in_space = lambda *what: b"thing"
walker.later = lambda *what: None
walker.settled, walker.step = True, 0  # its course is that of missions.plan
long = next(at for at, step in enumerate(plan) if any(line.endswith("_19") for _, line in step.get("lines", ())))
prologue.asyncio.get_running_loop = lambda: types.SimpleNamespace(call_later=lambda *what: None)
walker.next_step(long)
walker.next_step(long + 1)
while walker.spoken:
    walker.said(walker.spoken)
check(f"he hears all of it, although the next step has begun {heard}", heard == ["16", "17", "18", "19"], True)
again = []
walker.lines, walker.spoken, walker.settled = [], None, False  # on his way to the island
walker.later = lambda seconds, step, what: again.append((step, what)) if getattr(what, "__name__", "") == "say" else None
walker.next_step(long)
walker.next_step(long + 1)
walker.settled = True
for what in [what for step, what in again if step == walker.step]:  # what belongs to a step that is over does not come (later)
    what()
check("he hears it also if the way there took longer than the step", walker.spoken == "camp_ch03_M13_16", True)
walker.next_step(long)
walker.next_step([step.get("movie") for step in plan].index(foretold.SPEECH))
check("and nobody cuts him off", prologue.LONGEST > 55.0, True)
check("but nobody talks through a film", bool(walker.lines or walker.spoken), False)

# The sword of the last step
one = simfight.session()
one.dungeon = one.mission = 604701
one.position, armed, waits = (0.0, 0.0, 0.0), [], []
one.create_in_space = lambda *what: one.guids.setdefault(f"orb{len(one.guids)}".encode(), 0) or list(one.guids)[-1]
one.remove_entity = lambda eid: one.guids.pop(eid, None)
one.later = lambda seconds, step, what: waits.append(what)
for name in ("set_props", "entity_call", "say", "end_node", "start_node", "set_attr"):
    setattr(one, name, lambda *what, **more: None)
foretold.missions.importlib.import_module("strikes").arm = lambda who, form, *more, **loaded: armed.append(form) or "kinetic"
foretold.missions.importlib.import_module("strikes").disarm = lambda who, form, own: armed.append(own)


def pass_time():
    while waits:
        waits.pop(0)()


one.acts.begin(plan[-2])
pass_time()
check("he has the sword of M13 in his hands at the circle", armed == [foretold.SWORD] and len(one.acts.swords) == 1, True)
one.combat.dead = True
one.acts.dead(one)
check("whoever dies loses it", armed[-1] == "kinetic" and not one.acts.swords, True)
one.combat.dead = False
one.acts.revived(one)
pass_time()
check("and has it again when he gets up", armed[-1] == foretold.SWORD and len(one.acts.swords) == 1, True)
one.acts.begin(plan[-1])
check("afterwards he has his own weapon", armed[-1] == "kinetic" and not one.acts.swords, True)

# Two at the circle, and one of them leaves
friend = simfight.session()
friend.dungeon = friend.mission = 604701
friend.position = (0.0, 0.0, 0.0)
for name in ("set_props", "entity_call", "say", "end_node", "start_node", "set_attr", "remove_entity"):
    setattr(friend, name, lambda *what, **more: None)
friend.crew.host, one.crew.guests = one, [friend]
one.acts.begin(plan[-2])
pass_time()
check("both have a sword", set(one.acts.swords) == {one, friend}, True)
friend.crew.leave()
pass_time()
check("whoever leaves does not get it back a second later", set(one.acts.swords) == {one}, True)
mine = one.acts
mine.sheathe(one)
one.acts = None
mine.wield(one)
check("nor does the leader, when the mission is over", bool(mine.swords), False)
one.acts = mine

# It can always be finished
general = [{"movie": "gc_iec_m13_intro"}, {"go": "", "at": (0.0, 0.0, 0.0)}, {"movie": foretold.OUTRO}]
names = foretold.named(things)
for name in (foretold.HARROW, foretold.EGG, foretold.TAKES[0], foretold.SOLDIERS[0]):
    less = {key: thing for key, thing in things.items() if key != names[name]}
    check(f"without {name} it stays the general course", foretold.story(general, less) == general, True)
check("without a level script, too", foretold.story(general, {}) == general, True)
check("the three statues are there from the start", sum(names[name] in missions.platforms(604701) for name in foretold.STATUES), 3)
check("no film holds him for ever", all(step["timeout"] <= 60.0 for step in plan if step.get("movie") in (*foretold.FILMS, foretold.GRAB)), True)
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
made = []
session.create_in_space = lambda *what: made.append(what) or b"thing"
session.acts.begin(plan[barred])
target = next(look for kind, look, _ in made if kind == "Destructible")
check("the client shows it: the effect of the level script, and the state to which it belongs",
      target["Status_state"] == target["Status_stateToLogicList"][0]["logicStateID"] == 0 and target["Status_stateToLogicList"][0]["effectID"] == "e32124", True)
simfight.done()
