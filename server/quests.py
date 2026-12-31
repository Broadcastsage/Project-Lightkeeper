"""The quests of the story (docs/quests.md). The game has a script for each one (TaskFlowData/taskData_<id>): its steps,
what each one waits for and which one follows. The client shows the step that the server starts, and tells when the
player has done it. The scripts are read from the user's own copy (runtime/tables/taskData_<id>.json, tools/livetable.py);
without them there are no quests."""
import asyncio
import functools
import math
import time

import bootcamp
import braziers  # noqa: F401  (its step)
import characters as roles
import combat
import exploration
import fights
import efrideet  # noqa: F401  (puts itself into steps.OWN)
import gate
import hacking
import ghostact  # noqa: F401  (its steps)
import handbook
import lifts
import missions
import mapparts
import nine
import prey
import pictures  # noqa: F401  (puts itself into steps.OWN)
import prologue
import seen
import rides  # noqa: F401: it adds itself to steps.KINDS
import sequences  # noqa: F401  (puts itself into steps.OWN)
import steps
import wayside
import strikes
import trackers
import trove
import batteries  # noqa: F401  (puts itself into steps.OWN)
import holds  # noqa: F401  (puts itself into steps.OWN)
import walkers  # noqa: F401  (puts itself into steps.KINDS)
import wounded  # noqa: F401  (its steps)

FIRST = 10001  # The City of Light, the quest after the prologue
ACCEPTED = 2  # UConst.TaskAcceptStatus
TASK_DIALOG, FROM_TASK = 1, 2  # UConst.InteractUIChoiceEnum, DialogFromEnum
MISSIONS = {"M2": 601901}  # the screen of a mission (jumpToPanelID) -> DungeonData key: open without a quest too
STRIKE = 8  # ActivityRuleData.gameplayType
NODE_SPACE = 1  # UConst.TaskNodeSpaceType: the step has its own list of places (0: that of the quest, 2: anywhere)
HALL = 5002  # behind the gate in Haven: the player walks in by himself (10164)
PHASE_OVER = 2  # UConst.TaskPhaseExitType: with the end of the step
MAPS = 1001, 1002, 1003, 1004  # the open world: Haven, Jiangshi, the Red Sea Rift, Ceres; their maps are 100101, 100201 ...
NEAR = 4.0  # metres; ours
TASK_CHOICE = 4  # and what the client reports for a choice with the text of a step (InteractPlayerComponent.OnReciveInteractChoiceList)
TALK_AFTER = 1.0  # seconds until a conversation that begins by itself, after the one before; ours
END_SUCCESS = 1  # EndTaskNodeFromServer in the recordings (docs/quests.md)
# Who stands where once a step is done: quest -> [(idx of the step, keys in NpcEtsExportData)]. The level script moves them with
# its switches (ets_switch), which the client's copy names but does not explain; the places are those of the recording.
SCENES = {10002: [(1, ("PQ-C0-02_rio2KyCUv8iYTQxSca3UGM", "PQ-C0-02_YxqDibh7Q2B35W99PWvd66"))]}  # Radegast and Kevarrh, inside the Archives
MAIN = 4  # UConst.TaskTypeEnum: a quest of the story
LEVEL = 1  # UConst.AchievementType: a TaskNewbie waits for a chapter of the Handbook; the other kind for a team level
UNRELEASED = (20207, 20211)  # local follow-ups to 10164, see docs/quests.md
# OURS: quests that the live game gave in a way that we do not know -> the step after which they come here. Efrideet's come after the one that
# Jaren's and Maru's wait for, the newest of the others. Radegast's call about the weekly Crota comes after the quest that opens Season 3
GIVEN = {20820: "10191:35", 10302: "10301:9"}
SWITCHES = {"View_X _off": 1, "PQ_Gate_Off": 1}  # those of a new player, as recorded: Xûr and the gate to the Realm of the IX come with 10164
SILENT = "TaskActivate", "TaskDelay"  # steps that are the server's own: nothing for the player to do
BY_CLIENT = "TaskTargetPos", "TaskTargetListen", "TaskGuideComplete", "TaskItemNum"  # those that the client reports as done


@functools.lru_cache(None)
def script(quest):
    return gate.game_table(f"taskData_{quest}")


def scripts():
    """The level scripts that the steps of the released quests name, for DRGATE_LEVELS (enemies.py)."""
    def named(part):
        if isinstance(part, dict):
            for key, value in part.items():
                if isinstance(value, str):
                    if key in ("bb_ets", "ets") or key == "name" and "entity" in part:
                        yield value
                else:
                    yield from named(value)
        elif isinstance(part, list):
            for value in part:
                yield from named(value)

    released = [quest for quest, data in combat.table("TaskData").items() if isinstance(data, dict) and data.get("Formal") == 1]
    return sorted({name for quest in released for name in named((script(quest) or {}).get("NodeData")) if name.strip()})


def listener(target):
    """What a TaskTargetListen waits for: an event, its condition and how often."""
    return combat.table("TargetListenData").get(str(target), {})


def fits(fact, wanted):
    return fact in wanted if isinstance(wanted, list) else fact == wanted


def characters():
    """The characters of all places. The keys are the names of their level script and of the entity: the same one can be in several
    scripts, each time in another spot."""
    return combat.table("Ets2Data/NpcEtsExportData")


@functools.lru_cache(maxsize=None)
def hidden_by(key):
    """The switches of the story that hide a character: their names are in its level script (TaskBehavior)."""
    npc = characters()[key]
    try:
        thing = strikes.level(npc["etsName"]).things.get(npc["entityKey"], {})
    except OSError:  # we do not have that script
        return ()
    return tuple((thing.get("TaskBehavior") or {}).get("invisibleKeys") or ())


def person(key):
    """The NpcPrefab key of a character: the same one for all the spots that he can be in. None: it is a thing."""
    return characters().get(key, {}).get("prefabID")


def place_of(node):
    """Where a step happens, as far as its script says it: a map (SpaceData), a destination (MAPS), a dungeon (DungeonData), or 0."""
    param = node["Param"]
    space = param.get("dungeonID") or param.get("guideTargetSpaceNo") or 0
    if space <= 0:
        space = next((e["spaceno"] for e in param.get("ets_spacenos", [])), 0)
    elif param.get("space_type") == NODE_SPACE:  # the client counts the step nowhere else (TaskNodeBase.GetTaskActiveSpaceNos). Some marks are old
        active = [e["spaceno"] for e in param.get("ets_spacenos") or [] if e["spaceno"] > 0]
        if active and HALL not in active and region(space) not in map(region, active):
            space = active[0]
    return space or next((homes()[each["name"]] for each in (param.get("npc") or {}, param.get("target") or {}) if each.get("name") in homes()), 0)


@functools.lru_cache(None)
def homes():
    """The level scripts of the characters who are always there -> the map they are in."""
    spaces = sorted(map(int, combat.table("SpaceData")), key=lambda space: region(space) in MAPS)  # the open world last: it wins
    return {name: space for space in spaces for name in gate.level_scripts(space)}


def region(space):
    """The maps of a destination are pieces of the same place: 1002 for 100203."""
    return space // 100 if space // 100 in MAPS and str(space) in combat.table("SpaceData") else space


def outside(space):
    """Where the player is after he has left a place that is only there for a quest: in the destination that it is a copy of."""
    spaces, dungeon = combat.table("SpaceData"), combat.table("DungeonData").get(str(space))
    if dungeon:
        return (dungeon.get("exitPosition") or [MAPS[0]])[0]
    alias = spaces.get(str(space), {}).get("alias")
    return next((number for number in MAPS if spaces.get(str(number), {}).get("alias") == alias), MAPS[0])


