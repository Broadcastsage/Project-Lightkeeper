"""Quest steps in which somebody goes ahead (server/walkers.py): made-up quests, no game and no level scripts needed.

python -I tools/test_walkers.py"""
import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "server"))
import gate  # noqa: E402, F401
import quests  # noqa: E402
import steps  # noqa: E402
import walkers  # noqa: E402


def path(*points):
    return {"Type": "MonsterAIPath", "Edit": {}, "Property": {"nodeList": [{"Property": {"node": [float(x), 0.0, 0.0]}} for x in points]}}


def who(kind="Npc", prefab="NPC_Harrow", x=0.0):
    return {"Type": kind, "Edit": {}, "PrefabID": prefab, "Property": {"position": [x, 0.0, 0.0]}}


THINGS = {"who": who(), "attal": who("AvatarNpc", "AvatarNpc_Attal_Common"), "tank": who("CompositeMonster"),
          "other": path(0, 200), "way": path(1, 20, 40), "end": path(300)}


class WalkerTests(unittest.TestCase):
    def setUp(self):
        self.real = steps.level, quests.characters
        steps.level = lambda name: THINGS if name == "S" else {}
        quests.characters = lambda: {"S_who": {"prefabID": "NPC_Harrow", "etsName": "S", "entityKey": "who", "mapDataID": None, "position": [0.0, 0.0, 0.0]}}
        self.made, self.gone, self.over, self.timers = [], [], [], []
        self.session = SimpleNamespace(avatar_id=b"me", guids={}, free=set(), people=set(), position=(0.0, 0.0, 0.0), create_character=self.create,
                                       remove_entity=self.remove, set_props=lambda *args: None, entity_call=lambda *args, **kwargs: None)
        self.quests = SimpleNamespace(session=self.session, people={}, standing={}, work={}, finish=lambda quest, node: self.over.append(node),
                                      character=lambda name: next((eid for eid, key in self.quests.people.items() if key == name), None))

    def tearDown(self):
        steps.level, quests.characters = self.real

    def create(self, npc, quest=False):
        self.assertIn("mapDataID", npc)  # duels.meet wants it from everybody
        eid = b"npc%d" % len(self.made)
        self.made.append(npc)
        self.session.guids[eid] = len(self.made)
        return eid

    def remove(self, eid):
        self.gone.append(eid)
        del self.session.guids[eid]

    def start(self, key="who", end=(40.0, 0.0, 0.0)):
        node = {"Type": "TaskRadarMonitor", "Param": {"idx": 1, "position": list(end), "moveNpc": {"name": "S", "entity": [key]}}}
        step = walkers.Walk(self.quests, 7, "first", node)
        step.later = lambda seconds, what: self.timers.append(what)
        self.quests.work[7] = step
        step.begin()
        return step

    def test_the_way(self):
        self.assertEqual([x for x, _, _ in walkers.way(THINGS, "who", [42.0, 0.0, 0.0])], [1, 20, 40])
        self.assertEqual(walkers.way(THINGS, "who", [100.0, 0.0, 0.0]), [])  # nothing ends near there
        self.assertEqual(walkers.way(THINGS, "who", [300.0, 0.0, 0.0]), [])  # one point is no way

    def test_two_to_the_same_place(self):
        things = {**THINGS, "part": path(30, 41)}
        self.assertEqual(walkers.way(things, "who", [41.0, 0.0, 0.0])[0][0], 1)

    def test_a_way_in_two_parts(self):
        things = {"who": who(), "one": path(0, 10, 30), "two": path(31, 50, 70)}
        self.assertEqual([x for x, _, _ in walkers.way(things, "who", [70.0, 0.0, 0.0])], [0, 10, 30, 50, 70])

    def test_goes_waits_and_arrives(self):
        self.quests.people[b"old"] = "S_who"
        self.session.guids[b"old"] = 99
        step = self.start()
        self.assertEqual(self.gone, [b"old"])  # nobody is there twice
        self.assertEqual((self.made[0]["position"], self.quests.people), ([1.0, 0.0, 0.0], {b"npc0": "S_who"}))
        for _ in range(200):
            step.tick((0.0, 0.0, 0.0), 0.1)
        self.assertTrue(5 < step.walker.pos[0] < 15)  # the player does not come
        self.assertFalse(self.timers)
        for number in range(400):
            step.tick((min(40.0, number * 0.6), 0.0, 0.0), 0.1)
        self.assertEqual(len(self.timers), 1)
        self.timers.pop()()
        self.assertEqual(self.over, ["first"])
        step.leave()
        self.assertIn(b"npc0", self.session.guids)  # he stays there

    def test_another_quest(self):
        step = self.start()
        step.leave()
        self.assertEqual((self.gone, self.quests.people), ([b"npc0"], {}))

    def test_a_hero(self):
        self.start("attal")
        self.assertEqual((self.made[0]["prefabID"], self.made[0]["etsName"], self.made[0]["entityKey"]), ("NPC_Attal", "S", "attal"))
        self.assertEqual(self.quests.people, {})

    def test_by_name(self):
        named = lambda name, thing: {**thing, "Edit": {"editName": name}}
        things = {"w": named("wolf", who()), "1": named("one", path(0, 10)), "2": named("two", path(12, 20)), "3": named("wolf", path(5, 6))}
        key, points = walkers.lead(things, "wolf", ["one", "two"])
        self.assertEqual((key, [x for x, _, _ in points]), ("w", [0, 10, 12, 20]))
        self.assertEqual(walkers.lead(things, "wolf", ["none"]), (None, []))
        self.assertEqual(walkers.lead({}, "wolf", ["one"]), (None, []))

    def test_which_class(self):
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": 35}}
        self.assertIs(steps.work(20810, node), walkers.Walk)
        self.assertIsNot(steps.work(20811, node), walkers.Walk)

    def test_who_only_leads(self):
        node = {"Type": "TaskTargetPos", "Param": {"idx": 301}}
        self.assertIs(steps.work(20432, node), walkers.Guide)
        script = {"w": {**who(), "Edit": {"editName": "3-1_带路卜巴克"}}, "1": {**path(0, 3), "Edit": {"editName": "3-1_男孩带路第一段"}}}
        quests.characters = lambda: {"JarenQuest01_w": {"prefabID": "NPC_Harrow", "mapDataID": None, "position": [0.0, 0.0, 0.0]}}
        for things, there in ((script, 1), ({}, 0)):
            steps.level, self.made, self.timers = lambda name, things=things: things, [], []
            step = walkers.Guide(self.quests, 20432, "first", node)
            step.later = lambda seconds, what: self.timers.append(what)
            step.begin()
            for _ in range(200):
                step.tick((0.0, 0.0, 0.0), 0.1)
            for what in self.timers:
                what()
            self.assertEqual((len(self.made), step.there, self.over), (there, bool(there), []))

    def test_the_player_is_there_first(self):
        script = {"w": {**who(), "Edit": {"editName": "3-1_带路卜巴克"}}, "1": {**path(0, 60), "Edit": {"editName": "3-1_男孩带路第一段"}}}
        quests.characters = lambda: {"JarenQuest01_w": {"prefabID": "NPC_Harrow", "mapDataID": None, "position": [0.0, 0.0, 0.0]}}
        steps.level = lambda name: script
        for place, stands in ((58.0, 60.0), (20.0, None)):
            self.made, self.quests.people = [], {}
            step = walkers.Guide(self.quests, 20432, "first", {"Type": "TaskTargetPos", "Param": {"idx": 301}})
            step.begin()
            self.session.position = (place, 0.0, 0.0)
            step.leave()
            self.assertEqual([npc["position"][0] for npc in self.made[1:]], [stands] if stands else [])
            self.assertEqual(len(self.quests.people), len(self.made) - 1)

    def test_unavailable_pursuit_route(self):
        node = {"Type": "TaskRadarMonitor", "Param": {"idx": 10, "position": [40, 0, 0],
                                                       "moveNpc": {"name": "S", "entity": ["tank"]}}}
        work = steps.work(10192, node)(self.quests, 10192, "tank", node)
        work.later = Mock()
        with patch.object(walkers.fights, "known", return_value=True):
            work.begin()
        self.assertIsNone(work.walker)
        work.later.assert_called_once_with(steps.PAUSE, work.wait)

    def test_the_others(self):
        for key in ("tank", "nobody"):
            step = self.start(key)
            self.assertEqual(step.tick((0.0, 0.0, 0.0), 0.1), [])
        self.assertEqual((self.made, len(self.timers)), ([], 2))  # as before: a moment later, once the player is near


if __name__ == "__main__":
    unittest.main()
