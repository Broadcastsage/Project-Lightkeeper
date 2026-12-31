"""The Pack Hunt (the client's GuildTreasure): each week a new map of 721 areas, the same for every clan. The members open it area by area and collect what is there.

A map has the start in the middle and 15 rings around it. An area can be explored when one next to it is open. What an area holds, how many there are
in which rings, what everything costs and gives is from the client's tables (GuildTreasurePointData, ...TaskData, ...ActionValueData, ...CommonData).
Rings 6 and 11 are mountain walls. A win in the matching Guild Treasure dungeon opens a discovered gate in a wall.
Traders (investments, the fish market) are left out.

Ours, because no table says it: a mountain opens nothing behind it; what is left of the action points stays when a week begins; what belongs
to an area is only told when somebody has explored it (UNKNOWN until then).

The map belongs to the clan (clan["hunt"]); the action points, the way somebody is on, and what he has had this week to his character
(avatar["hunt"]), so that nobody has them twice by changing the clan."""
import collections
import functools
import itertools
import random
import time

import gate
import rewards
import shops

RINGS, WALL = 15, 6
START = "0&0"
UNKNOWN = 1000  # the point of every area that nobody has explored; the others have the numbers of their areas
SIDES = (1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1)
CLOSED, OPEN, EXPLORED = 0, 1, 2  # GuildTreasureCellState
IDLE, GOING, WORKING, BACK = 0, 1, 2, 3  # GuildTreasureAvatarState (the client says itself whether he explores or collects)
STEP, LOOK = 1.0, 3.0  # CELL_CONSUME_TIME, EXPLORE_TIME: seconds
MOST, A_DAY = 20, 1  # MAX_ACTION_LIMIT, DAY_LOGIN_GAIN_ACTION_VALUE
A_WEEK = MOST  # he begins each week with so many points. Ours: a table for it is not known
# What the + next to the points sells (ShopProductData: product 139 is one of item 2300107 for 100 Lumia Leaves; it has no limit for a
# day or a week, but singleBuyLimit). The other numbers are of UConst.ShopCenterErrorEnum
PRODUCT, POINT, LEAF, PRICE, AT_ONCE = 139, 2300107, 2200001, 100, 99
LACK_MONEY, BUY_LIMIT, OFF_SALE = 4, 7, 8
CHESTS = {1: (1, 2), 2: (3, 2), 3: (5, 2), 4: (8, 3), 5: (10, 3), 6: (15, 3)}  # {id: (chests of activities opened in the week, action points for it)}
MARKS, LONGEST = 3, 20  # MARK_LIMIT, MARK_MESSAGE_LIMIT
FOUND = "Guild_Treasure_Reward_13"  # exploredSelfRewardID, the same for each area
FUNDS, STONE, ORE, WOOD, POLYMER = 2300002, 2300109, 2300110, 2300108, 2300111  # what belongs to the clan (the pictures: icon_clan_fumds, ...)
THINGS = FUNDS, STONE, ORE, WOOD, POLYMER  # the pages listen to changes of the ones that they know
PLAIN, MOUNTAIN, GIFT, MINE = 20, 10, 30, 50  # GuildTreasurePointType
Point = collections.namedtuple("Point", "kind found places reward yields times buff", defaults=((), None, {}, 1, None))
# GuildTreasurePointData: what the clan gets when it is explored; (from ring, to ring, how many); what one gets for collecting, and the clan;
# how often; the bonus for the clan (GuildTreasureBuffData): (which, for what, how much)
OUTER = ((7, 10, 10), (12, 15, 10))
GIFTS = ((1, 5, 10), (7, 10, 20), (12, 15, 30))
GATE, BOSS, CHAMPION = 60, 70, 71
FIGHTS = {6020100 + i: 600 + i for i in range(1, 7)}
FIGHTS.update({6020108: 701, 6020109: 702, 6020110: 703, 6020118: 704, 6020119: 705})
POINTS = {
    201: Point(PLAIN, {FUNDS: 500}),
    101: Point(MOUNTAIN, {FUNDS: 500}, ((6, 6, 18), (11, 11, 36))),
    102: Point(MOUNTAIN, {FUNDS: 500}, ((6, 6, 12), (11, 11, 18))),
    301: Point(GIFT, {FUNDS: 1000}, GIFTS, "Guild_Treasure_Reward_01", buff=(1, "", 0.05)),
    302: Point(GIFT, {FUNDS: 1000}, GIFTS, "Guild_Treasure_Reward_02", buff=(2, "", 0.05)),
    501: Point(MINE, {STONE: 40}, ((1, 5, 6),), "Guild_Treasure_Reward_04", {STONE: 40}, 5),
    504: Point(MINE, {WOOD: 40}, ((1, 5, 6),), "Guild_Treasure_Reward_04", {WOOD: 40}, 5),
    509: Point(MINE, {POLYMER: 5}, ((2, 4, 5), (7, 9, 10)), "Guild_Treasure_Reward_06", {POLYMER: 5}, 3),
}
for number, item, reward in ((303, WOOD, 3), (304, STONE, 1), (305, ORE, 2), (306, POLYMER, 3)):
    POINTS[number] = Point(GIFT, {FUNDS: 1000}, OUTER, f"Guild_Treasure_Reward_0{reward}", buff=(3, item, 0.05))
