"""Run with python -I tools/test_quest_read.py. No client, game tables or save files needed."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
import gate
import quests


class ReadQuest(unittest.TestCase):
    def setUp(self):
        self.session = quests.Handlers()
        self.session.avatar_id = b"player"
        self.session.avatar = {"quests": {"20503": {"node": "a", "done": []}}}
        self.session.quests = quests.Quests(self.session)
        self.session.quests.custom = lambda quest: {}
        self.events = []
        self.session.set_attr = lambda eid, path, value: self.events.append((path, value))
        self.session.entity_call = lambda *args, eid: self.events.append(args)
        self.send = self.session.cs_Task__SetTaskClientBB
        self.db = Mock()
        db = patch.object(gate, "DB", self.db)
        db.start()
        self.addCleanup(db.stop)

    def test_start_flags(self):
        q = self.session.quests
        self.session.log = Mock()
        q.node = Mock(return_value={"Type": "TaskTalk", "Param": {}})
        q.loading = q.runs = q.there = Mock(return_value=False)
        q.clear = q.show_top = Mock()
        q.wayside = Mock()
        q.custom = lambda quest, recover=False: {}
        q.fresh.add(20503)
        q.start(20503)
        q.active()["20503"]["node"] = "b"
        q.start(20503)
        q.start(20503, recover=True)
        calls = [event for event in self.events if isinstance(event[0], str)]
        self.assertEqual(calls[0], ("Task.AcceptTask", 20503))
        self.assertEqual([(call[0], call[2], *call[-2:]) for call in calls[1:]], [
            ("Task.StartTaskNodeFromServer", "a", False, True),
            ("Task.StartTaskNodeFromServer", "b", False, False),
            ("Task.StartTaskNodeFromServer", "b", True, False)])

    def test_end_result(self):
        q = self.session.quests
        q.node = Mock(return_value={"Param": {}})
        q.clear = q.leave_node = q.pass_over = q.show_people = Mock()
        q.switch_character = q.start = q.look = Mock()
        for failed, result in [(False, 1), (True, 0)]:
            q.go_on(20503, failed=failed)
            self.assertEqual(self.events.pop(), ("Task.EndTaskNodeFromServer", 20503, "a", result))

    def test_read_once(self):
        self.assertTrue(self.session.quests.record(20503)["firstShow"])
        for _ in range(2):
            self.send(None, 20503, "firstShow", 1)
        self.assertEqual(self.events, [
            (["Task_taskData", 20503, "firstShow"], 0),
            ("Task.OnMarkTaskRead", 20503, 0),
            (["Task_taskData", 20503, "clientBB", "firstShow"], 1)])
        self.db.save.assert_called_once()
        self.session.avatar = json.loads(json.dumps(self.session.avatar))
        self.session.quests.active()["20503"]["node"] = "b"
        record = self.session.quests.record(20503)
        self.assertFalse(record["firstShow"])
        self.assertEqual(record["clientBB"], {"firstShow": 1})

    def test_animation_alone(self):
        self.send(None, 20503, "firstAnim", 1)
        self.assertTrue(self.session.quests.record(20503)["firstShow"])
        self.assertEqual(self.events, [(["Task_taskData", 20503, "clientBB", "firstAnim"], 1)])

    def test_unrelated_requests(self):
        for args in [(20503, "other", 1), (20503, "firstShow", 0), (20502, "firstShow", 1)]:
            self.send(None, *args)
        self.assertEqual(self.events, [])
        self.db.save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
