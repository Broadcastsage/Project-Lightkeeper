"""How Osiris fights (server/osiris_fight.py): simulated fights, no game needed.

python -I tools/test_osiris.py [folder with the tables]"""
import asyncio
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

os.environ["DRGATE_OSIRIS"] = "1"
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import abilities  # noqa: E402
import cards  # noqa: E402
import draws  # noqa: E402
import duels  # noqa: E402
import gate  # noqa: E402
import hotfix  # noqa: E402
import osiris  # noqa: E402
import osiris_fight as fight  # noqa: E402
import osiris_mod  # noqa: E402
import relics  # noqa: E402
import rewards  # noqa: E402
import training  # noqa: E402
import wardrobe  # noqa: E402

GUN = "aw07c01"
START, EFFECT, HIT, SKILL, OVER = 1, 2, 3, 5, 11


class OsirisTests(unittest.TestCase):
    def setUp(self):
        self.s = s = self.session()
        self.f = s.abilities.osiris
        self.number = 1000

    def session(self, steps=0, traits=0):
        simfight.clock[0] = 1000.0
        s = simfight.session(osiris.ROLE)
        s.guids[s.avatar_id] = 1
        s.artifacts.places = lambda role: {}
        levels = {place: int(place in relics.AT_FIRST) for place in relics.FIELDS}
        levels.update(dict.fromkeys([*relics.MASTERY][:steps] + [*relics.TRAITS][:traits], 1))
        s.relics.levels[osiris.ROLE] = levels
        s.combat.props()
        s.landed = s.arrived = s.settled = True
        s.told = []
        s.entity_call = lambda *args, **kwargs: s.told.append(args)
        s.set_attr = lambda eid, path, value: s.told.append((eid, path, value))
        s.weapons = {"W": {"weaponID": GUN, "level": 60, "enhanceLevel": 0}}
        s.slot, s.ammo = "kinetic", {"kinetic": ["W", GUN, 40, 100]}
        s.abilities.first(osiris.ROLE, GUN)
        s.traits.reset()
        s.foes = {}
        s.enemies.find = s.foes.get
        s.cost = []
        real = s.damage
        s.damage = lambda eid, hit, amount, weak=False, how=None, **more: (s.cost.append((eid, amount, how)), real(eid, hit, amount, weak, how, **more))
        return s

    def foe(self, letter="A", place=(3.0, 0.0, 0.0), health=1e9):
        eid = letter.encode() * 16
        self.s.foes[eid] = SimpleNamespace(eid=eid, prefab_id=training.SOFT, pos=list(place), walker=None, immune=False, bursts=False, parts=[], session=self.s)
        self.s.monsters[eid] = self.s.full[eid] = health
        self.s.places[eid] = list(place)
        return eid

    def send(self, command, **data):
        self.s.cs_SkillLite__HandleTotalSkillLiteEventFromRPC(self.s.avatar_id, [[self.s.avatar_id.decode(), command, {int(k[1:]): v for k, v in data.items()}]])

    def use(self, skill):
        self.number += 1
        self.send(START, _1=self.number, _10=skill)
        self.send(SKILL, _1=self.number, _57=3)
        return self.number

    def effect(self, root, spell):
        self.number += 1
        self.send(EFFECT, _1=self.number, _3=root, _11=spell)
        return self.number

    def hits(self, number, *foes, **more):
        self.send(HIT, _1=number, _16=[{21: eid.decode(), 27: [3.0, 1.0, 0.0], **{int(k[1:]): v for k, v in more.items()}} for eid in foes])

    def shoot(self, eid, **more):
        self.number += 1
        self.hits(self.number, eid, **more)

    def wait(self, seconds):
        for _ in range(round(seconds * 10)):
            simfight.clock[0] += 0.1
            self.s.abilities.tick(simfight.clock[0])

    def on_buttons(self):
        known = self.s.abilities.known["SkillLite_skillData"]
        return tuple(next(skill for skill in fight.SKILLS if known[skill]["button"] == button) for button in fight.BUTTONS)

    def cost(self, skill):
        return [amount for _, amount, how in self.s.cost if how == skill]

    def test_choice(self):
        for gesture, choices in ((fight.BURN, (fight.FIRE, fight.WEAKEN)), (fight.SEAL, (fight.MEND, fight.FIELD))):
            for choice in choices:
                self.assertEqual(self.on_buttons(), (fight.BURN, fight.SEAL))
                before = self.f.energy
                self.use(gesture)
                self.assertEqual((self.on_buttons(), self.f.energy), (choices, before))
                self.use(choice)
                self.assertEqual((self.on_buttons(), self.f.energy), ((fight.BURN, fight.SEAL), before - 40))

    def test_choice_expires(self):
        self.use(fight.BURN)
        self.wait(10.2)
        self.assertEqual(self.on_buttons(), (fight.BURN, fight.SEAL))
        self.use(fight.FIRE)
        self.assertEqual(self.f.energy, 200)

    def test_gesture_without_end(self):
        self.send(START, _1=5, _10=fight.SEAL)
        self.wait(1)
        self.assertEqual(self.on_buttons(), (fight.MEND, fight.FIELD))

    def test_energy(self):
        for _ in range(5):
            self.use(fight.BURN)
            self.use(fight.FIRE)
        self.assertEqual(self.f.energy, 0)
        self.use(fight.BURN)
        self.assertEqual(self.on_buttons(), (fight.BURN, fight.SEAL))
        slots = self.s.abilities.known["Slot_slotData"]
        self.assertEqual((slots[51]["curEnergy"], slots[90]["curEnergy"]), (0, 0))
        self.wait(3.05)
        self.assertEqual(self.f.energy, 15)
        self.shoot(self.foe())
        self.assertEqual(self.f.energy, 19)
        self.assertEqual((slots[51]["curEnergy"], slots[90]["curEnergy"]), (19, 19))

    def test_weapon_change_keeps_state(self):
        self.use(fight.BURN)
        self.wait(0.2)
        passive = self.s.abilities.known["SkillLite_skillData"][fight.PASSIVE]["cid"]
        self.assertTrue(passive)
        self.s.abilities.hold("aw13b02")
        self.assertEqual(self.on_buttons(), (fight.FIRE, fight.WEAKEN))
        self.assertEqual(self.s.abilities.known["SkillLite_skillData"][fight.PASSIVE]["cid"], passive)

    def phoenix(self):
        self.use(fight.BURN)
        root = self.use(fight.FIRE)
        return self.effect(self.effect(root, 984), fight.PHOENIX)

    def test_phoenix(self):
        one, two = self.foe(), self.foe("B")
        bird = self.phoenix()
        self.hits(bird, one, two)
        self.hits(bird, one)  # too soon
        self.assertEqual(len(self.cost(fight.FIRE)), 2)
        self.wait(0.2)
        self.hits(bird, one)
        self.assertEqual(len(self.cost(fight.FIRE)), 3)
        self.wait(5)
        self.assertFalse(self.f.birds)
        self.assertIn(10, [told[1][0][1] for told in self.s.told if told[0] == "SkillLite.HandleTotalSkillLiteEventFromRPC"])
        self.hits(bird, one)
        self.assertEqual(len(self.cost(fight.FIRE)), 3)

    def test_phoenix_ended_by_client(self):
        bird = self.phoenix()
        self.send(OVER, _1=bird)
        self.assertFalse(self.f.birds)

    def test_level(self):
        eid = self.foe()
        self.hits(self.phoenix(), eid)
        self.s.relics.levels[osiris.ROLE][relics.FIRST] = 18
        self.hits(self.phoenix(), eid)
        low, high = self.cost(fight.FIRE)
        self.assertAlmostEqual(high / low, 4, places=5)

    def test_weak_point(self):
        eid, other = self.foe(), self.foe("B")
        self.use(fight.BURN)
        flare = self.effect(self.use(fight.WEAKEN), fight.FLARE)
        self.hits(flare, eid)
        self.hits(flare, other)
        self.assertEqual((len(self.cost(fight.WEAKEN)), list(self.f.points)), (1, [eid]))
        self.shoot(eid)  # beside it
        self.assertEqual(len(self.cost(fight.WEAKEN)), 1)
        for _ in range(7):
            self.wait(0.3)
            self.shoot(eid, _26=fight.WEAK_PART)
        self.assertEqual((len(self.cost(fight.WEAKEN)), self.f.points), (1 + 6 + 2, {}))  # with two Overloads

    def weak(self, eid):
        self.use(fight.BURN)
        self.hits(self.effect(self.use(fight.WEAKEN), fight.FLARE), eid)

    def test_overload(self):
        """Every third hit on the weak point repeats a share of what the last three shots did"""
        eid = self.foe()
        self.weak(eid)
        self.s.cost.clear()
        for _ in range(3):
            self.wait(0.3)
            self.shoot(eid, _26=fight.WEAK_PART)
        amounts = [amount for _, amount, _ in self.s.cost]
        self.assertEqual(len(amounts), 7)
        self.assertAlmostEqual(amounts[-1], fight.OVERLOADS * sum(amounts[:-1]), delta=amounts[-1] * 0.1)

    def test_phoenix_grows(self):
        eid, bird = self.foe(), self.phoenix()
        self.hits(bird, eid)
        self.wait(3.05)
        self.hits(bird, eid)
        first, later = self.cost(fight.FIRE)
        self.assertAlmostEqual(later / first, 1 + 3 * fight.GROWS)

    def test_phoenix_lasts_longer_with_precise_shots(self):
        eid, bird = self.foe(), self.phoenix()
        self.f.shot(eid, {}, True)
        self.hits(bird, eid)
        start = self.f.bird["until"]
        self.f.shot(eid, {}, False)
        self.assertEqual(self.f.bird["until"], start)
        self.f.shots.clear()
        self.f.shot(eid, {}, True, 1.0, True)
        self.assertAlmostEqual(self.f.bird["until"], start + fight.LONGER_LINEAR)
        for _ in range(9):
            self.f.shots.clear()
            self.f.shot(eid, {}, True)
        self.assertEqual(self.f.bird["until"], self.f.bird["end"])

    def button(self, skill):
        return self.s.abilities.known["SkillLite_skillData"][skill]["button"]

    def rise(self, eid=None, **more):
        self.s.position = [0.0, 0.0, 0.0]
        self.weak(eid or self.foe(**more))
        self.use(fight.SUPER)

    def test_which_super(self):
        """It follows his last attack, only while the Super is ready, and not for long"""
        eid = self.foe()
        self.assertFalse(self.f.eye)
        self.weak(eid)
        self.assertTrue(self.f.eye)
        self.wait(8.1)
        self.assertFalse(self.f.eye)
        self.weak(eid)
        self.use(fight.BURN)
        self.use(fight.FIRE)
        self.assertFalse(self.f.eye)
        self.wait(20)
        self.s.abilities.charge(abilities.info(fight.SUPER), 10)
        self.weak(eid)
        self.assertFalse(self.f.eye)
        self.use(fight.SUPER)
        self.assertFalse(self.f.eye_until)
        self.assertTrue(self.s.abilities.form)

    def test_eye(self):
        self.rise()
        me = self.s.avatar_id
        self.assertTrue(self.f.eye_until and (me, fight.HOVERS) in self.f.buffs)
        self.assertEqual(([self.button(skill) for skill in (fight.DASH, fight.WEAKEN, fight.SUPER)], self.f.guard, self.s.abilities.form), ([10, 9, 12], fight.EYE_GUARD, None))
        self.assertFalse(self.f.full())
        self.wait(1.2)
        self.assertEqual([one[1:] for one in self.s.told if one[0] == "SuperAbility.ExitTransformServer"], [(100,), (100,), (100, {"hover": True})])
        self.s.abilities.hold("aw13b02")  # with another weapon he stays in it
        self.assertEqual([self.button(skill) for skill in (fight.DASH, fight.WEAKEN, fight.BURN)], [10, 9, 0])
        energy = self.f.energy
        self.use(fight.DASH)
        self.assertEqual(self.f.energy, energy)
        self.wait(10.1)
        self.assertFalse(self.f.eye_until or (me, fight.HOVERS) in self.f.buffs)
        self.assertEqual((self.on_buttons(), fight.DASH in self.s.abilities.known["SkillLite_skillData"], self.button(fight.SUPER)), ((fight.BURN, fight.SEAL), False, 12))

    def test_eye_breaks_everywhere(self):
        """In it the weak point waits, a shot anywhere hits it, and it takes more than six"""
        eid = self.foe()
        self.rise(eid)
        self.s.cost.clear()
        for _ in range(8):
            self.wait(1)
            self.shoot(eid)
        self.assertEqual(len(self.cost(fight.WEAKEN)), 8 + 2)
        self.assertIn(eid, self.f.points)

    def test_eye_reloads(self):
        self.rise()
        size = gate.combat.magazine(GUN)[0]
        self.s.ammo["kinetic"][2:] = size - 1, 100
        self.f.fired()
        self.assertEqual(self.s.ammo["kinetic"][2:], [size, 99])
        self.wait(10.1)
        self.s.ammo["kinetic"][2:] = size - 1, 100
        self.f.fired()
        self.assertEqual(self.s.ammo["kinetic"][2:], [size - 1, 100])

    def test_fire_ring(self):
        eid, far = self.foe(), self.foe("B", (30.0, 0.0, 0.0))
        self.rise(eid)
        self.s.cost.clear()
        root = self.use(fight.WEAKEN)
        self.assertEqual(self.f.energy, 160)
        self.number += 1
        self.send(EFFECT, _1=self.number, _3=root, _11=fight.FLARE, _106=[0.0, 5.0, 0.0], _107=[0.6, -0.8, 0.0])
        self.assertFalse(self.s.abilities.known["SkillLite_skillData"][fight.WEAKEN]["enable"])
        self.wait(6)  # it meets the ground 3.75 metres away
        self.assertEqual({one for one, *_ in self.s.cost}, {eid})
        self.assertEqual(len(self.s.cost), 5)
        self.assertFalse(self.f.ring and self.f.ring[2])
        self.wait(5)
        self.assertTrue(self.s.abilities.known["SkillLite_skillData"][fight.WEAKEN]["enable"])

    def test_fire_ring_straight_ahead(self):
        eid = self.foe(place=(14.0, 0.0, 0.0))
        self.rise(eid)
        root = self.use(fight.WEAKEN)
        self.s.cost.clear()
        self.number += 1
        self.send(EFFECT, _1=self.number, _3=root, _11=fight.FLARE, _106=[0.0, 4.0, 0.0], _107=[1.0, 0.0, 0.0])
        self.wait(6)
        self.assertEqual(len(self.s.cost), 5)

    def test_ring_slows(self):
        eid = self.foe()
        self.rise(eid)
        root = self.use(fight.WEAKEN)
        self.hits(self.effect(root, fight.FLARE), eid)
        self.assertEqual((self.f.pace(eid), self.f.gun(False, eid)), (fight.RING_SLOW, fight.RING_MORE))
        self.assertEqual((self.f.pace(b"x"), self.f.gun(False, b"x")), (1, 1))

    def test_sword_sings(self):
        """While the phoenix flies it is in the blows of the sword"""
        eid, bird = self.foe(), self.phoenix()
        self.hits(bird, eid)
        self.send(START, _1=500, _10=fight.SUPER)
        for seconds, expected in (3, [fight.SWORD, fight.FIRE]), (3, [fight.SWORD]):
            self.wait(seconds)
            self.s.cost.clear()
            self.send(START, _1=501, _10=fight.SWORD)
            self.hits(self.effect(501, 1178), eid)
            self.assertEqual([how for _, _, how in self.s.cost], expected)

    def test_echo(self):
        """After a Super his last attacks come once more, each four seconds after it was"""
        for talents, share in (((), 0), ((fight.REBIRTH,), 0.5)):
            self.with_talents(*talents)
            eid = self.foe()
            self.rise(eid)
            self.wait(2)
            self.shoot(eid)  # too early for it
            self.wait(6)
            self.s.cost.clear()
            self.shoot(eid)
            did = sum(amount for _, amount, how in self.s.cost)
            self.wait(2.2)
            self.assertEqual((self.f.eye_until, self.cost(fight.SUPER)), (0, []))
            self.wait(2)
            self.assertAlmostEqual(sum(self.cost(fight.SUPER)), did * share)

    def test_echo_of_the_sword(self):
        self.with_talents(fight.REBIRTH)
        eid, other = self.foe(), self.foe("B")
        self.send(START, _1=500, _10=fight.SUPER)
        self.send(START, _1=501, _10=fight.SWORD)
        self.hits(self.effect(501, 1178), eid)
        self.wait(1)
        self.s.monsters[eid] = 0  # whom he had hit is dead: another one gets it
        self.s.abilities.leave()  # the button that ends it
        self.wait(3.2)
        self.assertAlmostEqual(self.cost(fight.SUPER)[0], self.cost(fight.SWORD)[0] / 2)
        self.assertEqual(self.s.cost[-1][0], other)

    def test_nothing_of_it_for_others(self):
        self.rise()
        self.s.characters.role = "h104"
        self.s.abilities.become("h104", GUN)
        self.assertFalse(self.f.eye_until or self.f.buffs or self.f.press(fight.SUPER, 1))

    def test_health(self):
        combat = self.s.combat
        combat.life["hp"] = 10.0
        self.use(fight.SEAL)
        self.use(fight.MEND)
        self.assertAlmostEqual(combat.life["hp"], 45)
        combat.full["hp"] = 1000.0
        self.wait(8)
        self.assertAlmostEqual(combat.life["hp"], 45 + 7 * 20)
        self.assertFalse(self.f.mending)

    def test_field(self):
        near = [self.foe(letter, (1.0 + n, 0.0, 0.0)) for n, letter in enumerate("ABCD")]
        far = self.foe("F", (9.0, 0.0, 0.0))
        self.use(fight.SEAL)
        self.use(fight.FIELD)
        self.assertEqual(self.f.guard, fight.FIELD_GUARD)
        self.wait(5)
        struck = [eid for eid, _, how in self.s.cost if how == fight.FIELD]
        self.assertEqual(len(struck), 3)
        self.assertNotIn(far, struck)
        self.assertEqual(self.f.guard, 1)
        self.assertTrue(near)

    def test_mastery(self):
        eid = self.foe()
        self.use(fight.SEAL)
        self.use(fight.MEND)
        self.assertEqual(self.f.reckoning, 0)
        self.s = s = self.session(steps=2)
        self.f, eid = s.abilities.osiris, self.foe()
        self.use(fight.SEAL)
        self.use(fight.MEND)
        self.assertEqual(self.f.reckoning, 3)
        for _ in range(4):
            self.shoot(eid)
        self.assertEqual((self.f.reckoning, len(self.cost(fight.MASTERY))), (0, 3))

    def test_traits(self):
        self.use(fight.BURN)
        self.assertEqual((self.f.guard, self.f.gun(True)), (1, 1))
        self.s = self.session(traits=2)
        self.f = self.s.abilities.osiris
        self.use(fight.BURN)
        self.assertEqual((self.f.guard, self.f.gun(False)), (fight.WORDS_GUARD, 1))
        self.assertAlmostEqual(self.f.gun(True), 1.02)
        self.wait(10.1)
        self.assertEqual((self.f.guard, self.f.gun(True)), (1, 1))

    def test_shot_counts_once(self):
        eid, self.f.energy = self.foe(), 100.0
        self.hits(77, eid)
        self.hits(77, eid)
        self.assertEqual(self.f.energy, 104)

    def test_super(self):
        eid = self.foe()
        self.use(fight.BURN)
        self.send(START, _1=500, _10=171)
        given = [told[1][1] for told in self.s.told if len(told) == 3 and told[1][0] == "SkillLite_skillData"]
        self.assertLess(max(n for n, skill in enumerate(given) if skill in fight.SKILLS), given.index(2204))
        self.wait(0.1)
        self.assertEqual((self.s.abilities.form["skillID"], self.button(fight.BURN), self.button(fight.SEAL)), (171, 0, 0))
        self.send(START, _1=501, _10=2203)
        self.hits(self.effect(501, 1178), eid)
        self.assertEqual(len(self.cost(2203)), 1)
        self.assertGreater(self.cost(2203)[0], 100)
        self.assertEqual(self.f.energy, 200)

    def test_super_back_up(self):
        """The button of the dive is the way up while he stands on the ground."""
        def on():
            buttons = {told[1][1]: told[2] for told in self.s.told if len(told) == 3 and told[1][0] == "SkillLite_skillData" and told[1][2:] == ["button"]}
            return [skill for skill in (fight.DIVE, fight.RISE) if buttons[skill] == fight.DIVE_BUTTON]
        self.send(START, _1=500, _10=fight.SUPER)
        self.s.landed = False
        self.wait(1)
        self.assertEqual(on(), [fight.DIVE])
        self.s.landed = True
        self.wait(1)
        self.assertEqual(on(), [fight.RISE])
        self.s.landed = False
        self.wait(0.2)
        self.assertEqual(on(), [fight.DIVE])
        me = self.s.avatar_id
        self.assertIn((me, fight.HOVERS), self.f.buffs)
        self.wait(60)
        self.assertIsNone(self.s.abilities.form)
        self.assertNotIn((me, fight.HOVERS), self.f.buffs)

    def test_super_ends_the_hovering(self):
        """The state goes with the Super itself, not only at the next tick: until it is gone he hangs in the air."""
        self.send(START, _1=500, _10=fight.SUPER)
        self.s.landed = False
        self.wait(1)
        self.assertIn((self.s.avatar_id, fight.HOVERS), self.f.buffs)
        self.s.abilities.leave()
        self.assertNotIn((self.s.avatar_id, fight.HOVERS), self.f.buffs)

    def test_death(self):
        self.use(fight.BURN)
        self.use(fight.FIRE)
        self.wait(0.1)
        self.s.combat.dead = True
        self.wait(0.1)
        slots = self.s.abilities.known["Slot_slotData"]
        self.assertEqual((self.f.energy, slots[90]["curEnergy"], slots[51]["curEnergy"]), (200, 200, 40))
        self.assertFalse(self.f.birds or self.f.running)

    def test_somebody_else(self):
        self.use(fight.SEAL)
        self.use(fight.FIELD)
        self.wait(0.2)
        self.s.characters.role = "h104"
        self.s.abilities.become("h104", GUN)
        self.assertFalse(self.f.buffs or self.f.casts or self.f.strikes)
        self.assertNotIn(fight.PASSIVE, self.s.abilities.known["SkillLite_skillData"])
        self.assertEqual((self.f.guard, self.f.gun(True)), (1, 1))

    def test_rows(self):
        self.assertEqual(relics.place_of(osiris.ROLE, 1842), relics.FIRST)
        self.assertEqual(relics.place_of(osiris.ROLE, 1851), relics.SECOND)
        for role in ("h104", "h308"):
            self.assertFalse(set(abilities.of(role)) & {*fight.SKILLS, fight.PASSIVE, fight.MASTERY})
        self.assertTrue(math.isfinite(sum(self.f.much(what, fight.MEND if isinstance(what, str) else what) for what in fight.NUMBERS)))

    def test_ghost(self):
        """Sagira is his Ghost, and nobody else can have her."""
        self.assertEqual(wardrobe.plain(osiris.ROLE)[wardrobe.GHOST], osiris.SAGIRA)
        dress = gate.game_table("DressData")[str(osiris.SAGIRA)]
        self.assertEqual((dress["ghostID"], dress["roleId"]), (osiris.SHELL, [osiris.ROLE]))
        self.assertIn("sagira", gate.game_table("BaseModel")[osiris.SHELL]["modelFile"][0])
        self.assertNotEqual(wardrobe.plain(osiris.LIKE)[wardrobe.GHOST], osiris.SAGIRA)

    def login(self, roleid="r", **avatar):
        """What he and Tan-2 carry after a login with this save: {role: {slot: weaponID}}."""
        gear = {"Backpack_weaponData": {}, "Role_roleData": {}}
        for role in (osiris.ROLE, osiris.LIKE):
            for name, data in gate.loadout(roleid, int(role[1:])).items():
                if name in gear:
                    gear[name].update(data)
        s = mock.Mock(avatar=avatar, avatar_id=b"me")
        s.season.state.return_value = {"stage": 1}
        made = rewards.Rewards(s).props(gear)
        return {role: {slot: made["Backpack_weaponData"][uid]["weaponID"] for slot, uid in data["equips"].items()}
                for role, data in gear["Role_roleData"].items()}, made["Backpack_weaponData"]

    def test_linear_fusion_rifle(self):
        """He has one in the place of Tan-2's sniper rifle, and she keeps hers."""
        guns, roles = gate.game_table("WeaponData"), gate.game_table("RoleData")
        self.assertEqual([guns[roles[osiris.ROLE][slot]]["gunType"] for slot in ("Slot1Weapon", "Slot2Weapon")], [3, 5])
        self.assertEqual(roles[osiris.ROLE]["heavySlotGunType"], [5])
        self.assertEqual(roles[osiris.LIKE]["heavySlotGunType"], [10])
        worn, _ = self.login()
        self.assertEqual(worn[osiris.ROLE], {"kinetic": "aw03c01", "energy": osiris.LINEAR})
        self.assertEqual(worn[osiris.LIKE]["energy"], "aw10c01")

    def test_old_sniper_rifles(self):
        """A save from before: what he may not carry any more is not lost, and nobody has a weapon that is not for him."""
        def gun(uid, weapon, **more):
            return {**gate.weapon_record(uid, weapon, 5), **more}
        mine, hers = "rh113w2", "rh104w2"
        # the one he began with, with another level and a mod
        mods = {"m": {"usingWeapon": [mine, "x"]}}
        worn, bag = self.login(weapons={mine: gun(mine, "aw10c01", level=30, isFocus=True, moduleDict={1: "m"})}, mods=mods,
                               equips={osiris.ROLE: {"energy": mine}})
        self.assertEqual(worn[osiris.ROLE]["energy"], osiris.LINEAR)
        self.assertEqual((bag[mine]["level"], bag[mine]["isFocus"], bag[mine]["moduleDict"]), (30, True, {}))
        self.assertEqual(bag[mine]["fixPerk"], gate.weapon_record(mine, osiris.LINEAR, 0)["fixPerk"])
        self.assertEqual(mods["m"]["usingWeapon"], ["x"])
        # another one, while his own had been dismantled
        worn, bag = self.login(weapons={"found": gun("found", "aw10a07")}, equips={osiris.ROLE: {"energy": "found"}}, gone=[mine])
        self.assertEqual((worn[osiris.ROLE]["energy"], bag["found"]["weaponID"]), (osiris.LINEAR, "aw10a07"))
        # the two had changed their rifles
        worn, _ = self.login(equips={osiris.ROLE: {"energy": hers}, osiris.LIKE: {"energy": mine}})
        self.assertEqual((worn[osiris.ROLE]["energy"], worn[osiris.LIKE]["energy"]), (osiris.LINEAR, "aw10c01"))
        # one that he may carry stays
        worn, _ = self.login(weapons={"new": gun("new", "aw05a02")}, equips={osiris.ROLE: {"energy": "new"}})
        self.assertEqual(worn[osiris.ROLE]["energy"], "aw05a02")

    def test_no_sword_on_his_back(self):
        """Only his relic is too small to see there: Tan-2 keeps hers"""
        models = gate.game_table("BaseModel")
        self.assertLess(models["relic113"]["carryScale"], 0.01)
        self.assertGreater(models["relic104"]["carryScale"], 0.5)

    def test_his_relic_has_its_own_name(self):
        """It is his bracers, not the sword of Tan-2"""
        his = osiris.add("ReliquaryData", {"104": {"name": "3600755472", "getDesc": "hers"}})["113"]
        self.assertEqual((his["name"], his["getDesc"]), (osiris.RELIC, osiris.RELIC))

    def test_nothing_of_her_stances(self):
        """Her talents, what comes after them, Ascend and the icon of Twilight Shift, which turns her abilities around, are not his"""
        hers = {"talent_1": "1975", "talent_6": "1977", "halo_0": "3166", "halo_6": "3180", "passivePrimeSkill": ["2524"]}
        his = osiris.add("ReliquaryData", {"104": {**hers, "skillPairDict": [{"originSkillID": 1814, "pairSkillID": 1813}]}})["113"]
        self.assertFalse(his["skillPairDict"])
        for name, skill in hers.items():
            self.assertNotEqual(his[name], skill)
        skills = {number: row for _, number, row in osiris.ROWS["SkillLite/SkillInfo"]}
        with mock.patch.object(relics.combat, "table", lambda name: {"113": his} if name == "ReliquaryData" else {}):
            shown = [int(skill) for place in relics.FIELDS for skill in relics.abilities(osiris.ROLE, place)]
            self.assertFalse([skill for skill in shown if skill not in skills and skill != 120001])
        for number in (*osiris.TALENTS, osiris.ASCEND):  # no text with a number of hers
            self.assertEqual((skills[number]["ALL_TEXT_TOKEN"], skills[number]["tipDesc"]), ({}, osiris.TEXTS[number][0]))
        self.assertNotIn("104c1", [icon for row in skills.values() for icon in row["IconList"]])

    def with_talents(self, *talents, traits=0):
        self.s = self.session(traits=traits)
        self.f = self.s.abilities.osiris
        self.s.relics.levels[osiris.ROLE].update({[*relics.TALENTS][n - 1]: 1 for n in talents})

    def both(self, talent, amount):
        """What this gives without the talent and with it"""
        found = []
        for talents in ((), (talent,)):
            self.with_talents(*talents)
            found.append(amount())
        return found

    def test_talent_phoenix(self):
        def one():
            self.hits(self.phoenix(), self.foe())
            return self.cost(fight.FIRE)[0]
        plain, more = self.both(fight.WINGS, one)
        self.assertAlmostEqual(more / plain, 1.25)

    def test_talent_paths(self):
        def one():
            for gesture, choice in ((fight.BURN, fight.FIRE), (fight.BURN, fight.WEAKEN), (fight.SEAL, fight.FIELD)):
                self.use(gesture)
                self.use(choice)
            return self.f.energy
        self.assertEqual(self.both(fight.PATHS, one), [80, 95])  # not from Burn to Burn
        self.f.energy = 200
        self.wait(10.2)
        self.use(fight.BURN)
        self.use(fight.FIRE)
        self.assertEqual(self.f.energy, 160)  # too late

    def test_talent_weak_point(self):
        def one():
            eid = self.foe()
            self.use(fight.BURN)
            self.hits(self.effect(self.use(fight.WEAKEN), fight.FLARE), eid)
            self.wait(0.3)
            self.shoot(eid, _26=fight.WEAK_PART)
            self.wait(6.5)
            return self.cost(fight.WEAKEN)[1], bool(self.f.points)
        (plain, over), (more, still) = self.both(fight.FORESEEN, one)
        self.assertAlmostEqual(more / plain, 1.3)
        self.assertEqual((over, still), (False, True))

    def test_talent_field(self):
        def one():
            self.foe()
            self.s.combat.life["hp"], self.s.combat.full["hp"], self.s.combat.hurt = 10.0, 1000.0, simfight.clock[0] + 99
            self.use(fight.SEAL)
            self.use(fight.FIELD)
            self.wait(5)
            return self.s.combat.life["hp"]
        self.assertEqual(self.both(fight.WARD, one), [10, 85])

    def test_talent_super(self):
        def one():
            self.send(START, _1=500, _10=171)
            self.wait(1)
            before = self.s.abilities.until
            for n in range(9):
                self.f.killed(b"x", 2203)
            self.f.killed(b"x", GUN)
            return self.s.abilities.until - before
        plain, more = self.both(fight.DAWN, one)
        self.assertEqual(plain, 0)
        self.assertGreater(more, 0)
        self.assertLessEqual(more, 12.01)

    def test_talent_rebirth(self):
        self.with_talents(fight.REBIRTH)
        life, full = self.s.combat.life, self.s.combat.full
        self.f.energy, life["shield"] = 20.0, 0.0
        self.s.combat.wound(None, 1e6, 0)
        self.assertEqual((self.s.combat.dead, self.f.energy), (False, 200))
        self.assertAlmostEqual(life["hp"], 0.3 * full["hp"])
        self.assertTrue(self.f.mending)
        self.s.combat.wound(None, 1e6, 0)  # nothing hurts him for a moment
        self.assertFalse(self.s.combat.dead)
        self.f.reset()  # another place does not bring it back sooner
        self.assertIsNone(self.f.rise())
        simfight.clock[0] += 120
        self.assertTrue(self.f.rise())
        self.with_talents()
        self.assertIsNone(self.f.rise())

    def test_third_trait(self):
        for traits, energy in ((2, 100), (3, 120)):
            self.with_talents(traits=traits)
            eid, self.f.energy = self.foe(), 100.0
            self.f.killed(eid, GUN)
            self.assertEqual(self.f.energy, 100)  # without the weak point
            self.f.points[eid] = [simfight.clock[0] + 5, 6, 0]
            self.f.killed(eid, GUN)
            self.assertEqual(self.f.energy, energy)

    def test_ascend(self):
        def one(level):
            self.with_talents()
            self.s.relics.saved(osiris.ROLE)["primeLevel"] = level
            before = self.s.traits.always(b"x")
            self.use(fight.SEAL)
            self.use(fight.MEND)
            during = self.s.traits.always(b"x")
            self.wait(6.1)
            return before, during, self.s.traits.always(b"x")
        self.assertEqual([one(level) for level in (0, 1, 5)], [(0, 0, 0), (0, 0.08, 0), (0, 0.2, 0)])

    def test_crystals(self):
        """One for each of the team levels, and each talent takes one"""
        told = []
        s = SimpleNamespace(avatar={"teamLevel": 9}, avatar_id=b"me", characters=SimpleNamespace(role="h104"), handbook=mock.Mock(),
                            set_attr=lambda eid, path, value: told.append((path, value)), entity_call=lambda *args, **more: None,
                            rewards=mock.Mock(spend=lambda cost: False))
        page = relics.Relics(s)
        page.measure = lambda *roles, **more: None
        page.levels = {osiris.ROLE: dict.fromkeys(relics.FIELDS, 0)}
        with mock.patch.object(relics.gate, "DB", mock.Mock()):
            page.talent(osiris.ROLE, 0)
            self.assertEqual((page.crystals(osiris.ROLE), page.number(osiris.ROLE, relics.TALENTS)), (0, 0))
            s.avatar["teamLevel"] = 25
            page.count()
            self.assertEqual(told[-1], (["Reliquary_specialityItemDict", osiris.ROLE], 2))
            page.talent(osiris.ROLE, 1)  # not before the first
            for number in range(3):
                page.talent(osiris.ROLE, number)
            self.assertEqual((page.crystals(osiris.ROLE), page.number(osiris.ROLE, relics.TALENTS)), (0, 2))
            self.assertEqual(told[-1], (["Reliquary_specialityItemDict", osiris.ROLE], 0))
            moves = (["Role_roleData", osiris.ROLE, "dynamicIcon"], True)
            s.avatar["teamLevel"] = 60
            for number in range(2, 6):
                self.assertNotIn(moves, told)
                page.talent(osiris.ROLE, number)
            self.assertIn(moves, told)  # his portrait, with the sixth
            data = {"Role_roleData": {osiris.ROLE: {"reliquaryData": {"levelData": dict(page.levels[osiris.ROLE])}}, "h104": {}}}
            page.crystals = lambda role: 0
            page.props(data)  # and at the next login
            self.assertEqual([data["Role_roleData"][role]["dynamicIcon"] for role in (osiris.ROLE, "h104")], [True, False])

    def test_crystals_from_the_draws(self):
        """They come on top of those of the team level, which go first"""
        s = SimpleNamespace(avatar={"teamLevel": 10, "items": {str(osiris.CRYSTAL): 2}}, avatar_id=b"me", characters=SimpleNamespace(role="h104"),
                            handbook=mock.Mock(), set_attr=lambda *args: None, entity_call=lambda *args, **more: None)
        page = relics.Relics(s)
        page.measure = lambda *roles: None
        page.levels = {osiris.ROLE: dict.fromkeys(relics.FIELDS, 0)}

        def spend(cost):
            items = s.avatar["items"]
            if any(items.get(str(item), 0) < number for item, number in cost.items()):
                return False
            for item, number in cost.items():
                items[str(item)] -= number
            return True
        s.rewards = SimpleNamespace(spend=spend)
        with mock.patch.object(relics.gate, "DB", mock.Mock()):
            left = [page.crystals(osiris.ROLE)]
            for number in range(4):
                page.talent(osiris.ROLE, number)
                left.append(page.crystals(osiris.ROLE))
            self.assertEqual((left, page.number(osiris.ROLE, relics.TALENTS)), ([3, 2, 1, 0, 0], 3))
            s.avatar["teamLevel"] = 60  # five more, however the others were paid for
            self.assertEqual(page.crystals(osiris.ROLE), 5)

    def test_draws(self):
        """He can be chosen where the player chooses, as long as the mod is on"""
        open_to_all = [pool for pool in draws.pools() if draws.choices(pool)]
        self.assertTrue(open_to_all)
        for pool in open_to_all:
            self.assertIn(osiris.ROLE, draws.choices(pool))
        sent = osiris.for_client(draws.gate.game_table)["GachaPoolData"]
        self.assertEqual({key: row["optionalRoleList"] for _, key, row in sent}, {pool: draws.choices(pool) for pool in open_to_all})
        for pool in {*draws.pools()} - {*open_to_all}:
            self.assertNotIn(osiris.ROLE, draws.choices(pool))
        with mock.patch.dict(os.environ, {"DRGATE_OSIRIS": "0"}):
            self.assertNotIn(osiris.ROLE, osiris.add("GachaPoolData", {"1": {"isOptional": True, "optionalRoleList": ["h104"]}})["1"]["optionalRoleList"])

    def test_drawn(self):
        pool = next(pool for pool in draws.pools() if draws.choices(pool))
        s = mock.Mock(avatar={"items": {}}, avatar_id=b"me")
        s.relics.wanted.return_value = 1
        page = draws.Draws(s)
        with mock.patch.object(draws.gate, "DB", mock.Mock()):
            page.select(pool, osiris.ROLE)
        card = next(card for card in draws.cards(pool).values() if card.get("isDynamicRole"))
        self.assertEqual(page.item(pool, card), osiris.SELF)
        self.assertEqual(page.item(pool, {"isDynamicFragment": True}), osiris.CONDENSATE)
        self.assertEqual(page.again(osiris.SELF, 36), {osiris.CRYSTAL: 1, draws.FORTUNA_CRYSTAL: 36})
        page.state["history"] = {str(pool): [f"1_{osiris.SELF}_1", "1_4300006_1"]}
        self.assertEqual(len(page.props()["Gacha_gachaHistory"][pool]), 2)
        known = {item: data for item, data in draws.rewards.items().items() if item != osiris.SELF}
        with mock.patch.object(draws.rewards, "items", lambda: known):
            self.assertEqual(page.props()["Gacha_gachaHistory"][pool], ["1_4300006_1"])  # the mod is off

    def test_portrait(self):
        def pictures():
            return osiris.add("RoleData", {osiris.LIKE: {"newRoleIcon": "his", "roleIcon": "his"}})
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(osiris, "PORTRAIT", os.path.join(folder, "portrait.dat")):
            self.assertEqual(pictures()[osiris.ROLE]["newRoleIcon"], "his")
            open(osiris.PORTRAIT, "wb").close()
            self.assertEqual({name: pictures()[osiris.ROLE][name] for name in osiris.PICTURES}, osiris.PICTURES)
            self.assertEqual(pictures()[osiris.LIKE], {"newRoleIcon": "his", "roleIcon": "his"})

    def test_mark(self):
        """The eye on an enemy with his weak point: only with the file, and never on Umeko's"""
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(osiris, "MARK", os.path.join(folder, "mark.dat")):
            before = osiris.rows()["BaseModel"]
            self.assertFalse([row for row in before if "weakness" in row[1]])
            open(osiris.MARK, "wb").close()
            *others, (like, key, row) = osiris.rows()["BaseModel"]
            self.assertEqual((others, like, key), (before, "e113a1_weakness", "e113a1_weakness"))
            self.assertEqual((row["modelFile"], row["fpsModelFile"]), (osiris.MARK_LOOKS, osiris.MARK_LOOKS))
        root = Path(__file__).resolve().parent.parent
        source = (root / "loader" / "src" / "portrait.c").read_text(encoding="utf-8")
        self.assertEqual([int(size) for size in re.findall(r"\{ 0x[0-9a-f]{16}, (\d+) \}", source)], [*osiris_mod.MARK_SIZES, osiris_mod.SIGNATURE_SIDE])

    def test_signature(self):
        """The place of his signature is never the white square of a missing picture"""
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(osiris, "SIGNATURE", os.path.join(folder, "signature.dat")):
            table = hotfix.opnames()
            if not table:
                self.skipTest("no runtime/opmap.json")
            picture = osiris.SIGNATURE_PICTURE.encode()
            without = hotfix.osiris_signature(table)
            self.assertIn(hotfix.NOBODY.encode(), without)
            self.assertNotIn(picture, without)
            open(osiris.SIGNATURE, "wb").close()
            self.assertIn(picture, hotfix.osiris_signature(table))

    def test_texts(self):
        """All of his texts are in each language that the game has, with its numbers, and a mod can change no others"""
        source = Path(__file__).resolve().parent / "osiris_texts.json"
        said = json.loads(source.read_text(encoding="utf-8"))
        self.assertEqual({*said}, {*osiris.LANGUAGES} - {"en"})
        for language, known in said.items():
            self.assertEqual({*known}, osiris.english(), language)
            for text, new in known.items():
                numbers = [{*re.findall(r"\d+(?:\.\d+)?", each)} for each in (text, new)]
                self.assertLessEqual(numbers[0], numbers[1], (language, text))  # Japanese also has a 1 where English says "a"
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(osiris, "TRANSLATED", os.path.join(folder, "texts.json")):
            self.assertEqual(osiris.texts(), {})
            for bad in ("", "[]", "{", '{"ja": 3, "xx": {"Osiris": "a"}}', '{"ja": {"Haven": "a", "Osiris": 3, "Burn": ""}}'):
                Path(osiris.TRANSLATED).write_text(bad, encoding="utf-8")
                self.assertEqual(osiris.texts(), {}, bad)
            Path(osiris.TRANSLATED).write_bytes(source.read_bytes())
            self.assertEqual({number: len(known) for number, known in osiris.texts().items()}, {1: 69, 2: 69, 4: 69, 9: 69})
            self.assertEqual(osiris.texts()[9]["Phoenix Strike"], "Asalto del fénix")

    def test_card(self):
        """His card: an enemy loses 3, the others in its row get 1"""
        plain = {"cost": 1, "initHP": 5, "quality": 1, "type": 1}
        data = {"1": plain, str(osiris.CARD): {**plain, **osiris.ROWS["DestinyCardData"][0][2], "effectTypeList": [1, 1, 1], "effectRoundsList": [-1] * 3,
                                               "effectLimitList": [{}] * 3, "effectConditionList": [{}] * 3, "effectEnableConditionList": [{}] * 3}}
        table = cards.Table(data, ["me", "you"], {"me": [osiris.CARD] * cards.DECK, "you": [1] * cards.DECK})
        table.start("me")
        table.energy["me"] = 9
        friend, foe, other = table.new(1, "me"), table.new(1, "you"), table.new(1, "me")
        other.x = cards.BACK
        table.rows["me"][cards.FRONT].append(friend)
        table.rows["me"][cards.BACK].append(other)
        table.rows["you"][cards.FRONT].append(foe)
        card = table.hands["me"][0]
        self.assertFalse(isinstance(table.play("me", card.uid, cards.FRONT, 1, {"cardUID": foe.uid, "x": foe.x, "camp": "enemy"}), int))
        self.assertEqual((card.hp, friend.hp, foe.hp, other.hp), (6, 6, 2, 5))

    def test_card_only_with_the_mod(self):
        data = {str(n): {"quality": 1, "initCard": n <= 20} for n in range(1, 21)}
        player = duels.Duels(SimpleNamespace(avatar={}))
        duels.starting.cache_clear()
        self.addCleanup(duels.starting.cache_clear)
        with mock.patch.object(duels, "table", lambda name: {"Data": data}.get(name, {})):
            group = [osiris.CARD, *range(1, cards.DECK)]
            player.saved["decks"]["1"].update(cardGroup=group, deckCover=osiris.CARD)
            self.assertEqual((osiris.CARD in player.owned(), player.props()["DestinyCard_deckGroup"][1]["cardGroup"]), (True, group))
            with mock.patch.dict(os.environ, DRGATE_OSIRIS="0"):
                deck = player.props()["DestinyCard_deckGroup"][1]
                self.assertFalse(osiris.CARD in player.owned() or osiris.CARD in deck["cardGroup"] or deck["deckCover"])
                self.assertEqual(len(deck["cardGroup"]), cards.DECK)
            self.assertEqual(player.saved["decks"]["1"]["cardGroup"], group)  # it is there again with the mod

    def test_helmet(self):
        """What the loader hears: in the world it is a matter of the space, on the character screen one of the button"""
        avatar = {"roles": {}}
        player = SimpleNamespace(over=False, avatar=avatar, last_seen=0, spaceno=2, characters=SimpleNamespace(role=osiris.ROLE))
        here = SimpleNamespace(sessions={1: player})
        self.addCleanup(osiris.peaceful.cache_clear)
        osiris.peaceful.cache_clear()

        def ask(was):
            with mock.patch.object(gate.GateUdp, "here", here), mock.patch.object(gate.time, "monotonic", lambda: 0.0), \
                    mock.patch.object(gate, "game_table", lambda name: {"1": {"NonCombatArea": True}, "2": {}}):
                return asyncio.run(asyncio.wait_for(osiris.who_plays(was, -1), 5))
        self.assertEqual(ask(""), "h113")
        avatar["roles"][osiris.ROLE] = {"showHelmet": False}
        self.assertEqual(ask("h113"), "h113-menu")
        player.spaceno = 1
        self.assertEqual(ask("h113-menu"), "h113-bare-menu")
        avatar["roles"] = {osiris.LIKE: {"showHelmet": False}}
        self.assertEqual(ask(""), "h113-bare")
        here.sessions.clear()
        self.assertEqual(ask("h113"), "")

    def test_pictures_agree(self):
        """The tool that writes them, the loader that reads them and the names that the server gives"""
        root = Path(__file__).resolve().parent.parent
        source = (root / "loader" / "src" / "portrait.c").read_text(encoding="utf-8")
        game = re.findall(r'\{ 0x[0-9a-f]{16}, (\d+), (\d+), "(\w+)" \}', source)
        self.assertEqual([(int(w), int(h)) for w, h, _ in game], [size for _, size in osiris_mod.PICTURES])
        self.assertEqual({name for *_, name in game}, {*osiris.PICTURES.values(), osiris.SMALL, osiris.CARD_PICTURE, osiris.MOVING, *osiris.DRAW_PICTURES.values()})
        width, height = osiris_mod.PICTURES[-1][1]  # the frames of the moving portrait are all inside
        self.assertTrue(osiris.IN_A_LINE * osiris.CELL <= width and -(-osiris.FRAMES // osiris.IN_A_LINE) * osiris.CELL <= height)
        size = 4 + sum(w * h for _, (w, h) in osiris_mod.PICTURES)
        launcher = (root / "launcher" / "src" / "mods.rs").read_text(encoding="utf-8")
        sum_of = re.search(r"const PORTRAIT_SIZE: u64 =\s*([\d\s*+]+);", launcher)[1]
        self.assertEqual(sum(math.prod(map(int, part.split("*"))) for part in sum_of.split("+")), size)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
