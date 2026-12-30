"""The steps of a quest that take more than a walk or a talk (docs/quests.md): enemies to defeat, things to use, films, calls, places
to hold. The client shows what to do and where. The server puts there what the step names, counts, and says when it is done.

Where the things and the enemies are is in the client's tables (PyNeedEtsData). What sets off what in a level script is not, and
neither is who comes in a fight. So this is ours: a step that waits for a signal or a counter goes on when the player is there, and
in a fight there are soldiers of the race that lives in the place."""
import asyncio
import functools
import json
import math
import os
import random
import re
import time

import combat
import duels
import enemies
import fights
import handbook
import seen

PAUSE = 4.0  # seconds until a step goes on that nothing more is known about
AROUND = 25.0  # metres: so near the player has to be for that, if the step does not say it (guideCircleRadius)
AT_ONCE = 6  # so many enemies of a quest fight at the same time; the others come when these are dead
HOLD = 5  # percent for each second that the player holds a place
LONGEST = 240.0  # seconds: a film that the client says nothing about is over then
FILM, VIDEO = 0, 1  # Movie_curMovie.movieType
ALL = 1  # UConst.TaskMonsterKillNumType: all the enemies of these spots
PEOPLE = "Npc", "AvatarNpc"
WHOLE, BROKEN = fights.WHOLE, fights.BROKEN
INTERACT = 99  # InteractData: "Interact"
TASK_INTERACT, TASK_INTERACT_EX = 2, 6  # UConst.InteractUIChoiceEnum: with the text of the step, or that of an InteractData entry
TOLD = {"ChangeEquip", "Gachaed", "ShopBuy"}  # events that the server tells the quests (Quests.event)
NOWHERE = [0.0, 0.0, 0.0], [1.0, 1.0, 1.0]
ANYWHERE, SOMEBODY = 0, 2  # UConst.TaskTargetPosType: the player only has to be in the place; he has to get to somebody or something


@functools.lru_cache(None)
def level(script):
    """The entities of a level script by their key, if we have it (runtime/levels)."""
    try:
        with open(os.path.join(enemies.LEVELS, script + ".json"), encoding="utf-8") as f:
            return json.load(f)["Entities"]
    except OSError:
        return {}


def things(reference):
    """{key: {"entityType", "position"}} of all that a step names in one place: {"name": level script, "entity": [keys]}."""
    known = combat.table("Ets2Data/PyNeedEtsData").get((reference or {}).get("name"), {})
    return {key: known[key] for key in (reference or {}).get("entity") or [] if key in known}


def shown(script, key):
    """The state in which the client shows something that is there to be used: the first one for which the level script has a look (Status.stateToLogicList),
    mostly 1 << 20, "it can be used". Without a look, or with one for 0, it needs none."""
    looks = (level(script).get(key, {}).get("Status") or {}).get("stateToLogicList") or ()
    first = min((look["Property"]["logicStateID"] for look in looks), default=0)
    return {"Status_state": first} if first else {}


def spot(param):
    """Where a step happens, as far as the script of the quest says it, or None."""
    position = param.get("position") if param.get("position") not in (None, *NOWHERE) else None
    if position and param.get("targetType") != SOMEBODY:  # then the position is a leftover
        return position
    added = [each.get("target") for each in param.get("autoAddInteract_cfgs") or []]
    for reference in [param.get(name) for name in ("target", "npc", "entSpawn", "targetRadar", "guideTargetEntity", "moveNpc")] + added:
        for thing in things(reference).values():
            return thing["position"]
    return position or next((param[name] for name in ("guideTargetPosition", "guideCirclePosition") if param.get(name) not in (None, *NOWHERE)), None)


