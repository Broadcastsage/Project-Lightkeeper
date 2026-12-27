"""Osiris (113), who was never finished. The client has no character, relic or first skills of the later design for him (1841, 1848, 171), so he takes the
place of Tan-2, only with DRGATE_OSIRIS=1. What it does have is an older set of his skills, and the blows of his Super:
- 799 (Q), 823 (V) and 812 (the Super) in SkillLite/SkillInfo;
- the form 100 in SkillLiteTransformData, with 2203, 2204, 2207 and 2208. Its own Super, 171, is gone: 812 begins it here."""
import os

import combat

HOST = "h104"
MELEE, PHOENIX, DASH, SUPER, FORM = 120001, 799, 823, 812, "100"
PLACES = {MELEE: "activeSkill_3", PHOENIX: "activeSkill_1", DASH: "activeSkill_2", SUPER: "superAbility"}


def here(role):
    """Is this Osiris, and does this copy of the game have his skills?"""
    known = combat.table("SkillLite/SkillInfo")
    return role == HOST and os.environ.get("DRGATE_OSIRIS") == "1" and all(str(skill) in known for skill in PLACES)


def form():
    """What his Super makes of him."""
    return combat.table("SkillLiteTransformData").get("Data", {}).get(FORM)
