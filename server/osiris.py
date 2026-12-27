"""Osiris (113), who was never finished, as a character of his own next to Tan-2; only with DRGATE_OSIRIS=1.

The client still has how his skills work (Data.SkillLite.SkillCls.Skill113, with SkillSpell113 and Buff113), his weapon (relic113, which
looks like Tan-2's) and what his Super makes of him (form 100 in SkillLiteTransformData). What it has no rows for in its tables is the
character, his relic and most of his skills. An older set of them (799, 823, 812) still has rows, but not how they work.

Burn (1841) and Seal (1848) are only a gesture: what they do comes from a second skill, as a phoenix (1842, 1849) or from his reflection
(1845, 1851). How the live server offered that choice is not known, so here the phoenixes are on the two buttons.

So the rows are made here, from those of Tan-2 (h104, a Solar Warlock too) and of the older skills. Buttons, energy and icons are what the
classes of the skills say; the recharge times are those of the older ones. His body, voice, talents and pictures are still Tan-2's.
Both sides need the same rows: the server gets them with its tables (add), the client through its own way to correct its data
(hotfix.rows)."""
import os

ROLE, LIKE = "h113", "h104"
NAME = "Osiris"  # not one of the client's texts: it shows a text that it does not know as it is

# What his spells cost an enemy. A GUESS: the game has no numbers for him, so these are those of like attacks of others, which also makes
# them grow with the level. The phoenix hits again and again, so it has a small one
HURTS = {982: "@308_a2_03",  # the phoenix of Burn: like Wolf's Flames
         1177: "@308_s1_04", 1178: "@308_s1_04",  # the sword in the Super, all around and straight ahead: like a blow of Wolf's
         1250: "@105_s1_02"}  # the dive in the Super: like Attal's Arc Light
# What his skills give him back. A GUESS as well: the class of Seal's phoenix names a healing effect, but the client asks for nothing; as much as Attal's
HEALS = {1849: "@105_a2_02"}


# CharacterUtil reads these fields from SkillInfo for the short and expanded descriptions.
SKILL_TEXT = {
    1841: ("Begin the Burn gesture.",
           "A setup gesture for Burn: Phoenix or Burn: Reflection. The local loadout casts Burn: Phoenix directly."),
    1842: ("Send out a Solar phoenix that repeatedly damages nearby enemies.",
           "The phoenix deals repeated Solar damage to enemies near it. Damage scales with the ability level using local balance values."),
    1845: ("Alternate follow-up to Burn.",
           "This Reflection variant is experimental and unavailable from the current loadout. Its combat effect has not been verified."),
    1848: ("Begin the Seal gesture.",
           "A setup gesture for Seal: Phoenix or Seal: Reflection. The local loadout casts Seal: Phoenix directly."),
    1849: ("Summon a phoenix and restore your health.",
           "Restores your own health on cast, up to your maximum HP. The local base heal is 240 HP at ability level 1 and increases with level."),
    1851: ("Alternate follow-up to Seal.",
           "This Reflection variant is experimental and unavailable from the current loadout. Its combat effect has not been verified."),
    171: ("Wield a Solar sword and hover for up to 30 seconds.",
          "While transformed, fire to slash with the Solar sword. The first ability becomes a dash. The second becomes a dive that deals damage around the landing point."),
}


def skill(number, name, fire, button, icon, **more):
    short, detail = SKILL_TEXT[number]
    return number, {"tipDesc": short, "detailedDesc": detail, "SkillID": number, "SkillName": name, "tipTitle": name, "FireType": fire, "buttonEnum": button, "IconList": [icon],
                    "maxEnergy": 100, "useEnergy": 100, **more}


# table -> (the row it is like, its own key, what is different). The names of the skills are ours, after those in their classes
ROWS = {
    "SkillLite/SkillInfo": [(like, *skill(*conf)) for like, *conf in (
        (799, 1841, "Burn", 51, 10, "104c1"), (799, 1842, "Burn: Phoenix", 52, 10, "103b1"), (799, 1845, "Burn: Reflection", 53, -1, "308a1_special"),
        (823, 1848, "Seal", 50, 9, "206n4"), (823, 1849, "Seal: Phoenix", 54, 9, "101a2"), (823, 1851, "Seal: Reflection", 55, -1, "102"))]
    + [(812, *skill(171, "Phoenix Strike", 3, 12, "105s1", SkillType=3))],
    "RoleData": [(LIKE, ROLE, {
        "roleId": ROLE, "reliquary": 113, "name": NAME, "sortName": NAME,
        "roleItem": None, "constellationItem": None})],  # these items are Tan-2's; the client also looks for the role of an item
    "ReliquaryData": [(104, 113, {
        "reliquaryID": 113, "weaponID": "relic113", "modelIDList": ["relic113"], "skillPairDict": [],
        "activeSkill_1": ["1842"], "activeSkill_2": ["1849"], "activeSkill_3": ["120001"],
        "superAbility": "171"})],
    "RoleReliquaryCfgData": [(104, 113, {"id": 113})]}


def on():
    return os.environ.get("DRGATE_OSIRIS") == "1"


def add(name, table):
    """His rows in one of the server's tables (gate.game_table), where the keys are texts."""
    for like, key, row in ROWS.get(name, ()) if on() else ():
        if str(like) in table:
            table[str(key)] = {**table[str(like)], **row}
    return table