for number, item, amount, reward, count in ((502, STONE, 50, 5, 15), (503, STONE, 60, 6, 20), (505, WOOD, 50, 5, 15),
                                            (506, WOOD, 60, 6, 20), (507, ORE, 50, 4, 15), (508, ORE, 60, 5, 15), (510, POLYMER, 6, 6, 15)):
    band = (7, 10, count) if amount == 50 else (12, 15, count)
    POINTS[number] = Point(MINE, {item: amount}, (band,), f"Guild_Treasure_Reward_0{reward}", {item: amount}, 3 if item == POLYMER else 5)
MATERIALS = (STONE, ORE, WOOD)
for number in range(601, 607):
    POINTS[number] = Point(GATE, dict.fromkeys(MATERIALS, 50), ((6, 6, 1), (11, 11, 2)),
                           "Guild_Treasure_Reward_07" if number % 2 else "Guild_Treasure_Reward_08", dict.fromkeys(MATERIALS, 100))
for number, reward in enumerate((11, 12, 12, 16, 16), 701):
    distance = 9 if number == 701 else 13
    POINTS[number] = Point(BOSS if number < 704 else CHAMPION, dict.fromkeys(MATERIALS, 100), ((distance, distance, 1),),
                           f"Guild_Treasure_Reward_{reward}", {POLYMER: 100})
ROUND = 60.0  # collectRoundTime: seconds for each time that one collects, without a bonus
FASTER, BUSIER = 1, 2  # the bonuses: for the ways, and for collecting (the client shows 50 seconds for a round with 20 %)
HIGHEST = 3.0  # buffMaxValue of both
EXPLORING, COLLECTING = 1, 2  # GuildTreasureTaskData: areas explored, times collected, by the whole clan. 3 and 4 are fights
FIGHTING, SLAYING = 3, 4
STAGES = {FIGHTING: ((2, "01"), (4, "02"), (6, "03"), (8, "04"), (10, "05")), SLAYING: ((1, "06"), (2, "07"), (3, "08")),
          EXPLORING: ((40, "01"), (80, "02"), (120, "03"), (160, "04"), (200, "05")),
          COLLECTING: ((4, "21"), (8, "22"), (12, "23"), (16, "24"), (20, "25"))}
NOTHING = {"pointId": 0, "pointUId": 0, "isExplore": False, "time": 0.0, "selfRewards": {}, "guildItems": {}, "beAssistAvatarUIds": []}


def ring(x, y):
    return max(abs(x), abs(y), abs(x + y))


