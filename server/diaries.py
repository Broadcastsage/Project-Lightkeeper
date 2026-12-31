"""Character diary progress. RoleStoryCtrlData gives the entry order, TargetListenData its conditions."""
import functools
import time

import combat
import gate


@functools.lru_cache(None)
def pages():
    """Target -> (role, entry, goal). The target blocks are ten apart, including those with only five entries."""
    import characters
    goals = combat.table("TargetListenData")
    result = {}
    for role, row in combat.table("RoleStoryCtrlData").items():
        if role not in characters.everybody():
            continue
        first = 92080 if role == "h310" else 90000 + int(role[1:]) * 10
        for offset, entry in enumerate(row.get("diary", [])):
            target = first + offset
            if goal := goals.get(str(target)):
                result[target] = role, entry, goal
    return result


@functools.lru_cache(None)
def events():
    found = {}
    goals = combat.table("TargetListenData")
    for target, (_, _, goal) in pages().items():
        for part in [goal] + [goals[key] for key in goal.get("subTargets", {}) if key in goals]:
            event = part.get("listenEvent")
            if event and event not in ("RoleProficiencyLevelChange", "RoleDiaryUnlock", "FinishTask"):
                if part is goal or part.get("isSubRepeat") or goal["targetValue"] == 1:
                    found.setdefault(event, []).append((target, part))
    return found


def count(records, condition):
    if "diaryID" in condition:
        return int(condition["diaryID"] in records)
    return sum(entry in records for role, entry, _ in pages().values() if not condition.get("roleID") or role == condition["roleID"])


class Diaries:
    def __init__(self, session):
        self.session = session
        self.records, self.times, self.listening = {}, {}, None

    def props(self):
        import characters
        avatar = self.session.avatar
        kept = avatar.get("kept", {})
        self.records, self.times, self.listening = (characters.unpack(kept.get("RoleStory_" + name, {}))
                                                   for name in ("diaryRecord", "diaryFinishTime", "listenTargets"))
        for entry, stamp in avatar.get("diaryTimes", {}).items():
            self.records.setdefault(int(entry), 1)
            self.times.setdefault(int(entry), stamp)
        self.check(tell=False)
        return {"RoleStory_diaryRecord": dict(self.records), "RoleStory_diaryFinishTime": dict(self.times),
                "RoleStory_listenTargets": dict(self.listening)}

    def progress(self, goal, role):
        avatar = self.session.avatar
        event, need = goal.get("listenEvent"), goal.get("condition") or {}
        if goal.get("subTargets"):
            goals = combat.table("TargetListenData")
            return sum(weight for key, weight in goal["subTargets"].items()
                       if (part := goals.get(key)) and not part.get("subTargets") and self.progress(part, role) >= part["targetValue"])
        if event == "FinishTask" and need.get("idType") == "task":
            return int(str(need["idValue"]) in avatar.get("questsDone", {}))
        if event == "RoleProficiencyLevelChange":
            return avatar.get("roles", {}).get(need["roleID"], {}).get("proficiencyLevel", 1)
        if event in ("SkillLevelUpNum", "SkillLevelUp"):
            import relics
            role = need.get("roleID", role)
            levels = avatar.get("roles", {}).get(role, {}).get("reliquaryData", {}).get("levelData", {})
            if event == "SkillLevelUpNum":
                return sum(max(0, levels.get(str(slot), 1) - 1) for slot in relics.GROWING)
            slot = relics.place_of(role, need["skillId"])
            return levels.get(str(slot), 1) if slot else 0
        if event == "ScoreRoleNum" and need.get("scoreType") == "weaponScore":
            weapons = getattr(self.session, "weapons", {})
            equipped = self.session.characters.equips.get(need["roleId"], {})
            return int(sum(self.session.weaponry.power(weapons[uid]) for uid in equipped.values() if uid in weapons) >= need["score"])
        if event == "RoleDiaryUnlock":
            return count(self.records, need)
        return 0

    def happened(self, event, number, facts):
        """Count only events that have every fact the diary asks for."""
        import season
        if self.listening is None:
            return
        changed = False
        alternatives = [facts]
        if event in ("GamePlaySucceed", "TeamWithOther"):
            for other in self.session.crew.others():
                role = other.characters.role
                dress = other.wardrobe.look(role).get("roleDress")
                alternatives.append(dict(facts, teamTargetRole=role, teamRole=role, teamRoleDress=dress))
        for target, goal in events().get(event, ()):
            if target not in self.listening or not any(season.fits(one, goal.get("condition") or {}) for one in alternatives):
                continue
            how, old = goal["handleType"], self.listening[target]
            value = max(old, number) if how in ("maxCover", "cover") else old + (number if how == "addVar" else 1)
            if value > old:
                self.session.avatar.setdefault("diaryProgress", {})[str(target)] = value
                changed = True
        if changed:
            if not self.check():
                gate.DB.save()
            elif 120140 in self.session.handbook.told:
                self.session.handbook.check()

    def check(self, tell=True):
        """Keep imported progress. New unlocks can satisfy another entry on the same pass."""
        if self.listening is None:
            return
        session, unlocked = self.session, []
        before = self.listening.copy()
        while True:
            start = len(unlocked)
            for target, (role, entry, goal) in pages().items():
                if entry not in self.records:
                    saved = session.avatar.get("diaryProgress", {}).get(str(target), 0)
                    value = max(self.listening.get(target, 0), self.progress(goal, role), saved)
                    if value < goal["targetValue"]:
                        self.listening[target] = value
                        continue
                    self.records[entry] = 1
                    self.times[entry] = int(time.time())
                    session.avatar.setdefault("diaryTimes", {})[str(entry)] = self.times[entry]
                    session.avatar.get("diaryProgress", {}).pop(str(target), None)
                    unlocked.append(entry)
                self.listening.pop(target, None)
            if start == len(unlocked):
                break
        if unlocked:
            gate.DB.save()
        if tell:
            for target in before.keys() | self.listening.keys():
                if before.get(target) != self.listening.get(target):
                    session.set_attr(session.avatar_id, ["RoleStory_listenTargets", target], self.listening.get(target))
            for entry in unlocked:
                session.set_attr(session.avatar_id, ["RoleStory_diaryFinishTime", entry], self.times[entry])
                session.set_attr(session.avatar_id, ["RoleStory_diaryRecord", entry], 1)
        return bool(unlocked)
