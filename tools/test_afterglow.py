"""Run with python -I tools/test_afterglow.py. Star of Afterglow: points of a day, the day after, and its reward. Synthetic things only."""
import collections
import contextlib
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
import gate  # noqa: E402
import afterglow  # noqa: E402
import rewards  # noqa: E402

SCHEDULE = {"7": {"class": "ItemConsumeRank", "startTime": "[ST]2026-12-24 04:00:00", "endTime": "[ST]2027-01-07 22:00:00"},
            "8": {"class": "Other", "startTime": "[ST]2020-01-01 04:00:00", "endTime": "[ST]2030-01-01 22:00:00"}}
FIRST = afterglow.begins(SCHEDULE["7"]["startTime"])


class Star(unittest.TestCase):
    def setUp(self):
        db = Mock(whole=contextlib.nullcontext)
        for change in (patch("combat.table", return_value=SCHEDULE), patch.object(gate, "DB", db)):
            change.start()
            self.addCleanup(change.stop)
        day = patch("rewards.today", return_value=FIRST)
        self.today = day.start()
        self.addCleanup(day.stop)
        self.session = Mock(avatar={}, avatar_id=b"me")
        self.session.rewards.give.side_effect = lambda reward, show: {reward: {rewards.BAG_OTHER: collections.Counter({afterglow.POINTS: 300})}}
        self.star = afterglow.Afterglow(self.session)

    def day(self, number):
        self.today.return_value = FIRST + number - 1

    def shown(self):
        return self.star.props()["ItemConsumeRank_icrData"]

    def test_days_as_in_the_recordings(self):
        self.day(4)
        self.assertEqual(self.shown()["currentEpochID"], 4)
        self.day(7)
        self.assertEqual(self.shown()["currentEpochID"], 7)

    def test_closed_before_and_after(self):
        for number in (0, 16):
            self.day(number)
            self.assertEqual((self.star.props(), self.star.earned(1)), ({}, {}))
            self.star.claim()
        self.session.rewards.give.assert_not_called()

    def test_its_event_is_open(self):
        found = {"70": {"schedule": 7}, "71": {"schedule": 8}, "72": {"schedule": 7, "deprecated": True}, "73": {"schedule": 7, "isInternal": 1}}
        with patch("combat.table", side_effect={"ScheduleData": SCHEDULE, "EventActivityData": found}.get):
            self.assertEqual(self.star.props()["GameEvent_gameEventData"], {70: 0})
            self.star.told = None  # it opens while he is there
            self.star.tell(self.star.state())
            self.assertEqual(self.session.set_props.call_args.args[1]["GameEvent_gameEventData"], {70: 0})
            self.day(16)
            self.assertEqual(self.star.props(), {})

    def test_quests_bring_points(self):
        self.star.props()
        self.assertEqual(self.star.earned(2), {"ICRScoreReward": {(afterglow.STARS, None): 100, (afterglow.POINTS, None): 100}})
        told = {call.args[1][1]: call.args[2] for call in self.session.set_attr.call_args_list}
        self.assertEqual((told["epochScore"], told["worldScore"]), (100, 100))

    def test_reward_once_and_not_on_the_same_day(self):
        self.star.earned(1)
        self.star.claim()
        self.session.rewards.give.assert_not_called()
        self.day(2)
        self.assertEqual(self.shown()["lastRewardClaimed"], afterglow.WAITS)
        self.star.claim()
        self.star.claim()
        self.session.rewards.give.assert_called_once_with("ItemRank_Branch_1", show=False)
        shown = self.shown()
        self.assertEqual((shown["worldScore"], shown["epochScore"], shown["lastRewardClaimed"]), (350, 0, afterglow.CLAIMED))
        self.assertEqual([call.args[0] for call in self.session.entity_call.call_args_list],
                         ["ItemConsumeRank.ClaimDailyRewardResult", "Item.OnReceiveItems"])

    def test_day_without_points_keeps_the_reward(self):
        self.star.earned(1)
        self.day(5)
        self.assertEqual((self.shown()["lastEpochID"], self.shown()["lastRewardClaimed"]), (1, afterglow.WAITS))

    def test_the_call_has_its_number(self):
        self.assertEqual(gate.RPC_NAMES[722484611], "ItemConsumeRank.ClaimDailyReward")


if __name__ == "__main__":
    unittest.main()
