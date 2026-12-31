"""Several players in one mission (server/crew.py) without the game: python -I tools/test_crew.py. Needs your own runtime/tables, see simfight.py."""
import asyncio
import collections
import math
import os
import sys
import time
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import chat  # noqa: E402
import contracts  # noqa: E402
import cordon  # noqa: E402
import courses  # noqa: E402
import crew  # noqa: E402
import enemies  # noqa: E402
import fireteams  # noqa: E402
import gate  # noqa: E402
import legacy  # noqa: E402
import leviathan  # noqa: E402
import others  # noqa: E402
import strikes  # noqa: E402
import prologue  # noqa: E402

PLAY = 1300201  # a strike of PIT
HAVEN, PIT, SPOT = 100101, 300301, (1.0, 2.0, 3.0)
FOE = next(iter(sorted(name for name in simfight.gate.game_table("BasePrefab/MonsterPrefab") if name.startswith("Common_Fallen_Dreg"))), None)


class Players(unittest.TestCase):
    def setUp(self):
        self.proto = types.SimpleNamespace(transport=types.SimpleNamespace(sendto=lambda *args: None), sessions={})
        self.a, self.b, self.c = (self.player(aid) for aid in "123")
        ex_data = {"dungeon": PIT}
        self.a.enter_space(PIT, SPOT, 0.0, ex_data)
        self.a.crew.take([self.b], SPOT, 0.0, ex_data)
        self.a.arrived = True
        for one in (self.a, self.b, self.c):
            one.heard.clear()

    def player(self, aid):
        one = simfight.session()
        for name in ("entity_call", "set_props", "set_attr"):  # the real ones
            delattr(one, name)
        one.heard = []
        one.send = lambda method, body=b"", quiet=False: one.heard.append((method, body))
        one.proto, one.spaceno, one.avatar["roleid"], one.avatar["name"], one.avatar_id = self.proto, HAVEN, aid, "P" + aid, aid.encode() * 16
        one.guids[one.avatar_id] = int(aid)
        one.space_id, one.arrived = "haven", True
        self.proto.sessions[aid] = one
        return one

    def arrive(self):
        self.b.arrived = True
        self.b.crew.arrived()

    @staticmethod
    def about(one, what):
        """What a client has heard about an entity: the methods."""
        guid = what[1]
        found = []
        for method, body in one.heard:
            said = gate.pb_parse(body)
            if (said.get(2, [None])[0] == guid if method == "entity_method" else said.get(3, [None])[0] == guid if method == "area_create_entity" else
                    said.get(5, [None])[0] == guid if method == "update_aoi_guid" else said.get(1, [None])[0] == guid):
                found.append(method)
        return found

    def thing(self, one):
        eid = one.create_in_space("SceneEffect", {"hp": 1}, SPOT)
        return eid, one.guids[eid]