class Step:
    """What the server does while the player is at a step. This one is for the kinds that nothing more is known about."""
    background = False  # whether it also goes on when the player follows another quest

    def __init__(self, quests, quest, node_id, node):
        self.quests, self.session, self.quest, self.node_id = quests, quests.session, quest, node_id
        self.kind, self.param = node["Type"], node["Param"]
        self.things = {}  # what the player can use in this step: entity id -> its key
        self.crowds, self.ended = [], False  # the groups of enemies that came for it

    def later(self, seconds, what):
        """what() after some seconds, if the player is still at this step."""
        asyncio.get_running_loop().call_later(seconds, lambda: self.quests.work.get(self.quest) is self and what())

    def begin(self):
        """The player is at the step, in the right place."""
        self.later(PAUSE, self.wait)

    def wait(self):
        self.done() if self.ready() else self.later(1.0, self.wait)

    def ready(self):
        return self.near()

    def near(self):
        """The player is where the step happens, if we know where."""
        place = spot(self.param)
        return place is None or math.dist(place, self.session.position) < max(AROUND, self.param.get("guideCircleRadius") or 0)

    def owned(self, item):
        return self.session.avatar.get("items", {}).get(str(item), 0)

    def custom(self):
        """What the client shows of it (customData)."""
        return {}

    def tell(self):
        self.quests.update(self.quest)

    def done(self):
        self.ended = True
        self.quests.finish(self.quest, self.node_id)

    def leave(self):
        """The step is over, or the player follows another quest. Then its enemies go, too: it begins again later, with new ones."""
        for group in [] if self.ended else self.crowds:
            if group in self.session.enemies.groups:
                self.session.enemies.remove(group)
                self.session.enemies.groups.remove(group)

    def choice(self):
        """What the player can do with a thing or a character of the step."""
        number = self.param.get("interactID")
        return {"uiType": TASK_INTERACT_EX, "interactID": number} if number else {"uiType": TASK_INTERACT}

    def used(self, eid):
        """He has done it."""

    def helped(self):
        """The player uses an ability of his character."""

    def hit(self, eid):
        """Whether a shot has hit something that belongs to the step."""
        return False

    def tick(self, player, step):
        """`step` seconds go by. Returns the PositionInfo of whoever has moved."""
        return []


class Use(Step):
    """Use something, or ask somebody (TaskInteract)."""
    background = True

    def __init__(self, *args):
        super().__init__(*args)
        self.keys, self.count = [], 0  # what he has used already, if each only counts once; how often he has used something

    def targets(self):
        """What there is to use: {key: {"entityType", "position"}}."""
        return things(self.param.get("target"))

    def begin(self):
        for key, thing in self.targets().items():
            eid = self.quests.character(f"{self.param['target']['name']}_{key}")  # one more choice for somebody who is there anyway
            if not eid and thing["entityType"] not in PEOPLE:
                eid = self.quests.make(self.quest, self.param["target"]["name"], key, thing, (self.param.get("interactID") or INTERACT, ""))
            if eid:
                self.things[eid] = key
        self.quests.offer()
        if not self.things:
            self.session.log(f"quest {self.quest}: there is nothing to use, it goes on without it")
            super().begin()

    def custom(self):
        return {"TaskInteract_num": self.count, "TaskInteract_done": self.keys}

    def used(self, eid):
        key = self.things[eid]
        if self.param.get("interactOnlyOnce"):
            del self.things[eid]
            self.keys.append(key)
        self.count += 1
        if self.count >= int(self.param.get("num") or 1) or not self.things:
            return self.done()
        self.tell()


class Deliver(Use):
    """Bring something to somebody (TaskDeliverItems). He takes it when the player talks to him."""
    def begin(self):
        # Without a number the client looks up how long to press ("dur") in the step, and this kind of step does not say: the press
        # fails if the character has no other choice. The client has a window of its own for it (TASK_DELIVER_ITEM), which is not built yet
        self.param = {**self.param, "target": self.param.get("npc"), "interactID": self.param.get("interactID") or INTERACT}
        super().begin()

    def custom(self):
        return {}

    def used(self, eid):
        for item in self.param.get("fixedID2Num") or []:
            self.session.rewards.pay(item["id"], min(item["num"], self.owned(item["id"])))
        self.session.rewards.tell()
        self.done()


