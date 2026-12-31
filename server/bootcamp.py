"""The lessons of the Handbook (Ghost menu > Training) and the trials of the characters (docs/training.md): map 9980, a level script for each.

A level script has the enemies of the practice room, in folders with a number ("怪物-S1..."), a platform that leads out of it, the place where the
challenge begins and its waves ("刷怪"). Their names say who comes: "W2A手枪4N" is four normal Dregs of the second wave. A trial has only the
challenge. What the live server did in between, such as asking for a certain ability, is not in the client: here the enemies are to be beaten."""
import functools
import math
import os
import re

import combat
import gate
import missions

KIND, SPACE = 37, 9980  # DungeonData.dungeonType: TRAIN_DUNGEON
WAVES, PRACTICE, CHAMPIONS, BEGIN = "刷怪", "怪物-", "全勇士", "挑战开始"
CREW = re.compile(r"([^\x00-\x7f]+)(\d)([NE])")
RANK = {"N": "Normal", "E": "Elite"}
WHO = (("狙|狙击", "Vandal_WireRifle"), ("手枪", "Dreg_Pistol"), ("暴徒|枪兵", "Vandal_Rifle"), ("队长", "Captain_Rifle"), ("自爆", "Shank_Exploder"),
       ("飞机", "Shank_Pistol"), ("魔眼", "Servitor_Default"))  # part of a name -> enemy; the first that fits
NEAR, SAME = 4.0, 3.0  # metres: to the place where a challenge begins; between an example and the group that it is one of. Ours


@functools.lru_cache(None)
def dungeons():
    return {int(key) for key, data in combat.table("DungeonData").items()
            if data.get("dungeonType") == KIND and data.get("spaceno") == SPACE and data.get("startEvent")}


def scripts():
    """For DRGATE_LEVELS (enemies.py)."""
    return sorted({name for dungeon in dungeons() for name in missions.names(dungeon)})


@functools.lru_cache(None)
def role(dungeon):
    """Whose lesson it is, or None."""
    return next((data.get("roleID") for data in combat.table("TrainingLevelData").values() if dungeon in data.get("levelDungeons", [])), None)


def crew(name):
    """Who the name of a group says stands there: [prefabs], or None if it does not say it."""
    known, found = combat.table("BasePrefab/MonsterPrefab"), []
    said = CREW.findall(name)
    for word, number, rank in said:
        who = next((who for part, who in WHO if re.search(part, word)), None)
        kinds = [kind for kind in (f"Common_Fallen_{who}_{RANK[rank]}", f"Common_Fallen_{who}_Elite", f"Common_Fallen_{who}_Normal") if kind in known]
        if not kinds:
            return None
        found += kinds[:1] * int(number)
    return found if said else None


def numbers(name):
    """What a name is sorted by: its first number. A wave with a small letter ("W3a") comes after those with a big one."""
    number = re.search(r"\d+(?:\.\d+)?", CREW.sub("", name))
    return float(number[0]) if number else 99.0, bool(re.search(r"\d[a-z]", name)), name