def signal_of(node, dungeon):
    """Whether a step waits for the end of the mission that the player has just travelled into (20305). Its script names the open world, where the
    client marks the way back in."""
    return node["Type"] == "TaskWaitEtsSignal" and dungeon in missions.WRITTEN


@functools.lru_cache(None)
def places(quest):
    """{step: where it happens} for the steps from the first to the last. When a step does not say it, it is where the one before was."""
    nodes, found, at, last = script(quest)["NodeData"], {}, script(quest)["StartNodeID"], 0
    missions = {dungeon for node in nodes.values() if node["Type"] == "TaskGamePlaySuccess"
                for dungeon in rules(node["Param"]).get("dungeonList", [])}
    while at in nodes and at not in found:
        param, place = nodes[at]["Param"], place_of(nodes[at])
        if nodes[at]["Type"] == "TaskGamePlaySuccess" and place in missions:
            place = 0  # that is where the mission is, not the way to it
        if signal_of(nodes[at], last):
            place = 0
        found[at] = place or last
        if place not in missions:
            last = found[at]
        if last and region(last) not in MAPS and param.get("ex_exit_phase_type") == PHASE_OVER and param.get("ex_exit_phase_pos"):
            last = param.get("ex_exit_phase_spaceno") or outside(last)
        at = next(iter(nodes[at]["Output"].get("__out__") or []), None)
    return found


@functools.lru_cache(None)
def kind_of(quest):
    return script(quest)["TaskData"].get("taskType")


def activity(param):
    """The mission that a step waits for (ActivityRuleData key)."""
    return param.get("tempEntrance_ID") or param.get("gamePlayID")


@functools.lru_cache(None)
def missions_of():
    """The steps that wait for a mission: {activity: [(quest, idx)]}."""
    found = {}
    for quest in combat.table("TaskData"):
        for node in ((script(quest) or {}).get("NodeData") or {}).values():
            if node["Type"] == "TaskGamePlaySuccess" and activity(node["Param"]):
                found.setdefault(activity(node["Param"]), []).append((int(quest), node["Param"].get("idx")))
    return found


def steps_for(gameplay):
    return missions_of().get(int(gameplay), [])


def rules(param):
    """Its kind and its dungeons."""
    return combat.table("ActivityRuleData").get(str(activity(param)), {})


CAMPAIGN, ALONE = 17, 30  # gameplayType of the missions of the story, and of those of the characters


def formal(role):
    """The character himself, for one of his versions: a trial (t308), a fixed one (g308) or that of a mission (t20401)."""
    return "h" + role[1:4]


@functools.lru_cache(None)
def story():
    """The missions of the campaign (DungeonData keys)."""
    return {dungeon for rule in combat.table("ActivityRuleData").values() if rule.get("gameplayType") == CAMPAIGN
            for dungeon in rule.get("dungeonList", [])}


def panel_of(param):
    """The screen that opens at the entrance of the mission of this step."""
    return next((choice["jumpToPanelID"] for added in param.get("autoAddInteract_cfgs") or [] for choice in added["cfgs"]),
                param.get("DokodemoDoor_jumpToPanelID"))


def reward_of(param):
    """What the player gets for winning the mission of this step (RewardDetail)."""
    ways = combat.table("GameplayRewardData").get(str(param.get("gamePlayID")), {}).get("Normal", {})
    return (ways.get("first_replace") or ways.get("default") or {}).get("rewardID")


def dialog_of(param):
    """The conversation of a step. Its script only has a key; the client knows the conversation by its name (DialogData)."""
    return combat.table("DialogData").get("Data", {}).get(param.get("dialogID"), {}).get("id", param.get("dialogID"))


def asks(node):
    """Whether the client asks the player before the journey of a TaskTeleport. It reports when he agrees (TryFinishTaskNode)."""
    return bool(node["Param"].get("node_phaseNotifyAvatar") or node["Param"].get("needConfirm"))


def flip(switches, param, end=False):
    """A step deletes and sets some of the switches of the story when it begins, and deletes some at its end."""
    for each in param.get("bbListDelEnd" if end else "bbListDel") or []:
        switches.pop(each["key"], None)
    for each in () if end else param.get("bbList") or []:
        switches[each["key"]] = each["value"]


def clean(switches, quest):
    """The quest is over: some of the switches that it has set go with it."""
    for node in script(quest).get("NodeData", {}).values():
        for each in node["Param"].get("bbList") or []:
            if each.get("deleteOnTaskFinish"):
                switches.pop(each["key"], None)


def people_in(param):
    """The characters that a step names: keys in NpcEtsExportData."""
    if param.get("idx") == 104 and any(r.get("name") == "AttalPreQuest" for r in param.get("wait_ets") or []):
        return [f"AttalPreQuest_{key}" for key, t in steps.level("AttalPreQuest").items()
                if t["Type"] == "Npc" and t["Edit"].get("editName") in ("1-4_流言1居民", "1-4_流言2居民")
                and f"AttalPreQuest_{key}" in characters()]
    named = [param.get(name) or {} for name in ("npc", "target", "moveNpc")]
    return [key for each in named for key in (f"{each['name']}_{entity}" for entity in each.get("entity") or []) if key in characters()]


