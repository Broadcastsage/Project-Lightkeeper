"""The great sword at the end of the mission M11 (dungeon 604601). Nobody has recorded it.
From the client: it is one enemy in four stages (missions.staged), and its model has three combat states (MonsterCombatStateData, "other",
"M11_machete"): "default", in which it is invisible, "visible", with its pieces apart, and "mergeFinish", when it is one blade. It has no body to
hit, only 17 pieces (MonsterWeakSpotData), and a piece can only be hit while it is open: all of them begin shut. They are in the groups
"M11_Machete_S1" to "S3", and the AI of the stages is called S1 to S4. Without all that there is nothing to see and nothing to hit, and the
mission cannot be finished.
Ours: when the states come, that a stage opens the group of its number, and that the last one, which has none, opens them all."""
import combat

SWORD = "M11_Cabal_Gladiator_Cleaver_Boss_"  # and the letter of its stage
GROUPS = {"A": "M11_Machete_S1", "B": "M11_Machete_S2", "C": "M11_Machete_S3"}
LOOKS = (0.1, "visible"), (2.5, "mergeFinish")  # seconds after it has come
OPENS = 3.0


def pieces(prefab_id):
    """Those that can be hit in this stage."""
    group = GROUPS.get(prefab_id[-1])
    return [name for name, spot in combat.weak_spots(prefab_id).items() if group in (None, spot.get("group"))]


def story(plan, things):
    """The course of the mission (missions.plan)."""
    return [{**step, "looks": LOOKS, "opens": (OPENS, pieces(step["enemies"][0][0]))}
            if any(enemy[0].startswith(SWORD) for enemy in step.get("enemies", ())[:1]) else step for step in plan]
