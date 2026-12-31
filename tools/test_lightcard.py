"""Run with python -I tools/test_lightcard.py. No game files required."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
deps = "bounties bulwark combat cordon enemies gate legacy leviathan missions prey prologue rewards trove"
with patch.dict(sys.modules, {name: Mock() for name in deps.split()}):
    import strikes
    import mutated


class LightCard(unittest.TestCase):
    def setUp(self):
        self.session = Mock(avatar={"items": {"1": 1}, "lightCard": 1}, dungeon=1, **{"crew.members": lambda: [1]})
        self.session.strikes.gameplay = 2
        self.game = mutated.Mutated(self.session)
        self.enemy = Mock(prefab_id="common")
        self.tables = tables = {
            "MutatedShieldGameplayData": {"2": {"mutatedShieldParams": [{"shieldType": 1}]}},
            "MutatedShieldSkillItemData": {"1": {"targetID": 3, "skillID": 4}},
            "TargetListenData": {"3": {"targetValue": 2, "condition": {"damageType": mutated.WEAPON}}},
            "ItemData": {"1": {"name": "Test", "desc": "Two kills"}},
        }
        mutated.combat.table.side_effect = lambda name: tables.get(name, {})
        strikes.course = Mock(return_value=1)
        strikes.rules = Mock(return_value={"enableMutatedShield": True})
        strikes.skills = Mock()
        self.game.begin()
        self.path = ["Task_taskUIControlNodes", "lightcard"]

    def test_cage(self):
        self.tables["MutatedShieldGameplayData"]["2"]["mutatedShieldParams"][0]["perkID"] = mutated.CAGE
        self.tables["GameplayModifierData"] = {mutated.CAGE: {"params": {"cd": 15, "duration": 20}}}
        s, game = self.session, self.game
        s.position, s.yaw, s.landed = (0, 0, 0), 0, True
        s.monsters, s.places, s.guids = {5: 100}, {5: (30, 0, 0)}, {b"lock": 1}
        s.create_in_space.return_value = b"lock"
        other = Mock(position=(60, 0, 0), landed=True)
        s.crew.standing = lambda: [s, other]
        game.on[5] = [100, 100]
        with patch.dict(sys.modules, {"fights": Mock(CRYSTAL={}), "combat": mutated.combat}):
            game.tick(1)
            game.tick(16)
            s.create_in_space.assert_not_called()
            s.places[5] = (10, 0, 0)
            game.tick(17)
            self.assertEqual(s.create_in_space.call_args.args[2], (0, 1, 3))
            self.assertEqual([call.args[2] for call in s.set_attr.call_args_list[-3:]], [-0.85] * 3)
            other.set_attr.assert_not_called()
            self.assertFalse(game.hit(b"other"))
            self.assertTrue(game.hit(b"lock"))
            self.assertFalse(game.hit(b"lock"))
            self.assertEqual([call.args[2] for call in s.set_attr.call_args_list[-3:]], [None] * 3)
            game.tick(31)
            self.assertFalse(game.cage)
            game.tick(32)
            game.tick(51)
            self.assertTrue(game.cage)
            game.tick(52)
            self.assertFalse(game.cage)
            game.tick(67)
            game.remove(5)
            self.assertFalse(game.cage)
            self.assertEqual(s.remove_entity.call_count, 3)

    def test_second_shield(self):
        rows = self.tables["MutatedShieldGameplayData"]["2"]["mutatedShieldParams"]
        rows.append({"shieldType": 2, "shieldValue": 600})
        self.tables["MutatedShieldSkillItemData"]["1"]["value"] = 100
        self.tables["SkillLite/SkillInfo"] = {"4": {"mutatedShieldTag": 1}, "5": {"mutatedShieldTag": 2}}
        for eid in (7, 8):
            self.game.add(eid, {"shield": 100, "mutatedShieldType": 1})
        with patch.object(mutated.time, "monotonic", side_effect=[10, 10, 11, 12, 13, 13]):
            self.game.strike(7, 4)
            self.session.set_props.assert_called_with(7, {"mutatedShieldType": 2, "shield": 600, "maxshield": 600})
            self.game.strike(7, 4)
            self.assertEqual(self.game.on, {7: [600, 600], 8: [100, 100]})
            self.game.strike(7, 4)
            self.assertEqual(self.game.on[7][0], 570)
            self.game.strike(7, 5)
            self.assertEqual(self.game.on[7][0], 270)
            self.game.strike(7, 5)
            self.assertFalse(self.game.holds(7))
            self.game.remove(7)
            self.assertNotIn(7, self.game.second)
            self.assertNotIn(7, self.game.hits)
            self.game.strike(8, 4)
            self.assertTrue(self.game.holds(8))
        self.game.leave()
        self.assertFalse(self.game.second or self.game.hits)

    def test_no_explicit_second_shield(self):
        rows = self.tables["MutatedShieldGameplayData"]["2"]["mutatedShieldParams"]
        for row in (None, {}, {"shieldPool": [1]}, {"shieldType": 2, "shieldValue": -1}):
            rows[1:] = [row]
            self.assertFalse(self.game.next_shield(7))

    def test_kills(self):
        args = self.session.set_attr.call_args.args
        self.assertEqual(args[1], self.path)
        self.assertEqual(args[2]["bbValueList"], [0])
        row = args[2]["startDataJs"]["bbList"][0]
        self.assertEqual((row["style1_type"], row["value"]), (3, 2))
        self.session.set_attr.reset_mock()
        self.game.killed(self.enemy, 123)
        self.session.set_attr.assert_not_called()
        self.game.killed(self.enemy, "gun")
        self.session.set_attr.assert_any_call(self.session.avatar_id, self.path + ["bbValueList"], [1.0])
        self.game.killed(self.enemy, "gun")
        self.session.set_attr.assert_called_with(self.session.avatar_id, self.path, None)
        self.assertTrue(self.game.ready)
        strikes.skills.assert_called_once()

    def test_timeout(self):
        self.game.since = 1
        self.game.on[5] = [100, 100]
        self.session.places = {}
        self.game.tick(2 + mutated.PATIENCE)
        self.session.set_attr.assert_called_with(self.session.avatar_id, self.path, None)
        self.assertTrue(self.game.ready)

    def test_leave(self):
        self.game.leave()
        self.session.set_attr.assert_called_with(self.session.avatar_id, self.path, None)
        strikes.skills.assert_not_called()

    def test_plain_strike(self):
        game = strikes.Strikes.__new__(strikes.Strikes)
        game.session = self.session
        game.tell({"title": "Example", "text": "Example.Step"})
        args = self.session.set_attr.call_args.args
        self.assertEqual(args[1][-1], "Step")
        self.assertEqual(args[2]["startDataJs"]["bbList"][0]["style1_type"], 0)


if __name__ == "__main__":
    unittest.main()
