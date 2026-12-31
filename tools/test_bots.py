"""Bots for the empty places of a team (server/bots.py) without the game: python -I tools/test_bots.py. Needs your own runtime/tables, see simfight.py."""
import math
import os
import sys
import time
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import test_crew  # noqa: E402
import bots  # noqa: E402
import enemies  # noqa: E402
import gate  # noqa: E402
import others  # noqa: E402
import revive  # noqa: E402

TICK = 0.1


class Walkers(test_crew.Players):
    """a is the host, b his guest, c somebody else."""
    def setUp(self):
        super().setUp()
        self.arrive()
        self.now = time.monotonic()
        for one in (self.a, self.b, self.c):
            one.settled, one.others.public, one.last_seen, one.landed = True, {"name": "x"}, self.now + 1e6, True
        self.a.position, self.b.position = test_crew.SPOT, test_crew.SPOT
        self.bots = self.a.crew.bots
        self.bots.asked = True

    def tick(self, times=1):
        for _ in range(times):
            self.now += TICK
            for one in (self.a, self.b, self.c):
                one.others.tick(self.now)

    def goes(self, *spots, times=1):
        for spot in spots:
            self.a.position = spot
            self.tick(times)

    @staticmethod
    def created(one):
        return [gate.pb_parse(body)[1][0] for method, body in one.heard if method == "area_create_entity"]


