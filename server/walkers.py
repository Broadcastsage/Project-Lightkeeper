"""Quest steps in which somebody goes ahead of the player, or is followed (TaskRadarMonitor, docs/quests.md): Attal, Gwynn, Finnala, Harrow, Sheila
and the thief of Maru's quest. The step names who it is (moveNpc) and where the way ends (position). It is over when they are there.

The level script has the ways (MonsterAIPath), but which one belongs to a step is in its logic, which we do not have. So this is ours: it is the way
that ends nearest to the end of the step. How fast they go, and that they wait for the player, is as with Zev in the first mission (zev.py)."""
import asyncio
import math

import enemies
import missions
import steps
import zev

END = 30.0  # metres: so near the end of the way has to be to that of the step
JOINT = 3.0  # metres: a way that begins where another one ends goes on with it
START = 15.0  # metres: and that one has to begin near the place of whoever walks
STAYS = 20.0  # seconds that somebody stays who is not known as a character of the quests


def ways(things):
    """{key: its points} of a level script."""
    found = {key: [list(each["Property"]["node"]) for each in thing["Property"]["nodeList"]]
             for key, thing in things.items() if thing["Type"] == "MonsterAIPath"}
    return {key: points for key, points in found.items() if points}


def way(things, who, end):
    """The way that `who` (a key) takes to the end of the step, or []."""
    known, home = ways(things), missions.place(things[who])
    known = {key: points for key, points in known.items() if len(points) > 1 and math.dist(points[-1], end) <= END}
    if not known:
        return []
    nearest = min(math.dist(points[-1], end) for points in known.values())
    last = min((key for key in known if math.dist(known[key][-1], end) < nearest + JOINT), key=lambda key: math.dist(known[key][0], home))
    points = known[last]
    for before in ways(things).values():
        if len(before) > 1 and math.dist(before[-1], points[0]) < JOINT and math.dist(before[0], home) < START < math.dist(points[0], home):
            return before + points[1:]
    return points


class Walker(zev.Zev):
    """Goes like Zev, but somebody else has put him there, and he does not hide."""
    def __init__(self, session, eid, position):
        super().__init__(session)
        self.eid, self.pos = eid, list(position)


class Walk(steps.Step):
    walker, there = None, False

    def person(self, script, key, start):
        """Whoever it is, where the way begins: as an entry of NpcEtsExportData."""
        import quests
        name = f"{script}_{key}"
        if name in quests.characters():
            return name, {**quests.characters()[name], "position": start}
        prefab = "NPC_" + (steps.level(script)[key].get("PrefabID") or "").removeprefix("AvatarNpc_").split("_")[0]  # AvatarNpc_Attal_Common
        return None, {"prefabID": prefab, "etsName": script, "entityKey": key, "position": start}

    def begin(self):
        named = self.param.get("moveNpc") or {}
        script, key = named.get("name"), next(iter(named.get("entity") or []), None)
        things, end = steps.level(script) if script else {}, steps.spot(self.param)
        points = way(things, key, end) if end and things.get(key, {}).get("Type") in steps.PEOPLE else []
        if not points:  # a tank or an enemy, or no level script (runtime/levels)
            return super().begin()
        name, who = self.person(script, key, points[0])
        who["yaw"] = math.degrees(enemies.direction(points[0], points[1]))
        self.away(self.quests.character(name) if name else None)
        eid = self.session.create_character(who, quest=True)
        if not eid:
            return super().begin()
        self.session.free.add(eid)
        if name:
            self.quests.people[eid] = name
        self.name, self.walker = name, Walker(self.session, eid, points[0])
        self.walker.lead(points)

    def away(self, eid):
        if eid in self.session.guids:
            self.quests.people.pop(eid, None)
            self.quests.standing.pop(eid, None)
            self.session.remove_entity(eid)

    def tick(self, player, step):
        if not self.walker or self.there:
            return []
        moved = self.walker.tick(player, step)
        if not self.walker.points:
            if not self.name:
                asyncio.get_running_loop().call_later(STAYS, self.away, self.walker.eid)
            self.there = True
            self.later(0.1, self.done)  # not in the middle of the round of the enemies
        return moved

    def leave(self):
        super().leave()
        if self.walker and not self.there:
            self.away(self.walker.eid)


steps.KINDS["TaskRadarMonitor"] = Walk
