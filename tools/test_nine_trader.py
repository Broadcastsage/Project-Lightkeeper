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
        self.assertEqual(self.session.create_person.call_args.kwargs["Interact_cfgs"], [(74, (9, "1")), (75, (9, "2"))])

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
        self.session.set_props.assert_called_once_with(HIM, {"Interact_cfgs": []})
        self.game.use(HIM, nine.SWAP)
        self.game.trader = None
        self.game.furnish(False, True)  # RESET STAGE
        self.assertEqual((self.game.perks, self.game.trader), (after, None))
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
        self.assertEqual((self.game.level, self.game.trader), (3, None))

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
