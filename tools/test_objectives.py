"""The objective on the screen in a mission (Prologue.start_node, docs/prologue.md): python -I tools/test_objectives.py. Needs your own runtime/tables."""
import os
import sys
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import prologue  # noqa: E402

FIRST, SECOND = 601301, 601401


class Client:
    """What TaskFlowManager does: it does not start an objective that is still open, and cannot end one that is not."""
    def __init__(self):
        self.open, self.errors = {}, []

    def call(self, method, *args, **kwargs):
        if method == "Task.StartEtsTaskNode":
            node, _, data, *_ = args
            if node in self.open:
                self.errors.append(f"repeat to start {node}")
            else:
                self.open[node] = data["nodeDesc"]
        elif method == "Task.EndEtsTaskNode" and self.open.pop(args[0], None) is None:
            self.errors.append(f"end but not found {args[0]}")


@unittest.skipUnless(prologue.story_of(FIRST) and prologue.story_of(SECOND), "the tables or level scripts are missing: run Prepare")
class Objectives(unittest.TestCase):
    def setUp(self):
        self.session, self.client = simfight.session(), Client()
        self.session.entity_call = self.client.call

    def at(self, dungeon, step, text):
        self.session.begin_mission(dungeon)
        self.session.step = step
        self.session.start_node(prologue.NODE_TARGET_POS, "", text)

    def test_he_leaves_in_the_middle(self):
        self.at(FIRST, 3, "the first one")
        self.at(SECOND, 3, "the second one")
        self.assertEqual((self.client.open, self.client.errors), ({"prologue3": "the second one"}, []))

    def test_back_to_the_open_world(self):
        self.at(FIRST, 3, "the first one")
        self.session.begin_mission(None)
        self.assertEqual((self.client.open, self.client.errors), ({}, []))

    def test_it_is_over(self):
        """leave_mission has taken it away already."""
        self.at(FIRST, 3, "the first one")
        self.session.end_node()
        self.session.begin_mission(None)
        self.assertEqual((self.client.open, self.client.errors), ({}, []))


if __name__ == "__main__":
    unittest.main()