@functools.lru_cache(None)
def areas():
    """{"x&y": its number}, from the middle to the edge."""
    span = range(-RINGS, RINGS + 1)
    found = sorted((ring(x, y), x, y) for x, y in itertools.product(span, span) if ring(x, y) <= RINGS)
    return {f"{x}&{y}": number for number, (_, x, y) in enumerate(found, 1)}


def place(cell):
    return tuple(map(int, cell.split("&")))


@functools.lru_cache(None)
def around(cell):
    x, y = place(cell)
    return [name for dx, dy in SIDES if (name := f"{x + dx}&{y + dy}") in areas()]


def week():
    return shops.period(shops.WEEK)


def begun(number):
    """When a week began: a Monday at 4:00, see shops.period."""
    return (number * 7 - 3) * 86400 + 4 * 3600


def new_map(number):
    """What is where in this week, {area: point}, only of those that are not plain. First what has the fewest rings to choose from."""
    free, found, chance = {}, {}, random.Random(f"Pack Hunt {number}")
    for cell in areas():
        free.setdefault(ring(*place(cell)), []).append(cell)
    todo = [(last - first, point, first, last, number) for point, one in POINTS.items() for first, last, number in one.places]
    for _, point, first, last, number in sorted(todo):
        for cell in chance.sample([cell for each in range(first, last + 1) for cell in free.get(each, ()) if cell not in found and cell != START],
                                  number):
            found[cell] = point
    return found


def look(clan):
    """The clan's map of this week. The one before goes, but for how far they came: see Hunt.look."""
    hunt = clan.get("hunt")
    if not hunt or hunt["week"] != week():
        last = {"week": hunt["week"], "done": done(hunt)} if hunt else {"week": 0, "done": {}}
        hunt = clan["hunt"] = {"week": week(), "points": new_map(week()), "explored": {START: None}, "used": {}, "marks": {}, "last": last}
        gate.DB.save()
    elif not any(number in FIGHTS.values() for number in hunt["points"].values()):
        # The old map ended at ring six. Keep everything inside, including work in progress.
        hunt["points"].update({cell: point for cell, point in new_map(hunt["week"]).items() if ring(*place(cell)) >= WALL})
        gate.DB.save()
    return hunt


def point_of(hunt, cell):
    return hunt["points"].get(cell, 201)


def passed(hunt, cell):
    point = point_of(hunt, cell)
    return point not in FIGHTS.values() or cell in hunt["used"]


def state_of(hunt, cell):
    if cell in hunt["explored"]:
        return EXPLORED
    return OPEN if any(one in hunt["explored"] and POINTS[point_of(hunt, one)].kind != MOUNTAIN and passed(hunt, one) for one in around(cell)) else CLOSED


def done(hunt):
    """How far the clan is with each of its goals."""
    victories = collections.Counter(POINTS[point_of(hunt, cell)].kind for cell in hunt["used"])
    return {FIGHTING: victories[GATE], SLAYING: victories[BOSS] + victories[CHAMPION],
            EXPLORING: len(hunt["explored"]) - 1, COLLECTING: sum(sum(one["times"].values()) for cell, one in hunt["used"].items()
                                                                 if POINTS[point_of(hunt, cell)].kind == MINE)}


def bonus(hunt):
    """{(which, for what): how much}."""
    found = collections.Counter()
    for cell in hunt["explored"]:
        if cell != START and (buff := POINTS[point_of(hunt, cell)].buff):
            found[buff[:2]] = min(HIGHEST, round(found[buff[:2]] + buff[2], 4))
    return found


def hunters(clan):
    """{roleid: his part}, of those who have been there this week."""
    saved = gate.DB.avatars()
    return {roleid: mine for roleid in clan["members"] if (mine := saved.get(roleid, {}).get("hunt")) and mine["week"] == clan["hunt"]["week"]}


def busy(clan, cell):
    return [mine["way"] for mine in hunters(clan).values() if mine.get("way") and mine["way"]["cell"] == cell]


