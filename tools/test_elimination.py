"""Elimination (server/elimination.py): rounds, nobody comes back by himself, and the zone that decides after the time."""
import os
import sys
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402, F401
import ironbar  # noqa: E402
import matches  # noqa: E402
import missions  # noqa: E402
import test_ironbar  # noqa: E402

ELIMINATION, PLACE = 1100301, 400103


@unittest.skipUnless(missions.script(PLACE), "needs the level scripts of the PvP maps")
class Elimination(test_ironbar.IronBar):
    def setUp(self):
        super().setUp()
        self.other(ELIMINATION, PLACE)
        self.go(1)
        (self.camp, self.red), (self.foe, self.blue) = self.match.team.items()

    def fell(self, who, by):
        who.others.pvp.hurt(by, 5000.0, "aw16t01", False)
        self.go(0.1)

    def shown(self, name):
        return [args[0] for call, *args in self.a.calls if call == name]

    def wipe(self, those, by):
        self.go(3)  # nobody can be hurt just after he is back
        for one in those:
            self.fell(one, by)

    def test_what_it_is(self):
        self.assertEqual((ironbar.maps(ELIMINATION), matches.size(ELIMINATION), ironbar.bots(ELIMINATION)), ([PLACE], 6, 6))
        self.assertEqual((self.match.game.wins, self.match.seconds, len(self.match.points)), (4, 90.0, 1))
        self.assertEqual(self.a.props[b"data"]["curRound"], 1)

    def test_a_round(self):
        self.wipe(self.blue[:1], self.red[0])
        first = self.blue[0]
        first.combat.revive()
        self.assertTrue(first.combat.dead)  # not by himself
        self.assertEqual(self.match.game.points, {self.camp: 0, self.foe: 0})  # a kill is no point
        self.wipe(self.blue[1:], self.red[0])
        self.assertEqual(self.a.props[b"data"]["camp2Score"], {self.camp: 1, self.foe: 0})
        self.assertFalse(self.red[0].others.pvp.hurt(self.blue[0], 50.0, "aw16t01", False))  # the round is over
        self.go(5.2)
        self.assertEqual(self.shown("ShowBattleResultIcon"), [{"isRound": True, "winnerCamp": self.camp, "allScore": {self.camp: 1, self.foe: 0}}])
        self.go(6.2)
        self.assertEqual((self.a.props[b"data"]["curRound"], len(self.shown("TurnBasedResult"))), (2, 1))
        self.assertFalse(any(one.combat.dead or one.others.pvp.over for one in self.players))
        self.assertLess(max(abs(one.position[0] - self.match.beginnings()[1][0][0]) for one in self.blue), 6)

    def test_who_lost_the_connection_comes_back_down(self):
        """Else it would be a way to get up again. In the pause between two rounds he is on his feet."""
        who = self.blue[0]
        who.arrived = True
        self.go(3)
        self.match.welcome(who)
        self.assertTrue(who.combat.dead)
        self.assertEqual(self.match.side(who), self.foe)
        who.combat.revive()
        self.assertTrue(who.combat.dead)
        self.wipe(self.blue[1:], self.red[0])
        who.combat.stand_up(0.0)
        self.match.welcome(who)
        self.assertFalse(who.combat.dead)
        self.assertTrue(who.others.pvp.over)
        self.go(11.5)
        self.assertEqual((self.match.game.round, who.others.pvp.over), (2, False))

    def test_helped_up(self):
        self.wipe(self.blue[:1], self.red[0])
        self.blue[0].combat.stand_up(0.0)  # as Revive.done
        self.wipe(self.blue[1:], self.red[0])
        self.assertEqual(self.match.game.points[self.camp], 0)  # one of them stands again

    def test_the_zone_decides(self):
        (_, spot), = ironbar.zones(PLACE).values()
        self.red[0].position = tuple(spot)
        for one in (*self.red[1:], *self.blue):
            one.position = (999.0, 0.0, 999.0)
        self.go(60)
        self.assertEqual(self.match.game.points[self.camp], 0)  # closed until then
        self.go(30)
        self.assertEqual(self.a.props[b"data"]["extraTime"], 30)
        self.go(9)
        self.assertEqual(self.match.game.points[self.camp], 1)
        self.go(12)
        self.assertEqual((self.match.game.round, self.match.game.longer, self.a.props[b"data"]["extraTime"]), (2, False, 0))

    def test_nobody_wins_it(self):
        for one in self.players:
            one.position = (999.0, 0.0, 999.0)
        self.go(121)
        self.assertEqual((self.match.game.points, self.match.game.again is not None), ({self.camp: 0, self.foe: 0}, True))

    def test_four_rounds(self):
        for number in range(4):
            self.assertFalse(self.match.over)
            self.wipe(self.blue, self.red[0])
            self.go(12)
        self.assertTrue(self.match.over)
        self.assertEqual(next(call[1] for call in self.a.calls if call[0] == "Dungeon.Succeed")["winnerCamp"], self.camp)
        for one in self.players:
            one.others.pvp.leave()
            self.assertFalse(one.others.pvp.stays)


for name in [name for name in dir(test_ironbar.IronBar) if name.startswith("test_") and name not in vars(Elimination)]:
    setattr(Elimination, name, None)  # those of the other modes run in their own file
del test_ironbar.IronBar

if __name__ == "__main__":
    unittest.main()
