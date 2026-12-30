"""Osiris (113), who was never finished, as a character of his own next to Tan-2; only with DRGATE_OSIRIS=1.

The client still has how his skills work (Data.SkillLite.SkillCls.Skill113, with SkillSpell113 and Buff113), his weapon (relic113, which
looks like Tan-2's) and what his Super makes of him (form 100 in SkillLiteTransformData). What it has no rows for in its tables is the
character, his relic and most of his skills. An older set of them (799, 823, 812) still has rows, but not how they work.

Burn (1841) and Seal (1848) are only a gesture: after it the two buttons offer how it goes on, as a phoenix (1842, 1849) or from his
reflection (1845, 1851). When that is offered and what it does is in osiris_fight.py.

So the rows are made here, from those of Tan-2 (h104, a Solar Warlock too), of Tariq's passive skill, which fills up as well, and of the older
skills. Buttons, energy and icons are what the classes of the skills say. His voice, talents and pictures are still Tan-2's,
except for the pictures that the player has for him (PORTRAIT).
Both sides need the same rows: the server gets them with its tables (add), the client through its own way to correct its data
(hotfix.rows)."""
import asyncio
import functools
import json
import os
import time

ROLE, LIKE = "h113", "h104"
CARD, ITEM = 10300, 13010300  # far from the numbers of the game
SELF, CRYSTAL, CONDENSATE = 4300113, 4310113, 4320113  # what the draws give for him: himself, his Light Crystal, and what Ascend takes
SAGIRA, SHELL = 6110113, "g1113"  # his Ghost: what he wears for it, and how it looks
NAME = "Osiris"  # not one of the client's texts: it shows a text that it does not know as it is
LINEAR = "aw05c01"  # the common linear fusion rifle, which Attal begins with as well
KEPT = "level", "exp", "enhanceLevel", "gotTime", "isFocus", "isNew"  # what the rifle keeps that he begins with (rearm)
RELIC = "Phoenix Bracers"  # OURS: his relic is what glows on his arms, the sword of his Super comes from it

# What the spells of his Super cost an enemy. A GUESS: the game has no numbers for him, so these are those of like attacks of others, which also
# makes them grow with the level. What his abilities do is in osiris_fight.py
HURTS = {1177: "@308_s1_04", 1178: "@308_s1_04",  # the sword, all around and straight ahead: like a blow of Wolf's
         1181: "@308_a1_04",  # the bigger blow after two of them: like Wolf's strike
         1250: "@105_s1_02"}  # the dive: like Attal's Arc Light