@functools.lru_cache(None)
def story(dungeon):
    """The course of a lesson, as prologue.Prologue runs it, or [] if we have no level script of it."""
    things = missions.script(dungeon) if dungeon in dungeons() else {}
    placed = {key: tuple(missions.place(thing)) for key, thing in things.items() if missions.place(thing) and any(missions.place(thing))}
    name = {key: thing["Edit"].get("editName") or "" for key, thing in things.items()}
    folder = {key: name.get(thing["Edit"].get("parent"), "") for key, thing in things.items()}
    born = [key for key in placed if things[key]["Type"] == missions.BORN]
    if not born:
        return []

    def spot(key):
        return placed[key], math.radians(missions.turn(things, things[key]))

    start = spot(born[0])
    steps = [{"go": missions.GO, "at": start[0], "range": 30, "back": start}]
    fighters = [key for key in placed if things[key]["Type"] == "Monster" and not missions.EXTRAS.search(things[key]["PrefabID"])
                and "NPC" not in things[key]["PrefabID"]]
    groups = [key for key in placed if things[key]["Type"] == "BatchSpawn"]
    known = missions.cast(dungeon, things, groups, [], name)  # for those whose names do not say it

    def fight(crews):
        """One fight with these: [(kinds, key)]."""
        enemies = [enemy for kinds, key in crews for enemy in missions.stand(kinds, placed[key], missions.turn(things, things[key]))]
        return [{"fight": missions.FIGHT, "enemies": enemies}] if enemies else []

    # the practice, one folder after the other
    rooms = {}
    for key in fighters:
        if folder[key].startswith(PRACTICE) or folder[key] == "静止怪物":
            rooms.setdefault(folder[key], []).append(([things[key]["PrefabID"]], key))
    for _, room in sorted(rooms.items(), key=lambda one: numbers(one[0])):
        steps += fight(room)
    # the challenge
    begins = [key for key in placed if things[key]["Type"] == "InteractEntity" and BEGIN in name[key]]
    returns = sorted((key for key in placed if things[key]["Type"] == "RebornPoint"), key=lambda key: name[key])
    goal = placed[begins[0]] if begins else None
    waves = {}
    for key in groups:
        waves.setdefault(numbers(name[key])[:2], []).append((known.get(key, []) if crew(name[key]) is None else crew(name[key]), key))
    if goal:
        there = min(returns, key=lambda key: math.dist(placed[key], goal)) if returns else None
        if there and math.dist(placed[there], start[0]) > math.dist(goal, placed[there]):  # the platform out of the practice room
            steps.append({"go": missions.GO, "at": goal, "range": NEAR, "take": spot(there), "back": spot(there)})
        else:
            steps.append({"go": missions.GO, "at": goal, "range": NEAR})
    for _, wave in sorted(waves.items(), key=lambda one: one[0]):
        steps += fight(wave)
    lone = [([things[key]["PrefabID"]], key) for key in fighters if folder[key] == CHAMPIONS or folder[key] == WAVES
            and all(math.dist(placed[key], placed[group]) > SAME for group in groups)]
    steps += fight(lone)
    return steps if any("fight" in step for step in steps) else run(things, placed, name, steps, returns, spot)


def run(things, placed, name, steps, returns, spot):
    """The lesson without enemies: one jumps from one mark to the next."""
    marks = sorted((key for key in placed if things[key]["Type"] == "SpaceRadar" and re.fullmatch(r"雷达\d+", name[key])), key=lambda key: name[key])
    if not marks or not returns:
        return []
    first = spot(min(returns, key=lambda key: math.dist(placed[key], placed[marks[0]])))
    low = min(placed[key][1] for key in marks)
    return steps + [{"go": missions.GO, "at": placed[key], "range": 6, "floor": low - missions.FALL, **({"take": first, "back": first} if key == marks[0] else {})}
                    for key in marks]


@functools.lru_cache(None)
def lessons():
    """Lessons and trials listed in the Handbook with their own playable course."""
    return {dungeon: row for row in combat.table("TrainingLevelData").values()
            for dungeon in row.get("levelDungeons", []) if story(dungeon)}


def login(session):
    """He is told what he has finished: a set of bits has a call of its own."""
    for dungeon in session.avatar.get("lessons", []):
        tell(session, dungeon)


def tell(session, dungeon):
    session.entity_call("HandBook.BitsetAutoSyncFunc", "finishedTrainDungeons", dungeon, True, eid=session.avatar_id)


def category(row):
    """TrainingRewardData groups inferred from the lesson and trial lists."""
    return "4" if row.get("trial") else "2" if row.get("roleID") else "1"


def finished(session, dungeon):
    if dungeon not in dungeons():
        return
    done = session.avatar.setdefault("lessons", [])
    if dungeon not in done:
        done.append(dungeon)
        gate.DB.save()
        tell(session, dungeon)
    # A player with an older save can replay a lesson to collect missed milestones.
    lesson = lessons().get(dungeon)
    if not lesson:
        return
    group = category(lesson)
    milestones = combat.table("TrainingRewardData").get(group, {})
    count = sum(category(row) == group for place, row in lessons().items() if place in done)
    for key, row in sorted(milestones.items(), key=lambda pair: pair[1]["finishNum"]):
        if count < row["finishNum"]:
            break
        mark, reward = f"{group}/{key}", row.get("finishReward")
        if mark in session.avatar.get("lessonRewards", []) or not combat.table("RewardDetail").get(reward):
            continue
        # Give separately because consecutive thresholds can have the same reward ID.
        # The inventory is saved by give. Include the mark in that same save.
        session.avatar.setdefault("lessonRewards", []).append(mark)
        session.rewards.give(reward)


def begin(session, dungeon):
    if story(dungeon):
        session.set_props(session.avatar_id, {"Dungeon_dgNo": dungeon})
        session.enter_dungeon(dungeon, story(dungeon)[0]["back"])
    else:
        session.log(f"lesson {dungeon}: we have no level script of it in {os.path.basename(missions.LEVELS)} (tools/gamedata.py makes it)")
        session.entity_call("HandBook.StartTrainingFaild", eid=session.avatar_id)
