"""The last fight of the Leviathan (server/leviathan.py) without the game: python -I tools/test_leviathan.py. Needs your own runtime/tables, see simfight.py."""
import math
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import leviathan  # noqa: E402
from leviathan import ARC, BRAZIERS, ENDGAME, FLANKS, KEY, LAST, LURKS, PLATFORMS, SEWER, SOLAR  # noqa: E402

AWAY = 884.0, -79.0, -1850.0  # on the ground, near nothing


class FairPlay(unittest.TestCase):
    def test_rules(self):
        for number in range(1, 5):
            self.assertIsNone(leviathan.fair_level(1090000 + number, 200900 + number))
            for mode in range(3):
                self.assertEqual(leviathan.fair_level(1090100 + 100 * mode + number, 200900 + 10 * mode + number), 80)
        self.assertIsNone(leviathan.fair_level(1090101, 200902))

    def test_visit(self):
        host, guest = simfight.session(), simfight.session()
        guest.crew.host = host
        host.strikes.gameplay = 1090101
        for player, level in ((host, 1), (guest, 100)):
            player.avatar["teamLevel"] = level
            player.set_props = Mock()
            player.dungeon = 200901
            player.combat.props()
            original = player.combat.full.copy()
            with patch.object(player.artifacts, "artifact_class", return_value={"addHp": 100, "addDefence": 100}):
                player.combat.arrive()
                self.assertEqual(player.combat.full, {"hp": 737, "shield": 1474})
                self.assertEqual((player.combat.defence, player.combat.skill), (542, 621))
                player.combat.life["hp"] = 100
                player.combat.grow()
                self.assertEqual(player.combat.life["hp"], 100)
                player.combat.arrive()
                self.assertEqual(player.combat.life["hp"], 100)
            player.dungeon = None
            player.combat.arrive()
            self.assertEqual(player.combat.full, original)
            self.assertEqual(player.avatar["teamLevel"], level)


class Buff(unittest.TestCase):
    def test_only_what_is_there_goes(self):
        """The client reports an error when it has to take away a buff that the player does not have."""
        session = simfight.session()
        session.set_attr = Mock()
        me, buff = session.avatar_id, session.leviathan.buff
        buff(me, 7, 0)
        session.set_attr.assert_not_called()
        buff(me, 7)
        session.leviathan.leave()  # another place: he still has it
        buff(me, 7, 0)
        self.assertEqual([call.args[2] for call in session.set_attr.call_args_list][2:], [None, None])
        buff(me, 7, 0)
        self.assertEqual(session.set_attr.call_count, 4)
        buff(b"enemy", 7, 0)  # whom somebody else of the team may have given it
        self.assertEqual(session.set_attr.call_count, 6)


class Prow(unittest.TestCase):
    def setUp(self):
        self.session = simfight.session()
        self.raid = self.session.leviathan
        self.raid.place = leviathan.GRAND_PROW
        self.raid.say, self.raid.burn = Mock(), Mock()
        self.session.remove_entity = Mock()

    def test_reveal(self):
        for place, duration in ((200901, 5), (200911, 9), (200921, 9), (200904, 9)):
            with self.subTest(place=place):
                self.raid.place = place
                self.raid.burn.reset_mock()
                self.assertEqual(sum(self.raid.remember()), duration)
                self.assertEqual(self.raid.burn.call_count, 12)

    def test_full_team(self):
        team = [self.session] + [simfight.session() for _ in range(5)]
        self.session.crew.guests = team[1:]
        spots = BRAZIERS[leviathan.PROW]
        for i, player in enumerate(team):
            player.avatar_id, player.position, player.arrived = str(i).encode(), AWAY, True
            player.leviathan.buff, player.leviathan.calm = Mock(), Mock()
        for i, player in enumerate(team):
            self.raid.crystals[b"drop"] = ARC, spots[i]
            if i:
                team[i - 1].position = spots[i]
                self.raid.take()
                self.assertIn(b"drop", self.raid.crystals)
            player.position = spots[i]
            self.raid.take()
            self.assertEqual(player.leviathan.held, ARC)
            self.raid.light([ARC] * 6)
            self.assertIsNone(player.leviathan.held)
        self.assertEqual(len(self.raid.lit), 6)
        self.assertEqual(len(self.raid.delivered), 6)
        self.raid.leave()
        self.assertFalse(self.raid.delivered)

    def test_short_team_and_normal(self):
        for place, guests in ((200901, 4), (200921, 5)):
            with self.subTest(place=place):
                self.raid.place = place
                self.session.crew.guests = [Mock(arrived=False) for _ in range(guests)]
                self.raid.delivered.add(self.session.avatar_id)
                self.raid.buff = Mock()
                self.session.position = AWAY
                self.raid.crystals[b"drop"] = ARC, AWAY
                self.raid.take()
                self.assertEqual(self.raid.held, ARC)
                self.raid.carry(None)


