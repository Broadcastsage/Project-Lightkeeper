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


def skill(number, name, fire, button, icon, **more):
    return number, {"SkillID": number, "SkillName": name, "tipTitle": name, "FireType": fire, "buttonEnum": button, "IconList": [icon],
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
