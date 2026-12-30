"""Run with python -I tools/test_nine_trader.py. Synthetic perk pools only."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
with patch.dict(sys.modules, {name: Mock() for name in "combat gate gifts missions rewards strikes".split()}):
    import nine

HIM = b"trader"


class Trader(unittest.TestCase):
    def setUp(self):
        self.session = Mock()
        self.session.create_person.return_value = HIM
        self.game = nine.Nine(self.session)
        self.game.tower, self.game.level, self.game.rooms, self.game.halt = 1, 3, list(range(9)), True
        self.game.perks = {"a": "a1", "b": "b2"}
        tables = {"DungeonCrawlPerkData": {"1": {root: {"weight": 1} for root in "abcd"}},
                  "DungeonCrawlPerkUpData": {root: {"perkList": [root + "1", root + "2", root + "3"]} for root in "abcd"}}
        for name, value in (("tower", Mock(return_value={"perkpool": [[1]]})), ("chaos", Mock(return_value=True)), ("mode", Mock(return_value=nine.CHAOS)),
                            ("TRADER", "he"), ("pause", Mock(return_value=509902))):
            what = patch.object(nine, name, value)
            what.start()
            self.addCleanup(what.stop)
        self.game.after = Mock(return_value=(0, 0))
        nine.combat.table.side_effect = lambda name: tables.get(name, {})
        nine.strikes.usable.side_effect = lambda number, sound, condition: {"Interact_cfgs": [(number, condition)]}
        nine.missions.script.return_value = {"key": {"Type": "Npc", "PrefabID": "n1", "Edit": {"editName": "he"}}}
        self.game.furnish(False, True)

    def test_his_buttons(self):
        self.assertEqual(self.game.trader, HIM)
        self.assertEqual(self.session.create_person.call_args.kwargs["Interact_cfgs"], [(nine.UPGRADE, None), (74, (9, "1")), (75, (9, "2"))])

    def pools(self, **more):
        """Kind 5 has a gift that he has and two others, kind 6 only one that he has."""
        nine.combat.table("DungeonCrawlPerkData").update({"5": {root: {"weight": 1} for root in "acd"}, "6": {"b": {"weight": 1}}})
        self.game.circle = None
        nine.missions.ids.return_value = {}
        nine.missions.script.return_value["ring"] = {"Type": "InteractEntity", "PrefabID": "", "Edit": {"editName": nine.CIRCLE}}
        self.session.create_in_space.return_value = b"ring"
        self.game.furnish(False, True)

    def test_upgrade(self):
        """One gift a step better, one refresh, and he stays in the hall."""
        self.game.perks = {root: root + "1" for root in "abcd"}
        self.game.use(HIM, nine.UPGRADE)
        first = dict(self.game.choice)
        self.assertEqual((len(first), self.game.rolls), (2, 1))
        self.assertTrue(all(form == root + "2" for root, form in first.items()))
        self.game.refresh()
        second = dict(self.game.choice)
        self.assertTrue(first.keys().isdisjoint(second))
        self.game.refresh()
        self.assertEqual(self.game.choice, second)
        root = next(iter(second))
        self.game.select(root)
        self.assertEqual((self.game.perks[root], self.game.wait, self.game.choice), (root + "2", None, {}))
        self.game.use(HIM, nine.UPGRADE)  # only once here
        self.assertFalse(self.game.choice)
        self.assertEqual(self.game.buttons(), [(74, (9, "1")), (75, (9, "2"))])

    def test_circle(self):
        """The window has only kinds with a new gift, and what he can choose is of that kind."""
        self.pools()
        self.assertEqual(self.game.circle, b"ring")
        self.game.kind(5)  # without the window
        self.assertFalse(self.game.choice)
        self.game.use(b"ring", nine.TOUCH)
        self.session.entity_call.assert_called_with("DungeonCrawl.StartPerkTypeChose", [5], eid=self.session.avatar_id)
        self.game.kind(6)
        self.assertFalse(self.game.choice)
        self.game.kind(5)
        self.assertEqual(self.game.choice, {"c": "c1", "d": "d1"})
        self.game.use(HIM, nine.SWAP)  # not while the window is open
        self.assertEqual(self.game.perks, {"a": "a1", "b": "b2"})
        self.game.select("c")
        self.assertEqual((self.game.perks["c"], self.game.circle, self.game.wait), ("c1", None, None))
        self.game.furnish(False, True)
        self.assertIsNone(self.game.circle)

    def test_no_more_gifts_in_the_next_round(self):
        self.game.again = True
        self.pools()
        self.assertEqual((self.game.circle, self.game.buttons()), (None, [(74, (9, "1")), (75, (9, "2"))]))

    def test_rooms(self):
        """New, new, better; and never one that he has among the new ones."""
        self.game.halt = False
        for level in range(1, 10):
            self.game.level = level
            wanted = {"a": "a2", "b": "b3"} if level % 3 == 0 else {"c": "c1", "d": "d1"}
            self.assertEqual(self.game.offers(), wanted, level)
            self.game.choice = {}
            self.game.choose()
            self.assertEqual(self.game.rolls, 0)  # only the trader has a refresh

    def test_one_for_one(self):
        self.game.use(HIM, nine.SWAP)
        self.assertEqual(len(self.game.perks), 2)
        (new, form), = [(root, form) for root, form in self.game.perks.items() if root in "cd"]
        self.assertEqual(form, new + "1")
        gone, = {"a", "b"} - set(self.game.perks)
        path = [self.session.avatar_id, ["DungeonCrawl_hasPerks", gone], None]
        self.assertIn(tuple(path), [call.args for call in self.session.set_attr.call_args_list])

    def test_two_for_the_best(self):
        self.game.use(HIM, nine.MERGE)
        (root, form), = self.game.perks.items()
        self.assertIn(root, "cd")
        self.assertEqual(form, root + "3")

    def test_once_in_each_hall(self):
        self.game.use(HIM, nine.SWAP)
        after = dict(self.game.perks)
        self.session.set_props.assert_called_once_with(HIM, {"Interact_cfgs": [(nine.UPGRADE, None)]})
        self.game.use(HIM, nine.SWAP)
        self.game.trader = None
        self.game.furnish(False, True)  # RESET STAGE
        self.assertEqual((self.game.perks, self.game.buttons()), (after, [(nine.UPGRADE, None)]))
        self.game.level = 6
        self.game.furnish(False, True)
        self.assertEqual(self.game.trader, HIM)

    def test_he_goes_on_later(self):
        """Who leaves the hall and comes back does not trade there again."""
        kept = {}
        self.game.saved, self.game.go = lambda name: kept, lambda level, halt=False: setattr(self.game, "level", level)
        nine.tower.return_value = {"perkpool": [[1]], "reviveTime": 3}
        self.game.rooms = [(1, 1)] * 9
        self.game.use(HIM, nine.SWAP)
        self.game.keep()
        with patch.object(nine, "draw", Mock(return_value=[])), patch.object(self.game, "today", Mock(return_value=[])):
            self.game.begin(1, True)
        self.game.halt = True
        self.game.furnish(False, True)
        self.assertEqual((self.game.level, self.game.buttons()), (3, [(nine.UPGRADE, None)]))

    def test_a_save_from_before(self):
        """Older saves only have the hall of the last trade: he does not trade there again, but in the next one."""
        kept = {}
        self.game.saved, self.game.go = lambda name: kept, lambda level, halt=False: setattr(self.game, "level", level)
        nine.tower.return_value = {"perkpool": [[1]], "reviveTime": 3}
        self.game.rooms = [(1, 1)] * 9
        self.game.keep()
        for run in [kept, *(value for value in kept.values() if isinstance(value, dict))]:
            if run.pop("used", None) is not None:
                run["traded"] = 3
        with patch.object(nine, "draw", Mock(return_value=[])), patch.object(self.game, "today", Mock(return_value=[])):
            self.game.begin(1, True)
        self.assertEqual((self.game.level, self.game.free(nine.TRADER), self.game.free(str(nine.UPGRADE))), (3, False, True))
        self.game.level = 6
        self.assertTrue(self.game.free(nine.TRADER))

    def test_chaos_again(self):
        """In the next round he trades in the same hall."""
        self.game.go = Mock()
        self.game.use(HIM, nine.SWAP)
        with patch.object(nine, "draw", Mock(return_value=[1] * 9)):
            self.game.once_more()
        self.game.furnish(False, True)
        self.assertEqual(self.game.trader, HIM)

    def test_not_enough(self):
        self.game.perks = {"a": "a1"}
        self.game.use(HIM, nine.MERGE)
        self.assertEqual((self.game.perks, self.game.trader), ({"a": "a1"}, HIM))
        self.game.use(HIM, 137)  # not one of his
        self.assertEqual(self.game.perks, {"a": "a1"})


if __name__ == "__main__":
    unittest.main()
