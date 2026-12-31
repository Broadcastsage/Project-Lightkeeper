"""Steps in which a small machine flies ahead and the player follows it (docs/quests.md): the nine rumours about a tracking device,
and some steps of the quests of Rossi.

It is a DynamicGuideEntity, and the client flies it: it waits until the player is near (activeDistance, 5 m), goes on along its way, and
says when it is at the end (FinishCurveMotionPath). The server only creates it and gives it the way, a MonsterAIPath of the level script.
Two of the quests have a fight halfway: there the way is cut in two."""
import math
import re
import time

import missions
import steps

SCRIPT = r"JSM_Rumor_Mission_Arrow_\d"
MODEL = "s4547"  # "detector", with the animations dynamic_guide_detector. The level script leaves it out, as it does for all Destructibles
CART = "s4875"  # "the new mine cart of m7, for quests"
LIGHT = "s4455"  # "point of light that leads the way"
GHOST = "s3005"  # "Ghost"
# (quest, idx of the step) -> (level script, name of the guide, name of its way, model). Which guide belongs to which step is put together from
# the places and the order of the steps: ours. In the live game the cart is a vehicle of its own that goes along with the guide
GUIDES = {
    (20712, 9): ("RossiQuest02", "[G]无人机第一段", "第一段路径", MODEL),
    (20712, 8): ("RossiQuest02", "[G]无人机前往门前", "第三段路径前往门前", MODEL),
    (20713, 20): ("RossiQuest03", "[G]矿车", "第一段矿车路径", CART),
    (20713, 21): ("RossiQuest03", "[G]矿车第二段", "第二段矿车路径", CART),
    (20405, 18): ("TricksterSubQuest03F", "克劳迪亚3-22", "机灵路径3-22", GHOST),  # out of the space of pain
    (20810, 29): ("Estela_Prequest_RSR", "指引之光2", "光路径2", LIGHT),  # to the runes
    (20810, 33): ("Estela_Prequest_RSR", "指引之光3", "光路径3", LIGHT),
    (210402, 13): ("MaruQuest01", "矿车", "矿车路径", CART),
}
# The way of 210402 first goes to the cart from its end. The cart begins where it stands (the point nearest to the guide)
FROM_CART = {(210402, 13)}
ACTIVE = 2  # UConst.SceneEntityStatus, and those of this kind of thing:
WAITS, FLIES = 2 << 36, 3 << 36  # DYNAMICGUIDE_ACTIVE, DYNAMICGUIDE_FLY
STEADY = 3  # CurveMotionMode.UNIFORM_MOTION
READY = 1.0  # seconds until it sets off: the client only starts it once its model is there (chase.py does the same); ours
KEPT = ("activeDistance", "curveMotionSpeed", "hitActive", "materialIDOnCreate", "materialIDOnDestroy", "shapeType", "shapeArgs", "shapeOffset",
        "scaleVec3", "configureRBData", "ignoredByMonster", "selfAdsorbedLevel")


def script(node):
    """The level script of a step with a tracker, or None."""
    names = [each.get("name") or "" for each in node["Param"].get("wait_ets") or []]
    return next((name for name in names if re.fullmatch(SCRIPT, name)), None)


def way(things, name=None):
    """The way that it flies: [[x, y, z]]. There is only one in the scripts of the rumours."""
    return next(([list(each["Property"]["node"]) for each in thing["Property"]["nodeList"]] for thing in things.values()
                 if thing["Type"] == "MonsterAIPath" and name in (None, thing["Edit"].get("editName"))), [])


def parts(nodes, node_id, things):
    """The part of the way for a step. It ends at the fight between the two steps, if there is one: ours, from the place."""
    points, at, follows, cuts = way(things), node_id, [], []
    while following := nodes[at]["Output"].get("__out__"):  # the steps after this one
        at = following[0]
        if follows and script(nodes[at]):
            cuts.append(follows[-1])
            break
        follows.append(at)
    before = next((key for key, node in nodes.items() if key != node_id and script(node) and node["Param"]["idx"] < nodes[node_id]["Param"]["idx"]), None)
    if before:  # this is the second part: it begins where the first one has ended
        return points[len(parts(nodes, before, things)) - 1:]
    if not cuts:
        return points
    fights = [nodes[key]["Param"]["entSpawn"]["entity"] for key in follows if nodes[key]["Type"] == "TaskKillMonster"]
    spots = [missions.place(things[key]) for keys in fights for key in keys if key in things]
    if not spots or len(points) < 3:
        return points
    nearest = min(range(1, len(points) - 1), key=lambda number: min(math.dist(points[number], spot) for spot in spots))
    return points[:nearest + 1]


