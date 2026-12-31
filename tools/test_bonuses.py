"""The bonus of the Download center and the ranks of the Black Market (server/bonuses.py). python -I tools/test_bonuses.py. Needs your own
runtime/tables, see simfight.py."""
import json
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import bonuses  # noqa: E402
import characters  # noqa: E402

GLIMMER, COINS, LUMIA = "2000001", "2500025", "2200001"


class Bonuses(unittest.TestCase):
    def setUp(self):
        self.s = s = simfight.session()
        s.set_attr, s.set_props, s.entity_call = Mock(), Mock(), Mock()
        s.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
        s.avatar["items"] = {}

    def items(self, item):
        return self.s.avatar["items"].get(item, 0)

    def again(self):
        """The player comes back with what was saved."""
        self.s.avatar = json.loads(json.dumps(self.s.avatar))
        return self.s.bonuses.props()

    def test_download_once(self):
        s = self.s
        self.assertIs(s.bonuses.props()[bonuses.TAKEN], False)
        s.cs_Space__TakeDownloadReward(None)
        s.set_props.assert_any_call(s.avatar_id, {bonuses.TAKEN: True})
        self.assertEqual(self.items(LUMIA), 30)
        self.assertIs(self.again()[bonuses.TAKEN], True)
        s.cs_Space__TakeDownloadReward(None)
        self.assertEqual(self.items(LUMIA), 30)

    def test_a_new_character_has_rank_1(self):
        s = self.s
        self.assertNotIn(bonuses.AFFECTION, s.bonuses.props())
        s.cs_BlackMarketer__ReceiveAffectionLevelRewardList(None, [1, 2, 3])
        s.set_props.assert_any_call(s.avatar_id, {bonuses.AFFECTION: {"level": 1, "exp": 0, "levelReward": [1]}})
        had = self.items(COINS)
        self.assertGreater(had, 0)
        self.assertEqual(self.again()[bonuses.AFFECTION]["levelReward"], [1])
        s.cs_BlackMarketer__ReceiveAffectionLevelRewardList(None, [1, 2, 3])
        self.assertEqual(self.items(COINS), had)

    def test_an_imported_character(self):
        s = self.s
        s.avatar["kept"] = {bonuses.AFFECTION: characters.pack({"level": 12, "exp": 340, "levelReward": [1, 2, 3], "more": 5})}
        s.cs_BlackMarketer__ReceiveAffectionLevelRewardList(None, [1, 3])
        self.assertEqual(self.items(COINS), 0)
        s.cs_BlackMarketer__ReceiveAffectionLevelRewardList(None, [3, 4, 12, 13])
        self.assertEqual(self.items(GLIMMER), 15000)
        self.assertEqual(self.again()[bonuses.AFFECTION], {"level": 12, "exp": 340, "levelReward": [1, 2, 3, 4, 12], "more": 5})

    def test_nonsense(self):
        s = self.s
        for levels in (None, 1, "1", [], ["1"], [0, -1, 99], [[1]]):
            s.cs_BlackMarketer__ReceiveAffectionLevelRewardList(None, levels)
        s.cs_BlackMarketer__ReceiveAffectionLevelRewardList(None)
        self.assertFalse(s.avatar["items"])
        s.set_props.assert_not_called()


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
