"""The three event templates in the loot recording. Run python -I tools/test_gameevents.py after Prepare."""
import json
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import gameevents
import gate
import season
from gameevents import STAGES, RAPID, PROGRESS


@unittest.skipUnless(all(gameevents.targets(n) for n in gameevents.FIELDS), "Run Prepare for event targets")
class Claims(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(gate, "SEASON", 7))
        self.clock = season.moment("[GT]2026-12-28 14:00:00")
        self.enterContext(patch.object(gameevents.time, "time", side_effect=lambda: self.clock))
        self.enterContext(patch.object(gameevents.rewards.time, "time", side_effect=lambda: self.clock))
        self.s = s = simfight.session()
        s.avatar["teamLevel"] = 54
        s.entity_call, s.set_attr, s.log, s.list_append = Mock(), Mock(), Mock(), Mock()
        s.conditions.unlocked = Mock(return_value=True)
        s.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
        s.rewards.give = Mock(wraps=s.rewards.give)
        s.season.props()
        self.notify = lambda event: s.cs_GameEvent__NotifyGameEvent(None, event)
        self.claim = lambda event, target: s.cs_GameEvent__ReceiveTargetReward(None, event, target)

    def test_capture(self):
        s = self.s
        self.notify(STAGES)
        self.notify(PROGRESS)
        self.claim(PROGRESS, 35451)
        self.notify(RAPID)
        self.claim(RAPID, 33711)
        self.assertEqual(s.avatar["teamExp"], 2000)
        self.assertEqual(s.avatar["items"]["2700048"], 2)
        self.claim(STAGES, 30728)
        self.assertEqual(s.rewards.give.call_count, 2)
        s.set_attr.reset_mock()
        s.avatar["teamLevel"] = 57
        s.season.check()
        fields = [(path[-2], value) for call in s.set_attr.call_args_list for path, value in [call.args[1:3]]
                  if path[-1] == 30728]
        self.assertEqual(fields, [("listenTargets", 57), ("listenTargets", None), ("targetRewards", 1)])
        self.claim(STAGES, 30728)
        self.assertEqual(s.avatar["items"]["5200128"], 7)
        self.assertEqual(s.rewards.give.call_count, 3)
        s.avatar = json.loads(json.dumps(s.avatar))
        s.season = season.Season(s)
        props = s.season.props()
        for event, target in ((PROGRESS, 35451), (RAPID, 33711), (STAGES, 30728)):
            self.assertEqual(props[gameevents.FIELDS[event]][event]["targetRewards"][target], 0)
            self.claim(event, target)
        self.assertEqual(s.rewards.give.call_count, 3)
        self.clock += 86400
        self.claim(STAGES, 30728)
        self.claim(RAPID, 33711)
        self.claim(PROGRESS, 35451)
        self.assertEqual(s.rewards.give.call_count, 5)

    def test_wrong_event_and_closed(self):
        self.claim(RAPID, 33711)
        self.s.conditions.unlocked.return_value = False
        self.notify(RAPID)
        self.claim(RAPID, 33711)
        self.notify(STAGES)
        for event, target in ((STAGES, 33711), (True, 30705), (STAGES, "30705"), (0, 0), (STAGES, 1)):
            self.claim(event, target)
        self.notify(PROGRESS)
        self.clock += 40 * 86400
        self.claim(PROGRESS, 35451)
        self.assertNotIn(PROGRESS, self.s.season.events.sent)
        self.s.rewards.give.assert_not_called()

    def test_max_level(self):
        self.s.avatar["teamLevel"] = 80
        self.notify(RAPID)
        self.claim(RAPID, 33711)
        self.s.rewards.give.assert_not_called()
        self.claim(RAPID, 33723)
        self.s.rewards.give.assert_called_once()


if __name__ == "__main__":
    unittest.main()