def road(script, path, start, end):
    """The part of a nearby Red Sea route between the closest points, in either direction."""
    points = way(steps.level(script), path)
    if not points:
        return []
    first, last = [min(range(len(points)), key=lambda i: math.dist(points[i], spot)) for spot in (start, end)]
    return points[first:last + 1] if first <= last else points[last:first + 1][::-1]


def escort(quest, idx, nodes):
    """The carts with only a positionNavEnd. Use roads of other quests and stop at the ambush."""
    crate, fight = ("新版移动载具矿车", 22) if quest == 10182 else ("新版自走矿车A", 25)
    script = "PQ-D5-02-Destination" if quest == 10182 else "RossiQuest03"
    cart = next((t for t in steps.level(script).values() if t["Type"] == "MovingVehicleEntity"
                 and t["Edit"].get("editName") == crate and t["Property"].get("charid") == CART), None)
    params = {n["Param"]["idx"]: n["Param"] for n in nodes.values() if "idx" in (n.get("Param") or {})}
    if not cart or fight not in params:
        return []
    start, end = missions.place(cart), cart["Property"].get("positionNavEnd")
    middle = params[fight].get("guideCirclePosition") if quest == 10182 else steps.spot(params[fight])
    if not start or not end or not middle or not any(middle):
        return []
    if idx == 21:
        route = [start, *road("Estela_Prequest_RSR", "AI路径-埃斯黛拉引路离开-正式", start, middle), middle]
    elif idx == 23:
        route = [middle, *road("MaruPreQuest", "移动路径1", middle, end), end]
    elif idx == 7:
        # Return through the previous fight and the approach road to the mine.
        previous = [steps.spot(params.get(i, {})) for i in (23, 5)]
        if not all(previous):
            return []
        route = [start, *previous, *road("Antonio_Quest3_RedSea", "[P]萨拉丁载具", previous[-1], middle), middle]
    else:
        turn = way(steps.level(script), "第二段矿车路径")
        if not turn:
            return []
        route = [middle, *road(script, "第二段矿车路径", middle, turn[-1]), *road("MaruPreQuest", "移动路径", turn[-1], end), end]
    if len(route) < 3 or any(math.dist(a, b) > 65 for a, b in zip(route, route[1:])):
        return []
    return route


# Match the end of each trail to its quest destination. Attal's three legs share one path.
TRAILS = {
    (10164, 8): ("NPQ-D2-04", "第一块碎片解密"),
    (10164, 13): ("NPQ-D2-04", "第二块碎片解密"),
    (10164, 14): ("NPQ-D2-04", "第三块碎片解密"),
    (10232, 1): ("PQ_C8-2", "卡巴尔脚印痕迹"),
    (20104, 24): ("Tan-2_Quest01_JSC", "痕迹1"),
    (20108, 26): ("Tan-2_Quest03_JSC", "脚步1-1"),
    (20108, 15): ("Tan-2_Quest03_JSC", "脚步1-2"),
    (20108, 63): ("Tan-2_Quest03_JSC", "脚步1-3"),
    (20108, 65): ("Tan-2_Quest03_JSC", "脚步1-4"),
    (20432, 203): ("JarenQuest01", "2-3_男孩脚印"),
    (20814, 38): ("Estela_Quest02_RSR", "足迹"),
    (20824, 31): ("Efrideet_Quest02_HAV", "脚印"),
    **{(20414, idx): ("AttalQuest02", "3-4_追踪痕迹") for idx in (305, 306, 307)},
}
LEGS = {(20414, 305): (0, 6), (20414, 306): (5, 9), (20414, 307): (8, 15)}


def trail(quests, quest, idx):
    """The client lights the next prints as the player walks. The quest still checks its own destination."""
    if (quest, idx) not in TRAILS:
        return
    script, name = TRAILS[quest, idx]
    things = steps.level(script)
    for key, thing in things.items():
        if thing["Type"] != "OfflineDynamicTrack" or thing["Edit"].get("editName") != name:
            continue
        own = thing["Property"]
        points = [p["Property"] for p in own.get("groupSingleTrackList", []) if p.get("Property", {}).get("pos")]
        start, end = LEGS.get((quest, idx), (0, len(points)))
        if end > len(points) or end - start < 2:
            return
        props = {k: v for k, v in own.items() if v not in (None, "", [], {}) and k not in ("position", "translation")}
        props.update(missions.ids({**things, key: {**thing, "script": script}}, key))
        props.update(groupSingleTrackList=points[start:end], Status_state=ACTIVE)
        eid = quests.session.create_in_space(thing["Type"], props, points[start]["pos"])
        quests.made.setdefault(quest, []).append(eid)
        return


FOOTSTEPS = {27: 3, 62: 4, 64: 5}