def left(clan, cell):
    """How often one can still collect there: the times of those who are at it are taken."""
    hunt = clan["hunt"]
    return POINTS[point_of(hunt, cell)].times - sum(hunt["used"].get(cell, {"times": {}})["times"].values()) - \
        sum(way["times"] for way in busy(clan, cell) if way["what"] == "collect" and not way["did"])


def phase(way, now):
    """(what he does, since when, for how long) on his way there, at work and on his way back."""
    since = way["since"]
    for state, lasts in (GOING, way["far"]), (WORKING, way["work"]), (BACK, way["far"]):
        if now < since + lasts:
            return state, since, lasts
        since += lasts
    return IDLE, 0.0, 0.0


def advance(clan):
    """What has happened by now on the ways of all members, also of those who are away. True if something is new."""
    hunt, now, new = look(clan), time.time(), False
    for roleid, mine in hunters(clan).items():
        way = mine.get("way")
        if not way:
            continue
        state, _, _ = phase(way, now)
        if state != way["state"]:
            way["state"], new = state, True
        if state in (BACK, IDLE) and not way["did"]:
            work(clan, hunt, roleid, mine, way)
        if state == IDLE:
            mine["found"], mine["way"] = way["found"], None
    if new:
        gate.DB.save()
    return new


def work(clan, hunt, roleid, mine, way):
    """He is ready there: the area is explored, or something is collected."""
    cell, times, when = way["cell"], way["times"], way["since"] + way["far"] + way["work"]
    number = point_of(hunt, cell)
    point, way["did"] = POINTS[number], True
    mine["finished"] = True  # first completed action, independent of collecting the reward
    if way["what"] == "explore":
        hunt["explored"][cell] = {"who": int(roleid), "time": when}
        hunt["marks"].pop(cell, None)
        name, items = FOUND, point.found
    else:
        used = hunt["used"].setdefault(cell, {"times": {}, "time": {}})
        used["times"][roleid] = used["times"].get(roleid, 0) + times
        used["time"][roleid] = when
        boosts = bonus(hunt)
        name = point.reward
        items = {item: int(count * times * (1 + boosts[3, item]) + 1e-8) for item, count in point.yields.items()}
    got = collections.Counter()
    for _ in range(times):
        for (item, _), count in rewards.roll(name, mine.get("rank", 1)).items():
            got[item] += count
    bag = clan.setdefault("bag", {})
    for item, count in items.items():
        bag[str(item)] = bag.get(str(item), 0) + count
    mine["brought"] = mine.get("brought", 0) + sum(items.values())
    way["found"] = {"point": number, "cell": cell, "explore": way["what"] == "explore", "time": when,
                    "his": {str(item): count for item, count in got.items() if count}, "clan": {str(item): count for item, count in items.items()}}


def part(mine):
    """He leaves the clan: he is on no way there any more. What he has with him is his."""
    if way := mine.get("way"):
        mine["found"], mine["way"] = way["found"] or mine["found"], None


def numbers(items):
    return {int(item): count for item, count in items.items()}