class Following(Walkers):
    def test_before_the_first_place(self):
        del self.c.dungeon
        self.c.avatar_id, self.c.settled = None, False
        self.c.others.tick(self.now)
        self.assertEqual(self.c.crew.bots.here, [])

    def test_only_empty_places(self):
        self.bots.fill(5)
        self.assertEqual((len(self.bots.here), self.bots.empty()), (1, 0))
        self.bots.fill(5)
        self.assertEqual(len(self.bots.here), 1)

    def test_nobody_comes_by_itself(self):
        self.bots.asked = False
        self.a.strikes.gameplay = test_crew.PLAY
        self.tick(20)
        self.assertEqual(self.bots.here, [])
        self.bots.asked = False
        with patch.dict(os.environ, DRGATE_BOTS="2"):
            self.tick(20)
        self.assertEqual(len(self.bots.here), 1)

    def test_he_does_not_stay_in_the_air(self):
        """After a teleport the player falls the last metre or two."""
        self.bots.fill(1)
        self.goes((500.0, 9.0, 500.0), (500.0, 7.0, 500.0))
        bot, = self.bots.here
        self.assertEqual(bot.position[1], 7.0)
        self.goes(*[(500.0, 7.0 + step * 0.1, 500.0 + step) for step in range(8)])
        self.assertLess(bot.position[1], self.a.position[1])  # from now on he has the heights of the way

    def test_the_player_falls_in_steps(self):
        """As in the game: 2.3 metres down in several messages, a little to the side. The first bot went to a place in the air."""
        self.bots.fill(1)
        self.goes(*[(500.0 + step * 0.05, 9.0 - step * 0.6, 500.0) for step in range(5)], (500.2, 6.6, 500.0))
        self.assertEqual([round(bot.position[1], 3) for bot in self.bots.here], [6.6])
        self.goes(*[(500.2, 6.6, 500.0 + step) for step in range(12)])
        self.assertEqual([round(bot.position[1], 3) for bot in self.bots.here], [6.6])

    def test_he_moves_as_a_player_did(self):
        self.bots.fill(1)
        bot, = self.bots.here
        with patch.object(others.time, "monotonic", lambda: self.now):
            for speed, name in (0.0, b"stand"), (6.5, b"run"):
                for step in range(40):
                    self.now += TICK
                    self.b.position = (self.b.position[0] + speed * TICK, *self.b.position[1:])
                    self.b.others.moved(0.0, name + b"%d" % step)  # the guest shows it, too
        self.a.position = self.b.position = (test_crew.SPOT[0] + 3, *test_crew.SPOT[1:])
        self.tick(3)
        self.goes(*[(test_crew.SPOT[0] + 3 + step * 0.6, *test_crew.SPOT[1:]) for step in range(1, 12)])
        self.assertTrue(bot.others.body.startswith(b"run"), bot.others.body)
        self.tick(40)
        self.assertTrue(bot.others.body.startswith(b"stand"), bot.others.body)

    def test_all_see_the_same_one_once(self):
        self.bots.fill(1)
        self.tick(25)
        bot, = self.bots.here
        for one in (self.a, self.b):
            self.assertIs(one.others.shown[bot.avatar_id], bot)
            self.assertEqual(self.created(one).count(b"Avatar"), 1 + 1)  # the other player and the bot
            self.assertNotIn(b"Robot", self.created(one))
        self.assertNotIn(bot.avatar_id, self.c.others.shown)
        self.assertTrue(self.a.others.again(bot.avatar_id))
        self.assertIn(bot.avatar_id, self.a.others.shown)

    def test_he_walks_where_the_player_has_walked(self):
        self.bots.fill(1)
        self.tick(12)
        bot, = self.bots.here
        x, y, z = test_crew.SPOT
        path = [(x, y, z + i * 0.6) for i in range(1, 20)] + [(x + i * 0.6, y, z + 11.4) for i in range(1, 20)]
        seen = []
        for spot in path:
            self.goes(spot)
            seen.append(bot.position)
        self.tick(30)
        seen.append(bot.position)
        on = [spot for spot in seen if spot[0] - x > 0.01 and z + 1.3 < spot[2] < z + 11.3 and abs(spot[0] - x) > crew_width]
        self.assertEqual(on, [])  # round the corner, not across it
        self.assertAlmostEqual(bot.behind(), bots.GAP, places=2)
        self.assertEqual(bot.speed, 0.0)
        self.assertAlmostEqual(bot.yaw, math.pi / 2, places=2)

    def test_not_faster_than_he_can(self):
        self.bots.fill(1)
        self.tick(12)
        bot, = self.bots.here
        x, y, z = bot.position
        for i in range(1, 30):
            before = bot.position
            self.goes((x, y, z + i * 0.9))
            self.assertLessEqual(math.dist(before, bot.position), bots.HURRY * TICK + 1e-6)

    def test_he_waits_for_a_jump_to_end(self):
        self.bots.fill(1)
        self.tick(12)
        x, y, z = test_crew.SPOT
        self.a.landed = False
        self.goes((x, y + 3, z + 3))
        self.assertEqual(len(self.bots.here[0].way), 0)
        self.a.landed = True
        self.goes((x, y, z + 6))
        self.assertEqual([*self.bots.here[0].way], [(x, y, z + 6)])

    def test_taken_somewhere_they_come_along(self):
        self.bots.fill(1)
        self.tick(12)
        self.goes((500.0, 5.0, 500.0))
        self.assertLess(math.dist(self.bots.here[0].position, (500.0, 5.0, 500.0)), 4)

    def test_too_far_behind(self):
        self.bots.fill(1)
        self.tick(12)
        bot, = self.bots.here
        bot.way.append((bot.position[0], bot.position[1], bot.position[2] + bots.LOST + 5))
        self.tick()
        self.assertLess(math.dist(bot.position, self.a.position), 4)

    def test_he_follows_who_is_on_his_feet(self):
        self.bots.fill(1)
        self.tick(12)
        self.assertIs(self.bots.leader, self.a)
        self.a.combat.dead = True
        self.tick()
        self.assertIs(self.bots.leader, self.b)

    def test_he_makes_room_for_a_player(self):
        self.bots.fill(1)
        self.tick(12)
        bot, = self.bots.here
        self.a.crew.guests.append(self.c)
        self.tick(12)
        self.assertEqual(self.bots.here, [])
        for one in (self.a, self.b):
            self.assertNotIn(bot.avatar_id, one.others.shown)

    def test_without_the_player_of_the_host_he_stays(self):
        self.bots.fill(1)
        self.tick(12)
        self.a.crew.abandon()
        self.tick(12)
        bot, = self.bots.here
        self.assertIs(self.b.others.shown[bot.avatar_id], bot)
        self.assertIs(self.bots.leader, self.b)
        self.assertNotIn(bot, self.b.crew.members())

    def test_the_end_of_the_mission(self):
        self.bots.fill(1)
        self.tick(12)
        self.a.enter_space(test_crew.HAVEN, test_crew.SPOT, 0.0)
        self.assertEqual(self.bots.here, [])

    def test_helping_somebody_who_stands(self):
        self.bots.fill(1)
        self.tick(12)
        self.a.others.revive.begin(self.bots.here[0].avatar_id.decode())
        self.tick(12)
        self.assertIsNone(self.a.others.revive.who)


crew_width = 1.3  # he begins next to the player, not behind him
del test_crew.Players  # its own tests are those of test_crew.py

