"""Rides against the clock (docs/quests.md): six rumours in which the player passes all the points of a course on his Sparrow.

The step is a TaskEntityAttrCheck that counts "num" up to its cmpValue, in timeLimit seconds. Its level script has as many radars, the last one
called the finish, and for each of them a ring and an arrow. The quest has a way of its own for who was too slow (`__fail__`): back to the start."""
import math
import re
import time

import missions
import steps

POINT, FINISH = r"(?:检查点|触发器)(\d+)", "终点"  # "checkpoint 3" or "trigger 3", and "finish"
RING = r"(?:场景特效|检查点特效|箭头特效)(\d+)", "终点特效"  # the effects at each of them, and at the finish
# OURS: how near he has to come, in metres (a script does not say how large a radar is), and how often that is looked at
NEAR, HIGH, LOOK = 10.0, 12.0, 0.1


def name(thing):
    return thing["Edit"].get("editName") or ""


def order(things, kind, pattern, last):
    """{number: [keys]} of the things that are called so; 0 is the finish."""
    found = {}
    for key, thing in things.items():
        if thing["Type"] == kind and (match := re.fullmatch(pattern, name(thing)) or name(thing) == last):
            found.setdefault(0 if match is True else int(match[1]), []).append(key)
    return found


def course(node):
    """The points of a step, in order: [(where, [keys of its effects])], or nothing."""
    param = node["Param"]
    if node["Type"] != "TaskEntityAttrCheck" or param.get("bb_key") != "num" or not param.get("timeLimit"):
        return []
    things = steps.level(param.get("bb_ets") or "")
    points, rings = order(things, "SpaceRadar", POINT, FINISH), order(things, "SceneEffect", *RING)
    numbers = sorted(number for number in points if number) + [0] * (0 in points)
    if len(numbers) != param["cmpValue"]:
        return []
    # in one course the last trigger is the finish, and only its effect is called so
    return [(missions.place(things[points[number][0]]), rings.get(number) or (rings.get(0, []) if number == numbers[-1] else [])) for number in numbers]


def passed(before, now, point):
    """Whether the way from one place to the next leads through a point. On a Sparrow these are metres apart."""
    way = [b - a for a, b in zip(before, now)]
    long = way[0] ** 2 + way[2] ** 2
    share = max(0.0, min(1.0, ((point[0] - before[0]) * way[0] + (point[2] - before[2]) * way[2]) / long)) if long else 1.0
    x, y, z = (a + share * b for a, b in zip(before, way))
    return math.hypot(point[0] - x, point[2] - z) <= NEAR and abs(point[1] - y) <= HIGH


class Ride(steps.Step):
    def begin(self):
        self.points, self.count, self.shown = course({"Type": self.kind, "Param": self.param}), 0, []
        if not self.points:  # no level script (runtime/levels), or another kind of check
            return super().begin()
        self.start, self.before = time.time(), self.session.position
        self.over = time.monotonic() + self.param["timeLimit"]
        self.show()
        self.tell()
        self.later(LOOK, self.look)

    def show(self):
        """The ring and the arrow of the next point, instead of those before."""
        for eid in self.shown:
            if eid in self.session.guids:
                self.session.remove_entity(eid)
        script = self.param["bb_ets"]
        things, self.shown = steps.level(script), []
        for key in self.points[self.count][1] if self.count < len(self.points) else ():
            x, _, z = things[key]["Edit"].get("localDirection") or (0.0, 0.0, 0.0)
            self.shown.append(self.session.create_in_space("SceneEffect", {
                "belongEtsName": script, "entityKey": key, "instanceID": key, "rotation": [x, missions.turn(things, things[key]), z],
                "sceneEffectIDStr": things[key]["Property"].get("sceneEffectIDStr", ""), "createTime": time.time()}, missions.place(things[key])))
        self.quests.made.setdefault(self.quest, [])[:] = self.shown

    def look(self):
        now, left = self.session.position, self.over - time.monotonic()
        # a point is seen up to one look after he was there, but not later: the server can have been busy
        if left >= -LOOK and passed(self.before, now, self.points[self.count][0]):
            self.count += 1
            self.show()
            if self.count == len(self.points):
                self.session.log(f"quest {self.quest}: all {self.count} points in {time.time() - self.start:.1f} s")
                return self.done()
            self.tell()
        self.before = now
        if left <= 0:
            self.session.log(f"quest {self.quest}: too slow, {self.count} of {len(self.points)} points")
            return self.quests.finish(self.quest, self.node_id, failed=True)
        self.later(min(LOOK, left), self.look)  # the last look is at the end of the time

    def custom(self):
        return {"TaskEntityAttrCheck_v": getattr(self, "count", 0), "st": int(getattr(self, "start", time.time()))}


steps.KINDS["TaskEntityAttrCheck"] = Ride
