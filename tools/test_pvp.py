"""Players who fight each other (server/pvp.py) without the game: python -I tools/test_pvp.py. Needs your own runtime/tables, see simfight.py."""
import os
import sys
import time
import types
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import combat  # noqa: E402
import prologue  # noqa: E402
import pvp  # noqa: E402

RIFLE = "aw16t01"


class Pvp(unittest.TestCase):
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

    def uses(self, one, who, spell, skill, weapon=None):
        """An ability, or a sword, that hits him. Returns what it cost."""
        one.abilities.spells["7"], one.abilities.skills["7"] = spell, skill
        if weapon:
            one.ammo["kinetic"][1] = weapon
        before = self.lost(who)
        who.combat.hurt = 0.0
        self.shoots(one, who)
        return self.lost(who) - before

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


if __name__ == "__main__":
    unittest.main()
