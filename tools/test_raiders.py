"""Bots in Shifting Gates (server/raiders.py) without the game: python -I tools/test_raiders.py. Needs your own runtime/tables and runtime/levels, see
simfight.py."""
import math
import os
import random
import sys
import time
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import test_rivals  # noqa: E402
import contracts  # noqa: E402
import enemies  # noqa: E402
import matches  # noqa: E402
import missions  # noqa: E402
import raiders  # noqa: E402
import rivals  # noqa: E402
import surprises  # noqa: E402
import trove  # noqa: E402

GATES, TUTORIAL, MAP = test_rivals.GATES, test_rivals.TUTORIAL, test_rivals.MAP


@unittest.skipUnless(missions.script(MAP) and trove.enemies(), "needs the level scripts of Shifting Gates")
class Raiders(unittest.TestCase):
    setUp_, player = test_rivals.Rivals.setUp, test_rivals.Rivals.player

    def setUp(self):
        self.setUp_()
        random.seed(3)

    def match(self, players=1):
        self.players = [self.player(aid) for aid in "123456"[:players]]
        self.gates = rivals.Match(GATES, self.players, rivals.bots(GATES, players))
        self.gates.event = surprises.STREAM
        self.squad = self.gates.squad
        for one in self.players:
            one.dungeon, one.spaceno, one.strikes.gameplay = MAP, 4901, GATES
            one.trove.match, one.trove.map, one.trove.data = self.gates, MAP, b"data"
            one.landed, one.fired, one.offline = True, -9.0, False
            one.others.shown, one.combat.life = {}, {}
            one.combat.grow()
            one.others.pvp.enter(self.gates.camps[one], self.gates.killed, fair=False)
            one.others.place = lambda bot, speed: None
        self.squad.line_up(*trove.start(MAP))
        for one in self.players:
            one.position = trove.start(MAP)[0]
        self.gates.ends = self.now + 1e9 + trove.PLAY
        return self.gates

    def go(self, seconds, step=0.1):
        for _ in range(round(seconds / step)):
            self.now += step
            for one in self.players:
                one.last_seen = self.now
                one.others.shown = {bot.avatar_id: bot for bot in self.squad.seen(one)}
            self.squad.tick(self.now)

    def enters(self, one, way):
        one.trove.sector, (one.position, _) = way[0], trove.born(MAP, "出生点" + way)

    def test_six_full_teams(self):
        match = self.match()
        self.assertEqual([len(team) for team in match.teams.values()], [3] * 6)
        self.assertEqual(len({bot.avatar["name"] for bot in self.squad.here}), 17)
        self.assertEqual({bot.others.public["camp"] for bot in self.squad.here}, {*match.teams})
        self.assertEqual((match.many, match.contest, match.members()), (False, True, self.players))

    def test_players_first(self):
        match = self.match(4)
        self.assertEqual((len(self.squad.here), [len(team) for team in match.teams.values()]), (14, [3] * 6))
        self.assertEqual(rivals.bots(TUTORIAL, 1), 0)

    def test_the_window_shows_them(self):
        one = self.player("1")
        party = matches.Party(one.strikes, [GATES])
        party.strike = GATES
        party.fill()
        self.assertEqual(len(party.bots), 17)

    def test_the_sectors(self):
        for sector in "ABC":
            groups, terminals, gates, spots = raiders.things(sector)
            self.assertGreater(len(groups), 5, sector)
            self.assertEqual(len(terminals), 3, sector)
            self.assertTrue(gates, sector)
            self.assertTrue(all(way[0] != sector for way in gates))
            links = raiders.net(sector)
            way = raiders.pvpbots.through(links, spots[0], spots[-1])
            self.assertEqual(way[-1], spots[-1])

    def test_a_whole_match(self):
        """All teams store Data, and nobody has more than he can carry."""
        match = self.match()
        a, = self.players
        self.go(1)
        self.assertEqual(len(self.squad.seen(a)), 17)  # at the tower
        self.enters(a, "A1")
        begun, sectors = time.perf_counter(), {}
        while self.now + 1e9 < match.ends:
            self.go(5)
            for bot in self.squad.here:
                self.assertLessEqual(bot.trove.carried, 200)
                sectors.setdefault(bot, set()).add(bot.trove.sector)
        print({camp: match.stored[camp] for camp in match.teams}, "beaten", sum(bot.trove.beaten for bot in self.squad.here),
              "deaths", sum(bot.strikes.deaths for bot in self.squad.here), f"{time.perf_counter() - begun:.1f} s for {trove.PLAY:.0f}")
        self.assertGreater(min(match.stored[camp] for camp in match.teams if camp != match.camps[a]), 50)
        self.assertTrue(any(len(those) > 2 for those in sectors.values()))
        self.assertEqual(sum(bot.trove.stored for bot in self.squad.here), sum(match.stored.values()))
        self.assertEqual(self.squad.seen(a), [])

    def test_mates_come_along(self):
        match = self.match()
        a, = self.players
        mates = [bot for bot in self.squad.here if match.camps[bot] == match.camps[a]]
        self.go(12)
        self.assertEqual([bot.trove.sector for bot in mates], [None, None])  # they wait for him
        self.enters(a, "B1")
        self.go(1)
        self.assertEqual([bot.trove.sector for bot in mates], ["B", "B"])
        self.enters(a, "C2")
        self.go(7)
        self.assertEqual([bot.trove.sector for bot in mates], ["C", "C"])
        self.go(20)
        for bot in mates:
            self.assertLess(math.dist(bot.position, a.position), 80.0)

    def rival(self, a):
        """One next to the player, who does nothing by himself."""
        bot = next(bot for bot in self.squad.here if self.gates.camps[bot] != self.gates.camps[a])
        self.squad.here = [bot]
        self.enters(a, "A1")
        bot.trove.sector = "A"
        x, y, z = a.position
        bot.put((x + 6.0, y, z), 0.0)
        a.others.shown = {bot.avatar_id: bot}
        return bot

    def test_a_player_defeats_one(self):
        match = self.match()
        a, = self.players
        bot = self.rival(a)
        bot.trove.carried = 40
        self.assertIs(a.others.pvp.rival(bot.avatar_id), bot)
        self.now += 1
        bot.others.pvp.hurt(a, 1e6, "aw01c02", False)
        self.assertTrue(bot.combat.dead)
        self.assertEqual((a.trove.beaten, bot.trove.carried), (1, 15))
        self.assertEqual(sum(trove.DATA[item] for item in a.rewards.ground.values()), 25)
        self.assertEqual(len(match.lying()), len(a.rewards.ground))
        self.go(6)
        self.assertFalse(bot.combat.dead)
        self.assertGreater(math.dist(bot.position, a.position), 20.0)

    def test_echoes(self):
        """Proliferating Echoes: all of it, half as much again."""
        match = self.match()
        match.event = surprises.ECHOES
        a, = self.players
        pair = self.squad.here[-2:]
        bot = self.rival(a)
        bot.trove.carried, a.trove.carried = 41, 60
        self.now += 1
        bot.others.pvp.hurt(a, 1e6, "aw01c02", False)
        self.assertEqual((bot.trove.carried, sum(trove.DATA[item] for item in a.rewards.ground.values())), (0, 61))
        with patch.object(a.trove, "drop") as drop:
            a.trove.fallen()
        self.assertEqual((a.trove.carried, drop.call_args.args[0]), (0, 90))
        one, other = self.squad.here[:] = pair
        one.trove.sector = other.trove.sector = next(sector for sector in "ABC" if sector != a.trove.sector)
        one.trove.carried, other.trove.carried = 90, 0
        self.squad.fallen(one, other)  # nobody sees it: the other one has it, but no more than one can carry
        self.assertEqual((one.trove.carried, other.trove.carried), (0, trove.MOST))

    def test_close_range_support(self):
        match = self.match()
        match.event = surprises.CLOSE
        a, = self.players
        self.enters(a, "A1")
        mate, stranger = (next(bot for bot in self.squad.here if (match.camps[bot] == match.camps[a]) is same) for same in (True, False))
        full, bots_full = dict(a.combat.full), dict(mate.combat.full)
        for bot in (mate, stranger):
            bot.trove.sector, bot.position = "A", tuple(a.position)

        def look():
            for one in (a, mate, stranger):
                close = match.close(one)
                (one.trove if one is a else one).support(close)
            return a.trove.close, mate.trove.close, stranger.trove.close

        a.combat.life["shield"] = full["shield"] / 2
        self.assertEqual(look(), (True, True, False))
        self.assertAlmostEqual(a.combat.full["shield"], 1.5 * full["shield"])
        self.assertAlmostEqual(a.combat.life["shield"], 0.75 * full["shield"])  # as full as before
        self.assertEqual(a.combat.full["hp"], full["hp"])
        self.assertAlmostEqual(mate.combat.full["shield"], 1.5 * bots_full["shield"])
        before = sum(stranger.combat.life.values())
        self.now += 1
        a.others.pvp.deal(stranger, 10.0, False, "aw01c02", {})
        near = before - sum(stranger.combat.life.values())
        x, y, z = a.position
        mate.position = x + 15.5, y, z
        self.assertEqual(look(), (False, False, False))
        self.assertEqual((a.combat.full, mate.combat.full), (full, bots_full))
        self.assertAlmostEqual(a.combat.life["shield"], full["shield"] / 2)
        before = sum(stranger.combat.life.values())
        self.now += 1
        a.others.pvp.deal(stranger, 10.0, False, "aw01c02", {})
        self.assertAlmostEqual(near / (before - sum(stranger.combat.life.values())), 1.1)
        mate.position = x + 14.5, y, z
        self.assertEqual(look(), (True, True, False))
        mate.combat.dead = True
        self.assertEqual(look(), (False, False, False))
        mate.combat.dead = False
        look()
        a.trove.leave()  # nothing stays
        self.assertEqual((a.trove.close, a.combat.full), (False, full))

    def test_one_shoots_at_a_player(self):
        self.match()
        a, = self.players
        bot = self.rival(a)
        full, a.trove.carried, a.reads = sum(a.combat.life.values()), 30, 0.0
        self.go(4)
        self.assertLess(sum(a.combat.life.values()), full)
        self.assertIn("SkillLite.HandleTotalSkillLiteEventFromRPC", {name for name, *_ in a.calls})
        with patch.object(a.combat, "die", lambda *args: (setattr(a.combat, "dead", True), a.trove.fallen())):
            self.go(60)
        self.assertTrue(a.combat.dead)
        self.assertEqual((bot.trove.beaten, a.trove.carried), (1, 5))

    def test_detector_crowd(self):
        match = self.match()
        a, = self.players
        self.enters(a, "A1")
        a.last_seen = self.now
        others = [bot for bot in self.squad.here if match.camps[bot] != match.camps[a]][:3]
        mate = next(bot for bot in self.squad.here if match.camps[bot] == match.camps[a])
        with patch.object(a.trove.detector, "spots", return_value=[list(a.position)]):
            for bot in [*others, mate]:
                bot.trove.sector = "A"
                bot.put(a.position, 0.0)
                self.squad.think(bot, self.now)
            self.assertEqual([bot.errand[0] == "detector" for bot in others], [True, True, False])
            others[0].errand = None
            self.squad.think(mate, self.now)
            self.assertNotEqual(mate.errand[0], "detector")

    def test_helpers(self):
        match = self.match()
        a, = self.players
        a.last_seen = self.now
        mate, other = [bot for bot in self.squad.here if match.camps[bot] == match.camps[a]]
        rival = self.rival(a)
        self.squad.here.extend([mate, other])
        mate.trove.sector = other.trove.sector = "A"
        a.made = {}
        a.create_in_space = lambda cls, props, pos, **more: test_rivals.Rivals.make(self, a, cls, props, pos)
        a.remove_entity = a.list_append = a.list_pop = lambda *args: None
        drops = []
        a.trove.guard = lambda *args: None
        a.trove.drop = lambda count, spot: drops.append(count)
        for kind in ("chest", "spheres"):
            with self.subTest(kind=kind):
                plan = next(p for side in contracts.quests("A").values() for p in side if p["kind"] == kind)
                quest = contracts.Quest(a.trove, "A", plan)
                a.trove.quests.now["test"] = quest
                self.assertFalse(list(self.squad.errands(mate)))
                quest.begin()
                drops.clear()
                while quest.parts:
                    eid, key = next(iter(quest.parts.items()))
                    a.position = quest.spot(key)
                    for bot in (mate, other):
                        bot.put(a.position, 0.0)
                        bot.errand = None
                    self.assertFalse(list(self.squad.errands(rival)))
                    quest.deed.started_by = rival.trove.camp
                    self.assertFalse(list(self.squad.errands(mate)))
                    quest.deed.started_by = mate.trove.camp
                    a.position = (a.position[0] + 100, *a.position[1:])
                    self.assertNotIn((quest, eid), self.squad.errands(mate))
                    a.position = quest.spot(key)
                    self.squad.think(mate, self.now)
                    self.assertEqual(mate.errand, ("help", (quest, eid)))
                    self.squad.think(other, self.now)
                    self.assertNotEqual(mate.errand, other.errand)
                    self.squad.go(mate, self.now, 0.2)
                    self.squad.go(mate, self.now, 0.2)
                    self.assertIn(key, quest.deed.left)
                    self.squad.go(mate, self.now + 3, 0.2)
                    self.assertNotIn(key, quest.deed.left)
                    before = list(drops)
                    self.squad.done(other, "help", (quest, eid), self.now + 4)
                    self.assertEqual(drops, before)
                self.assertIs(quest.deed.by, mate)
                self.assertTrue(drops)

    def test_point(self):
        match = self.match()
        a, = self.players
        a.last_seen = self.now
        mate = next(bot for bot in self.squad.here if match.camps[bot] == match.camps[a])
        rival = self.rival(a)
        self.squad.here.append(mate)
        mate.trove.sector = "A"
        plan = next((p for side in contracts.quests("A").values() for p in side if p["kind"] == "point" and len(p["parts"]) == 1), None)
        if not plan:
            self.skipTest("No point in sector A")
        a.made = {}
        a.create_in_space = lambda cls, props, pos, **more: test_rivals.Rivals.make(self, a, cls, props, pos)
        a.remove_entity = a.list_append = a.list_pop = lambda *args: None
        a.trove.guard = a.trove.drop = lambda *args: None
        quest = contracts.Quest(a.trove, "A", dict(plan, golden=True))
        quest.begin()
        a.trove.quests.now["test"] = quest
        point, = quest.points.values()
        a.position = point.spot
        rival.put((a.position[0] + 10, *a.position[1:]), 0.0)
        self.squad.think(rival, self.now)
        self.assertEqual(rival.errand, ("point", point.spot))
        mate.put(a.position, 0.0)
        rival.put(a.position, 0.0)
        self.assertEqual(point.crew.standing(), [])
        rival.combat.dead = True
        self.assertEqual(point.crew.standing(), [a, mate])
        mate.trove.sector = "B"
        self.assertEqual(point.crew.standing(), [a])
        a.position = (10000, 0, 0)
        rival.combat.dead = False
        rival.combat.life["shield"] = 0
        self.assertEqual(point.crew.standing(), [rival])
        quest.tick(self.now)
        quest.tick(self.now + contracts.HOLD + 1)
        self.assertIs(quest.deed.by, rival)
        self.assertFalse(list(self.squad.points(rival, None)))
        self.assertEqual(rival.combat.life["shield"], rival.combat.full["shield"])

    def test_detector(self):
        match = self.match()
        a, = self.players
        bot = self.rival(a)
        a.combat.dead, a.last_seen = True, self.now
        squad, detector = self.squad, a.trove.detector
        x, y, z = bot.position
        site = (x + 40, y, z)
        with patch.object(detector, "spots", return_value=[site]) as spots:
            squad.think(bot, self.now)
            self.assertEqual(bot.errand, ("detector", site))
            spots.return_value = []
            squad.go(bot, self.now, 0.1)
            self.assertNotEqual(bot.errand[0], "detector")
            spots.return_value = [site]
            bot.put(site, 0.0)
            squad.think(bot, self.now)
            self.assertEqual(bot.errand, ("detector", site))
            self.go(2)
            self.assertEqual(bot.trove.carried, 0)
            a.trove.drop(1, site)
            self.go(3)
            self.assertEqual(bot.trove.carried, 0)
            self.go(4)
            self.assertEqual(bot.trove.carried, 1)
            self.assertFalse(match.lying())
            bot.trove.carried = bot.limit
            squad.think(bot, self.now)
            self.assertEqual(bot.errand[0], "store")

    def test_one_takes_data(self):
        match = self.match()
        a, = self.players
        bot = self.rival(a)
        a.combat.dead = True  # so that they do not fight
        a.trove.drop(10, (bot.position[0] + 5.0, bot.position[1], bot.position[2]))
        self.go(trove.PLAY / 20)
        self.assertGreaterEqual(bot.trove.carried + bot.trove.stored, 10)
        self.assertFalse(a.rewards.ground or match.lying())

    def test_enemies_go_for_him(self):
        """An enemy chooses between the player and a bot next to him. Its shots hurt the bot, and some of his Data lies there when it has killed him."""
        self.match()
        a, = self.players
        bot = self.rival(a)
        bot.others.pvp.over, a.enemies.groups = True, []
        bot.position = a.position[0] + 3.0, *a.position[1:]
        group = a.trove.come("test", "trove", [trove.who("fallen", False)[0]], [a.position[0] + 8.0, a.position[1], a.position[2] + 8.0], 0.0)
        enemy, = group.members
        group.alert, enemy.sees, voice, chosen = True, enemies.IN_SIGHT, a.crew.bots, set()
        for _ in range(200):
            self.now += 9.0
            voice.lures(self.now)
            chosen.add(a.enemies.target(enemy))
        self.assertEqual(chosen, {a, bot})
        while voice.bait(enemy) is not bot:
            self.now += 9.0
            voice.lures(self.now)
        self.now += 5.0
        bot.trove.carried, bot.combat.hurt = 40, 0.0
        for _ in range(100):
            voice.shot_at(enemy, 200.0)
            self.now += 2.0
            a.last_seen = self.now
            voice.lures(self.now)
            enemy.bait = bot
            if bot.combat.dead:
                break
        self.assertTrue(bot.combat.dead)
        self.assertEqual(bot.trove.carried, 40 - trove.LOST)
        self.assertEqual(sum(trove.DATA[item] for item, *_ in self.gates.spots.values()), trove.LOST)
        self.assertIsNone(voice.bait(enemy))
        bot.trove.sector = "B"
        self.assertEqual(voice.there, [])

    def test_the_first_player_goes(self):
        """Nobody is the host here: the match goes on for the others, with all bots, and those of his fireteam play for themselves."""
        match = self.match(2)
        a, b = self.players
        self.enters(a, "A1")
        self.enters(b, "B1")
        self.go(20)
        a.trove.leave()  # as in gate.enter_space, by the door or for another activity
        self.assertEqual(match.members(), [b])
        self.players, before = [b], sum(match.stored.values())
        self.go(200)
        self.assertGreater(sum(match.stored.values()), before)
        self.assertEqual(len(self.squad.here), 16)
        self.assertTrue(all(bot.host is b for bot in self.squad.here))
        mates = [bot for bot in self.squad.here if match.camps[bot] == match.camps[a]]
        self.assertTrue(sum(bot.trove.stored + bot.trove.carried for bot in mates))
        self.assertTrue(any(bot.trove.sector == "B" for bot in b.others.there(self.now).values() if getattr(bot, "bot", False)))

    def test_the_result(self):
        match = self.match()
        a, = self.players
        a.trove.match = match
        with patch.object(type(a.strikes), "game", a.trove):
            a.characters.equips.setdefault(a.characters.role, {})
            people = a.strikes.players()
            self.assertEqual(len(people), 18)
            self.assertEqual({one.player()["camp"] for one in people}, {*match.teams})
            for one in people:
                self.assertIn("isRobot", one.numbers())
                self.assertEqual((one.player()["id"], one.player()["inSpace"]), (one.session.avatar_id.decode(), True))  # else the client shows nobody
            self.assertIn(a.strikes.best(), people)


if __name__ == "__main__":
    unittest.main()
