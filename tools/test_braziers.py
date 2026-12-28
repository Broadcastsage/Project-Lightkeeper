"""Checks server/braziers.py: the two braziers of the Gate of Thirst. Offline, with a made-up level script."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import gate  # noqa: E402,F401
import braziers  # noqa: E402
import quests  # noqa: E402,F401
import steps  # noqa: E402

QUEST, IDX = braziers.STEP


def thing(name, kind="SceneModelEffect", **own):
    return {"Type": kind, "Edit": {"editName": name}, "Property": {"position": [0.0, 0.0, 0.0], **own}}


class BrazierTests(unittest.TestCase):
    def test_both_have_to_burn(self):
        names = [braziers.GATE, braziers.FADES, *(braziers.FLAME.format(n) for n in (1, 2)), *(f"{braziers.ALONG}{n}" for n in range(1, 5))]
        level = {name: thing(name, sceneEffectIDStr="effect", isDoor=True) for name in names}
        level.update({f"{braziers.BRAZIER}{n}": thing(f"{braziers.BRAZIER}{n}", "Destructible") for n in (1, 2)})
        real, waits = (steps.level, braziers.time), {}
        self.addCleanup(lambda: (setattr(steps, "level", real[0]), setattr(braziers, "time", real[1])))
        steps.level = lambda name: level if name == braziers.SCRIPT else {}
        braziers.time = SimpleNamespace(time=lambda: 0.0)
        there, gone, over = {}, [], []

        def create(kind, props, place):
            eid = b"%d" % (len(there) + len(gone))
            there[eid] = props["entityKey"]
            return eid
        session = SimpleNamespace(create_in_space=create, remove_entity=lambda eid: gone.append(there.pop(eid)), monsters={}, position=(0.0, 0.0, 0.0),
                                  set_props=lambda *args: None, log=lambda *args: None, spaceno=1)
        quests_ = SimpleNamespace(session=session, work={}, made={}, finish=lambda quest, node: over.append(node))
        node = {"Type": "TaskWaitEtsSignal", "Param": {"idx": IDX}}
        step = quests_.work[QUEST] = steps.work(QUEST, node)(quests_, QUEST, "node", node)
        step.later = lambda seconds, what: waits.update({seconds: what})
        step.begin()
        self.assertEqual(set(there.values()), {braziers.GATE, f"{braziers.BRAZIER}1", f"{braziers.BRAZIER}2"})
        first, second = step.targets
        self.assertTrue(step.hit(first))
        self.assertIn(braziers.FLAME.format(1), there.values())
        self.assertFalse(step.hit(first) or step.enough() or gone)
        step.hit(second)
        self.assertEqual((gone, set(names) - set(there.values())), ([braziers.GATE], {braziers.GATE}))
        self.assertFalse(step.enough())  # it is still dissolving
        waits[braziers.DISSOLVES]()
        self.assertTrue(step.enough())
        self.assertNotIn(braziers.FLAME.format(1), [there.get(eid) for eid in quests_.made[QUEST]])  # the flames stay

    def test_without_the_level_script(self):
        real = steps.level
        self.addCleanup(lambda: setattr(steps, "level", real))
        steps.level = lambda name: {}
        session = SimpleNamespace(log=lambda *args: None, spaceno=1, monsters={})
        node, waits = {"Type": "TaskWaitEtsSignal", "Param": {"idx": IDX}}, []
        step = steps.work(QUEST, node)(SimpleNamespace(session=session, work={}, made={}), QUEST, "node", node)
        step.later = lambda seconds, what: waits.append(what)
        step.begin()
        self.assertEqual(waits, [step.wait])


if __name__ == "__main__":
    unittest.main()
