"""Run with python -I tools/test_commander.py. Uses synthetic tables and no game files."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
with patch.dict(sys.modules, {name: Mock() for name in ("bounties", "combat", "gate", "rewards")}):
    import commander
    import highs


class Collection(unittest.TestCase):
    def setUp(self):
        self.session = Mock(avatar={}, avatar_id=1)
        self.session.rewards.rank = 10
        self.session.highs = highs.Highs(self.session)
        self.commander = commander.Commander(self.session)
        self.week = 1
        highs.PERIODS[2] = lambda: self.week
        self.ways = dict(default=dict(rewardID="plain"), weekly=dict(count=2, rewardID="bonus"),
                         first_replace=dict(rewardID="first"))
        self.tables = tables = {
            "DeployActionData": {"1": dict(finalGameplayID=2)},
            "ActivityRuleData": {"2": dict(gameplayType=3)},
            "ActivityTierData": {"3": dict(highRewardId=4)},
            "GameRewardControlData": {"4": dict(period=2, periodCountDict={"10": 3})},
            "GameplayRewardData": {"2": dict(Normal=self.ways)},
        }
        commander.combat.table = tables.__getitem__
        commander.rewards.ENERGY = "E"
        commander.rewards.cost.return_value = 5
        commander.rewards.roll.return_value = 7
        commander.rewards.lumia.side_effect = lambda gameplay, reward, times: {"leaves": (gameplay, times)}
        self.teams = self.commander.state()["teams"]
        self.saved = []
        self.session.rewards.give.side_effect = self.payout

    def payout(self, reward, **kwargs):
        self.assertEqual(kwargs, dict(times=1.1, E5=7, leaves=(2, 1.1)))
        self.saved.append((reward, len(self.teams), self.session.highs.left(4)))

    def collect(self):
        self.teams.append(dict(gameplay=1, end=0, share=1.1))
        self.commander.finish(len(self.teams) - 1)

    def test_season_duration(self):
        self.tables["SeasonLevelDataS4"] = {"150": dict(effect=[9]), "100": dict(effect=[8]),
                                             "200": dict(effect=[10]), "6": dict(effect=[7]), "20": {}}
        self.tables["SeasonFeatureDataS4"] = {str(i): dict(feature="DeployTimeChange", number=n, level=i - 7)
                                              for i, n in ((8, 75), (9, 50), (10, 25))}
        self.tables["SeasonFeatureDataS4"]["7"] = dict(feature="Other", number=1, level=4)
        for rank, minutes in [(0, 120), (99, 120), (100, 90), (149, 90), (150, 60), (199, 60), (200, 30), (250, 30)]:
            self.assertEqual(commander.duration(120, rank), minutes * 60)
        self.tables["SeasonFeatureDataS4"].clear()
        self.assertEqual(commander.duration(120, 250), 7200)

    def test_duration_at_departure(self):
        self.tables["SeasonLevelDataS4"] = {"5": dict(effect=[12])}
        self.tables["SeasonFeatureDataS4"] = {"12": dict(feature="DeployTimeChange", number=50, level=1)}
        self.tables["DeployActionData"]["1"].update(totalTime=10, unlockTeamLevel=1, deployKeyItem=42)
        self.session.relics.levels = list("abcdef")
        self.session.avatar["finished"] = {"1": True}
        with patch.object(self.commander, "share", return_value=1), patch.object(commander.time, "time", return_value=100):
            self.session.season.state.return_value = {"level": 4}
            self.commander.start(1, list("abc"))
            self.session.season.state.return_value = {"level": 5}
            self.commander.start(1, list("def"))
        self.assertEqual([team["finishTime"] for team in self.commander.teams()], [700, 400])

    def test_batch(self):
        self.teams.extend(dict(gameplay=1, end=end, share=1.1) for end in (0, float("inf"), 0))
        self.commander.finish(0, 0, 1, 2, -1, 9)
        self.assertEqual(self.saved, [("bonus", 2, 1), ("plain", 1, 1)])
        self.assertEqual(self.teams[0]["end"], float("inf"))

    def test_reset_and_rank(self):
        self.collect()
        self.collect()
        self.week += 1
        self.collect()
        self.session.rewards.rank = 1
        self.week += 1
        self.collect()
        self.assertEqual([r for r, _, _ in self.saved], ["bonus", "plain", "bonus", "plain"])

    def test_rotating_playlist(self):
        self.tables["ActivityRuleData"]["1"] = dict(gamePlayListRotate=[2])
        self.ways["choose2"] = dict(rewardID="selected")
        self.session.rewards.rank = 1
        self.collect()
        self.session.highs.wish(1, "choose2")
        self.assertEqual(highs.playlist(2), "1")
        self.session.highs.wish(1, "first_replace")
        self.session.highs.wish(1, "choose3")
        self.collect()
        self.assertEqual(self.saved, [("plain", 0, 0), ("selected", 0, 0)])

    def test_shared_wish(self):
        self.ways["week_choose2"] = self.ways.pop("weekly")
        self.session.avatar["wishes"] = {"2": "choose2"}
        self.assertEqual(self.session.highs.way(2), (self.ways["first_replace"], False))
        self.collect()
        self.week += 1
        self.session.avatar["finished"] = {"2": True}
        self.assertTrue(self.session.highs.way(2)[1])
        self.session.highs.take(2)
        self.collect()
        self.assertEqual(self.saved, [("bonus", 0, 1), ("plain", 0, 1)])


if __name__ == "__main__":
    unittest.main()
