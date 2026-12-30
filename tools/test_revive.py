"""Somebody helps a fallen teammate (server/revive.py) without the game: python -I tools/test_revive.py. Needs your own runtime/tables, see simfight.py."""
import os
import sys
import time
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import others  # noqa: E402
import revive  # noqa: E402

BEGUN, SAVED, ENDED, UNSAVED = (("State.Handle", number) for number in (revive.BEGINS, revive.SAVED, revive.ENDS, revive.UNSAVED))


class Revive(unittest.TestCase):
    def setUp(self):
        self.proto, self.now = types.SimpleNamespace(transport=types.SimpleNamespace(sendto=lambda *args: None), sessions={}), 1000.0
        clock = types.SimpleNamespace(monotonic=lambda: self.now, time=time.time)
        for module in others, revive:
            change = patch.object(module, "time", clock)
            change.start()
            self.addCleanup(change.stop)
        self.a = self.player("1", (0.0, 0.0, 0.0))
        self.b, self.c = self.player("2", (1.0, 0.0, 0.0)), self.player("3", (2.0, 0.0, 0.0))
        self.tick(1.0)
        for one in (self.a, self.b, self.c):
            one.calls.clear()

    def player(self, aid, at):
        one = simfight.session()
        one.proto, one.calls = self.proto, []
        one.call = lambda *args, **more: None
        one.entity_call = lambda name, *args, eid=None: one.calls.append((name, *args[:1]))
        one.avatar.update(roleid=aid, name="P" + aid)
        one.avatar_id, one.position, one.last_seen = aid.encode() * 16, at, self.now
        one.guids[one.avatar_id] = int(aid)
        one.arrived = one.settled = True
        one.dungeon, one.space_id = 200607, "same"
        one.others.login({"name": "P" + aid, "charid": 5})
        self.proto.sessions[aid] = one
        if aid != "1":
            one.crew.host = self.a
            self.a.crew.guests.append(one)
        return one

    def tick(self, seconds):
        self.now += seconds
        for one in list(self.proto.sessions.values()):
            one.last_seen = self.now if not getattr(one, "quiet", False) else one.last_seen
            if not one.over:
                one.others.tick(self.now)

    def falls(self, one):
        one.combat.dead = True
        one.strikes.deaths += 1

    def helps(self, one, who):
        one.cs_Revive__BeginReviveOther(one.avatar_id, who.avatar_id.decode(), 0.0)

    def states(self, one):
        return [call for call in one.calls if call[0] == "State.Handle"]

    def begun(self):
        self.falls(self.b)
        self.helps(self.a, self.b)
        self.assertIs(self.b.others.revive.by, self.a)

    def stopped(self):
        """The clocks are gone, and he does not come back later."""
        self.assertEqual((self.a.others.revive.who, self.b.others.revive.by), (None, None))
        self.tick(5.0)
        self.assertTrue(self.b.combat.dead)

    def test_he_is_back_after_two_seconds(self):
        self.begun()
        self.helps(self.a, self.b)  # the client says it ten times a second
        self.assertEqual((self.states(self.a), self.states(self.b)), ([BEGUN], [SAVED]))
        self.tick(1.9)
        self.assertTrue(self.b.combat.dead)
        with patch.object(self.a.triumphs, "happened") as happened:
            self.tick(0.2)
        self.assertFalse(self.b.combat.dead)
        self.assertEqual((self.states(self.a), self.states(self.b)[:2]), ([BEGUN, ENDED], [SAVED, UNSAVED]))
        self.assertIn(("State.Handle", 53), self.b.calls)
        self.assertEqual(self.b.position, (1.0, 0.0, 0.0))  # where he lay
        happened.assert_called_once_with("ReviveOther")

    def test_how_long(self):
        tables = {"DungeonData": {"1": {"numericalSetting": 28}, "2": {"numericalSetting": 6}}, "DungeonNumericalData": {"28": {"reviveOtherDuration": 5.0}, "6": {"reviveOtherDuration": -1.0}}}
        with patch.object(revive.combat, "table", lambda name: tables.get(name, {})):
            self.assertEqual([revive.takes(dungeon) for dungeon in (1, 2, 3, None)], [5.0, 2.0, 2.0, 2.0])

    def test_only_who_is_dead_and_near(self):
        self.helps(self.a, self.b)
        self.falls(self.b)
        self.a.position = (9.0, 0.0, 0.0)
        self.helps(self.a, self.b)
        self.a.position = (0.0, 0.0, 0.0)
        self.falls(self.a)
        self.helps(self.a, self.b)
        self.helps(self.a, self.a)
        self.a.cs_Revive__BeginReviveOther(self.a.avatar_id, None)
        self.assertEqual((self.states(self.a), self.states(self.b)), ([], []))

    def test_he_goes_away(self):
        self.begun()
        self.a.cs_Revive__CancelReviveOther(self.a.avatar_id, "somebody else")
        self.assertIsNotNone(self.a.others.revive.who)
        self.a.cs_Revive__CancelReviveOther(self.a.avatar_id, self.b.avatar_id.decode())
        self.stopped()
        self.assertEqual((self.states(self.a), self.states(self.b)), ([BEGUN, ENDED], [SAVED, UNSAVED]))

    def test_what_ends_it(self):
        def away(one): one.position = (50.0, 0.0, 0.0)
        def dies(one): self.falls(one)
        def travels(one): one.settled = one.arrived = False
        def silent(one): one.quiet, one.last_seen = True, self.now - 100
        def another(one): one.over = True
        def gone(one): del self.proto.sessions[one.avatar["roleid"]]
        for who, how in [("a", dies), *((who, how) for who in "ab" for how in (away, travels, silent, another, gone))]:
            with self.subTest(who=who, how=how.__name__):
                self.setUp()
                self.begun()
                how(getattr(self, who))
                self.tick(0.1)
                self.stopped()

    def test_he_comes_back_by_himself_and_dies_again(self):
        self.begun()
        self.tick(1.0)
        self.b.combat.stand_up(0.0)
        self.falls(self.b)  # before the next tick: this is another death
        self.tick(1.5)
        self.assertTrue(self.b.combat.dead)
        self.assertIsNone(self.a.others.revive.who)

    def test_two_for_one(self):
        self.begun()
        self.helps(self.c, self.b)
        self.assertEqual(self.states(self.c), [])  # he waits
        self.a.position = (50.0, 0.0, 0.0)
        self.tick(0.1)
        self.helps(self.c, self.b)
        self.assertIs(self.b.others.revive.by, self.c)
        self.tick(2.0)
        self.assertFalse(self.b.combat.dead)

    def test_one_for_two(self):
        self.falls(self.c)
        self.begun()
        self.helps(self.a, self.c)
        self.assertIsNone(self.c.others.revive.by)
        self.tick(2.0)
        self.helps(self.a, self.c)
        self.tick(2.0)
        self.assertEqual((self.b.combat.dead, self.c.combat.dead), (False, False))

    def test_not_an_opponent_or_after_it_is_lost(self):
        self.a.crew.guests.remove(self.b)
        self.b.crew.host = None
        self.falls(self.b)
        self.helps(self.a, self.b)
        self.assertIsNone(self.a.others.revive.who)
        self.a.dungeon = self.b.dungeon = None  # the open world: everybody helps everybody
        self.helps(self.a, self.b)
        self.assertIsNotNone(self.a.others.revive.who)
        self.b.strikes.over = True
        self.tick(0.1)
        self.stopped()


if __name__ == "__main__":
    unittest.main()