class Pass(unittest.TestCase):
    def setUp(self):
        self.host, self.guest = simfight.session(), simfight.session()
        host, guest = self.host, self.guest
        host.position, guest.position = (0, 0, 0), (6, 0, 0)
        host.crew.guests, guest.crew.host, guest.arrived = [guest], host, True
        host.create_in_space = Mock(side_effect=[b"first", b"second", b"third"])
        host.remove_entity, host.set_props = Mock(), Mock()
        self.hit = Mock(return_value=True)
        self.ball = host.leviathan.orb = leviathan.Fragment(host, ARC, host.position, self.hit)
        arm = patch.object(leviathan.strikes, "arm", return_value=1)
        disarm = patch.object(leviathan.strikes, "disarm")
        self.arm, self.disarm = arm.start(), disarm.start()
        self.addCleanup(arm.stop)
        self.addCleanup(disarm.stop)
        self.ball.take(host)

    def test_catch_and_throw(self):
        host, guest = self.host, self.guest
        host.cs_MissileEntity__CalibrationEntityPosition(b"first", [6, 1, 0])
        self.assertIs(self.ball.holder, guest)
        self.assertEqual(self.ball.eid, b"second")
        self.assertFalse(self.ball.flies)
        self.assertIs(self.arm.call_args.args[0], guest)
        self.assertIs(self.disarm.call_args.args[0], host)
        host.cs_MissileEntity__OnHitEnemy(b"first", "late", [6, 1, 0])
        self.hit.assert_not_called()
        guest.cs_MissileEntity__CalibrationEntityPosition(b"second", [10, 1, 0])
        guest.cs_MissileEntity__OnHitEnemy(b"second", "target", [11, 1, 0])
        self.hit.assert_called_once_with(b"target")

    def test_miss_or_dead_teammate(self):
        self.ball.fly([6, 5, 0])
        self.guest.combat.dead = True
        self.ball.fly([6, 1, 0])
        self.assertTrue(self.ball.flies)
        self.assertIs(self.ball.holder, self.host)
        self.ball.tick(math.inf)
        self.assertFalse(self.ball.flies)
        self.assertIsNone(self.ball.own)

    def test_too_close_to_thrower(self):
        self.guest.position = (1, 0, 0)
        self.ball.fly([1, 1, 0])
        self.assertTrue(self.ball.flies)
        self.assertEqual(self.ball.eid, b"first")


