"""The Post Benediction of a clan (the client's GuildWish): a member asks for a Light Crystal of a character, and another member gives him one of
his own. Nobody else gives: a request waits until a member does.

The requests belong to the clan (clan["wishes"]), what somebody has asked for, given and got to his character (avatar["wish"]): a limit stays when
he changes the clan. The numbers are those of the client's GuildWishCommonData."""
import functools
import re
import time

import gate
import rewards
import shops

A_DAY = 1  # SSR_DAILY_PRAYER_LIMIT: requests
GIFTS = 5  # DONATION_DAILY_LIMIT: crystals that somebody gives in a day
A_WEEK = 3  # WEEKLY_VALUE_CAP: crystals that somebody gets in a week
THANKS = {2500011: 360}  # REWARD_SPI_SSR: the SPI (icon_clan_spi) that the giver gets
CRYSTAL = 432  # REQ_ITEM_TYPE
KEPT = 50  # records of gifts. Ours
# UConst.GuildWishRetCode
(OK, NO_CLAN, WEEKLY_LIMIT, ALREADY_ASKED, NOT_HIS, HIMSELF, GIFT_LIMIT, NO_CRYSTAL, NOT_TAKEN, CLAN_FAILED, NO_WISH) = range(11)


@functools.lru_cache(None)
def crystals():
    """{Light Crystal: its character}. The table says it only with the name of the picture."""
    found = {}
    for item, data in gate.game_table("ItemData").items():
        if data.get("itemType") == CRYSTAL and (named := re.fullmatch(r"item_fragment_yx_(h\d+)", str(data.get("icon")))):
            found[int(item)] = named[1]
    return found


def counts(avatar):
    """What he has done today and this week."""
    kept, day, week = avatar.setdefault("wish", {}), rewards.today(), shops.period(shops.WEEK)
    if kept.get("day") != day:
        kept.update(day=day, asked=0, given=0, got=0)
    if kept.get("week") != week:
        kept.update(week=week, received=0)
    kept.setdefault("records", [])
    return kept


def entity(clan):
    """{who: [his request]}. Without one that he has got: it is done."""
    return {"GuildWish_wishRequests": {int(roleid): [{"targetItemId": one["item"], "receivedCount": 0, "publishTime": one["time"]}]
                                       for roleid, one in clan.get("wishes", {}).items()}}


class Wish:
    """The part of a session's player."""
    def __init__(self, session):
        self.session = session

    def props(self):
        kept = counts(self.session.avatar)
        return {"GuildWish_dailyPrayerCount": kept["asked"], "GuildWish_dailyGiftTotal": kept["given"], "GuildWish_dailyReceivedCount": kept["got"],
                "GuildWish_weeklyReceivedCount": kept["received"], "GuildWish_receivedRecords": [dict(one) for one in kept["records"]]}

    def ask(self, item):
        """He asks for one. A new request takes the place of one that nobody has fulfilled."""
        clan, avatar = self.session.clan.state(), self.session.avatar
        if not clan:
            return NO_CLAN
        kept = counts(avatar)
        if type(item) is not int or item not in crystals():
            return NOT_HIS
        if crystals()[item] not in avatar.get("roles", {}) and not avatar.get("items", {}).get(str(item)):
            return NOT_HIS
        if kept["asked"] >= A_DAY:
            return ALREADY_ASKED
        if kept["received"] >= A_WEEK:
            return WEEKLY_LIMIT
        kept["asked"] += 1
        clan.setdefault("wishes", {})[self.session.clan.roleid()] = {"item": item, "time": time.time()}
        gate.DB.save()
        self.session.clan.tell_all()
        return OK

    def give(self, uid, item):
        """One of his crystals for another member, who may be away. All of it is saved at once."""
        session, clan = self.session, self.session.clan.state()
        me, other = session.clan.roleid(), str(uid)
        if not clan:
            return NO_CLAN
        if other == me:
            return HIMSELF
        wish = clan.get("wishes", {}).get(other)
        if other not in clan["members"] or not wish or wish["item"] != item or other not in gate.DB.avatars():
            return NO_WISH
        kept, theirs = counts(session.avatar), counts(gate.DB.avatars()[other])
        if kept["given"] >= GIFTS:
            return GIFT_LIMIT
        if theirs["received"] >= A_WEEK:
            return WEEKLY_LIMIT
        with gate.DB.whole():
            if not session.rewards.spend({item: 1}):
                return NO_CRYSTAL
            clan["wishes"].pop(other)
            self.hand_over(other, item)
            kept["given"] += 1
            theirs["got"] += 1
            theirs["received"] += 1
            theirs["records"] = [*theirs["records"], {"donorUid": int(me), "itemId": item, "timestamp": time.time()}][-KEPT:]
            session.rewards.give(**{"GuildWish": rewards.collections.Counter({(thing, None): number for thing, number in THANKS.items()})})
            gate.DB.save()
        session.log(f"benediction: {me} gives {item} to {other}")
        session.clan.tell_all()
        return OK

    def hand_over(self, other, item):
        """To his session, wherever he is, or into his save."""
        avatar = gate.DB.avatars()[other]
        there = next((one for one in list(getattr(self.session.proto, "sessions", {}).values())
                      if not one.over and one.avatar_id and getattr(one, "avatar", None) is avatar), None)
        if there:
            cls, bag, most = rewards.items()[item]
            there.rewards.add(cls, bag, item, 1, most)
            there.rewards.tell()
        else:
            avatar.setdefault("items", {})[str(item)] = avatar.get("items", {}).get(str(item), 0) + 1


class Handlers:
    """The client's calls, for GateSession."""
    def cs_GuildWish__ReqPublishWish(self, eid, item=None, *rest):
        self.wish_answer("GuildWish.ReqPublishWishRet", self.wish.ask(item), eid)

    def cs_GuildWish__ReqDonate(self, eid, uid=None, item=None, *rest):
        self.wish_answer("GuildWish.ReqDonateRet", self.wish.give(uid, item), eid, uid, item)

    def wish_answer(self, name, code, eid, *more):
        if code != OK:
            self.log(f"benediction: refused, {code}")
        self.entity_call(name, code, *more, eid=eid)