class Foes(Walkers):
    """The enemies stand still, and only what a bot asks of them is here."""
    def setUp(self):
        super().setUp()
        self.bots.fill(1)
        self.tick(2)
        self.bot, = self.bots.here
        self.group = types.SimpleNamespace(alert=True, members=[])
        self.near, self.far = self.enemy(b"n" * 16, 10.0), self.enemy(b"f" * 16, 20.0)
        self.felled = []
        for name, value in {"near": lambda: [self.group]}.items():
            change = patch.object(self.a.enemies, name, value)
            change.start()
            self.addCleanup(change.stop)
        self.a.enemy_dies = lambda monster, enemy, by: self.felled.append((enemy, by))

    def enemy(self, eid, away):
        x, y, z = self.bot.position
        one = types.SimpleNamespace(eid=eid, prefab_id="x", pos=[x + away, y, z], eyes={None: enemies.IN_SIGHT}, immune=False, arrival=None, walker=None,
                                    whom=None, group=None, parts=[], strike=[], led=False, bait=None, picks=0.0, in_sight=True)
        self.group.members.append(one)
        self.a.monsters[eid] = self.a.full[eid] = 1000.0
        self.a.guids[eid] = 77
        return one

    def lost(self, one):
        return 1000.0 - self.a.monsters[one.eid]


class Shooting(Foes):
    def shoots(self, seconds=6):
        with patch.object(bots, "HITS", 1.0):
            self.tick(round(seconds / TICK))

    def test_the_nearest_one_first(self):
        kills, ammo = self.a.strikes.kills, repr(self.a.ammo)
        self.shoots(1)
        self.assertGreater(self.lost(self.near), 0)
        self.assertEqual(self.lost(self.far), 0)
        self.assertAlmostEqual(self.bot.yaw, math.pi / 2, delta=0.2)  # he looks at him
        self.shoots(40)
        self.assertEqual([(one, by) for one, by in self.felled], [(self.near, self.bot.avatar_id), (self.far, self.bot.avatar_id)])
        self.assertEqual((self.a.strikes.kills, repr(self.a.ammo)), (kills, ammo))  # nothing of it is the player's

    def test_he_fires_in_bursts(self):
        shots = []
        with patch.object(self.bots, "hit", lambda *args: shots.append(self.now)), patch.object(bots, "HITS", 1.0):
            self.tick(200)
        rests = [b - a for a, b in zip(shots, shots[1:]) if b - a > bots.REST[0] - TICK]
        self.assertGreater(len(rests), 4)
        self.assertLess(len(shots), 20 / TICK / 2)

    def test_all_see_his_shots(self):
        heard = {one: [] for one in (self.a, self.b, self.c)}
        for one, calls in heard.items():
            one.entity_call = lambda name, *args, eid=None, calls=calls: calls.append((name, args, eid))
        self.shoots(4)
        for one in self.a, self.b:
            calls = [(name, args) for name, args, eid in heard[one] if eid == self.bot.avatar_id]
            begun = [args for name, args in calls if name == "State.HandleFromRPC" and args[0] == bots.FIRE]
            ended = [args for name, args in calls if name == "State.HandleFromRPC" and args[0] == bots.FIRED]
            self.assertGreater(len(begun), 4)
            self.assertLessEqual(len(begun) - len(ended), 1)
            shots = [args[0][0][2][1] for name, args in calls if name.startswith("SkillLite") and args[0][0][1] == 1]
            self.assertEqual(shots, sorted({*shots}))  # each has a number of its own
        self.assertEqual(heard[self.c], [])

    def test_he_aims_while_he_shoots(self):
        self.bots.moves.known = {bots.STANDS: [(0.0, b"stand")]}
        self.shoots(3)
        self.assertEqual(self.bot.others.body, b"stand")  # nobody has shown him yet how to
        self.bots.moves.known[bots.AIMS] = [(0.0, b"aim")]
        self.shoots(3)
        self.assertEqual(self.bot.others.body, b"aim")
        self.group.members.clear()
        self.shoots(3)
        self.assertEqual(self.bot.others.body, b"stand")

    def test_whom_he_leaves_alone(self):
        self.group.members.remove(self.far)
        for one, name, value in ((self.group, "alert", False), (self.near, "eyes", {None: 0}), (self.near, "immune", True), (self.near, "arrival", "door"),
                                 (self.near, "pos", [bots.RANGE + self.bot.position[0] + 1, *self.bot.position[1:]]), (self.bot.combat, "dead", True)):
            with self.subTest(name), patch.object(one, name, value):
                self.shoots()
                self.assertEqual(self.lost(self.near), 0)
        with patch.object(self.a, "guarded", lambda eid: True):
            self.shoots()
        self.assertEqual(self.lost(self.near), 0)

    def test_a_shield_comes_first(self):
        shield = types.SimpleNamespace(now=100.0, full=100.0, element=2, hit=0.0)
        self.a.shields.on[self.near.eid] = shield
        self.bots.hit(self.bot, self.near, 30.0)
        self.assertLess(shield.now, 100.0)
        self.assertEqual(self.lost(self.near), 0)
        for _ in range(60):
            self.bots.hit(self.bot, self.near, 5.0)
        self.assertEqual(shield.now, 0)
        self.assertGreater(self.lost(self.near), 0)


