"""The three GameEvent target lists seen in the season 7 loot recording (docs/season.md)."""
import functools
import time

import combat
import gate
import rewards

PROGRESS, RAPID, STAGES = 26122400002, 12243602, 31401601
FIELDS = {PROGRESS: "GameEvent_eventTemplateProgress", RAPID: "GameEvent_templateTargetData", STAGES: "GameEvent_eventTemplateStageTarget"}


@functools.lru_cache(None)
def targets(event):
    """Only the simple login and level checks. Other events can use the same kind of target differently."""
    found = {}
    for key, row in combat.table("GameEventTargetData").items():
        if row.get("eventID") != event or row.get("targetType") != 1 or row.get("refreshType") not in (0, 1):
            continue
        want = combat.table("TargetListenData").get(key, {})
        if want.get("condition") or want.get("judgeType") != ">=" or want.get("listenEvent") not in ("LoginPassDay", "TeamLevelChange"):
            continue
        if want["listenEvent"] == "LoginPassDay" and want.get("targetValue") != 1:
            continue
        prize = row.get("finishReward")
        if prize and combat.table("RewardDetail").get(prize):
            found[int(key)] = row, want, prize
    return found


class Targets:
    def __init__(self, session):
        self.session, self.sent = session, {}

    def active(self, event):
        from season import moment
        row = combat.table("EventActivityData").get(str(event))
        if not row or row.get("deprecated") or row.get("isInternal"):
            return False
        if event == PROGRESS:
            schedule = combat.table("ScheduleData").get(str(row.get("schedule")), {})
            return gate.SEASON == 7 and "startTime" in schedule and "endTime" in schedule and (
                moment(schedule["startTime"]) <= time.time() < moment(schedule["endTime"]))
        if event == RAPID:
            return self.session.conditions.unlocked(row["openCond"]) and time.time() >= moment(row["startTime"])
        return event == STAGES

    def current(self):
        avatar = self.session.avatar
        level = avatar.get("teamLevel", 1)
        claims = avatar.get("eventClaims", {})
        seen = avatar.get("season", {}).get("notified", [])
        day = rewards.today()
        result = {}
        for event in FIELDS:
            if event not in seen or not self.active(event):
                continue
            listen, ready = {}, {}
            for target, (row, want, prize) in targets(event).items():
                if event == STAGES:
                    stages = combat.table("GameEventTargetStageData").get(str(event), {})
                    stage = stages.get(str(row["stageID"]))
                    if not stage or time.time() < gate.OPENED + (stage["unlockDay"] - 1) * 86400:
                        continue
                if event == RAPID and want["listenEvent"] == "LoginPassDay":
                    if level >= combat.table("EventActivityData")[str(event)]["other"]["closeLevel"]:
                        continue
                value = level if want["listenEvent"] == "TeamLevelChange" else 1
                if claims.get(str(target)) == (day if row["refreshType"] else -1):
                    ready[target] = 0
                elif value >= want["targetValue"]:
                    ready[target] = 1
                else:
                    listen[target] = value
            if listen or ready:
                result[event] = {"listenTargets": listen, "targetRewards": ready}
        return result

    def props(self):
        self.sent = self.current()
        return {FIELDS[event]: {event: data} for event, data in self.sent.items()}

    def update(self):
        """At the threshold the client sees the final value, removal, then the claim flag."""
        current, s = self.current(), self.session
        for event in self.sent.keys() - current.keys():
            s.set_attr(s.avatar_id, [FIELDS[event], event], None)
        for event, data in current.items():
            path = [FIELDS[event], event]
            if event not in self.sent:
                s.set_attr(s.avatar_id, path, data)
                continue
            for field, values in data.items():
                old = self.sent[event][field]
                for key in old.keys() - values.keys():
                    if field == "listenTargets" and data["targetRewards"].get(key):
                        s.set_attr(s.avatar_id, [*path, field, key], s.avatar["teamLevel"])
                    s.set_attr(s.avatar_id, [*path, field, key], None)
                for key, value in values.items():
                    if old.get(key) != value:
                        s.set_attr(s.avatar_id, [*path, field, key], value)
        self.sent = current

    def claim(self, event, target):
        if type(event) is not int or type(target) is not int or event not in FIELDS:
            return
        self.update()
        if not self.sent.get(event, {}).get("targetRewards", {}).get(target):
            return
        row, _, prize = targets(event)[target]
        with gate.DB.whole():
            self.session.avatar.setdefault("eventClaims", {})[str(target)] = rewards.today() if row["refreshType"] else -1
            self.update()
            self.session.rewards.give(prize)
            gate.DB.save()
