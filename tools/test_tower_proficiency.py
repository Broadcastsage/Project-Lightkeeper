"""Bulwark Ops tower proficiency. Run python -I tools/test_tower_proficiency.py after Prepare."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(str(Path(__file__).resolve().parent))
import simfight  # noqa: E402
import archive  # noqa: E402
import towers  # noqa: E402


class Proficiency(unittest.TestCase):
    def setUp(self):
        self.s = s = simfight.session()
        self.a = s.archive
        s.set_map = s.set_attr = s.set_props = Mock()
        self.rows = archive.table("TowerDefProficiencyRewardData")
        if not self.rows:
            self.skipTest("Prepare the tower proficiency table")
        self.group = next(map(int, self.a.state()["stars"]))
        self.tower = archive.published()[self.group]["refIDs"][0]
        self.first = min(self.rows.values(), key=lambda r: r["proficiency"])
        self.claim = lambda tower, idx: s.cs_TowerDefenseOG__GiveTowerProficiencyReward(s.avatar_id, tower, idx)

    def test_stage(self):
        run = self.s.bulwark
        run.set_up = run.prepare = run.attack = run.mine = run.end = run.over = Mock()
        run.ready = True
        run.towers = {k: towers.Tower(k, None, self.tower, (0, 0, 0)) for k in (b"1", b"2")}
        with patch("bulwark.rounds", return_value=[1]):
            run.gameplay = 3500114
            list(run.game())
            self.assertEqual(self.a.shown()["towerProficiency"], {})
            run.gameplay = 3500101
            list(run.game())
            self.assertEqual(self.a.shown()["towerProficiency"], {self.group: archive.PROFICIENCY})

    def test_round(self):
        a, g = self.a, self.group
        a.round(3500101, 1, [g, g, -1])
        self.assertEqual(a.shown()["towerProficiency"], {g: archive.PROFICIENCY})
        self.s.avatar = json.loads(json.dumps(self.s.avatar))
        a.state()["week"] = -1
        self.assertEqual(a.props()["TowerDefenseOG_towerProficiency"], {g: archive.PROFICIENCY})

    def test_claim(self):
        a, g = self.a, self.group
        row = self.first
        self.s.rewards.give = give = Mock(return_value={row["rewardID"]: {1: {1: 5}}})
        self.claim(g, row["id"])
        give.assert_not_called()
        a.state()["proficiency"] = {str(g): row["proficiency"]}
        self.claim(-1, row["id"])
        self.claim(g, -1)
        self.claim(g, True)
        give.assert_not_called()
        self.claim(self.tower, row["id"])
        self.s.avatar = json.loads(json.dumps(self.s.avatar))
        self.claim(g, row["id"])
        give.assert_called_once_with(row["rewardID"])
        self.assertEqual(a.shown()["towerProficiencyReward"], {g: [row["id"]]})

    def test_all_rewards(self):
        a, g = self.a, self.group
        cap = max(row["proficiency"] for row in self.rows.values())
        a.state()["proficiency"] = {str(g): cap - 1}
        a.round(3500101, 1, [g])
        self.assertEqual(a.shown()["towerProficiency"], {g: cap})
        self.s.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
        self.s.rewards.give = Mock(wraps=self.s.rewards.give)
        for row in self.rows.values():
            self.claim(g, row["id"])
            self.claim(self.tower, row["id"])
        self.assertEqual(self.s.rewards.give.call_count, 6)
        self.assertEqual(a.state()["xp"], 1000)
        self.assertEqual(sorted(a.shown()["towerProficiencyReward"][g]), list(range(1, 7)))

    def test_weekly_limit(self):
        self.s.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
        state = self.a.state()
        state.update(earned=archive.MOST - 1, proficiency={str(self.group): self.first["proficiency"]})
        self.claim(self.group, self.first["id"])
        self.assertEqual(state["xp"], 0)
        self.assertEqual(self.a.shown()["towerProficiencyReward"], {})
        state["week"] = -1
        self.claim(self.group, self.first["id"])
        self.assertEqual(state["xp"], 100)

    def test_missing_payout(self):
        row = self.first
        self.a.state()["proficiency"] = {str(self.group): row["proficiency"]}
        self.s.rewards.give = Mock(return_value={})
        self.claim(self.group, row["id"])
        self.assertEqual(self.a.shown()["towerProficiencyReward"], {})


if __name__ == "__main__":
    unittest.main()
