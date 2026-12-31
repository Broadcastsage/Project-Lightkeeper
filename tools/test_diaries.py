"""Role diary progression. Run python -I tools/test_diaries.py after Prepare."""
import json
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import diaries
import handbook
import haven
import rewards
import wardrobe


@unittest.skipUnless(91020 in diaries.pages(), "Prepare RoleStoryCtrlData first")
class Diaries(unittest.TestCase):
    def setUp(self):
        self.s = s = simfight.session()
        s.log = s.set_attr = s.list_append = Mock()
        s.conditions.check, s.season.check = Mock(), Mock()
        s.avatar.update(roles={}, questsDone={}, handbook=dict(level=7, ready=[], claimed=[], score=0))
        self.book, self.diary = s.handbook, s.handbook.diaries

    def test_chapter(self):
        self.assertTrue(handbook.possible(120140))
        props = self.book.props()
        self.assertIn(91020, props["RoleStory_listenTargets"])
        self.book.told = {120140: 0}
        self.s.avatar["questsDone"].update({"20806": 1, "20421": 1, "20423": 1, "20425": 1, "20427": 1})
        self.book.check()
        self.assertIn(120140, self.book.state()["ready"])
        self.assertEqual(self.book.count(120140), 5)
        self.assertIn(10201, self.diary.records)
        self.assertNotIn(91020, self.diary.listening)
        self.assertEqual(diaries.count(self.diary.records, {"roleID": "h310"}), 4)
        self.assertEqual(diaries.count(self.diary.records, {"diaryID": 10201}), 1)
        self.s.set_attr.reset_mock()
        self.book.check()
        self.s.set_attr.assert_not_called()

    def test_import(self):
        self.s.avatar["kept"] = kept = {"RoleStory_diaryRecord": {"10206": 1},
                                       "RoleStory_diaryFinishTime": {"10206": 1234},
                                       "RoleStory_listenTargets": {"91021": 0, "999999": 3}}
        before = json.dumps(kept)
        props = self.book.props()
        self.assertEqual(props["RoleStory_diaryFinishTime"][10206], 1234)
        self.assertEqual(props["RoleStory_listenTargets"][999999], 3)
        self.assertIn(10207, props["RoleStory_diaryRecord"])
        self.assertEqual(before, json.dumps(kept))
        times = dict(self.diary.times)
        self.s.avatar = json.loads(json.dumps(self.s.avatar))
        self.assertEqual(self.book.props()["RoleStory_diaryFinishTime"], times)

    def test_proficiency(self):
        self.book.props()
        self.s.avatar["roles"]["h102"] = {"proficiencyLevel": 9}
        self.diary.check()
        self.assertIn(10203, self.diary.records)
        self.assertIn(10205, self.diary.records)
        self.assertIn(10209, self.diary.records)
        self.assertNotIn(10201, self.diary.records)

    def test_high_bounty(self):
        s = self.s
        self.book.props()
        s.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
        s.space_id = "haven"
        s.empty_map = s.list_pop = s.characters.practise = Mock()
        for number in range(4):
            key = f"1_0_{number}_101_1"
            s.bounties.state()["ready"].append(key)
            s.cs_Bounty__ReceiveTargetReward(s.avatar_id, key)
            s.cs_Bounty__ReceiveTargetReward(s.avatar_id, key)
            self.assertEqual(30306 in self.diary.records, number == 3)

    def test_cat(self):
        s = self.s
        self.book.props()
        fishes = haven.combat.table("ClanFishData")
        s.haven.used[1] = s.haven.used[2] = dict(succDresses=[1], failDresses=[2])
        bag = s.avatar["items"] = {fish: 10 for fish in fishes}
        s.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
        for day in range(1, 6):
            with patch.object(rewards, "today", return_value=day):
                before = sum(bag[fish] for fish in fishes)
                s.cs_CommitFish(1, 0)
                for fish in fishes:
                    s.cs_CommitFish(1, int(fish))
                    if s.avatar.get("catFed") == day:
                        break
                self.assertEqual(s.avatar.get("catFed"), day)
                s.cs_CommitFish(2, int(fish))
                self.assertEqual(sum(bag[key] for key in fishes), before - 1)
                self.assertEqual(31007 in self.diary.records, day == 5)

    def test_activity(self):
        self.s.avatar["kept"] = {"RoleStory_listenTargets": {"91021": 8}}
        self.book.props()
        self.s.triumphs.happened("GamePlaySucceed", gamePlayType=5, roleId="h103")
        self.assertNotIn(10210, self.diary.records)
        self.assertEqual(self.diary.listening[91021], 8)
        self.s.triumphs.happened("GamePlaySucceed", gamePlayType=20)
        self.s.avatar = json.loads(json.dumps(self.s.avatar))
        self.assertEqual(self.book.props()["RoleStory_listenTargets"][91021], 9)
        self.s.triumphs.happened("GamePlaySucceed", gamePlayType=20)
        self.assertIn(10202, self.diary.records)
        self.assertNotIn("91021", self.s.avatar["diaryProgress"])
        self.s.triumphs.happened("GamePlaySucceed", gamePlayType=5, roleId="h102")
        self.assertIn(10210, self.diary.records)

    def test_add_multiple(self):
        self.book.props()
        target, = diaries.events()["FishFishingFinish"]
        self.s.triumphs.happened("FishFishingFinish", 4)
        self.assertEqual(self.diary.listening[target[0]], 4)
        self.s.triumphs.happened("FishFishingFinish", 6)
        self.assertNotIn(target[0], self.diary.listening)

    def test_grouped_wins(self):
        self.book.props()
        self.s.triumphs.happened("GamePlaySucceed", gamePlayType=34, gamePlayDifficulty=10)
        self.assertEqual(self.diary.listening[91041], 0)
        for _ in range(4):
            self.s.triumphs.happened("GamePlaySucceed", gamePlayType=34, gamePlayDifficulty=9)
        self.s.triumphs.happened("GamePlaySucceed", gamePlayType=8)
        self.assertEqual(self.diary.listening[91041], 5)
        self.assertIn(20612, self.diary.records)

    def test_grouped_role(self):
        self.s.avatar["diaryTimes"] = {"30907": 123}
        self.book.props()
        self.assertEqual(self.diary.listening[93099], 1)
        self.s.avatar["roles"]["h309"] = {"proficiencyLevel": 6}
        self.diary.check()
        self.assertIn(30910, self.diary.records)

    def test_ghost(self):
        self.book.props()
        role, slot = "h102", wardrobe.GHOST
        other = next(item for item, row in rewards.items().items()
                     if row[0] == wardrobe.CLASSES[slot] and wardrobe.meant_for(item, role) and item != wardrobe.plain(role)[slot])
        self.s.characters.role = role
        looks = self.s.wardrobe
        looks.props({"Role_roleData": {role: {}}, "Dress_vehicleBag": {}})
        looks.wear(role, {slot: 0})
        self.assertNotIn(10204, self.diary.records)
        self.s.avatar["wardrobe"] = {str(other): 1}
        looks.wear(role, {slot: other})
        self.assertIn(10204, self.diary.records)
        self.assertNotIn(10802, self.diary.records)

    def test_skills(self):
        self.s.avatar["roles"] = {
            "h103": {"reliquaryData": {"levelData": {"21": 2}}},
            "h205": {"reliquaryData": {"levelData": {"1": 9}}},
            "h310": {"reliquaryData": {"levelData": {"22": 6}}}}
        self.book.props()
        self.assertIn(10306, self.diary.records)
        self.assertIn(20502, self.diary.records)
        self.assertNotIn(31009, self.diary.records)
        self.assertEqual(self.diary.listening[92088], 6)

    def test_teammates(self):
        self.book.props()
        self.s.characters.role = "h105"
        mates = [simfight.session(), simfight.session()]
        for mate in mates:
            mate.characters.role = "h103"
        self.s.crew.others = Mock(return_value=mates)
        self.s.season.won(3500101, 20)
        self.assertEqual(self.diary.listening[91053], 1)
        self.assertEqual(self.diary.listening[91046], 1)
        self.assertEqual(self.diary.listening[93097], 0)
        mates[0].characters.role = "h308"
        self.s.season.won(3500101, 20)
        self.assertEqual(self.diary.listening[93097], 1)
        self.assertIn(11504, self.diary.records)

    def test_played_card(self):
        self.book.props()
        duel = self.s.duels
        duel.foe, duel.against = "npc", ("hn10", 1)
        duel.row, duel.looks = {"levelLimit": 1, "npcName": "test"}, {}
        duel.finished = duel.call = self.s.strikes.state = Mock()
        duel.game = Mock()
        duel.game.score.side_effect = lambda who: int(who == duel.me)
        duel.game.history = [(duel.foe, [10117])]
        duel.result()
        self.assertNotIn(30508, self.diary.records)
        duel.game.history.append((duel.me, [10117]))
        duel.result(gives_up=True)
        self.assertNotIn(30508, self.diary.records)
        duel.result()
        self.assertIn(30508, self.diary.records)

    def test_equipped_score(self):
        self.book.props()
        self.s.weapons = {"one": {}, "two": {}}
        self.s.characters.equips["h303"] = {"kinetic": "one", "energy": "two"}
        self.s.weaponry.power = Mock(return_value=7499)
        self.diary.check()
        self.assertNotIn(30301, self.diary.records)
        self.s.weaponry.power.return_value = 7500
        self.diary.check()
        self.assertIn(30301, self.diary.records)

    def test_map(self):
        self.book.props()
        self.s.quests.away = Mock(return_value=True)
        self.s.quests.enclose = Mock()
        self.s.quests.told = True
        self.s.spaceno = 100102
        self.s.quests.arrive()
        self.assertNotIn(20611, self.diary.records)
        self.s.spaceno = 100101
        self.s.quests.arrive()
        self.assertIn(20611, self.diary.records)
        self.assertEqual(self.diary.listening[91045], 1)

    def test_weapon(self):
        self.book.props()
        gun = next(k for k, row in diaries.combat.table("WeaponData").items() if row.get("energyType") == 1)
        self.s.triumphs.killed(None, False, 1)
        self.assertEqual(self.diary.listening[92043], 0)
        self.s.triumphs.killed(None, False, gun)
        self.assertEqual(self.diary.listening[92043], 1)

    def test_super(self):
        self.book.props()
        self.s.characters.role = "h308"
        self.s.abilities.recharge = self.s.abilities.energy = Mock(return_value=100.0)
        self.s.abilities.spend(1781)
        self.assertIn(20501, self.diary.records)

    def test_chain(self):
        self.s.avatar["diaryTimes"] = {str(page): 123 for page in range(10901, 10911) if page != 10905}
        props = self.book.props()
        self.assertIn(10905, props["RoleStory_diaryRecord"])
        self.assertEqual(diaries.count(self.diary.records, {"roleID": "h109"}), 10)


if __name__ == "__main__":
    unittest.main()
