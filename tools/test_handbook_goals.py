"""Grouped Handbook goals. Run python -I tools/test_handbook_goals.py with prepared tables."""
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import handbook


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
