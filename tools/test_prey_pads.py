"""Morgran's Prey flights against the local level scripts. Run python -I tools/test_prey_pads.py."""
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import missions
import prey


class Flights(unittest.TestCase):
    def setUp(self):
        self.host = s = simfight.session()
        s.dungeon = 310101
        if not missions.script(s.dungeon):
            self.skipTest("Prepare Prey first")
        s.create_in_space = Mock(return_value=b"pad")
        s.remove_entity = Mock()
        s.teleport = Mock()
        self.game = s.prey

    def test_every_pair(self):
        s = self.host
        for before in prey.AREAS:
            for area in prey.AREAS:
                if before == area:
                    continue
                with self.subTest(before=before, area=area):
                    self.game.area = before
                    spot = prey.way_in(s.dungeon, area, before)
                    flight = self.game.travel(area, spot)
                    self.assertEqual(next(flight), 9)
                    kind, props, _ = s.create_in_space.call_args.args
                    self.assertEqual(kind, "ParabolaLauncherPad")
                    self.assertEqual(tuple(props["startPos"]), s.teleport.call_args.args[0])
                    s.position = props["endPos"]
                    s.teleport.reset_mock()
                    self.assertEqual(list(flight), [])
                    s.teleport.assert_not_called()
                    s.remove_entity.assert_called_with(b"pad")

    def test_missed_pad_or_retry(self):
        s = self.host
        self.game.area = "lake"
        spot = prey.way_in(s.dungeon, "corridor", "lake")
        self.assertEqual(list(self.game.travel("corridor", spot)), [9])
        s.teleport.assert_called_with(*spot)
        s.teleport.reset_mock()
        self.assertEqual(list(self.game.travel("corridor", spot)), [])
        s.teleport.assert_called_once_with(*spot)


if __name__ == "__main__":
    unittest.main()
