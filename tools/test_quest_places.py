"""Which quest a place is there for (Quests.enclose, docs/quests.md): python -I tools/test_quest_places.py. Needs your own runtime/tables."""
import os
import sys
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import quests  # noqa: E402
import steps  # noqa: E402
import trackers  # noqa: E402

LEVIATHAN, RIFT, HAVEN = 6054, 100301, 100101
BEFORE, NOW = 10212, 10222  # both have steps in the Leviathan
READY = all(quests.script(quest) and LEVIATHAN in quests.places(quest).values() for quest in (BEFORE, NOW))


@unittest.skipUnless(READY, "the tables of the quests are missing: run Prepare")
class CartRoutes(unittest.TestCase):
    def test_escorts(self):
        if not all(steps.level(script) for script in ("PQ-D5-02-Destination", "RossiQuest03", "MaruPreQuest",
                                                      "Antonio_Quest3_RedSea", "Estela_Prequest_RSR")):
            self.skipTest("Prepare the Red Sea quest levels first")
        for quest, before, after in ((10182, 21, 23), (20713, 7, 26)):
            nodes = quests.script(quest)["NodeData"]
            outward = trackers.escort(quest, before, nodes)
            home = trackers.escort(quest, after, nodes)
            self.assertGreater(len(outward), 2)
            self.assertGreater(len(home), 2)
            self.assertEqual(outward[-1], home[0])
            self.assertNotEqual(outward[0], home[-1])


@unittest.skipUnless(READY, "the tables of the quests are missing: run Prepare")
class Places(unittest.TestCase):
    """The client does not count a goal in a place that is there for another quest."""
    def setUp(self):
        self.session = simfight.session()
        self.mine = self.session.quests
        self.told = []
        self.session.set_props = lambda eid, props: self.told.append(props["Task_phaseTaskId"]) if "Task_phaseTaskId" in props else None
        self.mine.call = lambda *args: None
        for quest in (BEFORE, NOW):
            self.mine.active()[str(quest)] = {"node": quests.script(quest)["StartNodeID"], "done": []}
        self.session.dungeon = None

    def go(self, space, follows=None):
        self.session.spaceno = space
        if follows is not None:
            self.session.avatar["topTask"] = follows
        self.mine.enclose()
        return self.mine.inside

    def test_the_one_he_follows(self):
        self.assertEqual(self.go(LEVIATHAN, NOW), NOW)
        self.assertEqual(self.told, [NOW])

    def test_he_follows_another_one_there(self):
        self.go(LEVIATHAN, BEFORE)
        self.session.avatar["topTask"] = NOW
        self.mine.show_top()
        self.assertEqual((self.mine.inside, self.told), (NOW, [BEFORE, NOW]))

    def test_one_that_is_not_there(self):
        """The place stays with the quest that it was there for."""
        self.go(LEVIATHAN, NOW)
        self.session.avatar["topTask"] = 10001
        self.mine.show_top()
        self.assertEqual((self.mine.inside, self.told), (NOW, [NOW]))

    def test_it_is_done(self):
        self.go(LEVIATHAN, BEFORE)
        del self.mine.active()[str(BEFORE)]
        self.assertEqual(self.go(LEVIATHAN, 0), NOW)

    def test_the_open_world(self):
        self.go(LEVIATHAN, NOW)
        self.assertEqual(self.go(RIFT), 0)
        self.assertEqual(self.go(HAVEN), 0)


@unittest.skipUnless(quests.script(20434), "the tables of the quests are missing: run Prepare")
class Steps(unittest.TestCase):
    """Where a step happens. The client only counts it in the places of its space_type; a mark on the map can name another one."""
    def test_an_old_mark(self):
        for quest, idx, place in ((20434, 102, 1003), (20434, 104, 1003), (20704, 18, 604101), (20704, 6, 604101), (20431, 304, 602605), (10201, 7, 100300)):
            nodes = quests.script(quest)["NodeData"]
            self.assertEqual([at for key, at in quests.places(quest).items() if nodes[key]["Param"].get("idx") == idx], [place], (quest, idx))

    def test_the_gate_in_haven(self):
        """He walks through it: nobody takes him to the hall behind it."""
        nodes = quests.script(10164)["NodeData"]
        self.assertIn(1001, [at for key, at in quests.places(10164).items() if nodes[key]["Param"].get("idx") == 3])

    def test_no_step_where_it_does_not_count(self):
        wrong = []
        for quest in (int(quest) for quest, data in quests.combat.table("TaskData").items() if isinstance(data, dict) and data.get("Formal") == 1):
            for key, at in quests.places(quest).items() if quests.script(quest) else ():
                node = quests.script(quest)["NodeData"][key]
                active = [each["spaceno"] for each in node["Param"].get("ets_spacenos") or [] if each["spaceno"] > 0]
                if node["Type"] == "TaskTargetPos" and node["Param"].get("space_type") == quests.NODE_SPACE and active and at and (
                        quests.region(at) not in map(quests.region, active)):
                    wrong.append((quest, node["Param"].get("idx")))
        self.assertEqual(wrong, [(10164, 3)])


if __name__ == "__main__":
    unittest.main()