class Suffering(Foes):
    """Enemies go for the bots, too."""
    clock = 5000.0

    def setUp(self):
        super().setUp()
        self.group.members.remove(self.far)
        del self.a.monsters[self.far.eid]
        self.heard = []
        self.a.entity_call = lambda name, *args, eid=None: self.heard.append((name, args, eid))
        self.now = self.bots.then = self.clock  # the server asks the clock itself here and there
        self.bot.again = 0.0
        for change in (patch.object(bots.time, "monotonic", lambda: self.clock),
                       patch.object(revive, "time", types.SimpleNamespace(monotonic=lambda: self.clock, time=time.time)), patch.object(bots, "HITS", 0.0), patch.object(self.a.combat, "harder", lambda enemy: 1.0)):
            change.start()
            self.addCleanup(change.stop)

    def tick(self, times=1):
        for _ in range(times):
            self.clock += TICK
            super().tick()

    def said(self, command):
        return [args[1] for name, args, eid in self.heard if name == "State.HandleFromRPC" and args[0] == command and eid == self.bot.avatar_id]

    def dies(self):
        self.bot.combat.hurt = 0.0
        self.bot.combat.wound(self.near, 1e6)

    def test_he_is_one_of_those_they_go_for(self):
        chosen = set()
        for _ in range(60):
            self.near.picks = 0.0
            self.bots.lure(self.near, self.now)
            chosen.add(self.a.enemies.target(self.near))
        self.assertEqual(chosen, {self.a, self.bot})
        self.near.in_sight = False
        self.near.picks = 0.0
        self.bots.lure(self.near, self.now)
        self.assertIs(self.a.enemies.target(self.near), self.a)

    def test_only_who_is_there(self):
        self.near.bait = self.bot
        self.assertIs(self.a.enemies.target(self.near), self.bot)
        self.dies()
        self.assertIs(self.a.enemies.target(self.near), self.a)
        self.bots.lure(self.near, self.now)
        self.assertIsNone(self.near.bait)
        self.near.bait = self.bot
        self.bots.leave()
        self.assertIs(self.a.enemies.target(self.near), self.a)

    def test_the_shield_first(self):
        body = self.bot.combat
        body.wound(self.near, 100.0)
        self.assertEqual((body.life["shield"], body.life["hp"]), (400.0, 250.0))
        body.hurt = 0.0
        body.wound(self.near, 500.0)
        self.assertEqual((body.life["shield"], body.life["hp"]), (0.0, 200.0))
        with patch.object(self.bots, "lure"), patch.object(self.bots, "fight"):
            self.tick(100)
        self.assertEqual(body.life, body.full)

    def test_a_shot_needs_its_time(self):
        self.near.bait, self.near.picks = self.bot, self.now + 1e6
        with patch.object(bots, "AT_HIM", 1.0):
            self.bots.shot_at(self.near, 50.0)
        self.assertEqual(self.bot.combat.life["shield"], 500.0)
        self.tick(10)
        self.assertEqual(self.bot.combat.life["shield"], 450.0)
        self.near.bait = None
        with patch.object(bots, "AT_HIM", 1.0):
            self.bots.shot_at(self.near, 50.0)
        self.assertEqual(self.bots.flying, [])

    def test_he_falls_and_gets_up_by_himself(self):
        self.dies()
        self.tick(3)
        died, = self.said(bots.combat.STATE_DIE)  # once, also if it goes on
        self.assertEqual(died["fromEntityID"], self.near.eid.decode())
        self.assertEqual(self.bot.shots, 0)
        spot = self.bot.position
        self.goes(*[(self.a.position[0] + step, *self.a.position[1:]) for step in range(5)])
        self.assertEqual(self.bot.position, spot)
        self.tick(round(bots.RISES / TICK) + 2)
        self.assertFalse(self.bot.combat.dead)
        self.assertEqual(len(self.said(bots.combat.STATE_REBORN)), 1)
        self.assertLess(math.dist(self.bot.position, self.a.position), 5.0)
        self.assertEqual(self.bot.combat.life, self.bot.combat.full)

    def test_a_player_helps_him(self):
        self.a.others.shown[self.bot.avatar_id] = self.bot
        self.dies()
        self.a.position = self.bot.position
        helper = self.a.others.revive
        helper.begin(self.bot.avatar_id.decode())
        self.assertIs(self.bot.others.revive.by, self.a)
        for _ in range(30):
            self.a.snd_buf.clear()  # his client has acknowledged it
            self.tick()
        self.assertFalse(self.bot.combat.dead)
        self.assertIsNone(self.bot.others.revive.by)