# The short and the long text of each skill (tipDesc and detailedDesc, which CharacterUtil reads). The game has none for him: they are ours
TEXTS = {
    1841: ("Prepare an attack: a phoenix or a weak point.",
           "Then choose within 10 seconds. First ability: a phoenix that returns to its enemies and grows. Second ability: an enemy gets a weak "
           "point; hits on it deal more damage. The one you used last also decides what Phoenix Strike is. Each choice costs 40 Solar energy."),
    1842: ("Send out a phoenix that returns to its enemies.",
           "It burns for 5 seconds from its first hit and deals 10% more damage with each of them. A kill keeps it for 1 second more, a precise shot "
           "for 0.5, or 1.5 with a linear fusion rifle, up to 10 seconds."),
    1845: ("Give an enemy a weak point.", "It lasts for 6 seconds or 6 hits. Each hit on it deals more damage and counts as precise. Every third one is an Overload: it deals half "
           "of what the last three did once more."),
    1848: ("Prepare support: healing or a guarding field.",
           "Then choose within 10 seconds. First ability: health for 7 seconds, longer with precise hits. Second ability: a field that strikes and "
           "slows up to 3 enemies who come within 5 metres. Each choice costs 40 Solar energy."),
    1849: ("Restore health for 7 seconds.", "Precise hits restore more and make it last longer, up to 15 seconds."),
    1851: ("A field that strikes who comes near.",
           "For 7 seconds it strikes and slows up to 3 enemies within 5 metres, and weakens the hits that you take."),
    171: ("Rise into the air with a sword of Solar Light, or with your gun.",
          "Your bracers forge a sword for up to 30 seconds. Fire to strike with it; while your phoenix flies, it is in each blow, too. The first "
          "ability is a dash, the second a dive that hurts everyone around the place where you land. Within 8 seconds after Burn: Reflection it is "
          "the Eye of Horus instead: for 10 seconds you hover with your own weapon, which reloads itself. Weak points do not pass, and a shot "
          "anywhere hits them. The first ability is a dash, the second sends out a Fire Ring, once: it burns and slows who is in it, and your "
          "shots deal 10% more damage to them."),
    813: ("Your abilities share 200 Solar energy.",
          "A choice after Burn or Seal costs 40. It comes back by itself, and faster with weapon hits, most of all with precise ones."),
    824: ("Your abilities strengthen your next shots.",
          "Each choice after Burn or Seal gives 3 stacks, up to 10. A weapon hit uses one to send a small phoenix after it. Each step makes that stronger."),
    902: ("Burn and Seal weaken the hits that you take.", "For 2 seconds after Burn or Seal you take 10% less damage."),
    904: ("Burn and Seal strengthen precise shots.", "Each Burn or Seal makes your precise shots 2% stronger for 10 seconds, up to 10 times."),
    912: ("Enemies who fall with a weak point give Solar energy.",
          "When an enemy falls while he has the weak point of Burn: Reflection, you get 20 Solar energy back."),
    113001: ("Burn: Phoenix deals more damage.", "Burn: Phoenix deals 25% more damage."),
    113002: ("Going from Burn to Seal, or back, gives Solar energy.",
             "A choice after Seal within 10 seconds of one after Burn gives 15 Solar energy back, and the other way around."),
    113003: ("The weak point of Burn: Reflection is weaker still.", "The weak point lasts 2 seconds longer, and hits on it deal 30% more damage."),
    113004: ("The field of Seal: Reflection heals you.", "Each enemy that the field strikes restores some of your health. It grows with the level of Seal."),
    113005: ("Phoenix Strike lasts longer with each enemy who falls to it.",
             "Each enemy whom you defeat with Phoenix Strike makes it 5% longer, up to 40% for one use."),
    113006: ("You rise again instead of falling, and an echo follows Phoenix Strike.",
             "A hit that would defeat you leaves you with 30% of your health instead, fills your Solar energy and heals you like Seal: Phoenix. "
             "Once every 120 seconds. When Phoenix Strike ends, an echo repeats your attacks of its last 4 seconds with half their damage."),
    113007: ("For 6 seconds after a choice you deal more damage.",
             "For 6 seconds after a choice of Burn or Seal, all damage you deal is raised by 8%, 10%, 13%, 16% or 20%, more with each step."),
}
TALENTS = {113001: "Tireless Wings", 113002: "Many Paths", 113003: "Foreseen", 113004: "Sunlit Ward", 113005: "Dawn Without End",
           113006: "Rebirth"}  # numbers that no skill of the game has. The game has no talents for him: these are OURS
ASCEND = 113007
# He has a Light Crystal for each of these team levels, so that nobody needs luck in the draws for his talents. Those from the draws come on top
CRYSTALS = 10, 20, 30, 40, 50, 60


def skill(number, name, image, **more):
    short, detail = TEXTS[number]
    return number, {"tipDesc": short, "detailedDesc": detail, "SkillID": number, "SkillName": name, "tipTitle": name, "IconList": [image], **more}


def ability(number, name, fire, button, icon):
    """All six show the same Solar energy, as much as one of them needs."""
    return skill(number, name, icon, FireType=fire, buttonEnum=button, maxEnergy=40, useEnergy=40, cd=8)  # cd: only shown, how long 40 of it take to come back


def passive(number, name, icon, **more):
    return skill(number, name, icon, icon=icon, TEXT_TOKEN={}, ALL_TEXT_TOKEN={}, tipsTitleID=None, **more)  # numbers in the texts, and the title, of the other


