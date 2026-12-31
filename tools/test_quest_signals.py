"""Portal and footprints from the installed quests. Run python -I tools/test_quest_signals.py."""
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import quests
import steps


class Signals(unittest.TestCase):
    def step(self, quest, idx):
        nodes = quests.script(quest).get("NodeData", {})
        if not nodes:
            self.skipTest("Prepare the quest scripts")
        key, node = next((key, n) for key, n in nodes.items() if n["Param"].get("idx") == idx)
        s = simfight.session()
        s.create_in_space, s.remove_entity = Mock(return_value=b"portal"), Mock()
        s.quests.finish = Mock()
        work = s.quests.work[quest] = steps.work(quest, node)(s.quests, quest, key, node)
        work.later = Mock()
        work.begin()
        return work

    def test_portal(self):
        step = self.step(10211, 302)
        s = step.session
        step.later.assert_not_called()
        kind, props, place = s.create_in_space.call_args.args
        self.assertEqual(kind, "InteractEntity")
        self.assertEqual(place, steps.spot(step.param))
        self.assertEqual(props["belongEtsName"], "PQ-D9-01-bb3")
        s.quests.use(b"other", steps.INTERACT)
        s.quests.finish.assert_not_called()
        for _ in range(2):
            s.quests.use(b"portal", steps.INTERACT)
        s.quests.finish.assert_called_once_with(10211, step.node_id)
        s.quests.clear(10211)
        s.remove_entity.assert_called_once_with(b"portal")

    def test_footsteps(self):
        for idx in (27, 62, 64):
            with self.subTest(idx=idx):
                step = self.step(20108, idx)
                self.assertTrue(step.mark)
                x, y, z = steps.spot(step.param)
                step.session.position = [x + 12, y, z]
                step.wait()
                step.quests.finish.assert_not_called()
                step.session.position = [x, y, z]
                step.wait()
                step.quests.finish.assert_called_once_with(20108, step.node_id)

    def test_icefield(self):
        step = self.step(20804, 12)
        kind, props, pos = step.session.create_in_space.call_args.args
        self.assertEqual(kind, "SceneModelEffect")
        self.assertEqual(props["belongEtsName"], "Ikora_Dialog02_JSC")
        self.assertTrue(props["sceneEffectIDStr"])
        x, y, z = step.mark
        step.session.position = [x + 8, y, z]
        step.wait()
        step.quests.finish.assert_not_called()
        step.session.position = pos
        step.wait()
        step.quests.finish.assert_called_once_with(20804, step.node_id)
        step.quests.clear(20804)
        step.session.remove_entity.assert_called_once_with(b"portal")

    def test_rumours(self):
        for i in range(3):
            step = self.step(20411, 104)
            self.assertEqual(len(quests.people_in(step.param)), 2)
            step.session.position = steps.spot(step.param)
            step.wait()
            step.quests.finish.assert_not_called()
            step.session.position = step.marks[i]
            step.wait()
            step.quests.finish.assert_called_once_with(20411, step.node_id)

    def test_missing_markers(self):
        with patch.object(steps, "things", return_value={}), patch.object(steps, "level", return_value={}):
            for quest, idx in ((10211, 302), (20108, 27), (20804, 12), (20411, 104)):
                step = self.step(quest, idx)
                step.later.assert_called_once_with(steps.PAUSE, step.wait)


if __name__ == "__main__":
    unittest.main()
