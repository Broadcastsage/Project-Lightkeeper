"""The gate in Haven to the Realm of the IX, without the game: python -I tools/test_nine_gate.py. Needs your own runtime/tables and runtime/levels."""
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402, F401
import combat  # noqa: E402
import haven  # noqa: E402
import strikes  # noqa: E402

try:
    READY = haven.GATE[1] in strikes.level(haven.GATE[0]).things and "5002" in combat.table("SpaceData")
except OSError:
    READY = False


@unittest.skipUnless(READY, "SpaceData or the level script of Haven is missing: run Prepare again")
class Gate(unittest.TestCase):
    def setUp(self):
        self.on = {}
        self.session = Mock(spaceno=haven.HAVEN, space_id="space", settled=True, position=(0.0, 0.0, 0.0), avatar={}, avatar_id=b"player")
        self.session.quests.switches = lambda: self.on
        self.haven = haven.Haven(self.session)
        self.haven.play = Mock()
        self.haven.arrive()

    def walk(self, off=0.0):
        x, y, z = self.haven.gate or self.place
        self.place = x, y, z
        self.session.position = x + off, y, z
        self.haven.tick()
        return self.session.enter_space.call_count

    def test_into_the_gate(self):
        self.haven.tick()
        self.assertEqual(self.walk(5.0), 0)
        self.assertEqual(self.walk(1.0), 1)
        self.assertEqual(self.session.enter_space.call_args[0], (5002, (0.0, -4.2, 52.4), 3.141592653589793))
        self.assertEqual(self.walk(), 1)  # he is on his way

    def test_before_the_story(self):
        self.on["PQ_Gate_Off"] = 1
        self.assertEqual(self.walk(), 0)
        del self.on["PQ_Gate_Off"]
        self.assertEqual(self.walk(), 1)

    def test_not_while_loading(self):
        self.session.settled = False
        self.assertEqual(self.walk(), 0)

    def test_elsewhere(self):
        self.session.spaceno = 100202
        self.haven.arrive()
        self.haven.tick()
        self.assertIsNone(self.haven.gate)


if __name__ == "__main__":
    unittest.main()