# table -> (the row it is like, its own key, what is different). The names of the skills are ours, after those in their classes
ROWS = {
    "SkillLite/SkillInfo": [(like, *ability(*conf)) for like, *conf in (
        (799, 1841, "Burn", 51, 10, "308p2"), (799, 1842, "Burn: Phoenix", 52, 0, "103b1"), (799, 1845, "Burn: Reflection", 53, 0, "308a1_special"),
        (823, 1848, "Seal", 50, 9, "206n4"), (823, 1849, "Seal: Phoenix", 54, 0, "101a2"), (823, 1851, "Seal: Reflection", 55, 0, "102"))]
    + [(812, *skill(171, "Phoenix Strike", "105s1", FireType=3, buttonEnum=12, SkillType=3, maxEnergy=100, useEnergy=100)),
       (445, *passive(813, "Solar Projection", "104b1", maxEnergy=200)), (2828, *passive(824, "Reckoning", "104n5", maxEnergy=100)),
       (1976, *passive(902, "Forbidden Words", "104n6")), (1862, *passive(904, "Master's Wisdom", "104c3")),
       (1974, *passive(912, "Sagira's Echo", "104n6")), (2524, *passive(ASCEND, "Ascend", "104n6"))]
    + [(1975, *passive(number, name, "104n6")) for number, name in TALENTS.items()],
    "SkillLiteParamData": [("303_prime_1", "113_prime_1", {"paramID": "113_prime_1", "skillID": ASCEND})],  # how much his Ascend brings: as for Jaren
    "RoleData": [(LIKE, ROLE, {
        "roleId": ROLE, "reliquary": 113, "name": NAME, "sortName": NAME,
        "fightMontage": None,  # how Tan-2 comes in on the character screen: her beams and her camera, with a stage that is dark at times
        "avatarFrameNum": None, "avatarFrameNumEx": None,  # her moving portrait, which the sixth talent brings
        "roleItem": SELF, "constellationItem": CRYSTAL, "ghostID": SAGIRA,
        # Tan-2's scout rifle stays, but in the place of her sniper rifle he has a linear fusion rifle (GunTypeData 5): ours
        "Slot2Weapon": LINEAR, "Slot2Weapon2": LINEAR, "heavySlotGunType": [5]})],
    # Sagira. The game has her as somebody to talk to (n368, "the Ghost of Osiris"), but not as the Ghost of a character: so she is that of Ikora
    # (the same eye and the same lights) with her own shell
    "BaseModel": [("g1028", SHELL, {"charID": SHELL, "name": "Sagira",
                                    "modelFile": ["char/ghost/g_sagira_shell_lv1/g_sagira_shell_lv1", "char/ghost/g_commoneye_lv0"]}),
                  # his relic, which is Tan-2's sword: on his back it is too small to see, without its glow. In his hand the client gives it its size
                  ("relic113", "relic113", {"carryScale": 0.001, "idleEffectIDDict": {}})],
    "DressData": [(6110028, SAGIRA, {"itemID": SAGIRA, "ghostID": SHELL, "roleId": [ROLE]})],
    "RoleFragmentData": [(4320006, CONDENSATE, {"fragmentId": CONDENSATE, "roleId": ROLE})],
    "ReliquaryData": [(104, 113, {
        "reliquaryID": 113, "name": RELIC, "getDesc": RELIC, "weaponID": "relic113", "modelIDList": ["relic113"], "skillPairDict": [],
        "activeSkill_1": ["1841", "1842", "1845"], "activeSkill_2": ["1848", "1849", "1851"], "activeSkill_3": ["120001"],
        "superAbility": "171", "passiveSkill": ["813"], **{f"passive2_{step}": ["824"] for step in range(1, 6)},
        "speciality_1": "902", "speciality_2": "904", "speciality_3": "912",
        # What Tan-2 has besides: it is all about her two stances, which he does not have
        **{f"talent_{n}": str(number) for n, number in enumerate(TALENTS, 1)}, "passivePrimeSkill": [str(ASCEND)],
        **{f"halo_{n}": None for n in range(7)}, "haloTargetID": None})],
    "RoleReliquaryCfgData": [(104, 113, {"id": 113})],
    # His card in Shadowshaper Duels (docs/duels.md), like that of Tan-2. What it does is OURS: a little less Power than like cards of others
    "DestinyCardData": [(10102, CARD, {
        "id": CARD, "itemID": ITEM, "name": NAME, "desc": "When played, deals 3 damage to an enemy card and gives 1 Power to the other cards in its row.",
        "bgDesc": "The greatest Warlock of his age, exiled for his questions.", "affixList": [1], "logicAffixList": [1], "faceList": [], "cost": 5,
        "initHP": 6, "score": 3, "inDeckColor": "4a2a16", "unlockSeason": 0, "effectList": ["Attack", "Heal"],
        "effectArgsList": [{"calValue": "@damage", "target": "choseOne"}, {"calValue": "@heal", "target": "sameLine"}, {}],
        "effectStateList": [100, 100, -1], "effectTimesList": [-1, -1, -1], "valParams": {"damage": 3, "heal": 1}})],
    "ItemData": [
        (6110028, SAGIRA, {"itemID": SAGIRA, "name": "Sagira", "desc": "The Ghost of Osiris.", "bitSetIndex": 0}),
        (4300006, SELF, {"itemID": SELF, "clsParam": {"roleID": ROLE}, "name": NAME, "desc": "The greatest Warlock of his age.", "accessData2": [],
                         "bitSetIndex": 0}),
        (4310006, CRYSTAL, {"itemID": CRYSTAL, "clsParam": {"roleID": ROLE}, "name": "Light Crystal: Osiris",
                            "desc": "Opens a talent of Osiris.", "accessData2": [], "bitSetIndex": 0}),
        (4320006, CONDENSATE, {"itemID": CONDENSATE, "name": "Condensate: Osiris", "desc": "For Ascend of Osiris.", "accessData2": [],
                               "icon": "item_fragment_weizhi", "bitSetIndex": 0}),
        (13010002, ITEM, {
        "itemID": ITEM, "clsParam": {"cardID": CARD}, "name": NAME, "desc": "A card for Shadowshaper Duels.", "accessData2": [], "bitSetIndex": 0})]}


