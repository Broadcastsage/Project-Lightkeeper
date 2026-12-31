"""The three GameEvent target lists seen in the season 7 loot recording (docs/season.md)."""
import functools
import time

import combat
import gate
import rewards

PROGRESS, RAPID, STAGES = 26122400002, 12243602, 31401601
COUNTERS = {"JoinGamePlay": {"gamePlayType"}, "LMTargetAchived": {"index"}, "DeployStart": set(),
            "FinishDCLevel": {"gamePlayId", "level"},
            "GamePlaySucceed": {"gamePlayId", "gamePlayType", "gamePlayGroup", "gamePlayDifficulty"},
            "ReceiveReward": {"rewardNo", "source"}, "FishFishingFinish": set(), "ReceiveItem": {"itemType"}}
GROWTH = {"ArtifactFeatureLevelChange": set(), "ScoreRoleNum": {"score"}, "UnlockSpecialRoleNum": {"specialNum"},
          "SkillLevelRoleNum": {"skillLevel"}, "UnlockPassiveSkill2RoleNum": {"skillLevel"},
          "EquipCondRoleNum": {"equipQuality", "needEquipNum"},
          "WeaponModuleStatusChange": {"refineLevel"},
          "WeaponModuleBuild": {"moduleNum", "moduleQuality", "notSameSlot"},
          "EquipCondArtifactRoleNum": {"equipLv", "needModuleNum"}}
FIELDS = {PROGRESS: "GameEvent_eventTemplateProgress", RAPID: "GameEvent_templateTargetData", STAGES: "GameEvent_eventTemplateStageTarget"}


@functools.lru_cache(None)
def controls(rewardNo=None, source=None):
    """Distinct lifetime reward controls for one chest or all chests of the requested source."""
    names = [rewardNo] if rewardNo else [key for key, details in combat.table("RewardDetail").items()
                                        if any(isinstance(row, dict) and row.get("source") == source for row in details.values())]
    return {str(limit[0]) for name in names if (limit := rewards.limit(name)) and rewards.COUNTS.get(limit[2]) == "lifeCounts"}


@functools.lru_cache(None)
def targets(event):
    """The thresholds, saved records and counters supported on the three known templates."""
    found = {}
    for key, row in combat.table("GameEventTargetData").items():
        if row.get("eventID") != event or row.get("targetType") != 1:
            continue
        if row.get("refreshType") not in (0, 1) and not (row.get("refreshType") == 2 and event == PROGRESS):
            continue
        want = combat.table("TargetListenData").get(key, {})
        kind, condition = want.get("listenEvent"), want.get("condition")
        if want.get("judgeType") != ">=" or want.get("isSub"):
            continue
        if kind in COUNTERS:
            if kind == "FinishDCLevel" and (want.get("handleType") != "addOne" or not condition or condition.keys() != COUNTERS[kind]):
                continue
            if kind == "LMTargetAchived" and (want.get("handleType") != "addOne" or (condition or {}).get("index") not in (0, 1)):
                continue
            if kind == "JoinGamePlay" and (want.get("handleType") != "addOne" or (condition or {}).get("gamePlayType") not in (4, 6, 27, 37, 42)):
                continue
            if want.get("handleType") not in ("addOne", "addVar") or not (condition or {}).keys() <= COUNTERS[kind]:
                continue
            if want.get("handleType") == "addVar" and kind == "ReceiveReward" and "source" not in (condition or {}):
                names = (condition or {}).get("rewardNo")
                if not isinstance(names, list) or not names or not set(names) <= {"Decomposition_SuitArtifact", "Decomposition_ExoticArtifact"}:
                    continue
            if not condition and kind not in ("FishFishingFinish", "DeployStart"):
                continue
        elif kind in GROWTH:
            condition = condition or {}
            if want.get("handleType") != "maxCover" or row["refreshType"]:
                continue
            relic = kind == "ScoreRoleNum" and condition.get("scoreType") == "reliquaryScore"
            if condition.keys() != ({"score", "scoreType"} if relic else GROWTH[kind]):
                continue
            if kind == "WeaponModuleBuild" and condition["notSameSlot"] != 1:
                continue
        elif kind == "RSLevelCheckMultiPeriod" and want.get("handleType") == "maxCover":
            if not condition or condition.keys() != {"level"} or row["refreshType"] or want.get("targetValue") != 1:
                continue
        elif kind == "PrestigeLevelChange" and want.get("handleType") == "cover":
            if not condition or condition.keys() != {"destId"} or row["refreshType"]:
                continue
        elif kind == "LimitRewardCount" and want.get("handleType") == "maxCover":
            if not condition or row["refreshType"] or condition.keys() not in ({"rewardNo"}, {"source"}) or not controls(**condition):
                continue
        elif condition or kind not in ("LoginPassDay", "TeamLevelChange"):
            continue
        if want["listenEvent"] == "LoginPassDay" and want.get("targetValue") != 1:
            continue
        prize = row.get("finishReward")
        if prize and combat.table("RewardDetail").get(prize):
            found[int(key)] = row, want, prize
    return found