def entity(clan):
    """What everybody in the clan sees (GuildTreasure_...). The points come before the areas that name them."""
    hunt, now, areas_ = look(clan), time.time(), {}
    points = {UNKNOWN: {"uid": UNKNOWN, "id": 201, "cellIds": [], "iconNo": 0, "remainCount": -1, "preSubCounts": {}, "records": {}}}
    for cell, number in areas().items():
        (x, y), state = place(cell), state_of(hunt, cell)
        areas_[cell] = {"x_": x, "y_": y, "pointUid": 0 if cell == START else UNKNOWN, "exploredRecord": {}, "state": state}
        if state != EXPLORED or cell == START:
            continue
        which, by = point_of(hunt, cell), hunt["explored"][cell]
        point, used = POINTS[which], hunt["used"].get(cell, {"times": {}, "time": {}})
        areas_[cell].update(pointUid=number, exploredRecord={"uid": by["who"], "time": by["time"], "count": 1, "pointId": which})
        points[number] = {"uid": number, "id": which, "cellIds": [cell], "iconNo": 0, "passed": passed(hunt, cell),
                          "remainCount": point.times - sum(used["times"].values()) if point.reward else -1,
                          "preSubCounts": {}, "records": {int(who): {"uid": int(who), "time": used["time"][who], "count": count, "pointId": which}
                                                          for who, count in used["times"].items()}}
    for roleid, mine in hunters(clan).items():
        way = mine.get("way")
        if way and way["what"] == "collect" and not way["did"]:
            points[areas()[way["cell"]]]["preSubCounts"][int(roleid)] = way["times"]
    people = {int(roleid): hunter(hunt, roleid, gate.DB.avatars().get(roleid, {}).get("hunt"), now) for roleid in clan["members"]}
    explored = collections.Counter(one["who"] for one in hunt["explored"].values() if one)
    return {"GuildTreasure_points": points, "GuildTreasure_cells": areas_, "GuildTreasure_uid2avatars": people,
            "GuildTreasure_tasks": {task: {"id": task, "progress": count, "pointUIds": []} for task, count in done(hunt).items()},
            "GuildTreasure_buffs": {f"{which}_{what}" if what else which: {"id": which, "id2": str(what), "value": value}
                                    for (which, what), value in bonus(hunt).items()},
            "GuildTreasure_marks": {cell: {"id": cell, "time": one["time"], "avatarUid": one["who"], "message": one["text"]}
                                    for cell, one in hunt["marks"].items()},
            "GuildTreasure_curRanks": {who: {"uid": who, "exploredCount": count, "items": {}} for who, count in explored.items()},
            "GuildTreasure_lastRefreshTime": begun(hunt["week"])}


def hunter(hunt, roleid, mine, now):
    """One member on the map. The state is the last: when it changes, the page looks at all the others."""
    mine = mine if mine and mine["week"] == hunt["week"] else {"action": 0}
    way, found = mine.get("way"), mine.get("found")
    state, since, lasts = phase(way, now) if way else (IDLE, 0.0, 0.0)
    if way and state == IDLE:
        state, since, lasts = way["state"], since, lasts  # advance() has not looked yet
    return {"uid": int(roleid), "stateActionId": mine.get("ways", 0), "stateCellId": way["cell"] if way else "",
            "statePointId": point_of(hunt, way["cell"]) if way and way["cell"] in hunt["explored"] else 0,
            "stateBeginTime": since, "stateNeedTime": lasts, "stateAddTime": 0.0,
            "stateRoundTime": way.get("round", ROUND) if way and way["what"] == "collect" else 0.0, "roundCount": way["times"] if way else 0,
            "treasureActionValue": mine["action"],
            "gotTasks": {int(task): {"id": int(task), "stages": {stage: 1 for stage in stages}, "pointUIds": []}
                         for task, stages in mine.get("goals", {}).items()},
            "actionFinishData": {**NOTHING, "pointId": found["point"], "pointUId": areas()[found["cell"]], "isExplore": found["explore"],
                                 "time": found["time"], "selfRewards": numbers(found["his"]), "guildItems": numbers(found["clan"])}
            # when he has taken it, the page still shows from here what the clan got
            if found else {**NOTHING, "selfRewards": {}, "guildItems": numbers(mine.get("shown", {})), "beAssistAvatarUIds": []},
            "state": state}


