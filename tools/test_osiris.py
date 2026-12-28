"""How Osiris fights (server/osiris_fight.py): simulated fights, no game needed.

python -I tools/test_osiris.py [folder with the tables]"""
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
import duels  # noqa: E402
import osiris  # noqa: E402
import osiris_fight as fight  # noqa: E402
import osiris_mod  # noqa: E402
import relics  # noqa: E402
import training  # noqa: E402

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
        self.assertEqual((len(self.cost(fight.WEAKEN)), self.f.points), (7, {}))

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
        self.assertEqual((self.s.abilities.form["skillID"], self.on_buttons()), (171, (fight.BURN, fight.SEAL)))
        self.send(START, _1=501, _10=2203)
        self.hits(self.effect(501, 1178), eid)
        self.assertEqual(len(self.cost(2203)), 1)
        self.assertGreater(self.cost(2203)[0], 100)
        self.assertEqual(self.f.energy, 200)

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

    def test_ascend_takes_nothing(self):
        spent = []
        page = relics.Relics(SimpleNamespace(avatar={}, rewards=SimpleNamespace(spend=spent.append)))
        page.levels = {osiris.ROLE: {}}
        with mock.patch.object(relics.combat, "table", lambda name: {"RoleData": {osiris.ROLE: {"rarity": 0}}, "RolePrimeLevelData": {
                "1": {"fragment": 40}}}.get(name, {})):
            page.ascend(osiris.ROLE, True)
        self.assertEqual((spent, page.saved(osiris.ROLE)), ([], {}))

    def test_portrait(self):
        def pictures():
            return osiris.add("RoleData", {osiris.LIKE: {"newRoleIcon": "his", "roleIcon": "his"}})
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(osiris, "PORTRAIT", os.path.join(folder, "portrait.dat")):
            self.assertEqual(pictures()[osiris.ROLE]["newRoleIcon"], "his")
            open(osiris.PORTRAIT, "wb").close()
            self.assertEqual({name: pictures()[osiris.ROLE][name] for name in osiris.PICTURES}, osiris.PICTURES)
            self.assertEqual(pictures()[osiris.LIKE], {"newRoleIcon": "his", "roleIcon": "his"})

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

    def test_pictures_agree(self):
        """The tool that writes them, the loader that reads them and the names that the server gives"""
        root = Path(__file__).resolve().parent.parent
        source = (root / "loader" / "src" / "portrait.c").read_text(encoding="utf-8")
        game = re.findall(r'\{ 0x[0-9a-f]{16}, (\d+), (\d+), "(\w+)" \}', source)
        self.assertEqual([(int(w), int(h)) for w, h, _ in game], [size for _, size in osiris_mod.PICTURES])
        self.assertEqual({name for *_, name in game}, {*osiris.PICTURES.values(), osiris.SMALL, osiris.CARD_PICTURE})
        size = 4 + sum(w * h for _, (w, h) in osiris_mod.PICTURES)
        launcher = (root / "launcher" / "src" / "mods.rs").read_text(encoding="utf-8")
        sum_of = re.search(r"const PORTRAIT_SIZE: u64 =\s*([\d\s*+]+);", launcher)[1]
        self.assertEqual(sum(math.prod(map(int, part.split("*"))) for part in sum_of.split("+")), size)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
