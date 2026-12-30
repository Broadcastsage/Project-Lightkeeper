"""Vendor purchases and Wu Ming's cards (server/shops.py). python -I tools/test_shops.py. Needs your own runtime/tables, see simfight.py."""
import collections
import json
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import gate  # noqa: E402
import rewards  # noqa: E402
import shops  # noqa: E402

CARDS = 109
GOODS = sorted(int(key) for key, item in gate.game_table("VendorItem").items() if item["shop"] == CARDS)
SCHEDULE = gate.game_table("VendorType")[str(CARDS)]["scheduleID"]


def quality(goods):
    return rewards.entry("ItemData", rewards.entry("VendorItem", goods)["itemId"])["quality"]


class WeeklyGift(unittest.TestCase):
    def setUp(self):
        self.s = s = simfight.session()
        s.set_attr, s.entity_call = Mock(), Mock()
        s.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
        self.week = self.enterContext(patch.object(shops, "period", return_value=42))

    @unittest.skipUnless(rewards.entry("ShopProductData", 3000), "Prepare the shop products first")
    def test_gift_and_reset(self):
        s = self.s
        s.cs_ShopCenter__OnBuy(None, 3000, 1)
        s.set_attr.assert_any_call(s.avatar_id, ["ShopCenter_weekRecord", 3000], 1)
        self.assertEqual(s.avatar["items"]["2200001"], 10)
        calls = [c.args for c in s.entity_call.call_args_list if c.args[0] in ("ShopCenter.BuyResult", "Item.OnReceiveItems")]
        self.assertEqual(calls[0], ("ShopCenter.BuyResult", 3000, 1, True, 0))
        self.assertIn("ShopCenter", calls[1][1])
        s.avatar = json.loads(json.dumps(s.avatar))
        self.assertEqual(s.shops.props()["ShopCenter_weekRecord"], {3000: 1})
        s.cs_ShopCenter__OnBuy(None, 3000, 1)
        self.assertEqual(s.entity_call.call_args.args[3:], (False, shops.battlepass.BUY_LIMIT))
        self.assertEqual(s.avatar["items"]["2200001"], 10)
        self.week.return_value += 1
        self.assertNotIn("ShopCenter_weekRecord", s.shops.props())
        s.cs_ShopCenter__OnBuy(None, 3000, 1)
        self.assertEqual(s.avatar["items"]["2200001"], 20)

    @unittest.skipUnless(rewards.entry("ShopProductData", 3000), "Prepare the shop products first")
    def test_partial_capacity(self):
        s = self.s
        held = rewards.items()[2200001][2] - 9
        s.avatar.setdefault("items", {})["2200001"] = held
        s.cs_ShopCenter__OnBuy(None, 3000, 1)
        self.assertEqual(s.avatar["items"]["2200001"], held)
        self.assertNotIn("weeklyGift", s.avatar)

    def test_wrong_offer(self):
        s = self.s
        s.rewards.give = Mock()
        for product, times in [(3001, 1), (3000, 2), (3000, True), (3000, -1), ("3000", 1)]:
            s.cs_ShopCenter__OnBuy(None, product, times)
        with patch.object(rewards, "entry", return_value={}):
            s.cs_ShopCenter__OnBuy(None, 3000, 1)
        s.rewards.give.assert_not_called()
        self.assertNotIn("weeklyGift", s.avatar)


class Exchanges(unittest.TestCase):
    def test_purchase_records(self):
        """The four kinds of counter seen in the currency exchange and Pandora recordings."""
        session = simfight.session()
        session.entity_call, session.set_attr = Mock(), Mock()
        session.rewards.pay, session.rewards.give = Mock(return_value=True), Mock()
        session.quests.event = Mock()
        for shop, goods, times, period in [(303, 11401, 5, "monthRecord"), (601, 60203, 3, "monthRecord"),
                                          (110, 11011, 1, "weekRecord"), (801, 10059, 1, "seasonRecord"),
                                          (103, 10301, 1, "lifeRecord")]:
            with self.subTest(goods=goods):
                row = rewards.entry("VendorItem", goods)
                session.shops.buy(shop, goods, times)
                session.rewards.pay.assert_called_with(row["currency"], row["currencyNum"] * times)
                session.entity_call.assert_called_with("ShopVendor.BuyResult", shop, goods, times, True, 0, eid=session.avatar_id)
                name = "ShopVendor_" + period
                session.set_attr.assert_called_with(session.avatar_id, [name, goods], times)
                self.assertEqual(shops.Shops(session).props()[name][goods], times)
                source = gate.game_table("VendorType")[str(shop)].get("showType", "BuyInShop")
                session.rewards.give.assert_called_with(**{source: {(row["itemId"], row.get("weaponLevel")): row["count"] * times}})

        session.shops.buy(303, 11401, 1)
        session.entity_call.assert_called_with("ShopVendor.BuyResult", 303, 11401, 1, False, 0, eid=session.avatar_id)
        self.assertEqual(session.rewards.pay.call_count, 5)
        self.assertEqual(session.rewards.give.call_count, 5)


class Cards(unittest.TestCase):
    def test_six_and_one_of_the_best(self):
        seen = collections.Counter()
        for week in range(400):
            found = shops.chosen(GOODS, SCHEDULE, week)
            self.assertEqual((len(found), len(set(found))), (6, 6))
            self.assertLessEqual(sum(quality(one) == 6 for one in found), 1)
            seen.update(found)
        self.assertEqual(set(seen), set(GOODS))  # each card comes at some time

    def test_the_same_all_week(self):
        self.assertEqual(shops.chosen(GOODS, SCHEDULE, 7), shops.chosen(GOODS[::-1], SCHEDULE, 7))
        self.assertNotEqual(shops.chosen(GOODS, SCHEDULE, 7), shops.chosen(GOODS, SCHEDULE, 8))

    def test_a_week_begins_on_monday_at_four(self):
        monday = 1767585600  # 2026-01-05 04:00 UTC
        with patch.object(rewards.time, "time", lambda: monday - 1):
            before = shops.period(shops.WEEK)
        with patch.object(rewards.time, "time", lambda: monday):
            self.assertEqual(shops.period(shops.WEEK), before + 1)

    def test_not_before_it_was_released(self):
        late = [one for one in GOODS if "openTime" in rewards.entry("VendorItem", one)]
        self.assertTrue(late)
        with patch.object(shops.time, "time", lambda: 1756700000, create=True):  # 2025-09-01
            self.assertFalse(any(map(shops.released, late)))
        self.assertTrue(all(map(shops.released, GOODS)))

    def test_he_sells_only_those(self):
        session = simfight.session()
        session.entity_call = Mock()
        session.rewards.pay, session.rewards.give = Mock(return_value=True), Mock()
        session.shops.open()
        offer = session.shops.changing[CARDS]
        for goods, fine in ((next(one for one in GOODS if one not in offer), False), (offer[0], True), (offer[0], False)):
            session.shops.buy(CARDS, goods, 1)
            self.assertEqual(session.entity_call.call_args.args[-2], fine, goods)

    def test_other_shops_are_as_they_were(self):
        session = simfight.session()
        session.shops.open()
        self.assertEqual(list(session.shops.changing), [CARDS])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
