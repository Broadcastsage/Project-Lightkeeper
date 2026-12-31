"""The Prime Anomalies of Shifting Gates with two players (server/anomaly.py, server/trials.py) without the game: python -I tools/test_anomalies.py.
Needs your own runtime/tables and runtime/levels, see simfight.py."""
import os
import sys
import types
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import test_rivals  # noqa: E402
import anomaly  # noqa: E402
import enemies  # noqa: E402
import gate  # noqa: E402
import missions  # noqa: E402
import surprises  # noqa: E402
import trials  # noqa: E402
import trove  # noqa: E402

BOSSES = [(sector, name) for sector, those in anomaly.BOSSES.items() for name in those]


@unittest.skipUnless(missions.script(test_rivals.MAP) and trove.enemies(), "needs the level scripts of Shifting Gates")
class Anomalies(test_rivals.Rivals):
    def ready(self, sector, name, bots=0):
        """Both are in the sector, and he is there."""
        self.sector(sector=sector, bots=bots)
        for one in self.players:
            one.trove.map, one.position, one.laid = test_rivals.MAP, (0.0, 0.0, 0.0), []
            one.create_in_space = types.MethodType(gate.GateSession.create_in_space, one)

            def gone(eid, one=one):
                one.removed.append(eid)
                gate.GateSession.remove_entity(one, eid)
            one.remove_entity = gone
            one.trove.lay = lambda item, spot, one=one: one.laid.append(item)
            mine = anomaly.Anomaly(one.trove, sector, self.now + 1e9 + 40.0)
            mine.name = name
            mine.prefab, mine.picture = anomaly.BOSSES[sector][name]
            mine.key, mine.thing = next(entry for entry in one.trove.things.values() if entry[1].get("PrefabID") == mine.prefab)
            one.trove.hunt.all = [mine]
        self.pass_by(1.0)
        self.now += 45.0
        self.pass_by(1.0)
        found = [one.trove.hunt.all[0] for one in self.players]
        self.assertEqual({one.state for one in found}, {anomaly.ALIVE})
        return found

    def test_raider(self):
        sector, name = BOSSES[0]
        mine, _ = self.ready(sector, name, bots=16)
        a = self.players[0]
        match = a.trove.match
        squad = match.squad
        bot = next(one for one in squad.here if one.trove.camp == a.trove.camp)
        bot.trove.sector = sector
        self.goes_in(mine)
        squad.follow_arena(bot, a)
        boss = mine.fight.boss
        self.assertIs(bot.arena, mine.fight)
        self.assertEqual(mine.fight.shares, {a})
        bot.position = tuple(boss.pos)  # which of the four places his player comes to is chance, and one is too far to shoot from
        boss.eyes[a] = enemies.IN_SIGHT
        boss.arrival = None
        boss.immune = True
        self.assertNotIn((a, boss), squad.foes(bot))
        boss.immune = False
        self.assertIn((a, boss), squad.foes(bot))
        a.monsters[boss.eid] = 0
        squad.kills(bot, a, boss)
        self.assertEqual(a.laid, [anomaly.NUCLEUS])
        self.assertEqual(self.fell, [(a, anomaly.LEAVES)])
        self.assertFalse(a.trove.hunt.killed(boss))
        self.assertEqual(a.laid, [anomaly.NUCLEUS])
        self.assertFalse(squad.foes(bot))
        mine.out()
        squad.follow_arena(bot, a)
        self.assertIsNone(bot.arena)

    def pass_by(self, seconds):
        for _ in range(round(seconds / 0.2)):
            self.now += 0.2
            for one in self.players:
                one.last_seen = self.now
                one.trove.hunt.tick(self.now)

    def goes_in(self, one):
        """Through his gate. He stands beside the boss."""
        one.session.position = next(iter(one.doors))
        self.pass_by(0.2)
        self.assertTrue(one.inside)

    def weak(self, fight, share):
        """The boss has so much of his health left."""
        full = fight.session.full[fight.boss.eid]
        fight.session.monsters[fight.boss.eid] = full * share
        fight.session.set_props(fight.boss.eid, {"hp": full * share})
        for one in fight.sessions:
            one.monsters[fight.boss.eid] = full * share

    def dies(self, who, enemy):
        for one in self.players:
            if enemy.eid in one.monsters:
                one.monsters[enemy.eid] = 0
        who.trove.hunt.killed(enemy)

    def does(self, who, fight):
        """One player does what this boss wants of him, until he can be hurt again."""
        trial = fight.trial
        for key in trial.keys("透镜", "Destructible") if isinstance(trial, trials.Minotaur) else ():
            self.assertTrue(who.trove.hunt.hit(trial.copies[who][key]))
        for eid in [*trial.foes]:
            enemy = next(enemy for group in trial.groups for enemy in group.members if enemy.eid == eid)
            self.dies(who, enemy)
        if isinstance(trial, trials.Hydra):
            arms = who.trove.surprises
            self.assertEqual(len(arms.others), 3)
            arms.form, arms.carried = surprises.ARMS["LaserPrism"][0], b"skull"
            for _ in range(trials.RAYS):
                who.trove.hunt.hit(fight.boss.eid)
            arms.carried = None
        if isinstance(trial, trials.Shrieker):
            for key in [*trial.points]:
                who.position = trial.spot(key)
                self.pass_by(trials.HOLD + 1.0)
        if isinstance(trial, trials.TimedWard):
            self.pass_by(trials.TimedWard.SECONDS + 1.0)

    def test_one_fight_for_both(self):
        for sector, name in BOSSES:
            with self.subTest(boss=name):
                mine, theirs = self.ready(sector, name)
                a, b = self.players
                self.goes_in(mine)
                fight = mine.fight
                alone = a.full[fight.boss.eid]
                self.weak(fight, 0.9)
                self.goes_in(theirs)
                self.assertIs(theirs.boss, mine.boss)
                self.assertIn(fight.boss.eid, b.monsters)
                self.assertAlmostEqual(b.full[fight.boss.eid], 2 * alone)  # stronger, but not fresh
                self.assertAlmostEqual(b.monsters[fight.boss.eid], 1.9 * alone)
                self.pass_by(0.2)
                known = a.props[b"data"]["bossStatus", mine.key]
                self.assertEqual((known["camps"], known["bossState"]), ([101, 102], anomaly.FIGHT))
                self.weak(fight, 0.5)
                self.pass_by(0.4)
                trial = fight.trial
                self.assertEqual({key for key in trial.copies[a]}, {key for key in trial.copies[b]})
                self.assertEqual({*trial.copies[a]}, {*trial.there})
                self.assertTrue(all(any(enemy.eid in b.monsters for enemy in group.members) for group in trial.groups))
                a.position, a.removed = (5000.0, 0.0, 5000.0), []  # he has died, and is back in the sector
                things = [*trial.copies[a].values()]
                self.pass_by(0.6)
                self.assertFalse(mine.inside)
                self.assertIs(fight.host, theirs)
                self.assertTrue(all(group.owner is b for group in fight.groups))
                self.assertTrue({*things} <= {*a.removed})
                self.assertNotIn(fight.boss.eid, a.monsters)
                self.assertEqual(a.props[b"data"]["bossStatus", mine.key]["camps"], [102])
                self.does(b, fight)
                self.assertFalse(fight.boss.immune)
                self.dies(b, fight.boss)
                self.pass_by(0.4)
                self.assertEqual((mine.state, theirs.state), (anomaly.DEAD, anomaly.DEAD))
                self.assertEqual((a.laid, b.laid), ([], [anomaly.NUCLEUS]))
                self.assertTrue(theirs.exits)
                self.assertFalse(trial.there or any(trial.copies.values()))
                b.position = next(iter(theirs.exits))
                self.pass_by(0.4)
                self.assertFalse(theirs.inside)
                for one in self.players:
                    one.trove.hunt.finish()
                    self.assertFalse([group for group in one.enemies.groups if group.name == "anomaly" and group.members])
                    self.assertFalse(any(key.startswith("anomaly ") for key in one.camps.visits))

    def test_he_keeps_his_wounds_while_nobody_is_there(self):
        mine, theirs = self.ready("B", "女妖")
        a, b = self.players
        self.goes_in(mine)
        fight = mine.fight
        self.weak(fight, 0.5)
        self.pass_by(0.4)
        a.position = 5000.0, 0.0, 5000.0
        self.pass_by(0.4)
        self.assertEqual(a.props[b"data"]["bossStatus", mine.key]["bossState"], anomaly.ALIVE)
        self.goes_in(theirs)
        self.assertIs(theirs.fight, fight)
        self.pass_by(0.4)
        self.assertEqual({group.owner for group in fight.groups}, {b})
        self.assertEqual([*fight.trial.copies], [b])
        self.assertLess(b.monsters[fight.boss.eid], b.full[fight.boss.eid])

    def test_who_had_him_leaves_the_match(self):
        mine, theirs = self.ready("B", "女妖")
        a, b = self.players
        self.goes_in(mine)
        self.goes_in(theirs)
        self.pass_by(0.4)
        fight = mine.fight
        a.camps.part()
        a.trove.match = None
        self.players = [b]
        self.pass_by(0.4)
        self.assertEqual(fight.sessions, [b])
        self.assertIs(fight.group.owner, b)
        self.assertEqual(theirs.said[1], [102])

    def test_the_last_one_leaves_the_match(self):
        mine, theirs = self.ready("B", "女妖")
        a, b = self.players
        self.goes_in(mine)
        first = mine.fight
        a.position = 5000.0, 0.0, 5000.0
        self.pass_by(0.4)
        a.camps.part()
        a.trove.match = None
        self.players = [b]
        self.goes_in(theirs)  # there is another one for him
        self.assertIsNot(theirs.fight, first)
        self.assertEqual(b.monsters[theirs.boss.eid], b.full[theirs.boss.eid])

    def test_the_traps_of_the_wizard(self):
        mine, theirs = self.ready("C", "女巫")
        a, b = self.players
        self.goes_in(mine)
        self.goes_in(theirs)
        a.position = b.position = tuple(missions.place(mine.thing))
        self.pass_by(0.4)
        trial = mine.fight.trial
        traps = [key for key in trial.there if key in trial.keys("邪魔族陷阱", "HiveTrap")]
        self.assertEqual(len(traps), trials.SNARES)
        b.position = trial.spot(traps[0])
        self.pass_by(0.4)
        self.assertIs(trial.caught[traps[0]][0], b)
        self.assertTrue(a.trove.hunt.hit(trial.copies[a][traps[0]]))  # the other one frees him
        self.assertFalse(trial.caught)


for name in [name for name in dir(test_rivals.Rivals) if name.startswith("test_")]:
    setattr(Anomalies, name, None)  # those are in test_rivals.py

if __name__ == "__main__":
    unittest.main()
