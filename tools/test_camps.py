"""The same enemies for everybody in the open world (server/camps.py) without the game: python -I tools/test_camps.py. Needs your own runtime/tables,
see simfight.py. The groups of the place are made up here, so it needs no level scripts."""
import asyncio
import os
import sys
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import combat  # noqa: E402
import copies  # noqa: E402
import enemies  # noqa: E402
import gate  # noqa: E402
import shields  # noqa: E402

PLACE, HERE, AWAY = 100201, (0.0, 0.0, 0.0), (500.0, 0.0, 0.0)
KNOWN = simfight.gate.game_table("BasePrefab/MonsterPrefab")
FOE = next((name for name in sorted(KNOWN) if name.startswith("Common_Fallen_Dreg_Pistol")), None)
TANK = next((name for name in sorted(simfight.gate.game_table("MonsterMultiEntityData"))
             if name in KNOWN and any(part in KNOWN for part in simfight.gate.game_table("MonsterMultiEntityData")[name].get("Children_PrefabID", []))), None)
SEES = enemies.IN_SIGHT


class Loop:
    """Instead of the clock of the server: what comes later waits here."""
    def __init__(self):
        self.later = []

    def call_later(self, wait, what, *args):
        self.later.append((what, args))

    def run(self):
        now, self.later = self.later, []
        for what, args in now:
            what(*args)


