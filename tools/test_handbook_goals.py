"""Grouped Handbook goals. Run python -I tools/test_handbook_goals.py with prepared tables."""
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import handbook
import exploration
import commissions


class Goals(unittest.TestCase):
    def setUp(self):
        self.s = s = simfight.session()
        self.book = s.handbook
        s.log, s.set_attr, s.list_append = Mock(), Mock(), Mock()
        s.conditions.check, s.season.check = Mock(), Mock()
        s.avatar.update(finished={}, lessons=[], handbook=dict(level=12, ready=[], claimed=[], score=0))
        if not handbook.chapters():
            self.skipTest("Prepare Handbook tables")
        self.book.props()
        self.book.told = {120087: 0, 120084: 0}

    def test_greetings(self):
        self.book.state()["level"] = 17
        self.assertTrue(handbook.possible(120158))
        self.book.told = {120158: 0}
        for _ in range(9):
            self.s.triumphs.happened("SayHiDone")
        self.book.check()
        self.assertEqual(self.book.told, {120158: 9})
        self.s.triumphs.happened("SayHiDone")
        self.book.check()
        self.assertEqual(self.book.state()["ready"], [120158])

    def test_pack_chat(self):
        self.book.told = {120137: 0}
        self.s.avatar["packMessages"] = 9
        self.book.check()
        self.assertEqual(self.book.told, {120137: 9})
        self.s.avatar["packMessages"] += 1
        self.book.check()
        self.assertEqual(self.book.state()["ready"], [120137])

    def test_pack(self):
        s, book = self.s, self.book
        book.told = {120135: 0, 120136: 0}
        s.avatar["hunt"] = {"ways": 1}
        book.check()
        self.assertFalse(book.state()["ready"])
        s.avatar["clan"] = {"id": "pack"}
        book.check()
        self.assertEqual(book.state()["ready"], [120135])
        s.avatar["hunt"]["finished"] = True
        book.check()
        book.check()
        self.assertEqual(book.state()["ready"], [120135, 120136])

    def test_distinct_clears(self):
        s, book = self.s, self.book
        book.check()
        self.assertEqual(book.state()["ready"], [])
        s.avatar["finished"] = {"1210101": 3, "1210201": 1}
        s.avatar["lessons"] = [998030, 998030, 998031, 998032]
        book.check()
        self.assertEqual(book.told, {120087: 2, 120084: 3})
        s.avatar["finished"]["1210301"] = 1
        s.avatar["lessons"].append(998033)
        book.check()
        book.check()
        self.assertEqual(book.state()["ready"], [120087, 120084])
        self.assertEqual(s.list_append.call_count, 2)

    def test_area_progress(self):
        s, book = self.s, self.book
        book.state()["level"] = 15
        book.told = {120144: 0, 120179: 0}
        s.avatar.update(sights=[], areaChests=[], questsDone={})
        for area, target in [(100203, 120144), (100301, 120179)]:
            finds = [n for n, row in exploration.chests().items() if row["bubbleID"] == area]
            if not finds:
                self.skipTest("Prepare area chests")
            s.avatar["areaChests"].extend([finds[0]] * 10)
            book.check()
            self.assertEqual(book.told[target], 10)
            s.avatar["areaChests"].extend(finds)
            s.avatar["sights"].extend(n for n, row in exploration.sights().items() if row["bubbleID"] == area)
            exploration.progress(s, area)
            self.assertIn(target, book.state()["ready"])

    def test_paid_commissions_by_destination(self):
        s, book = self.s, self.book
        s.rewards.give = Mock()
        rows = commissions.table("DailyTaskLibData")
        if not rows:
            self.skipTest("Prepare commissions")
        for area, expected in [(1002, 0), (1003, 1)]:
            quest = next(int(q) for q, row in rows.items() if row["destID"] == area)
            s.commissions.state()["quests"] = [quest]
            self.assertTrue(s.commissions.pay(quest))
            s.commissions.state()["day"] = -1
            self.assertEqual(s.commissions.state()["done"], 0)
            self.assertEqual(book.count(120178), expected)

    def test_heroic_strike(self):
        book = self.book
        book.state()["level"] = 13
        book.told = {120094: 0}
        won = self.s.avatar["finished"]
        won.update({"1300201": 1, "3000202": 1, "1400301": 1})
        book.check()
        self.assertEqual(book.state()["ready"], [])
        won["1300202"] = 1
        book.check()
        self.assertEqual(book.state()["ready"], [120094])
        self.assertEqual(handbook.wanted(120094)["condition"]["gamePlayDifficulty"], 3)

    def test_heroic_prey_and_legacy(self):
        book = self.book
        book.state()["level"] = 13
        book.told = {120149: 0, 120150: 0}
        won = self.s.avatar["finished"]
        won.update({"3000101": 2, "1400101": 2, "1300202": 2})
        book.check()
        self.assertEqual(book.told, {120149: 0, 120150: 0})
        won.update({"3000102": 1, "1400301": 1})
        book.check()
        self.assertEqual(book.told, {120149: 1, 120150: 1})
        won.update({"3000202": 1, "1400301": 2})
        book.check()
        self.assertCountEqual(book.state()["ready"], [120149, 120150])

    def test_sparrow_participation(self):
        self.book.state()["level"] = 18
        self.book.told = {120161: 0}
        self.s.avatar["finished"]["2200101"] = 1
        self.book.check()
        self.assertEqual(self.book.state()["ready"], [120161])

    def test_journey(self):
        s, book = self.s, self.book
        with patch.object(handbook, "journeys", return_value=[frozenset(("20411", "20412", "20413")), frozenset(("20801", "20802"))]):
            s.avatar["questsDone"] = {"20413": 1, "20411": 1, "20801": 1}
            book.told = {120147: 0}
            book.check()
            self.assertEqual(book.state()["ready"], [])
            s.quests.active()["20412"] = {}
            s.quests.look, s.quests.track = Mock(), Mock()
            s.quests.complete(20412)
            self.assertEqual(book.state()["ready"], [120147])
            self.assertEqual(book.count(120147), 1)

    def test_prepared_journeys(self):
        stories = handbook.journeys()
        if not stories:
            self.skipTest("Prepare character Journeys")
        self.s.avatar["questsDone"] = {}
        self.assertEqual(handbook.journeys_done(self.s, {}), 0)
        for story in stories:
            self.assertTrue(story)
            self.s.avatar["questsDone"] = {task: 1 for task in story}
            self.assertEqual(self.book.count(120147), 1)
            self.s.avatar["questsDone"].pop(next(iter(story)))
            self.assertEqual(self.book.count(120147), 0)
        self.s.avatar["questsDone"] = {task: 1 for story in stories for task in story}
        self.assertEqual(handbook.journeys_done(self.s, {}), len(stories))

    def test_nucleus(self):
        import anomaly
        s, book = self.s, self.book
        book.state()["level"] = 18
        book.told = {120160: 0}
        s.research.nucleus = Mock()
        s.trove.data = b"game"
        s.strikes.gameplay = 7000102
        s.trove.pick(anomaly.NUCLEUS)
        book.check()
        self.assertEqual(book.state()["ready"], [])
        s.trove.hunt.carry(False)
        s.strikes.gameplay = 7000103
        s.trove.pick(anomaly.NUCLEUS)
        s.trove.pick(anomaly.NUCLEUS)
        self.assertEqual(book.state()["ready"], [120160])
        self.assertEqual(s.trove.hunt.count, 0)
        s.trove.hunt.carry(False)
        self.assertEqual(book.count(120160), 1)
        self.assertFalse(handbook.nucleus({"buffID": 999}))
        s.avatar.pop("nucleusPicked")
        s.strikes.gameplay = 7000101
        s.trove.pick(anomaly.NUCLEUS)
        self.assertEqual(book.count(120160), 1)
        self.assertEqual(book.state()["ready"], [120160])

    def test_range_arrival(self):
        import training
        s, book = self.s, self.book
        book.told = {120138: 0}
        s.create_in_space = Mock(return_value=b"range")
        s.training.arrive()
        self.assertEqual(book.count(120138), 0)
        s.spaceno = training.SPACE
        with patch.object(training.strikes, "level", side_effect=OSError):
            s.training.arrive()
        self.assertEqual(book.count(120138), 0)
        with patch.object(training.strikes, "level", return_value=Mock(things={})):
            s.training.arrive()
            s.training.arrive()
        self.assertEqual(book.state()["ready"], [120138])
        s.training.leave()
        self.assertEqual(book.count(120138), 1)

    def test_existing_rewards(self):
        self.book.state().update(ready=[120087], claimed=[120084])
        props = self.book.props()
        self.assertEqual(props["HandBook_targetRewardData"], [120087])
        self.assertFalse({120084, 120087}.intersection(self.book.told))

    def test_missing_lesson_keeps_story_fallback(self):
        self.addCleanup(handbook.possible.cache_clear)
        handbook.possible.cache_clear()
        with patch.object(handbook.bootcamp, "lessons", return_value={}):
            self.book.check()
            self.assertEqual(self.book.state()["ready"], [120084])


if __name__ == "__main__":
    unittest.main()