class Rumours(steps.Step):
    """In the search circle, approach one of the three groups of residents."""
    def begin(self):
        self.marks = [missions.place(t) for t in steps.level("AttalPreQuest").values()
                      if t["Type"] == "SpaceRadar" and re.fullmatch("1-4_流言[123]", t["Edit"].get("editName", ""))]
        if len(self.marks) != 3 or not all(self.marks):
            self.marks = []
            return super().begin()
        self.later(0.1, self.wait)

    def ready(self):
        return any(math.dist(self.session.position, pos) <= 5.0 for pos in self.marks) if self.marks else super().ready()


steps.OWN[20411, 104] = Rumours


class Footsteps(steps.Step):
    """On the trail in Jiangshi. The next signal is a radar at the next set of prints."""
    def begin(self):
        idx = self.param["idx"]
        name = f"雷达-脚步1-{FOOTSTEPS[idx]}"
        things = steps.level("Tan-2_Quest03_JSC")
        self.mark = next((missions.place(thing) for thing in things.values()
                          if thing["Type"] == "SpaceRadar" and thing["Edit"].get("editName") == name), None)
        if not self.mark:
            return super().begin()
        self.later(0.1, self.wait)

    def ready(self):
        return math.dist(self.session.position, self.mark) <= 6.0 if self.mark else super().ready()


steps.OWN.update(dict.fromkeys(((20108, idx) for idx in FOOTSTEPS), Footsteps))


def guide(session, name, key, thing, model, points):
    me = session.avatar_id.decode()
    return session.create_in_space("DynamicGuideEntity", {
        **({"belongEtsName": name, "entityKey": key, "instanceID": key} if key else {}),
        "charid": model, "createTime": time.time(),
        "rotation": thing["Edit"].get("localDirection") or [0.0, 0.0, 0.0], "Status_state": ACTIVE | WAITS, "maxhp": 1.0, "hp": 1.0, "camp": 3,
        **{field: thing["Property"][field] for field in KEPT if thing["Property"].get(field) not in (None, "")},
        "Hosting_hostingAvtID": me, "Hosting_candidate": [me], "Hosting_hostingData": {
            "defaultSpeed": -1.0, "minSpeed": -1.0, "maxSpeed": -1.0, "isPause": 0, "pathID": "", "route": [], "storylineName": name,
            "isServerCtrlDir": 0, "enablePitch": 0, "mode": STEADY}}, points[0])


def fly(session, eid, points):
    session.set_props(eid, {"Status_state": ACTIVE | FLIES})
    session.set_attr(eid, ["Hosting_hostingData", "route"], points)


class Follow(steps.Step):
    def begin(self):
        import quests
        name, who, path, model = GUIDES.get((self.quest, self.param.get("idx"))) or (script({"Param": self.param}), None, None, MODEL)
        things = steps.level(name) if name else {}
        key = next((key for key, thing in things.items() if thing["Type"] == "DynamicGuideEntity" and who in (None, thing["Edit"].get("editName"))), None)
        points = [] if key is None else way(things, path) if path else parts(quests.script(self.quest)["NodeData"], self.node_id, things)
        if (self.quest, self.param.get("idx")) in FROM_CART and points:
            points = points[min(range(len(points)), key=lambda number: math.dist(points[number], missions.place(things[key]))):]
        if len(points) < 2:  # another kind of signal, or no level script (runtime/levels)
            return super().begin()
        self.send(name, key, things[key], model, points)

    def send(self, name, key, thing, model, points):
        self.guide = guide(self.session, name, key, thing, model, points)
        self.quests.made.setdefault(self.quest, []).append(self.guide)
        self.later(READY, lambda: fly(self.session, self.guide, points))

    def arrived(self, eid):
        """The client says that it is at the end, and the player with it."""
        if eid == getattr(self, "guide", None):
            self.done()


class Escort(Follow):
    end = None

    def begin(self):
        import quests
        points = escort(self.quest, self.param["idx"], quests.script(self.quest)["NodeData"])
        if not points:
            return steps.Step.begin(self)
        self.end = points[-1]
        # A standalone guide with the other Rossi cart's speed and activation distance.
        self.send("", None, {"Edit": {}, "Property": {"activeDistance": 12.0, "curveMotionSpeed": 6.0}}, CART, points)

    def arrived(self, eid):
        if self.end and eid == self.guide:
            self.end = None
            self.done()

    def tick(self, player, step):
        if self.end and math.dist(self.end, player) <= 8:
            self.end = None
            self.later(0.1, self.done)
        return []


steps.OWN.update(dict.fromkeys(((10182, 21), (10182, 23), (20713, 7), (20713, 26)), Escort))
steps.KINDS["TaskWaitEtsSignal"] = Follow
