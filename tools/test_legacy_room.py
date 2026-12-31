"""Solo Legacy room transitions with the prepared level. Run python -I tools/test_legacy_room.py."""
import math
import os
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import legacy


class SideRoom(unittest.TestCase):
    def setUp(self):
        self.session = s = simfight.session()
        self.run = game = s.legacy
        game.place = legacy.dungeon(1400301)
        if not game.place:
            self.skipTest("Prepare Legacy first")
        game.race, game.data = "Hive", b"data"
        s.strikes.gameplay = 1400301
        s.back = legacy.start(game.place)
        s.position = game.spot("传送门范围M")
        game.portal, game.notify, game.tell = Mock(), Mock(), Mock()
        game.up = lambda: [game]
        s.enemies = Mock()
        s.enemies.alive.return_value = []
        s.monsters = {}

        def spawn(*args):
            eid = str(len(s.monsters)).encode()
            s.monsters[eid] = 1
            return Mock(members=[Mock(eid=eid)])

        s.enemies.come.side_effect = spawn
        s.teleport = lambda pos, yaw: setattr(s, "position", pos)

    def test_round_trip(self):
        s, game = self.session, self.run
        game.leave_there = Mock()
        before = s.back
        visit = game.side_room()
        self.assertEqual(next(visit), 0.5)
        self.assertTrue(game.inside)
        self.assertEqual(next(visit), 1.5)
        self.assertEqual(next(visit), 0.3)
        self.assertEqual(s.position, s.back[0])
        self.assertEqual(len(s.monsters), legacy.SOLDIERS)
        for spawned in s.enemies.come.call_args_list:
            self.assertGreater(math.dist(s.position, spawned.args[2]), legacy.INTO)
        s.monsters[b"0"] = 0
        s.position = game.spot("传送门范围SRMA")
        self.assertEqual(list(visit), [0.5, 1.5])
        self.assertEqual(s.enemies.vanish.call_count, legacy.SOLDIERS - 1)
        self.assertFalse(game.inside)
        game.leave_there.assert_not_called()
        self.assertEqual(s.back, before)
        self.assertEqual(s.position, legacy.WAY_BACK[0])
        self.assertEqual(game.portal.call_args_list, [call("M", True), call("M", False), call("SRMA", True), call("SRMA", False)])

    def test_rewards(self):
        s, game = self.session, self.run
        before = s.back
        game.clusters[b"outside"] = [(0, 0, 0), None, 1]
        s.strikes.create = lambda kind, name, **values: s.strikes.things.update({name: name.encode()})
        visit = game.reward_room()
        self.assertEqual([next(visit) for _ in range(3)], [0.5, 1.5, 0.3])
        self.assertEqual(s.position, game.spot("SMRB入场雷达"))
        self.assertEqual(len(game.clusters), 17)
        self.assertEqual(len({key.decode().split("-")[1] for key in game.clusters if key != b"outside"}), 1)
        s.position = game.spot("传送门范围SRMB")
        with patch("asyncio.get_running_loop"), patch.object(s, "set_props"):
            self.assertEqual(list(visit), [0.5, 1.5])
        self.assertEqual(list(game.clusters), [b"outside"])
        self.assertEqual(s.back, before)
        self.assertFalse(game.inside)

    def test_poison(self):
        s, game = self.session, self.run
        visit = game.side_room()
        s.combat.wound = Mock()
        with patch.object(legacy.time, "monotonic", return_value=10) as clock:
            for _ in range(3):
                next(visit)
            s.combat.wound.assert_not_called()
            x, y, z = game.spot(legacy.POOL)
            s.position = (x + 10, y, z)
            next(visit)
            next(visit)
            s.combat.wound.assert_called_once_with(None, legacy.BURN, None)
            clock.return_value += legacy.PERIOD
            next(visit)
            self.assertEqual(s.combat.wound.call_count, 2)
            clock.return_value += legacy.PERIOD
            for s.position in ((x + 10, y + 2, z), (x + 22, y, z)):
                next(visit)
            s.position = game.spot("传送门范围SRMA")
            list(visit)
            self.assertEqual(s.combat.wound.call_count, 2)

    def test_guard_bonus(self):
        s, game = self.session, self.run
        visit = game.side_room()
        for _ in range(3):
            next(visit)
        game.leave_there = Mock()
        self.assertEqual(len(game.guards), legacy.SOLDIERS)
        with patch.object(legacy.prey, "tier", return_value=(1, "Normal")):
            for eid in list(game.guards):
                game.dies(Mock(eid=eid), game)
                s.monsters.pop(eid)
        game.leave_there.reset_mock()
        s.position = game.spot("传送门范围SRMA")
        list(visit)
        game.leave_there.assert_called_once_with(legacy.WORTH["boss"], legacy.WAY_BACK[0], game)

    def test_crystal_gunfire(self):
        s, game = self.session, self.run
        s.ammo["heavy"], s.slot = ["test", "aw16t01", 1, 0], "heavy"
        s.nine.gifts.blast = Mock()
        game.leave_there, s.set_props = Mock(), Mock()
        spot = (1, 2, 3)
        damage = Mock(return_value=7)
        for element, pieces, burst in ((None, 3, True), (2, 5, True), (1, 5, False)):
            with self.subTest(element=element), patch.object(legacy.asyncio, "get_running_loop"):
                game.leave_there.reset_mock()
                s.nine.gifts.blast.reset_mock()
                game.clusters[b"crystal"] = [spot, element, 12]
                self.assertTrue(game.hit(b"crystal", damage))
                self.assertEqual(game.clusters[b"crystal"][2], 5)
                damage.assert_called_with(legacy.who(game.place, game.race)["普通"][0])
                game.leave_there.assert_not_called()
                s.nine.gifts.blast.assert_not_called()
                self.assertTrue(game.hit(b"crystal", damage))
                self.assertFalse(game.hit(b"crystal", damage))
                game.leave_there.assert_called_once_with(pieces, spot, game)
                self.assertEqual(s.nine.gifts.blast.call_count, int(burst))

    def test_crystal_ability(self):
        s, game = self.session, self.run
        s.nine.gifts.blast = Mock()
        game.leave_there, s.set_props = Mock(), Mock()
        game.clusters[b"crystal"] = [(0, 1, 2), 3, 20]
        with patch.object(legacy.asyncio, "get_running_loop"), patch.object(legacy.gifts, "element", return_value=3) as element:
            self.assertTrue(game.hit(b"crystal", None))
            element.assert_called_once_with(s, None)
            s.nine.gifts.blast.assert_called_once()

    def test_skip(self):
        self.session.position = legacy.WAY_BACK[0]
        self.run.idle = lambda few: True
        self.assertEqual(list(self.run.side_room()), [])
        self.session.enemies.come.assert_not_called()
        self.assertEqual(self.run.portal.call_args_list, [call("M", True), call("M", False)])

    def test_expiry_while_square_fight_continues(self):
        self.run.idle = lambda few: False
        self.session.position = legacy.WAY_BACK[0]
        with patch.object(legacy.time, "monotonic", side_effect=[0, legacy.OPEN, legacy.OPEN]):
            self.assertEqual(list(self.run.side_room()), [])
        self.session.enemies.come.assert_not_called()
        self.run.tell.assert_called_with(roomAvailable=0, stageTimeout=0)

    def test_missing_layout(self):
        with patch.object(legacy, "things", return_value={}):
            self.assertEqual(list(self.run.side_room()), [])
        self.run.portal.assert_not_called()


if __name__ == "__main__":
    unittest.main()