class Crew(Players):
    @unittest.skipUnless(FOE, "needs runtime/tables")
    def test_a_character_keeps_its_id(self):
        """The client keeps by it what he has seen; a new one after each login, and Donovan's film came again."""
        avatar, other = {}, {}
        with patch.object(gate.DB, "save") as save:
            first = gate.entity(avatar)
            self.assertEqual((gate.entity(avatar), len(first), save.call_count), (first, 16, 1))
            self.assertNotEqual(gate.entity(other), first)

    def test_enemies_taken_away_while_he_travels(self):
        """Those behind Crota's portal are gone with the last player there, and he is on his way at that moment."""
        a = self.a
        a.reinforce([(FOE, SPOT, 0.0)])
        eid, group = a.helpers[-1], a.enemies.groups[-1]
        group.alert, group.members[0].way = True, [SPOT]
        a.monsters.pop(eid)
        a.remove_entity(eid)
        a.arrived, a.position = False, SPOT
        a.enemies.tick()

    def test_the_same_place(self):
        self.assertEqual((self.b.space_id, self.b.dungeon, chat.place(self.b)), (self.a.space_id, PIT, chat.place(self.a)))
        self.assertNotEqual(chat.place(self.c), chat.place(self.a))
        self.assertEqual(len(self.b.crew.members()), 2)

    def test_what_he_missed_on_the_way(self):
        thing = self.thing(self.a)
        self.a.set_props(thing[0], {"hp": 2})
        self.assertEqual(self.about(self.b, thing), [])
        self.assertFalse(self.a.crew.ready())
        self.arrive()
        self.assertTrue(self.a.crew.ready())
        self.assertEqual(self.about(self.b, thing), ["area_create_entity", "update_aoi_props"])
        self.assertEqual(self.about(self.a, thing), self.about(self.b, thing))
        self.assertEqual(self.b.guids[thing[0]], thing[1])

    def test_the_guest_is_there_before_the_host(self):
        """The film at the start comes when the host is there, and the client shows it when the loading screen closes. So that waits for him."""
        for first in (self.b, self.a):
            self.a.enter_space(PIT, SPOT, 0.0, {"dungeon": PIT})
            self.a.crew.take([self.b], SPOT, 0.0, {"dungeon": PIT})
            seen = []
            film = lambda: (self.a.set_attr(self.a.avatar_id, ["Movie_curMovie", "movieID"], "film"), self.a.entity_call("Match.MatchLoaded", eid=self.a.avatar_id))
            call, attr = (patch.object(self.b, "entity_call", lambda name, *args, eid=None: seen.append(name)),
                          patch.object(self.b, "set_attr", lambda eid, path, *more: seen.append(path[0])))
            with call, attr:
                for one in (first, self.b if first is self.a else self.a):
                    one.arrived = True
                    self.b.crew.arrived() if one is self.b else film()
            self.assertEqual([name for name in seen if name in ("Match.MatchLoaded", "Movie_curMovie")], ["Movie_curMovie", "Match.MatchLoaded"])

    def test_the_objective_goes_once(self):
        """When the host leaves, each guest is sent home, and that takes it from his screen. Twice is an error in the client."""
        self.arrive()
        self.a.strikes.node = "n"
        gone = []
        with patch.object(self.b, "set_attr", lambda eid, path, value, oper=None: gone.append(path) if path[-1] == "n" else None):
            self.a.enter_space(100101, [1.0, 2.0, 3.0], 0.0, {})
        self.assertEqual(gone, [["Task_taskUIControlNodes", "n"]])
        self.assertEqual(self.b.spaceno, 100101)

    def test_once_more_together(self):
        """The host starts it once more: the guest comes along, and still belongs to it."""
        self.arrive()
        self.a.strikes.node = "n"
        gone, real = [], self.b.set_attr
        note = patch.object(self.b, "set_attr", lambda eid, path, value, oper=None: gone.append(path) if path[-1] == "n" else real(eid, path, value, oper))
        enter = patch.object(self.a, "enter_dungeon", lambda dungeon, *args, **more: self.a.enter_space(dungeon, [1.0, 2.0, 3.0], 0.0, {"dungeon": dungeon}))
        with enter, note, patch.object(crew.Crew, "home", lambda guest: self.fail("sent home")):
            self.a.strikes.enter(1300201)
        self.assertEqual((self.a.crew.guests, self.b.crew.host, self.b.space_id), ([self.b], self.a, self.a.space_id))
        self.assertEqual(gone, [["Task_taskUIControlNodes", "n"]])
        self.arrive()
        thing = self.thing(self.a)
        self.assertEqual(self.about(self.b, thing), ["area_create_entity"])

    def test_once_more_with_some_of_them(self):
        """A fireteam: who comes along is not sent home before. Who does not, is."""
        self.arrive()
        for others, home in (([self.b], []), ([self.c], [self.b]), ([], [self.c]), (None, [])):
            sent = []
            enter = patch.object(self.a, "enter_dungeon", lambda dungeon, *args, **more: self.a.enter_space(dungeon, [1.0, 2.0, 3.0], 0.0, {"dungeon": dungeon}))
            with enter, patch.object(crew.Crew, "home", lambda guest: sent.append(guest.session)):
                self.a.strikes.enter(1300201, others)
            self.assertEqual((sent, self.a.crew.guests), (home, others or []))

    def test_things_are_for_all_and_the_rest_is_not(self):
        self.arrive()
        thing = self.thing(self.a)
        self.b.set_props(thing[0], {"hp": 2})  # whoever does it
        self.assertEqual(self.about(self.a, thing), ["area_create_entity", "update_aoi_props"])
        self.assertEqual(self.about(self.b, thing), ["area_create_entity", "update_aoi_props"])
        self.assertEqual(self.about(self.c, thing), [])
        before = len(self.b.heard)
        self.a.set_props(self.a.avatar_id, {"hp": 5.0})
        self.a.entity_call("Weapon.Something", eid=self.a.avatar_id)
        with self.a.crew.only():
            self.a.set_props(thing[0], {"hp": 3})
        self.assertEqual(len(self.b.heard), before)
        self.a.set_attr(self.a.avatar_id, ["Task_taskUIControlNodes", "n"], {"nodeID": "n"})  # the objective
        self.assertEqual(len(self.b.heard), before + 1)
        self.a.remove_entity(thing[0])
        self.assertEqual(self.about(self.b, thing)[-1], "update_aoi_guid")
        self.assertNotIn(thing[0], self.b.guids)

    @unittest.skipUnless(FOE, "no tables")
    def test_one_health_for_both(self):
        self.arrive()
        foe = self.a.enemies.add(FOE, SPOT, 0.0, 100.0)
        with patch.object(self.b.shields, "catch", lambda eid, amount, *rest: (amount, {})):
            self.b.damage(foe, {}, 30.0)
        self.assertEqual((self.a.monsters[foe], self.b.monsters[foe]), (70.0, 70.0))
        self.assertIs(self.b.enemies.find(foe), self.a.enemies.find(foe))

    @unittest.skipUnless(FOE, "no tables")
    def test_guest_kills_the_last_exploding_enemy(self):
        self.arrive()
        self.a.mission, self.a.step = PIT, 0
        for kind in ("Common_Hive_Thrall_Cursed_Normal", "Common_Fallen_Shank_Exploder_Normal"):
            with self.subTest(kind=kind):
                eid = self.a.enemies.add(kind, SPOT, 0.0, 100.0)
                enemy = self.a.enemies.find(eid)
                self.assertTrue(enemy.bursts)
                self.a.fight = [eid]
                with (patch.object(prologue, "story_of", lambda mission: [{"fight": "wave"}] if mission else ()),
                      patch("asyncio.get_running_loop") as loop, patch.object(self.a, "later") as later):
                    self.b.damage(eid, {}, 1e9)
                self.assertEqual(self.a.monsters[eid], 0.0)
                later.assert_called_once_with(prologue.PAUSE, 0, self.a.held)
                self.assertIn(self.a.combat.blast, [call.args[1] for call in loop.return_value.call_later.call_args_list])

    def test_the_objective_on_the_way(self):
        path = ["Task_taskUIControlNodes", "n"]
        self.a.set_attr(self.a.avatar_id, path, {"nodeID": "n"})
        self.assertEqual(self.b.heard, [])
        self.arrive()
        self.b.arrived = False  # he is being moved: the client still listens
        self.a.set_attr(self.a.avatar_id, [*path, "result"], 1)
        self.assertEqual([method for method, _ in self.b.heard if method == "update_aoi_props"], ["update_aoi_props"] * 2)

    @unittest.skipUnless(FOE, "no tables")
    def test_new_enemies_spread_over_the_team(self):
        """Side by side, both get some of them. Somebody far away does not."""
        self.arrive()
        foes = self.a.enemies
        def chosen():
            found = collections.Counter()
            for _ in range(60):
                foe = foes.find(foes.add(FOE, SPOT, 0.0, 100.0))
                foes.choose(foe, next(g for g in foes.groups if foe in g.members))
                found[foes.target(foe) is self.b] += 1
            return found
        self.a.position, self.b.position = (21.0, 2.0, 3.0), (22.0, 2.0, 3.0)
        found = chosen()
        self.assertTrue(found[True] and found[False], found)
        self.b.position = (300.0, 2.0, 3.0)
        self.assertEqual(chosen()[True], 0)

    def test_turrets_and_a_guest_who_leaves(self):
        """A turret goes for whom its body goes for, also before the alarm. When the guest leaves, both go for the host."""
        foes = self.a.enemies
        foe = foes.find(foes.add(FOE, SPOT, 0.0, 100.0))
        turret = types.SimpleNamespace(eid=foe.eid, whom=None, eyes={self.b: 1})
        foe.parts = [turret]
        group = next(g for g in foes.groups if foe in g.members)
        self.a.position, self.b.position = (60.0, 2.0, 3.0), (11.0, 2.0, 3.0)
        foes.choose(foe, group)
        self.assertEqual((foes.target(foe), foe.fresh), (self.a, True))  # the guest is loading
        self.arrive()
        self.b.position = (11.0, 2.0, 3.0)
        foes.choose(foe, group)
        self.assertEqual((foe.whom, turret.whom), (self.b, self.b))
        self.b.crew.leave()
        self.assertEqual((foe.whom, turret.whom, turret.eyes), (None, None, {}))

    def test_whom_an_enemy_goes_for(self):
        self.arrive()
        foes, sight = self.a.enemies, enemies.IN_SIGHT
        foe = foes.find(foes.add(FOE, SPOT, 0.0, 100.0))
        group = next(g for g in foes.groups if foe in g.members)
        self.a.position, self.b.position = (21.0, 2.0, 3.0), (11.0, 2.0, 3.0)
        foes.look(foe, sight)
        foes.choose(foe, group)
        self.assertIs(foes.target(foe), self.a)  # the only one whom it sees
        foes.look(foe, sight, self.b)
        foes.choose(foe, group)
        self.assertIs(foes.target(foe), self.b)
        self.a.position = (10.0, 2.0, 3.0)
        foes.choose(foe, group)
        self.assertIs(foes.target(foe), self.b)  # hardly nearer
        self.b.combat.dead = True
        foes.choose(foe, group)
        self.assertIs(foes.target(foe), self.a)

    def test_mentor_strike(self):
        self.arrive()
        for one in (self.a, self.b):
            one.landed, one.damage = True, lambda *args: None
            one.characters.equips.setdefault(one.characters.role, {})
            one.avatar["handbook"] = {"level": 17, "ready": [], "claimed": [], "score": 0}
            one.handbook.told = {120159: 0}
        self.b.mentor.state()["status"] = 2
        lead, guest = self.a.strikes, self.b.strikes
        lead.gameplay = PLAY
        lead.arrive()
        self.assertEqual(len(lead.tutorial_team), 2)
        lead.won()
        lead.won()
        for one in (self.a, self.b):
            self.assertEqual(one.mentor.state()["tutorials"], 1)
            self.assertIn(120159, one.handbook.state()["ready"])
        self.assertFalse(lead.mentor_reward)
        self.assertEqual(guest.mentor_reward, "daoshi_per")
        self.assertEqual(self.b.mentor.state()["counts"]["210001"], 1)
        with patch.object(self.b.rewards, "won") as won:
            guest.hand_out()
            self.assertEqual(won.call_args.args[-1].count("daoshi_per"), 1)

    def test_both_win(self):
        self.arrive()
        for one in (self.a, self.b):
            one.landed, one.damage = True, lambda *args: None
            one.characters.equips.setdefault(one.characters.role, {})
        lead, guest = self.a.strikes, self.b.strikes
        lead.gameplay = PLAY
        lead.arrive()
        self.assertEqual((guest.lead, guest.data, guest.scene), (lead, lead.data, lead.scene))
        lead.kills, guest.kills = 2, 5
        self.b.position = self.a.position
        heard = []
        for one in (self.a, self.b):
            one.entity_call = lambda name, *args, eid=None, one=one: heard.append((one, name, args))
        lead.won()
        results = {one.avatar["name"]: args[0] for one, name, args in heard if name == "Dungeon.Succeed"}
        self.assertEqual(sorted(results), ["P1", "P2"])
        for result in results.values():
            self.assertEqual({eid: one["killNum"] for eid, one in result["avatarInfo"].items()}, {"1" * 16: 2, "2" * 16: 5})
            self.assertEqual(result["mvp"], "2" * 16)
        for one in (guest, lead):  # everybody has a chest of his own in the one that is there
            with patch.object(one, "hand_out") as got:
                chest = one.things[one.box]
                self.assertTrue(one.use(chest))
                self.assertEqual(got.call_count, 1)

    def test_the_guest_goes_ahead_in_a_mission(self):
        self.arrive()
        steps = [{"go": "there", "at": (50.0, 2.0, 3.0)}, {"fight": "them", "enemies": []}]
        for one in (self.a, self.b):
            one.position, one.landed = SPOT, True
        self.a.mission, self.a.step, self.a.back, self.a.floor = PIT, 0, (SPOT, 1.0), -20.0
        self.b.combat.dead = False
        with patch.object(prologue, "story_of", lambda mission: steps if mission else ()), patch.object(self.a, "next_step") as went:
            self.b.gets_somewhere()
            self.assertEqual(went.call_count, 0)
            self.b.position = (49.0, 2.0, 3.0)
            self.b.gets_somewhere()
            self.assertEqual(went.call_count, 1)
            self.assertEqual(self.b.back, self.a.back)
            self.b.position = (0.0, -30.0, 0.0)  # he falls: that is his alone
            self.b.gets_somewhere()
            self.assertEqual((self.b.position, self.a.position), (SPOT, SPOT))

    def carry(self, *steps):
        """A mission in which one of them carries something: (its Acts, the calls of next_step)."""
        self.arrive()
        for one in (self.a, self.b):
            one.position, one.landed, one.combat.dead = SPOT, True, False
            one.arm_calls = []
        self.a.mission, self.a.step, self.a.back, self.a.floor = PIT, 0, (SPOT, 1.0), -20.0
        story = patch.object(prologue, "story_of", lambda mission: list(steps) if mission else ())
        story.start()
        self.addCleanup(story.stop)
        for name in ("arm", "disarm"):
            double = patch.object(courses.strikes, name, side_effect=lambda who, form, *rest, name=name, **more: who.arm_calls.append((name, form)) or "kinetic")
            double.start()
            self.addCleanup(double.stop)
        script = patch.object(courses.missions, "script", lambda dungeon: collections.defaultdict(lambda: {"script": "x"}))
        script.start()
        self.addCleanup(script.stop)
        went = patch.object(self.a, "next_step")
        self.addCleanup(went.stop)
        return self.a.acts, went.start()

    def test_the_guest_carries_the_cell(self):
        goal = {"go": "there", "at": (50.0, 2.0, 3.0), "brings": True}
        acts, went = self.carry({"cell": ("key", "Kind", SPOT)}, goal)
        acts.cell, acts.step = self.thing(self.a)[0], self.a.story[0]
        self.b.crew.lead.acts.use(acts.cell, self.b)
        self.assertEqual((acts.carrier, self.a.arm_calls, self.b.arm_calls), (self.b, [], [("arm", courses.CARRY)]))
        went.reset_mock()
        self.a.step = 1
        self.a.position = goal["at"]
        self.a.gets_somewhere()  # without it
        self.assertEqual(went.call_count, 0)
        self.a.acts.dead(self.a)  # that does not take it from the other one
        self.assertTrue(acts.own)
        with patch.object(self.a, "there") as there:
            self.b.position = goal["at"]
            self.b.gets_somewhere()
        self.assertEqual(there.call_count, 1)
        acts.dead(self.b)
        self.assertEqual((acts.own, self.b.arm_calls[-1]), (None, ("disarm", courses.CARRY)))
        with patch.object(self.a, "there") as there:  # it is lost: nobody gets on without it
            self.a.gets_somewhere()
        self.assertEqual(there.call_count, 0)
        acts.revived(self.b)
        went.assert_called_with(0)

    def test_who_leaves_leaves_the_cell(self):
        acts, went = self.carry({"cell": ("key", "Kind", SPOT)}, {"go": "there", "at": (50.0, 2.0, 3.0), "brings": True})
        acts.cell, acts.step = self.thing(self.a)[0], self.a.story[0]
        self.b.crew.lead.acts.use(acts.cell, self.b)
        self.a.step = 1
        self.b.crew.leave()
        self.assertEqual((acts.own, acts.fell), (None, False))
        went.assert_called_with(0)

    def test_each_with_slag(self):
        acts, _ = self.carry({"fight": "them"})
        broken = []
        acts.slag = [courses.orbs.Slag(self.a, 0, SPOT, lambda thing: broken.append(thing) or True) for _ in range(3)]
        first, second, third = (one.eid for one in acts.slag)
        for who, eid in ((self.b, first), (self.b, second), (self.a, first), (self.a, third)):
            acts.use(eid, who)
        self.assertEqual([one.holder if one.own else None for one in acts.slag], [self.b, None, self.a])
        self.assertIsNone(self.a.thrown(first))  # only who has thrown it says where it is
        for one in acts.slag:
            one.spots = {}
        self.b.cs_MissileEntity__CalibrationEntityPosition(first, (4.0, 5.0, 6.0))
        self.b.cs_MissileEntity__OnHitEnemy(first, "shield", (4.0, 5.0, 6.0))
        self.assertEqual((broken, acts.slag[0].eid, bool(acts.slag[2].own)), ([b"shield"], None, True))

    def test_the_gun_of_the_train(self):
        acts, went = self.carry({"cannon": ("gun", "ship", 1)})
        acts.set = lambda key, state, **more: self.thing(self.a)[0]
        acts.gun = courses.guns.Gun(self.a, acts, "gun", "ship", 1)
        for one in (self.a, self.b):
            one.ammo, one.show_ammo = {courses.strikes.HAND: ["uid", 0, 0, 0]}, lambda slot: None
        acts.use(acts.gun.eid, self.b)
        acts.use(acts.gun.eid, self.a)  # the seat is taken
        self.assertEqual((acts.gun.holder, self.a.arm_calls, acts.busy(self.b)), (self.b, [], True))
        with patch.object(self.a, "later") as later:
            self.a.cs_OnHitGP2SpaceShip(acts.gun.eid)
            self.assertEqual(later.call_count, 0)
            self.b.cs_OnHitGP2SpaceShip(acts.gun.eid)
            self.assertEqual(later.call_count, 1)
        self.b.crew.leave()
        self.assertEqual((acts.gun.own, self.b.arm_calls[-1][0]), (None, "disarm"))

    def raid(self, place=200901):
        """The Leviathan with both in it, without its plan: what each carries, and what the raid is for all."""
        self.arrive()
        game, other = self.a.leviathan, self.b.leviathan
        for one in (self.a, self.b):
            one.position, one.landed, one.combat.dead, one.back = SPOT, True, False, (SPOT, 0.0)
        game.data, game.place = self.thing(self.a)[0], place
        game.make = lambda name, spot=None, **props: self.thing(self.a)[0]
        return game, other

    def test_crystals_in_the_raid(self):
        game, other = self.raid()
        spots = leviathan.BRAZIERS[leviathan.PROW]
        self.b.heard.clear()
        game.tell("words", "more")
        self.assertEqual(len([1 for method, _ in self.b.heard if method == "entity_method"]), 2)  # each once
        game.lay(1, SPOT)
        game.lay(2, SPOT)
        game.take()  # one for each
        self.assertEqual(({game.held, other.held}, game.crystals), ({1, 2}, {}))
        self.b.position = spots[3]
        game.light([other.held] * 6)
        self.assertEqual((sorted(game.lit), other.held, bool(game.held)), ([3], None, True))
        other.carry(2)
        self.b.crew.leave()
        self.assertEqual([element for element, _ in game.crystals.values()], [2])  # it is still there for the others
        self.assertIsNone(other.held)

    def test_the_gaze_is_for_each(self):
        game, other = self.raid()
        game.stares, game.lit = 0.0, {0: 1}
        game.fires = {0: self.thing(self.a)[0]}
        self.b.position = leviathan.BRAZIERS[leviathan.PROW][0]  # at a fire
        other.gaze = 5
        game.stare(1.0)
        self.assertEqual((game.gaze, other.gaze), (1, 0))

    def test_motes_and_the_orb(self):
        game, other = self.raid(200902)
        for one in (game, other):
            one.motes = dict.fromkeys(leviathan.ELEMENTS, 0)
        item = next(iter(leviathan.MOTES))
        other.pick(item)
        self.assertEqual((sum(game.motes.values()), other.motes[leviathan.MOTES[item]]), (0, 1))
        with patch.object(leviathan.strikes, "arm", return_value="kinetic") as arm, patch.object(leviathan.strikes, "disarm"):
            game.orb = leviathan.orbs.Orb(self.a, 1, SPOT, lambda eid: True)
            other.use(game.orb.eid)
            self.assertIs(arm.call_args[0][0], self.b)
            self.assertIs(self.b.thrown(game.orb.eid), game.orb)
            game.fallen()  # the host: that is not his
            self.assertTrue(game.orb.own)
            other.fallen()
            self.assertIsNone(game.orb.own)

    def test_the_key_of_the_raid(self):
        game, other = self.raid(200904)
        game.key = self.thing(self.a)[0]
        other.use(game.key)
        self.assertEqual((game.keyed, game.keeper, other.keyed), (True, other, False))
        game.fallen()
        self.assertTrue(game.keyed)
        other.fallen()
        self.assertFalse(game.keyed)

    def test_legacy_together(self):
        self.arrive()
        for one in (self.a, self.b):
            one.position, one.landed, one.combat.dead = (500.0, 0.0, 0.0), True, False
            one.strikes.gameplay = 1400001
            one.rewards.lay = lambda item, spot, one=one: laid.append(one)
        laid, game, other = [], self.a.legacy, self.b.legacy
        game.data, game.place, game.race, game.stage = self.thing(self.a)[0], 320101, "Hive", legacy.COLLECTING
        eid = self.thing(self.a)[0]
        game.clusters[eid] = [SPOT, None, 1.0]
        with patch("asyncio.get_running_loop"):
            self.assertTrue(other.hit(eid, None))
        self.assertEqual(laid, [self.b] * legacy.WORTH["cluster"])  # for him who has broken it
        for one in (game, other, other):
            one.pick()
        self.assertEqual((game.carried, other.carried, game.whole()), (1, 2, 3))
        self.b.position = game.spot(legacy.STORE)
        game.bring()
        self.assertEqual((game.stored, game.carried, other.carried), (2, 1, 0))
        # one goes into the room, the other one stays
        game.boss = object()
        with patch.object(game, "wave"), patch.object(game, "portal"), patch.object(self.a.enemies, "come") as come, patch.object(self.a.enemies, "hunt"), patch.object(game, "steal"):
            come.return_value.members = [types.SimpleNamespace(eid=b"boss")]
            going = game.visit("RL")
            next(going)
            self.b.position = game.spot("传送门范围M")
            with patch.object(self.b, "teleport") as went, patch.object(self.a, "teleport") as stayed:
                next(going)
                next(going)
                self.assertEqual((other.inside, game.inside, went.call_count, stayed.call_count), (True, False, 1, 0))
                self.assertNotEqual(self.b.back, self.a.back)

    def test_nobody_stands_in_another_one(self):
        self.arrive()
        self.a.arrived = True
        with patch.object(self.a, "teleport") as first, patch.object(self.b, "teleport") as second:
            self.a.crew.go(SPOT, 0.5)
        self.assertEqual(first.call_args[0], (SPOT, 0.5))
        self.assertAlmostEqual(math.dist(second.call_args[0][0], SPOT), crew.APART)
        spots = [crew.beside(SPOT, 0.5, number) for number in range(6)]
        self.assertGreater(min(math.dist(a, b) for i, a in enumerate(spots) for b in spots[:i]), 1.0)

    def test_cordon_together(self):
        """One stage, one set of modifiers and one score; the progress is each player's own."""
        self.arrive()
        mine, other = self.a.cordon, self.b.cordon
        gameplay = next(int(g) for g, rule in strikes.combat.table("ActivityRuleData").items() if rule.get("gameplayType") == cordon.TYPE)
        for one in (self.a, self.b):
            one.strikes.gameplay, one.avatar["cordon"] = gameplay, {}
        self.a.strikes.data, self.a.strikes.started = self.thing(self.a)[0], time.time() - 5
        for one in (mine, other):
            one.wish = cordon.DIFFUSION, 11
        mine.gear, other.gear = 1, 2
        with patch.object(other, "preset") as given:
            mine.agree([other])
        given.assert_called_once_with(1)  # it is even: the host's
        mine.with_ = {"challengeAffixs": [3001, 1112], "decAffixs": [], "incAffixs": []}
        self.assertEqual((other.modifiers("challengeAffixs"), other.harder()), (mine.modifiers("challengeAffixs"), mine.harder()))
        self.assertAlmostEqual(other.taken(b"foe", 100.0, True), 40.0)
        self.assertEqual(mine.run()["realmLevel"], {one.avatar_id.decode(): 11 for one in (self.a, self.b)})
        self.a.strikes.kills = self.b.strikes.kills = 1
        with patch.object(type(self.a), "story", [{"enemies": range(4)}]):
            self.assertAlmostEqual(mine.count() / mine.count(over=True), 0.5, delta=0.02)
            for one in (self.a, self.b):
                one.strikes.started = time.time() - 5
            with patch.object(self.b, "set_props") as told:
                other.tick(time.time())
            told.assert_not_called()  # a guest does not know all enemies: the score is the host's
            mine.tick(time.time())
            self.assertGreater(mine.score, 0)
        with patch("gate.DB.save"), patch.object(cordon, "grades", lambda tower, level: [1, 1e9, 1e9]):
            self.assertTrue(mine.won())
        self.assertEqual([one.state()["towers"]["1"]["passed"] for one in (mine, other)], [11, 11])
        self.assertEqual(other.facts["realmStrikeLevel"], 11)

    def test_the_key_is_for_all(self):
        acts, _ = self.carry({"fight": "them"})
        acts.key = self.thing(self.a)[0]
        for one in (self.a, self.b):
            one.leviathan.buff = lambda eid, number, stacks=1, one=one: one.arm_calls.append((eid == one.avatar_id, number, stacks))
        acts.use(acts.key, self.b)
        acts.lose()
        for one in (self.a, self.b):
            self.assertEqual(one.arm_calls, [(True, courses.ACCESS, 1), (True, courses.ACCESS, 0)])

    def test_the_chest_is_far_from_one_of_them(self):
        self.arrive()
        for one in (self.a, self.b):
            one.landed, one.damage = True, lambda *args: None
            one.characters.equips.setdefault(one.characters.role, {})
        lead, guest = self.a.strikes, self.b.strikes
        lead.gameplay = PLAY
        lead.arrive()
        self.a.position, self.b.position = (5000.0, 0.0, 0.0), (9000.0, 0.0, 0.0)
        with patch.object(guest, "hand_out") as his, patch.object(lead, "hand_out") as mine:
            lead.won()
        self.assertEqual(his.call_count + mine.call_count, 1)

    def test_faster_than_the_strike(self):
        self.arrive()
        game = self.a.strikes
        game.things["here"] = self.thing(self.a)[0]
        with patch.object(self.a, "set_props") as told, patch.object(self.a, "remove_entity") as removed:
            game.status(1, "not yet", "here")
            game.gone("not yet", "here")
        self.assertEqual((told.call_count, removed.call_count), (1, 1))
        self.assertNotIn("here", game.things)

    @unittest.skipUnless(FOE, "no tables")
    def test_prey_together(self):
        self.arrive()
        game, me = self.a.prey, [one.avatar_id.decode() for one in (self.a, self.b)]
        self.assertIs(self.b.prey, game)
        game.data, game.shown, lists = self.thing(self.a)[0], {}, {}
        game.lists = lambda name, values: lists.__setitem__(name, values)
        self.b.cs_Mutator__SelectMutator(b"", 1)
        self.b.cs_Mutator__ConfirmSelect(b"")
        self.assertEqual((game.vote, game.sure, lists["mutator2List"], lists["confirmList"]), (1, False, [me[1]], [me[1]]))
        self.a.cs_Mutator__SelectMutator(b"", 1)
        self.a.cs_Mutator__ConfirmSelect(b"")
        self.assertEqual((game.vote, game.sure, lists["mutator2List"]), (1, True, [me[1], me[0]]))
        told = []
        for one in (self.a, self.b):
            one.entity_call = lambda name, *args, eid=None, one=one: told.append((one, eid)) if name.startswith("Mutator.") else None
        game.running, game.gameplay = True, 3000102
        eid = self.a.enemies.add(FOE, SPOT, 0.0, 100.0)
        before = game.score
        with patch("asyncio.get_running_loop"):
            self.b.damage(eid, {}, 1e9)
        self.assertGreater(game.score, before)
        self.assertEqual(told, [(self.b, self.b.avatar_id)])  # only his own client knows his points
        self.b.enter_space(HAVEN, SPOT, 0.0)
        self.assertIs(self.b.prey.session, self.b)
        self.assertIs(self.a.prey, game)

    def test_one_of_them_holds_the_place(self):
        self.arrive()
        self.a.position, self.b.position, listed = (50.0, 2.0, 3.0), (50.0, 2.0, 3.0), []
        self.a.list_append = lambda eid, name, value: listed.append(value)
        self.a.list_pop = lambda eid, name, at: listed.pop(at)
        eid, _ = self.thing(self.a)
        point = contracts.Point(self.a.acts, eid, SPOT, 10.0, self.a.crew)
        self.assertFalse(point.tick(100.0))
        self.assertEqual(listed, [])
        self.b.position = SPOT
        self.assertFalse(point.tick(101.0))
        self.assertEqual(listed, [self.b.avatar_id.decode()])
        self.a.position, self.b.position = SPOT, (50.0, 2.0, 3.0)
        self.assertFalse(point.tick(105.0))
        self.assertEqual(listed, [self.a.avatar_id.decode()])
        self.assertTrue(point.tick(111.0))
        self.assertEqual(listed, [])

    def test_the_guest_leaves(self):
        self.arrive()
        thing = self.thing(self.a)
        self.a.monsters[b"foe"] = 5.0
        self.b.enter_space(HAVEN, SPOT, 0.0)
        self.assertEqual((self.a.monsters, self.b.monsters, self.b.enemies.session), ({b"foe": 5.0}, {}, self.b))
        self.assertEqual((self.a.crew.guests, self.b.crew.host), ([], None))
        self.assertIn(thing[0], self.a.guids)
        self.assertNotIn(thing[0], self.b.guids)
        self.b.heard.clear()
        self.a.set_props(thing[0], {"hp": 2})
        self.assertEqual(self.about(self.b, thing), [])

    def test_who_leaves_puts_the_orb_back(self):
        """The glow is there again, for the others, and it is no death."""
        for goes in ("guest", "host"):
            with self.subTest(goes):
                self.setUp()
                self.arrive()
                game, mine = self.a.strikes, self.b.strikes
                orb = self.thing(self.a)[0]
                game.things["orb"], game.orbs["orb"], mine.lead, mine.carried = orb, ("terminal", "glow", ""), game, "orb"
                with patch.object(game, "create") as made, patch.object(strikes, "disarm") as empty:
                    (self.b if goes == "guest" else self.a).enter_space(HAVEN, SPOT, 0.0)
                made.assert_called_once_with("SceneEffect", "glow")
                self.assertEqual((empty.call_args.args[0], mine.carried, mine.deaths, game.deaths), (self.b, None, 0, 0))

    def test_carrier_leaves_after_pick_up(self):
        self.arrive()
        lead, guest = self.a.strikes, self.b.strikes
        guest.lead = lead
        lead.level = types.SimpleNamespace(script="x", keys={"orb": 1})
        lead.things["orb"] = self.thing(self.a)[0]
        lead.orbs["orb"] = ("dest", "glow", "")
        with (patch.object(strikes, "arm", return_value="kinetic"), patch.object(lead, "gone"), patch.object(lead, "create") as create,
              patch.object(strikes, "disarm")):
            guest.pick_up("orb")
            self.assertEqual(guest.carried, "orb")
            self.b.enter_space(HAVEN, SPOT, 0.0)
            create.assert_called_once_with("SceneEffect", "glow")

    def test_the_host_leaves(self):
        self.arrive()
        self.b.strikes.gameplay = 1400001
        self.a.enter_space(HAVEN, SPOT, 0.0)
        self.assertIsNone(self.b.strikes.gameplay)
        self.assertEqual((self.b.dungeon, self.b.spaceno, self.b.crew.host, self.a.crew.guests), (None, HAVEN, None, []))