class Fight(Step):
    """Defeat enemies (TaskKillMonster)."""
    def __init__(self, *args):
        super().__init__(*args)
        self.killed, self.total, self.here, self.to_come = 0, 0, [], []

    def begin(self):
        spawn, race = self.param.get("entSpawn"), self.race()
        for key, thing in things(spawn).items():
            known = level(spawn["name"]).get(key, {})
            named = [known["PrefabID"]] if known.get("Type") == "Monster" and known.get("PrefabID") else None
            prefabs = named or fights.caged(level(spawn["name"]), known) or seen.crew(key) or fights.crew(race, fights.name(known)) or self.soldiers(race, key, thing)
            self.to_come.append((prefabs, thing["position"]))
        spots, self.total = list(self.to_come), sum(len(prefabs) for prefabs, _ in self.to_come)
        if spots and self.param.get("numType") != ALL:  # so many of them, however many there are
            self.total = int(self.param.get("num") or 1)
            while sum(len(prefabs) for prefabs, _ in self.to_come) < self.total:
                self.to_come += spots
        if not spots:
            self.session.log(f"quest {self.quest}: nobody knows who fights here, it goes on without them")
            return super().begin()
        self.tell()
        self.look()

    def race(self):
        """Who lives here: in a map that belongs to a destination or looks like it, or else as the step says."""
        if self.quest in fights.RACES:
            return fights.RACES[self.quest]
        spaces = combat.table("SpaceData")
        alias = spaces.get(str(self.session.spaceno), {}).get("alias")
        found = next((race for number, race in enemies.RACES.items() if spaces.get(str(number), {}).get("alias") == alias), self.param.get("race"))
        return found if found in enemies.SOLDIERS else next(iter(enemies.SOLDIERS))

    def soldiers(self, race, key, thing):
        race = race if race in enemies.SOLDIERS else next(iter(enemies.SOLDIERS))
        kinds = random.Random(key).choices(enemies.SOLDIERS[race], k=1 if thing["entityType"] == "Monster" else 3)
        return [f"Common_{race}_{kind}_Normal" for kind in kinds]

    def look(self):
        """Twice a second: who is dead, and who comes next."""
        alive = [eid for eid in self.here if self.session.monsters.get(eid, 0) > 0]
        self.killed, self.here, before = self.killed + len(self.here) - len(alive), alive, self.killed
        if self.killed != before:
            self.tell()
        if self.killed >= self.total and self.enough():
            return self.later(1.0, self.end)
        for wave in self.next():
            prefabs, position = wave[:2]
            # there is always somebody to go to, however far away he is
            if not self.here or len(self.here) + len(prefabs) <= AT_ONCE and math.dist(position, self.session.position) < enemies.NEAR:
                self.to_come.remove(wave)
                group = self.session.enemies.come(None, prefabs, position, random.uniform(-math.pi, math.pi), None, {})
                self.crowds.append(group)
                self.here += [enemy.eid for enemy in group.members]
        self.later(0.5, self.look)

    def end(self):
        """A second later. A wrong shot can have brought back what was destroyed; then it goes on."""
        self.done() if self.enough() else self.look()

    def enough(self):
        """Whether nothing else has to be done here."""
        return True

    def next(self):
        """The groups that can come now, the nearest first."""
        return sorted(self.to_come, key=lambda wave: math.dist(wave[1], self.session.position))

    def custom(self):
        return {"TaskKillMonsterNew_killCnt": min(self.killed, self.total), "TaskKillMonsterNew_total": self.total}


