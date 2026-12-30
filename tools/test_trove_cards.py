"""Run with python -I tools/test_trove_cards.py. Synthetic cards only."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
with patch.dict(sys.modules, {name: Mock() for name in "bounties combat gate handbook prologue season".split()}):
    import research


class Deck(unittest.TestCase):
    def setUp(self):
        self.session = Mock()
        self.session.trove.data, self.session.trove.lesson = 1, None
        self.session.abilities.known = {"SkillLite_skillData": {14: {}}}
        self.write = self.session.abilities.set
        self.deck = research.Research(self.session)
        self.deck.state = Mock(return_value={
            "deck": 0, "level": 5, "cards": [1, 2, 3],
            "decks": [{"cards": [1, 2, 0, 0]}, {"cards": [2, 3, 0, 0]}]})
        rows = {"1": {"addSkills": [11, 14, 15, 16]}, "2": {"addSkills": [12]}, "3": {"addSkills": [13]}}
        info = {str(i): {"SkillID": i} for i in range(11, 16)}
        info["15"]["FireType"] = 0
        self.tables = {"TroveCardData": rows, "SkillLite/SkillInfo": info}
        research.combat.table.side_effect = self.tables.get
        research.prologue.skills.side_effect = lambda ids: {
            "SkillLite_skillData": {i: {"skillID": i} for i in [*ids, 999]}, "Slot_slotData": {0: {}}}

    def test_change_and_leave(self):
        self.deck.sync_cards()
        self.deck.sync_cards()
        self.deck.choose(1)
        self.deck.sync_cards(leaving=True)
        self.assertEqual(self.write.call_args_list, [
            call("SkillLite_skillData", 11, value={"skillID": 11}),
            call("SkillLite_skillData", 12, value={"skillID": 12}),
            call("SkillLite_skillData", 11, value=None),
            call("SkillLite_skillData", 13, value={"skillID": 13}),
            call("SkillLite_skillData", 12, value=None),
            call("SkillLite_skillData", 13, value=None)])

    def test_edit(self):
        self.deck.sync_cards()
        self.write.reset_mock()
        self.deck.put(1, 0, 0)
        self.deck.put(0, 0, 0)
        self.write.assert_called_once_with("SkillLite_skillData", 11, value=None)

    def test_tutorial_and_missing_tables(self):
        self.session.trove.lesson = True
        self.deck.sync_cards()
        self.session.trove.lesson = None
        self.tables["TroveCardData"].clear()
        self.deck.sync_cards()
        self.write.assert_not_called()

    def test_weapon_takes_ownership(self):
        self.deck.sync_cards()
        self.session.abilities.known["SkillLite_skillData"][11] = {}
        self.write.reset_mock()
        self.deck.sync_cards(leaving=True)
        self.write.assert_called_once_with("SkillLite_skillData", 12, value=None)


class Effects(unittest.TestCase):
    """What Adapter, Boogieman and Academic Pirate do. The clock is ours."""
    def setUp(self):
        self.now = 1000.0
        clock = patch.object(research.time, "monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.session = session = Mock()
        session.trove.data, session.trove.lesson, session.trove.hunt.until = 1, None, None
        session.trove.detector.spots.return_value = [(0, 0, 0)]
        session.trove.near.return_value = False
        slots = {1: self.slot(11, 2.0), 2: self.slot(12, 0.0), 10: self.slot(13, 1.0), 0: self.slot(14, 5.0)}
        self.abilities = abilities = session.abilities
        abilities.known, abilities.charged = {"Slot_slotData": slots}, {}
        abilities.place.side_effect = {11: "activeSkill_1", 12: "activeSkill_2", 13: "superAbility"}.get
        abilities.energy.side_effect = self.energy
        abilities.charge.side_effect = lambda conf, energy: abilities.charged.update({conf["FireType"]: (energy, self.now)})
        self.deck = research.Research(session)
        self.deck.counted = Mock()
        self.play(research.ADAPTER, research.BOOGIEMAN, research.PIRATE)

    @staticmethod
    def slot(skill, rate): return {"skillID": skill, "maxEnergy": 100.0, "rateData": {"base": {"rate": rate, "endTime": -1.0}}}

    def play(self, *cards):
        self.deck.state = Mock(return_value={"deck": 0, "decks": [{"cards": list(cards)}]})

    def energy(self, kind):
        slot = self.abilities.known["Slot_slotData"][kind]
        if kind not in self.abilities.charged:
            return slot["maxEnergy"]
        energy, since = self.abilities.charged[kind]
        return min(slot["maxEnergy"], energy + slot["rateData"]["base"]["rate"] * (self.now - since))

    def rates(self): return {kind: slot["rateData"]["base"]["rate"] for kind, slot in self.abilities.known["Slot_slotData"].items()}

    def walk(self, inside):
        self.session.trove.near.return_value = inside
        self.deck.tick_cards()

    def pace(self): return self.deck.hands().get("incBaseSpeed@add@Card@entity", 0.0)

    def test_adapter(self):
        before = self.rates()
        self.abilities.charged[1] = 0.0, self.now
        self.now += 10  # 20 of 100 by now
        self.walk(True)
        self.assertEqual(self.rates(), {**before, 1: 2.4})  # not the Super, the weapon, nor what does not come back by itself
        self.assertEqual(self.energy(1), 20.0)
        self.now += 10
        self.assertAlmostEqual(self.energy(1), 44.0)
        self.abilities.set.reset_mock()
        self.walk(True)
        self.abilities.set.assert_not_called()
        self.walk(False)
        self.assertEqual(self.rates(), before)
        self.assertAlmostEqual(self.energy(1), 44.0)

    def test_adapter_and_another_weapon(self):
        """The skills are made anew: as fast as those that the client has, or it would get them again, full."""
        self.walk(True)
        made = {"Slot_slotData": {1: self.slot(11, 2.0), 10: self.slot(13, 1.0)}}
        self.deck.quicken(made)
        self.assertEqual(made["Slot_slotData"][1], self.abilities.known["Slot_slotData"][1])
        self.assertEqual(made["Slot_slotData"][10], self.slot(13, 1.0))
        self.abilities.known = made
        self.walk(False)
        self.assertEqual(self.rates(), {1: 2.0, 10: 1.0})
        self.assertEqual(self.deck.quicken({"Slot_slotData": {1: self.slot(11, 2.0)}}), {"Slot_slotData": {1: self.slot(11, 2.0)}})

    def test_adapter_ends(self):
        before = self.rates()
        self.walk(True)
        self.deck.tick_cards(over=True)  # the match is over, and he still stands there
        self.assertEqual(self.rates(), before)
        self.play(research.PIRATE)
        self.walk(True)
        self.assertEqual(self.rates(), before)

    def test_boogieman(self):
        self.deck.stored(1, False)
        self.assertEqual(self.pace(), 0.15)
        self.now += 19
        self.deck.stored(1, False)  # not again yet, and it does not last longer
        self.now += 2
        self.assertEqual(self.pace(), 0.0)
        self.now += 10
        self.deck.stored(1, False)
        self.assertEqual(self.pace(), 0.15)
        self.deck.tick_cards(over=True)
        self.assertEqual(self.pace(), 0.0)
        self.now += 60
        self.play(research.PIRATE)
        self.deck.stored(1, False)
        self.assertEqual(self.pace(), 0.0)

    def test_pirate(self):
        self.assertEqual(self.pace(), 0.0)
        self.session.trove.hunt.until = self.now + 60
        self.assertEqual(self.pace(), 0.05)
        self.deck.stored(1, False)
        self.assertEqual(self.pace(), 0.2)
        self.session.trove.data = None
        self.assertEqual(self.deck.hands(), {})

if __name__ == "__main__":
    unittest.main()
