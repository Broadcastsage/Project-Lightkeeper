"""How hard an enemy is in a place (combat.rules), without the game: python -I tools/test_difficulty.py [TABLES]"""
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402


def check(name, got):
    simfight.check(name, float(bool(got)), 1.0)


def row(number):
    return {"Property": {"initMaxHpRatio": number}}


known = {"CombatSceneData": {"easy": {"monsterDifficulty": ["1"]}, "hard": {"monsterDifficulty": ["3"]}, "ranks": {"monsterDifficulty": ["1", "3"]}},
         "MonsterDifficultyConfigData": {"boss": {"1": row(0.5)}, "all": {"4": row(4.0), "1": row(1.0), "3": row(3.0)},
                                         "late": {"4": row(4.0), "2": row(2.0)}, "empty": {"3": {}, "1": row(1.0)}}}
real, combat.table = combat.table, lambda name: known.get(name, {})


def ratio(template, scene, tier=1):
    return combat.rules({"DifficultyTemplate": template, "numericTier": tier}, scene).get("Property", {}).get("initMaxHpRatio")


check("the level of the place", ratio("all", "hard") == 3.0 and ratio("all", "easy") == 1.0)
check("that of the rank", ratio("all", "ranks", 1) == 1.0 and ratio("all", "ranks", 6) == 3.0)
check("a boss with one level has it everywhere", ratio("boss", "hard", 6) == 0.5)
check("the lowest one if that of the place is missing", ratio("late", "hard") == 2.0)
check("a level without numbers is still that level", ratio("empty", "hard") is None)
check("an enemy without a row has none", ratio("nobody", "hard") is None and combat.rules({}, "hard") == {})
combat.table = real

for name, prefab in combat.table("BasePrefab/MonsterPrefab").items():
    if prefab.get("DifficultyTemplate") in combat.table("MonsterDifficultyConfigData"):
        if not all(combat.rules(prefab, scene) for scene in combat.table("CombatSceneData")):
            check(name + " has its numbers in every place", False)
            break
else:
    check("every enemy with a row has its numbers in every place", True)
check("the second stage of M10 can be won", combat.health("M10_Cabal_Centurion_BFG_Boss_Stage2", "default", 60) <= combat.health("M10_Cabal_Centurion_BFG_Boss", "default", 60))
prefabs = combat.table("BasePrefab/MonsterPrefab")
check("the gentler ones hit as others of their rank", all(combat.strength(prefabs[name], "default", 60) == combat.strength(
    {"numericTier": prefabs[name].get("numericTier", 1)}, "default", 60) for name in combat.GENTLER))
simfight.done()