class Quests:
    """The quests of a session's player. Saved: {quest: {"node": step, "done": [idx of the finished ones], "count": how
    often the event of a TaskTargetListen has happened}} in avatar["quests"], the finished ones in avatar["questsDone"]."""
    def __init__(self, session):
        self.session = session
        self.fresh = set()  # quests to be announced
        self.people = {}  # entity id -> its key in the level script: those that are there because of a quest
        self.standing = {}  # the same for the characters that are always there (GateSession.create_character)
        self.work = {}  # quest -> what the server does for its current step (steps.Step)
        self.parts = mapparts.Parts(session)  # of the map
        self.made = {}  # quest -> the entities that are only there for its current step
        self.wayside = wayside.Wayside(session)  # enemies that nobody has to defeat
        self.over = False  # the player has just won a mission, and leaves it
        self.inside = 0  # the quest that the place he is in is only there for (Task_phaseTaskId)
        self.lacks = set()  # the quests that we do not have the script of
        self.talks = set()  # the conversations in Dialog_dialogData
        self.on = {}  # the switches that the client knows
        self.told = set()  # quests whose current step the client has got since the login
        self.shown = 0  # the quest that the client has as the followed one (Task_topTask)

    def active(self):
        return self.session.avatar.setdefault("quests", {})

    def call(self, method, *args):
        self.session.entity_call(method, *args, eid=self.session.avatar_id)

    def bosses(self):
        """The enemies of the steps of steps.Wound and steps.Waves, for DRGATE_LEVELS (enemies.py): nobody else has their blows."""
        nodes = [node for quest in combat.table("TaskData") for node in (script(quest) or {}).get("NodeData", {}).values() if node["Type"] == "TaskMonitorHp"]
        waves = {prefab for script_, race, stages in fights.FIGHTS.values() for _, _, thing in fights.groups(steps.level(script_), stages)
                 for prefab in fights.prefabs(race, thing) or ()}
        return sorted({prefab for node in nodes for prefab in [steps.boss(node["Param"])[0]] if prefab} | waves)

    def nodes(self, quest):
        return script(quest)["NodeData"]

    def needs(self, again=False):
        """For DRGATE_LEVELS (enemies.py). again: there may be more scripts of quests than before."""
        if again:
            script.cache_clear()
            missions_of.cache_clear()
        return scripts()

    def node(self, quest):
        return script(quest)["NodeData"][self.active()[str(quest)]["node"]]

    def here(self):
        """The place that the player is in, a dungeon or a map."""
        return self.session.dungeon or self.session.spaceno

    def place(self, quest):
        """Where the current step of a quest happens; 0: anywhere."""
        return places(quest).get(self.active()[str(quest)]["node"], 0)

    def away(self):
        """The player is in a mission or a strike, where no quest goes on."""
        return bool(self.session.mission) or bool(self.session.dungeon) and not any(
            self.session.dungeon in places(int(q)).values() for q in self.active() if script(int(q)))

    def there(self, quest):
        """Whether the player is where the current step happens."""
        return not self.over and not self.away() and region(self.place(quest)) in (0, region(self.here()))

    def spot(self, quest):
        """Where the player has to go now: to the current step, or to the next one in the same place that says where it is."""
        nodes, where, at = script(quest)["NodeData"], places(quest), self.active()[str(quest)]["node"]
        first = where.get(at)
        while at in where and where[at] == first:
            param = nodes[at]["Param"]
            if found := steps.spot(param) or next((characters()[key]["position"] for key in people_in(param)), None):
                return found
            at = next(iter(nodes[at]["Output"].get("__out__") or []), None)

    def go(self, space, position, yaw=0.0):
        """The player gets to a place of the scripts (place_of)."""
        if str(space) in combat.table("DungeonData"):
            return self.session.enter_dungeon(space, position and (position, yaw))
        if space in MAPS:  # the map of the nearest landing zone
            pins = {pin["transportSpace"]: pin["Position"] for pin in combat.table("DestinationMapData").values()
                    if region(pin.get("transportSpace", 0)) == space}
            space = min(pins, key=lambda number: math.dist(pins[number], position or pins[number]), default=space * 100 + 1)
        if not position:
            *position, yaw = combat.table("SpaceData").get(str(space), {}).get("location", [[*gate.SPAWN, 0.0]])[0][:4]
        self.session.enter_space(space, position, yaw)

    def loading(self):
        """The player is on his way to another place. The client gets nothing for it before he is there (arrive)."""
        return self.session.filled != self.session.space_id

    def bring(self, quest):
        """A step begins somewhere else. The player travels through the open world by himself, but he cannot get to a place that is only
        there for a quest, and not out of it. A TaskTeleport does it by itself (travel)."""
        place = self.place(quest)
        if self.away() and not self.over or region(place) in (0, region(self.here())) or region(place) in MAPS and (
                self.over or region(self.here()) in MAPS) or self.node(quest)["Type"] == "TaskTeleport":
            return False
        self.session.log(f"quest {quest}: on to {place}")
        self.go(place, self.spot(quest))
        return True

    # ---- the state the client has of a quest ----
    def custom(self, quest, again=False):
        param, count = self.node(quest)["Param"], self.active()[str(quest)].get("count", 0)
        if self.node(quest)["Type"] == "TaskNewbie":
            return {"TaskNewbie_value": self.newbie(param)}
        if self.node(quest)["Type"] == "TaskTeleport":  # 1: the client does not ask the player before he taps on the line of the quest
            return {"TaskTeleport_flag": int(again or not self.runs(quest))}
        if "targetID" not in param:
            return self.work[quest].custom() if quest in self.work else {}
        done = count >= listener(param["targetID"]).get("targetValue", 1)
        # waitHud: the client reports the step once the player is back at the main screen (_TryFinishWhenBackMain)
        return {"targetProcess": {param["targetID"]: count}, "waitHud": int(done)}

    def record(self, quest):
        saved = self.active()[str(quest)]
        return {"taskID": quest, "taskAcceptStatus": ACCEPTED, "firstShow": not saved.get("clientBB", {}).get("firstShow"),
                "clientBB": dict(saved.get("clientBB", {})), "finishIdxs": saved["done"],
                "nodeMap": {saved["node"]: {"nodeID": saved["node"], "customData": self.custom(quest)}}}

    def update(self, quest):
        """The player has got further with a step."""
        self.session.set_attr(self.session.avatar_id, ["Task_taskData", quest], self.record(quest))
        self.call("Task.UpdateTaskNodeFromServer", quest, self.active()[str(quest)]["node"], {"customData": self.custom(quest)})

    def newbie(self, param):
        """How far the player is with a TaskNewbie, which wants param["num"] of it."""
        return self.session.handbook.level() if param["achievementType"] == LEVEL else self.session.avatar.get("teamLevel", 1)

    # ---- the course of a quest ----
    def prepare(self):
        """Before the characters of a place are created: a new player gets the first quest. Its people must be known by then
        (everybody)."""
        self.people, self.standing, self.work, self.made, self.over = {}, {}, {}, {}, False
        self.parts.reset()
        if self.away():
            return
        if not self.active() and str(FIRST) not in self.finished():
            self.take(FIRST)
        for quest in self.due():
            self.take(quest)

    def arrive(self):
        """The player is in another place, or has logged in."""
        for dialog in self.talks:  # a conversation that the player left by travelling: it begins again
            self.session.set_attr(self.session.avatar_id, ["Dialog_dialogData", dialog], None)
        self.talks.clear()
        if not self.told:  # after the login
            for number in (int(number) for number, (_, heard) in self.calls().items() if heard):
                self.call("Communication.BitsetAutoSyncFunc", "rewardRecord", number, True)
        self.session.handbook.diaries.happened("ArriveSpace", 1, dict(idType="map", idValue=self.session.spaceno))
        self.session.handbook.check()
        self.enclose()
        if self.away():
            return
        self.show_people()
        for quest in map(int, list(self.active())):
            if script(quest):
                self.start(quest, recover=quest not in self.fresh)
            else:
                self.missing(quest)

    def enclose(self):
        """In a place that is only there for a quest, the client has a button to leave it (phase: the live game's word for such a place). Several
        quests can have the same one. It is there for the one that the player follows: in that of another quest the client does not count it when
        he reaches a goal (TaskComponent.CheckInOtherTaskPhase)."""
        theirs = [] if region(self.here()) in MAPS else [quest for quest in map(int, self.active()) if script(quest) and self.here() in places(quest).values()]
        inside = next((quest for quest in (self.session.avatar.get("topTask"), self.inside) if quest in theirs), theirs[0] if theirs else 0)
        if inside != self.inside:
            self.inside = inside
            self.session.set_props(self.session.avatar_id, {"Task_phaseTaskId": inside, "Task_showPhaseExit": bool(inside)})

    def leave(self):
        """Out of it, to the same spot of the open world. The quest goes on when the player comes back (follow)."""
        if self.inside and not self.away():
            self.go(outside(self.here()), self.session.position, self.session.yaw)

    def finished(self):
        return self.session.avatar.setdefault("questsDone", {})

    def due(self):
        """The quests that the player gets now, those of the story first."""
        data, found = combat.table("TaskData"), []
        following = [q for done in self.finished() if script(int(done)) for q in script(int(done))["TaskData"].get("postTask", [])]
        for quest in map(int, data or following):
            wants = data.get(str(quest), {"Formal": 1})
            if str(quest) in self.active() or str(quest) in self.finished():
                continue
            extra = quest in UNRELEASED
            if extra and "10164" not in self.finished():
                continue
            if quest in GIVEN:
                extra = handbook.step_done(self.session, *map(int, GIVEN[quest].split(":")))
            if (extra or wants.get("Formal")) and self.ready(quest, wants):
                if not script(quest):
                    self.missing(quest)
                elif (extra or script(quest)["TaskData"].get("autoGet")) and self.ready(quest, script(quest)["TaskData"]):
                    if quest in UNRELEASED and not any(self.realm_run(node["Param"]) for node in script(quest)["NodeData"].values()
                                         if node["Type"] == "TaskGamePlaySuccess"):
                        continue
                    found.append(quest)
        return sorted(found, key=lambda quest: (kind_of(quest) != MAIN, quest))

    def ready(self, quest, wants):
        """Whether what a quest waits for has happened: the end of another one (10157) or one of its steps (10157:6), a team level, a
        condition, a character. When it is after one that is not in the game (Formal), the Handbook asks for it."""
        me, before = self.session, wants.get("frontTask") or []
        if any(not combat.table("TaskData").get(front.split(":")[0], {"Formal": 1}).get("Formal") for front in before):
            return quest in me.handbook.quests()
        return (all(handbook.step_done(me, *map(int, front.split(":"))) for front in before)
                and me.avatar.get("teamLevel", 1) >= int(wants.get("level") or 0)
                and (not wants.get("condition") or me.conditions.unlocked(wants["condition"]))
                and (not wants.get("roleLock") or wants["roleLock"] in me.relics.levels))

    def look(self):
        """Something has changed that other quests may wait for."""
        for quest in self.due():
            self.accept(quest)

    def missing(self, quest):
        if quest not in self.lacks:
            self.lacks.add(quest)
            self.session.log(f"quest {quest}: no runtime/tables/taskData_{quest}.json (docs/quests.md)")

    def take(self, quest):
        """The quest is the player's from now on."""
        if not script(quest):
            self.missing(quest)
            return False
        self.active()[str(quest)] = {"node": script(quest)["StartNodeID"], "done": []}
        flip(self.switches(), self.node(quest)["Param"])
        self.pass_over(quest)
        self.fresh.add(quest)
        return True

    def accept(self, quest):
        """The same for a player who is in the place already."""
        if not self.take(quest):
            return
        if not self.session.avatar.get("topTask"):
            self.session.avatar["topTask"] = quest  # before another one that comes at the same time, if he has to go somewhere first
            self.bring(quest)
        self.show_people()
        self.start(quest)

    def load(self, quest):
        """The client loads the script of a quest when the player gets it, whatever its steps: tools/livetable.py can read
        it then. An experiment for a session that is thrown away: the quest stays on the client without a step."""
        self.session.set_attr(self.session.avatar_id, ["Task_taskData", quest], {
            "taskID": quest, "taskAcceptStatus": ACCEPTED, "firstShow": True, "finishIdxs": [], "nodeMap": {}})
        self.call("Task.AcceptTask", quest)

    def pass_over(self, quest):
        """On to the next step that the player has to do something for."""
        while self.node(quest)["Type"] in SILENT or self.nothing_there(quest):
            self.leave_node(quest)
        gate.DB.save()

    def nothing_there(self, quest):
        """The step only waits until the player is in a place where a mission ends, such as 500203 after "Singularity: Order" (10164)."""
        return (self.node(quest)["Type"] == "TaskTargetPos" and self.node(quest)["Param"].get("targetType") == steps.ANYWHERE
                and region(self.place(quest)) not in (0, *MAPS, region(self.here())))

    def leave_node(self, quest, failed=False):
        saved, node = self.active()[str(quest)], self.node(quest)
        if "idx" in node["Param"] and not failed and node["Param"]["idx"] not in saved["done"]:  # some come again after a failure
            saved["done"].append(node["Param"]["idx"])
        if any(name.startswith(handbook.UNLOCK) for name in node["Param"].get("ex_unLockNewFuncs", [])):
            self.session.handbook.open()
        self.session.handbook.check()
        if node["Param"].get("reward") and not failed:
            self.session.rewards.give(*node["Param"]["reward"])
        end = [key for key, other in script(quest)["NodeData"].items() if other["Type"] == "TaskFinishNode"]
        following = node["Output"].get("__fail__" if failed else "__out__") or end
        if len(following) > 1:
            self.session.log(f"quest {quest}: {saved['node']} goes on in {len(following)} ways, only the first is followed")
        flip(self.switches(), node["Param"], end=True)
        saved["node"] = following[0]
        flip(self.switches(), self.node(quest)["Param"])
        saved.pop("count", None)

    def start(self, quest, recover=False):
        """The client gets the step the quest is at."""
        session, saved, node = self.session, self.active()[str(quest)], self.node(quest)
        if node["Type"] == "TaskFinishNode":
            return self.complete(quest)
        if self.loading():
            return
        self.clear(quest)
        self.parts.look(quest, script(quest)["NodeData"], saved["done"], node["Param"].get("idx"),
                        lambda place: not self.away() and region(place) == region(self.here()))
        if node["Param"].get("achievementType") == LEVEL:  # a player who was at this step before there was a Handbook
            session.handbook.open()
        if node["Type"] not in steps.OTHERS or (quest, node["Param"].get("idx")) in steps.OWN:
            self.work[quest] = steps.work(quest, node)(self, quest, saved["node"], node)
        session.set_attr(session.avatar_id, ["Task_taskData", quest], self.record(quest))
        if quest not in self.told and not session.avatar.get("topTask"):
            session.avatar["topTask"] = quest
        self.told.add(quest)
        self.show_top()
        if self.runs(quest):
            self.wayside.begin(quest, saved["done"], node["Param"].get("idx"), {
                each["Param"].get("idx"): places(quest).get(key) for key, each in script(quest)["NodeData"].items()})
        else:
            self.wayside.leave(quest)
        first = quest in self.fresh
        if first:  # the banner with its name
            self.fresh.discard(quest)
            self.call("Task.AcceptTask", quest)
        self.call("Task.StartTaskNodeFromServer", quest, saved["node"], {"customData": self.custom(quest, recover)}, recover, first)
        session.log(f"quest {quest}: {node['Type']} {saved['node']}")
        for wait, line in () if recover or not self.runs(quest) else seen.LINES.get(saved["node"], ()):
            asyncio.get_running_loop().call_later(wait, self.remark, quest, saved["node"], line)
        if node["Type"] == "TaskNewbie":
            self.train(quest, node)
        elif node["Type"] == "TaskTeleport":
            if self.runs(quest) and not asks(node) and (self.over or not self.away()):
                self.travel(quest, node)
        elif self.there(quest):
            if self.runs(quest):
                lifts.place(self, quest, saved["done"], node["Param"].get("idx"))
                trackers.trail(self, quest, node["Param"].get("idx"))
            self.show_things(quest, node)
            self.offer()
            if not self.runs(quest):
                pass
            elif quest in self.work:
                self.work[quest].begin()
            elif node["Type"] == "TaskTalk" and (node["Param"].get("skipNpc") or not self.character(*people_in(node["Param"]))):
                # nobody to walk up to: it follows by itself
                self.session.later(TALK_AFTER, self.session.step, functools.partial(self.speak, quest, saved["node"]))

    def runs(self, quest):
        """A film, a fight or a journey waits until the player follows the quest, unless the step says that it does not (ex_stillRun)."""
        return (quest == self.session.avatar.get("topTask") or bool(self.node(quest)["Param"].get("ex_stillRun"))
                or quest in self.work and self.work[quest].background)

    def show_top(self, asked=False):
        """The client learns which quest the player follows. It has no listener for the property. asked: the player has chosen it."""
        quest = self.session.avatar.get("topTask") or 0
        if quest != self.shown:
            self.session.set_props(self.session.avatar_id, {"Task_topTask": quest})
            self.call("Task.OnTopTaskChange", self.shown, quest, asked)
            self.shown = quest
            self.enclose()

    def track(self, quest, asked=False):
        """The player follows another quest, or none (0). What the server does for the old one stops, and begins again later."""
        before = self.session.avatar.get("topTask")
        self.session.avatar["topTask"] = quest
        gate.DB.save()
        self.show_top(asked)
        self.show_people()
        for each in {before, quest} if before != quest else ():
            if str(each) in self.active() and script(each):
                if asked and each == quest and self.node(quest)["Type"] == "TaskTeleport" and asks(self.node(quest)):
                    continue  # the client asks him now
                self.start(each, recover=True)

    def tick(self):
        self.wayside.tick(region)

    def clear(self, quest):
        """What was only there for the step the quest is at."""
        if quest in self.work:
            self.work.pop(quest).leave()
        for eid in self.made.pop(quest, []):
            self.session.remove_entity(eid)

    def train(self, quest, node):
        """The quest waits until the player has got further in the Handbook, or has a higher team level."""
        param, book = node["Param"], self.session.handbook
        if param["achievementType"] == LEVEL and not handbook.chapters():
            self.session.log(f"quest {quest}: no runtime/tables/HandBookChapterData.json, it goes on without the Handbook (docs/quests.md)")
        elif self.newbie(param) < param["num"]:
            if param["achievementType"] == LEVEL:
                book.show_season(False)
            return
        book.show_season(True)
        self.finish(quest, self.active()[str(quest)]["node"])

    def grown(self):
        """The player has reached the next chapter of the Handbook, or another team level."""
        for quest in map(int, list(self.active())):
            if quest in self.told and script(quest) and self.node(quest)["Type"] == "TaskNewbie":
                self.session.set_attr(self.session.avatar_id, ["Task_taskData", quest], self.record(quest))
                self.train(quest, self.node(quest))
        self.look()

    def reported(self, quest, node_id):
        """The client says that the player has done a step, or that he agrees to a journey."""
        if self.active().get(str(quest), {}).get("node") != node_id or not script(quest):
            return
        if self.node(quest)["Type"] == "TaskTeleport":
            self.travel(quest, self.node(quest))
        elif self.node(quest)["Type"] in BY_CLIENT:  # the others are for us to say
            self.finish(quest, node_id)

    def finish(self, quest, node_id, failed=False):
        """The player has done a step, or was too slow for it."""
        if self.active().get(str(quest), {}).get("node") == node_id:  # it tells us again until it has the next one
            self.go_on(quest, failed=failed)

    def go_on(self, quest, times=1, failed=False):
        """The next step, or one further on. failed: the way that the quest has for that."""
        node_id, param = self.active()[str(quest)]["node"], self.node(quest)["Param"]
        self.clear(quest)
        for _ in range(times):
            self.leave_node(quest, failed)
        self.pass_over(quest)
        self.show_people()
        self.call("Task.EndTaskNodeFromServer", quest, node_id, 0 if failed else END_SUCCESS)
        self.switch_character(quest, param)
        if quest != self.session.avatar.get("topTask") or not self.bring(quest):
            self.start(quest)
        self.look()

    def switch_character(self, quest, param):
        """The quest goes on with a certain character, if the player has him. The client has asked him."""
        if param.get("ex_switch_roleID") and quest == self.session.avatar.get("topTask"):
            self.session.avatar.pop("lent", None)  # he goes on as this one after a mission, too
            self.session.characters.take(param["ex_switch_roleID"])

    def skip(self, quest):
        """SKIP, beside the quest on the screen. It goes to the next one of the steps that TaskPassData has for the quest, and that one is
        done as well: they are the last ones before a mission, a chapter of the Handbook or the end."""
        if str(quest) not in self.active() or not script(quest):
            return
        nodes, points = script(quest)["NodeData"], combat.table("TaskPassData").get(str(quest), {})
        way = [self.active()[str(quest)]["node"]]
        while following := nodes[way[-1]]["Output"].get("__out__"):
            way.append(following[0])
            if str(nodes[way[-1]]["Param"].get("idx")) in points:
                self.go_on(quest, len(way))
                return self.call("Task.PassTaskRev", quest, nodes[way[-1]]["Param"]["idx"])
        self.session.log(f"quest {quest}: TaskPassData has no step to skip to (tools/gamedata.py)")

    def complete(self, quest):
        session, again = self.session, self.session.commissions.holds(quest)  # a daily commission can come again
        with gate.DB.whole():
            if again and not session.commissions.pay(quest):  # it stays at its last step, and start() tries again at the next arrival
                return
            clean(self.switches(), quest)
            del self.active()[str(quest)]
            self.wayside.over(quest)
            if session.avatar.get("topTask") == quest:
                del session.avatar["topTask"]
            if not again:
                self.finished()[str(quest)] = 1
            gate.DB.save()
        if not again:
            session.set_attr(session.avatar_id, ["Task_finishedTaskRecord", quest], {"taskID": quest})
            exploration.finished(session, quest)
            if session.handbook.level() and any(str(quest) in story for story in handbook.journeys()):
                session.handbook.check()
        if quest in self.told:  # deleting what is not there is an error for the client
            session.set_attr(session.avatar_id, ["Task_taskData", quest], None)
        self.call("Task.TaskSuccess", quest)  # its line leaves the screen; the next quest would only replace it
        session.log(f"quest {quest}: finished")
        if again:
            self.told.discard(quest)
            session.commissions.finished(quest)
        self.look()
        if not session.avatar.get("topTask"):  # nothing follows: on with another quest of the story
            self.track(next((int(q) for q in self.active() if script(int(q)) and kind_of(int(q)) == MAIN), 0))

    def abandon(self, quest):
        """The player has it no more, and it is not done."""
        if str(quest) not in self.active():
            return
        self.clear(quest)
        self.parts.undo(quest)
        clean(self.switches(), quest)
        del self.active()[str(quest)]
        self.fresh.discard(quest)
        if self.session.avatar.get("topTask") == quest:
            del self.session.avatar["topTask"]
        gate.DB.save()
        if quest in self.told:
            self.told.discard(quest)
            self.session.set_attr(self.session.avatar_id, ["Task_taskData", quest], None)
            self.call("Task.TaskFailure", quest)
        self.session.log(f"quest {quest}: given up")

    def props(self):
        """What the client has to know from the login on."""
        self.shown, self.on = self.session.avatar.get("topTask") or 0, dict(self.switches())
        return {"Dialog_dialogData": {}, "Communication_unlockTimeRecord": {int(number): since for number, (since, _) in self.calls().items()},
                "Blackboard_blackboard": {"task": {"systemKey": "task", "customData": dict(self.on)}},
                "Task_topTask": self.shown,
                "Task_finishedTaskRecord": {int(q): {"taskID": int(q)} for q in self.session.avatar.get("questsDone", {})}}

    # ---- who is away ----
    def switches(self):
        """The switches of the story, {name: value}. An older save does not have them: they follow from what the player has done."""
        avatar = self.session.avatar
        if "switches" not in avatar:
            found = avatar["switches"] = dict(SWITCHES)
            for quest in filter(script, map(int, [*self.finished(), *self.active()])):
                now = self.active().get(str(quest), {}).get("node")
                for at in places(quest):
                    flip(found, script(quest)["NodeData"][at]["Param"])
                    if at == now:
                        break
                    flip(found, script(quest)["NodeData"][at]["Param"], end=True)
                if not now:
                    clean(found, quest)
        return avatar["switches"]

    def hide(self, cast):
        """The client hides who or what has the name of a switch that is on (TaskBehavior.invisibleKeys), whatever its value is. cast: the
        people whom the quests need: nobody of them is hidden."""
        needed = {name for key in cast.values() for name in hidden_by(key)}
        on, me = {name: value for name, value in self.switches().items() if name not in needed}, self.session.avatar_id
        changed = [name for name in {**self.on, **on} if on.get(name) != self.on.get(name)]
        for name in changed:
            self.session.set_attr(me, ["Blackboard_blackboard", "task", "customData", name], on.get(name))
        if changed:  # it only looks when this changes (BlackboardComponent)
            self.session.set_props(me, {"Blackboard_blackboardValueForClientNotify": {"task": sorted(changed)}})
        self.on = on

    def hidden(self, key):
        """Whether the client hides this character."""
        return any(name in self.on for name in hidden_by(key))

    # ---- people ----
    def cast(self, quest):
        """Who the player meets from this point of the quest on, in the map he is in: [(how many steps later, key in the level script)]"""
        nodes, where, saved = script(quest)["NodeData"], places(quest), self.active()[str(quest)]
        for idx, keys in reversed(SCENES.get(quest, [])):
            if idx in saved["done"]:
                return [(0, key) for key in keys if key in characters() and region(self.here()) in map(region, where.values())]
        way, found, later = list(where), [], 0
        for at in way[way.index(saved["node"]):] if saved["node"] in where else []:
            if region(where[at]) == region(self.here()):
                found += [(later, key) for key in people_in(nodes[at]["Param"])]
            later += nodes[at]["Type"] not in ("TaskTargetPos", *SILENT)  # who comes after a walk is there when the player gets there
        return found

    def everybody(self):
        """{NpcPrefab key: key in the level script} of those who are in this place because of a quest. Nobody is in two spots: the client
        cannot do with that. Whom a quest needs now comes first, and the quest that the player follows comes before the others. Who has a
        usual place here only leaves it when a quest needs him elsewhere. For a walk to somebody he has to be there: without him the client
        does not say that the player has arrived (10157)."""
        usual, top, found = gate.level_scripts(self.session.spaceno), self.session.avatar.get("topTask"), []
        at_home = {npc["prefabID"] for npc in characters().values() if npc["etsName"] in usual}
        for quest in map(int, self.active()):
            for number, (later, key) in enumerate(self.cast(quest) if script(quest) else ()):
                if not later or person(key) not in at_home:
                    found.append((later > 0, quest != top, kind_of(quest) != MAIN, quest, number, key))
        cast = {}
        for *_, key in sorted(found):
            cast.setdefault(person(key), key)
        return cast

    def moved(self, place):
        """{level script: {entity: {"taskID", "pos"}}} of the characters that quests have in a destination."""
        found = {}
        for quest in map(int, self.active()):
            for key in people_in(self.node(quest)["Param"]) if script(quest) and region(self.place(quest)) == region(place) else ():
                npc = characters()[key]
                found.setdefault(npc["etsName"], {})[npc["entityKey"]] = {"taskID": quest, "pos": npc["position"]}
        return found

    def show_people(self):
        """The characters of the quests. Somebody who is somewhere else already moves."""
        if self.loading():
            return
        cast, before = self.everybody(), {}
        self.hide(cast)
        for there in (self.people, self.standing):
            for eid, key in list(there.items()):
                if cast.get(person(key), key) != key:
                    before[person(key)] = eid
                    del there[eid]
                    self.session.remove_entity(eid)
        for who, key in cast.items():
            if key in (*self.people.values(), *self.standing.values()):
                continue
            usual = characters()[key]["etsName"] in gate.level_scripts(self.session.spaceno)  # create_character puts him into self.standing
            eid = self.session.create_character(characters()[key], quest=not usual)
            if eid and not usual:
                self.people[eid] = key
            for work in self.work.values():  # another quest wants something from him too
                if eid and before.get(who) in work.things:
                    work.things[eid] = work.things.pop(before[who])

    def show_things(self, quest, node):
        """What one can use in this step (TaskAutoAddInteractComponent), such as the way into a mission."""
        for added in node["Param"].get("autoAddInteract_cfgs", []):
            script_name = added["target"]["name"]
            for key in added["target"]["entity"]:
                if thing := combat.table("Ets2Data/PyNeedEtsData").get(script_name, {}).get(key):
                    self.make(quest, script_name, key, thing, *((c["interactID"], c["jumpToPanelID"]) for c in added["cfgs"]))

    def make(self, quest, script_name, key, thing, *choices):
        """Something that is there until the end of the step. choices: what the player can do with it, and the screen that this opens."""
        eid = self.session.create_in_space(thing["entityType"], {
            "belongEtsName": script_name, "entityKey": key, **steps.shown(script_name, key), "Interact_cfgs": [gate.interact_cfg(*choice) for choice in choices]}, thing["position"])
        self.made.setdefault(quest, []).append(eid)
        return eid

    def helped(self):
        """The player uses an ability: a step may wait for that."""
        for work in list(self.work.values()):
            work.helped()

    def hit(self, eid):
        """Whether the player has shot something that belongs to the step of a quest."""
        return any(work.hit(eid) for work in list(self.work.values()))

    def character(self, *keys):
        """The entity id of the first of these characters that is here, in whichever spot."""
        there = {person(key): eid for people in (self.standing, self.people) for eid, key in people.items()}
        return next((there[person(key)] for key in keys if person(key) in there), None)

    def offer(self):
        """The client asks for the choices of a character only when the player comes near him. If he is there already, they
        have to change with the step."""
        for eid, key in (*self.people.items(), *self.standing.items()):
            if math.dist(self.session.position, characters()[key]["position"]) < NEAR and not self.hidden(key):
                self.call("InteractAvatar.OnReciveInteractChoiceList", eid.decode(), self.choices(eid), 0)

    def choices(self, eid):
        """What the quests add to the choices of a character (InteractPlayerComponent.OnReciveInteractChoiceList)."""
        found, key, top = [], self.people.get(eid) or self.standing.get(eid), self.session.avatar.get("topTask")
        for quest in sorted(map(int, self.active()), key=lambda quest: quest != top):  # the one that he follows comes first
            if not key or not script(quest) or not self.there(quest):
                continue
            node, work = self.node(quest), self.work.get(quest)
            choice = {"id": "", "fromType": FROM_TASK, "interactData": {}, "taskNodeID": self.active()[str(quest)]["node"], "taskID": quest}
            if node["Type"] == "TaskTalk" and person(key) in map(person, people_in(node["Param"])):
                found.append({**choice, "uiType": TASK_DIALOG, "id": dialog_of(node["Param"])})
            elif work and eid in work.things and work.param.get("interactID") not in self.usual(eid):
                found.append({**choice, **work.choice()})
        return found

    def usual(self, eid):
        """What one can always do with a character (InteractData keys): a quest that asks for it does not offer it once more."""
        return {number for number, _ in gate.NPC_CHOICES.get(characters()[self.standing[eid]]["prefabID"], [])} if eid in self.standing else set()

    def use(self, eid, number):
        """The player has chosen something at a thing or a character (an InteractData key)."""
        somebody = eid in self.people or eid in self.standing  # he has other choices as well
        for work in list(self.work.values()):
            if eid in work.things and (not somebody or number == (work.param.get("interactID") or TASK_CHOICE)):
                work.used(eid)

    def talk(self, dialog, who):
        """The player has chosen to talk about a quest. A conversation begins when it appears in Dialog_dialogData
        (DialogComponent._OnDialogDictSet)."""
        for choice in self.choices(who):
            if choice["uiType"] == TASK_DIALOG and choice["id"] == dialog:
                self.begin(dialog, choice["taskID"], choice["taskNodeID"], who)

    def begin(self, dialog, quest, node_id, who):
        if dialog not in self.talks:
            self.talks.add(dialog)
            self.session.set_attr(self.session.avatar_id, ["Dialog_dialogData", dialog],
                                  {"id": dialog, "fromType": FROM_TASK, "taskID": quest, "taskNodeID": node_id, "entityID": who.decode()})

    def say(self, dialog):
        """Lines that the player hears, with their text on the screen, and that no quest waits for. They come one after the other. The client
        says when one is over (talked), and it has to be gone then, or it begins again."""
        if dialog and dialog not in self.talks:
            self.talks.add(dialog)
            self.session.set_attr(self.session.avatar_id, ["Dialog_dialogData", dialog],
                                  {"id": dialog, "entityID": self.session.avatar_id.decode()})

    def speak(self, quest, node_id):
        """A conversation that nobody has to be asked for (skipNpc), if the player is still at that step."""
        if self.active().get(str(quest), {}).get("node") == node_id and self.there(quest):
            if not self.session.settled:
                return self.session.later(TALK_AFTER, self.session.step, functools.partial(self.speak, quest, node_id))
            who = self.character(*(key for _, keys in SCENES.get(quest, []) for key in keys)) or self.session.avatar_id
            self.begin(dialog_of(self.node(quest)["Param"]), quest, node_id, who)

    def remark(self, quest, node, line):
        """Somebody says something, if the quest is still at this step."""
        if self.active().get(str(quest), {}).get("node") == node:
            self.session.say(line)

    def talked(self, dialog):
        """The conversation is over."""
        if dialog not in self.talks:  # deleting what is not there is an error for the client
            return
        self.talks.remove(dialog)
        self.session.set_attr(self.session.avatar_id, ["Dialog_dialogData", dialog], None)
        for quest in map(int, list(self.active())):
            if script(quest) and dialog_of(self.node(quest)["Param"]) == dialog:
                self.finish(quest, self.active()[str(quest)]["node"])

    # ---- the other steps ----
    def event(self, name, **facts):
        """Something has happened that a TaskTargetListen may wait for (TargetListenData)."""
        for quest in map(int, list(self.active())):
            if not script(quest) or "targetID" not in self.node(quest)["Param"]:
                continue
            saved, wanted = self.active()[str(quest)], listener(self.node(quest)["Param"]["targetID"])
            if wanted.get("listenEvent") == name and all(fits(facts.get(k), v) for k, v in wanted.get("condition", {}).items()):
                saved["count"] = saved.get("count", 0) + 1
                gate.DB.save()
                self.update(quest)

    def missions(self):
        """The quests that wait for a mission, and what they say about it."""
        return [(quest, node["Param"]) for quest in map(int, list(self.active())) if script(quest)
                for node in (self.node(quest), *self.children(quest)) if node["Type"] == "TaskGamePlaySuccess"]

    def lead(self, dungeon):
        """Who the player has to be in this mission, or None. DungeonData says it for some (useRole), and the entrance for others
        (switch_roleID). Of the campaign six entrances say Wolf, and the others nothing. There it is always Wolf, who is in its films."""
        if role := combat.table("DungeonData").get(str(dungeon), {}).get("useRole"):
            return formal(role)
        if dungeon in bootcamp.dungeons():
            return bootcamp.role(dungeon)
        if dungeon in story():
            return roles.WOLF
        for _, param in self.missions():
            if rules(param).get("gameplayType") == ALONE and dungeon in rules(param).get("dungeonList", []):
                for choice in (choice for added in param.get("autoAddInteract_cfgs") or [] for choice in added["cfgs"]):
                    if choice.get("switch_roleID"):
                        return formal(choice["switch_roleID"])
        return None

    def children(self, quest):
        """The steps in the current one, if that is a group (steps.Group)."""
        nodes = script(quest)["NodeData"]
        return [nodes[key] for key in self.node(quest)["Param"].get("childNodeList") or [] if key in nodes]

    def won(self, dungeon):
        """The player has won a mission (DungeonData key), and leaves it."""
        for _, param in self.missions():
            parts = rules(param).get("dungeonList", [])
            if dungeon in parts[:-1] and prologue.story_of(parts[parts.index(dungeon) + 1]):  # "The Chase" (M6) goes on outside
                return self.session.enter_dungeon(parts[parts.index(dungeon) + 1])
        self.over = True
        for quest, param in self.missions():
            if dungeon in rules(param).get("dungeonList", []):
                self.pass_mission(quest, param)
        for quest in map(int, list(self.active())):
            if script(quest) and self.place(quest) == dungeon and signal_of(self.node(quest), dungeon):
                self.finish(quest, self.active()[str(quest)]["node"])

    def won_strike(self, gameplay):
        """A quest wants its own strike, however hard. If the server does not have that one, any other will do. In the Realm of the Nine
        it wants a kind ("Complete Singularity: Order once"), so any tower of that kind counts, and so does any run of Morgran's Prey."""
        self.session.mentor.promote()
        counted = set()  # a group has several missions, but one run is only one step
        for quest, param in self.missions():
            if quest not in counted and (
                    rules(param).get("gameplayType") == STRIKE and strikes.place(activity(param)) in (None, strikes.place(gameplay))
                    or activity(param) == gameplay and trove.dungeon(gameplay)
                    or nine.mode(gameplay) and nine.mode(gameplay) == rules(param).get("gameplayType")
                    or prey.dungeon(gameplay) and prey.dungeon(activity(param))):
                # its reward comes from the strike
                self.finish(quest, self.active()[str(quest)]["node"])
                counted.add(quest)

    def launch(self, panel):
        """LAUNCH at the entrance of a mission. One that the server does not have yet counts as won."""
        for quest, param in self.missions():
            if panel_of(param) == panel:
                dungeon = self.dungeon_of(param)
                return self.session.enter_dungeon(dungeon) if dungeon else self.playable(param) or self.pass_mission(quest, param)
        if panel in MISSIONS:
            self.session.enter_dungeon(MISSIONS[panel])

    def pass_mission(self, quest, param):
        for place in rules(param).get("dungeonList") or []:
            missions.lacks(f"mission {place}, which quest {quest} counts as won", tuple(missions.names(place)))
        if reward := reward_of(param):
            self.session.rewards.give(reward)
        self.finish(quest, self.active()[str(quest)]["node"])

    def realm_run(self, param):
        """20211 names an old Expanse tower. Any current tower of that kind counts."""
        gameplay = activity(param)
        kind = rules(param).get("gameplayType")
        if (kind != nine.EXPANSE or str(gameplay) in nine.expanse()) and self.session.nine.known(gameplay):
            return gameplay
        if kind in (nine.ORDER, nine.CHAOS, nine.EXPANSE):
            towers = nine.expanse() if kind == nine.EXPANSE else combat.table("DungeonCrawlData")
            return next((tower for tower in sorted(map(int, towers)) if nine.mode(tower) == kind and self.session.nine.known(tower)), None)

    def asks_for(self, gameplay):
        """Whether a quest is at a step that waits for just this activity."""
        return any(int(gameplay) in (activity(param), self.realm_run(param)) for _, param in self.missions())

    def played(self, gameplay):
        """Whether the player has won a mission of the story. Those are not in avatar["finished"], but the step that waited for it is done."""
        return any(handbook.step_done(self.session, *step) for step in steps_for(gameplay))

    def playable(self, param):
        return (rules(param).get("gameplayType") == STRIKE or bool(self.realm_run(param)) or bool(prey.dungeon(activity(param)))
                or bool(self.dungeon_of(param) or trove.dungeon(activity(param))))

    def dungeon_of(self, param):
        """The dungeon of the mission of a step, if the server has a story for it (prologue.story_of). The way into a strike is another one."""
        if rules(param).get("gameplayType") == STRIKE:
            return None
        return next((dungeon for dungeon in rules(param).get("dungeonList", []) if prologue.story_of(dungeon)), None)

    def travel(self, quest, node):
        """The quest brings the player somewhere."""
        param, node_id, place = node["Param"], self.active()[str(quest)]["node"], self.place(quest)
        position, yaw = param["position"] if param["position"] not in steps.NOWHERE else None, math.radians(param.get("direction", 0.0))
        missions = [other["Param"] for other in script(quest)["NodeData"].values() if other["Type"] == "TaskGamePlaySuccess"]
        if any(place in rules(mission).get("dungeonList", []) and not self.playable(mission) for mission in missions):
            self.finish(quest, node_id)  # into a mission that the server does not have yet
        elif not self.over and place in (self.here(), region(self.here())):
            if position:
                self.session.teleport(position, yaw)
            self.finish(quest, node_id)
        else:  # the next step begins when he gets there
            self.switch_character(quest, param)
            self.leave_node(quest)
            self.pass_over(quest)
            self.go(place, position, yaw)

    # ---- calls and films ----
    def calls(self):
        """{number: [when somebody has called, whether the player has heard all of it]}"""
        return self.session.avatar.setdefault("calls", {})

    def ring(self, name):
        """Somebody calls the player (CommunicationData). False if there is no such call."""
        number = combat.table("CommunicationData").get(name, {}).get("btIdx")
        if number is None:
            return False
        if str(number) not in self.calls():
            self.calls()[str(number)] = [int(time.time()), 0]
            gate.DB.save()
            self.session.set_attr(self.session.avatar_id, ["Communication_unlockTimeRecord", number], self.calls()[str(number)][0])
        return True

    def heard(self, name):
        """He has heard all of it."""
        number = combat.table("CommunicationData").get(name, {}).get("btIdx")
        if str(number) in self.calls():
            self.calls()[str(number)][1] = 1
            gate.DB.save()
            self.call("Communication.BitsetAutoSyncFunc", "rewardRecord", number, True)
        self.told_by(steps.Call, name)

    def film_over(self, name):
        self.told_by(steps.Film, name)

    def told_by(self, kind, name):
        """The client says that a film or a call is over."""
        for work in list(self.work.values()):
            if isinstance(work, kind) and work.name == name:
                work.done()

    def follow(self, quest):
        """The player wants to be brought to the step (its line on the screen, or its mark on the map)."""
        if str(quest) not in self.active() or not script(quest):
            return
        if self.node(quest)["Type"] == "TaskTeleport":
            self.travel(quest, self.node(quest))
        elif quest in UNRELEASED and self.node(quest)["Type"] == "TaskGamePlaySuccess":
            if gameplay := self.realm_run(self.node(quest)["Param"]):
                self.session.strikes.match(gameplay)
        elif self.node(quest)["Type"] == "TaskGamePlaySuccess" and trove.dungeon(activity(self.node(quest)["Param"])):
            self.session.strikes.match(activity(self.node(quest)["Param"]))  # the tutorial of Shifting Gates
        elif self.place(quest):
            self.go(self.place(quest), self.spot(quest))  # right there: beside it there may be no ground


