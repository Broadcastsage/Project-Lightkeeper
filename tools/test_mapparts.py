"""Checks server/mapparts.py: parts of a map that the steps of a quest show or hide. Offline, with made-up steps."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import gate  # noqa: E402,F401
import mapparts  # noqa: E402

HERE, HIDE, SHOW = 1002, 1, 2


def step(idx, name=None, state=HIDE, place=HERE, component=True):
    more = {"ex_sceneLevel_levelName": name, "ex_sceneLevel_showType": state, "ex_sceneLevel_spaceno": place} if name else {}
    return {"Param": {"idx": idx, "TaskComponentList": [mapparts.COMPONENT] if name and component else [], **more}}


NODES = {"a": step(1), "b": step(2, "wall"), "c": step(3, "house", SHOW), "d": step(4, "wall", SHOW), "e": step(5, "far", HIDE, 1003),
         "f": step(6, "left over", component=False), "end": {}}


class PartTests(unittest.TestCase):
    def setUp(self):
        self.said, self.made = [], []
        self.session = SimpleNamespace(position=(0, 0, 0), log=lambda *args: None, create_in_space=lambda *args: self.made.append(args) or b"data",
                                       set_attr=lambda eid, path, value, *args: self.said.append((path[1], value["state"])))
        self.parts = mapparts.Parts(self.session)

    def look(self, done, idx, quest=7, there=lambda place: place == HERE):
        self.said.clear()
        self.parts.look(quest, NODES, done, idx, there)
        return self.said

    def test_step_by_step(self):
        self.assertEqual(self.look([], 1), [])
        self.assertEqual(self.made, [])  # nothing to say, no entity
        self.assertEqual(self.look([1], 2), [("wall", HIDE)])
        self.assertEqual(self.look([1], 2), [])  # the same step again
        self.assertEqual(self.look([1, 2], 3), [("house", SHOW)])
        self.assertEqual(self.look([1, 2, 3], 4), [("wall", SHOW)])
        self.assertEqual(self.look([1, 2, 3, 4], 5), [])  # that one is somewhere else
        self.assertEqual(self.look([1, 2, 3, 4, 5], 6), [])  # the step has the name, but not the component
        self.assertEqual(len(self.made), 1)

    def test_after_a_login(self):
        """In the middle of the quest: only how it is now."""
        self.assertEqual(sorted(self.look([1, 2], 3)), [("house", SHOW), ("wall", HIDE)])
        self.parts.reset()  # another place, and back
        self.assertEqual(sorted(self.look([1, 2, 3], 4)), [("house", SHOW), ("wall", SHOW)])
        self.assertEqual(len(self.made), 2)
        self.assertEqual(self.look([1, 2], 3, there=lambda place: place == 1003), [])

    def test_given_up(self):
        """What it has hidden comes back; what another quest has hidden does not."""
        self.look([1], 2)
        self.parts.put(8, "other", HIDE)
        self.said.clear()
        self.parts.undo(7)
        self.assertEqual(self.said, [("wall", SHOW)])
        self.said.clear()
        self.parts.undo(7)
        self.assertEqual(self.said, [])
        self.assertEqual(self.look([1], 2), [("wall", HIDE)])  # he takes it again

    def test_the_lift(self):
        """The floor over the lift of 210304 goes for both rides, also if he comes back right there."""
        nodes = {str(idx): step(idx) for idx in (6, 8, 21)} | {"4": step(4, "ElevatorCube", HIDE, 603603), "5": step(5, "ElevatorCube", SHOW, 603603)}
        for done, idx, state in (([4, 5], 6, SHOW), ([4, 5, 6], 8, HIDE), ([4, 5, 6, 8], 21, HIDE), ([], 21, HIDE)):
            self.assertEqual(mapparts.wanted(210304, nodes, done, idx), {(603603, "ElevatorCube"): state}, idx)

    def test_the_levels_of_the_client(self):
        """HIDE and SHOW are the numbers of the client."""
        self.assertEqual((mapparts.courses.HIDE, mapparts.courses.SHOW), (1, 2))


if __name__ == "__main__":
    unittest.main()