class Encounters(unittest.TestCase):
    def start(self, place):
        self.session = session = simfight.session()
        session.dungeon, session.position, session.arrived = place, AWAY, True
        self.made, numbers = {}, iter(range(1, 10 ** 6))

        def create(kind, props, spot, eid=None, **more):
            eid = eid or b"E%015d" % next(numbers)
            self.made[eid] = kind, tuple(spot)
            return eid

        def monster(prefab, position, yaw, *more, **props):
            eid = create(prefab, props, position)
            session.monsters[eid] = session.full[eid] = 100.0
            return eid

        session.create_in_space, session.create_monster, session.remove_entity = create, monster, lambda eid: self.made.pop(eid, None)
        session.parts_of = lambda eid: {}
        session.enemies.hunt, session.enemies.ground.learn = Mock(), Mock()
        session.strikes.won, session.strikes.lost, session.strikes.data = Mock(), Mock(), b"D" * 16
        self.raid = session.leviathan
        self.fell = []
        session.combat.fall = lambda *back: (self.fell.append(back), self.raid.fallen())
        make = self.raid.make

        def named(name, spot=None, **props):
            eid = make(name, spot, **props)
            self.made[eid] = name.rsplit("/", 1)[-1], self.made[eid][1]
            return eid
        self.raid.make = named
        self.raid.begin(b"D" * 16)
        self.run_for(1.5)

    def run_for(self, seconds, still=True):
        """still: the gaze does not matter here."""
        for _ in range(round(seconds / 0.2)):
            simfight.clock[0] += 0.2
            if still:
                self.raid.gaze = 0
            self.raid.tick(simfight.clock[0])

    def go(self, spot, seconds=1.0):
        self.session.position = tuple(spot)
        self.run_for(seconds)

    def there(self, name):
        return [spot for kind, spot in self.made.values() if name in kind]

    def test_cornered_charges(self):
        self.start(200903)
        self.hurt(0.5)
        raid, boss = self.raid, self.boss
        self.assertTrue(boss.immune)
        self.assertEqual(len({tuple(c.home) for c in raid.charges}), 6)
        stands = set(raid.stands)
        self.assertEqual(len(stands), 6)
        self.assertEqual([c.stand for c in raid.charges], raid.stands)
        self.assertCountEqual([c.element for c in raid.charges], list(leviathan.NAMES) * 2)

        def throw(charge):
            eid = charge.eid
            raid.use(eid)
            self.assertIs(raid.orb, charge)
            self.session.cs_MissileEntity__CalibrationEntityPosition(eid, list(boss.pos))
            for _ in range(2):
                self.session.cs_MissileEntity__OnHitEnemy(eid, boss.eid.decode(), list(boss.pos))

        with patch.object(leviathan.strikes, "arm", return_value=1), patch.object(leviathan.strikes, "disarm"):
            shield = raid.shield
            wrong = next(c for c in raid.charges if c.element != shield)
            throw(wrong)
            self.assertEqual(raid.shield, shield)
            self.assertEqual(len(raid.charges), 6)
            dropped = wrong.eid
            wrong.tick(math.inf)
            self.assertNotEqual(wrong.eid, dropped)
            for remaining in reversed(range(6)):
                self.assertTrue(boss.immune)
                throw(next(c for c in raid.charges if c.element == raid.shield))
                self.assertEqual(len(raid.charges), remaining)
        self.assertFalse(boss.immune)
        self.run_for(1)
        self.hurt(0)
        self.run_for(3)
        self.session.strikes.won.assert_called_once()
        self.assertFalse(raid.stands)
        self.assertTrue(stands.isdisjoint(self.made))

    def test_cornered_beast(self):
        for place in (200913, 200923):
            with self.subTest(place=place):
                self.start(place)
                self.hurt(0.5)
                self.assertFalse(self.raid.charges)
                self.assertFalse(self.raid.stands)
                self.assertTrue(self.boss.immune)
                dog, = self.session.enemies.alive(["beast"])
                self.session.monsters[dog.eid] = 0
                self.run_for(1)
                self.assertFalse(self.boss.immune)

    def layouts(self, part):
        places = {place for k in leviathan.combat.table("ActivityRuleData")
                  if (place := leviathan.dungeon(int(k))) and leviathan.part(place) == part}
        if not places:
            self.skipTest("Prepare the Leviathan first")
        return sorted(places)

    def test_all_prow_fires(self):
        for place in self.layouts(leviathan.PROW):
            with self.subTest(place=place):
                self.start(place)
                shown = {spot: element for element in leviathan.ELEMENTS
                         for spot in self.there(leviathan.NAMES[element] + "初火")}
                self.assertEqual(set(shown), set(BRAZIERS[leviathan.PROW]))
                self.run_for(leviathan.SHOWN + 1)
                self.clear()
                for _ in range(6):
                    if not self.raid.held:
                        self.go(next(iter(self.raid.crystals.values()))[1])
                    spot = next(p for p, element in shown.items() if element == self.raid.held)
                    del shown[spot]
                    self.go(spot)
                self.run_for(2.0)
                self.assertFalse(shown)
                self.session.strikes.won.assert_called_once_with()
                self.session.strikes.lost.assert_not_called()


    def test_all_narrow_shields(self):
        for place in self.layouts(leviathan.NARROW):
            with self.subTest(place=place):
                self.start(place)
                full = leviathan.GRAND_FULL if place == leviathan.GRAND_NARROW else leviathan.FULL
                self.assertEqual(len(self.raid.wards), 4)
                dropped = []
                self.session.rewards.lay = lambda item, spot: dropped.append(item)
                for eid, (_, element) in list(self.raid.wards.items()):
                    spot = leviathan.STANDS[element]
                    with patch("gifts.element", return_value=element):
                        for _ in range((full + leviathan.EACH - 1) // leviathan.EACH):
                            self.raid.killed(Mock(pos=spot), "rifle")
                    self.assertGreaterEqual(len(dropped), full)
                    while dropped:
                        item = dropped.pop()
                        self.assertEqual(leviathan.MOTES[item], element)
                        self.raid.pick(item)
                    self.go(spot)
                    self.assertEqual(self.raid.motes[element], 0)
                    self.assertEqual(self.raid.orb.element, element)
                    self.assertTrue(self.raid.strike(eid))
                    self.session.monsters[eid] = 0
                self.run_for(3)
                self.session.strikes.won.assert_called_once()
                self.session.strikes.lost.assert_not_called()

    def test_braziers(self):
        for place, full in ((200902, 20), (200912, 9), (200922, 9)):
            with self.subTest(place=place):
                self.start(place)
                self.raid.motes[ARC] = full - 1
                self.go(leviathan.STANDS[ARC])
                self.assertIsNone(self.raid.orb)
                self.raid.motes[ARC] = 2
                self.run_for(1)
                self.assertEqual(self.raid.orb.element, ARC)
                self.assertEqual(len(set(self.raid.stands)), 4)
                stand = self.raid.stands[list(leviathan.STANDS).index(ARC)]
                self.assertEqual(self.raid.orb.props(False)["candlelabrumID"], stand.decode())
                self.assertNotIn("candlelabrumID", self.raid.orb.props(True))
                self.assertEqual(self.raid.filled[list(leviathan.STANDS).index(ARC)], 1)

    def test_killing_element(self):
        self.start(200902)
        enemy = Mock(pos=leviathan.STANDS[SOLAR])
        lay = self.session.rewards.lay = Mock()
        with patch("gifts.element", return_value=ARC) as element:
            self.raid.killed(enemy, "rifle")
            element.assert_called_once_with(self.session, "rifle")
            self.assertEqual([leviathan.MOTES[c.args[0]] for c in lay.call_args_list], [ARC] * 3)
            self.raid.killed(enemy, 123)
            element.assert_called_with(self.session, None)
            self.raid.place = 200912
            lay.reset_mock()
            self.raid.killed(enemy, "rifle")
            self.assertEqual([leviathan.MOTES[c.args[0]] for c in lay.call_args_list], [SOLAR] * 3)

    def test_four_shields(self):
        self.start(200902)
        self.raid.beaten = lambda: True
        self.raid.crowd = Mock()
        with patch("solo.players", return_value=6):
            for _, element in self.raid.wards.values():
                self.raid.motes[element] += 20
            for eid, (_, element) in list(self.raid.wards.items()):
                self.go(leviathan.STANDS[element])
                self.assertEqual(self.raid.orb.element, element)
                self.assertTrue(self.raid.strike(eid))
                self.session.monsters[eid] = 0
            self.run_for(3)
        self.session.strikes.won.assert_called_once()
        self.session.strikes.lost.assert_not_called()
        self.raid.crowd.assert_not_called()

    def test_last_wave(self):
        self.start(200902)
        self.raid.beaten = lambda: True
        self.raid.crowd = Mock()
        # Count stock on the floor, carried by a player, and already in the brazier.
        self.raid.motes[ARC] = 10
        self.raid.filled[list(leviathan.STANDS).index(ARC)] = 9
        self.session.rewards.ground["last"] = 9200030
        with patch("solo.players", return_value=6):
            self.run_for(1)
            self.session.strikes.lost.assert_not_called()
            self.session.rewards.ground.clear()
            self.run_for(1)
        self.session.strikes.lost.assert_called_once()
        self.raid.crowd.assert_not_called()

    def test_short_team_recovery(self):
        self.start(200902)
        self.raid.beaten = lambda: True
        self.run_for(1)
        self.assertIn(self.raid.resupply, leviathan.ELEMENTS)
        self.assertTrue(self.raid.to_come)
        self.session.strikes.lost.assert_not_called()
        self.session.rewards.lay = Mock()
        self.raid.killed(Mock(pos=AWAY))
        self.assertEqual(leviathan.MOTES[self.session.rewards.lay.call_args.args[0]], self.raid.resupply)

    @property
    def boss(self):
        return next(e for e in self.session.enemies.alive(["boss"]))

    def hurt(self, share):
        self.session.monsters[self.boss.eid] = 100.0 * share
        self.run_for(1.0)

    def clear(self):
        """Everybody but the boss is dead, wherever they were."""
        for _ in range(200):
            alive = self.session.enemies.alive(["leviathan"])
            if not alive and not self.raid.to_come:
                return
            for enemy in alive:
                self.session.monsters[enemy.eid] = 0
                self.raid.killed(enemy)
            if self.raid.to_come:
                self.session.position = self.raid.to_come[0][2]
            self.run_for(0.6)
        self.fail("enemies without an end")

    def side(self, element):
        """The pillar with the bubble of this element."""
        name = f"输出站台{leviathan.NAMES[element]}大火"
        return next(iter(self.there(name)), None)

    def to_first_bubble(self):
        shown = {element: self.there(f"输出站台{leviathan.NAMES[element]}初火") for element in (SOLAR, ARC)}
        self.assertEqual(sorted(spot for spots in shown.values() for spot in spots), sorted(PLATFORMS))
        self.run_for(leviathan.SHOWN)
        self.assertEqual(self.there("输出站台"), [])
        self.assertFalse(self.boss.immune)
        self.hurt(0.6)
        self.assertTrue(self.boss.immune)
        self.clear()
        self.go(SEWER)
        self.assertEqual(self.raid.held, SOLAR)
        self.go(shown[ARC][0])
        self.assertEqual(self.raid.held, SOLAR)  # the wrong one
        self.go(shown[SOLAR][0])
        self.assertIsNone(self.raid.held)
        self.assertEqual(self.side(SOLAR), shown[SOLAR][0])
        self.assertFalse(self.boss.immune)

    def to_the_key(self):
        self.to_first_bubble()
        self.go(AWAY)
        self.assertTrue(self.boss.immune)  # only from inside
        self.go(self.side(SOLAR))
        self.assertFalse(self.boss.immune)
        self.hurt(0.5)
        self.assertTrue(self.boss.immune)
        self.go(AWAY, leviathan.SHOWN + 1)
        self.assertEqual(len(self.raid.drops), 4)
        shinkas = [one for one in self.raid.to_come if "Shinka" in one[1]]
        self.assertEqual({one[2] for one in shinkas}, set(FLANKS))
        self.clear()
        self.assertEqual(self.raid.drops, [])
        self.assertEqual(len(self.raid.crystals), 4 - bool(self.raid.held))
        for _ in range(40):
            if len(self.raid.lit) == 6:
                break
            if not self.raid.held:
                self.go(next(iter(self.raid.crystals.values()))[1])
            for number, spot in enumerate(BRAZIERS[ENDGAME]):
                if number not in self.raid.lit and self.raid.held:
                    self.go(spot, 0.6)
            self.clear()
        self.assertEqual(len(self.raid.lit), 6)
        self.go(AWAY)
        self.assertEqual(self.there("密钥"), [KEY])

    def take_key(self):
        self.go(KEY)
        self.raid.use(self.raid.key)
        self.assertTrue(self.raid.keyed)
        self.assertEqual(self.there("密钥"), [])

    def run(self, result=None):
        with patch.object(leviathan.solo, "players", lambda session: self.players):
            return super().run(result)

    players = 1

    def test_the_whole_fight(self):
        self.start(leviathan.GRAND)
        self.to_the_key()
        self.take_key()
        for spot in BRAZIERS[ENDGAME]:
            self.go(spot, 1.0)
        self.run_for(1.0)
        self.assertFalse(self.raid.keyed)
        self.assertEqual(self.fell, [])
        self.assertTrue(self.boss.immune)
        self.go(leviathan.CENTRE)  # it hangs almost six metres above him
        self.assertEqual(self.raid.held, ARC)
        self.go(next(spot for spot in PLATFORMS if spot != self.side(SOLAR)))
        self.assertIsNotNone(self.side(ARC))
        self.assertFalse(self.boss.immune)
        self.run_for(leviathan.CHANGES)
        self.assertTrue(self.boss.immune)  # he has the other shield now
        self.go(self.side(SOLAR))
        self.assertFalse(self.boss.immune)
        self.session.strikes.won.assert_not_called()
        self.hurt(0)
        self.run_for(2.0)
        self.session.strikes.won.assert_called_once_with()
        self.session.strikes.lost.assert_not_called()

    def test_one_blow_does_not_pass_over_a_part(self):
        self.start(leviathan.GRAND)
        self.run_for(1.0)
        boss = self.boss.eid
        full, self.session.places[boss] = self.session.full[boss], list(self.boss.pos)
        kills = lambda: self.session.season.happened.call_args_list.count(unittest.mock.call("KillMonster"))
        with patch.object(self.session.season, "happened"), patch.object(self.session.triumphs, "killed") as triumphs, patch.object(
                self.session.rewards, "leave"), patch("asyncio.get_running_loop"):
            for _ in range(2):
                self.session.damage(boss, {}, 10 * full)
            self.assertAlmostEqual(self.session.monsters[boss], 2 / 3 * full)
            self.assertEqual((kills(), triumphs.call_count), (0, 0))
            self.assertEqual(self.raid.spare(b"another", 5.0, 9.0), 9.0)
            self.raid.hold(self.boss, 0)
            self.session.damage(boss, {}, 10 * full)
            self.assertEqual((self.session.monsters.get(boss, 0), kills(), triumphs.call_count), (0, 1, 1))

    def test_a_boss_of_a_mission_who_stops_is_no_kill(self):
        """The same for the steps of courses.py with `until`."""
        self.start(leviathan.GRAND)
        boss = self.boss.eid
        acts, full, self.session.places[boss] = self.session.acts, self.session.full[boss], list(self.boss.pos)
        self.raid.hold(self.boss, 0)
        acts.step, self.session.fight = {"until": 0.5}, [boss]
        with patch.object(self.session.season, "happened") as happened, patch.object(self.session.triumphs, "killed") as triumphs, patch.object(
                self.session, "later"):
            self.session.damage(boss, {}, 10 * full)
        self.assertEqual(self.session.monsters[boss], 0.5 * full)
        self.assertNotIn(unittest.mock.call("KillMonster"), happened.call_args_list)
        triumphs.assert_not_called()

    def test_too_late_with_the_key(self):
        self.start(leviathan.GRAND)
        self.to_the_key()
        self.take_key()
        self.go(BRAZIERS[ENDGAME][0], leviathan.TRIAL * leviathan.SLOWER - 1.5)
        self.assertEqual(self.fell, [])
        self.run_for(2.0)
        self.assertEqual(len(self.fell), 1)
        self.assertEqual((self.raid.keyed, self.there("密钥")), (False, [KEY]))
        self.assertEqual(len(self.there("小火")), 6)  # all six once more
        self.take_key()

    def test_death_with_the_key(self):
        self.start(leviathan.GRAND)
        self.to_the_key()
        self.take_key()
        self.raid.fallen()
        self.run_for(1.0)
        self.assertEqual((self.raid.keyed, self.there("密钥"), self.fell), (False, [KEY], []))

    def test_death_with_the_gaze(self):
        """It would kill him again at once."""
        self.start(leviathan.GRAND)
        while self.raid.gaze < 9:
            self.run_for(1.0, still=False)
        self.raid.fallen()
        self.assertEqual(self.raid.gaze, 0)

    def test_a_shinka_that_falls(self):
        """Its crystal lies where one can get it."""
        self.start(leviathan.GRAND)
        x, y, z = FLANKS[2]
        for pos, spot in (([x + 3, y + 1, z], (x + 3, y + 1, z)), ([x + 3, y - 30, z], FLANKS[2]), ([x, y + 5, z], FLANKS[2])):
            self.raid.drops = [SOLAR]
            self.raid.killed(Mock(prefab_id="A_Shinka_B", pos=pos))
            self.assertEqual([*self.raid.crystals.values()][-1], (SOLAR, spot))

    def gaze(self, place):
        self.start(place)
        self.fell.clear()
        self.session.combat.wound = Mock()
        times, before = [], 0
        for _ in range(1000):
            self.run_for(0.2, still=False)
            if self.raid.gaze != before:
                times.append(simfight.clock[0])
                before = self.raid.gaze
            if self.fell or self.session.combat.wound.called:
                break
        return times[2] - times[1]

    def test_tenth_stack_fells_the_team(self):
        self.start(leviathan.GRAND)
        guest = simfight.session()
        guest.arrived, guest.position, guest.back = True, SEWER, (SEWER, 0)
        guest.combat.fall, guest.leviathan.buff = Mock(), Mock()
        self.session.crew.guests = [guest]
        guest.crew.host = self.session
        self.raid.glows = Mock(return_value=[AWAY])
        self.raid.gaze = guest.leviathan.gaze = 9
        guest.position = AWAY
        self.raid.stare(self.raid.stares)
        self.assertEqual((self.raid.gaze, guest.leviathan.gaze), (0, 0))
        guest.position = SEWER
        for stack in range(1, 10):
            self.raid.stare(self.raid.stares)
            self.assertEqual(guest.leviathan.gaze, stack)
            guest.combat.fall.assert_not_called()
            self.assertFalse(self.fell)
        self.raid.stare(self.raid.stares)
        guest.combat.fall.assert_called_once_with(SEWER, 0)
        self.assertEqual((self.raid.gaze, guest.leviathan.gaze, len(self.fell)), (0, 0, 1))

    def test_ten_stacks(self):
        """In the harder modes they kill, and one player has more time until then."""
        self.assertAlmostEqual(self.gaze(leviathan.GRAND), leviathan.GAZES * leviathan.RARER, delta=0.3)
        self.assertEqual((len(self.fell), self.raid.gaze, self.session.combat.wound.called), (1, 0, False))
        for place in (200914, 200924):
            self.assertAlmostEqual(self.gaze(place), leviathan.GAZES, delta=0.3)
            self.assertEqual((self.fell, self.raid.gaze, self.session.combat.wound.called), ([], 10, True))

    def test_six_players(self):
        self.players = 6
        self.assertAlmostEqual(self.gaze(leviathan.GRAND), leviathan.GAZES, delta=0.3)
        self.start(leviathan.GRAND)
        self.to_the_key()
        self.take_key()
        self.go(AWAY, leviathan.TRIAL + 1.0)
        self.assertEqual(len(self.fell), 1)

    def test_the_other_modes_stay(self):
        for place in (200914, 200924):
            with self.subTest(place):
                self.start(place)
                self.assertEqual(self.there("输出站台"), [])
                self.hurt(0.6)
                self.clear()
                self.go(SEWER)
                self.go(leviathan.CENTRE)
                self.go(AWAY, leviathan.SHOWN + 1)
                self.assertFalse(self.boss.immune)  # wherever he stands
                self.hurt(0.4)
                self.assertFalse(self.boss.immune)
                self.hurt(0.3)
                self.assertTrue(self.boss.immune)
                self.assertEqual(len(self.raid.crystals) + bool(self.raid.held), 6)
                self.assertIsNone(self.raid.key)

    def test_places(self):
        """What is taken from the level script is there."""
        for name, spots in (("输出站台烈日初火", PLATFORMS[0]), ("输出站台电弧初火", PLATFORMS[1]), ("右侧密钥", KEY), ("最终电弧水晶", LAST), ("虚空水晶1", LURKS[0])):
            _, thing = leviathan.paths(leviathan.GRAND)[f"战斗/Part2/机制/{name}"]
            self.assertLess(math.dist(leviathan.missions.place(thing), spots), 0.2, name)


if __name__ == "__main__":
    unittest.main()
