"""Players who fight each other (server/pvp.py) without the game: python -I tools/test_pvp.py. Needs your own runtime/tables, see simfight.py."""
import os
import sys
import time
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import abilities  # noqa: E402
import combat  # noqa: E402
import kits  # noqa: E402
import lasting  # noqa: E402
import prologue  # noqa: E402
import pvp  # noqa: E402
import pvpbots  # noqa: E402

RIFLE = "aw16t01"


class Players(unittest.TestCase):
    """Two against one."""
    def setUp(self):
        self.proto = types.SimpleNamespace(transport=types.SimpleNamespace(sendto=lambda *args: None), sessions={})
        self.a, self.b, self.c = (self.player(aid, (float(aid), 0.0, 0.0)) for aid in "123")
        for one in (self.a, self.b, self.c):
            one.others.shown = {other.avatar_id: other for other in (self.a, self.b, self.c) if other is not one}
        self.kills = []
        for one, camp in ((self.a, 101), (self.b, 102), (self.c, 101)):
            one.others.pvp.enter(camp, lambda *args: self.kills.append(args))

    def player(self, aid, at):
        one = simfight.session()
        one.proto, one.calls, one.props = self.proto, [], {}
        one.call = lambda *args, **more: None
        one.entity_call = lambda name, *args, eid=None: one.calls.append((name, *args))
        one.set_props = lambda eid, props: one.props.update(props) if eid == one.avatar_id else None
        one.avatar.update(roleid=aid, name="P" + aid, teamLevel=60)
        one.avatar_id, one.position, one.last_seen = aid.encode() * 16, at, time.monotonic()
        one.arrived, one.space_id, one.reads = True, "same", 0.0
        one.slot, one.ammo = "kinetic", {"kinetic": ["gun", RIFLE, 30, 30]}
        one.combat.grow()
        one.combat.hurt = 0.0
        self.proto.sessions[aid] = one
        return one

    def shoots(self, one, who, part="Bip001 Spine", number="7"):
        """As the client reports it."""
        hit = {prologue.KEY_TARGET_ID: who.avatar_id.decode(), combat.KEY_HIT_PART: part, combat.KEY_HIT_POS: [0.0, 1.0, 0.0]}
        one.cs_SkillLite__HandleTotalSkillLiteEventFromRPC(one.avatar_id, [[one.avatar_id.decode(), prologue.CMD_HIT, {combat.KEY_ID: number, 0: [hit]}]])

    def lost(self, one):
        return sum(one.combat.full.values()) - sum(one.combat.life.values())

    def uses(self, one, who, spell, skill, weapon=None):
        """An ability, or a sword, that hits him. Returns what it cost."""
        one.abilities.spells["7"], one.abilities.skills["7"] = spell, skill
        if weapon:
            one.ammo["kinetic"][1] = weapon
        before = self.lost(who)
        who.combat.hurt = 0.0
        self.shoots(one, who)
        return self.lost(who) - before


