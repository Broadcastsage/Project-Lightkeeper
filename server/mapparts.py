"""Parts of a map that the steps of a quest show or hide (docs/quests.md, "Parts of the map").

A map is made of levels. A step can have a TaskSceneLevelChangeComponent: the name of one of them, and whether it is there from then on
(ex_sceneLevel_showType). The client does nothing with that by itself. It wants an entry in SceneLevelVisibleData of a DungeonDataEntity, as in the
missions (courses.py). Each player has his own, so nobody else sees a difference."""
import courses

COMPONENT = "TaskSceneLevelChangeComponent"
# (quest, idx of the step) -> what the data does not say: the floor of the map where the lift of 210304 begins has to go for the ride, or the lift goes
# down without the player. The quest hides it in step 4 and shows it again in step 5; when the live game hid it for the ride is not known
OURS = {(210304, idx): (603603, "ElevatorCube", courses.HIDE) for idx in (8, 21)}


def change(quest, param):
    """(The place, the name of the part, HIDE or SHOW) of a step, or None."""
    if (quest, param.get("idx")) in OURS:
        return OURS[quest, param["idx"]]
    if COMPONENT not in (param.get("TaskComponentList") or ()) or not param.get("ex_sceneLevel_levelName"):
        return None
    return param["ex_sceneLevel_spaceno"], param["ex_sceneLevel_levelName"], param["ex_sceneLevel_showType"]


def wanted(quest, nodes, done, idx):
    """{(place, part): HIDE or SHOW} after the steps that are over, in their order, and with the one that he is at."""
    params = {node["Param"].get("idx"): node["Param"] for node in nodes.values() if "Param" in node}
    changes = [change(quest, params[each]) for each in (*done, idx) if each in params]
    return {(place, name): state for place, name, state in filter(None, changes)}


class Parts:
    """What the client was told in this visit."""
    def __init__(self, session):
        self.session = session
        self.reset()

    def reset(self):
        """Another place: the client has all of its parts as the map says."""
        self.eid, self.said = None, {}  # said: part -> (HIDE or SHOW, the quest)

    def put(self, quest, name, state):
        self.eid = self.eid or self.session.create_in_space("DungeonDataEntity", {"dungeonNo": 0}, self.session.position)
        self.said[name] = state, quest
        courses.part(self.session, self.eid, name, state)
        self.session.log(f"quest {quest}: the part {name} of the map is {'hidden' if state == courses.HIDE else 'shown'}")

    def look(self, quest, nodes, done, idx, there):
        """A step begins. there: whether a place is the one that the player is in."""
        for (place, name), state in wanted(quest, nodes, done, idx).items():
            if there(place) and self.said.get(name, (None,))[0] != state:
                self.put(quest, name, state)

    def undo(self, quest):
        """He has given the quest up: what it has hidden is there again."""
        for name, (state, whose) in list(self.said.items()):
            if whose == quest and state == courses.HIDE:
                self.put(quest, name, courses.SHOW)
