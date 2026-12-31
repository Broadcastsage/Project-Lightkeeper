"""python -I tools/test_live_missions.py: what the recordings of "Unsheathed" and "Surrounded" show (server/unsheathed.py, rescue.py, docs/unsheathed.md,
docs/missions.md), without the game."""
import asyncio
import collections
import json
import math
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402  (first: it puts server/ on the path)
import combat  # noqa: E402
import enemies  # noqa: E402
import missions  # noqa: E402
import rescue  # noqa: E402
import unsheathed  # noqa: E402
from simfight import check, clock  # noqa: E402

UNSHEATHED, SURROUNDED = 601901, rescue.MISSION
if not (missions.script(UNSHEATHED) and missions.script(SURROUNDED)):
    sys.exit("No level scripts of the missions (Sword, M3): tools/gamedata.py makes them from your own copy of the game.")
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


def player(dungeon):
    timers.clear()
    s = simfight.session("h308")
    s.dungeon = s.mission = dungeon
    s.space_id = "test"
    s.guids[s.avatar_id] = 1
    s.arrived, s.settled, s.last_seen = True, True, math.inf
    s.calls, s.props, s.kinds, s.heard = [], {}, {}, []
    s.entity_call = lambda name, *args, eid=None: s.calls.append((name, args, eid))
    s.set_props = lambda eid, props: s.props.setdefault(eid, {}).update(props)
    s.call = lambda *args, **kwargs: None

    def attr(eid, path, value, *kind):
        if path[0] == "Dialog_dialogData" and value:
            s.heard.append(path[1].rpartition("_M2_")[2])
            Loop().call_later(1.0, s.said, path[1])
    s.set_attr = attr
    make = s.create_in_space

    def create(cls, props, position, eid=None):
        eid = make(cls, props, position, eid)
        s.kinds[eid], s.props[eid] = cls, dict(props)
        return eid
    s.create_in_space = create
    s.combat.full, s.combat.life = {"hp": 1000.0, "shield": 500.0}, {"hp": 1000.0, "shield": 500.0}
    return s


def kinds(s, those):
    return collections.Counter(s.enemies.find(eid).prefab_id for eid in those)


def step_with(story, key, value=None):
    return next(number for number, step in enumerate(story) if key in step and value in (None, step[key]))


def ghosts(s):
    return [eid for eid, cls in s.kinds.items() if cls == "SpawnShip"]


# ---- Unsheathed ----
STORY, things = unsheathed.STORY, missions.script(UNSHEATHED)
lines = [line for step in STORY for _, line in step.get("lines", ())] + [line for step in STORY for _, line in step.get("cries", ())]
check("its lines, each of them once", len(lines) == len(set(lines)) == 26, True)
known = json.dumps(combat.table("DialogData"))
check("the client knows them", all(f'"{line}"' in known for line in lines), True)
check("the doors and the Skiffs are in the level script", all(key in things for key in [
    *(key for step in STORY for key in step.get("doors", ())), *(key for key, _ in unsheathed.SKIFFS)]), True)
check("a Skiff is above the place where its crew lands", all(
    math.dist(missions.place(things[key])[::2], spot[::2]) < 12 and missions.place(things[key])[1] > spot[1] + 10 for key, spot in unsheathed.SKIFFS), True)
GROUND = {"RIGHT": -37.43, "MIDDLE": -36.75, "LEFT": -37.6, "FAR": -35.78, "NEAR": -35.35, "BEYOND": -36.67, "BEFORE": -36.67}  # measured in the game
check("they land on the ground", all(abs(getattr(unsheathed, name)[1] - high) < 0.2 for name, high in GROUND.items()), True)
check("he hears the last line to its end", STORY[-1]["hold"] + 5 > STORY[-1]["lines"][0][0] + 11.4, True)

# the doors
s = player(UNSHEATHED)
s.position = (0.0, 500.0, 0.0)
s.next_step(1)
check("five doors are shut", sorted(s.props[eid]["Status_state"] for eid in s.doors.values()) == [0, 0, 16, 16, 16], True)
s.next_step(step_with(STORY, "guard") + 1)
check("that behind the Servitor opens", s.props[s.doors[unsheathed.SEWER]]["Status_state"], 1)
above = next(number for number, step in enumerate(STORY) if step.get("hold") == 14 and number < len(STORY) - 1)
s.next_step(above - 2)
s.next_step(above)
check("the way down is still shut", (s.props[s.doors[unsheathed.FIRST]]["Status_state"], s.props[s.doors[unsheathed.SECOND]]["Status_state"]) == (32, 16), True)
wait(13.9)
check("they talk meanwhile", s.step == above and s.heard[-3:] == ["53", "54", "53_1"], True)
wait(0.3)
check("and it opens", s.step == above + 1 and s.props[s.doors[unsheathed.SECOND]]["Status_state"] == 32, True)

# the shield of the Captains
wait(1)
s.next_step(above + 2)
captain = s.fight[0]
check("a Captain has a Solar shield", s.props[captain]["shieldType"], 2)
check("of 165 on 522", s.props[captain]["maxshield"] / s.full[captain], 165 / 522)
check("nobody else has one", s.props[captain]["maxshield"] > 0 and not s.shields.props(unsheathed.DREG, 75.0), True)
s.next_step(above + 3)
check("four Shanks and four Dregs with the second one", sorted(kinds(s, s.fight).values()) == [1, 4, 4], True)
wait(12.5)
check("and Wretches a little later", kinds(s, s.helpers)[unsheathed.WRETCH], 3)

