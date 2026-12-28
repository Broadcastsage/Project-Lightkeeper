"""The operation on the train and the gun that shoots the ship down (server/train.py, server/guns.py): python -I tools/test_train.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import guns  # noqa: E402
import missions  # noqa: E402
import train  # noqa: E402

DUNGEON = 210901
if not missions.script(DUNGEON):
    sys.exit("No level script of 210901 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


things, plan = missions.script(DUNGEON), missions.plan(DUNGEON)
who = collections.Counter(enemy[0] for step in plan for enemy in step.get("enemies", ()))
check("nobody who is not on the game's list", not who - collections.Counter(missions.listed(DUNGEON)), True)
bosses = [at for at, step in enumerate(plan) if any(enemy[0].startswith(train.BOSS) for enemy in step.get("enemies", ()))]
seat = next(at for at, step in enumerate(plan) if "cannon" in step)
check("the boss, the gun, the boss again", bosses[0] < seat < bosses[1] and len(bosses) == 2, True)
check("he goes at the health with which he comes back", plan[bosses[0]]["until"] == plan[bosses[1]]["starts"], True)
check("no key that means something else in the prologue", "gun" in plan[seat], False)
check("a gun and a ship", [things[key]["Type"] for key in plan[seat]["cannon"][:2]] == ["GPChargeCannonEntity", "GP2SpaceShip"], True)


class Acts:
    def __init__(self):
        self.states = {}

    def set(self, key, state, **props):
        self.states[key] = state
        return key.encode()


class Session:
    dungeon, guids = DUNGEON, {train.GUN.encode()}

    def __init__(self):
        self.ammo = {guns.strikes.HAND: ["uid", 0, 0, 0]}

    def set_props(self, eid, props):
        pass

    def show_ammo(self, slot):
        pass


seated, now = [], [100.0]
guns.strikes.arm = lambda *a, **b: seated.append(True) or 2
guns.strikes.disarm = lambda *a: seated.pop()
guns.time = type("Clock", (), {"monotonic": staticmethod(lambda: now[0])})
acts, session = Acts(), Session()
gun = guns.Gun(session, acts, train.GUN, train.SHIP, 3)
check("the ship is open at place D", acts.states[train.SHIP], 5 * guns.PLACE + 80 + 256 + 2)
check("no hit counts while nobody sits there", gun.hit(gun.eid), False)
gun.use(b"another"), gun.use(gun.eid), gun.use(gun.eid)
check("he sits down once, at this gun", len(seated), 1)
check("with one bullet", session.ammo[guns.strikes.HAND][2:] == [1, 0], True)
results = []
for wait in (0.0, 0.2, 2.0, 2.0, 2.0):
    now[0] += wait
    results.append(gun.hit(gun.eid))
check("the third hit is the last, those of the same shell are one", results == [False, False, False, True, False], True)
gun.over()
check("his hands are empty and the ship is gone", not seated and acts.states[train.SHIP] == 2 * guns.PLACE + guns.THERE, True)
simfight.done()