@unittest.skipUnless(FOE and TANK, "needs runtime/tables")
class Camps(unittest.TestCase):
    def setUp(self):
        self.proto = types.SimpleNamespace(transport=types.SimpleNamespace(sendto=lambda *args: None), sessions={})
        self.addCleanup(patch.stopall)
        self.loop = Loop()
        patch.object(asyncio, "get_running_loop", lambda: self.loop).start()
        patch.object(enemies, "level_groups", lambda spaceno: [enemies.Group([FOE, FOE], [20.0, 0.0, 0.0], 0.0), enemies.Group([TANK], [0.0, 0.0, 30.0], 0.0)]).start()
        simfight.clock[0] = 1000.0

    def player(self, aid, at=HERE, level=60, offline=False, arrives=True):
        one = simfight.session()
        for name in ("entity_call", "set_props", "set_attr"):  # the real ones
            delattr(one, name)
        one.heard = []
        one.send = lambda method, body=b"", quiet=False: one.heard.append((method, body))
        one.proto, one.spaceno, one.avatar["roleid"], one.avatar["name"], one.avatar_id = self.proto, PLACE, aid, "P" + aid, aid.encode() * 16
        one.guids[one.avatar_id], one.avatar["teamLevel"], one.offline = int(aid), level, offline
        one.space_id, one.position, one.last_seen = "space" + aid, at, simfight.clock[0]
        one.combat.full = one.combat.life = {"hp": 1e6, "shield": 0.0}
        self.proto.sessions[aid] = one
        if arrives:
            self.arrive(one)
        return one

    def arrive(self, one):
        one.arrived = True
        one.enemies.arrive()
        one.enemies.tick()

    def tick(self, seconds=0.1):
        simfight.clock[0] += seconds
        for one in self.proto.sessions.values():
            one.last_seen = simfight.clock[0]
            one.enemies.tick()

    @staticmethod
    def ids(one, key=0):
        """The enemies of a group that a player has."""
        return [e.eid for group in one.enemies.near() if group.key == key for e in group.members if e.eid in one.guids]

    @staticmethod
    def heard(one, eid, method=None):
        guid, found = one.guids.get(eid) or one.old, []
        for name, body in one.heard:
            said = gate.pb_parse(body)
            if name != "update_aoi_info" and said.get({"entity_method": 2, "area_create_entity": 3, "update_aoi_guid": 5}.get(name, 1), [None])[0] == guid:
                found.append(name)
        return found if method is None else found.count(method)

    def kill(self, one, eid):
        one.damage(eid, {combat.KEY_HIT_POS: [0, 0, 0]}, 1e9)

    # ---- together ----
    def test_the_same_ones(self):
        a, b = self.player("1"), self.player("2", (5.0, 0.0, 0.0))
        self.assertEqual(len(self.ids(a)), 2)
        self.assertEqual([self.ids(a), self.ids(a, 1)], [self.ids(b), self.ids(b, 1)])
        for eid in [*self.ids(a), *a.parts]:
            self.assertEqual(a.guids[eid], b.guids[eid])
            self.assertEqual(self.heard(b, eid, "area_create_entity"), 1)
        self.assertEqual(a.parts, b.parts)
        self.assertTrue(a.parts)
        said = [gate.pb_parse(body) for name, body in b.heard if name == "area_create_entity"]
        self.assertEqual({one[12][0] for one in said}, {b"space2"})  # his own space, not that of the owner

    def test_alone_nothing_changes(self):
        a = self.player("1")
        self.assertFalse(a.camps.shared or a.camps.visits)
        self.kill(a, self.ids(a)[0])
        self.assertEqual(len([m for m in a.monsters.values() if m > 0]), 2)

    def test_not_for_others(self):
        a, b = self.player("1"), self.player("2", offline=True)
        c = self.player("3", arrives=False)
        c.copy = 2
        self.arrive(c)
        for one in (b, c):
            self.assertEqual(len(self.ids(one)), 2)
            self.assertFalse(set(self.ids(a)) & set(self.ids(one)))
        before = len(b.heard), len(c.heard)
        self.kill(a, self.ids(a)[0])
        self.assertEqual((len(b.heard), len(c.heard)), before)

    def test_private_things_stay_private(self):
        a, b = self.player("1"), self.player("2")
        b.heard.clear()
        a.create_in_space("Npc", {}, HERE)
        mine = a.enemies.add(FOE, [1.0, 0.0, 1.0])
        self.assertNotIn("area_create_entity", [name for name, _ in b.heard])
        self.assertNotIn(mine, b.guids)
        a.damage(mine, {combat.KEY_HIT_POS: [0, 0, 0]}, 1.0)
        self.assertNotIn(mine, b.monsters)

    def test_health_is_the_same(self):
        a, b = self.player("1"), self.player("2")
        eid = self.ids(a)[0]
        for one, other in ((a, b), (b, a)):
            before = one.monsters[eid]
            one.damage(eid, {combat.KEY_HIT_POS: [0, 0, 0]}, 1.0)
            self.assertLess(one.monsters[eid], before)
            self.assertEqual(a.monsters[eid], b.monsters[eid])
            self.assertIn("update_aoi_props", self.heard(other, eid))

    def test_who_comes_later_gets_it_as_it_is(self):
        a = self.player("1")
        boss = self.ids(a, 1)[0]
        a.damage(boss, {combat.KEY_HIT_POS: [0, 0, 0]}, a.monsters[boss] / 2)
        a.set_attr(boss, ["BuffLite_syncBuffData", 7], {"buffID": "x"}, gate.PROP_AMAP)
        a.set_attr(boss, ["BuffLite_syncBuffData", 8], {"buffID": "y"}, gate.PROP_AMAP)
        a.set_attr(boss, ["BuffLite_syncBuffData", 8], None)
        a.enemies.find(boss).pos = [3.0, 0.0, 33.0]
        a.shields.on[boss] = shields.Shield(1, 50.0)
        b = self.player("2")
        self.assertEqual(b.monsters[boss], a.monsters[boss])
        self.assertLess(b.monsters[boss], b.full[boss])
        self.assertEqual(b.camps.notes[boss][1]["hp"], a.monsters[boss])
        self.assertIs(b.shields.on[boss], a.shields.on[boss])
        self.assertEqual(b.places[boss], [3.0, 0.0, 33.0])
        self.assertEqual(self.heard(b, boss).count("update_aoi_props"), 1)  # one effect, the other one is over
        self.assertEqual(self.heard(a, boss).count("area_create_entity"), 1)

    def test_who_is_attacked(self):
        a, b = self.player("1", (0.0, 0.0, 0.0)), self.player("2", (22.0, 0.0, 0.0))
        eid = self.ids(a)[0]
        enemy = a.enemies.find(eid)
        b.cs_Perception__UpdateCandidateDataPacked(eid, "", SEES)
        self.assertEqual(enemy.eyes.get(b), SEES)
        self.tick()
        self.assertIs(enemy.whom, b)
        self.tick(5)
        self.assertTrue(enemy.group.alert)
        self.assertIn(enemy, a.combat.enemies)
        self.assertIn(enemy, b.combat.enemies)
        b.combat.dead = True
        self.tick()
        self.assertIsNone(enemy.whom)

    # ---- the dead ----
    def test_gone_for_all_even_if_the_killer_leaves(self):
        a, b = self.player("1"), self.player("2")
        eid = self.ids(a)[0]
        guid = a.guids[eid]
        self.kill(b, eid)
        self.assertEqual(a.monsters[eid], 0)
        b.camps.part()
        self.assertNotIn(eid, b.guids)
        self.loop.run()
        self.assertNotIn(eid, a.guids)
        self.assertNotIn(eid, a.monsters)
        self.assertNotIn(guid, a.camps.shared)

    def test_a_body_is_not_for_who_comes_later(self):
        a, b = self.player("1"), self.player("2", arrives=False)
        dead, alive = self.ids(a)
        self.kill(a, dead)
        self.arrive(b)  # he was still loading
        self.assertEqual(self.ids(b), [alive])
        self.loop.run()
        self.tick()
        self.assertEqual(self.ids(a), [alive])

    def test_loot_for_who_has_helped(self):
        a, b, c = self.player("1"), self.player("2"), self.player("3")
        eid, got = self.ids(a)[0], []
        for one in (a, b, c):
            one.rewards.leave = lambda *args, one=one: got.append(one)
        a.damage(eid, {combat.KEY_HIT_POS: [0, 0, 0]}, 1.0)
        self.kill(b, eid)
        self.assertEqual(len(got), 2)
        self.assertEqual(set(got), {a, b})

    def test_they_come_back_for_all_at_once(self):
        a, b = self.player("1"), self.player("2")
        for eid in self.ids(a):
            self.kill(a, eid)
        self.loop.run()
        self.tick()
        self.assertEqual((self.ids(a), self.ids(b)), ([], []))
        self.tick(enemies.RETURN / 2)
        a.camps.part()  # who has killed them goes, and somebody else comes: still nobody there
        del self.proto.sessions["1"]
        c = self.player("3")
        self.assertEqual((self.ids(b), self.ids(c)), ([], []))
        self.tick(enemies.RETURN / 2 + 1)
        self.tick()
        self.assertEqual(len(self.ids(b)), 2)
        self.assertEqual(self.ids(b), self.ids(c))

    def test_the_time_does_not_start_again(self):
        """Everybody is away for a moment: only the copy remembers. But who comes into an empty place finds all of them."""
        a, b = self.player("1"), self.player("2", AWAY)
        for eid in self.ids(a):
            self.kill(a, eid)
        a.camps.part()
        del self.proto.sessions["1"]
        b.position = HERE
        self.tick()
        self.assertEqual(self.ids(b), [])
        b.camps.part()
        del self.proto.sessions["2"]
        self.assertEqual(len(self.ids(self.player("3"))), 2)

    def test_nobody_new_before_the_bodies_are_gone(self):
        a, b = self.player("1"), self.player("2", arrives=False)
        for eid in self.ids(a):
            self.kill(a, eid)
        self.arrive(b)
        self.assertEqual(self.ids(b), [])
        a.camps.part()
        del self.proto.sessions["1"]
        self.tick()
        self.assertEqual(self.ids(b), [])

    def test_the_time_counts_from_the_last_one(self):
        a = self.player("1")
        for eid in self.ids(a):
            self.kill(a, eid)
        self.tick(6)
        self.loop.run()
        self.tick()
        group = a.enemies.groups[0]
        self.assertEqual((group.members, group.back, a.camps.due(group)), ([], 1000.0 + enemies.RETURN, 1000.0 + enemies.RETURN))

    def test_no_loot_for_nothing(self):
        a, b = self.player("1"), self.player("2")
        eid, got = self.ids(a)[0], []
        for one in (a, b):
            one.rewards.leave = lambda *args, one=one: got.append(one)
        a.damage(eid, {combat.KEY_HIT_POS: [0, 0, 0]}, 0.0)
        self.kill(b, eid)
        self.assertEqual(got, [b])

    # ---- going ----
    def check_owner(self, one, *others):
        for key in (0, 1):
            group = next(group for group in one.enemies.groups if group.key == key)
            self.assertIs(group.owner, one)
            self.assertEqual(set(group.guests), set(others))
            for e in group.members:
                self.assertNotIn(None, [e.eyes.get(who) for who in e.eyes if who is one])
                self.assertIsNot(e.whom, one)

    def test_the_owner_leaves(self):
        a, b, c = self.player("1"), self.player("2"), self.player("3", (0.0, 0.0, 5.0))
        boss, ids = self.ids(a, 1)[0], self.ids(a)
        b.damage(boss, {combat.KEY_HIT_POS: [0, 0, 0]}, 1.0)
        left = b.monsters[boss]
        a.enemies.look(a.enemies.find(ids[0]), SEES)
        b.heard.clear(), c.heard.clear()
        a.camps.part()
        del self.proto.sessions["1"]
        owner = next(one for one in (b, c) if one.enemies.groups[0].owner is one and one.enemies.groups[0].members)
        self.assertEqual((self.ids(b), self.ids(c)), (ids, ids))
        self.assertEqual((b.monsters[boss], c.monsters[boss]), (left, left))
        self.assertFalse([name for one in (b, c) for name, _ in one.heard if name in ("area_create_entity", "update_aoi_guid")])
        self.assertFalse(a.monsters or a.camps.shared or a.camps.visits)
        self.assertNotIn(a, owner.enemies.find(ids[0]).eyes)
        self.tick()
        self.tick()
        self.kill(b, ids[0])
        self.assertEqual(c.monsters[ids[0]], 0)
        d = self.player("4")
        self.assertEqual(self.ids(d), [ids[1]])

    def test_the_owner_walks_away_and_comes_back(self):
        a, b = self.player("1"), self.player("2")
        ids = self.ids(a)
        a.old = a.guids[ids[0]]
        a.position = AWAY
        self.tick()
        self.assertEqual((self.ids(a), self.ids(b)), ([], ids))
        self.check_owner(b)
        self.assertEqual(self.heard(a, ids[0]).count("update_aoi_guid"), 1)
        self.assertNotIn("update_aoi_guid", self.heard(b, ids[0]))
        self.assertFalse(b.camps.shared)
        a.position = HERE
        self.tick()
        self.assertEqual(self.ids(a), ids)
        self.check_owner(b, a)

    def test_who_has_come_back_is_found(self):
        a, b = self.player("1"), self.player("2")
        for one, where in ((a, AWAY), (b, AWAY), (a, HERE)):
            one.position = where
            self.tick()
        self.assertEqual(len(self.ids(a)), 2)
        self.assertEqual(self.ids(self.player("3")), self.ids(a))

    def test_back_by_teleport(self):
        """He is not there yet, but his position is, and the server makes the enemies around it already."""
        a, b = self.player("1"), self.player("2")
        a.position = AWAY
        self.tick()
        ids = self.ids(b)
        a.position, a.arrived = HERE, False
        self.tick()
        a.arrived = True
        self.tick()
        self.assertEqual((self.ids(a), self.ids(b)), (ids, ids))
        self.check_owner(b, a)

    def test_a_guest_walks_away(self):
        a, b = self.player("1"), self.player("2")
        ids = self.ids(a)
        b.old = b.guids[ids[0]]
        a.enemies.look(a.enemies.find(ids[0]), SEES, b)
        b.position = AWAY
        self.tick()
        self.assertEqual((self.ids(a), self.ids(b)), (ids, []))
        self.assertNotIn(b, a.enemies.find(ids[0]).eyes)
        self.assertFalse(a.camps.shared)
        self.assertNotIn("update_aoi_guid", self.heard(a, ids[0]))

    def test_all_walk_away(self):
        a, b = self.player("1"), self.player("2")
        a.position = b.position = AWAY
        self.tick()
        self.tick()
        for one in (a, b):
            self.assertFalse(one.monsters or one.camps.shared or one.camps.visits)

    # ---- shots ----
    def test_shots_have_their_own_numbers(self):
        a, b = self.player("1"), self.player("2")
        mine = b.enemies.add(FOE, [1.0, 0.0, 1.0])
        gun = types.SimpleNamespace(skill="s", frame=0, snipes=False, aims=0)
        numbers = {one.combat.show_shot(one.enemies.find(eid), gun, "x") for one, eid in ((a, self.ids(a)[0]), (b, mine)) for _ in range(5)}
        self.assertEqual(len(numbers), 10)

    def test_a_shot_can_hit_everybody_once(self):
        a, b = self.player("1"), self.player("2")
        enemy, hits = a.enemies.find(self.ids(a)[0]), []
        for one in (a, b):
            one.combat.wound = lambda *args, one=one: hits.append(one)
        a.combat.loose(7, enemy, 1.0, "s")
        a.combat.bullets.clear()  # as if he had died
        b.combat.hit(7)
        a.combat.hit(7)
        self.assertEqual(hits, [b])
        for number in range(1000):
            a.combat.loose(number, enemy, 1.0, "s")
        self.assertEqual({len(a.combat.bullets), len(b.combat.bullets)}, {combat.SHOTS})

    def test_a_grenade_lands_though_the_owner_leaves(self):
        a, b = self.player("1"), self.player("2")
        enemy, landed = a.enemies.find(self.ids(a)[0]), []
        b.combat.shaken = lambda *args: landed.append(args)
        a.combat.loose(9, enemy, 1.0, "s")
        enemy.strike.append((simfight.clock[0] + 1, a.combat.land, 9, [0, 0, 0], {}, enemy))
        a.camps.part()
        b.combat.go_on(enemy, simfight.clock[0] + 2)
        self.assertEqual(len(landed), 1)
        self.assertFalse(b.combat.bullets or enemy.strike)

    def test_shots_do_not_follow_who_goes(self):
        a, b = self.player("1"), self.player("2")
        enemy, hits = a.enemies.find(self.ids(a)[0]), []
        for one in (a, b):
            one.combat.wound = lambda *args, one=one: hits.append(one)
        a.combat.loose(7, enemy, 1.0, "s")
        b.position = AWAY
        self.tick()
        a.combat.hit(7)
        b.combat.hit(7)
        self.assertEqual(hits, [a])

    def test_a_grenade_from_before_he_came(self):
        a = self.player("1")
        enemy, landed = a.enemies.find(self.ids(a)[0]), []
        a.combat.loose(9, enemy, 1.0, "s")
        enemy.strike.append((simfight.clock[0] + 1, a.combat.land, 9, [0, 0, 0], {}, enemy))
        b = self.player("2")
        b.combat.shaken = lambda *args: landed.append(args)
        a.camps.part()
        b.combat.go_on(enemy, simfight.clock[0] + 2)
        self.assertEqual(len(landed), 1)

    # ---- levels ----
    def test_levels(self):
        """Somebody new and somebody strong: each takes the share of its health that he would take alone, and each is hit as hard as alone."""
        a, b = self.player("1", level=60), self.player("2", level=5)
        enemy = a.enemies.find(self.ids(a)[0])
        self.assertEqual((a.camps.stronger(enemy), a.camps.harder(enemy)), (1.0, 1.0))
        self.assertAlmostEqual(b.camps.stronger(enemy) * combat.health(FOE, b.combat.scene, 5), a.full[enemy.eid])
        self.assertLess(b.camps.harder(enemy), 1.0)

    def test_the_client_has_lost_one(self):
        a, b = self.player("1"), self.player("2")
        eid = self.ids(a)[0]
        a.damage(eid, {combat.KEY_HIT_POS: [0, 0, 0]}, 1.0)
        a.heard.clear(), b.heard.clear()
        b.cs_Space__RefreshAoiEntityListToClient(b"", [eid.decode()])
        self.assertEqual(self.heard(b, eid), ["update_aoi_guid", "area_create_entity"])
        self.assertFalse(a.heard)
        self.assertIn(eid, b.guids)


if __name__ == "__main__":
    unittest.main()
