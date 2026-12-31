"""The hardest form of Morgran's Prey. python -I tools/test_prey_hard.py. Needs your own runtime/tables, see simfight.py."""
import math
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402, F401
import feats  # noqa: E402
import hardprey  # noqa: E402
import hotfix  # noqa: E402
import locks  # noqa: E402
import prey  # noqa: E402
import strikes  # noqa: E402

BIG, OVERLORD, SMALL = b"big", b"overlord", b"small"
RULES = {"roundDurationSet": {"1": 60.0, "3": 120.0}, "highDifficultyMaxScore": [3000, 9000, 30000, 60000], "highDifficultyChallenges": [34],
         "roundMutatorsSet": {"2": [3206, 3203], "3": [3259, 3270]}, "rewardRound": [2, 3]}


class Hard(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        for what in (patch.object(prey.time, "monotonic", lambda: self.now), patch.object(hardprey.time, "monotonic", lambda: self.now),
                     patch.object(prey, "tier", lambda prefab: (1, prefab)),
                     patch.object(hardprey, "rules", lambda gameplay: RULES), patch.object(prey, "way_in", Mock(return_value=((0, 0, 0), 0))),
                     patch.object(prey, "start", Mock(return_value=((0, 0, 0), 0))),
                     patch.object(prey.Prey, "hard", property(lambda game: True))):
            what.start()
            self.addCleanup(what.stop)
        self.session = session = Mock(monsters={}, full={}, places={}, avatar={}, avatar_id=b"me", landed=True)
        session.crew = Mock(members=lambda: [session], standing=lambda: [session], here=lambda: [], go=lambda *to: session.teleport(*to))
        type(session.crew).down = property(lambda _, one=session: one.combat.dead)
        session.combat.dead, session.feats.ailing, session.feats.state = False, {}, feats.MOVING
        session.strikes.gameplay = 3001101
        session.strikes.fixed_prey = False
        self.foes = {}
        session.enemies.find = self.foes.get
        session.enemies.alive = lambda: [foe for foe in self.foes.values() if session.monsters[foe.eid] > 0]
        session.nine.gifts.near = lambda place, radius, but=None: [
            eid for eid, at in session.places.items() if eid != but and session.monsters[eid] > 0 and abs(at[0] - place[0]) <= radius]
        self.prey = prey.Prey(session)
        self.prey.begin(b"data")
        self.hard = self.prey.hardest
        for eid, kind, x in ((BIG, "Elite", 0), (OVERLORD, "Head", 50), (SMALL, "Normal", 3)):
            self.foes[eid] = Mock(eid=eid, prefab_id=kind, yaw=0.0, pos=[x, 0, 0])
            session.monsters[eid] = session.full[eid] = 100.0
            session.places[eid] = [x, 0, 0]
            self.prey.born[eid] = self.now

    def told(self, name):
        """The last value of a property that the client has got."""
        return [call.args[1][name] for call in self.session.set_props.call_args_list if call.args[0] == b"data" and name in call.args[1]][-1]

    def after(self, seconds):
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            self.prey.plan = None
            self.prey.tick(self.now)

    def hit(self, eid, weak=False, how="gun"):
        return self.prey.taken(eid, self.foes[eid], 10.0, weak, how)

    def course(self, scores):
        """A whole run: he makes so many points in each round."""
        scores = iter(scores)

        def play(area, boss, spot):
            self.prey.most, self.prey.score = self.prey.goal, self.prey.before + next(scores)
            yield 1.0
        self.prey.play, self.prey.choose = play, Mock(side_effect=lambda: iter(()))
        list(self.hard.game())

    def test_wave_fusion(self):
        self.prey.running, self.prey.chosen = True, [3203]
        self.session.monsters[BIG] = 70
        self.prey.waves = [(["Elite", "Head", "Normal", "Elite", "Head"], (0, 0, 0), 0)]
        self.prey.come = Mock(side_effect=lambda prefab, *args: [next(enemy for enemy in self.foes.values() if enemy.prefab_id == prefab)])
        with patch.object(prey, "CROWD", 6):
            self.prey.reinforce()
        self.assertEqual(self.prey.come.call_count, 3)
        self.assertEqual(self.session.full, {BIG: 150, OVERLORD: 180, SMALL: 100})
        self.assertEqual(self.session.monsters[BIG], 120)
        self.assertEqual(self.prey.harder(self.foes[BIG]), 1.05)
        self.assertEqual(self.prey.harder(self.foes[SMALL]), 1)
        self.assertFalse(self.hard.fuse("Elite"))
        self.hard.waiting["Elite"] = BIG
        self.session.monsters[BIG] = 0
        self.assertFalse(self.hard.fuse("Elite"))
        self.hard.calm()
        self.assertFalse(self.hard.fused)

    def test_points_add_up(self):
        self.course([1000, 2000, 7000, 10000])
        self.assertEqual((self.hard.passed, self.hard.total), (4, 20000))
        self.assertEqual(self.prey.choose.call_count, 2)  # only the rounds that have mutators
        self.session.strikes.won.assert_called_once()
        self.assertEqual(self.session.avatar["hardest"], {"3001101": 20000})

    def test_a_chest_only_after_two_rounds(self):
        self.course([1000, 100])
        self.assertEqual(self.hard.passed, 1)
        self.session.strikes.lost.assert_called_once()
        self.session.strikes.won.assert_not_called()

    def test_the_run_ends_at_the_first_lost_round(self):
        self.course([1000, 2000, 10])
        self.assertEqual(self.hard.passed, 2)
        self.session.strikes.won.assert_called_once()

    def test_the_time_of_each_round(self):
        for number, seconds in ((1, 60), (3, 120)):
            self.prey.round = number
            self.assertEqual(self.prey.seconds, seconds)

    def bombs(self, task):
        self.prey.running, self.prey.round = True, 3
        self.hard.rules = {**RULES, "challengesSet": {"3": task}}
        self.session.back = (0, 0, 0), 0
        self.session.create_in_space.side_effect = [str(i).encode() for i in range(9)]
        with patch.object(prey, "lanes", return_value=[((i * 6, 0, 0), (i * 6 + 1, 0, 0)) for i in range(9)]):
            self.hard.begin(self.now, "lake")
        self.assertEqual(self.told("roundChallenge"), task)
        self.assertEqual(self.told("challengeTargetValue"), 9)
        self.assertEqual(self.hard.killed(True, "gun"), 0)
        return list(self.hard.bombs.items())

    def test_bombs(self):
        bombs = self.bombs(13)
        other = Mock()
        other.combat.dead = False
        self.session.position = (100, 0, 0)
        self.assertTrue(self.prey.use(bombs[0][0], self.session))
        self.session.position, self.session.combat.dead = bombs[0][1], True
        self.prey.use(bombs[0][0], self.session)
        self.assertEqual(len(self.hard.bombs), 9)
        self.session.combat.dead = False
        for i, (eid, spot) in enumerate(bombs):
            member = self.session if i % 2 else other
            member.position = spot
            self.assertEqual(self.prey.score, 0)
            self.assertTrue(self.prey.use(eid, member))
            self.assertFalse(self.prey.use(eid, member))
            self.assertEqual(self.told("challengeCurValue"), i + 1)
        self.assertEqual(self.told("challengeState"), hardprey.DONE)
        self.assertEqual(self.told("curScore"), 3000)
        self.assertEqual(self.session.remove_entity.call_count, 9)

    def test_bombs_expire(self):
        self.bombs(15)
        self.after(91)
        self.assertEqual(self.told("challengeState"), hardprey.FAILED)
        self.assertFalse(self.hard.bombs)
        self.assertEqual(self.session.remove_entity.call_count, 9)
        self.assertEqual(self.prey.score, 0)

    def test_bombs_round_ends(self):
        self.bombs(13)
        self.hard.stop()
        self.assertFalse(self.hard.bombs)
        self.assertEqual(self.session.remove_entity.call_count, 9)

    def storm(self, task):
        self.prey.running, self.prey.round = True, 5
        self.session.position = [0, 0, 0]
        self.hard.rules = {**RULES, "challengesSet": {"5": task}}
        self.hard.begin(self.now)
        self.assertEqual(self.told("roundChallenge"), task)
        self.assertEqual(self.told("challengeState"), hardprey.DOING)

    def test_evade_storm(self):
        self.storm(14)
        for n in range(3):
            self.after(6.2)
            self.assertTrue(self.hard.storm)
            self.assertEqual(self.hard.killed(True, "gun"), 0)
            self.session.position[0] += 5
            self.after(3.2)
            self.assertEqual(self.told("challengeCurValue"), n + 1)
        self.session.combat.wound.assert_not_called()
        self.assertEqual(self.told("challengeState"), hardprey.DONE)
        self.assertEqual(self.prey.score, 3000)
        self.after(10)
        self.assertEqual(self.prey.score, 3000)

    def test_storm_wipe(self):
        self.storm(16)
        self.session.crew.standing = lambda: [] if self.session.combat.wound.called else [self.session]
        self.after(10)
        self.session.combat.wound.assert_called_once_with(None, hardprey.DAMAGE, None)
        self.assertEqual(self.told("challengeState"), hardprey.FAILED)
        self.assertIsNone(self.hard.storm)
        self.assertEqual(self.prey.score, 0)

    def test_storm_round_ends(self):
        self.storm(14)
        self.after(7)
        self.hard.stop()
        self.assertIsNone(self.hard.storm)
        self.assertIsNone(self.session.set_attr.call_args.args[2])
        self.after(5)
        self.session.combat.wound.assert_not_called()

    def scheduled(self, task):
        self.prey.running, self.prey.round, self.prey.race = True, 5, "Hive"
        self.hard.rules = {**RULES, "challengesSet": {"5": task}}
        self.session.dungeon = 310105
        self.hard.begin(self.now, "lake")
        self.assertEqual(self.told("roundChallenge"), task)

    def test_runner_cleanup(self):
        self.session.back = (0, 0, 0), 0
        self.prey.come = Mock(side_effect=[[self.foes[SMALL]], [self.foes[BIG]]])
        with patch.object(hardprey, "route", return_value=[[0, 0, 0], [30, 0, 0]]):
            self.scheduled(20)
        self.hard.tick(self.now)
        self.hard.tick(self.now + hardprey.INTERVAL)
        self.assertEqual(len(self.hard.runners.live), 2)
        self.hard.stop()
        self.assertEqual(self.session.enemies.vanish.call_count, 2)
        self.assertIsNone(self.hard.runners)
        self.assertEqual(self.told("challengeState"), hardprey.FAILED)

    def test_swarms(self):
        self.prey.come = Mock(side_effect=[[Mock(eid=str(i).encode())] for i in range(6)])
        with patch.object(hardprey, "swarm_at", return_value=("gladiator", (1, 2, 3), 0)):
            self.scheduled(27)
        self.hard.died(self.foes[BIG])
        self.assertEqual(self.hard.count, 0)
        for wave in range(2):
            self.assertEqual(len(self.hard.targets), 3)
            for eid in list(self.hard.targets):
                enemy = Mock(eid=eid)
                self.hard.died(enemy)
                self.hard.died(enemy)
            self.assertEqual(self.hard.count, (wave + 1) * 3)
            self.after(1)
        self.assertEqual(self.told("challengeState"), hardprey.DONE)
        self.assertEqual(self.prey.score, 3000)
        self.assertEqual(self.prey.come.call_count, 6)

    def test_swarms_expire(self):
        self.prey.come = Mock(side_effect=[[Mock(eid=str(i).encode())] for i in range(3)])
        with patch.object(hardprey, "swarm_at", return_value=("knight", (1, 2, 3), 0)):
            self.scheduled(28)
        self.hard.tick(self.hard.ends)
        self.assertFalse(self.hard.targets)
        self.assertEqual(self.told("challengeState"), hardprey.FAILED)
        self.assertEqual(self.prey.score, 0)

    def test_flawless(self):
        self.prey.most = self.prey.score = 5000
        self.session.strikes.deaths = 2
        self.scheduled(36)
        self.hard.stop()
        self.hard.stop()
        self.assertEqual(self.prey.score, 8000)
        self.assertEqual(self.told("challengeState"), hardprey.DONE)

    def test_flawless_team(self):
        guest = Mock()
        guest.strikes.deaths, guest.combat.dead = 0, False
        self.session.crew.members = lambda: [self.session, guest]
        self.prey.most = self.prey.score = 5000
        self.scheduled(38)
        guest.strikes.deaths = 1
        self.after(0.2)
        self.hard.stop()
        self.assertEqual(self.prey.score, 5000)
        self.assertEqual(self.told("challengeState"), hardprey.FAILED)

    def test_flawless_needs_a_clear(self):
        self.prey.most, self.prey.score = 5000, 4000
        self.scheduled(36)
        self.hard.stop()
        self.assertEqual(self.prey.score, 4000)
        self.assertEqual(self.told("challengeState"), hardprey.FAILED)

    def test_stationary(self):
        self.prey.running = True
        self.hard.rules = {**RULES, "highDifficultyChallenges": [24]}
        self.hard.begin(self.now)
        self.after(6)
        self.hard.killed(True, "gun")
        self.assertEqual(self.hard.count, 0)
        self.session.feats.state = feats.STANDING
        self.hard.killed(False, "gun")
        self.assertEqual(self.hard.count, 1)

    def test_task_done(self):
        self.prey.running = True
        self.hard.begin(self.now)
        self.after(3.2)
        self.assertEqual((self.told("roundChallenge"), self.told("challengeState")), (34, hardprey.DOING))
        self.assertEqual([self.hard.killed(weak, "gun") for weak in (False, True, True, True, True, True, True, True)], [0] * 6 + [3000, 0])
        self.assertEqual((self.told("challengeCurValue"), self.told("challengeState")), (6, hardprey.DONE))

    def test_task_too_late(self):
        self.prey.running = True
        self.hard.begin(self.now)
        self.after(44)
        self.assertEqual(self.told("challengeState"), hardprey.FAILED)
        self.assertEqual(self.hard.killed(True, "gun"), 0)

    def test_numbers(self):
        self.prey.running = True
        for mutator, eid, weak, how, left in (
                (3224, SMALL, False, "gun", 13.0), (3223, SMALL, False, "gun", 8.0), (3259, SMALL, False, "gun", 8.0), (3259, SMALL, True, "gun", 15.0),
                (3249, SMALL, False, "gun", 7.0), (3249, SMALL, False, 5, 13.0), (3278, OVERLORD, False, "gun", 14.0),
                (3278, OVERLORD, True, "gun", 8.0), (3297, SMALL, False, "gun", 8.0), (3210, BIG, False, "gun", 15.0), (3239, BIG, False, "gun", 7.0)):
            self.prey.chosen, self.hard.hits = [mutator], {}
            with self.subTest(mutator=mutator, eid=eid, how=how):
                self.assertAlmostEqual(self.hit(eid, weak, how), left)

    def test_overlord_resistance(self):
        self.prey.running, self.prey.chosen = True, [3245]
        self.assertAlmostEqual(self.hit(OVERLORD), 9)
        self.assertEqual(self.hit(BIG), 10)
        guest = Mock(position=(42, 0, 0))
        self.session.position = (41.9, 0, 0)
        self.assertEqual(self.prey.harder(self.foes[BIG]), 1)
        self.assertAlmostEqual(self.prey.harder(self.foes[BIG], guest), 0.8)
        self.session.monsters[OVERLORD] = 0
        self.assertEqual(self.prey.harder(self.foes[BIG], guest), 1)

    def test_front_shield(self):
        self.prey.running, self.prey.chosen = True, [3251]
        self.session.position = (0, 0, 5)
        self.assertEqual(self.hit(SMALL), 10)
        self.assertEqual(self.hit(OVERLORD), 0)
        self.assertEqual([self.hit(BIG) for _ in range(3)], [0, 0, 0])
        self.prey.by = Mock(position=(0, 0, -1))
        self.assertEqual(self.hit(BIG), 10)
        self.foes[BIG].yaw = math.pi
        self.assertEqual([self.hit(BIG) for _ in range(3)], [0, 0, 10])
        self.now += 7.9
        self.assertEqual(self.hit(BIG), 10)
        self.now += 0.1
        self.assertEqual(self.hit(BIG), 0)
        self.hard.calm()
        self.assertFalse(self.hard.fronts)

    def test_shell_and_phase(self):
        self.prey.running, self.prey.chosen = True, [3287]
        self.assertEqual([round(self.hit(SMALL), 2) for _ in range(5)], [10, 9.5, 9, 8.5, 8.5])
        self.prey.chosen = [3211]
        self.assertEqual([self.hit(BIG), self.hit(BIG)], [10, 0])
        self.now += 2.5
        self.assertEqual(self.hit(BIG), 50)
        self.now += 1
        self.assertEqual(self.hit(BIG), 10)

    def test_growth(self):
        self.prey.running, self.prey.chosen = True, [3206]
        self.after(8.2)
        self.assertEqual((self.session.full[SMALL], self.session.monsters[SMALL], round(self.session.full[OVERLORD], 6)), (120, 120, 115))
        self.after(30)
        self.assertAlmostEqual(self.session.full[SMALL], 160)
        self.assertAlmostEqual(self.prey.harder(self.foes[SMALL]), 1.05)

    def test_knockback(self):
        self.prey.running, self.prey.chosen = True, [3295]
        foes = self.session.enemies
        source, target = self.foes[OVERLORD], self.foes[SMALL]
        source.pos = self.session.places[OVERLORD] = [1, 0, 0]
        target.led = target.walker = target.hosted = False
        foes.ground.heights = {(5, 0): 0.25}
        foes.ground.knows.side_effect = lambda start, end: end[0] <= 5
        self.hard.struck(BIG, self.foes[BIG], 10)
        self.hard.struck(OVERLORD, source, 0)
        foes.put.assert_not_called()
        self.hard.struck(OVERLORD, source, 10)
        self.hard.struck(OVERLORD, source, 10)
        foes.put.assert_called_once_with(target, [5, 0.25, 0])
        self.now += 8
        self.hard.struck(OVERLORD, source, 10)
        self.assertEqual(foes.put.call_count, 2)
        self.hard.calm()
        self.assertFalse(self.hard.quakes)
        self.prey.chosen = [3264]
        with patch.object(hardprey.random, "random", side_effect=[0.9, 0.1]):
            self.hard.struck(BIG, self.foes[BIG], 10)
            self.assertEqual(foes.put.call_count, 2)
            self.hard.struck(BIG, self.foes[BIG], 10)
            self.assertEqual(foes.put.call_count, 3)

    def test_gravity(self):
        s = self.session
        s.position, s.yaw, s.arrived = (0, 0, 0), 1.0, True
        self.prey.running, self.prey.chosen = True, [3222]
        self.hard.begin(self.now)
        self.hard.tick(self.now + 14)
        s.create_in_space.assert_not_called()
        for start, distance, known in [(15, 7, True), (30, 3, False), (45, 4, True)]:
            s.position = (0, 0, 0)
            self.hard.tick(self.now + start)
            s.teleport.assert_not_called()
            s.position = (distance, 0, 0)
            s.enemies.ground.knows.return_value = known
            self.hard.tick(self.now + start + 1.5)
        s.teleport.assert_called_once_with((0, 0, 0), 1.0)
        self.hard.tick(self.now + 60)
        self.hard.stop()
        self.assertEqual(s.remove_entity.call_count, 4)
        self.assertIsNone(self.hard.gravity)

    def test_missile_hits(self):
        s, game = self.session, self.prey
        s.position, s.combat.full = (0, 0, 10), {"hp": 1000}
        s.create_in_space.side_effect = [b"first", b"last"]
        game.running, game.chosen = True, [3202]
        self.hard.begin(self.now)
        game.struck(BIG, 10, "gun")
        s.position = (0, 0, 11)
        game.struck(BIG, 0, "gun")
        game.struck(SMALL, 10, "gun")
        s.create_in_space.assert_not_called()
        game.struck(BIG, 10, "gun")
        self.hard.tick(self.now + 1.4)
        s.combat.wound.assert_not_called()
        self.hard.tick(self.now + 1.5)
        s.combat.wound.assert_called_once_with(None, 50.0, None)
        s.monsters[BIG] = 0
        self.hard.died(self.foes[BIG])
        game.struck(BIG, 10, "gun")
        self.assertEqual(self.hard.missiles.salvos[b"last"][2], 3)
        s.position = (5, 0, 11)
        for delay in (1.6, 2.1, 2.6):
            self.hard.tick(self.now + delay)
        s.combat.wound.assert_called_once()
        self.assertFalse(self.hard.missiles.salvos)

    def test_death_volley(self):
        s, game = self.session, self.prey
        s.position, s.combat.full = (20, 0, 0), {"hp": 1000}
        s.create_in_space.side_effect = [b"a", b"b"]
        game.running, game.chosen = True, [3301]
        self.hard.begin(self.now)
        game.struck(BIG, 10, "gun")
        self.hard.died(self.foes[OVERLORD])
        s.create_in_space.assert_not_called()
        self.hard.died(self.foes[SMALL])
        self.hard.tick(self.now + 1.5)
        self.hard.tick(self.now + 2)
        self.assertEqual(s.combat.wound.call_count, 2)
        s.combat.wound.assert_called_with(None, 100.0, None)
        self.hard.died(self.foes[BIG])
        self.hard.stop()
        self.assertEqual(s.remove_entity.call_count, 2)
        self.assertIsNone(self.hard.missiles)

    def test_contaminated_ground(self):
        s = self.session
        s.position, s.combat.full = (0, 0, 4.5), {"hp": 1000}
        s.create_in_space.side_effect = [b"a", b"b", b"c", b"d", b"e"]
        self.prey.running, self.prey.chosen = True, [3266]
        self.hard.begin(self.now)
        field = self.hard.contamination
        with patch.object(hardprey.random, "random", side_effect=[0.9, 0.1, 0.1]):
            self.hard.died(self.foes[SMALL])
            self.assertFalse(field.patches)
            self.hard.died(self.foes[BIG])
            self.assertEqual(len(field.patches), 2)
            self.hard.tick(self.now)
            self.hard.tick(self.now + 0.8)
            s.combat.wound.assert_called_once_with(None, 100.0, None)
            s.position = (10, 0, 5)
            self.hard.tick(self.now + 2)
            s.combat.wound.assert_called_once()
            self.hard.tick(self.now + 5)
            self.assertFalse(field.patches)
            self.hard.died(self.foes[OVERLORD])
            self.assertEqual(len(field.patches), 3)
        self.hard.stop()
        self.assertEqual(s.remove_entity.call_count, 5)

    def test_medic(self):
        game, s = self.prey, self.session
        game.running, game.chosen = True, [3208]
        game.medic = BIG
        s.monsters[SMALL], s.monsters[BIG] = 10, 1
        s.monsters[OVERLORD] = 5
        game.treat()
        self.assertEqual(s.monsters, {BIG: 1, SMALL: 40, OVERLORD: 5})
        self.assertEqual(game.soon[-1][0], self.now + 1)
        s.places[OVERLORD][0] = 12
        game.treat()
        self.assertEqual(s.monsters[OVERLORD], 20)
        game.chosen = [1110]
        game.treat()
        self.assertEqual(s.monsters[OVERLORD], 30)
        s.monsters[BIG] = 0
        game.soon.clear()
        game.treat()
        self.assertEqual(s.monsters[OVERLORD], 30)
        self.assertFalse(game.soon)

    def test_heals_below_half(self):
        self.prey.running, self.prey.chosen = True, [3226]
        self.session.monsters[BIG] = 40.0
        self.after(6)
        self.assertAlmostEqual(self.session.monsters[BIG], 60)
        self.session.monsters[BIG] = 40.0
        self.after(6)
        self.assertAlmostEqual(self.session.monsters[BIG], 40)

    def test_apple_shot(self):
        self.prey.running, self.prey.chosen = True, [3270]
        self.now += 7.9
        self.hard.tick(self.now)
        self.assertEqual(self.hit(OVERLORD), 10)
        self.now += 0.1
        self.hard.tick(self.now)
        self.assertEqual(self.hit(BIG), 10)
        self.assertEqual(self.hit(OVERLORD), 5)
        self.assertEqual(self.hit(OVERLORD, True, 123), 5)
        self.assertEqual(self.hit(OVERLORD, True), 30)
        self.assertEqual(self.hit(OVERLORD, True), 10)
        self.now += 8
        self.hard.tick(self.now)
        self.assertEqual(self.hit(OVERLORD), 5)
        self.hard.died(self.foes[OVERLORD])
        self.assertFalse(self.hard.fruit)

    def test_duelist(self):
        one, other = self.session, Mock()
        one.crew.standing = lambda: [one, other]
        self.prey.running, self.prey.chosen = True, [3293]
        skills = one.abilities
        skills.known = {"Slot_slotData": {k: {"skillID": k, "rateData": {"base": {"rate": 10}}, "maxEnergy": 100} for k in (1, 2, 3)}}
        skills.charged = {1: (0, self.now - 1), 2: (0, self.now + 0.5), 3: (0, self.now)}
        skills.place.side_effect = {1: "activeSkill_1", 2: "activeSkill_2", 3: "superAbility"}.get
        skills.energy.side_effect = {1: 99, 2: 5}.get
        self.hit(BIG)
        self.assertFalse(self.hard.duels)
        self.assertEqual(self.hit(OVERLORD), 10)
        self.foes[BIG].prefab_id = "Head"
        self.hit(BIG)
        self.prey.by = other
        self.assertEqual(self.hit(OVERLORD), 8.5)
        self.hard.tick(self.now + 1)
        self.assertEqual([call.args[1] for call in skills.charge.call_args_list], [100, 6.5])
        other.abilities.charge.assert_not_called()
        one.monsters[BIG] = one.monsters[OVERLORD] = 0
        self.hard.tick(self.now + 2)
        self.assertFalse(self.hard.duelists)
        self.assertEqual(skills.charge.call_count, 2)

    def test_with_a_second_player(self):
        other = Mock(avatar={"hardest": {"3001101": 99999}})
        other.combat.dead, other.feats.state, other.feats.ailing = False, feats.STANDING, {}
        both = [self.session, other]
        self.session.crew = Mock(members=lambda: both, standing=lambda: [one for one in both if not one.combat.dead], here=lambda: [],
                                 go=lambda *to: [one.teleport(*to) for one in both])
        type(self.session.crew).down = property(lambda _, one=self.session: one.combat.dead)
        # a duel: who hits it first is the one it has chosen, until he falls
        self.prey.running, self.prey.chosen = True, [hardprey.DUEL]
        numbers = prey.params(hardprey.DUEL)
        more, less = 10 * (1 + numbers["incDamageRatio"]), 10 * (1 + numbers["decDamageRatio"])
        self.prey.by = other
        self.assertAlmostEqual(self.hit(BIG), more)
        self.prey.by = self.session
        self.assertAlmostEqual(self.hit(BIG), less)
        other.combat.dead = True
        self.assertAlmostEqual(self.hit(BIG), more)
        other.combat.dead = False
        # who stands still is hurt more, not the one who moves
        self.prey.chosen = [3274]
        self.assertAlmostEqual(self.prey.harder(self.foes[SMALL], other), 0.8)
        self.assertAlmostEqual(self.prey.harder(self.foes[SMALL], self.session), 1.3)
        # each has a record of his own, and all go to the chest
        self.prey.running = False
        self.course([20000, 0, 0, 0])
        self.assertEqual((self.session.avatar["hardest"]["3001101"], other.avatar["hardest"]["3001101"]), (20000, 99999))

    def test_three_players(self):
        a, b, c = self.session, Mock(avatar={}), Mock(avatar={})
        team = [a, b, c]
        for one in team:
            one.combat.dead = False
        a.crew = Mock(members=lambda: team, standing=lambda: [one for one in team if not one.combat.dead],
                      here=lambda: [], go=lambda *to: [one.teleport(*to) for one in team])
        type(a.crew).down = property(lambda _, one=a: one.combat.dead)
        game = self.prey
        game.running, game.chosen = True, [hardprey.DUEL]
        game.by = c
        more = self.hit(BIG)
        game.by = b
        self.assertLess(self.hit(BIG), more)
        team.remove(c)  # whom it has chosen has left
        self.assertEqual(self.hit(BIG), more)
        team.append(c)
        game.chosen = [prey.SICK]
        game.harder(self.foes[SMALL], b)
        self.assertEqual([game.ill(one) for one in team], [0, self.now + 5, 0])
        game.running = False
        self.course([20000, 0, 0, 0])
        self.assertEqual([one.avatar["hardest"]["3001101"] for one in team], [20000] * 3)

    def test_healing_returns_after_three_seconds(self):
        self.enterContext(patch.object(simfight.combat.time, "monotonic", lambda: self.now))
        s = simfight.session()
        s.combat.props()
        s.combat.life = dict(s.combat.full)
        s.combat.life["shield"] = s.reads = 0
        s.combat.hurt = 0
        s.prey.running, s.prey.chosen = True, [3214]
        s.prey.hardest = hardprey.Hard(s.prey)
        enemy = self.foes[SMALL]
        s.combat.harder = Mock(return_value=1.0)
        s.combat.wound(enemy, 100.0, 1)
        hp = s.combat.life["hp"]
        self.assertLess(hp, s.combat.full["hp"])
        self.now += 2.9
        s.combat.heal(20.0)
        self.assertEqual(s.combat.life["hp"], hp)
        self.now += 0.2
        s.combat.heal(20.0)
        self.assertGreater(s.combat.life["hp"], hp)

    def test_temporary_anti_heal(self):
        game, other = self.prey, Mock()
        game.running, game.chosen = True, [3214]
        game.harder(self.foes[BIG], other)
        self.assertEqual(game.ill(other), 0)
        game.wounded(other)
        self.assertEqual(game.ill(other), self.now + 3)
        self.assertEqual(game.ill(self.session), 0)
        self.now += 2
        game.wounded(other)
        self.assertEqual(game.ill(other), self.now + 3)
        game.by = other
        game.ends(self.foes[BIG])
        other.combat.heal.assert_not_called()
        self.assertEqual(game.ill(other), self.now + 3)
        game.calm()
        self.assertEqual(game.ill(other), 0)
        game.running = False
        game.wounded(other)
        self.assertEqual(game.ill(other), 0)

    def test_standing_or_moving(self):
        self.prey.running, self.prey.chosen = True, [3274]
        self.assertAlmostEqual(self.prey.harder(self.foes[SMALL]), 1.3)
        self.session.feats.state = feats.STANDING
        self.assertAlmostEqual(self.prey.harder(self.foes[SMALL]), 0.8)


class Offered(unittest.TestCase):
    """With the tables as Prepare makes them, not with those of Hard."""
    def test_one_each_week(self):
        found = [hardprey.opened(week)["ActivityRuleData"][0] for week in range(9)]
        self.assertEqual([one for _, one, _ in found], list(range(3001101, 3001902, 100)))
        for _, one, row in found:
            self.assertEqual(prey.dungeon(one), 310105)
            self.assertNotIn("schIDList", row)
            self.assertEqual(len(hardprey.rules(one)["highDifficultyMaxScore"]), 12)

    def test_hidden_without_the_tables(self):
        with patch.object(hardprey, "rows", lambda name: {}):
            self.assertEqual(hardprey.opened(0), {})
            self.assertIsNone(prey.dungeon(3001101))

    @unittest.skipUnless(hotfix.opnames(), "Prepare makes runtime/opmap.json")
    def test_prepare_reads_the_tables_unchanged(self):
        row = {"ActivityRuleData": [(1, 2, {"minRoleLevel": 1})]}
        with patch.dict(os.environ, {"DRGATE_PREPARE": ""}):
            self.assertEqual(len(hotfix.rows(row)), 1)
        with patch.dict(os.environ, {"DRGATE_PREPARE": "1"}):
            self.assertEqual(hotfix.rows(row), [])
            self.assertEqual(len(hotfix.load(hardprey.RULES)), 1)  # Prepare needs this one


class Level(unittest.TestCase):
    """Who may play it: ActivityRuleData.minRoleLevel, as in the live game."""
    def test_refused(self):
        for level, refused in ((70, True), (71, False)):
            session = Mock(avatar={"teamLevel": level, "name": "Me"}, avatar_id=b"me")
            session.race.known.return_value = session.nine.known.return_value = session.quests.asks_for.return_value = False
            game = strikes.Strikes(session)
            session.conditions.locks = locks.Locks(session)
            with patch.object(locks, "condition", lambda gameplay: {}), patch.object(locks, "rules", lambda gameplay: {"minRoleLevel": 71}), \
                    patch.object(strikes, "rules", lambda gameplay: {}), patch.object(game, "known", lambda gameplay: True), \
                    patch.object(game, "search", lambda gameplay, strike, *rest: "search"), patch.object(game, "state", Mock()):
                game.match(3001101)
            self.assertEqual(game.plan, None if refused else "search")
            told = [call.args for call in session.entity_call.call_args_list if call.args[0] == "Gameplay.ServerStartGameplayFail"]
            self.assertEqual(told, [("Gameplay.ServerStartGameplayFail", 3001101, locks.LEVEL_LESS, {
                "avatarList": ["me"], "avatarName": {"me": "Me"}})] if refused else [])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
