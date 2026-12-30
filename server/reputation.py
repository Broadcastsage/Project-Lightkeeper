"""The reputation of the destinations (docs/reputation.md): Mu Ying has it for Jiangshi, Shira for the Red Sea Rift. Points come as items in the rewards
of commissions, events, chests and enemies there. Each level has its reward, and after the last one there is a box for every few points.

Tables of the client: PrestigeData (the items, the points a day, the box) and PrestigeLevelData (the points for each level, and its reward).
Saved in avatar["reputation"]: {destination: {points, paid: the levels whose reward he has got, over: points towards boxes, day, today}}."""

import combat
import gate
import rewards

CLASS = "prestige"  # of the items (ItemClassData)
DATA = "Prestige_prestigeData"
OPENED = 1756339200  # 28 August 2025. In the first days after a destination opens the client has a highest level for each day (PrestigeDayLimitData)
READY, CLAIMED = 0, 1  # the client's levelRewardData; a level that he does not have is not in there


def places():
    return combat.table("PrestigeData")


def levels(place):
    """{level: (points, reward)}"""
    return {int(level): (row["itemNum"], row.get("rewardID")) for level, row in combat.table("PrestigeLevelData").get(str(place), {}).items()}


def place_of(item):
    """The destination that an item is for. None: we do not know it, as that of the third one, which has no levels."""
    return next((place for place, row in places().items() if item in row["items"] and levels(place)), None)


class Reputation:
    """That of a session's player."""
    def __init__(self, session):
        self.session = session

    def state(self, place):
        return self.session.avatar.setdefault("reputation", {}).setdefault(
            str(place), {"points": 0, "paid": [], "over": 0, "day": 0, "today": 0})

    def level(self, place):
        """1 is where one begins."""
        points = self.session.avatar.get("reputation", {}).get(str(place), {}).get("points", 0)
        return max((level for level, (need, _) in levels(place).items() if points >= need), default=0)

    def record(self, place):
        """As the client has it."""
        state, level = self.state(place), self.level(place)
        return {"destId": int(place), "level": level, "value": state["points"], "honorBoxSchedule": state["over"], "unlockTime": OPENED,
                "levelRewardData": {self.key(place, one): CLAIMED if one in state["paid"] else READY
                                    for one, (_, reward) in sorted(levels(place).items()) if reward and one <= level}}

    @staticmethod
    def key(place, level):
        return f"{place}_{level}"

    def props(self):
        """For the login."""
        found = {int(place): self.record(place) for place in places() if levels(place)}
        return {DATA: found} if found else {}

    def tell(self, place, *path, value):
        self.session.set_attr(self.session.avatar_id, [DATA, int(place), *path], value)

    # ---- more of it ----
    def learn(self, item, number):
        """An item of a reward (rewards.py). Returns how many of its points count: with the limits of the live game (DRGATE_LIMITS) only so many a day."""
        if not (place := place_of(item)) or number <= 0:
            return 0
        state, row, before = self.state(place), places()[place], self.level(place)
        if state["day"] != rewards.today():
            state["day"], state["today"] = rewards.today(), 0
        if self.session.conditions.locks.on:
            number = min(number, max(0, row.get("dailyLimit", number) - state["today"]))
        state["today"] += number
        most = max(points for points, _ in levels(place).values())
        grown = min(number, most - state["points"])
        state["points"] += grown
        now = self.level(place)
        if now != before:  # before the points: with those the client draws an open panel again (PrestigeComponent._PrestigeChange)
            self.tell(place, "level", value=now)
        for level in range(before + 1, now + 1):
            if levels(place)[level][1]:
                self.tell(place, "levelRewardData", self.key(place, level), value=READY)
        if grown:
            self.tell(place, "value", value=state["points"])
        over = min(state["over"] + number - grown, row["honorBoxValue"] * row["maxHonorBoxNum"])
        if over != state["over"]:
            state["over"] = over
            self.tell(place, "honorBoxSchedule", value=over)
        if now != before:
            self.session.log(f"reputation: level {now} in {place}")
            self.session.season.happened("PrestigeLevelChange", now, destId=int(place))
            self.session.handbook.check()
            self.session.conditions.check()
        return number

    # ---- what it brings ----
    def claim(self, place, level):
        """The reward of a level."""
        if str(place) not in places() or not isinstance(level, int) or not 0 < level <= self.level(place):
            return
        state, reward = self.state(place), levels(place)[level][1]
        if not reward or level in state["paid"]:
            return
        with gate.DB.whole():
            self.session.rewards.give(reward)
            state["paid"].append(level)
            gate.DB.save()
        self.tell(place, "levelRewardData", self.key(place, level), value=CLAIMED)

    def claim_boxes(self, place):
        """All the boxes for the points after the last level."""
        if str(place) not in places():
            return
        state, row = self.state(place), places()[str(place)]
        if not (boxes := state["over"] // row["honorBoxValue"]):
            return
        with gate.DB.whole():
            self.session.rewards.give(*[row["honorReward"]] * boxes)
            state["over"] -= boxes * row["honorBoxValue"]
            gate.DB.save()
        self.tell(place, "honorBoxSchedule", value=state["over"])


class Handlers:
    """The client's calls about it, for GateSession."""
    def cs_Prestige__ReceiveLevelReward(self, eid, place, level, *rest):
        self.reputation.claim(place, level)

    def cs_Prestige__ReceiveHonorBoxReward(self, eid, place, *rest):
        self.reputation.claim_boxes(place)