# the defence
hold = step_with(STORY, "zone")
s = player(UNSHEATHED)
s.position = STORY[hold]["at"]
s.next_step(hold)
wait(6)
check("two Skiffs are there, nobody has jumped", len(ghosts(s)) == 2 and not s.helpers, True)
wait(1)
check("two Captains first", kinds(s, s.helpers) == {unsheathed.CAPTAIN: 2}, True)
wait(6)
check("then Dregs from both sides", kinds(s, s.helpers) == {unsheathed.CAPTAIN: 2, unsheathed.DREG: 6}, True)
wait(35)
check("all of them", kinds(s, s.helpers) == {unsheathed.CAPTAIN: 6, unsheathed.DREG: 21}, True)
check("seven Skiffs", len(ghosts(s)), 7)
check("on the ground where their places are", all(
    min(math.dist(s.enemies.find(eid).arrival[0][enemies.BORN_TO], spot) for _, spot in unsheathed.SKIFFS[:3]) < 4 for eid in s.helpers), True)
wait(7)
check("it is not over yet", s.step, hold)
wait(3.0)
check("after 56 seconds it is", s.step, hold + 1)
check("Zev has said both lines", s.heard == ["73", "73_1"], True)

s = player(UNSHEATHED)
s.position = STORY[hold]["at"]
s.next_step(hold)
wait(20)
s.position = (-300.0, -36.0, -389.5)
wait(60)
check("without him it does not go on", s.step, hold)
s.position = STORY[hold]["at"]
wait(34)
check("nor does it begin anew", s.step, hold)
wait(5)
check("it goes on from there", s.step, hold + 1)

# Sabikis
s = player(UNSHEATHED)
s.position = (-345.1, -36.1, -389.2)
s.next_step(step_with(STORY, "fight", "Defeat Sabikis, the Patroller."))
wait(1)
check("four Wretches are with him", kinds(s, s.helpers) == {unsheathed.WRETCH: 4}, True)
wait(15)
check("only the crews of the Skiffs come with one", len(ghosts(s)), 2)
check("then two Skiffs and more of them", kinds(s, s.helpers) == {unsheathed.WRETCH: 12, unsheathed.DREG: 6, unsheathed.CAPTAIN: 2}, True)
sabikis = s.fight[0]
for number, line in enumerate(("74", "77")):
    ships, before = len(ghosts(s)), len(s.helpers)
    s.acts.hurt(sabikis, 0.65 * s.full[sabikis] if not number else 0.32 * s.full[sabikis])
    s.reinforce(STORY[s.step]["help"][number][1])
    wait(6)
    check(f"part {number + 2}: two Skiffs with three Dregs each, and twelve others", (len(ghosts(s)) - ships, len(s.helpers) - before) == (2, 18), True)
    check(f"part {number + 2}: its line", s.heard[-1] == line, True)

# ---- Surrounded ----
story, things = missions.plan(SURROUNDED), missions.script(SURROUNDED)
flight, last = step_with(story, "until"), step_with(story, "wards")
check("the boss flees with 60 %", story[flight]["until"], 0.6)
s = player(SURROUNDED)
s.position = story[last]["back"][0]
s.next_step(last)
boss = s.fight[0]
check("he is back with as much", s.monsters[boss] / s.full[boss], 0.6)
check("one Servitor protects him, with others about", s.enemies.find(boss).immune and kinds(s, s.helpers)["M3_Fallen_Servitor_Head_Support_Elite"] == 1, True)
for one in ("Pistol", "Servitor"):  # the Dregs do not protect him
    if one == "Servitor":
        check("he is still protected without a Dreg", s.enemies.find(boss).immune, True)
    eid = next(eid for eid in s.helpers if one in s.enemies.find(eid).prefab_id)
    s.monsters[eid] = 0
    s.acts.gone(eid)
check("with the Servitor dead he can be hurt, whatever Dregs are left", s.enemies.find(boss).immune, False)
before = set(s.helpers)
check("until he has 30 %", s.acts.hurt(boss, 0.1 * s.full[boss]) / s.full[boss], 0.3)
check("then three of them protect him", s.enemies.find(boss).immune and kinds(s, set(s.helpers) - before) == {"M3_Fallen_Servitor_Head_Support_Elite": 3}, True)

# the mines
bridge = step_with(story, "mines")
check("sixteen mines, all in the level script", len(rescue.MINES) == 16 and all(things[key]["Type"] == "TripMine" for key, _ in rescue.MINES), True)
s = player(SURROUNDED)
s.position = (0.0, 500.0, 0.0)
s.next_step(bridge)
laid = [eid for eid, cls in s.kinds.items() if cls == "TripMine"]
check("they are there", len(laid), 16)
one = next(eid for eid in laid if s.props[eid]["entityKey"] == rescue.MINES[0][0])
check("a beam ends where it did in the recording", math.dist(s.props[one]["infaredEndpoint"], (-79.333, 61.770, 68.209)), 0.0, 0.1)
s.position = tuple(a - b for a, b in zip(missions.place(things[rescue.MINES[0][0]]), (0.0, 1.0, 0.0)))
wait(0.3)
check("who walks into it sets it off", s.props[one]["Status_state"], 3)
check("and it hurts", s.combat.life["shield"] < 500, True)

# the shields
for prefab in (rescue.SERVITOR, rescue.ELITE):
    made = s.shields.props(prefab, 785.0)
    check(f"{prefab} has a Solar shield", (made["shieldType"], round(made["maxshield"])) == (2, 157), True)
check("the Captain with the Molten Welder has none", bool(s.shields.props(rescue.CAPTAIN, 785.0)), False)
s.dungeon = 601401
check("nor has anybody elsewhere because of this", bool(s.shields.props(rescue.SERVITOR, 785.0)), False)
simfight.done()