# Pictures that nothing in the game shows any more. The loader puts his portrait into them if the player has one (loader/src/portrait.c)
PORTRAIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runtime", "osiris", "portrait.dat")
PICTURES = {"newRoleIcon": "role_head_centurion", "newRoleIconN": "role_h403", "roleIcon": "role_h402", "gachaImage": "bg_et_cs_wp_share",
            "roleBodyImg": "cloth_yx_h303_t1_0001_xl", "roleCardPortrait": "card_l_Donovan17", "rolePortrait": "bg_event_reappearday_book01",
            "img_card": "bg_clan_create_flag", "driftbottleIcon": "bg_event_roletopic_yx_h312", "energySquadIconNew": "bg_event_roletopic_yx_h312"}
CARD_PICTURE = "card_Ata"
DRAW_PICTURES = {"GetOptionalRoleAvatar": "icon_battlepass_advanced", "GetOptionalRoleTabImg": "bg_event_tab09"}  # by who asks for it in GachaUtil
SMALL = "icon_creation_305"  # in the place of the name of the first one and "_xs", see hotfix.osiris_small_picture
# His moving portrait, which the sixth talent brings: all its pictures are in this one, line after line (hotfix.osiris_moving_picture)
MOVING, FRAMES, IN_A_LINE, CELL, BORDER = "card_l_Pandora7", 90, 9, 164, 2


# His mark on an enemy with the weak point. The client gives that point an effect of his own (Buff2711), but its row leads to the purple star of
# Umeko. This one is a plain picture that nothing in the game uses, and the loader puts the player's into it (loader/src/portrait.c).
MARK = os.path.join(os.path.dirname(PORTRAIT), "mark.dat")
MARK_EFFECT, MARK_LOOKS, MARK_SIZE = "e113a1_weakness", ["Effect/Effect_raid/raid1/item/Raid1_UI_plane01"], 0.8

# His signature on the page where he ascends, also from the player. Without it that place is empty: the client would show a white square.
SIGNATURE = os.path.join(os.path.dirname(PORTRAIT), "signature.dat")
SIGNATURE_PICTURE = "img_tower_icon_bg_FeatheredArrowDamageIncrease_06"


def rows():
    """ROWS, with his own pictures and his mark if they are there."""
    known = pictured()
    if os.path.isfile(MARK):
        known = {**known, "BaseModel": [*known.get("BaseModel", ()), (MARK_EFFECT, MARK_EFFECT, {
            "modelFile": MARK_LOOKS, "fpsModelFile": MARK_LOOKS, "s": [MARK_SIZE] * 3})]}
    return known


# His texts in the other languages of the game, from the mod: {language: {the English text of ROWS: how it is there}}. The names are those of the
# client's files (LANG_2_NAME in Public.Localize), the numbers its LanguageEnum. It has more, but only lets one choose these (SUPPERT_LANGUAGE_SET).
TRANSLATED = os.path.join(os.path.dirname(PORTRAIT), "texts.json")
LANGUAGES = {"cn": 1, "hk": 2, "en": 3, "ja": 4, "es_la": 9}
SHOWN = "name", "desc", "bgDesc", "getDesc", "SkillName", "tipTitle", "tipDesc", "detailedDesc"  # what of a row the player reads
LONGEST = 2000


def english():
    """Every text of his that the player reads."""
    return {row[name] for rows in ROWS.values() for _, _, row in rows for name in SHOWN if isinstance(row.get(name), str)}


def texts():
    """{number of the language: {English text: translation}}. Only texts of his: a mod changes no others. Without the file he stays English."""
    try:
        with open(TRANSLATED, encoding="utf-8") as file:
            said = json.load(file)
    except (OSError, ValueError, RecursionError):
        return {}
    ours = english()
    return {LANGUAGES[language]: known for language, more in (said.items() if isinstance(said, dict) else ()) if language in LANGUAGES and isinstance(more, dict)
            if (known := {text: new for text, new in more.items() if text in ours and isinstance(new, str) and 0 < len(new) <= LONGEST})}


