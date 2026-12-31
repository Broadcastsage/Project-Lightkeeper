"""Sound the Alarm in Morgran's Prey. Run python -I tools/test_prey_alarm.py."""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import prey
import shields


class Alarm(unittest.TestCase):
    def setUp(self):
        self.session = s = simfight.session()
        s.monsters = {b"down": 0, b"near": 60, b"far": 80, b"late": 80}
        s.full = dict.fromkeys(s.monsters, 100)
        s.places = {b"down": (0, 0, 0), b"near": (10, 0, 0), b"far": (11, 0, 0), b"late": (1, 0, 0)}
        s.enemies.find = Mock(return_value=True)
        s.set_props = Mock()
        s.prey.running, s.prey.chosen = True, [prey.ALARM]

    def test_alert(self):
        s = self.session
        with patch.object(prey.time, "monotonic", return_value=10.0):
            s.prey.ends(SimpleNamespace(eid=b"down", prefab_id="Normal"))
            s.monsters[b"late"] = 0
            s.prey.tick(10.9)
            self.assertFalse(s.shields.on)
            s.prey.tick(11.0)
        self.assertEqual(list(s.shields.on), [b"near"])
        self.assertEqual(s.monsters[b"near"], 60)
        s.shields.alarm(b"near")
        self.assertEqual(s.shields.on[b"near"].now, 25)
        self.assertEqual(s.shields.wear(b"near", 10), 0)
        s.shields.tick(1000)
        self.assertEqual(s.shields.on[b"near"].now, 15)
        left, shown = s.shields.catch(b"near", 20, "weapon", {})
        self.assertEqual((left, shown[shields.KEY_CAUGHT]), (5, 15))
        self.assertNotIn(b"near", s.shields.on)
        self.assertEqual(s.shields.wear(b"near", 30), 30)

    def test_original_shield(self):
        s = self.session
        shield = s.shields.on[b"near"] = shields.Shield(1, 30)
        shield.now = 2
        s.shields.alarm(b"near")
        self.assertEqual((shield.element, shield.now), (1, 27))
        s.shields.alarm(b"near")
        self.assertEqual(shield.now, 30)
        s.shields.shinkas[b"far"] = object()
        s.shields.alarm(b"far")
        self.assertNotIn(b"far", s.shields.on)


if __name__ == "__main__":
    unittest.main()
