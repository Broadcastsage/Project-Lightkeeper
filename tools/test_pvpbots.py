"""Bots in Control and Clash (server/pvpbots.py) without the game: python -I tools/test_pvpbots.py. Needs your own runtime/tables and runtime/levels, see simfight.py."""
import math
import os
import random
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import test_ironbar  # noqa: E402
import bots  # noqa: E402
import characters  # noqa: E402
import combat  # noqa: E402
import crew  # noqa: E402
import gate  # noqa: E402
import ironbar  # noqa: E402
import lasting  # noqa: E402
import matches  # noqa: E402
import medley  # noqa: E402
import missions  # noqa: E402
import pvpbots  # noqa: E402
import revive  # noqa: E402

CONTROL, CLASH, ELIMINATION, RUMBLE, CLONES, TAG, ARSENAL = 1100101, 1100201, 1100301, 1100401, 1100601, 1100602, 1100603


@unittest.skipUnless(missions.script(400201), "needs the level scripts of the PvP maps")
class Match(test_ironbar.IronBar):
    """One player, and bots in all other places."""
    def setUp(self):
        super().setUp()
        random.seed(5)
        for module in bots, medley, pvpbots, revive:
            change = patch.object(module, "time", types.SimpleNamespace(monotonic=lambda: self.now, time=lambda: self.now))
            change.start()
            self.addCleanup(change.stop)
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(pvpbots, "file", lambda place: os.path.join(folder, "walked", f"{place}.json")))
        for one in self.players[1:]:
            one.crew.host = None
        self.players, self.a.crew.guests = [self.a], []
        self.a.settled, self.a.landed, self.a.others.shown = True, True, {}
        self.a.crew.bots.wanted = 11
        self.a.others.place = lambda bot, speed: None

    def go(self, seconds):
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            for one in self.players:
                one.last_seen = self.now
            self.bar.tick(self.now)
            self.a.crew.bots.tick(self.now)

    def start(self, gameplay=CONTROL, place=400201):
        self.other(gameplay, place)
        if medley.kind(place) in medley.KINDS:
            self.go(medley.film(place))
        self.squad = self.match.squad

    def test_both_teams_are_full(self):
        self.start()
        self.assertEqual([len(team) for team in self.match.team.values()], [6, 6])
        self.assertEqual(len({bot.avatar["name"] for bot in self.squad.here}), 11)
        for camp, team in self.match.team.items():
            self.assertEqual({one.others.pvp.camp for one in team}, {camp})
            self.assertEqual({one.others.public["camp"] for one in team if one is not self.a}, {camp})
        self.assertEqual(len(self.a.props[b"data"]["avatarInfo"]), 12)
        self.assertEqual({*self.a.others.there(self.now)}, {bot.avatar_id for bot in self.squad.here})  # the client gets them

    def test_which_activities_have_them(self):
        self.assertEqual([ironbar.bots(gameplay) for gameplay in (CONTROL, CLASH, ELIMINATION, RUMBLE, CLONES, TAG, ARSENAL)], [12, 12, 6, 6, 12, 6, 12])
        party = matches.Party(self.a.strikes, [CONTROL])
        party.members.append(None)
        party.strike = CONTROL
        party.fill()
        self.assertEqual(len(party.bots), 10)  # real players first

    def test_arsenal(self):
        """The bots have the cannon as everybody, and the stations are left to the players."""
        self.a.crew.bots.wanted = 11
        self.start(ARSENAL, 400122)
        self.go(1)
        cannon = self.match.rules.cannon
        self.assertEqual({bot.gun for bot in self.squad.here}, {cannon})
        self.assertEqual({bot.others.public["Equip_showWeaponItems"]["kinetic"]["weaponID"] for bot in self.squad.here}, {cannon})
        self.assertEqual([*self.match.rules.original], [self.a])
        with patch.object(pvpbots.Side, "hurt", autospec=True, side_effect=pvpbots.Side.hurt) as hurt:
            self.go(200)
        self.assertTrue(any(self.match.points.values()) or any(self.match.game.points.values()))
        self.assertEqual({call.args[3] for call in hurt.call_args_list}, {cannon})
        self.assertFalse(self.match.rules.held)

    def test_a_bot_burns(self):
        """Lasting damage (server/lasting.py) works on them, too."""
        self.enterContext(patch.object(lasting, "time", types.SimpleNamespace(monotonic=lambda: self.now, time=lambda: self.now)))
        self.start()
        self.go(1)
        bot = next(bot for bot in self.squad.here if bot.others.pvp.camp != self.a.others.pvp.camp)
        self.a.others.shown = {bot.avatar_id: bot}
        with patch.object(pvpbots.Squad, "fight", lambda *args: None):
            bot.others.pvp.ails.add(self.a, lasting.FLAMES)
            self.go(3)
            self.assertAlmostEqual(sum(bot.combat.full.values()) - sum(bot.combat.life.values()), 24.0)
            self.go(7)
        self.assertEqual(bot.others.pvp.ails.on, {})

    def elimination(self):
        self.a.crew.bots.wanted = 5
        self.start(ELIMINATION, 400103)
        mine = self.match.side(self.a)
        mates, foes = ([bot for bot in self.squad.here if (self.match.side(bot) == mine) is same] for same in (True, False))
        for number, bot in enumerate(foes):  # far away, so that nobody shoots
            bot.position = (900.0 + number, 0.0, 900.0)
        self.go(3)
        return mates, foes

    def test_elimination_a_bot_helps(self):
        (mate, other), foes = self.elimination()
        with patch.object(pvpbots.Squad, "fight", lambda *args: None):
            self.a.others.pvp.hurt(foes[0], 5000.0, "aw16t01", False)
            self.assertTrue(self.a.combat.dead)
            self.a.combat.revive()
            self.assertTrue(self.a.combat.dead)
            self.go(12)
            self.assertFalse(self.a.combat.dead)
            other.others.pvp.hurt(foes[0], 5000.0, "aw16t01", False)
            self.go(12)
            self.assertFalse(other.combat.dead)
        self.assertEqual((self.match.game.round, self.match.game.goes), (1, {}))

    def test_elimination_the_icons(self):
        """The row over the game shows who each one is, and who is down."""
        (mate, other), foes = self.elimination()
        for one in self.match.everybody():
            card = self.match.person(one)
            self.assertIn(str(card["reliquary"]), combat.table("ReliquaryData"))
            self.assertEqual((card["id"], card["inSpace"], card["isDead"]), (one.avatar_id.decode(), True, False))
        told = []
        with patch.object(pvpbots.Squad, "fight", lambda *args: None), patch.object(self.a, "set_attr", lambda eid, path, value, *more: told.append((path, value))):
            name = mate.avatar_id.decode()
            mate.others.pvp.hurt(foes[0], 5000.0, "aw16t01", False)
            self.go(12)
            mate.others.pvp.hurt(foes[0], 5000.0, "aw16t01", False)
            self.go(12)
        self.assertFalse(mate.combat.dead)
        self.assertEqual([(path[2], value) for path, value in told if path[:2] == ["avatarInfo", name]], [("isDead", True), ("deadNum", 1), ("isDead", False), ("reviveCount", 1),
                          ("isDead", True), ("deadNum", 2), ("isDead", False), ("reviveCount", 2)])
        told.clear()
        self.squad.here.remove(mate)  # he is gone, without having made room for anybody
        with patch.object(self.a, "set_attr", lambda eid, path, value, *more: told.append((path, value))):
            self.match.icons()
            self.match.icons()
        self.assertEqual(told, [(["avatarInfo", name, "inSpace"], False)])

    def test_elimination_goes_on_without_the_player(self):
        """He is down and nobody can help him: the round ends, and he stands again in the next one."""
        mates, foes = self.elimination()
        for one in (*mates, self.a):
            one.others.pvp.hurt(foes[0], 5000.0, "aw16t01", False)
        self.go(0.2)
        self.assertEqual(self.match.game.points[self.match.side(foes[0])], 1)
        self.go(12)
        self.assertEqual((self.match.game.round, [one.combat.dead for one in self.match.here()]), (2, [False] * 6))

    def test_elimination_a_whole_match(self):
        self.elimination()
        for _ in range(1300):
            if self.match.over:
                break
            self.go(1)
        self.assertTrue(self.match.over)

    def test_nobody_moves_before_it_begins(self):
        self.a.strikes.gameplay, self.a.dungeon = CONTROL, 400201
        self.bar.begin(b"data")
        before = [bot.position for bot in self.bar.match.squad.here]
        self.go(ironbar.READY - 1)
        self.assertEqual([bot.position for bot in self.bar.match.squad.here], before)

    def test_they_take_zones(self):
        self.start()
        self.a.position = (0.0, 500.0, 0.0)
        with patch.object(pvpbots.Squad, "sees", lambda *args: False):
            self.go(5)
            for camp in self.match.camps:  # not all of them go to the same one
                self.assertGreater(len({bot.goal for bot in self.squad.here if bot.others.pvp.camp == camp}), 1)
            self.go(60)
        self.assertTrue(any(zone.owner for zone in self.match.game.zones.values()))
        self.assertGreater(sum(self.match.game.points.values()), 0)

    def test_a_whole_match(self):
        """They fight each other, fall, come back, and somebody wins."""
        for gameplay, place in (CONTROL, 400201), (CLASH, 400102), (RUMBLE, 400104), (CLONES, 400120), (TAG, 400221):
            with self.subTest(gameplay):
                self.a.crew.bots.wanted = ironbar.bots(gameplay) - 1
                self.start(gameplay, place)
                self.a.others.pvp.over = True  # nobody hurts the player: he only stands there
                self.go(400)
                self.assertTrue(self.match.over)
                kills, deaths = (sum(count[what] for count in self.match.count.values()) for what in ("kill", "dead"))
                self.assertGreater(kills, 10)
                self.assertEqual(kills, deaths)
                result = next(call[1] for call in reversed(self.a.calls) if call[0] == "Dungeon.Succeed")
                self.assertEqual(sum(info["isRobot"] for info in result["avatarInfo"].values()), ironbar.bots(gameplay) - 1)
                self.bar.leave()
                self.a.crew.bots.leave()
                self.a.strikes.over = False

    def test_the_host_loses_the_connection(self):
        """The match and its bots go on for the others (Crew.abandon)."""
        b = self.player("2")
        b.crew.host, self.a.crew.guests, self.a.crew.bots.wanted = self.a, [b], 10
        b.settled, b.landed, b.others.place = True, True, lambda bot, speed: None
        self.players = [self.a, b]
        self.start()
        self.assertEqual([len(team) for team in self.match.team.values()], [6, 6])
        b.others.pvp.over = True
        self.go(20)
        with patch.object(gate, "set_aside", lambda *args: None):
            self.a.crew.abandon()
        kills = sum(count["kill"] for count in self.match.count.values())
        for _ in range(1200):
            self.now += 0.1
            b.last_seen = self.now
            self.a.crew.carry_on()
            self.bar.tick(self.now)
            self.a.crew.bots.tick(self.now)
        self.assertNotIn(self.a, self.match.here())
        self.assertIn(b, self.match.here())
        self.assertEqual(len(self.match.here()), 11)
        self.assertGreater(sum(count["kill"] for count in self.match.count.values()), kills + 5)
        self.assertEqual({*b.others.there(self.now)} & {bot.avatar_id for bot in self.squad.here}, {bot.avatar_id for bot in self.squad.here})

    def two(self, gameplay=CONTROL, place=400201):
        """Two players and ten bots."""
        b = self.player("2")
        b.crew.host, self.a.crew.guests, self.a.crew.bots.wanted = self.a, [b], ironbar.bots(gameplay) - 2
        for name in crew.SHARED:
            setattr(b, name, getattr(self.a, name))
        b.strikes.lead, b.crew.waiting = self.a.strikes, None
        b.settled, b.landed, b.others.place = True, True, lambda bot, speed: None
        self.players = [self.a, b]
        self.start(gameplay, place)
        for one in self.players:
            one.others.pvp.over = True  # nobody hurts them: they only stand there
        return b

    def test_real_players_are_against_each_other(self):
        b = self.two()
        self.assertNotEqual(self.match.side(self.a), self.match.side(b))
        self.assertEqual([len(team) for team in self.match.team.values()], [6, 6])

    def test_the_host_leaves_by_the_door(self):
        """The match goes on, in the session of somebody else."""
        for gameplay, place in (CONTROL, 400201), (TAG, 400221):
            with self.subTest(gameplay):
                b, a = self.two(gameplay, place), self.a
                c = self.player("3")  # still on his way
                c.crew.host, c.arrived, c.crew.waiting = a, False, ["missed"]
                a.crew.guests.append(c)
                self.go(20)
                home, before, things = [], dict(self.match.game.points), a.crew.things
                b.props = a.props  # what the clients have is the same for all
                b.strikes.exit = lambda: home.append(b)
                a.crew.leave()
                a.strikes.leave()
                a.others.pvp.leave()
                self.assertFalse(home)
                self.assertIsNone(a.strikes.ironbar.match)
                self.assertEqual((a.crew.guests, a.crew.bots.here, a.crew.bots.mind), ([], [], None))
                self.assertIs(b.strikes.ironbar.match, self.match)
                self.assertIs(self.match.session, b)
                self.assertEqual((b.crew.host, b.crew.guests, c.crew.host, c.crew.waiting), (None, [c], b, ["missed"]))
                self.assertIs(b.crew.things, things)
                self.assertIs(b.strikes.lead, b.strikes)
                self.assertIs(c.strikes.lead, b.strikes)
                self.assertIsNot(a.in_space, b.in_space)
                self.assertIs(c.in_space, b.in_space)
                self.assertTrue(all(bot.host is b and bot.crew.lead is b for bot in self.squad.here))
                self.assertEqual({*b.others.there(self.now)} & {bot.avatar_id for bot in self.squad.here}, {bot.avatar_id for bot in self.squad.here})
                for _ in range(1500):
                    self.now += 0.1
                    b.last_seen = self.now
                    b.strikes.ironbar.tick(self.now)
                    b.crew.bots.tick(self.now)
                self.assertNotIn(a, self.match.here())
                self.assertGreater(sum(self.match.game.points.values()), sum(before.values()))
                self.match.game.over = True
                self.match.scored({})
                self.assertTrue(any(call[0] == "Dungeon.Succeed" for call in b.calls))
                self.assertFalse(any(call[0] == "Dungeon.Succeed" for call in a.calls))
                self.a = self.player("1")  # for the next one
                self.a.settled, self.a.landed, self.a.others.place, self.bar = True, True, lambda bot, speed: None, self.a.strikes.ironbar

    def later(self, name="3", mates=()):
        """Somebody who comes into the match that runs already (Strikes.bring)."""
        c = self.player(name)
        c.crew.host, c.crew.waiting, c.strikes.lead = self.a, None, self.a.strikes
        c.settled, c.landed, c.others.place, c.last_seen = True, True, lambda bot, speed: None, self.now
        self.a.crew.guests.append(c)
        self.players.append(c)
        c.strikes.fireteam.mates = lambda: [*mates]
        self.bar.welcome(c)
        return c

    def test_somebody_comes_later(self):
        """A bot makes room for him, in the team with fewer players."""
        for gameplay, place, each in (CLONES, 400120, 6), (TAG, 400221, 1):
            with self.subTest(gameplay):
                b = self.two(gameplay, place)
                self.go(10)
                bots_before, sides = [*self.squad.here], [self.match.side(one) for one in (self.a, b)]
                c = self.later()
                self.assertEqual([self.match.side(one) for one in (self.a, b)], sides)
                self.assertEqual({len(team) for team in self.match.team.values()}, {each})
                (gone,) = [bot for bot in bots_before if bot not in self.squad.here]
                self.assertNotIn(gone, self.match.count)
                self.assertNotIn(gone.avatar_id, c.others.there(self.now))
                self.assertIn(c, self.match.here())
                self.assertFalse(c.others.pvp.over)
                if each == 1:
                    self.assertNotIn(self.match.side(c), sides)
                self.go(400)  # and it goes on to its end
                self.assertTrue(self.match.over)
                self.assertTrue(any(call[0] == "Dungeon.Succeed" for call in c.calls))
                self.bar.leave()
                self.a.crew.bots.leave()
                self.a.crew.guests = []

    def test_a_friend_comes_into_the_team_of_his_fireteam(self):
        b = self.two(CLONES, 400120)
        d = self.later("4")
        c = self.later(mates=[d])
        self.assertEqual(self.match.side(c), self.match.side(d))
        self.assertEqual({len(team) for team in self.match.team.values()}, {6})
        self.assertIsNotNone(self.match.side(b))

    def test_who_comes_back_has_his_numbers(self):
        b = self.two(CLONES, 400120)
        self.match.count[b]["kill"] = 4
        self.a.crew.guests.remove(b)
        b.others.pvp.leave()
        self.go(1)
        self.assertNotIn(b, self.match.here())
        self.a.crew.guests.append(b)
        self.bar.welcome(b)
        self.assertEqual(self.match.count[b]["kill"], 4)
        self.assertEqual(sum(team.count(b) for team in self.match.team.values()), 1)
        self.assertIn(b, self.match.here())

    def test_a_lost_connection(self):
        """Who logs in again gets his old place, also in Control, and also if he was alone with bots."""
        for alone in True, False:
            with self.subTest(alone=alone):
                a = self.a
                b = None if alone else self.two()
                if alone:
                    a.crew.guests, self.players, a.crew.bots.wanted = [], [a], 11
                    self.start()
                a.strikes.data, a.dungeon, a.arrived = b"data", 400201, True
                lost = a if alone else b
                lost.avatar["roleid"], side = "77", self.match.side(lost)
                self.match.seats = {"77": (lost, side)}
                self.match.count[lost]["kill"] = 3
                self.players = [] if alone else [a]
                if alone:
                    self.now += 16
                    self.assertTrue(a.crew.silent(self.now))
                    a.crew.abandon()
                    self.assertFalse(a.crew.finished)
                else:
                    b.crew.leave()
                self.go(5)
                self.assertFalse(self.match.over)
                c = self.player("9")
                c.avatar["roleid"], c.crew.host, c.dungeon, c.settled, c.arrived = "77", None, None, True, True
                a.proto.sessions = {1: a, 2: c}
                c.proto, came = a.proto, []
                with patch.object(a.strikes, "bring", came.append):
                    c.strikes.tick(self.now)  # in Haven, where nothing else of a strike runs
                    c.strikes.tick(self.now)  # in Haven, where nothing else of a strike runs
                self.assertEqual(came, [c])  # once
                c.crew.host, c.strikes.lead, c.landed, c.others.place, c.last_seen = a, a.strikes, True, lambda bot, speed: None, self.now
                a.crew.guests.append(c)
                self.bar.welcome(c)
                self.assertEqual((self.match.side(c), self.match.count[c]["kill"]), (side, 3))
                self.assertNotIn(lost, self.match.count)
                self.assertEqual([len([one for one in self.match.everybody() if self.match.side(one) == camp]) for camp in self.match.camps], [6, 6])
                c.strikes.ironbar.give_up()  # by the door
                self.assertNotIn("77", self.match.seats)
                a.crew.guests = []
                if alone:
                    self.assertTrue(a.crew.finished)
                self.bar.leave()
                a.crew.bots.leave()
                self.a = self.player("1")
                self.a.crew.host, self.a.settled, self.a.landed, self.a.others.place, self.bar = None, True, True, lambda bot, speed: None, self.a.strikes.ironbar

    def test_a_kept_place_is_not_for_ever(self):
        self.start()
        self.a.dungeon, self.a.arrived = 400201, True
        self.a.crew.abandon()
        self.assertFalse(self.a.crew.finished)
        self.a.last_seen -= crew.KEPT
        self.assertTrue(self.a.crew.finished)

    def test_who_looks_for_it_goes_into_the_one_that_runs(self):
        for gameplay, place, may in (CLONES, 400120, True), (CONTROL, 400201, False):
            for friend in True, False:
                with self.subTest(gameplay, friend=friend):
                    self.two(gameplay, place)
                    host, c = self.a, self.player("3")
                    c.crew.host, c.dungeon, c.arrived = None, None, True
                    host.strikes.data, host.arrived, host.position = b"data", True, (0.0, 0.0, 0.0)
                    c.strikes.fireteam.mates = lambda: [host] if friend else []
                    c.conditions.locks.why = lambda *args: None
                    came = []
                    with patch.dict(matches.social.sessions, {b"a": host, b"c": c}, clear=True), patch.object(host.strikes, "bring", came.append), \
                            patch.object(c.strikes, "mates", lambda *args: []):
                        c.strikes.match(gameplay)
                        self.assertEqual(came, [c] if may else [])
                        self.assertEqual(c.strikes.plan is None, may)  # else he looks for one of his own
                    self.bar.leave()
                    host.crew.bots.leave()
                    host.crew.guests = []

    def test_which_matches_let_somebody_in(self):
        for gameplay, place, may in (CONTROL, 400201, False), (CLONES, 400120, True):
            with self.subTest(gameplay):
                self.two(gameplay, place)
                strike = self.a.strikes
                strike.data, strike.over, strike.done, self.a.arrived, self.a.position = b"data", False, False, True, (0.0, 0.0, 0.0)
                self.assertEqual(strike.open(), may)
                self.match.over = True
                self.assertFalse(strike.open())
                self.bar.leave()
                self.a.crew.bots.leave()
                self.a.crew.guests = []

    def test_somebody_who_has_just_logged_in(self):
        """He has no place yet when he goes into the first one, so no `dungeon` either."""
        fresh = gate.GateSession(self.proto, ("127.0.0.1", 1), bytes(6))
        self.assertFalse(hasattr(fresh, "dungeon"))
        self.assertIsNone(fresh.strikes.ironbar.heir())
        fresh.crew.leave()

    def test_nobody_is_there_to_go_on(self):
        self.start()
        self.assertIsNone(self.bar.heir())
        b = self.player("2")
        b.crew.host, self.a.crew.guests, b.settled = self.a, [b], True
        self.assertIs(self.bar.heir(), b)
        b.last_seen = self.now - 60
        self.assertIsNone(self.bar.heir())

    def test_the_clones(self):
        self.start(CLONES, 400120)
        hero = medley.hero(400120)
        self.assertEqual({bot.others.public["Role_roleID"] for bot in self.squad.here}, {hero})
        self.assertEqual({bot.others.public["charid"] for bot in self.squad.here}, {characters.everybody()[hero]["charid"]})
        bot = self.squad.here[0]
        self.match.rules.add(bot, 1.0)
        life = dict(bot.combat.life)
        self.now += 5
        bot.others.pvp.hurt(next(one for one in self.squad.here if one.others.pvp.camp != bot.others.pvp.camp), 5.0, "aw16t01", False)
        self.assertEqual(bot.combat.life, life)  # his overshield has caught it

    def test_somebody_else_after_each_death(self):
        self.a.crew.bots.wanted = 5
        self.start(TAG, 400221)
        self.assertEqual([len(team) for team in self.match.team.values()], [1] * 6)
        bot, by = self.squad.here[:2]
        self.a.others.shown = {one.avatar_id: one for one in self.squad.here}
        before = bot.characters.role
        self.now += 5
        with patch.object(pvpbots.Squad, "fight", lambda *args: None):
            bot.others.pvp.hurt(by, 5000.0, "aw16t01", False)
            self.go(medley.CHANGES + 0.5)
        self.assertTrue(bot.combat.dead)
        self.assertNotEqual(bot.characters.role, before)
        self.assertEqual(self.a.props[bot.avatar_id]["Role_roleID"], bot.characters.role)

    def test_who_is_wanted(self):
        self.a.crew.bots.wanted = 5
        self.start(TAG, 400221)
        bot = self.squad.here[0]
        self.match.game.points[bot.others.pvp.camp] = 3
        self.match.rules.half = self.now
        self.match.rules.hunt()
        self.assertIs(self.match.rules.wanted, bot)
        self.assertGreater(bot.traits.pace, 1)
        self.assertGreater(bot.overshield.now, 0)
        self.match.rules.clear(bot)
        self.assertEqual((bot.traits.pace, bot.overshield.now), (1, 0))

    def test_a_bot_and_the_player(self):
        self.start()
        foe = next(bot for bot in self.squad.here if bot.others.pvp.camp != self.a.others.pvp.camp)
        mate = next(bot for bot in self.squad.here if bot.others.pvp.camp == self.a.others.pvp.camp)
        self.a.others.shown = {bot.avatar_id: bot for bot in self.squad.here}
        self.assertIs(self.a.others.pvp.rival(foe.avatar_id), foe)
        self.assertIsNone(self.a.others.pvp.rival(mate.avatar_id))
        for bot in self.squad.here:
            bot.position = (0.0, 900.0, 0.0)
        foe.position = self.a.position = tuple(ironbar.births(400201)[0][0])  # on the ground, not in the air
        with patch.object(pvpbots, "HITS", 1.0), patch.object(pvpbots.Squad, "go", lambda *args: None):
            full = sum(self.a.combat.life.values())
            self.go(3)
            self.assertLess(sum(self.a.combat.life.values()), full)
            self.go(30)
        self.assertTrue(self.a.combat.dead)
        self.assertEqual((self.match.count[self.a]["dead"], self.match.count[foe]["kill"]), (1, 1))
        self.a.combat.dead = False
        self.now += 5
        foe.others.pvp.hurt(self.a, 5000.0, "aw16t01", False)
        self.assertTrue(foe.combat.dead)
        self.assertEqual(self.match.count[self.a]["kill"], 1)
        self.a.others.pvp.over = True
        self.go(pvpbots.BACK + 0.5)
        self.assertFalse(foe.combat.dead)
        self.assertEqual(foe.combat.life, foe.combat.full)

    def test_a_dead_mate_has_a_place(self):
        """Without it the client says KeyError 'position'."""
        self.start()
        dead, by = self.squad.here[:2]
        self.match.killed(dead, by, "aw16t01", False)
        news = [call[1] for call in self.a.calls if call[0] == "Dungeon.SyncKillInfo"][-1]
        self.assertEqual(news["position"], [*dead.position])

    def test_they_do_not_stand_in_each_other(self):
        self.start()
        spot, those = tuple(ironbar.births(400201)[0][0]), self.squad.here[:4]
        for bot in those:
            bot.position = spot
        for _ in range(30):
            for number, bot in enumerate(those):
                self.squad.aside(bot, number, 0.1)
        self.assertGreater(min(math.dist(a.position, b.position) for a in those for b in those if a is not b), 1.0)
        self.assertLess(max(math.dist(bot.position, spot) for bot in those), 5.0)

    def test_no_standing_target(self):
        """Between two bursts he runs aside, and is back in time for the next one."""
        self.start()
        bot = self.squad.here[0]
        whom = next(one for one in self.squad.here if self.match.side(one) != self.match.side(bot))
        def fired(walked=range(-8, 9), **more):
            self.squad.ground.heights = {(x, z): 0.0 for x in walked for z in range(-2, 25)}
            bot.position, whom.position, bot.whom, bot.goal, bot.route, bot.to = (0.0, 0.0, 0.0), (0.0, 0.0, 20.0), whom, None, [], None
            self.squad.then = self.now
            bot.shots, bot.fired, bot.again = 0, self.now, self.now + 1.5
            for name, value in more.items():
                setattr(bot, name, value)
            for _ in range(14):
                self.now += 0.1
                self.squad.then = self.now
                self.squad.dodge(bot, 0.1)
            return abs(bot.position[0])
        self.assertGreater(fired(), 1.5)
        self.assertLess(abs(bot.position[0]), 5.0)
        self.assertLess(abs(bot.position[2]), 0.1)
        self.assertFalse(self.squad.dodge(bot, 0.1))  # once after each burst
        self.assertEqual(fired(shots=3), 0.0)  # not while he shoots
        self.assertLess(fired(walked=[0]), 0.6)  # nobody has walked there: it may be a wall
        self.assertGreater(abs(bot.position[2]), 1.5)  # so along the way that is known
        self.squad.trod.heights.clear()
        self.assertEqual(fired(walked=[]) or bot.position[2], 0.0)  # nothing is known at all
        self.squad.trod.learn((-8.0, 0.0, 0.0), (8.0, 0.0, 0.0), 1)  # but bots were there, and he is near
        whom_near = types.SimpleNamespace(position=(0.0, 0.0, 9.0))
        self.assertGreater(fired(walked=[], whom=whom_near), 1.0)
        self.assertEqual(fired(walked=[]), 0.0)  # too far to know that he goes on seeing him
        self.squad.trod.heights.clear()
        self.assertEqual(fired(walked=range(-8, 2)) and bot.position[0] < 0, True)  # to the side that is free
        self.assertLessEqual(fired(goal="zone", spot=(0.0, 0.0, 0.0)), pvpbots.WIDE)  # he stays in his zone

    def test_nobody_stops_in_the_air(self):
        self.start()
        bot = self.squad.here[0]
        bot.position, bot.route, bot.spot = (500.0, 5.0, 0.0), [(520.0, 10.0, 0.0)], (520.0, 10.0, 0.0)
        self.assertFalse(self.squad.firm(bot))  # half way up
        self.squad.ground.heights[500, 0] = 5.0  # a player was there
        self.assertTrue(self.squad.firm(bot))
        self.squad.ground.heights.clear()
        bot.route = [(520.0, 5.2, 0.0)]
        self.assertTrue(self.squad.firm(bot))
        self.squad.ground.heights.update({(501, 0): 4.0, (500, 0): 4.0})  # he takes the height of the ground
        bot.thinks = math.inf
        self.squad.go(bot, self.now, 0.1)
        self.assertEqual(bot.position[1], 4.0)

    def test_the_net_goes_everywhere(self):
        for place in 400101, 400201:
            links = pvpbots.net(place)
            self.assertGreater(len(links), 15)
            for (one, _), (two, _) in [ironbar.ends(place)]:
                way = pvpbots.along(place, one, two)
                self.assertEqual(way[-1], tuple(two))
                self.assertGreater(len(way), 3)
                self.assertLess(max(math.dist(a, b) for a, b in zip(way, way[1:])), 70.0)
        self.assertEqual(pvpbots.along(1, (0.0, 0.0, 0.0), (1.0, 2.0, 3.0)), [(1.0, 2.0, 3.0)])  # nothing known

    def test_the_next_match_knows_the_ways(self):
        self.start()
        self.assertFalse(self.squad.ground.heights)
        for step in range(10):
            self.a.position = (500.0 + step, 1.5, 0.0)
            self.squad.learn([self.a])
        self.match.finish()
        self.assertTrue(pvpbots.known(400201).knows((500.0, 1.5, 0.0), (509.0, 1.5, 0.0)))
        self.assertFalse(pvpbots.known(400101).heights)

    def test_a_wall_in_between(self):
        self.start()
        a, b = self.squad.here[:2]
        a.position, b.position = (0.0, 0.0, 0.0), (0.0, 0.0, 20.0)
        self.assertFalse(self.squad.sees(a, b))
        self.squad.ground.learn((0.0, 0.0, 0.0), (0.0, 0.0, 20.0), 1)
        self.assertTrue(self.squad.sees(a, b))
        b.position = (0.0, 0.0, 6.0)
        self.assertTrue(self.squad.sees(a, b))

    def test_he_goes_where_a_player_has_walked(self):
        self.start()
        for spot in [(500.0 + step, 0.0, 0.0) for step in range(10)] + [(509.0, 0.0, float(step)) for step in range(10)]:
            self.a.position = spot
            self.squad.learn([self.a])
        way = self.squad.ground.way((500.0, 0.0, 0.0), (509.0, 0.0, 9.0))
        self.assertGreater(len(way), 1)  # around the corner
        self.assertLess(min(math.dist(step, (509.0, 0.0, 0.0)) for step in way), 3.0)


for name in [name for name in dir(test_ironbar.IronBar) if name.startswith("test_") and name not in vars(Match)]:
    setattr(Match, name, None)  # those are for players only


if __name__ == "__main__":
    unittest.main()
