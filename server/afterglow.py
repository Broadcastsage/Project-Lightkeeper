"""Star of Afterglow (docs/season.md): the points of a day bring a place in a room of players, and the next day there is a reward for that place.
In the client it is "ItemConsumeRank", with one property. It is open for the days that ScheduleData says.

Nobody else is here, so the player is always first in his room; that is ours."""
import datetime

import combat
import gate
import rewards

SCORE, QUEST = "ICRScoreReward", 50  # what the points come as, together with the reward of a quest of the season, and how many for each quest
STARS, POINTS = 2700032, 1440101  # ItemData: what one can spend, and the points themselves
PLACE, REWARD = 1, "ItemRank_Branch_{}"  # RewardDetail: for the places 1 to 16 of a room
NOTHING, WAITS, CLAIMED = 0, 1, 2  # lastRewardClaimed. That 1 is a reward that waits is ours: the recordings have 0 and 2 only
ROOM = 1  # ours


def begins(schedule):
    """The number of the day (rewards.today) on which it begins or ends: "[ST]2026-12-24 04:00:00"."""
    return int((datetime.datetime.fromisoformat(schedule[4:] + "+00:00").timestamp() - 4 * 3600) // 86400)


def current():
    """(number of the schedule, the day of it: 1 for the first), or None."""
    for number, row in combat.table("ScheduleData").items():
        if row.get("class") == "ItemConsumeRank" and begins(row["startTime"]) <= rewards.today() <= begins(row["endTime"]):
            return int(number), rewards.today() - begins(row["startTime"]) + 1
    return None


def events(schedule):
    """GameEvent_gameEventData: the event of the "Events" page that shows it, from EventActivityData. 0: no date for its end, the client
    takes that from the schedule. Without an event in this property the client says "No Events"."""
    return {int(number): 0 for number, row in combat.table("EventActivityData").items()
            if row.get("schedule") == schedule and not row.get("deprecated") and not row.get("isInternal")}


class Afterglow:
    """That of a session's player. Saved in avatar["afterglow"]: the number of its schedule (id), the day of it (epoch) with the points of
    this day (score), all points (total), and the last day with points before this one (last), until its reward is claimed (waits)."""
    def __init__(self, session):
        self.session, self.told = session, None

    def state(self):
        """None while it is not open."""
        if not (now := current()):
            return None
        state = self.session.avatar.setdefault("afterglow", {})
        if state.get("id") != now[0]:
            state.clear()
            state.update(id=now[0], epoch=now[1], score=0, total=0, last=0, waits=False)
        if state["epoch"] != now[1]:
            if state["score"]:
                state.update(last=state["epoch"], waits=True)
            state.update(epoch=now[1], score=0)
        return state

    def data(self, state):
        last = bool(state["last"])
        return {"currentEpochID": state["epoch"], "currentRoomID": ROOM, "epochScore": state["score"], "lastEpochID": state["last"],
                "lastRoomID": ROOM if last else 0, "lastRoomRank": PLACE if last else -1,
                "lastRewardClaimed": WAITS if state["waits"] else CLAIMED if last else NOTHING, "worldScore": state["total"],
                "worldRank": PLACE if state["total"] else -1, "worldRankPos": PLACE if state["total"] else 99999,
                "worldRankPercent": 1 if state["total"] else 100}

    def props(self):
        """For the login."""
        state = self.state()
        self.told = self.data(state) if state else None
        return self.new(state) if state else {}

    def new(self, state):
        """The properties of somebody who does not have them yet."""
        found = events(state["id"])
        return {"ItemConsumeRank_icrData": dict(self.told), **({"GameEvent_gameEventData": found} if found else {})}

    def tell(self, state):
        """What is new. Somebody who was there when it opened does not have the property yet."""
        new, me = self.data(state), self.session.avatar_id
        if self.told is None:
            self.told = new
            self.session.set_props(me, self.new(state))
        else:
            for name, value in new.items():
                if value != self.told[name]:
                    self.session.set_attr(me, ["ItemConsumeRank_icrData", name], value, gate.PROP_INT)
        self.told = new

    def earned(self, quests):
        """He has claimed so many quests of the season. What that brings besides, for rewards.give."""
        state, points = self.state(), QUEST * quests
        if not state or not points:
            return {}
        state["score"] += points
        state["total"] += points
        self.tell(state)
        return {SCORE: {(STARS, None): points, (POINTS, None): points}}

    def claim(self):
        """The reward for his place on the last day."""
        state = self.state()
        if not state or not state["waits"]:
            return
        reward = REWARD.format(PLACE)
        with gate.DB.whole():
            state["waits"] = False
            got = self.session.rewards.give(reward, show=False)
            points = got.get(reward, {}).get(rewards.BAG_OTHER, {}).get(POINTS, 0)
            state["total"] += points
            gate.DB.save()
        self.tell(state)
        me = self.session.avatar_id
        self.session.entity_call("ItemConsumeRank.ClaimDailyRewardResult",
                                 {"success": True, "reason": "success", "rank": PLACE, "score": points, "rewardID": reward}, eid=me)
        self.session.entity_call("Item.OnReceiveItems", got, eid=me)