class Waves(Fight):
    """A step that waits for the end of a fight, or until things are destroyed (fights.py). A wave comes when the one before it is dead."""
    def __init__(self, *args):
        super().__init__(*args)
        self.targets, self.wrong = {}, {}  # what he has to shoot, and what not: entity id -> its key
        self.laid = []  # all of them, also the broken ones

    def begin(self):
        node = {"Param": self.param}
        self.lay(*fights.targets(self.quest, node))
        script, race, stages = fights.of(self.quest, node) or ("", None, ())
        race = race or self.race()
        for stage, key, thing in fights.groups(level(script), stages):
            prefabs = seen.crew(key) or fights.prefabs(race, thing) or self.soldiers(race, key, {"entityType": thing["Type"]})
            self.to_come.append((prefabs, fights.place(thing), stage))
        self.total = sum(len(wave[0]) for wave in self.to_come)
        if not self.to_come and not self.targets:
            self.session.log(f"quest {self.quest}: its level script is missing, it goes on without a fight")
            return Step.begin(self)
        self.look()

    def lay(self, script, right=None, wrong=None):
        """The things that he has to destroy."""
        for eid in self.laid:
            self.session.remove_entity(eid)
        self.targets, self.wrong, self.laid = {}, {}, []
        for key, thing in level(script).items():
            for pattern, them in (right, self.targets), (wrong, self.wrong):
                if fights.fits(level(script), thing, pattern):
                    them[self.put(script, key, thing)] = key

    def put(self, script, key, thing):
        eid = self.session.create_in_space("Destructible", {
            "belongEtsName": script, "entityKey": key, "instanceID": key, "rotation": thing["Edit"].get("localDirection") or [0.0, 0.0, 0.0],
            **fights.looks(script, thing), "createTime": time.time(), "maxhp": 1.0, "hp": 1.0, "camp": 3}, fights.place(thing))
        self.quests.made.setdefault(self.quest, []).append(eid)
        self.laid.append(eid)
        return eid

    def hit(self, eid):
        """Whether the player has shot one of them. One hit is enough; that is ours."""
        if eid in self.wrong:  # then all of them are there again
            self.lay(*fights.targets(self.quest, {"Param": self.param}))
            return True
        if eid not in self.targets:
            return False
        del self.targets[eid]
        self.session.set_props(eid, {"hp": 0.0, "Status_state": BROKEN})
        return True

    def enough(self):
        return not self.targets

    def next(self):
        first = min((wave[2] for wave in self.to_come), default=None)
        if self.here and first != self.stage:
            return []
        self.stage = first
        return [wave for wave in super().next() if wave[2] == first]

    stage = None

    def custom(self):
        return {}


class Bridge(Waves):
    """After the last patrol the player must still reach the broken bridge."""
    def enough(self):
        return super().enough() and self.near()


def boss(param):
    """Who is meant by a TaskMonitorHp: (its prefab, where it stands), or (None, None)."""
    target = param.get("target") or {}
    for key, thing in things(target).items():
        prefab = level(target["name"]).get(key, {}).get("PrefabID")
        if prefab in combat.table("BasePrefab/MonsterPrefab"):
            return prefab, thing["position"]
    return None, None


class Wound(Step):
    """Bring one enemy down to a share of its health (TaskMonitorHp, hp percent). Then it is gone: what happens to it in the live game is not
    known. A quest can want that of the same enemy again, and it comes back with what it had."""
    eid, told = None, None

    def begin(self):
        prefab, place = boss(self.param)
        if not prefab:
            self.session.log(f"quest {self.quest}: nobody knows who fights here, it goes on without them")
            return super().begin()
        self.group = self.session.enemies.come(f"quest {self.quest}", [prefab], place, random.uniform(-math.pi, math.pi), None, {})
        self.crowds.append(self.group)
        self.eid = self.group.members[0].eid
        self.session.monsters[self.eid] = self.session.full[self.eid] * self.had() / 100
        self.session.set_props(self.eid, {"hp": self.session.monsters[self.eid]})
        self.tell()
        self.look()

    def had(self):
        """The percent that an earlier step of the quest has left it."""
        want, target = self.param["hp"], self.param["target"]
        return min((other["Param"]["hp"] for other in self.quests.nodes(self.quest).values()
                    if other["Type"] == self.kind and other["Param"]["target"] == target and other["Param"]["hp"] > want), default=100)

    def left(self):
        """How many percent it still has."""
        return math.ceil(100 * max(0.0, self.session.monsters.get(self.eid, 0)) / self.session.full[self.eid]) if self.eid in self.session.full else 0

    def look(self):
        """Twice a second."""
        now = self.left()
        if now != self.told:
            self.tell()
        if now > self.param["hp"]:
            return self.later(0.5, self.look)
        self.later(1.0, self.goes)

    def goes(self):
        self.session.enemies.remove(self.group)
        self.done()

    def custom(self):
        if not self.eid:
            return {}
        self.told = self.left()
        return {"TaskMonitorHp_hp": self.told}


