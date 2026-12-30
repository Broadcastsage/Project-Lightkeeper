"""The last part of the raid with the Ahamkara (dungeon 200503, 200506 is the harder form). Nobody has recorded it.
From the client: the Ahamkara and the chest are in the middle of the first hall, and there are two rooms high above it and a place that the level
script calls "inside the ball", with six waves. The general plan left the Ahamkara out, because the game's list has his name with "Test" at its end.
Ours: that one meets him first and last, at what health he goes, and that the player is put in the hall again. Not done: the six places to
capture in the hall, the balls that one carries, the flight through the tunnel, and his long tentacles (CompositeMonster)."""
import math

import missions

BOSS, LISTED, HALF = "GH2_Cabal_Ahamkara_Boss", "GH2_Cabal_Ahamkara_Boss_Test", 0.5
PLACE, NEAR, FALL = "开场占领点2", 9.0, 60.0  # the place to capture on the side where he comes from; metres


def name(thing):
    return (thing.get("Edit") or {}).get("editName") or ""


def story(plan, things):
    """The course of the raid's last part (missions.plan)."""
    boss = next(tuple(missions.place(thing)) for thing in things.values() if thing.get("PrefabID") == BOSS)
    hall = next(tuple(missions.place(thing)) for thing in things.values() if name(thing) == PLACE)
    back = hall, math.atan2(boss[0] - hall[0], boss[2] - hall[2])
    go = {"go": missions.GO, "at": hall, "range": NEAR, "back": back, "floor": hall[1] - FALL}
    fight = {**next(step for step in plan if "enemies" in step), "enemies": [(BOSS, boss, 270.0)]}
    first = next(at for at, step in enumerate(plan) if "take" in step)  # up to the first room
    return [*plan[:first], go, {**fight, "until": HALF}, *plan[first:], {**go, "take": back}, {**fight, "starts": HALF}]
