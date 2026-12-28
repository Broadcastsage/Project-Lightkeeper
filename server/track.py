"""The operation on the tracks (dungeon 210401, level script `Primary1_Prison_Track2`) and its Servitor. Nobody has recorded it.
From the client: a platform carries the player (玩家移动平台), and the enemies come on platforms of their own (移动平台 and the number of the part):
the groups of the parts 2 and 3 stand where those end. From his platform one shoots at them: no way leads there. The Servitor is in three places, at
the end of part 2, of part 3 and in part 4 (P2Boss, P3Boss, P4Boss; a fourth one, "opening act", only plays a part), and part 4 has four waves around
it, 1, 2, 3 and 5.
Ours: where the platform stops in part 3 (THIRD), that it goes on to the respawn point of part 4, and that he is put on the second one after part 1. That the platforms of the enemies
are there from the start. That it is always the same Servitor: it flees twice, with two thirds and with one third of its health, and the waves of
part 4 come while he fights it and not before."""
import math
import re

import missions

DUNGEON = 210401
BOSS = "GP-Track_Fallen_Servitor_Boss"
FLEES = 0.66, 0.33  # what it has left then
WAVES = 0.27, 0.19, 0.1  # when the second, the third and the last wave of part 4 come. The first one is there with it
WAVE = re.compile(r"P4刷怪(\d)-\d")
CARS = "玩家移动平台0", "玩家移动平台2"  # what carries him in part 1, and in the others
THEIRS = re.compile(r"移动平台\d-\d+$")
THIRD = 219.887, 5.526, -215.0  # the groups of part 3 are 20 to 50 m from here, those of part 2 are 29 to 49 m from the platform there
FOURTH = 128.941, 5.526, -257.972  # the respawn point of part 4 (阶段复活点). There is no ground, so a platform has to be there
UP = 2.0  # metres from the place of a platform to somebody who stands on it, and a little more
NEAR = 9.0  # metres


def name(thing):
    return (thing.get("Edit") or {}).get("editName") or ""


def platforms(found, things):
    """What moves (missions.platforms): only what carries the player does. Those of the enemies are where they end."""
    for key, (_, stops) in list(found.items()):
        if name(things[key]) == CARS[1]:
            found[key] = missions.RIDE, [*stops, THIRD, FOURTH]
        elif THEIRS.match(name(things[key])):
            found[key] = missions.STAY, stops[-1:]
    return found


def stop(things, car, number):
    """Where he stands on a platform at one of its stops."""
    key = next(key for key, thing in things.items() if name(thing) == car)
    x, y, z = missions.platforms(DUNGEON)[key][1][number]
    return x, y + UP, z


def go(spot, to, **more):
    """A step that leads to a place on a platform. He looks at what comes then, and comes back there."""
    back = spot, math.atan2(to[0] - spot[0], to[2] - spot[2])
    return {"go": missions.GO, "at": spot, "range": NEAR, "back": back, "floor": spot[1] - 60, **more, **({"take": back} if "take" in more else {})}


def story(plan, things):
    """The course of the operation (missions.plan), but from the platform and with one Servitor instead of three."""
    fights = [step for step in plan if "enemies" in step]
    first, second, third = (number for number, step in enumerate(fights) if any(enemy[0] == BOSS for enemy in step["enemies"]))
    leaves = next(number for number, step in enumerate(plan) if "take" in step)  # to part 2
    begins = sum("enemies" in step for step in plan[:leaves])
    waves = {}
    spots = {tuple(missions.place(thing)): match[1] for thing in things.values() if (match := WAVE.match(name(thing)))}
    for step in fights[second + 1:third]:
        for enemy in step["enemies"]:  # each stands around the point of his group
            near = min(spots, key=lambda spot: math.dist(spot, enemy[1]))
            waves.setdefault(spots[near], []).append(enemy)
    wave, *others = (waves[number] for number in sorted(waves))
    at = lambda number: fights[number]["enemies"][0][1]  # noqa: E731
    return [plan[0], go(stop(things, CARS[0], -1), at(0)), *fights[:begins],
            go(stop(things, CARS[1], 0), at(begins), take=True), *fights[begins:first], {**fights[first], "until": FLEES[0]},
            go(stop(things, CARS[1], -2), at(first + 1)), *fights[first + 1:second], {**fights[second], "starts": FLEES[0], "until": FLEES[1]},
            go(stop(things, CARS[1], -1), at(third)), {**fights[third], "starts": FLEES[1], "enemies": [*fights[third]["enemies"], *wave],
                                                       "help": list(zip(WAVES, others))}]
