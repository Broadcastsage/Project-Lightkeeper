"""Synthetic decks for the two draw replies. Run python -I tools/test_draw_results.py."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
import gate
import draws


class Results(unittest.TestCase):
    def setUp(self):
        self.s = Mock(avatar={}, avatar_id=b"player")
        self.game = draws.Draws(self.s)
        self.game.pay = Mock(return_value=True)
        self.game.item = Mock(return_value=42)
        self.game.role = Mock(return_value=False)
        self.game.mythic = Mock(return_value=None)
        self.game.counts = Mock(return_value={})
        self.enterContext(patch.object(draws, "pools", return_value={1: {"type": 1}}))
        self.enterContext(patch.object(draws, "choices", return_value=[]))
        self.enterContext(patch.object(draws, "cards", return_value={i: {"itemNum": 1} for i in range(1, 21)}))
        self.enterContext(patch.object(draws.random, "randrange", return_value=0))
        self.enterContext(patch.object(draws.rewards, "entry", return_value={}))
        self.enterContext(patch.object(draws.rewards, "items", return_value={}))

    def test_repeat_across_decks(self):
        deck = {"cards": [1, 2], "drawn": [9] * 8, "next": [1, 3, 4, 4, 5, 5, 6, 6]}
        self.game.deck = Mock(return_value=deck)
        self.game.deal = Mock(side_effect=range(11, 21))
        self.game.draw(1, True)
        method, pool, result = self.s.entity_call.call_args.args
        self.assertEqual((method, pool), ("Gacha.MultiGachaResult", 1))
        self.assertEqual(result[1], [1, 2, 1, 3, 4, 4, 5, 5, 6, 6])
        self.assertEqual(result[6], {1: 13, 2: 12, 3: 14, 4: 16, 5: 18, 6: 20})
        self.assertEqual(deck["cards"], [11, 12])
        self.assertEqual(deck["next"], list(range(13, 21)))

    def test_single_keeps_map(self):
        self.game.deck = Mock(return_value={"cards": [4] * 10, "drawn": [], "next": []})
        self.game.deal = Mock(return_value=7)
        self.game.draw(1, False)
        method, pool, result = self.s.entity_call.call_args.args
        self.assertEqual((method, pool), ("Gacha.SingleGachaResult", 1))
        self.assertEqual(result[1], 4)
        self.assertEqual(result[6], {4: 7})


if __name__ == "__main__":
    unittest.main()