class Hunt:
    """The part of a session's player."""
    def __init__(self, session):
        self.session = session

    def target(self, gameplay):
        """Bind an already discovered fight to this run. A practice run cannot claim a later discovery."""
        if gameplay not in FIGHTS or not (clan := self.session.clan.state()):
            return None
        advance(clan)
        hunt = clan["hunt"]
        for cell in hunt["explored"]:
            if point_of(hunt, cell) == FIGHTS[gameplay] and not passed(hunt, cell):
                return clan["id"], hunt["week"], cell

    def victory(self, target):
        """A local solo clear passes one area once, even when another member is fighting there too."""
        clan = self.session.clan.state()
        identity, number, cell = target
        if not clan or clan["id"] != identity or week() != number:
            return
        hunt = look(clan)
        if cell not in hunt["explored"] or passed(hunt, cell):
            return
        point, who = POINTS[point_of(hunt, cell)], self.session.clan.roleid()
        with gate.DB.whole():
            hunt["used"][cell] = {"times": {who: 1}, "time": {who: time.time()}}
            bag = clan.setdefault("bag", {})
            for item, amount in point.yields.items():
                bag[str(item)] = bag.get(str(item), 0) + amount
            mine = self.mine()
            mine["finished"] = True
            mine["brought"] = mine.get("brought", 0) + sum(point.yields.values())
            self.session.rewards.give(point.reward)
            self.told()

    def mine(self):
        """His part of this week. What he has left behind in the one before is kept in it until he gets it: see left_behind."""
        avatar, now = self.session.avatar, week()
        mine = avatar.get("hunt")
        if not mine or mine["week"] != now:
            before = mine or {}
            avatar["hunt"] = mine = {"week": now, "action": 0, "day": before.get("day", 0), "chests": 0, "claimed": [], "goals": {},
                                     "way": None, "found": None, "ways": before.get("ways", 0), "finished": before.get("finished", False),
                                     "before": {name: before[name] for name in ("week", "goals", "found")} if before else None}
        return mine

    def left_behind(self):
        """What he had not taken when the week ended. The live server sends it by mail. Not before his client has his character."""
        mine, clan, given = self.mine(), self.session.clan.state(), collections.defaultdict(collections.Counter)
        before, mine["before"] = mine["before"], None
        if not before:
            return
        last = (clan or {}).get("hunt", {})
        last = last if last.get("week") == before["week"] else last.get("last", {})
        if last.get("week") == before["week"]:
            goals = last["done"] if "done" in last else done(last)
            for task, stage, name in self.open_goals(before, {int(task): count for task, count in goals.items()}):
                given[name] += rewards.roll(name, self.session.rewards.rank)
        if before.get("found"):
            given[FOUND] += collections.Counter({(int(item), None): count for item, count in before["found"]["his"].items()})
        with gate.DB.whole():
            if given:
                self.session.rewards.give(**given)
            gate.DB.save()

    @staticmethod
    def open_goals(mine, goals):
        """(goal, stage, reward) that he could have and has not had."""
        for task, stages in STAGES.items():
            for stage, (needed, name) in enumerate(stages, 1):
                if goals.get(task, 0) >= needed and stage not in mine["goals"].get(str(task), []):
                    yield task, stage, "Guild_Treasure_Target_" + name

    def look(self):
        """He is here: what a day brings him. Nothing without a clan."""
        clan = self.session.clan.state()
        if not clan:
            return
        look(clan)
        with gate.DB.whole():
            mine, day = self.mine(), rewards.today()
            mine["rank"] = self.session.rewards.rank
            if mine.get("filled") != mine["week"]:  # once a week, also in the week in which he gets this version
                mine["filled"], mine["action"] = mine["week"], max(A_WEEK, mine["action"])
                gate.DB.save()
            if mine["day"] != day:
                mine["day"], mine["action"] = day, min(MOST, mine["action"] + A_DAY)
                gate.DB.save()

    def props(self):
        self.look()
        mine = self.mine()
        return {"GuildTreasure_weekSubFocus": mine["chests"], "GuildTreasure_gainActionValueIds": list(mine["claimed"])}

    def chest(self):
        """He has opened the chest at the end of an activity. rewards.won saves it, and clan.tick or the next login tells his client."""
        if self.session.clan.state():
            self.mine()["chests"] += 1

    def refuse(self, why):
        self.session.log(f"hunt: no, {why}")

    def gain(self, which):
        """Action points for the chests that he has opened. More than MOST are lost: the client asks him before."""
        mine = self.mine()
        if not self.session.clan.state() or which not in CHESTS or which in mine["claimed"] or mine["chests"] < CHESTS[which][0]:
            return self.refuse(f"no action points {which!r}")
        mine["claimed"].append(which)
        mine["action"] = min(MOST, mine["action"] + CHESTS[which][1])
        self.told()

    def buy(self, number, paid=None):
        """Action points for Lumia Leaves. All of them or none: he never pays for points above MOST, nor without a clan."""
        mine, wrong = self.mine(), None
        if not self.session.clan.state():
            wrong = OFF_SALE
        elif type(number) is not int or not 0 < number <= AT_ONCE or paid not in (None, number * PRICE) or mine["action"] + number > MOST:
            wrong = BUY_LIMIT
        else:
            with gate.DB.whole():
                if self.session.rewards.pay(LEAF, number * PRICE):
                    mine["action"] += number
                else:
                    wrong = LACK_MONEY
        number = number if type(number) is int else 0
        if wrong:
            self.refuse(f"no {number} action points for Lumia Leaves ({wrong})")
        else:
            self.told()
            self.session.log(f"hunt: {number} action points for {number * PRICE} Lumia Leaves")
            self.session.entity_call("Item.OnReceiveItems", {"ShopCenter": {1: {POINT: number}}}, eid=self.session.avatar_id)
        self.session.entity_call("ShopCenter.BuyResult", PRODUCT, number, not wrong, wrong or 0, eid=self.session.avatar_id)

    def sold(self, product, number):
        """Whether what he buys on a page of the shop is action points (rewards.cs_ShopCenter__OnBuy has everything else)."""
        if product != PRODUCT:
            return False
        self.buy(number)
        return True

    def told(self):
        gate.DB.save()
        self.session.clan.tell_all()

    def ready(self, cell, state):
        """The clan, its map and his part, if he can set out for this area."""
        clan = self.session.clan.state()
        if not clan or not isinstance(cell, str) or cell not in areas() or cell == START:
            return self.refuse(f"no area {cell!r}")
        advance(clan)
        hunt, mine = clan["hunt"], self.mine()
        if mine["way"]:
            return self.refuse("he is on his way already")
        if state_of(hunt, cell) != state:
            return self.refuse(f"{cell} is not in that state")
        return clan, hunt, mine

    def go(self, clan, hunt, mine, cell, what, seconds, times=1):
        """He sets out. What he found last time is his first, if he has not taken it."""
        if mine["action"] < times:
            return self.refuse("not enough action points")
        with gate.DB.whole():
            self.take()
            x, y = place(cell)
            far = ((x * x + y * y + (x + y) ** 2) / 2) ** 0.5 * STEP / (1 + bonus(hunt)[FASTER, ""])
            mine["ways"] += 1
            mine["action"] -= times
            mine["way"] = {"what": what, "cell": cell, "since": time.time(), "far": far, "work": seconds, "times": times, "state": GOING, "did": False,
                           "found": None, "round": seconds / times}
            self.told()

    def explore(self, cell):
        if ready := self.ready(cell, OPEN):
            if busy(ready[0], cell):
                return self.refuse("somebody else explores it")
            self.go(*ready, cell, "explore", LOOK)

    def fetch(self, cell):
        """What lies there, for the first who comes."""
        if ready := self.ready(cell, EXPLORED):
            if POINTS[point_of(ready[1], cell)].kind != GIFT or left(ready[0], cell) < 1 or busy(ready[0], cell):
                return self.refuse("there is nothing")
            self.go(*ready, cell, "fetch", 0.0)

    def collect(self, cell, times):
        """In a mine, so many times. Each costs an action point and a minute."""
        if ready := self.ready(cell, EXPLORED):
            if POINTS[point_of(ready[1], cell)].kind != MINE or type(times) is not int or not 1 <= times <= left(ready[0], cell):
                return self.refuse("not so often there")
            self.go(*ready, cell, "collect", times * ROUND / (1 + bonus(ready[1])[BUSIER, ""]), times)

    def stop(self):
        """He goes home from a mine: he has what is done, and the action points of the rest again. From anywhere else when he leaves the clan."""
        clan, mine = self.session.clan.state(), self.mine()
        way = mine["way"]
        if not clan or not way or way["did"]:
            return
        now = time.time()
        rounds = int(max(0.0, now - way["since"] - way["far"]) / way.get("round", ROUND)) if way["what"] == "collect" else 0
        rounds = min(rounds, way["times"])
        mine["action"] = min(MOST, mine["action"] + way["times"] - rounds)
        if rounds:
            way.update(times=rounds, work=now - way["since"] - way["far"])
        else:
            mine["way"] = None
        advance(clan)
        self.told()

    def take(self):
        """What he found on his last way."""
        mine = self.mine()
        if found := mine["found"]:
            with gate.DB.whole():
                mine["found"], mine["shown"] = None, found["clan"]
                name = FOUND if found["explore"] else POINTS[found["point"]].reward
                self.session.rewards.give(**{name: collections.Counter({(int(item), None): count for item, count in found["his"].items()})})
            return True

    def goal(self, task, stage=None):
        """The reward of one stage of a goal, or of all that are reached."""
        clan, mine = self.session.clan.state(), self.mine()
        if not clan:
            return
        found = [one for one in self.open_goals(mine, done(look(clan))) if one[0] == task and stage in (None, one[1])]
        if not found:
            return self.refuse(f"no reward for goal {task!r} {stage!r}")
        with gate.DB.whole():
            for _, number, _ in found:
                mine["goals"].setdefault(str(task), []).append(number)
            self.session.rewards.give(*[name for _, _, name in found])
        self.told()

    def mark(self, cell, text=None):
        """A message on an area, for the clan. Only the leader can leave one. None takes it away."""
        clan = self.session.clan.state()
        if not clan or not self.session.clan.leads() or not isinstance(cell, str) or cell not in areas():
            return
        marks, me = look(clan)["marks"], int(self.session.clan.roleid())
        if text is None:
            marks.pop(cell, None)
        elif isinstance(text, str) and len(text) <= LONGEST and (cell in marks or len(marks) < MARKS):
            marks[cell] = {"who": me, "time": time.time(), "text": text}
        else:
            return self.refuse("no more marks")
        self.told()


