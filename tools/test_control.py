"""The rules of Iron Bar (server/control.py): python -I tools/test_control.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import control  # noqa: E402
from control import CONTEST, DECAY, FINISH, NONE, OCCUPYING  # noqa: E402

A, B = 101, 102


class Rules(unittest.TestCase):
    def setUp(self):
        self.now, self.game = 0.0, control.Control((A, B), "123", 0.0)

    def go(self, seconds, **there):
        """there: z1={A: 2}"""
        taken = []
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            taken += self.game.tick(self.now, {name[1:]: who for name, who in there.items()})
        return taken

    def zone(self, name="1"):
        return self.game.zones[name]

    def test_a_zone(self):
        self.assertEqual(self.go(7.8, z1={A: 1}), [])
        self.assertEqual((self.zone().status, self.zone().taker), (OCCUPYING, A))
        self.assertEqual(self.go(0.4, z1={A: 1}), [("1", A)])
        self.assertEqual((self.zone().status, self.zone().owner, self.game.points), (FINISH, A, {A: 1, B: 0}))
        self.assertEqual(self.go(20, z1={A: 1}), [])  # only once

    def test_more_are_faster_but_not_without_end(self):
        self.assertEqual(self.go(4.2, z1={A: 3}, z2={A: 6}, z3={A: 1}), [("1", A), ("2", A)])

    def test_both_in_it(self):
        self.go(4, z1={A: 1})
        done = self.zone().done
        self.go(10, z1={A: 1, B: 3})
        self.assertEqual((self.zone().status, self.zone().done), (CONTEST, done))

    def test_he_goes_away(self):
        self.go(4, z1={A: 1})
        self.go(1)
        self.assertEqual(self.zone().status, DECAY)
        self.go(4)
        self.assertEqual((self.zone().status, self.zone().taker, self.zone().done), (NONE, 0, 0.0))

    def test_the_others_first_take_it_back(self):
        self.go(4, z1={A: 1})
        self.assertEqual(self.go(8, z1={B: 1}), [])
        self.assertEqual(self.go(4.2, z1={B: 1}), [("1", B)])

    def test_what_a_kill_is_worth(self):
        worth = []
        for name in "123":
            worth.append(self.game.worth(A))
            self.zone(name).owner = A
        self.assertEqual([*worth, self.game.worth(A), self.game.worth(B)], [1, 1, 2, 3, 1])

    def test_a_hundred_points(self):
        for _ in range(120):
            self.game.killed(B)
        self.assertEqual((self.game.over, self.game.winner, self.game.points), (True, B, {A: 0, B: 100}))
        self.game.killed(A)
        self.assertEqual(self.game.points[A], 0)  # it is over

    def test_the_time_is_up(self):
        self.game.killed(A)
        self.go(299)
        self.assertFalse(self.game.over)
        self.go(1.2)
        self.assertEqual((self.game.over, self.game.winner), (True, A))

    def test_a_draw_goes_on_until_the_next_point(self):
        self.go(301)
        self.assertEqual((self.game.over, self.game.longer), (False, True))
        self.game.killed(B)
        self.assertEqual((self.game.over, self.game.winner), (True, B))

    def test_and_ends_all_the_same(self):
        self.go(331)
        self.assertEqual((self.game.over, self.game.winner), (True, None))


class NoZones(unittest.TestCase):
    def test_a_kill_is_one_point_and_without_extra_time_it_ends(self):
        game = control.Control([1, 2, 3], [], 0.0, 15, 300.0, 0)
        game.killed(1)
        game.killed(2)
        self.assertEqual(game.points, {1: 1, 2: 1, 3: 0})
        game.tick(299.0, {})
        self.assertFalse(game.over)
        game.tick(300.0, {})
        self.assertTrue(game.over)
        self.assertIsNone(game.winner)


if __name__ == "__main__":
    unittest.main()
