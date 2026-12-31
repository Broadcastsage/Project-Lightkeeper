"""The five catches in docs/fishing.md, with synthetic fish. Run python -I tools/test_fishing_pull.py."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
import gate
import fishing


class Pulls(unittest.TestCase):
    @patch.object(gate, "DB")
    @patch.object(fishing.random, "gauss", return_value=0.5)
    @patch.object(fishing, "table")
    def test_seven_pulls(self, table, gauss, db):
        session = Mock(avatar={}, avatar_id=b"player")
        rod = fishing.Fishing(session)
        rod.ponds = {b"pond": 9}
        rod.pond = b"pond"
        rod.ability = Mock(return_value=0)
        rod.use_bait, rod.wear, rod.learn = Mock(), Mock(), Mock()
        for number, pulls in enumerate([(10,), (10, 12), (10,), (10, 12), (10,)], 1):
            rod.state, rod.fish = fishing.BITES, number
            rod.saved["fish"][str(number)] = {"historyMaxSize": 1.0 if number == 4 else 2.0,
                                             "historyCount": 1, "hadOtherColor": False}
            table.return_value = {str(number): {"liftRodType": len(pulls), "rarityType": 10,
                "sizeRange": [1, 2], "standardScore": 100, "kind": fishing.FISH,
                "weekLimitCount": 0, "limitAllCount": 0, "exp": 1}}
            for result in pulls:
                rod.pull(result, {"score": 100.0})
                if result == 10 and len(pulls) == 2:
                    self.assertEqual(rod.state, fishing.REELS)
                    self.assertEqual(session.entity_call.call_count, number - 1)
            self.assertEqual(rod.state, fishing.CATCHES)
            session.entity_call.assert_called_with("Fish.RespFishingSuccess", number, {
                "size": 1.5, "first": False, "sizeFirst": number == 4, "count": 1,
                "fishId": number, "fishPondId": 9}, eid=b"player")
        self.assertEqual(session.entity_call.call_count, 5)
        self.assertEqual(rod.use_bait.call_count, 5)
        self.assertEqual(rod.wear.call_count, 5)


if __name__ == "__main__":
    unittest.main()
