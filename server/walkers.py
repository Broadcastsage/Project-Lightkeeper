"""Quest steps in which somebody goes ahead of the player, or is followed (TaskRadarMonitor, docs/quests.md): Attal, Gwynn, Finnala, Harrow, Sheila
and the thief of Maru's quest. The step names who it is (moveNpc) and where the way ends (position). It is over when they are there.

The level script has the ways (MonsterAIPath), but which one belongs to a step is in its logic, which we do not have. So this is ours: it is the way
that ends nearest to the end of the step. How fast they go, and that they wait for the player, is as with Zev in the first mission (zev.py)."""
import asyncio
import math

import enemies
import fights
import missions
import steps
import zev

END = 30.0  # metres: so near the end of the way has to be to that of the step
JOINT = 3.0  # metres: a way that begins where another one ends goes on with it
START = 15.0  # metres: and that one has to begin near the place of whoever walks
# Steps that wait for a signal of the level script (TaskWaitEtsSignal) while somebody leads the way, but do not say who: (quest, idx) -> (level script,
# who, their ways), by the names in the script. Put together from the places and the order of the steps: ours
LEADS = {
    (20432, 401): ("JarenQuest01", "3-1_带路卜巴克", ["3-5_男孩位移3", "3-6_男孩带路第三段"]),
    (20702, 23): ("FinnalaQuest01", "克里斯1", ["[P]阿里前往电梯"]),
    (20702, 13): ("FinnalaQuest01", "克里斯1", ["[P]阿里前往仪器前"]),
    (20702, 12): ("FinnalaQuest01", "克里斯1", ["[P]阿里撤离基地"]),
    (20810, 35): ("Estela_Prequest_RSR", "埃斯黛拉4-对话1", ["AI路径-埃斯黛拉引路离开-正式"]),
    (210401, 21): ("MaruPreQuest", "泽薇", ["泽薇镇内移动路径"]),
    (210404, 22): ("MaruQuest02", "狼", ["第一段寻路", "第二段寻路"]),
    (210404, 7): ("MaruQuest02", "狼", ["第三段寻路", "第四段寻路"]),
}
# Steps that are over when the player is at a place (TaskTargetPos), where somebody leads him there
GUIDES = {
    (20432, 301): ("JarenQuest01", "3-1_带路卜巴克", ["3-1_男孩带路第一段"]),
    (20432, 304): ("JarenQuest01", "3-1_带路卜巴克", ["3-4_男孩带路第二段"]),
    (20801, 12): ("Ikora_Quest01_OldCity", "蛇夫座1", ["AI路径-蛇夫座-引路1"]),
    (20801, 14): ("Ikora_Quest01_OldCity", "蛇夫座1", ["AI路径-蛇夫座-引路2"]),
    (20801, 19): ("Ikora_Quest01_OldCity", "蛇夫座2", ["AI路径-蛇夫座-引路3"]),
    (20801, 37): ("Ikora_Quest01_OldCity", "蛇夫座2", ["AI路径-蛇夫座-引路4"]),
    (20801, 40): ("Ikora_Quest01_OldCity", "蛇夫座2", ["AI路径-蛇夫座-引路5"]),
    (20801, 23): ("Ikora_Quest01_OldCity", "蛇夫座3", ["AI路径-蛇夫座-引路6"]),
    (20822, 3): ("Efrideet_Quest01_RSR", "萨拉丁", ["[AI路径]01前往维里迪亚门口"]),
    (20822, 5): ("Efrideet_Quest01_RSR", "萨拉丁", ["[AI路径]02离开维里迪亚", "[AI路径]03前往翻倒矿车位置"]),
    (20822, 45): ("Efrideet_Quest01_RSR", "萨拉丁", ["[AI路径]05前往讨论矿工位置"]),
    (20822, 10): ("Efrideet_Quest01_RSR", "萨拉丁", ["[AI路径]06前往斥候位置"]),
    (20822, 17): ("Efrideet_Quest01_RSR", "萨拉丁", ["[AI路径]08前往枪位置"]),
    (20822, 30): ("Efrideet_Quest01_RSR", "萨拉丁_解救斥候会合后", ["[AI路径]09前往巡逻结束对话点"]),
    (20822, 43): ("Efrideet_Quest01_RSR", "萨拉丁", ["[AI路径]12前往弹射点"]),
}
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