class Film(Step):
    """A film, or a video (TaskPlayTimelineMovie, TaskPlayVideo). The client says when it is over."""
    @property
    def name(self):
        return self.param.get("video" if self.kind == "TaskPlayVideo" else "movie")

    def begin(self):
        if not self.name:
            return super().begin()
        if not self.session.settled:  # behind the loading screen the client says at once that it is over
            return self.later(0.5, self.begin)
        self.session.play_movie(self.name, VIDEO if self.kind == "TaskPlayVideo" else FILM)
        self.later(LONGEST, self.done)


class Call(Step):
    """Somebody calls the player (TaskCommunication). The client says when he has heard all of it."""
    background = True

    @property
    def name(self):
        return self.param.get("id")

    def begin(self):
        if not self.quests.ring(self.name):
            super().begin()


class Hold(Step):
    """Hold a place (TaskOccupy)."""
    degree = 0

    def begin(self):
        self.later(1.0, self.wait)

    def ready(self):
        if self.near():
            self.degree = min(100, self.degree + HOLD)
            self.tell()
        return self.degree >= (self.param.get("occupyDegree") or 100)

    def custom(self):
        return {"TaskOccupy_degree": self.degree}


class Listen(Step):
    """Wait for something that happens elsewhere (TaskTargetListen, TargetListenData)."""
    background = True

    def begin(self):
        target = self.param.get("targetID")
        self.event = handbook.wanted(target).get("listenEvent") if target else None
        if self.event == "Gachaed":
            self.session.draws.treat()
        if self.event not in TOLD:
            super().begin()

    def ready(self):
        target = self.param.get("targetID")
        if not target or not handbook.possible(target):
            self.session.log(f"quest {self.quest}: nothing tells about {self.event} yet, it goes on without it")
            return True
        return self.session.handbook.count(target) >= handbook.wanted(target).get("targetValue", 1)


class Guide(Step):
    """The client shows how something works (TaskGuideComplete). We only have the lesson with the cards, the others count as seen."""
    def ready(self):
        return self.param.get("guideID") != duels.LAST_GUIDE or self.session.duels.learned


class Mission(Step):
    """Win a mission (TaskGamePlaySuccess). One that we do not have yet counts as won: at its entrance (LAUNCH), or after a moment."""
    background = True

    def begin(self):
        if self.quests.playable(self.param):
            return
        entrance = any(things(added.get("target")) for added in self.param.get("autoAddInteract_cfgs") or [])
        self.session.log(f"quest {self.quest}: mission {self.param.get('gamePlayID')} is not there yet, it goes on without it"
                         + " once the player has launched it" * entrance)
        if not entrance:
            self.later(PAUSE, functools.partial(self.quests.pass_mission, self.quest, self.param))


class Group(Step):
    """Several steps at a time, of which the player does one (TaskGroup, groupNum 1). Quests.missions knows the missions in it. A group
    with none that the server has goes on like a step that nothing more is known about."""
    background = True

    def begin(self):
        if not any(self.quests.playable(node["Param"]) for node in self.quests.children(self.quest)):
            super().begin()


KINDS = {"TaskGroup": Group, "TaskInteract": Use, "TaskDeliverItems": Deliver, "TaskKillMonster": Fight, "TaskMonitorHp": Wound, "TaskPlayTimelineMovie": Film, "TaskPlayVideo": Film,
         "TaskCommunication": Call, "TaskOccupy": Hold, "TaskTargetListen": Listen, "TaskGuideComplete": Guide,
         "TaskGamePlaySuccess": Mission}

OWN = {(630015, 4): Bridge}  # (quest, idx) -> the class for this one step


def work(quest, node):
    """The class for a step."""
    if own := OWN.get((quest, node["Param"].get("idx"))):
        return own
    return Waves if fights.of(quest, node) or fights.targets(quest, node)[0] else KINDS.get(node["Type"], Step)


OTHERS = "TaskTalk", "TaskTeleport", "TaskNewbie", "TaskFinishNode", "TaskTargetPos", "TaskItemNum"  # Quests does them, or the client