class Moving(unittest.TestCase):
    """How a bot moves his body: as a player has done before."""
    def setUp(self):
        self.moves, self.x, self.now = bots.Moves(), 0.0, 100.0

    def shows(self, speed, seconds, name, fires=False):
        for step in range(round(seconds / TICK)):
            self.now += TICK
            self.x += speed * TICK
            self.moves.learn((self.x, 0.0, 0.0), b"%s%d" % (name, step), self.now, self.now if fires else -9.0)

    def test_nobody_has_shown_it(self):
        self.assertEqual(self.moves.body(bots.RUNS, 5.0), b"")

    def test_a_stretch_of_running_again_and_again(self):
        self.shows(6.5, 4, b"run")
        length = self.moves.known[bots.RUNS][-1][0]
        self.assertAlmostEqual(length, bots.STRETCH, delta=2 * TICK)
        seen = [self.moves.body(bots.RUNS, 0.05 + step * TICK) for step in range(round(length / TICK))]
        self.assertEqual(len({*seen}), len(seen))  # one after the other, no moment twice
        self.assertEqual(seen[0], self.moves.body(bots.RUNS, 0.05 + 3 * length))

    def test_standing_is_how_it_ends(self):
        self.shows(6.5, 1, b"run")
        self.shows(0.0, 2, b"stand")
        self.now += 5  # his client says nothing more
        self.shows(0.0, TICK, b"still")
        self.assertEqual({self.moves.body(bots.STANDS, at) for at in (0.0, 0.7, 33.3)}, {b"still0"})
        self.shows(6.5, 0.3, b"off")
        self.assertEqual(self.moves.body(bots.STANDS, 0.0), b"still0")

    def test_who_shoots_shows_how_to_aim(self):
        """The weapon goes up in the first moment after a shot, and down again after the last one: only in between it is right."""
        self.shows(0.0, 2, b"stand")
        shot = self.now
        for after, name in (0.02, b"low"), (0.1, b"rises"), (0.2, b"up"), (0.3, b"sinks"), (0.8, b"lower"):
            self.moves.learn((self.x, 0.0, 0.0), name, shot + after, shot)
        self.assertEqual(self.moves.body(bots.AIMS, 0.0), b"up")
        self.assertEqual(self.moves.body(bots.STANDS, 0.0)[:5], b"stand")
        for step in range(8):  # he holds the trigger: never more than a tenth of a second since the last shot
            self.moves.learn((self.x, 0.0, 0.0), b"burst%d" % step, shot + 3.05 + step * 0.1, shot + 3.0 + step * 0.1)
        self.assertEqual(self.moves.body(bots.AIMS, 0.0), b"burst7")

    def test_a_run_with_the_weapon_up_is_none(self):
        self.shows(6.5, 5, b"run", True)
        self.assertEqual(self.moves.body(bots.RUNS, 0.0), b"")

    def test_too_short_or_not_on_his_feet(self):
        self.shows(6.5, 2, b"run")
        self.shows(2.0, 1, b"slow")
        self.shows(6.5, 2, b"run")
        self.moves.learn(None, b"jump", self.now + TICK)
        self.shows(6.5, 2, b"run")
        self.now += 5
        self.shows(6.5, 2, b"run")
        self.assertEqual(self.moves.known, {})


if __name__ == "__main__":
    unittest.main()
