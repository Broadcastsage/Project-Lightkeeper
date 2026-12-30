"""Audit direct stomp and grenade assignments. python -I tools/boss_skills.py [TABLES]"""
import collections
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from simfight import gate
import combat


def audit():
    counts = collections.Counter()
    for name, row in sorted(combat.table("BasePrefab/MonsterPrefab").items()):
        if "Boss" not in name:
            continue
        attacks, shots = combat.named(name)
        for field in ("stampSkillID", "grenadeSkillID"):
            skill = row.get("Skill", {}).get(field)
            if not skill:
                continue
            path = os.path.join(gate.TABLES, "SunshineData", "MonsterSkillData", skill + ".json")
            assigned = skill in attacks or skill in shots
            present = os.path.isfile(path) and bool(combat.table("SunshineData/MonsterSkillData/" + skill))
            state = "assigned" if assigned else "unused"
            data = "prepared" if present else "missing"
            counts[field, state, data] += 1
            print(field, state, data, name, skill)
    for key, count in sorted(counts.items()):
        print(*key, count)


if __name__ == "__main__":
    audit()