class Late(Players):
    """Somebody comes into a mission that has begun."""
    def setUp(self):
        super().setUp()
        self.b.crew.leave()
        self.a.enter_space(PIT, SPOT, 0.0, {"dungeon": PIT})  # alone
        self.a.arrived = True

    def late(self, one=None):
        one = one or self.b
        self.a.crew.late(one, {"dungeon": PIT})
        one.heard.clear()
        one.arrived = True
        one.crew.arrived()
        return one

    def values(self, one, thing):
        """Which properties of a thing the client has heard of, one after the other."""
        found = []
        for method, body in one.heard:
            said = gate.pb_parse(body)
            if method == "update_aoi_props" and said[1][0] == thing[1]:
                found += [(*gate.pb_parse(item).get(6, []), gate.pb_parse(item)[2][0]) for item in said[3]]
        return found

    def test_what_is_there(self):
        there, gone = self.thing(self.a), self.thing(self.a)
        self.a.remove_entity(gone[0])
        self.late()
        self.assertEqual((self.b.space_id, self.b.crew.host, self.a.crew.guests), (self.a.space_id, self.a, [self.b]))
        self.assertEqual((self.about(self.b, there), self.about(self.b, gone)), (["area_create_entity"], []))
        self.assertEqual(self.b.guids[there[0]], there[1])

    def test_the_login(self):
        """Before his first place a player has no dungeon at all, not even None."""
        self.c.__dict__.pop("dungeon", None)
        self.assertFalse(hasattr(self.c, "dungeon"))
        self.c.crew.told("update_aoi_props", b"")

    def test_only_the_last_value(self):
        thing = self.thing(self.a)
        for hp in 5, 4, 3:
            self.a.set_props(thing[0], {"hp": hp})
        self.a.set_attr(thing[0], ["doors", "x"], 1)
        self.a.set_props(thing[0], {"hp": 2})
        self.late()
        self.assertEqual(len(self.values(self.b, thing)), 2)
        said = [gate.pb_parse(item) for method, body in self.b.heard if method == "update_aoi_props" and gate.pb_parse(body)[1][0] == thing[1] for item in gate.pb_parse(body)[3]]
        last = [method_body[1] for method_body in self.a.heard if method_body[0] == "update_aoi_props" and gate.pb_parse(method_body[1])[1][0] == thing[1]][-1]
        self.assertEqual(said[-1], gate.pb_parse(gate.pb_parse(last)[3][0]))

    def test_steps_stay_in_order(self):
        """A number more in a list needs the list before it."""
        thing = self.thing(self.a)
        self.a.set_props(thing[0], {"list": [1], "hp": 9})
        self.a.list_append(thing[0], "list", 2)
        self.a.set_props(thing[0], {"hp": 8})
        self.a.set_props(thing[0], {"list": [5]})
        self.late()
        sent = [gate.pb_parse(item)[1][0] for method, body in self.b.heard if method == "update_aoi_props" and gate.pb_parse(body)[1][0] == thing[1] for item in gate.pb_parse(body)[3]]
        self.assertEqual(sent, [gate.PROP_ALIST, gate.LIST_APPEND, gate.PROP_INT, gate.PROP_ALIST])

    def test_the_objective(self):
        node = "n"
        self.a.entity_call("Task.StartEtsTaskNode", "old", 1, {}, {}, eid=self.a.avatar_id)
        self.a.entity_call("Task.EndEtsTaskNode", "old", True, eid=self.a.avatar_id)
        self.a.entity_call("Task.StartEtsTaskNode", "new", 1, {}, {}, eid=self.a.avatar_id)
        self.a.set_attr(self.a.avatar_id, ["Task_taskUIControlNodes", "gone"], {"x": 1})
        self.a.set_attr(self.a.avatar_id, ["Task_taskUIControlNodes", "gone"], None)
        self.a.set_attr(self.a.avatar_id, ["Task_taskUIControlNodes", node], {"x": 1})
        for count in 1, 2:
            self.a.set_attr(self.a.avatar_id, ["Task_taskUIControlNodes", node, "bbValueList"], [count])
        calls, attrs = [], []
        with patch.object(self.b, "entity_call", lambda name, *args, eid=None: calls.append((name, args[:1]))), \
                patch.object(self.b, "set_attr", lambda eid, path, value, oper=None: attrs.append((path[1:], value))):
            self.late()
        self.assertEqual([call for call in calls if "TaskNode" in call[0]], [("Task.StartEtsTaskNode", ("new",))])
        self.assertEqual(attrs, [(["n"], {"x": 1}), (["n", "bbValueList"], [2])])

    def test_the_health_of_a_boss(self):
        """Its bar is on the screen of somebody who comes later, too, if the boss is still there, and as it was said last."""
        there, gone = self.thing(self.a), self.thing(self.a)
        for mode, thing in (2, there), (2, gone), (3, there), (2, there):
            self.a.entity_call("SetMonsterHpUI", mode, 0, [1], [thing[0].decode()], eid=self.a.avatar_id)
        self.a.remove_entity(gone[0])
        calls = []
        with patch.object(self.b, "entity_call", lambda name, *args, eid=None: calls.append((name, *args))), patch("asyncio.get_running_loop") as loop:
            loop.return_value.call_later = lambda seconds, what: what()
            self.late()
        self.assertEqual([call for call in calls if call[0] == "SetMonsterHpUI"], [("SetMonsterHpUI", 2, 0, [1], [there[0].decode()])])

    def lost(self, gameplay):
        """The guest has lost the connection in this activity, and logs in again: c is his new session."""
        a, b, c = self.a, self.b, self.c
        for one, number in (a, "1"), (b, "2"), (c, "2"):
            one.avatar["roleid"] = number
        a.strikes.gameplay = gameplay
        self.late()
        a.strikes.data = self.thing(a)[0]
        a.settled, a.position, a.last_seen, a.combat.dead, a.back = True, SPOT, time.monotonic(), False, (SPOT, 1.0)
        b.strikes.kills, b.strikes.deaths = 7, 2
        c.dungeon, c.settled, c.arrived, c.strikes.fresh = None, True, True, True
        a.proto.sessions = {1: a, 2: b, 3: c}
        a.proto.sessions.pop(2)
        c.proto = a.proto

    def test_all_of_the_others_are_down(self):
        self.test_he_comes_back_after_a_lost_connection(True)

    def test_he_comes_back_after_a_lost_connection(self, late=False):
        """Into his own place, also where nobody may come in after the beginning."""
        shut = next(int(g) for g, rule in strikes.combat.table("ActivityRuleData").items() if rule.get("gameplayType") == 6 and not rule.get("joinAfterStart"))
        self.lost(shut)
        a, b, c = self.a, self.b, self.c
        b.crew.leave()
        self.assertFalse(a.strikes.open())
        with patch.object(a, "set_attr", lambda eid, path, value, oper=None: said.append((path, value))):
            said = []
            a.combat.dead = True  # all are down: not yet
            c.strikes.back()
            self.assertIsNone(c.crew.host)
            if late:  # nobody gets up: he may be the one who helps
                c.strikes.waits -= strikes.DOWN
            a.combat.dead = late
            a.back, a.position = (SPOT, 1.0), (900.0, 0.0, 0.0) if late else SPOT
            c.strikes.back()
        if late:
            self.assertLess(math.dist(c.position, SPOT), 3)  # not where the other one lies
        self.assertIs(c.crew.host, a)
        self.assertEqual((c.strikes.gameplay, c.strikes.kills, c.strikes.deaths, c.back), (shut, 7, 2, (SPOT, 1.0)))
        self.assertIn((["avatarInfo", b.avatar_id.decode()], None), said)
        self.assertFalse(c.strikes.fresh)
        self.assertIs(a.crew.seats["2"], c)

    def test_by_the_door_there_is_no_way_back(self):
        self.lost(3000102)
        self.assertTrue(self.a.strikes.keeps(self.c))
        self.b.strikes.gameplay = 3000102
        self.b.strikes.exit()
        self.assertFalse(self.a.strikes.keeps(self.c))
        self.c.strikes.back()
        self.assertIsNone(self.c.crew.host)

    def test_his_place_is_held_for_a_while(self):
        """Nobody else gets it for five minutes. After that somebody may have it, and then there is no way back."""
        self.lost(3000102)  # three players
        a, b, c = self.a, self.b, self.c
        a.prey.data, a.prey.plan, b.last_seen = a.strikes.data, iter(()), crew.time.monotonic()
        b.crew.leave()
        self.assertEqual(a.crew.held(), [b])
        self.assertTrue(a.strikes.open())
        third = self.player("4")
        self.late(third)
        self.assertEqual(len(a.crew.members()), 2)
        self.assertFalse(a.strikes.open())  # the third place is his
        self.assertTrue(a.strikes.keeps(c))
        b.last_seen = crew.time.monotonic() - crew.KEPT
        self.assertTrue(a.strikes.open())
        self.late(self.player("5"))
        self.assertFalse(a.strikes.keeps(c))

    def test_nothing_is_kept_when_it_is_over(self):
        self.lost(3000102)
        self.a.strikes.done = True
        self.assertFalse(self.a.strikes.keeps(self.c))
        self.a.strikes.done = False
        self.a.last_seen = strikes.fireteams.time.monotonic() - 60  # nobody is there any more
        self.b.crew.leave()
        self.assertFalse(self.a.strikes.keeps(self.c))

    def test_a_hunt_that_runs(self):
        """Hunts let somebody in (joinAfterStart), those who come get what the others have, and come back where the round is."""
        strike, hunt = self.a.strikes, self.a.prey
        self.assertFalse(hunt.open())
        strike.gameplay = 3000102
        self.assertIs(strike.game, hunt)
        strike.data = hunt.data = self.thing(self.a)[0]
        self.a.settled, self.a.position, hunt.plan, hunt.at = True, SPOT, iter(()), (SPOT, 1.0)
        self.assertTrue(strike.open())
        props = []
        with patch.object(self.b, "set_props", lambda eid, news: props.append(news)):
            hunt.welcome(self.b)
        self.assertEqual((self.b.back, props), ((SPOT, 1.0), [{"Mutator_playSkillScoreID": hunt.special}]))
        strike.over = True
        self.assertFalse(strike.open())
        hunt.leave()
        self.assertFalse(hunt.open())

    def test_from_then_on_he_hears_all(self):
        thing = self.thing(self.a)
        self.a.crew.late(self.b, {"dungeon": PIT})
        self.a.set_props(thing[0], {"hp": 7})  # while he is loading
        self.assertEqual(self.about(self.b, thing), [])
        self.b.arrived = True
        self.b.crew.arrived()
        self.b.set_props(thing[0], {"hp": 6})
        self.assertEqual(self.about(self.b, thing), ["area_create_entity", "update_aoi_props", "update_aoi_props"])
        self.late(self.c)
        self.assertEqual(self.about(self.c, thing), ["area_create_entity", "update_aoi_props"])

    def test_another_mission_begins_from_nothing(self):
        thing = self.thing(self.a)
        self.a.enter_space(PIT, SPOT, 0.0, {"dungeon": PIT})
        self.a.arrived = True
        self.late()
        self.assertEqual(self.about(self.b, thing), [])


