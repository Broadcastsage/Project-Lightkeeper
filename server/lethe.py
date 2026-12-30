"""The end of the mission M11 (dungeon 604601): deep below the arena, after the great sword. Nobody has recorded it.
From the client: the rooms are the folder "10_Final" of the level script, and its respawn points 13 to 21 say in which order: a hall with statues, a
second one with a door and a shaft behind it, a passage, a small room, and a big one with three bridges of crystal and a way out. The small room is
an entity (M11MovingWall) that does nearly all of it: from its startTime on the walls come closer, a button appears for whoever stands in front of the
right one, and after three blows he is out. The client says how it went (MovingWallResult).
Ours: that he is brought from the shaft to the passage, that the statues move, the doors open and the bridges grow when he comes near, how long that
takes, that the third time the room lets him out in any case, and the words of the objective."""
import math
import time

import missions

ACTIVE, NOT_ACTIVE = 2, 1  # Status_state (UConst.SceneEntityStatus)
OUT = 11.0  # seconds: the last blow and what follows it (M11MovingWall._OnClickedStep3: 10.667)
AGAIN = 1.0  # after he is back
TRIES = 3  # ours: nobody gets stuck here
SILENT = 60.0  # the walls need 24 for all of it: if the client has said nothing by then, he goes on
LONG = 240.0
DEEP = 25.0


class Room:
    """The small room with the walls, for a session's player. The step is over when he is out."""
    def __init__(self, session, key):
        self.session, self.key, self.lost, self.runs, self.tries = session, key, 0, False, 0
        self.start()

    def start(self):
        self.runs, self.tries = True, self.tries + 1
        self.session.acts.set(self.key, {"Status_state": ACTIVE, "startTime": time.time()})
        self.session.later(SILENT, self.session.step, lambda number=self.tries: self.silent(number))

    def silent(self, number):
        if self.runs and number == self.tries:
            self.session.log("lethe: the client has not said how it went")
            self.stop()
            self.leave()

    def result(self, out):
        """The client says how it went. When the time is up it does so many times a second."""
        if not self.runs:
            return
        self.runs = False
        if out:
            self.session.later(OUT, self.session.step, self.leave)
            return
        self.lost += 1
        self.stop()
        if self.lost >= TRIES:
            self.leave()
        else:
            self.session.combat.die(None, self.session.back)

    def leave(self):
        """He is out, and it gets light in the big room behind it."""
        for key, thing in missions.script(self.session.dungeon).items():
            if thing["Type"] == "M11RoomEnvController":
                self.session.acts.set(key, {"Status_state": ACTIVE, "startTime": time.time()})
        self.session.held()

    def stop(self):
        """The walls are where they were."""
        self.runs = False
        if self.key in self.session.acts.scene:
            self.session.acts.set(self.key, {"Status_state": NOT_ACTIVE, "startTime": 0.0})

    def dead(self):
        if self.runs:
            self.stop()

    def revived(self):
        self.session.later(AGAIN, self.session.step, self.start)


def story(plan, things):
    """The course of the mission (missions.plan), with its end."""
    named = {}
    for key, thing in things.items():
        named.setdefault((thing.get("Edit") or {}).get("editName"), []).append(key)

    def at(name, low=False):
        """Two respawn points are called 13. The one that is meant is the lower one."""
        return min((tuple(missions.place(things[key])) for key in named[name]), key=lambda spot: spot[1])

    def back(number, towards):
        spot = at(f"阶段复活点_{number}")
        return spot, math.atan2(towards[0] - spot[0], towards[2] - spot[2])

    def sets(state, *names):
        return [(named[name][0], state) for name in names]

    def way(to, near, since, *shows, **more):
        return {"go": missions.GO, "at": to, "range": near, "back": since, "floor": min(to[1], since[0][1]) - DEEP, "sets": [*shows], **more}

    statues, door, shaft = at("阶段复活点_16"), at("阶段复活点_17"), at("阶段复活点_14")
    passage, room, hall = at("阶段复活点_15"), at("指引Entity"), at("阶段复活点_21")
    gate = at("分段抛物线弹射板_10_f")
    first, second, third, small = back(13, statues), back(14, door), back(15, room), back(19, room)
    bridges = [at(f"M11水晶桥_10_{letter}") for letter in "ABC"]
    end = [
        way(statues, 8, first, *sets(ACTIVE, "M11动画雕像_10_a1", "M11动画雕像_10_a2", "M11动画雕像_10_a3", "模型门_10_a"), take=first),
        way(shaft, 8, back(16, shaft), *sets(ACTIVE, "M11动画雕像_10_b")),
        way(door, 8, second, *sets(ACTIVE, "模型门_10_b")),
        way(small[0], 6, third, *sets(ACTIVE, "M11动画雕像_10_c"), take=third),
        {"hold": LONG, "text": missions.GO, "at": room, "waves": [], "back": small, "floor": room[1] - DEEP, "walls": named["M11封闭小空间控制器_10"][0]},
        *(way(spot, 8, back(21, bridges[0]), *sets(ACTIVE, *names), **more) for spot, names, more in (
            (bridges[0], ("M11水晶桥_10_A",), {"take": back(21, bridges[0])}), (bridges[1], ("M11水晶桥_10_B",), {}),
            (bridges[2], ("M11水晶桥_10_C",), {}))),
        way(gate, 6, back(21, bridges[0]))]
    films = next((number for number in range(len(plan), 0, -1) if "movie" not in plan[number - 1]), 0)  # the last film comes after it
    return plan[:films] + end + plan[films:]
