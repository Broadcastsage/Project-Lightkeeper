"""Which quest a place is there for (Quests.enclose, docs/quests.md): python -I tools/test_quest_places.py. Needs your own runtime/tables."""
import os
import sys
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import quests  # noqa: E402

LEVIATHAN, RIFT, HAVEN = 6054, 100301, 100101
BEFORE, NOW = 10212, 10222  # both have steps in the Leviathan
READY = all(quests.script(quest) and LEVIATHAN in quests.places(quest).values() for quest in (BEFORE, NOW))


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


if __name__ == "__main__":
    unittest.main()
