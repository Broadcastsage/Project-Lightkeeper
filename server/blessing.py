"""Hero Blessing in Afterglow. Only progress, no purchases or reward claims (docs/season.md)."""
import time

import combat
import gate

SEASON, BLESSING = 7, 2
LEVEL, WEEK = 100, 500  # local estimates from 20 levels, the week one limit and the late season limit
TASKS = 181101, 181102, 181103, 181104


def period():
    from season import moment
    if gate.SEASON != SEASON:
        return None
    row = combat.table("SeasonData").get(str(SEASON), {})
    now = time.time()
    if not row or not moment(row["startTime"]) <= now < moment(row["endTime"]):
        return None
    if not all(str(key) in combat.table("HeroBlessingTaskData") for key in TASKS):
        return None
    levels = len(combat.table("HeroBlessingRewardData"))
    if levels:
        week = 1 + int((now - moment(row["startTime"])) // (7 * 86400))
        return week, min(week * WEEK, levels * LEVEL)


def props(state):
    active = period()
    if not active:
        return {}
    week, limit = active
    counts, tasks = state.get("blessingCounts", {}), state.get("blessingTasks", {})
    score = state.get("blessingScore", 0)
    return {"HeroBlessing_seasonID": BLESSING, "HeroBlessing_weekIndex": week, "HeroBlessing_weekExpLimit": limit,
            "HeroBlessing_targetData": {key: counts.get(str(key), 0) for key in TASKS} if state.get("blessingHero") else {},
            "HeroBlessing_taskData": {int(k): v for k, v in tasks.items()}, "HeroBlessing_progress": score,
            "HeroBlessing_level": score // LEVEL, "HeroBlessing_freeReward": [], "HeroBlessing_paidReward": [], "HeroBlessing_pendingTask": []}


def count(session, event, number, **facts):
    from season import fits
    state = session.avatar.get("season", {})
    hero = state.get("blessingHero")
    if not hero or state.get("id") != SEASON or number <= 0:
        return
    active = period()
    if not active:
        return
    week, limit = active
    score = state.get("blessingScore", 0)
    if score >= limit:
        return
    for target in TASKS:
        key = str(target)
        row = combat.table("HeroBlessingTaskData")[key]
        want = combat.table("TargetListenData").get(key, {})
        if want.get("listenEvent") != event or not fits(facts, want.get("condition") or {}):
            continue
        if row["useHeroLimit"] and facts.get("roleId") != hero:
            continue
        counts = state.setdefault("blessingCounts", {})
        value = counts.get(key, 0) + (number if want["handleType"] == "addVar" else 1)
        remaining = (limit - score) // row["addScore"]
        value = min(value, remaining * want["targetValue"])
        completed, counts[key] = divmod(value, want["targetValue"])
        session.set_attr(session.avatar_id, ["HeroBlessing_targetData", target], counts[key])
        if completed:
            tasks = state.setdefault("blessingTasks", {})
            tasks[key] = tasks.get(key, 0) + completed
            score = state["blessingScore"] = score + completed * row["addScore"]
            session.set_attr(session.avatar_id, ["HeroBlessing_taskData", target], tasks[key])
            for name, value in (("weekIndex", week), ("weekExpLimit", limit), ("progress", score), ("level", score // LEVEL)):
                session.set_attr(session.avatar_id, ["HeroBlessing_" + name], value)
        gate.DB.save()