class Handlers:
    """The client's calls about quests, for GateSession."""
    def cs_Task__TryFinishTaskNode(self, eid, quest, node, *rest):
        self.quests.reported(quest, node)

    def cs_FinishCurveMotionPath(self, eid, *rest):
        """What the player follows is at the end of its way."""
        exploration.arrived(self, eid)
        for work in list(self.quests.work.values()):
            if isinstance(work, trackers.Follow):
                work.arrived(eid)

    def launch(self, eid, interact, panel, *rest):
        """LAUNCH on the screen of a mission."""
        self.quests.launch(panel)

    def hacks(self):
        return [work for work in self.quests.work.values() if isinstance(work, hacking.Hack)]

    def cs_MiniGame__CompleteMiniGame(self, eid, thing, *part):
        for work in self.hacks():
            work.complete(thing, *part[:3])

    def cs_MiniGame__CancelMiniGame(self, eid, thing, *rest):
        for work in self.hacks():
            work.cancel(thing)

    def cs_Task__SetTaskClientBB(self, eid, quest, key, value, *rest):
        """The quest was shown or its animation played. The client repeats these calls (docs/quests.md)."""
        if type(quest) is not int or key not in ("firstShow", "firstAnim") or type(value) is not int or value != 1:
            return
        saved = self.quests.active().get(str(quest))
        if not saved or saved.get("clientBB", {}).get(key):
            return
        saved.setdefault("clientBB", {})[key] = 1
        gate.DB.save()
        path = ["Task_taskData", quest]
        if key == "firstShow":
            self.set_attr(self.avatar_id, path + ["firstShow"], 0)
            self.quests.call("Task.OnMarkTaskRead", quest, 0)
        self.set_attr(self.avatar_id, path + ["clientBB", key], 1)

    def cs_Task__SetTopTask(self, eid, quest, *rest):
        self.quests.track(quest, asked=True)

    def cs_Task__PassTask(self, eid, quest, *rest):
        self.quests.skip(quest)

    def cs_Task__clientCtrlPhase(self, eid, quest, enter, *rest):
        self.quests.follow(quest) if enter else self.quests.leave()

    def cs_Destination__DestFogUnlock(self, eid, place, *rest):
        exploration.lift_fog(self, place)

    def cs_Task__TryTeleport(self, eid, quest, *rest):
        self.quests.follow(quest)

    def cs_Task__GetNpcPosData(self, eid, place, *rest):
        """The map opens: which characters stand somewhere else because of a quest?"""
        self.entity_call("RadarMap.RefreshNpcData", place, self.quests.moved(place), eid=self.avatar_id)

    def cs_Dialog__PlayDialog(self, eid, dialog, *rest):  # eid: the character
        self.quests.talk(dialog, eid)

    def cs_Dialog__FinishDialog(self, eid, dialog, *rest):
        self.quests.talked(dialog)
        self.said(dialog)

    def cs_Communication__FinishCommunicationDialog(self, eid, name, *rest):
        self.quests.heard(name)

    def cs_Movie__PlayVideoOver(self, eid, video, *rest):
        self.quests.film_over(video)


setattr(Handlers, "cs_#1773534942", Handlers.launch)  # we have no name for it: method id 1773534942