class Pvp(Players):
    def test_all_are_the_same(self):
        self.assertEqual([one.combat.full for one in (self.a, self.b)], [{"hp": 250.0, "shield": 500.0}] * 2)
        self.assertEqual((self.a.props["camp"], self.b.props["camp"]), (101, 102))

    def test_a_shot_costs_what_it_does_against_players(self):
        self.shoots(self.a, self.b)
        self.assertAlmostEqual(self.lost(self.b), 35.4816, 3)
        self.assertEqual(self.b.combat.life["hp"], 250.0)  # the shield first
        name, hints = next(call for call in self.a.calls if call[0] == "Behavior.ShowDamageHintList")
        self.assertAlmostEqual(hints[0][2], 35.4816, 3)
        self.assertIn("Behavior.OnHitServer", [call[0] for call in self.b.calls])

    def test_head_and_distance(self):
        near, far = (pvp.costs(RIFLE, {}, away)[0] for away in (18.0, 38.0))
        self.assertAlmostEqual(far / near, 0.7)
        self.assertEqual(pvp.costs(RIFLE, {}, 500.0)[0], far)
        self.assertAlmostEqual(pvp.costs(RIFLE, {combat.KEY_HIT_PART: "Bip001 Head"}, 1.0)[0] / near, 1.35)

    def test_nobody_else(self):
        self.shoots(self.a, self.c)  # his own side
        self.b.space_id = "another"
        self.shoots(self.a, self.b)
        self.b.space_id = "same"
        self.b.others.pvp.leave()
        self.shoots(self.a, self.b)
        self.assertEqual([self.lost(one) for one in (self.b, self.c)], [0.0, 0.0])
        self.assertEqual(self.b.props["camp"], pvp.NORMAL)
        self.assertEqual(self.b.combat.full["hp"] > 250.0, True)

    def test_he_dies_once(self):
        self.a.handbook.props()
        for _ in range(60):
            self.shoots(self.a, self.b)
        self.assertTrue(self.b.combat.dead)
        self.assertEqual(self.a.handbook.diaries.listening[93038], 1)
        self.assertEqual([(kill[0], kill[1], kill[2]) for kill in self.kills], [(self.b, self.a, RIFLE)])
        self.b.combat.stand_up(0.0)
        self.shoots(self.a, self.b)  # nothing hurts him for a moment
        self.assertEqual(self.lost(self.b), 0.0)

    def test_abilities_have_their_own_numbers_against_players(self):
        self.assertAlmostEqual(self.uses(self.a, self.b, 1194, 1), 250.0)  # the fist: common_melee_01, PVPVal
        self.assertAlmostEqual(self.uses(self.a, self.b, 1284, 2), 189.0)  # Wolf's strike: 308_a1_04
        self.assertEqual(self.uses(self.a, self.b, 999999, 3), 0.0)  # one that hurts nobody
        self.assertEqual(self.uses(self.a, self.c, 1194, 1), 0.0)  # his own side
        self.assertEqual(self.a.abilities.number("@308_a1_04"), 189.0)
        self.a.others.pvp.leave()
        self.assertEqual(self.a.abilities.number("@308_a1_04"), 420.0)

    def test_nobody_hits_while_one_of_them_loads(self):
        for one in self.a, self.b:
            one.arrived = False
            self.assertEqual(self.uses(self.a, self.b, 1194, 1), 0.0)
            self.a.abilities.spells.clear()
            self.shoots(self.a, self.b)
            self.assertEqual(self.lost(self.b), 0.0)
            one.arrived = True

    def test_a_sword(self):
        light = self.uses(self.a, self.b, 1, 110001, "aw12c01")
        self.assertGreater(light, 50.0)
        self.b.combat.life = dict(self.b.combat.full)
        self.a.abilities.blow = 1.5
        self.assertAlmostEqual(self.uses(self.a, self.b, 1, 110002), light * 1.5)

    def test_the_dead_do_not_shoot(self):
        self.a.combat.dead = True
        self.shoots(self.a, self.b)
        self.assertEqual(self.lost(self.b), 0.0)