def lead(things, who, names):
    """The key of somebody in a level script, and the points of these ways, one after the other: by their names there."""
    named = {thing["Edit"].get("editName"): key for key, thing in things.items() if thing["Type"] in steps.PEOPLE}
    known = {things[key]["Edit"].get("editName"): points for key, points in ways(things).items()}
    return (named[who], [point for name in names for point in known[name]]) if who in named and all(name in known for name in names) else (None, [])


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
        return None, {"prefabID": prefab, "etsName": script, "entityKey": key, "mapDataID": None, "position": start}

    def begin(self):
        named = self.param.get("moveNpc") or {}
        script, key = named.get("name"), next(iter(named.get("entity") or []), None)
        if own := {**LEADS, **GUIDES}.get((self.quest, self.param.get("idx"))):
            script = own[0]
            key, points = lead(steps.level(script), *own[1:])
        else:
            things, end = steps.level(script) if script else {}, steps.spot(self.param)
            points = way(things, key, end) if end and things.get(key, {}).get("Type") in steps.PEOPLE else []
        if not points:  # a tank or an enemy, or no level script (runtime/levels)
            return self.alone()
        name, who = self.person(script, key, points[0])
        who["yaw"] = math.degrees(enemies.direction(points[0], points[1]))
        self.name, self.who, self.end = name, who, points[-1]
        eid = self.put()
        if not eid:
            return self.alone()
        self.walker = Walker(self.session, eid, points[0])
        self.walker.lead(points)

    def put(self):
        """He is there, and only once."""
        import quests
        if self.name:
            for eid, key in list(self.quests.people.items()):
                if quests.person(key) == quests.person(self.name):
                    self.away(eid)
            self.away(self.quests.character(self.name))
        eid = self.session.create_character(self.who, quest=True)
        if eid:
            self.session.free.add(eid)
            if self.name:
                self.quests.people[eid] = self.name
        return eid

    def alone(self):
        """Nobody goes ahead."""
        super().begin()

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
            self.later(0.1, self.arrived)  # not in the middle of the round of the enemies
        return moved

    def arrived(self):
        self.done()

    def leave(self):
        super().leave()
        if self.walker and not self.there:
            self.away(self.walker.eid)


PURSUITS = {(10192, 10): ("CompositeMonster", ["坦克路径" + part for part in ("A0", "A1", "A2", "B", "C", "D")]),
            (20906, 10): ("Monster", ["BOSS洞穴逃跑路径"])}


class MovingEnemy(Walker):
    def fly(self, on):
        """Change movement state without NPC posture and facing properties."""
        self.flies, self.speed = on, 0.0
        self.session.entity_call("State.HandleFromRPC", enemies.MOVE_NORMAL if on else enemies.IDLE,
                                 {"exArgs": {"path": self.points}, "moveMode": "Chase"} if on else {}, eid=self.eid)


class Pursuit(steps.Step):
    """Follow the tank or the fleeing boss. During this step neither is a combat target."""
    walker, there = None, False

    def begin(self):
        kind, names = PURSUITS[self.quest, self.param["idx"]]
        named = self.param.get("moveNpc") or {}
        things = steps.level(named["name"]) if named.get("name") else {}
        key = next(iter(named.get("entity") or []), None)
        actor = things.get(key, {})
        paths = {fights.name(things[k]): path for k, path in ways(things).items()}
        self.end = steps.spot(self.param)
        if (actor.get("Type") != kind or not fights.known(actor.get("PrefabID")) or not missions.place(actor)
                or not self.end or not all(name in paths for name in names)):
            return super().begin()
        points = [missions.place(actor)]
        for name in names:
            for point in paths[name]:
                if math.dist(points[-1], point) > 0.5:
                    points.append(point)
        if len(points) < 2 or math.dist(points[-1], self.end) > END:
            return super().begin()
        if math.dist(points[-1], self.end) > 0.5:
            points.append(self.end)
        session = self.session
        eid = session.create_monster(actor["PrefabID"], points[0], math.degrees(enemies.direction(*points[:2])),
                                     cls=kind, entityKey=key, instanceID=key, belongEtsName=named["name"])
        # As for a ship in the prologue, the client needs the Alive state without a fight.
        for group in (session.monsters, session.full, session.places):
            group.pop(eid, None)
        session.ships.add(eid)
        self.quests.made.setdefault(self.quest, []).append(eid)
        self.walker = MovingEnemy(session, eid, points[0])
        self.walker.lead(points)

    def tick(self, player, step):
        if not self.walker or self.there:
            return []
        moved = self.walker.tick(player, step)
        if not self.walker.points or math.dist(player, self.end) <= (self.param.get("guideCircleRadius") or AGAIN):
            self.there = True
            self.later(0.1, self.done)
        return moved


class Guide(Walk):
    """The client says when the player is there: whoever leads him does not end the step."""
    def alone(self):
        pass

    def arrived(self):
        pass

    def leave(self):
        """If the player is there before him, he stands there as well."""
        super().leave()
        if self.walker and self.name and not self.there and math.dist(self.end, self.session.position) < START:
            self.who["position"] = self.end
            self.put()


steps.KINDS["TaskRadarMonitor"] = Walk
steps.OWN.update({**dict.fromkeys(PURSUITS, Pursuit), **dict.fromkeys(LEADS, Walk), **dict.fromkeys(GUIDES, Guide)})
