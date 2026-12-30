"""The great sword at the end of the mission M11 (dungeon 604601). Nobody has recorded it.
From the client: it is one enemy in four stages (missions.staged), and its model has three combat states (MonsterCombatStateData, "other",
"M11_machete"): "default", in which it is invisible, "visible", and "mergeFinish", when it is assembled. Without them there is nothing to see and
nothing to hit, and the mission cannot be finished.
Ours: when they come."""
SWORD = "M11_Cabal_Gladiator_Cleaver_Boss_"  # and the letter of its stage
LOOKS = (0.1, "visible"), (2.5, "mergeFinish")  # seconds after it has come


def story(plan, things):
    """The course of the mission (missions.plan)."""
    return [{**step, "looks": LOOKS} if any(enemy[0].startswith(SWORD) for enemy in step.get("enemies", ())[:1]) else step for step in plan]
