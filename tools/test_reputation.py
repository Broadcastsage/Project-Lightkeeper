"""The reputation of the destinations (server/reputation.py) without the game: python -I tools/test_reputation.py. Needs your own runtime/tables."""
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import reputation  # noqa: E402
import rewards  # noqa: E402
import triumphs  # noqa: E402

JIANGSHI, RED_SEA = 1002, 1003
ITEM, OTHER, UNKNOWN = 2600001, 2600003, 2600005


@unittest.skipUnless(reputation.places(), "PrestigeData is missing: run tools/gamedata.py again")
class Points(unittest.TestCase):
    def setUp(self):
        self.session = simfight.session()
        self.session.avatar["teamLevel"] = 60
        self.mine = self.session.reputation
        self.seen = self.mine.props()[reputation.DATA]  # what the client has
        self.order, self.session.set_attr = [], self.set_attr
        self.limits("0")

    def limits(self, on):
        change = patch.dict(os.environ, DRGATE_LIMITS=on)
        change.start()
        self.addCleanup(change.stop)
        self.session.avatar["limits"] = on == "1"

    def set_attr(self, eid, path, value, *rest):
        if path[0] == reputation.DATA:
            where = self.seen
            for part in path[1:-1]:
                where = where[part]
            where[path[-1]] = value
            self.order.append(path[2])

    def same(self):
        """The client has what it would get at the next login."""
        self.assertEqual(self.seen, self.mine.props()[reputation.DATA])

    def test_the_beginning(self):
        one = self.seen[JIANGSHI]
        self.assertEqual((one["level"], one["value"], one["levelRewardData"], one["honorBoxSchedule"]), (1, 0, {}, 0))
        self.assertEqual({*self.seen}, {JIANGSHI, RED_SEA})

    def test_a_commission(self):
        """70 points, as guides to the live game say; that is the second level."""
        self.session.rewards.put = Mock()  # he has no bags here
        got = self.session.rewards.give("Destination_DailyTask_JSM1", show=False)
        self.assertEqual(got["Destination_DailyTask_JSM1"][rewards.BAG_OTHER][ITEM], 70)
        self.assertEqual((self.mine.level(JIANGSHI), self.mine.level(RED_SEA)), (2, 1))
        self.assertEqual(self.seen[JIANGSHI]["levelRewardData"], {"1002_2": reputation.READY})
        self.same()

    def test_the_points_come_last(self):
        """With them the client draws an open panel again. Seen in the game: "Rank 4, 7900/250" when they came first."""
        self.mine.learn(ITEM, 235)
        self.assertEqual(self.order, ["level", "levelRewardData", "levelRewardData", "value"])

    def test_the_reward_of_a_level_comes_once(self):
        self.mine.learn(ITEM, 235)  # level 3
        self.session.rewards.give = Mock()
        for level in 2, 2, 1, 4, 0, -1, "3", None:
            self.mine.claim(JIANGSHI, level)
        self.mine.claim(9999, 2)
        self.session.rewards.give.assert_called_once_with("Reputation_JSZ_lv02")
        self.assertEqual(self.seen[JIANGSHI]["levelRewardData"], {"1002_2": reputation.CLAIMED, "1002_3": reputation.READY})
        self.same()

    def test_a_reward_that_fails_can_be_claimed_again(self):
        self.mine.learn(ITEM, 70)
        self.session.rewards.give = Mock(side_effect=RuntimeError)
        with self.assertRaises(RuntimeError):
            self.mine.claim(JIANGSHI, 2)
        self.assertEqual(self.seen[JIANGSHI]["levelRewardData"], {"1002_2": reputation.READY})
        self.same()

    def test_boxes_after_the_last_level(self):
        most = max(points for points, _ in reputation.levels(JIANGSHI).values())
        self.mine.learn(ITEM, most - 10)
        self.assertEqual(self.mine.level(JIANGSHI), 19)
        self.mine.learn(ITEM, 10 + 1100)
        self.assertEqual((self.mine.level(JIANGSHI), self.seen[JIANGSHI]["value"], self.seen[JIANGSHI]["honorBoxSchedule"]), (20, most, 1100))
        self.assertEqual(len(self.seen[JIANGSHI]["levelRewardData"]), 19)
        self.session.rewards.give = Mock()
        self.mine.claim_boxes(JIANGSHI)
        self.mine.claim_boxes(JIANGSHI)
        self.session.rewards.give.assert_called_once_with("Destination_Max_Box", "Destination_Max_Box")
        self.assertEqual(self.seen[JIANGSHI]["honorBoxSchedule"], 100)
        self.same()

    def test_the_limit_of_a_day(self):
        """800, only with the limits of the live game. Each destination has its own."""
        self.assertEqual(self.mine.learn(ITEM, 1000), 1000)
        self.limits("1")
        self.assertEqual(self.mine.learn(ITEM, 100), 0)
        self.assertEqual([self.mine.learn(OTHER, number) for number in (700, 200, 10)], [700, 100, 0])
        self.mine.state(RED_SEA)["day"] -= 1
        self.assertEqual(self.mine.learn(OTHER, 200), 200)
        self.same()

    def test_nobody_has_levels_there(self):
        self.assertEqual(self.mine.learn(UNKNOWN, 70), 0)
        self.assertEqual({*self.mine.props()[reputation.DATA]}, {JIANGSHI, RED_SEA})

    def test_who_waits_for_it(self):
        """Triumphs, the Handbook and what opens at a level."""
        target = next(n for n in triumphs.triumphs() if triumphs.handbook.wanted(n).get("condition") == {"destId": JIANGSHI}
                      and triumphs.handbook.wanted(n)["targetValue"] == 3)
        opens = lambda level: simfight_met(self.session, {"prestigeInfo": [JIANGSHI, level], "orLogic": False})
        self.assertEqual((self.session.triumphs.count(target), opens(3)), (1, False))
        self.mine.learn(ITEM, 235)
        self.assertEqual((self.session.triumphs.count(target), opens(3), opens(4)), (3, True, False))


def simfight_met(session, condition):
    import conditions
    return conditions.met(session, condition)


if __name__ == "__main__":
    unittest.main()
