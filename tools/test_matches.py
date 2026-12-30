"""Players who look for the same strike (server/matches.py) without the game: python -I tools/test_matches.py. Needs your own runtime/tables, see simfight.py."""
import os
import sys
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import cordon  # noqa: E402
import matches  # noqa: E402
import social  # noqa: E402
import strikes  # noqa: E402

PIT, OTHER, PREY = 1300201, 1300101, next(int(g) for g in strikes.combat.table("ActivityRuleData") if strikes.game(int(g)) == "prey")
CORDON = next(int(g) for g, rule in strikes.combat.table("ActivityRuleData").items() if rule.get("gameplayType") == cordon.TYPE)
SIZE = {PIT: 3, OTHER: 3, PREY: 1}


class Matches(unittest.TestCase):
    def setUp(self):
        self.now, self.gone = 1000.0, {}
        self.a, self.b, self.c = self.players = [self.player(aid) for aid in "123"]
        simple = types.SimpleNamespace(monotonic=lambda: self.now, time=lambda: self.now)
        for change in (patch.dict(social.sessions, {one.avatar["roleid"]: one for one in self.players}, clear=True),
                       patch.object(social, "online", lambda aid: not social.sessions[aid].offline),
                       patch.object(matches, "size", lambda strike: SIZE[strike]),
                       *(patch.object(module, "time", simple) for module in (matches, strikes))):
            self.enterContext(change)

    def player(self, aid):
        one = simfight.session()
        one.avatar.update(roleid=aid, name="P" + aid)
        one.avatar_id, one.offline = aid.encode() * 16, False
        one.guids[one.avatar_id] = int(aid)
        one.strikes.enter = lambda strike, others=None: self.gone.__setitem__(aid, (strike, [other.avatar["roleid"] for other in others or ()]))
        return one

    def look(self, one, *wanted):
        one.strikes.plan, one.strikes.until = one.strikes.search(wanted[0], list(wanted)), 0.0

    def run_for(self, seconds, ready=()):
        end = self.now + seconds
        while self.now < end:
            for one in self.players:
                if one.strikes.plan and self.now >= one.strikes.until:
                    one.strikes.until = self.now + next(one.strikes.plan, float("inf"))
            for one in ready:
                if one.strikes.party and one.strikes.party.strike and not one.strikes.ready:
                    one.strikes.ready = True
            self.now += 0.1

    def test_nobody_else(self):
        for one in (self.b, self.c):
            one.offline = True
        self.look(self.a, PIT)
        self.run_for(8, [self.a])
        self.assertEqual(self.gone, {"1": (PIT, [])})

    def filled(self, strike=PIT, **rules):
        """How many bots come along with the first player, who looks alone."""
        true = strikes.rules
        self.a.offline = True
        self.a.strikes.plan, self.a.strikes.party = None, None
        with patch.object(strikes, "rules", lambda one: {**true(one), **rules}):
            self.look(self.a, strike)
            self.run_for(8, [self.a])
        self.assertEqual(self.gone["1"], (strike, []))  # they are no players
        return self.a.crew.bots.wanted

    def test_bots_take_the_empty_places(self):
        self.assertEqual(self.filled(enableAI=True), 2)
        self.assertEqual(self.filled(enableAI=False), 0)
        self.assertEqual(self.filled(PREY, enableAI=True), 0)  # a course of its own
        self.assertEqual(self.filled(enableAI=True, gameplayType=cordon.TYPE), 0)
        self.a.strikes.voting = False  # START, not MATCHING
        self.assertEqual(self.filled(enableAI=True), 0)

    def test_bots_are_in_the_window(self):
        sent = {}
        self.a.set_map = lambda eid, name, value: sent.__setitem__(name, value)
        self.filled(enableAI=True)
        me = self.a.avatar_id.decode()
        self.assertEqual(len(sent["Match_confirmDict"]), 3)
        self.assertEqual({who: state for who, state in sent["Match_avatarState"].items() if who != me}, {who: 1 for who in sent["Match_confirmDict"] if who != me})

    def test_bots_leave_room_for_who_was_found(self):
        true = strikes.rules
        with patch.object(strikes, "rules", lambda one: {**true(one), "enableAI": True}):
            self.look(self.a, PIT)
            self.look(self.b, PIT)
            self.run_for(22, [self.a, self.b])
        self.assertEqual(self.gone, {"1": (PIT, ["2"])})
        self.assertEqual((self.a.crew.bots.wanted, self.b.crew.bots.wanted), (1, 0))

    def test_offline_does_not_meet_anybody(self):
        self.a.offline = True
        self.look(self.a, PIT)
        self.look(self.b, PIT)
        self.run_for(8, [self.a, self.b])
        self.assertEqual(self.gone, {"1": (PIT, [])})
        self.run_for(12, [self.b])
        self.assertEqual(self.gone["2"], (PIT, []))

    def test_two_meet(self):
        self.look(self.a, PIT)
        self.run_for(5)
        self.look(self.b, PIT)
        self.run_for(6)
        self.assertEqual(self.gone, {})  # there is a place left
        self.run_for(14, [self.a, self.b])
        self.assertEqual(self.gone, {"1": (PIT, ["2"])})
        self.assertEqual((self.a.strikes.party, self.b.strikes.party), (None, None))

    def test_full_is_faster_and_a_playlist_gives_way(self):
        self.look(self.a, OTHER, PIT)
        self.look(self.b, PIT)
        self.look(self.c, PIT, OTHER)
        self.run_for(6, self.players)
        self.assertEqual(self.gone, {"1": (PIT, ["2", "3"])})

    def test_cordon_needs_the_same_stage(self):
        """The tower and the stage are not in the activity. Who launches with modifiers of his own does not look for others."""
        with patch.dict(SIZE, {CORDON: 3}):
            for wishes, voting, together in ((((1, 2), (1, 2)), (True, True), True), (((1, 2), (1, 3)), (True, True), False), (((1, 2), (1, 2)), (False, True), False)):
                with self.subTest(wishes=wishes, voting=voting):
                    for one, wish, votes in zip((self.a, self.b), wishes, voting):
                        one.strikes.stop_looking()
                        one.strikes.plan = None
                        one.cordon.wish, one.strikes.voting = wish, votes
                    self.look(self.a, CORDON)
                    self.run_for(1)
                    self.look(self.b, CORDON)
                    self.run_for(1)
                    self.assertEqual(self.a.strikes.party is self.b.strikes.party, together)

    def test_each_leads_in_his_own_window(self):
        """Strangers have no fireteam: the client fails when anybody else is marked."""
        told = {}
        for one in (self.a, self.b):
            one.set_map = lambda eid, name, value, one=one: told.setdefault((one.avatar["roleid"], name), value)
            one.strikes.voting = True
        with patch.dict(SIZE, {CORDON: 2}):
            self.look(self.a, CORDON)
            self.look(self.b, CORDON)
            self.run_for(4)
        for one in (self.a, self.b):
            shown = told[one.avatar["roleid"], "Match_confirmDict"]
            self.assertEqual({who: them["is_leader"] for who, them in shown.items()}, {two.avatar_id.decode(): two is one for two in (self.a, self.b)})

    def test_another_strike(self):
        self.look(self.a, PIT)
        self.look(self.b, OTHER)
        self.run_for(20, self.players)
        self.assertEqual(self.gone, {"1": (PIT, []), "2": (OTHER, [])})

    def test_for_one_player(self):
        self.look(self.a, PREY)
        self.look(self.b, PREY)
        self.run_for(8, self.players)
        self.assertEqual(self.gone, {"1": (PREY, []), "2": (PREY, [])})

    def test_somebody_says_no(self):
        self.look(self.a, PIT)
        self.look(self.b, PIT)
        self.look(self.c, PIT)
        self.run_for(2.5)
        self.c.strikes.party.said(self.c.strikes, matches.FAILED)
        self.c.strikes.match(0)
        self.assertIsNone(self.c.strikes.plan)
        self.run_for(26, [self.a, self.b])
        self.assertEqual(self.gone, {"1": (PIT, ["2"])})

    def test_the_first_one_stops_looking(self):
        self.look(self.a, PIT)
        self.look(self.b, PIT)
        self.run_for(2)
        self.a.strikes.match(0)
        self.run_for(20, [self.b])
        self.assertEqual(self.gone, {"2": (PIT, [])})


if __name__ == "__main__":
    unittest.main()
