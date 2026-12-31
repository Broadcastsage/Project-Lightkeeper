"""The passes of earlier acts (server/battlepass.py). python -I tools/test_battlepass.py. Needs your own runtime/tables, see simfight.py."""
import json
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import battlepass  # noqa: E402
import combat  # noqa: E402
import gate  # noqa: E402

NOW, OLD = 13, 5


@unittest.skipUnless(combat.table("BattlePassRewardData"), "needs runtime/tables")
class Passes(unittest.TestCase):
    def setUp(self):
        self.act = self.enterContext(patch.object(battlepass, "number", return_value=NOW))
        self.enterContext(patch.object(gate.DB, "save", lambda *args: None))
        self.s = s = simfight.session()
        s.set_attr = s.entity_call = s.list_append = s.list_pop = s.set_props = Mock()
        s.season.check = s.rewards.give = Mock()
        self.bp = s.battlepass

    def given(self):
        found = [name for call in self.s.rewards.give.call_args_list for name in call.args]
        self.s.rewards.give.reset_mock()
        return found

    def test_each_pass_keeps_what_it_has(self):
        bp = self.bp
        bp.gain(320)
        bp.state().update(adv=battlepass.ADV, poster=True)
        self.assertTrue(bp.choose(OLD))
        self.assertEqual((bp.level(), bp.state()["adv"], bp.state()["poster"], bp.state()["free"]), (0, battlepass.NORMAL, False, []))
        self.assertEqual(bp.props()["Seasonpass_seasonID"], OLD)
        bp.gain(200)
        self.s.avatar = json.loads(json.dumps(self.s.avatar))  # as it is saved
        self.assertTrue(bp.choose(NOW))
        self.assertEqual((bp.level(), bp.state()["adv"], bp.state()["poster"], bp.state()["free"]), (3, battlepass.ADV, True, [1, 2, 3]))
        self.assertTrue(bp.choose(OLD))
        self.assertEqual((bp.level(), bp.state()["free"], bp.reached()), (2, [1, 2], 3))

    def test_rewards_are_those_of_the_open_pass_and_only_once(self):
        bp = self.bp
        bp.gain(200)
        bp.choose(OLD)
        bp.gain(100)
        bp.claim_levels()
        self.assertEqual(self.given(), [battlepass.levels(OLD)["1"]["FreeReward"]])
        bp.choose(NOW)
        bp.claim_levels()
        self.assertEqual(self.given(), [battlepass.levels(NOW)[level]["FreeReward"] for level in "12"])
        for one in OLD, NOW:
            bp.choose(one)
            bp.claim_levels()
        self.assertEqual(self.given(), [])

    def test_the_quests_are_the_same_for_all(self):
        """Their XP counts once, for the pass that is open when it is claimed."""
        bp = self.bp
        quest, row = next((quest, row) for quest, row in battlepass.quests().items() if row["type"] == battlepass.WEEKLY)
        bp.state()["ready"][str(quest)] = 1
        bp.choose(OLD)
        bp.claim(battlepass.WEEKLY)
        self.assertEqual(self.given(), [row["rewardID"]])
        bp.choose(NOW)
        bp.claim(battlepass.WEEKLY)
        self.assertEqual(self.given(), [])

    def test_another_act_begins(self):
        """Who plays the pass of the weeks goes on with the new one, and the last one is kept. Who has an older one open stays in it."""
        for open_, then in ((NOW, NOW + 1), (OLD, OLD)):
            with self.subTest(open_):
                self.act.return_value = NOW
                self.s.avatar.pop("pass", None), self.s.avatar.pop("passes", None)
                self.bp.gain(300)
                self.bp.choose(open_)
                self.bp.state()["counts"]["1"] = 5
                self.act.return_value = NOW + 1
                self.assertEqual((self.bp.state()["id"], self.bp.state()["counts"], self.bp.reached()), (then, {}, 0))
                self.assertTrue(self.bp.choose(NOW))
                self.assertEqual((self.bp.level(), self.bp.state()["free"]), (3, [1, 2, 3]))

    def test_a_save_from_before(self):
        self.s.avatar["pass"] = dict(id=NOW, exp=450, gained=100, week=self.bp.state()["week"], poster=True, counts={"7": 1}, ready={}, rounds={}, free=[4], full=0)
        self.assertEqual((self.bp.level(), self.bp.state()["free"], self.bp.state()["counts"], self.bp.reached()), (4, [4], {"7": 1}, 4))

    def test_what_there_is_to_choose(self):
        self.assertEqual(battlepass.passes(), [*range(1, NOW + 1)])
        for one in NOW, NOW + 1, 0, "5", None:
            self.assertFalse(self.bp.choose(one))

    def test_the_buttons(self):
        for way, then in ((-1, NOW - 1), (1, NOW), (1, 1), (1, 2), (0, NOW), (5, NOW), (None, NOW)):
            self.s.cs_Recharge__CheckRechargeValid(None, battlepass.OURS, json.dumps({"turn": way}), 0)
            self.assertEqual(self.bp.state()["id"], then)

    def test_what_the_client_gets(self):
        """The buttons know which pass is the current one."""
        with patch.object(battlepass.hotfix, "opnames", return_value={"made": "up"}), patch.object(battlepass.clientcode, "body") as body:
            battlepass.buttons()
        found = []

        def look(tree):
            for value in tree.values() if isinstance(tree, dict) else tree if isinstance(tree, list) else ():
                look(value)
                found.append(value)
        look(body.call_args.args[0]["module"])
        self.assertIn(NOW, found)
        self.assertNotIn("@", found)


if __name__ == "__main__":
    unittest.main()
