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

        def set_props(eid, props):
            """As gate.send_message: it stays there until the client has acknowledged it."""
            one.snd_buf[one.snd_nxt] = [b"", None, 0]
            one.snd_nxt += 1
        one.set_props = set_props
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

    def wait(self, seconds):
        """As the server does it: ten times a second."""
        for _ in range(round(seconds * 10)):
            self.tick(0.1)

    def tick(self, seconds):
        self.now += seconds
        for one in list(self.proto.sessions.values()):
            if not getattr(one, "quiet", False):
                one.last_seen = self.now
                one.snd_buf.clear()
            if not one.over:
                one.others.tick(self.now)

    def falls(self, one):
        one.combat.die(None, ((500.0, 0.0, 0.0), 0.0))

    def helps(self, one, who):
        one.cs_Revive__BeginReviveOther(one.avatar_id, who.avatar_id.decode(), 0.0)

    def hand(self, what):
        self.a.cs_State__Handle(self.a.avatar_id, what)

    def states(self, one):
        return [call for call in one.calls if call[0] == "State.Handle" and call[1] != 50]  # without the death

    def begun(self):
        self.falls(self.b)
        self.helps(self.a, self.b)
        self.assertIs(self.b.others.revive.by, self.a)

    def stopped(self):
        """The clocks are gone, and he does not come back later."""
        self.assertEqual((self.a.others.revive.who, self.b.others.revive.by), (None, None))
        self.wait(5.0)
        self.assertTrue(self.b.combat.dead)

    def test_he_is_back_after_two_seconds(self):
        self.begun()
        self.helps(self.a, self.b)  # the client says it ten times a second
        self.assertEqual((self.states(self.a), self.states(self.b)), ([BEGUN], [SAVED]))
        self.wait(1.9)
        self.assertTrue(self.b.combat.dead)
        with patch.object(self.a.triumphs, "happened") as happened:
            self.wait(0.2)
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
        self.falls(self.a)
        self.helps(self.a, self.b)
        self.helps(self.a, self.a)
        self.a.cs_Revive__BeginReviveOther(self.a.avatar_id, None)
        self.assertEqual((self.states(self.a), self.states(self.b)), ([], []))

    def test_not_an_opponent(self):
        self.falls(self.b)
        self.a.others.pvp.camp, self.b.others.pvp.camp = 101, 102
        self.helps(self.a, self.b)
        self.assertIsNone(self.a.others.revive.who)
        self.b.others.pvp.camp = 101
        self.helps(self.a, self.b)
        self.assertIsNotNone(self.a.others.revive.who)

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
        for who, how in [("a", dies), ("a", away), *((who, how) for who in "ab" for how in (travels, silent, another, gone))]:
            with self.subTest(who=who, how=how.__name__):
                self.setUp()
                self.begun()
                how(getattr(self, who))
                self.tick(0.1)
                self.stopped()

    def test_he_comes_back_by_himself_and_dies_again(self):
        self.begun()
        self.wait(1.0)
        self.b.combat.stand_up(0.0)
        self.falls(self.b)  # before the next tick: this is another death
        self.wait(1.5)
        self.assertTrue(self.b.combat.dead)
        self.assertIsNone(self.a.others.revive.who)

    def test_two_for_one(self):
        self.begun()
        self.helps(self.c, self.b)
        self.assertEqual(self.states(self.c), [])  # he waits, and his client does not ask again
        self.wait(1.0)
        self.a.position = (50.0, 0.0, 0.0)
        self.wait(0.2)
        self.assertIs(self.b.others.revive.by, self.c)
        self.wait(2.1)
        self.assertFalse(self.b.combat.dead)

    def test_one_for_two(self):
        self.falls(self.c)
        self.begun()
        self.helps(self.a, self.c)
        self.assertIsNone(self.c.others.revive.by)
        self.wait(2.1)
        self.assertEqual((self.b.combat.dead, self.c.combat.dead), (False, True))
        self.wait(2.1)
        self.assertFalse(self.c.combat.dead)

    def test_he_is_not_quite_there_yet(self):
        self.falls(self.b)
        self.a.settled = self.a.arrived = False
        self.helps(self.a, self.b)
        self.wait(0.3)
        self.assertEqual(self.states(self.a), [])
        self.a.settled = self.a.arrived = True
        self.wait(2.2)
        self.assertFalse(self.b.combat.dead)

    def test_a_wish_does_not_last(self):
        def dies(): self.falls(self.c)
        def leaves(): self.c.space_id = "another"
        def cancels(): self.c.cs_Revive__CancelReviveOther(self.c.avatar_id, self.b.avatar_id.decode())
        def another_death():
            self.b.combat.stand_up(0.0)
            self.falls(self.b)
        def late(): self.now += revive.WAITS + 1
        for what in dies, leaves, cancels, another_death, late:
            with self.subTest(what=what.__name__):
                self.setUp()
                self.begun()
                self.helps(self.c, self.b)
                what()
                self.wait(0.1)
                self.assertIsNone(self.c.others.revive.wish)
                self.assertIsNone(self.c.others.revive.who)

    def test_a_wish_of_somebody_who_helps_already(self):
        """It goes away at once, not when he has time for it."""
        self.falls(self.c)
        self.begun()
        self.helps(self.a, self.c)
        self.c.space_id = "another"
        self.wait(0.3)
        self.c.space_id = "same"
        self.wait(5.0)
        self.assertEqual((self.b.combat.dead, self.c.combat.dead), (False, True))

    def test_he_comes_running(self):
        """The last that we know of him is a bit old: too far away, then."""
        self.falls(self.b)
        self.a.position = (9.0, 0.0, 0.0)
        self.helps(self.a, self.b)
        self.wait(0.3)
        self.assertEqual(self.states(self.a), [])
        self.a.position = (2.0, 0.0, 0.0)
        self.wait(2.2)
        self.assertFalse(self.b.combat.dead)

    def test_he_lets_go(self):
        self.begun()
        self.hand(revive.HOLDS)
        self.wait(1.0)
        self.hand(revive.LETS_GO)
        self.stopped()
        self.helps(self.a, self.b)
        self.hand(revive.HOLDS)
        self.wait(1.8)
        self.hand(revive.LETS_GO)  # his clock has run out a bit before ours
        self.wait(0.3)
        self.assertFalse(self.b.combat.dead)

    def test_where_his_ghost_is(self):
        """Whether he fell, was in the air or on his feet: the clients hear it from us, it counts for the distance, and there he gets up."""
        abyss, edge, start = (1.0, -80.0, 0.0), (20.0, 0.0, 0.0), (40.0, 0.0, 0.0)
        for landed, took_off, fallen, ghost in ((True, edge, False, abyss), (False, edge, False, edge), (False, None, False, abyss), (False, edge, True, start)):
            with self.subTest(landed=landed, took_off=took_off, fallen=fallen):
                self.setUp()
                self.falls(self.b)  # another death before, somewhere else
                self.b.combat.stand_up(0.0)
                said = []
                self.b.entity_call = lambda name, *args, eid=None: said.append((name, *args))
                self.b.position, self.b.landed, self.b.took_off = abyss, landed, took_off
                self.b.combat.die(None, (start, 0.0), fallen=fallen)
                self.assertEqual(next(more["ghostUseServerPos"] for name, number, more in said if number == 50), list(ghost))
                self.a.position = (1.0, 0.0, 0.0) if ghost != abyss else edge
                self.helps(self.a, self.b)
                self.assertIsNone(self.a.others.revive.who)
                self.a.position = (ghost[0] + 1, ghost[1], ghost[2])
                self.wait(2.2)
                self.assertFalse(self.b.combat.dead)
                self.assertEqual(self.b.position, ghost)
                self.assertEqual("OnTeleportIn" in [name for name, *_ in said], ghost != abyss)

    def test_he_lets_go_before_it_begins(self):
        self.falls(self.b)
        self.a.position = (9.0, 0.0, 0.0)
        self.helps(self.a, self.b)
        self.hand(revive.HOLDS)
        self.hand(revive.LETS_GO)
        self.a.position = (0.0, 0.0, 0.0)
        self.wait(2.4)
        self.assertTrue(self.b.combat.dead)

    def test_the_end_of_one_is_not_that_of_the_next(self):
        """Two lie there. His client says that he has let go of the first one when he is at the second one already."""
        self.falls(self.c)
        self.begun()
        self.hand(revive.HOLDS)
        self.helps(self.a, self.c)
        self.wait(2.0)
        self.assertIs(self.a.others.revive.who, self.c)
        self.hand(revive.LETS_GO)
        self.hand(revive.HOLDS)
        self.wait(1.0)
        self.assertIs(self.a.others.revive.who, self.c)
        self.hand(revive.LETS_GO)
        self.wait(3.0)
        self.assertEqual((self.b.combat.dead, self.c.combat.dead), (False, True))

    def test_the_server_hangs(self):
        """An answer from after the time is no answer, also when nobody looked in between."""
        for since in 1.0, 1.9:
            with self.subTest(since=since):
                self.setUp()
                self.begun()
                self.a.quiet = True
                self.wait(since)
                self.a.quiet = False
                self.tick(3.4 - since)
                self.stopped()

    def test_fresh_silence(self):
        """The connection is lost while he helps: that must not count, however long it takes."""
        for seconds in 2.0, 5.0:
            for who in "ab":
                for since in 0.0, seconds - 0.5:
                    with self.subTest(seconds=seconds, who=who, since=since), patch.object(revive, "takes", lambda dungeon: seconds):
                        self.setUp()
                        self.begun()
                        self.wait(since)
                        getattr(self, who).quiet = True
                        self.wait(seconds + revive.LATE + 0.2 - since)
                        self.stopped()

    def test_a_late_answer(self):
        self.begun()
        self.wait(1.5)
        self.a.quiet = True
        self.wait(1.0)
        self.assertTrue(self.b.combat.dead)
        self.a.quiet = False
        self.wait(0.1)
        self.assertFalse(self.b.combat.dead)

    def test_an_old_answer_does_not_count(self):
        """What he acknowledges late belongs to an attempt that is over."""
        self.begun()
        self.a.quiet = True
        self.wait(1.8)
        old = [number for one, first, end in self.a.others.revive.probes if one is self.a for number in range(first, end)]
        self.a.cs_Revive__CancelReviveOther(self.a.avatar_id, self.b.avatar_id.decode())
        self.helps(self.a, self.b)
        self.wait(1.8)
        for number in old:
            del self.a.snd_buf[number]
        self.a.last_seen = self.now
        self.wait(0.5)
        self.assertTrue(old and self.b.combat.dead)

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