def pictured():
    if not has_pictures():
        return ROWS
    shown = {"RoleData": {**PICTURES, "avatarFrameNum": FRAMES}, "DestinyCardData": {"icon": CARD_PICTURE}}
    return {**ROWS, **{name: [(like, key, {**row, **more}) for like, key, row in ROWS[name]] for name, more in shown.items()}}


def has_pictures():
    return os.path.isfile(PORTRAIT)


def for_client(table):
    """rows(), and the draws where he can be chosen. table: gate.game_table"""
    return {**rows(), "GachaPoolData": [(int(pool), int(pool), {"optionalRoleList": data["optionalRoleList"]})
                                        for pool, data in table("GachaPoolData").items() if ROLE in data.get("optionalRoleList", ())]}


def rearm(avatar, gear):
    """For a save from the time when he had Tan-2's sniper rifle (Rewards.props). The rifle he began with is saved once something about it has
    changed: it becomes the weapon that he begins with now, as good as it was, without its mods. Another one goes back into the bag.
    gear: the weapons that every character begins with (gate.loadout)."""
    import gate  # which imports this module
    if not on():
        return
    saved, roles, guns = avatar.get("weapons", {}), gate.game_table("RoleData"), gate.game_table("WeaponData")
    his = {uid: weapon for uid, weapon in gear.items() if uid[:-2].endswith(ROLE)}  # its last two letters are w1 or w2
    for uid, weapon in his.items():
        if uid in saved and saved[uid]["weaponID"] != weapon["weaponID"]:
            saved[uid] = {**weapon, **{name: saved[uid][name] for name in KEPT if name in saved[uid]}}
            for mod in avatar.get("mods", {}).values():
                mod["usingWeapon"] = [gun for gun in mod.get("usingWeapon", ()) if gun != uid]
    for role, equips in avatar.get("equips", {}).items():
        for slot, uid in [*equips.items()]:
            weapon = saved.get(uid) or gear.get(uid)
            if weapon and (role == ROLE or uid in his) and role in roles and guns.get(weapon["weaponID"], {}).get("gunType") not in (
                    *roles[role].get("primarySlotGunType", ()), *roles[role].get("heavySlotGunType", ())):
                del equips[slot]  # so it is again the one that this character began with, also if that has been dismantled
                avatar["gone"] = [thing for thing in avatar.get("gone", [])
                                  if not (thing in gear and thing[:-2].endswith(role) and gate.weapon_slot(gear[thing]["weaponID"]) == slot)]


def on():
    return os.environ.get("DRGATE_OSIRIS") == "1"


def add(name, table):
    """His rows in one of the server's tables (gate.game_table), where the keys are texts."""
    for like, key, row in rows().get(name, ()) if on() else ():
        if str(like) in table:
            table[str(key)] = {**table[str(like)], **row}
    if name == "GachaPoolData" and on():
        for pool, data in table.items():
            if data.get("isOptional") and ROLE not in data.get("optionalRoleList", [ROLE]):  # where the player says who it is
                table[pool] = {**data, "optionalRoleList": [*data["optionalRoleList"], ROLE]}
    return table


@functools.cache
def peaceful(spaceno):
    """Whether nobody fights in this space, as in Haven."""
    import gate  # which imports this module
    return bool(gate.game_table("SpaceData").get(str(spaceno), {}).get("NonCombatArea"))


def helmet(session):
    """Where Osiris is without his helmet, as the client has it for all: "-bare" in the world, which is only a matter of the space
    (AvatarHeadComponent.InitIsWearHelmet), and "-menu" on the character screen, where it is that of the button
    (cs_Dress__SetHelmetShowFlag in relics.py)."""
    shown = session.avatar.get("roles", {}).get(ROLE, {}).get("showHelmet", True)
    return ("-bare" if peaceful(session.spaceno) else "") + ("" if shown else "-menu")


async def who_plays(was, wait=5):
    """gate.who_plays for the loader (own_body.c), with helmet() behind it: "h113-bare"."""
    import gate
    end = time.monotonic() + wait
    while True:
        role = await gate.who_plays(None, 0)
        there = [s for s in gate.GateUdp.here.sessions.values() if not s.over and getattr(s, "avatar", None) and s.characters.role == role] if role else []
        if there:
            role += helmet(there[-1])
        if role != was or time.monotonic() > end:
            return role
        await asyncio.sleep(0.1)
