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
    (20712, 28): ("RossiQuest02", "[G]无人机第四段终", "第四段路径", MODEL),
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
        thing, me = things[key], self.session.avatar_id.decode()
        self.guide = self.session.create_in_space("DynamicGuideEntity", {
            "belongEtsName": name, "entityKey": key, "instanceID": key, "charid": model, "createTime": time.time(),
            "rotation": thing["Edit"].get("localDirection") or [0.0, 0.0, 0.0], "Status_state": ACTIVE | WAITS, "maxhp": 1.0, "hp": 1.0, "camp": 3,
            **{field: thing["Property"][field] for field in KEPT if thing["Property"].get(field) not in (None, "")},
            "Hosting_hostingAvtID": me, "Hosting_candidate": [me], "Hosting_hostingData": {
                "defaultSpeed": -1.0, "minSpeed": -1.0, "maxSpeed": -1.0, "isPause": 0, "pathID": "", "route": [], "storylineName": name,
                "isServerCtrlDir": 0, "enablePitch": 0, "mode": STEADY}}, points[0])
        self.quests.made.setdefault(self.quest, []).append(self.guide)
        self.later(READY, lambda: self.fly(points))

    def fly(self, points):
        self.session.set_props(self.guide, {"Status_state": ACTIVE | FLIES})
        self.session.set_attr(self.guide, ["Hosting_hostingData", "route"], points)

    def arrived(self, eid):
        """The client says that it is at the end, and the player with it."""
        if eid == getattr(self, "guide", None):
            self.done()


steps.KINDS["TaskWaitEtsSignal"] = Follow