class Lasting(Players):
    """What goes on hurting another player (server/lasting.py)."""
    def keep(self, sent, path, value):
        """As the client does it: a new entry for a buff that it has already changes nothing, only its fields do."""
        if path[1].startswith("BuffLite_") and len(path) == 4:
            sent[path[:3]][path[3]] = value
        elif not (path[1].startswith("BuffLite_") and value and sent.get(path)):
            sent[path] = value

    def setUp(self):
        super().setUp()
        self.now = time.monotonic()
        for module in lasting, pvp, kits:
            change = patch.object(module, "time", types.SimpleNamespace(monotonic=lambda: self.now, time=lambda: self.now))
            change.start()
            self.addCleanup(change.stop)
        for one in (self.a, self.b, self.c):
            one.sent = {}
            one.guids = {other.avatar_id: n for n, other in enumerate((self.a, self.b, self.c))}
            one.set_attr = lambda eid, path, value, oper=None, one=one: self.keep(one.sent, (eid, *path), value)
            one.others.shows = lambda one=one: [other for other in (self.a, self.b, self.c) if other is not one]

    def go(self, seconds):
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            for one in (self.a, self.b, self.c):
                one.others.pvp.tick(self.now)

    def become(self, one, role):
        one.characters = types.SimpleNamespace(role=role)
        one.traits.role = role
        one.traits.kit = kits.of(one.traits)
        return one.traits.kit

    def buff(self, viewer, who, number):
        return viewer.sent.get((who.avatar_id, "BuffLite_syncBuffData", number))

    def burn(self, one, who):
        return self.uses(one, who, 1143, 1792)

    def test_the_flames_of_wolf(self):
        self.assertAlmostEqual(self.burn(self.a, self.b), 104.0)  # 308_a2_03
        for viewer in (self.a, self.b, self.c):
            self.assertEqual(self.buff(viewer, self.b, abilities.FIRE)["casterID"], self.a.avatar_id.decode())
        self.b.calls.clear()
        self.go(3.05)
        self.assertAlmostEqual(self.lost(self.b), 104.0 + 3 * 8.0)  # 308_a2_05, not the 18 against enemies
        self.assertNotIn("Behavior.OnHitServer", [call[0] for call in self.b.calls])
        self.go(10.0)
        self.assertAlmostEqual(self.lost(self.b), 104.0 + 8 * 8.0)  # 308_a2_04: eight seconds
        self.assertIsNone(self.buff(self.b, self.b, abilities.FIRE))
        self.assertIsNone(self.buff(self.a, self.b, abilities.FIRE))

    def test_a_second_fire_makes_it_longer_and_not_stronger(self):
        self.burn(self.a, self.b)
        self.go(4.05)
        self.b.combat.life = dict(self.b.combat.full)
        self.burn(self.a, self.b)
        self.go(20.0)
        self.assertAlmostEqual(self.lost(self.b), 104.0 + 8 * 8.0)

    def test_not_his_own_side(self):
        self.assertEqual(self.burn(self.a, self.c), 0.0)
        self.go(3.0)
        self.assertEqual((self.lost(self.c), self.c.others.pvp.ails.on), (0.0, {}))

    def test_whoever_dies_of_it(self):
        self.burn(self.a, self.b)
        self.b.combat.life = {"hp": 5.0, "shield": 0.0}
        self.a.combat.dead = True  # it burns on without him
        self.go(3.0)
        self.assertTrue(self.b.combat.dead)
        self.assertEqual([(kill[0], kill[1], kill[4]) for kill in self.kills], [(self.b, self.a, 1792)])
        self.assertEqual(self.b.others.pvp.ails.on, {})
        self.assertIsNone(self.buff(self.b, self.b, abilities.FIRE))

    def test_it_ends_with_the_match_and_with_who_leaves(self):
        for end in (lambda: setattr(self.b.others.pvp, "over", True), lambda: self.a.others.pvp.leave(), lambda: self.b.others.pvp.leave(),
                    lambda: self.a.others.shown.pop(self.b.avatar_id)):
            with self.subTest():
                self.setUp()
                self.burn(self.a, self.b)
                before = self.lost(self.b)
                end()
                before = self.lost(self.b) if self.b.others.pvp.camp is None else before
                self.go(3.0)
                self.assertAlmostEqual(self.lost(self.b), before)
                self.assertEqual(self.b.others.pvp.ails.on, {})
                self.assertIsNone(self.buff(self.b, self.b, abilities.FIRE))

    def test_scorched(self):
        self.become(self.a, "h207")
        ails = self.b.others.pvp.ails
        ails.add(self.a, lasting.SCORCHED, 2)
        ails.add(self.a, lasting.SCORCHED, 9)
        self.assertEqual(self.buff(self.a, self.b, 1988)["stackNum"], 6)  # 207_b1_04
        self.go(1.05)
        self.assertAlmostEqual(self.lost(self.b), 2 * 6 * 3.0)  # twice a second, 207_b1_01 for each stack
        self.b.combat.life = dict(self.b.combat.full)
        self.uses(self.a, self.b, 1572, 2147)  # Funerary Flames: the other 16 times at once
        self.assertAlmostEqual(self.lost(self.b), 500.0 + (270.0 + 16 * 18.0 - 500.0) * combat.HEALTH_RATE)
        self.go(5.0)
        self.assertEqual(ails.on, {})

    def test_her_barrier(self):
        kit = self.become(self.a, "h207")
        kit.walls = [[self.b.position, self.now + 12.0, 0, 0.0, "wall"]]
        self.go(0.1)
        self.assertEqual(self.buff(self.b, self.b, 1988)["stackNum"], 2)
        self.go(2.0)
        self.assertEqual(self.buff(self.b, self.b, 1988)["stackNum"], 4)
        self.assertEqual(self.c.others.pvp.ails.on, {})

    def test_the_barrier_of_kabr(self):
        kit = self.become(self.a, "h202")
        kit.walls = [[self.b.position, self.now + 10.0, 0, 0.0, "wall"]]
        self.go(1.0)
        self.assertAlmostEqual(self.lost(self.b), 2 * 22.0)  # 202_a1_04 every 202_a1_05 seconds
        self.b.position = (50.0, 0.0, 0.0)
        self.go(1.0)
        self.assertAlmostEqual(self.lost(self.b), 2 * 22.0)

    def test_residue_needs_the_drone(self):
        kit = self.become(self.a, "h309")
        self.uses(self.a, self.b, 107, 2805)
        self.assertEqual(self.b.others.pvp.ails.on, {})
        kit.drones[kit.BOOST] = [1, self.now + 20.0, self.now, (0.0, 0.0, 0.0)]
        self.uses(self.a, self.b, 107, 2805)
        self.uses(self.a, self.b, 107, 2805)
        before = self.lost(self.b)
        self.go(5.0)
        self.assertAlmostEqual(self.lost(self.b) - before, 3 * 2 * 7.0)  # 309_a2_10 for each stack, 309_a2_07 seconds


if __name__ == "__main__":
    unittest.main()
