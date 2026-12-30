"""The shops: what they sell, and what the player buys.

The client has the shops (VendorType) and their goods with prices and limits (VendorItem). The server says which shops
are open, what is on sale, and how often the player has bought something with a limit. How it answers a purchase is read
from recordings of the live game (docs/recordings.md)."""
import datetime
import random
import time

import battlepass
import gate
import rewards

# UConst.VendorRefreshTypeCls (VendorItem.refreshType): the property that counts what the player buys in a day, a week and so
# on. purchaseLimit is the most that is allowed, -1 as much as one likes
GIFT = 3000  # the free weekly ShopCenter product in the loot recording
DAY, WEEK, MONTH, LIFE, PASS, SEASON = range(1, 7)
RECORDS = {DAY: "dailyRecord", WEEK: "weekRecord", MONTH: "monthRecord", LIFE: "lifeRecord", PASS: "battlePassRecord", SEASON: "seasonRecord"}


def period(refresh):
    """The number of this day, week, month or season. A day begins at 4:00 (rewards.today), and a week on Monday."""
    day = rewards.today()
    if refresh == DAY:
        return day
    if refresh == WEEK:
        return (day + 3) // 7  # day 0, the first of January 1970, was a Thursday
    if refresh == MONTH:
        date = datetime.date(1970, 1, 1) + datetime.timedelta(day)
        return date.year * 12 + date.month
    return gate.SEASON if refresh in (PASS, SEASON) else 0


def released(goods):
    """Whether something has come into the game by now: openTime names its day in ScheduleData, "[ST]2025-12-08 04:00:00" (server time)."""
    start = rewards.entry("ScheduleData", rewards.entry("VendorItem", goods).get("openTime")).get("startTime")
    return not start or datetime.datetime.fromisoformat(start[4:] + "+00:00").timestamp() <= time.time()


def chosen(goods, schedule, week):
    """What a shop with changing goods, that of Wu Ming's cards, sells in a week. ScheduleData says how many (refreshNum: 6) and how many of
    a quality at most (cardLimit: one of quality 6), and that they change on Monday at 4:00. Which ones was random (en.namu.wiki, Destiny:
    Rising). That everybody has the same ones is ours."""
    rule, found, counts = rewards.entry("ScheduleData", schedule).get("args", {}), [], {}
    if "refreshNum" not in rule:
        return goods
    pool = sorted(filter(released, goods))
    for one in random.Random(week).sample(pool, len(pool)):
        quality = str(rewards.entry("ItemData", rewards.entry("VendorItem", one)["itemId"]).get("quality"))
        if len(found) < rule["refreshNum"] and counts.get(quality, 0) < rule.get("cardLimit", {}).get(quality, len(pool)):
            found.append(one)
            counts[quality] = counts.get(quality, 0) + 1
    return found


class Shops:
    """The shops for a session's player."""
    def __init__(self, session):
        self.session = session
        self.changing = {}  # what the shops with changing goods sell, as the client has it: {shop: [goods]}

    def open(self):
        """Every shop (VendorType) that is not part of an event is open, with all its goods (VendorItem).
        The client has their names and prices in its own tables; what is on sale comes from the server:
        ReceiveGoodsInfo, and ShopVendor_shopRefreshData for a shop whose goods change (scheduleID)."""
        session = self.session
        shops = {int(key): shop for key, shop in gate.game_table("VendorType").items() if "eventNo" not in shop}
        goods = {shop: [] for shop in shops}
        for key, item in gate.game_table("VendorItem").items():
            goods.get(item["shop"], []).append(int(key))
        self.changing = {key: chosen(goods[key], shop["scheduleID"], period(WEEK)) for key, shop in shops.items() if "scheduleID" in shop}
        session.set_props(session.avatar_id, {"ShopVendor_openShopData": dict.fromkeys(shops, 1), "ShopVendor_shopRefreshData": self.changing})
        session.entity_call("ShopVendor.ReceiveGoodsInfo", {g: {} for key in goods for g in goods[key]}, eid=session.avatar_id)

    def bought(self):
        """What counts towards a limit today: {property: {goods: how often the player has bought them}}."""
        counts = {name: {} for name in RECORDS.values()}
        for goods, (times, when) in self.session.avatar.get("bought", {}).items():
            refresh = rewards.entry("VendorItem", goods).get("refreshType")
            if refresh in RECORDS and when == period(refresh):
                counts[RECORDS[refresh]][int(goods)] = times
        return counts

    def props(self):
        """The properties for the login."""
        props = {"ShopVendor_" + name: counts for name, counts in self.bought().items()}
        if self.session.avatar.get("weeklyGift") == period(WEEK):
            props["ShopCenter_weekRecord"] = {GIFT: 1}
        return props

    def gift(self, product, times):
        """The free weekly gift only. Check the installed offer before giving anything."""
        session, week = self.session, period(WEEK)
        data = rewards.entry("ShopProductData", GIFT)
        valid = (product == GIFT and times == 1 and not data.get("deprecated") and data.get("refreshType") == WEEK
                 and data.get("purchaseLimit") == data.get("count") == 1 and data.get("price1") == {"2100001": 0}
                 and not data.get("price2") and data.get("items") == {"2200001": 10})
        held = session.avatar.get("items", {}).get("2200001", 0)
        if not valid or not rewards.fits(2200001) or held + 10 > rewards.items()[2200001][2]:
            error = battlepass.OFF_SALE
        elif session.avatar.get("weeklyGift") == week:
            error = battlepass.BUY_LIMIT
        else:
            with gate.DB.whole():
                session.avatar["weeklyGift"] = week
                session.set_attr(session.avatar_id, ["ShopCenter_weekRecord", GIFT], 1)
                got = session.rewards.give(show=False, ShopCenter={(2200001, None): 10})
                session.entity_call("ShopCenter.BuyResult", GIFT, 1, True, 0, eid=session.avatar_id)
                session.entity_call("Item.OnReceiveItems", got, eid=session.avatar_id)
            return
        session.entity_call("ShopCenter.BuyResult", product, times, False, error, eid=session.avatar_id)

    def buy(self, shop, goods, times):
        """The player buys something, one or more times. The answer closes the dialog."""
        session, data = self.session, rewards.entry("VendorItem", goods)
        name, most = RECORDS.get(data.get("refreshType")), data.get("purchaseLimit", 0)
        total = self.bought().get(name, {}).get(goods, 0) + times
        fine = (data.get("shop") == shop and goods in self.changing.get(shop, [goods]) and times > 0 and (most == -1 or total <= most) and rewards.fits(data["itemId"])
                and session.rewards.pay(data["currency"], data["currencyNum"] * times))
        if fine and name:
            session.avatar.setdefault("bought", {})[str(goods)] = [total, period(data["refreshType"])]
            session.set_attr(session.avatar_id, ["ShopVendor_" + name, goods], total)
        session.entity_call("ShopVendor.BuyResult", shop, goods, times, fine, 0, eid=session.avatar_id)
        if fine:
            source = gate.game_table("VendorType").get(str(shop), {}).get("showType", "BuyInShop")
            session.rewards.give(**{source: {(data["itemId"], data.get("weaponLevel")): data["count"] * times}})
            session.quests.event("ShopBuy", shopId=shop)