class Handlers:
    """The client's calls, for GateSession."""
    def cs_GuildTreasure__ReqExploreCell(self, eid, cell="", *rest):
        self.hunt.explore(cell)

    def cs_GuildTreasure__ReqGainCell(self, eid, cell="", *rest):
        self.hunt.fetch(cell)

    def cs_GuildTreasure__ReqCollectCell(self, eid, cell="", times=0, *rest):
        self.hunt.collect(cell, times)

    def cs_GuildTreasure__ReqBreakCollectCell(self, eid, *rest):
        self.hunt.stop()

    def cs_GuildTreasure__ReqGainActionValue(self, eid, which=0, *rest):
        self.hunt.gain(which)

    def cs_Currency__ConvertAndBuy(self, eid, silver=0, leaves=0, product=0, *rest):
        """The window "Currency Exchange" of the + next to the action points. It says what he pays, not how many he gets."""
        if product == PRODUCT and type(leaves) is int and not silver:
            self.hunt.buy(leaves // PRICE, leaves)

    def cs_GuildTreasure__ReqGainActionFinishItems(self, eid, *rest):
        if self.hunt.take():
            self.hunt.told()

    def cs_GuildTreasure__ReqGetTaskStageReward(self, eid, task=0, stage=0, *rest):
        self.hunt.goal(task, stage)

    def cs_GuildTreasure__ReqGetTaskAllStageReward(self, eid, task=0, *rest):
        self.hunt.goal(task)

    def cs_GuildTreasure__ReqMarkCell(self, eid, cell="", text="", *rest):
        self.hunt.mark(cell, text)

    def cs_GuildTreasure__ReqCancelMarkCell(self, eid, cell="", *rest):
        self.hunt.mark(cell)