class Gone(Players):
    """The player of the host is gone, and the mission goes on for the guest."""
    def tick(self):
        """What the ticker of the gate does with the sessions. Returns who is still there."""
        now = self.b.last_seen = self.c.last_seen = time.monotonic()
        for key, one in list(self.proto.sessions.items()):
            if one.crew.silent(now):
                one.crew.abandon()
            if one.crew.finished if one.crew.empty else now - one.last_seen > 120:
                del self.proto.sessions[key]
            elif one.crew.empty:
                one.crew.carry_on()
        return [*self.proto.sessions]

    def gone(self, seconds=others.SILENT + 1):
        self.a.settled, self.b.settled, self.a.last_seen = True, True, time.monotonic() - seconds
        self.b.position = SPOT
        return self.tick()

    def story(self, *steps):
        return patch.object(type(self.a), "story", property(lambda one: steps if one is self.a else []))

    def test_the_guest_stays(self):
        self.arrive()
        self.assertEqual(self.gone(500), ["1", "2", "3"])
        self.assertTrue(self.a.crew.empty)
        self.assertEqual((self.b.crew.host, self.b.dungeon, self.b.crew.members(), self.a.crew.standing()), (self.a, PIT, [self.b], [self.b]))

    def test_the_fight_ends_without_the_host(self):
        """The next step waits for a dead player. An empty host counts as dead for good, so it waits for a guest."""
        self.arrive()
        later, steps = [], []
        self.a.later, self.a.next_step = lambda *args: later.append(args), lambda: steps.append(1)
        self.a.combat.dead = True
        self.a.held()
        self.assertEqual((len(later), steps), (1, []))  # he is only dead, and gets up again
        self.gone()
        self.assertTrue(self.a.crew.empty and self.a.combat.dead)
        self.b.combat.dead = self.c.combat.dead = True
        self.a.held()
        self.assertEqual((len(later), steps), (2, []))
        self.b.combat.dead = False
        self.a.held()
        self.assertEqual((len(later), steps), (2, [1]))

    def test_the_host_leaves_by_the_door(self):
        """The mission stays in his old session, and he has a new one with the same connection and the same player."""
        self.arrive()
        a, b = self.a, self.b
        thing = self.thing(a)
        for one in a, b:
            one.settled, one.position, one.strikes.gameplay = True, SPOT, PLAY
        team = fireteams.Team(a)
        a.strikes.fireteam.team = team
        team.add(b)
        b.strikes.fireteam.invites, b.strikes.fireteam.asks = {"x": (a, 30.0), "y": (b, 30.0)}, {"x": (a, 30.0, 1)}
        a.crew.sit()
        a.snd_nxt, a.rcv_nxt, a.conv, a.snd_buf = 7, 5, b"conv", {6: [b"last", None, 0]}
        a.inbuf, a.entity_id, a.avatar["login_step"] = b"rest", b"account", gate.LOGIN_STEP_DONE
        a.walk_out()
        self.assertEqual((a.dungeon, b.dungeon, a.crew.door), (PIT, PIT, True))  # not in the middle of a message
        said, sends = [], type(a).send
        with patch.object(gate, "DB", types.SimpleNamespace(avatars=lambda: {"1": a.avatar}, data={"avatars": {"1": a.avatar}}, save=lambda *args: None, due=0)), \
                patch.object(type(a), "send", lambda one, method, body=b"", quiet=False: one.mute or said.append((one, method, body))), \
                patch.object(gate.social, "sessions", {"1": a, "2": b}):
            a.crew.step_out()
        new = self.proto.sessions["1"]
        self.assertIsNot(new, a)
        self.assertEqual((new.avatar_id, new.guids[new.avatar_id], new.dungeon, new.spaceno), (a.avatar_id, 1, None, HAVEN))
        self.assertEqual((new.snd_nxt, new.rcv_nxt, new.conv, new.snd_buf, new.inbuf, new.entity_id), (7, 5, b"conv", {6: [b"last", None, 0]}, b"rest", b"account"))
        self.assertTrue(all(one is new for one, *_ in said))
        self.assertNotIn("area_create_entity", [method for _, method, _ in said])
        self.assertNotIn(thing[0], new.guids)
        self.assertTrue(a.crew.empty)
        self.assertEqual((b.dungeon, b.crew.host, a.crew.guests, b.strikes.gameplay), (PIT, a, [b], PLAY))
        self.assertEqual((team.members, team.leader, team.numbers), ([new, b], new, {new: 1, b: 2}))
        self.assertIs(new.strikes.fireteam.session, new)
        self.assertIsNone(a.strikes.fireteam.team)
        self.assertEqual((b.strikes.fireteam.invites, b.strikes.fireteam.asks), ({"x": (new, 30.0), "y": (b, 30.0)}, {"x": (new, 30.0, 1)}))
        said.clear()
        with patch.object(gate.social, "sessions", {"1": new}), patch.object(type(a), "send", lambda one, method, body=b"", quiet=False: said.append(one)):
            a.box_back(a.avatar_id, "7")  # a chest that he had opened before
        self.assertEqual(set(said), {new})
        self.assertFalse(a.strikes.keeps(new))  # by the door there is no way back
        b.heard.clear()
        a.set_props(thing[0], {"hp": 2})
        self.assertEqual(len(self.about(b, thing)), 1)
        self.assertIn(a, self.proto.sessions.values())
        a.position = SPOT
        b.enter_space(HAVEN, SPOT, 0.0)
        self.assertTrue(a.crew.finished)

    def test_loading_takes_longer(self):
        self.arrive()
        self.a.settled, self.a.last_seen = False, time.monotonic() - others.SILENT - 5
        self.tick()
        self.assertFalse(self.a.crew.empty)
        self.a.last_seen = time.monotonic() - crew.LOADS - 1
        self.tick()
        self.assertTrue(self.a.crew.empty)

    def test_alone_nothing_changes(self):
        self.b.enter_space(HAVEN, SPOT, 0.0)
        self.gone()
        self.assertFalse(self.a.crew.empty)
        self.assertNotIn("1", self.gone(121))

    def test_things_still_reach_the_guest(self):
        self.arrive()
        self.gone()
        self.b.heard.clear()
        thing = self.thing(self.a)
        self.a.set_props(thing[0], {"hp": 2})
        self.assertEqual(len(self.about(self.b, thing)), 2)

    def test_a_guest_who_was_loading_gets_everything_once(self):
        thing = self.thing(self.a)
        self.gone()
        self.b.arrived = False
        later = self.thing(self.a)
        self.assertEqual(self.about(self.b, thing) + self.about(self.b, later), [])
        self.tick()
        self.arrive()
        self.assertEqual((len(self.about(self.b, thing)), len(self.about(self.b, later))), (1, 1))

    def test_the_host_never_arrived(self):
        """Both were still loading. What he would have set up when he came is done as soon as the guest is there."""
        self.a.arrived = self.a.settled = False
        self.a.last_seen = time.monotonic() - crew.LOADS - 1
        with patch.object(self.a, "cs_Space__OnTeleportDone") as there, patch.object(self.a, "cs_Space__OnTeleportDoneSec"):
            self.tick()
            there.assert_not_called()
            self.arrive()
            self.b.position = SPOT
            self.tick()
            there.assert_called_once()

    def test_the_host_never_arrived_in_a_strike(self):
        """The same with the real beginning: the guest is in it, sees the film, and it begins when that is over."""
        self.a.arrived = self.a.settled = False
        self.a.last_seen = time.monotonic() - crew.LOADS - 1
        lead, guest, real = self.a.strikes, self.b.strikes, strikes.combat.table
        lead.gameplay = guest.gameplay = 1300201
        self.arrive()
        self.b.position = SPOT
        film = {"startMovieData": {"id": "film", "difficulty": [strikes.rules(1300201).get("difficulty")]}}
        with patch.object(strikes.combat, "table", lambda name: {str(PIT): film} if name == "DungeonData" else real(name)), \
                patch.object(strikes.Strikes, "create_run"), patch.object(lead, "begin") as begin, \
                patch.object(self.a, "cs_Space__OnTeleportDone", lambda eid: (setattr(self.a, "arrived", True), lead.arrive())), \
                patch.object(self.a, "set_props"):
            self.tick()
            self.assertIs(guest.lead, lead)
            self.assertEqual((lead.film, guest.film), ("film", "film"))
            begin.assert_not_called()
            self.b.cs_Movie__PlayMontageOver(self.b.avatar_id, "film")
            self.tick()
            begin.assert_called()
        self.assertIsNone(guest.film)

    @unittest.skipUnless(FOE, "no tables")
    def test_a_strike_begins_without_its_host(self):
        """The host was gone before he had loaded: every guest is in the strike, and it waits for the film of each one."""
        self.b.crew.leave()
        self.a.crew.take([self.b, self.c], SPOT, 0.0, {"dungeon": PIT})
        self.a.strikes.gameplay = next(int(key) for key in strikes.combat.table("ActivityRuleData") if strikes.course(int(key)) == PIT)
        self.a.arrived = self.a.settled = False
        self.a.crew.abandon()
        for one in (self.b, self.c):
            one.arrived = one.settled = True
            one.crew.arrived()
        self.a.strikes.arrive()
        self.assertEqual([one.strikes.lead for one in (self.b, self.c)], [self.a.strikes] * 2)
        self.b.strikes.film, self.c.strikes.film = "film", None
        with patch.object(self.a.crew, "go") as go, patch.object(self.a.strikes, "next"):
            self.a.strikes.begin()
            go.assert_not_called()
            self.b.strikes.film = None
            self.a.strikes.begin()
            go.assert_called_once()

    def test_it_ends_with_the_last_guest(self):
        self.arrive()
        self.gone()
        self.b.enter_space(HAVEN, SPOT, 0.0)
        self.assertEqual((self.tick(), self.tick()), (["2", "3"], ["2", "3"]))
        self.assertIsNone(self.b.crew.host)

    def test_he_goes_where_the_guest_goes(self):
        self.arrive()
        self.gone()
        self.a.step = 0
        with self.story({"go": "x", "at": (50.0, 2.0, 3.0)}), patch.object(self.a, "there") as there:
            self.tick()
            there.assert_not_called()
            self.b.position = 49.0, 2.0, 3.0
            self.tick()
            there.assert_called_once()

    def test_films_and_lines(self):
        """A film is over when a client of a guest says so, also if that was before the host was gone. Nobody hears a line any more."""
        self.arrive()
        self.a.step = 0
        self.a.play_movie("film")
        self.b.cs_Movie__PlayMontageOver(b"", "film")
        with self.story({"movie": "film"}, {"chat": "line"}, {}), patch.object(self.a, "next_step") as further:
            self.gone()  # it looks at the film
            self.tick()
            further.assert_called_once()
            self.a.step, self.a.spoken = 1, "line"
            self.tick()
            self.a.crew.waits = "line", crew.time.monotonic() - crew.LINE - 1  # simfight has a clock of its own
            self.tick()
            self.assertEqual(further.call_count, 2)

    def test_the_first_guest_speaks_for_the_enemies(self):
        self.arrive()
        self.b.position = SPOT
        self.assertTrue(self.a.crew.speaks)
        self.assertFalse(self.b.crew.speaks)
        self.gone()
        self.assertTrue(self.b.crew.speaks)

    def test_somebody_who_is_alive_speaks(self):
        """The mission does not wait where somebody lies while another one goes on."""
        self.b.crew.leave()
        self.a.crew.take([self.b, self.c], SPOT, 0.0, {"dungeon": PIT})
        self.arrive()
        self.c.arrived = self.b.settled = self.c.settled = True
        self.c.crew.arrived()
        self.gone()
        speaker = self.a.crew.speaker
        self.assertIs(speaker(), self.b)
        self.b.combat.dead, self.c.position = True, [SPOT[0] + 9.0, *SPOT[1:]]
        self.assertIs(speaker(), self.c)
        self.assertEqual((self.b.crew.speaks, self.c.crew.speaks), (False, True))
        self.tick()
        self.assertEqual(self.a.position, self.c.position)
        self.c.settled = False
        self.assertIs(speaker(), self.c)  # alive, and still loading
        self.c.combat.dead = True
        self.assertIs(speaker(), self.b)  # all lie there
        self.b.last_seen = self.c.last_seen = -math.inf
        self.assertIsNone(speaker())

    def real_ticker(self, turns=3):
        """The ticker of the gate itself, for some turns."""
        async def sleep(_):
            nonlocal turns
            turns -= 1
            if turns < 0:
                raise asyncio.CancelledError
        self.proto.transport = types.SimpleNamespace(sendto=lambda *args: None)
        for one in self.proto.sessions.values():
            one.enemies.tick = one.quests.tick = lambda *args: None
        with patch.object(gate.asyncio, "sleep", sleep), self.assertRaises(asyncio.CancelledError):
            asyncio.run(gate.GateUdp.ticker(self.proto))

    def test_an_error_stops_nobody_else(self):
        """The session of the host comes first; whatever goes wrong with him, the others get their turn, and he is gone."""
        self.arrive()
        self.b.settled = self.a.settled = True
        self.a.last_seen, self.b.position = crew.time.monotonic() - others.SILENT - 1, SPOT
        with patch.object(self.a.acts, "dead", side_effect=RuntimeError("broken")), patch.object(self.c, "keepalive") as turn:
            self.real_ticker()
            self.assertEqual(turn.call_count, 3)
        self.assertTrue(self.a.crew.empty)
        self.assertEqual(self.a.crew.members(), [self.b])

    def test_an_error_in_the_mission_or_at_the_end(self):
        self.arrive()
        self.a.last_seen = crew.time.monotonic() - 500
        self.a.settled = True
        with patch.object(self.a.crew, "abandon", side_effect=RuntimeError("broken")), patch.object(self.c, "keepalive") as turn:
            self.real_ticker(2)
            self.assertEqual(turn.call_count, 2)
        self.a.crew.abandon()
        self.a.crew.guests.clear()
        with patch.object(self.a.camps, "part", side_effect=RuntimeError("broken")) as part, patch.object(self.c, "keepalive") as turn:
            self.real_ticker(2)
            part.assert_called_once()  # not once more every time
            self.assertEqual(turn.call_count, 2)
        self.assertNotIn("1", self.proto.sessions)

    def test_silent_since(self):
        """Everybody takes him for gone at once, but how long he is gone stays true: a fireteam keeps his place for two minutes."""
        self.arrive()
        now = crew.time.monotonic()
        self.a.last_seen = now
        self.a.crew.abandon()
        self.assertEqual(now - self.a.last_seen, others.SILENT)
        self.a.crew.empty, self.a.last_seen = False, now - 50
        self.a.crew.abandon()
        self.assertEqual(now - self.a.last_seen, 50)

    def test_the_floor_goes_on_burning(self):
        self.arrive()
        self.gone(500)
        self.b.combat.dead, self.a.acts.hot = False, [self.b.position]
        loop = types.SimpleNamespace(call_later=lambda *args: later.append(args))
        later = []
        with patch.object(courses.asyncio, "get_running_loop", lambda: loop), patch.object(self.b.combat, "wound") as wound:
            self.a.acts.scorch()
            wound.assert_called_once()
            self.assertEqual(len(later), 1)
            self.a.crew.guests.clear()
            self.a.acts.scorch()  # nobody is left: it ends
            self.assertEqual(len(later), 1)

    def test_the_save(self):
        """He keeps what he had. What the mission still earns is not his, and it cannot change what he does in the meantime."""
        mine = self.a.avatar
        mine["items"] = {"1": 5}
        data = {"avatars": {"1": mine}}
        self.arrive()
        with patch.object(gate.DB, "data", data), patch.object(gate.DB, "avatars", lambda: data["avatars"]):
            self.gone()
            self.assertIsNot(data["avatars"]["1"], mine)
            mine["items"]["1"] = 99
            self.assertEqual(data["avatars"]["1"]["items"], {"1": 5})

    def test_logs_in_again(self):
        """The new session has the save; the old one goes on for the guest, also after 120 seconds, and does not listen to the old client."""
        mine = self.a.avatar
        data = {"avatars": {"1": mine}}
        self.arrive()
        with patch.object(gate.DB, "data", data), patch.object(gate.DB, "avatars", lambda: data["avatars"]):
            self.c.take_over("1")
        self.assertTrue(self.a.over and self.a.crew.empty)
        self.assertIsNot(data["avatars"]["1"], mine)
        self.b.position = SPOT
        self.assertIn("1", self.tick())
        self.a.datagram(b"anything at all")
        self.assertEqual(self.b.crew.host, self.a)
        self.assertGreaterEqual(crew.time.monotonic() - self.a.last_seen, others.SILENT)

    def test_a_guest_logs_in_again(self):
        self.arrive()
        self.c.take_over("2")
        self.assertEqual((self.a.crew.guests, self.b.crew.host, self.b.over, self.a.crew.empty), ([], None, True, False))

if __name__ == "__main__":
    unittest.main()