def cycle(row):
    if row["refreshType"] == 2:
        from bounties import week
        return week()
    return rewards.today() if row["refreshType"] else -1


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

    def joined(self, gameplay):
        kind = combat.table("ActivityRuleData").get(str(gameplay), {}).get("gameplayType")
        self.happened("JoinGamePlay", {"gamePlayType": kind})

    def happened(self, kind, facts, number=1):
        """Only count open, unfinished targets. Each target keeps one period and its count."""
        from season import fits
        if not self.session.avatar.get("season", {}).get("notified"):
            return
        if kind in ("PrestigeLevelChange", "LimitRewardCount"):
            return self.update()
        if kind not in COUNTERS or number <= 0:
            return
        changed = False
        for event, data in self.current().items():
            for target, count in data["listenTargets"].items():
                row, want, _ = targets(event)[target]
                if want["listenEvent"] == kind and fits(facts, want.get("condition") or {}):
                    period = cycle(row)
                    value = count + (number if want["handleType"] == "addVar" else 1)
                    self.session.avatar.setdefault("eventCounts", {})[str(target)] = [period, min(want["targetValue"], value)]
                    changed = True
        if changed:
            self.update()
            gate.DB.save()

    def current(self, record=False):
        from handbook import COUNTED
        peaks = {}
        avatar = self.session.avatar
        level = avatar.get("teamLevel", 1)
        claims = avatar.get("eventClaims", {})
        seen = avatar.get("season", {}).get("notified", [])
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
                if event == RAPID and row["refreshType"]:
                    if level >= combat.table("EventActivityData")[str(event)]["other"]["closeLevel"]:
                        continue
                value = level if want["listenEvent"] == "TeamLevelChange" else 1
                period = cycle(row)
                if want["listenEvent"] == "RSLevelCheckMultiPeriod":
                    value = int(self.session.cordon.cleared() >= want["condition"]["level"])
                elif want["listenEvent"] == "PrestigeLevelChange":
                    value = self.session.reputation.level(want["condition"]["destId"])
                elif want["listenEvent"] == "LimitRewardCount":
                    counts = avatar.get("rewardCounts", {}).get("lifeCounts", {})
                    value = sum(counts.get(key, (0,))[0] for key in controls(**want["condition"]))
                elif want["listenEvent"] in GROWTH:
                    best = avatar.get("eventPeaks", {}).get(str(target), 0)
                    value = best
                    if best < want["targetValue"] and claims.get(str(target)) != period:
                        count = COUNTED[want["listenEvent"]](self.session, want.get("condition") or {})
                        if count > best:
                            value = peaks[str(target)] = min(count, want["targetValue"])
                elif want["listenEvent"] in COUNTERS:
                    saved, count = avatar.get("eventCounts", {}).get(str(target), (None, 0))
                    value = count if saved == period else 0
                if claims.get(str(target)) == period:
                    ready[target] = 0
                elif value >= want["targetValue"]:
                    ready[target] = 1
                else:
                    listen[target] = value
            if listen or ready:
                result[event] = {"listenTargets": listen, "targetRewards": ready}
        if record and peaks:
            avatar.setdefault("eventPeaks", {}).update(peaks)
            gate.DB.save()
        return result

    def props(self):
        self.sent = self.current(record=True)
        return {FIELDS[event]: {event: data} for event, data in self.sent.items()}

    def update(self):
        """At the threshold the client sees the final value, removal, then the claim flag."""
        current, s = self.current(record=True), self.session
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
                        want = targets(event)[key][1]
                        value = s.avatar["teamLevel"] if want["listenEvent"] == "TeamLevelChange" else want["targetValue"]
                        s.set_attr(s.avatar_id, [*path, field, key], value)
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
            self.session.avatar.setdefault("eventClaims", {})[str(target)] = cycle(row)
            self.update()
            self.session.rewards.give(prize)
            gate.DB.save()
