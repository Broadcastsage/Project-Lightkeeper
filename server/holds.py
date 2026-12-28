"""Quest steps in which the player has to stay at a point until something is done (docs/quests.md): the Glimmersteel of the camp 630013 is
loaded there. Their level script has an OccupyPointPVE for each. The second one stops at half until the boss is dead: that is the step between."""
import math
import time

import contracts
import fights
import missions
import steps

READY = 2  # Status_state
HALF = 0.5
LOOK, HIGH = 0.1, 5.0  # seconds; metres
# (quest, idx of the step) -> (level script, name of the point, how much of it is done before, and after)
POINTS = {
    (630013, 8): ("Camp_CabalStrike4_Common", "占领点1", 0.0, 1.0),
    (630013, 13): ("Camp_CabalStrike4_Common", "占领点2", 0.0, HALF),  # "the capture brings the boss"
    (630013, 11): ("Camp_CabalStrike4_Common", "占领点2", HALF, 1.0),
}


class Hold(steps.Step):
    point = None

    def begin(self):
        script, name, before, self.goal = POINTS[self.quest, self.param["idx"]]
        key, thing = next(((key, thing) for key, thing in steps.level(script).items()
                           if thing["Type"] == "OccupyPointPVE" and fights.name(thing) == name), (None, None))
        if not key:  # no level script (runtime/levels)
            return super().begin()
        eid = self.session.create_in_space("OccupyPointPVE", {
            "belongEtsName": script, "entityKey": key, "instanceID": key, "createTime": time.time(), "Status_state": READY,
            "rotation": thing["Edit"].get("localDirection") or [0.0, 0.0, 0.0], "Interact_num": 1, "Interact_cfgs": [], "prefabShaderDataList": [],
            **contracts.empty(thing["Property"]), "CProgress_point": 100.0 * before, "CProgress_refreshTime": time.time(),
            "GuideUI_template": "Occupation", "GuideUI_avatars": [self.session.avatar_id.decode()], "GuideUI_offset": [0, 1.0, 0],
            "GuideUI_style": -1, "GuideUI_visible": 1, "GuideUI_stamp": time.time()}, missions.place(thing))
        self.quests.made.setdefault(self.quest, []).append(eid)
        self.point = contracts.Point(self, eid, missions.place(thing), contracts.HOLD)
        self.point.held = before * contracts.HOLD
        self.look()

    def near(self, spot=None, radius=None):
        """Also for contracts.Point."""
        if spot is None:
            return super().near()
        x, y, z = self.session.position
        return math.hypot(x - spot[0], z - spot[2]) < radius and abs(y - spot[1]) < HIGH

    def look(self):
        now, point = time.monotonic(), self.point
        full = point.tick(now)
        if full or point.held + (now - point.since if point.since is not None else 0.0) >= self.goal * point.seconds:
            return self.done()
        self.later(LOOK, self.look)


steps.OWN.update(dict.fromkeys(POINTS, Hold))
