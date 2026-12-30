"""Checks server/sequences.py: lenses of a quest step that have to be shot in the right order. Offline, with a made-up level script."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import gate  # noqa: E402, F401  (it has to come first)
import sequences  # noqa: E402
import steps  # noqa: E402


def thing(kind, name, x):
    return {"Type": kind, "Edit": {"editName": name}, "Property": {"position": [x, 0.0, 0.0], "sceneEffectIDStr": "e1"}}


THINGS = {"one": thing("Destructible", "VEX透镜2-1", 10.0), "two": thing("Destructible", "VEX透镜2-2", 20.0), "three": thing("Destructible", "VEX透镜2-3", 30.0),
          "other": thing("Destructible", "VEX透镜1-1", 40.0),
          "c": thing("SceneEffect", "解谜提示特效2-3", 20.1), "a": thing("SceneEffect", "解谜提示特效2-1", 30.1), "b": thing("SceneEffect", "解谜提示特效2-2", 10.1),
          "d": thing("SceneEffect", "解谜提示特效1-1", 40.0)}


class SequenceTests(unittest.TestCase):
    def begin(self, things):
        real, steps.level = steps.level, lambda name: things
        self.addCleanup(setattr, steps, "level", real)
        self.there, self.over, self.timers, self.count = {}, [], [], 0
        session = SimpleNamespace(create_in_space=self.create, guids=self.there, set_props=lambda eid, props: None, monsters={}, log=lambda text: None,
                                  remove_entity=lambda eid: self.there.pop(eid, None))
        mine = SimpleNamespace(session=session, made={}, work={}, update=lambda quest: None, finish=lambda quest, node: self.over.append(node))
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": 25}}
        self.assertIs(steps.work(20820, node), sequences.Order)
        step = sequences.Order(mine, 20820, "node", node)
        step.later = lambda seconds, what: self.timers.append((seconds, what))
        step.begin()
        return step

    def create(self, kind, props, place):
        self.count += 1
        self.there[self.count] = kind, props["entityKey"]
        return self.count

    def lens(self, key):
        return max(eid for eid, one in self.there.items() if one == ("Destructible", key))

    def hint(self):
        return [key for kind, key in self.there.values() if kind == "SceneEffect"]

    def test_the_hints_say_the_order(self):
        step = self.begin(THINGS)
        self.assertEqual(step.right, ["three", "one", "two"])
        self.assertEqual(sorted(step.targets.values()), ["one", "three", "two"])

    def test_the_right_order(self):
        step = self.begin(THINGS)
        for key in "three", "one":
            self.assertTrue(step.hit(self.lens(key)))
            self.assertFalse(step.enough())
        self.assertTrue(step.hit(self.lens("two")))
        self.assertTrue(step.enough())
        step.look()
        self.timers[-1][1]()
        self.assertEqual(self.over, ["node"])

    def test_a_wrong_one_brings_all_back(self):
        step = self.begin(THINGS)
        step.hit(self.lens("three"))
        self.assertTrue(step.hit(self.lens("two")))
        self.assertEqual(sorted(step.targets.values()), ["one", "three", "two"])
        self.assertEqual(len([one for one in self.there.values() if one[0] == "Destructible"]), 3)  # none is there twice
        self.assertFalse(step.hit(12345))

    def test_one_hint_after_the_other(self):
        step = self.begin(THINGS)
        seen, wait = [], next(what for seconds, what in self.timers if seconds == sequences.FIRST)
        for _ in range(5):
            self.timers.clear()
            wait()
            seen.append(self.hint())
            wait = self.timers[-1][1]
        self.assertEqual(seen, [["a"], ["b"], ["c"], [], ["a"]])
        step.hit(self.lens("three"))
        step.show(0)
        self.assertEqual(self.hint(), ["b"])  # the first one is done

    def test_without_the_level_script(self):
        self.begin({})
        self.begin({key: one for key, one in THINGS.items() if key != "c"})
        self.assertEqual((self.there, len(self.timers)), ({}, 1))  # it goes on by itself


if __name__ == "__main__":
    unittest.main()
