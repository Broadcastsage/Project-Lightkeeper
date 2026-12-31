"""What the player owns, and the rewards that add to it.

The client has all the tables of the rewards, because it shows previews of them (runtime/tables, tools/tables.py):
- DestBoxRewardData: which reward a chest or butterfly gives (entityRewardIndex in OfflineTreasureBoxData);
- RewardDetail: the drops of a reward. dropID is an item, or a list in RewardDrop from which one is picked at a
  time; dropWeight says how many; LV is the gear level of an artifact;
- RewardControlData: how often a player can have a reward, on one day or at all;
- ItemData, ItemTypeData, ItemClassData: what an item is, and in which bag it lies;
- RoleTeamLevelData: the team XP that a level takes;
- Artifact..., WeaponModule..., PerkDropData: what artifacts, weapon mods and weapons can be like, and what an
  artifact is worth;
- CombatSceneData: what the enemies of a place leave behind (rewardDrop).

Most things are only a number: {item: how many}. Weapons, artifacts and weapon mods are records, each with an id of
its own (uid). The character in the database keeps them. The client gets them as properties, and shows what has been
added when it gets Item.OnReceiveItems."""
import asyncio
import collections
import functools
import math
import random
import time

import anomaly
import archive
import artifacts
import blessing
import bulwark
import combat
import emanare
import enchant
import gate
import legacy
import leviathan
import missions
import osiris
import playercard
import reputation
import trove

BAGS = {20: "bagCurrency", 40: "bagGrowMaterial", 50: "bagConsumeItem", 80: "bagPropTask", 110: "bagSticker", 120: "bagRoleFragment"}  # UConst.BackpackStruct
WALLET = "glimmer", "primaryCurrency", "secondaryCurrency"  # UConst.ItemClass.CURRENCY_ITEM: Glimmer, Lumia Leaf, Silver
TEAM_XP = "teamLevelExp"
TRAINING = "trainingScore"  # New Light XP, for the Handbook
REPUTATION = "bountyExp"  # for the bounties
SEASON_XP = "seasonExpS4"
PASS_XP = "battlePassExp"
ROD = "fishRod"
WEAPON, ARTIFACT, MOD, GEM, STONE = 30, 70, 100, 130, 140  # bags with records: the name in the database, the property, UConst.SendItemType
RECORDS = {WEAPON: ("weapons", "Backpack_weaponData", "bagWeapon", 2),
           ARTIFACT: ("artifacts", "Backpack_artifactFragmentData", "bagArtifact", 3),
           MOD: ("mods", "Backpack_weaponModuleData", "bagModule", 7),
           GEM: ("gems", "Backpack_gemData", "bagGem", 9),  # of Emanare
           STONE: ("stones", "ReliquaryEnchantment_enchantEssenceBag", "bagEnchant", None)}  # of Relic Enchantment; shown like any other item
BAG_OTHER = 1  # UConst.SendItemType of everything else
# Engrams for weapons and artifacts of a certain gear level. In their bag they are called item_level (as in a recording), and LEVELS tells the
# client which levels came
ENGRAM, LEVELS = 90, 1002
BEFORE_SEASON = 8  # the highest reward level before those of the season
LEAF = 2200001  # the Lumia Leaf
LUMIA = {8: 60, 7: 30}  # ActivityRuleData.gameplayType, strikes and Morgran's Prey: so many leaves for each run. Ours
TIMES = {2: ("double", 5000002), 3: ("third", 5000005)}  # rewards so many times: the flag in GameplayRewardData, and what it costs, one each
ENERGY = "Energy_Reward_"  # and what an activity costs (cost): XP and Glimmer that it gives on top (ConstData.FOCUS__EXTRA_REWARD)
# What the screen at the end of a run lists (Dungeon_rewardInfo): the names of its two parts as in a recording, and of what is in them
RUN, COST = "Strike_Normal", "Focus_reward"
LISTS = {BAG_OTHER: "itemDict", 2: "equipData", 3: "artifactData", 7: "moduleData"}
# The classes of the engrams from which one takes what one likes: in the inventory, and at Bazinet's in Haven, only weapons that one has had
CHOICE, DECRYPTION = "equipLvCrystalChoose", "equipLvCrystalDecode"
CRYSTAL = "talentItem"  # the class of the Light Crystals; the Talent Tree looks for them in a property of its own
# What the player has once: the class of the item, and the property that says since when (as in a recording)
WARDROBE = {"dressGhost": "Dress_ghostBag", "dressVehicle": "Dress_vehicleBag", "dressRelic": "Dress_reliquarySkinBag",
            "dressHelmet": "Dress_helmetBag", "dressWeapon": "Equip_acquiredWeaponSkins", "teleportEffect": "Dress_teleportEffectBag",
            "facialExpression": "Emote_emoteBag", "emoteBubble": "Emote_bubbleBag", "emoteBadge": "Emote_badgeBag"}
ORNAMENT = "dressRole"  # how a character looks: the same, but with more to it (Dress_dressBag)
# Cards for duels, other pictures for them, and their backs: the property, and the number in clsParam
DUEL = {"destinyCard": ("DestinyCard_cardData", "cardID"), "destinyCardFace": ("DestinyCard_cardFaceData", "cardFaceID"),
        "destinyCardBack": ("DestinyCard_cardBackData", "cardBackID")}
DUEL_XP = "destinyCardExp"
GATES_XP, EMBLEM = "troveExp", "troveTalent"  # Shifting Gates: XP of its Season Rank, and Research Emblems
COUNTS = {0: "lifeCounts", 1: "dailyCounts"}  # UConst.RewardRefreshType
LATEST = 30  # places under LATEST ACQUISITIONS in the inventory
# Bundles that the live server opened by itself ("Random Destination Weapon"). For the legendary one the game has a list
# for each place (by the first four digits of its number); for the rare one we take every rare weapon except the two
# broken ones that a new player starts with
RARE_WEAPON, LEGENDARY_WEAPON, BROKEN = 5200130, 5200131, (30001402, 31013402)
LEGENDARY = {1002: "Weapon_legend_explore_JSM", 1003: "Weapon_legend_explore_RS"}
# RewardDrop has lists with one piece of heavy ammunition, and how likely it is: from 0.1 (Battle_01) to 1. The client
# does not know which enemy has which one, so this choice is ours
HEAVY_AMMO, AMMO_DROPS = 9000003, {"Normal": "Battle_01", "Elite": "Battle_02"}
# What an artifact becomes when it is dismantled: ItemData.itemType of Artifactual Dust, the name of the reward; only the
# golden ones (UConst.ItemQuality) have their rewardID as well
DUST, DUST_REWARD, GOLDEN = 461, "Decomposition_Module_S4", 6


@functools.lru_cache(None)
def entry(table, key):
    """One entry of a table that is too big to be read for every reward."""
    return gate.game_table(table).get(str(key), {})


@functools.lru_cache(None)
def items():
    """{item: (its class, its bag, how many of it a player can have)}"""
    types, classes = gate.game_table("ItemTypeData"), gate.game_table("ItemClassData")
    result = {}
    for item, data in gate.game_table("ItemData").items():
        cls = types.get(str(data.get("itemType")), {}).get("itemClass")
        result[int(item)] = cls, classes.get(cls, {}).get("bagType"), data.get("possessItemLimit", 999999999)
    return result


@functools.lru_cache(None)
def team_levels():
    return {int(level): data for level, data in gate.game_table("RoleTeamLevelData").items()}


@functools.lru_cache(None)
def free_milestones():
    """Free team-level rewards with a one-time lifetime control, in level order."""
    found = {}
    details = gate.game_table("RewardDetail")
    for level in sorted(team_levels()):
        name = f"Teamlevel_Normal_{level}"
        if name in details and (control := limit(name)) and control[1:] == (1, 0):
            found[level] = name, str(control[0])
    return found


def reward_level(level, stage=1):
    """That of a team level: 1 to 8, and from team level 81 on those of the season's stages, 101 to 110 (RewardLevelCfg)."""
    found = [int(rank) for rank, data in gate.game_table("RewardLevelCfg").items()
             if data["teamLevel"] <= level and data.get("seasonLevel", 1) <= stage]
    return max(found, default=team_levels().get(level, {}).get("rewardLevel", 1))


@functools.lru_cache(None)
def cost(gameplay):
    """The Energy that an activity costs in the live game (ActivityUIHelper.GetPinnacleBonusCostByGameplayID)."""
    ways = combat.table("GameplayRewardData").get(str(gameplay), {}).values()
    return next((way["focusFactor"] for kinds in ways for way in kinds.values() if way.get("focusFactor")), 0)


@functools.lru_cache(None)
def leaves():
    """{reward: the Lumia Leaves on top of it}: what the strikes and Morgran's Prey give (LUMIA). The client shows them in its previews
    (hotfix.lumia)."""
    ways = combat.table("GameplayRewardData")
    return {way["rewardID"]: LUMIA[rule["gameplayType"]] for gameplay, rule in combat.table("ActivityRuleData").items()
            if rule.get("gameplayType") in LUMIA for way in ways.get(gameplay, {}).get("Normal", {}).values() if way.get("rewardID")}


def lumia(gameplay, reward, times=1.0):
    """These leaves for this activity, as give() takes them. Others can have the reward of a strike when the tables have none for them
    (Strikes.reward): they give no leaves."""
    rule, ways = combat.table("ActivityRuleData").get(str(gameplay), {}), combat.table("GameplayRewardData").get(str(gameplay), {})
    own = any(way.get("rewardID") == reward for way in ways.get("Normal", {}).values())
    number = LUMIA.get(rule.get("gameplayType")) or (leaves().get(reward, 0) if own else 0)
    return {reward: collections.Counter({(LEAF, None): int(number * times + 0.5)})} if number and reward else {}


LIVE = {450: 10}  # RewardControlData -> what live allowed where that was not the number of the table: golden chests of public events (docs/publicevents.md)


def limit(reward):
    """(controlId, how often, RewardRefreshType) of a reward; None if a player can always have it."""
    for control, rewards in gate.game_table("RewardControlData").items():
        if reward in rewards:
            return int(control), LIVE.get(int(control), rewards[reward]["limit"]), rewards[reward]["refreshType"]


def today():
    """The number of the day. A day begins at 4:00 (SystemScheduleControlData: refreshTime 240, in minutes)."""
    return int(time.time() - 4 * 3600) // 86400


def weighted(choices, weight="weight"):
    return random.choices(choices, [choice.get(weight, 1) for choice in choices])[0]


def drops_at(reward, rank):
    """The rows of a reward for a reward level, as RewardManager chooses them."""
    def inside(drop):
        low, high = drop.get("rankRange") or (drop.get("levelS", rank), drop.get("levelE", rank))
        return "dropID" in drop and not drop.get("deprecated") and low <= rank <= high
    return [drop for drop in entry("RewardDetail", reward).values() if inside(drop)]


def roll(reward, rank, times=1.0):
    """What a reward holds this time at this reward level: {(item, gear level): how many}. times: so much of it. Some have nothing for the
    levels of the season, such as the Normal strikes: then it is what the highest one before them gives, which is ours."""
    drops, groups = [], collections.defaultdict(list)
    for drop in drops_at(reward, rank) or drops_at(reward, min(rank, BEFORE_SEASON)):
        if "Group" in drop:
            groups[drop["Group"]].append(drop)
        elif random.random() < drop.get("Rate", 1.0):
            drops.append(drop)
    drops += [weighted(group, "Weight") for group in groups.values()]
    found = collections.Counter()
    for drop in drops:
        number, gear = int(drop["dropWeight"] * times + random.random()), drop.get("LV")  # 0.15: in 15 of 100 cases
        if drop["dropID"].isdigit():
            found[int(drop["dropID"]), gear] += number
        elif picks := list(entry("RewardDrop", drop["dropID"]).values()):
            for pick in (weighted(picks) for _ in range(number)):
                found[pick["itemID"], gear] += pick["item_count"]
    return found


def unpacked(things, rank):
    """The same things, but with what is in the bundles that the live server opens by itself (directUse)."""
    found = collections.Counter()
    for (item, gear), number in things.items():
        inside = (entry("ItemData", item).get("directUse") and entry("ItemData", item).get("clsParam")) or {}
        if "reward" in inside:
            for _ in range(number):
                found += unpacked(roll(inside["reward"], rank), rank)
        elif "dropId" in inside:
            found += decrypted(item, gear, number)
        elif "itemDict" in inside:
            found += collections.Counter({(int(i), None): n * number for i, n in inside["itemDict"].items()})
        else:
            found[item, gear] += number
    return found


def decrypted(item, gear, number, chosen={}, had=()):
    """What so many engrams hold: {(item, gear level): how many}. chosen: {key in RewardDrop: how many}, where the player has the choice.
    "Has a higher chance of granting an unacquired weapon": twice the chance, if he has not had it (had), is our guess."""
    picks, found = entry("RewardDrop", (entry("ItemData", item).get("clsParam") or {}).get("dropId")), collections.Counter()
    likely = [dict(pick, weight=pick["weight"] * (1 if pick["itemID"] in had else 2)) for pick in picks.values()]
    for pick, times in [(picks[key], times) for key, times in chosen.items()] or [(weighted(likely), 1) for _ in range(number)]:
        found[pick["itemID"], gear] += pick["item_count"] * times
    return found


def new_artifact(item, gear):
    """An artifact with as many attributes as its quality allows (ArtifactTools.GetAttrNumByQuality), from the ones
    of its slot. Their size depends on the gear level. An item of a set (suitItemID) is such an artifact with one of the sets."""
    data = next((a for a in gate.game_table("ArtifactModuleLaunchData").values() if item in (a["itemID"], a.get("suitItemID"))), None)
    if data is None:  # such as an artifact of the player's choice
        return None
    pool = list(entry("ArtifactAttrPoolLaunchData", data["attrPoolID"]).values())
    size = max((s for s in gate.game_table("ArtifactAttrIntervalRandomData").values() if s["level"] <= gear), key=lambda s: s["level"])
    attrs = {}
    while len(attrs) < data["quality"] - 2:
        value = round(random.gauss(size["mid"], size["std"]))
        attrs.setdefault(weighted(pool)["attributeID"], min(max(value, size["low"]), size["high"]))
    return {"id": data["id"], "exp": 0, "level": gear, "enExp": 0, "enLevel": 0, "isNew": True, "lockFlag": False,
            "randAttr": attrs, "fixAttr": dict(attrs), "gotTime": int(time.time()),
            "suitID": 0 if item == data["itemID"] else weighted(list(entry("ArtifactS5SuitData", data["slotID"]).values()))["suitID"]}


def new_mod(item):
    """A weapon mod: a perk, whose values are indexes into the ones of WeaponModuleSkillData, and an attribute from
    each of its pools."""
    data = next(m for m in gate.game_table("WeaponModuleData").values() if m["itemID"] == item)
    perk = next(iter(entry("WeaponModuleSkillData", data["skillID"]).values()), {})
    values = [int(random.choices(*zip(*perk["dropWeight"].items()))[0]) for key in ("value1", "value2") if key in perk]
    attrs = [a for a in gate.game_table("WeaponModuleAttrData").values() if a["attrPoolID"] in data["attrPool"]]
    return {"id": data["id"], "skillNum": 1, "skillValues": values, "refining": 1,
            "attr": {weighted([a for a in attrs if a["attrPoolID"] == pool])["id"]: 1 for pool in data["attrPool"]},
            "traitLevel": 0, "traitPerk": "", "getTime": int(time.time()), "usingWeapon": []}


def new_weapon(item, gear):
    """A weapon with random perks, one from each group of its AccPerk (PerkDropData)."""
    weapon, data = next(((w, d) for w, d in combat.table("WeaponData").items() if d.get("itemID") == item), (None, {}))
    if weapon is None:
        return None
    groups = [entry("PerkDropData", key).get("PerkDropGroup") for key, _ in data.get("AccPerk", [])]
    perks = [weighted(group)["perkID"] for group in groups if group]
    return dict(gate.weapon_record("", weapon, int(time.time())), level=gear, perkList=perks, isNew=1)


def item_of(saved, record):
    """The number in ItemData of a weapon, an artifact, a mod, a gem or an Enchantment Stone."""
    if saved == "stones":
        return record["itemID"]
    if saved == "gems":
        return record["id"]
    if saved == "weapons":
        return combat.table("WeaponData").get(record["weaponID"], {}).get("itemID")
    if saved == "artifacts" and record.get("suitID"):
        if suit := artifacts.module(record).get("suitItemID"):
            return suit
    table = "ArtifactModuleLaunchData" if saved == "artifacts" else "WeaponModuleData"
    return next((data["itemID"] for data in gate.game_table(table).values() if data["id"] == record["id"]), None)


def worth(artifact):
    """What the level and the attributes of an artifact are worth in dust (EquipUtils.GetArtifactBreakDownExp), and its
    quality."""
    quality = next((a["quality"] for a in gate.game_table("ArtifactModuleLaunchData").values() if a["id"] == artifact["id"]), 0)
    level = gate.game_table("ArtifactLevelExpLaunchData").get(str(quality), {}).get(str(artifact["level"]), {})
    attrs = [int(points * entry("ArtifactAttrLaunchData", a).get("power", 1)) for a, points in artifact["randAttr"].items()]
    return rounded(level.get("power", 0) + sum(attrs) + int(artifacts.refund(artifact))), quality


@functools.lru_cache(None)
def dust_sizes():
    """The kinds of dust that there are, the smallest first: [(what one is worth, item)]."""
    return sorted((data["clsParam"]["exp"], int(item)) for item, data in gate.game_table("ItemData").items() if data.get("itemType") == DUST)


def rounded(exp):
    """As much as can be paid in dust."""
    return math.ceil(exp / 10) * 10


def dust(exp):
    """So much of it in the three kinds that there are: {(item, None): how many}."""
    found = collections.Counter()
    for size, item in reversed(dust_sizes()):
        found[item, None], exp = divmod(exp, size)
    return +found


@functools.lru_cache(None)
def ways(item):
    """How the client makes this material of others (ItemUtil.SmartCheckCostMachine): [(what it takes, how many come out)]. A
    chest that has it to choose from, a recipe, and something that is dismantled into it."""
    found = []
    for access in entry("ItemData", item).get("accessData2", ()):
        jump = entry("PanelJumpLogic", access.get("access")).get("Target", {})
        chest = jump.get("data") if jump.get("key") == "BackpackSwitchItemID" else None
        drops = entry("RewardDetail", (entry("ItemData", chest).get("clsParam") or {}).get("reward")).values()
        found += [({chest: 1}, int(drop["dropWeight"])) for drop in drops if drop.get("dropID") == str(item)]
    for recipe in gate.game_table("ItemComposeData").values():
        if recipe["composeItemID"] == item and "limitNum" not in recipe and "costNum1" in recipe:
            found.append(({recipe["cost1"]: recipe["costNum1"], recipe.get("costCurrency", 0): recipe.get("costCurrencyNum", 0)}, 1))
    for other, data in gate.game_table("ItemData").items():
        drops = entry("RewardDetail", data["rewardID"]).values() if data.get("itemType") == entry("ItemData", item).get("itemType") and "rewardID" in data else ()
        found += [({int(other): 1}, int(drop["dropWeight"])) for drop in drops if drop.get("dropID") == str(item)]
    return found


def make_up(had, cost):
    """What the player has (a Counter) after he has made what he lacks for this price, as far as he can."""
    have = had.copy()
    for item, number in cost.items():
        for takes, gives in ways(item) if have[item] < number else ():
            times = min(math.ceil((number - have[item]) / gives), *((have[i] - cost[i]) // n for i, n in takes.items() if n))
            if times > 0:
                have[item] += times * gives
                have.subtract({i: n * times for i, n in takes.items()})
    return have


def fits(item):
    """Whether there is a place for this item (Rewards.give)."""
    cls, bag, _ = items().get(item, (None, None, 0))
    return bool(cls in (*WALLET, *WARDROBE, *DUEL, *archive.CLASSES, *playercard.CLASSES, ORNAMENT, TEAM_XP, TRAINING, SEASON_XP, PASS_XP, ROD, DUEL_XP)
                or bag in BAGS or bag == ENGRAM or bag in RECORDS or entry("ItemData", item).get("weaponItemID"))


def numbers(d):
    """The database is JSON: its keys are texts."""
    return {int(k) if isinstance(k, str) and k.isdigit() else k: v for k, v in d.items()}


def bag_property(grids):
    return {"grids": grids, "sortMode": 3, "usedCapacity": len(grids)}


class Rewards:
    """The belongings of a session's player."""
    def __init__(self, session):
        self.session = session
        self.bags = {}  # what the client knows to be in them: {name: {item or uid: how many}}
        self.moved = collections.defaultdict(list)  # what came or went since we last said so: {bag: [item or uid]}
        self.ground = {}  # what lies there: uid -> item
        self.archived = set()  # the weapons that the client knows he has had
        self.run = {}  # what he has got where he is, for the screen at the end: Dungeon_rewardInfo
        self.times = {}  # what he has pressed at a chest that is about to open: {eid: 2 or 3 times}
        self.first = set()  # the weapons that the characters began with; those that are lost are noted in avatar["gone"]

    @property
    def rank(self):
        return reward_level(self.session.avatar.get("teamLevel", 1), self.session.season.state()["stage"])

    def counts(self, kind):
        """How often the player has had the rewards with a limit: {controlId: (times, the day of the last one)}."""
        return self.session.avatar.setdefault("rewardCounts", {}).setdefault(kind, {})

    def new_day(self, tell=True):
        """Forget the daily counts of another day. The client holds on to the map in its property (RewardComponent.Init),
        so we may change its entries, but not replace it."""
        counts = self.counts("dailyCounts")
        for control in [control for control, (_, day) in counts.items() if day != today()]:
            del counts[control]
            if tell:
                self.session.set_attr(self.session.avatar_id, ["Reward_dailyCounts", int(control)], None)

    def props(self, gear):
        """The properties for the login. gear: those of the weapons that every character begins with (gate.loadout)."""
        avatar = self.session.avatar
        for uid, stone in [*avatar.get("stones", {}).items()]:  # the first ones had a uid that the inventory cannot read (add_record)
            if "_" not in uid:
                stone["uid"] = f"{stone['itemID']}_{uid}"
                avatar["stones"][stone["uid"]] = avatar["stones"].pop(uid)
                avatar["latestItems"] = [stone["uid"] if thing == uid else thing for thing in avatar.get("latestItems", [])]
        osiris.rearm(avatar, gear["Backpack_weaponData"])
        weapons = {uid: weapon for uid, weapon in gear["Backpack_weaponData"].items()
                   if not {uid, weapon["weaponID"]} & {*avatar.get("gone", [])}}  # those he has dismantled
        self.first = {*weapons}
        for role, equips in avatar.get("equips", {}).items():
            for slot, uid in equips.items():
                if role in gear["Role_roleData"] and (uid in weapons or uid in avatar.get("weapons", {})):
                    gear["Role_roleData"][role]["equips"][slot] = uid
        wallet, bags = {}, {name: {} for name in BAGS.values()}
        for item, number in numbers(avatar.get("items", {})).items():
            cls, bag, _ = items().get(item, (None, None, 0))
            if cls in WALLET:
                wallet[item] = number
            elif bag in BAGS:
                bags[BAGS[bag]][item] = number
        bags["bagCrystal"] = dict(avatar.get("engrams", {}))
        props = {"Currency_currencyData": wallet, "Backpack_latestItems": avatar.get("latestItems", []),
                 "TeamLevel_level": avatar.get("teamLevel", 1), "TeamLevel_exp": avatar.get("teamExp", 0),
                 "TeamLevel_freeReward": list(self.pending_levels()),
                 "TeamLevel_openLevel": max(team_levels(), default=1), "Reward_rewardLevel": self.rank}
        for artifact in avatar.get("artifacts", {}).values():  # the first ones did not say what they were found with (artifacts.refactor)
            artifact["fixAttr"] = artifact.get("fixAttr") or dict(artifact["randAttr"])
        for saved, name, bag, _ in RECORDS.values():
            records = {**(weapons if saved == "weapons" else {}), **avatar.get(saved, {})}
            # the client looks for the perks of resonancePerk by their names, which are texts: "395"
            props[name] = {uid: {k: numbers(v) if isinstance(v, dict) and k != "resonancePerk" else v for k, v in record.items()}
                                         for uid, record in records.items()}
            bags[bag] = dict.fromkeys(records, 1)
        for uid, weapon in props["Backpack_weaponData"].items():
            weapon.update({name: weapon[name] or perk for name, perk in gate.weapon_record(uid, weapon["weaponID"], 0).items() if name in ("fixPerk", "masterWorkPerk")})
            if uid in avatar.get("weapons", {}):  # one record from now on: what changes in it is saved
                avatar["weapons"][uid] = weapon
        props.update({"Backpack_" + bag: bag_property(grids) for bag, grids in bags.items()})
        props.update({name: {} for name in WARDROBE.values()}, Dress_dressBag={}, DestinyCard_cardData={}, DestinyCard_cardFaceData={},
                     DestinyCard_cardBackData={0: {"new": 0}})
        for item, since in numbers(avatar.get("wardrobe", {})).items():
            name, key, value = self.place(item, since)
            props[name][key] = value
        self.bags = bags
        self.new_day(tell=False)
        props.update({"Reward_" + kind: {int(control): times for control, (times, _) in self.counts(kind).items()}
                      for kind in COUNTS.values()})
        return props

    def open_box(self, box):
        """The player has opened a chest or touched a butterfly (OfflineTreasureBoxData)."""
        reward = entry("DestBoxRewardData", box.get("entityRewardIndex")).get("rewardID")
        if reward:
            self.give(reward)

    def multiplied(self, eid, way):
        """How many times he gets the reward of the chest that opens now. That is paid here. way: its row in GameplayRewardData."""
        times = self.times.pop(eid, 1)
        flag, item = TIMES.get(times, (None, None))
        need = way.get(f"{flag}Condition")
        if not way.get(flag) or need and not self.session.conditions.unlocked(need) or not self.pay(item, 1):
            return 1
        self.tell()
        self.session.season.happened("DeleteItem", 1, itemID=item, reason="RewardCost")
        return times

    def won(self, gameplay, reward, box=None, more=()):
        """He has got the reward of an activity, from this chest: that, what its cost is worth, and proficiency of his character. The screen at
        the end lists it all. more: other rewards from the same chest."""
        session, price = self.session, cost(gameplay)
        session.hunt.chest()
        if price:
            session.characters.practise(price)
            session.entity_call("Dungeon.GameplayAddProficiency", price, 0, eid=session.avatar_id)
        got = self.give(reward, *more, *[ENERGY + str(price)] * (price > 0), box=box, **lumia(gameplay, reward))
        for name, shown in got.items():
            kinds = self.run.setdefault(COST if name.startswith(ENERGY) else RUN, {})
            for kind, things in filter(lambda one: one[1] and one[0] in LISTS, shown.items()):
                saved = next((saved for saved, _, _, number in RECORDS.values() if number == kind), None)
                new = things if saved is None else {uid: session.avatar[saved][uid].get("level", 1) for uid in things}
                kinds[LISTS[kind]] = dict(collections.Counter(kinds.get(LISTS[kind], {})) + collections.Counter(new))
        session.set_props(session.avatar_id, {"Dungeon_rewardInfo": self.run})
        session.set_props(session.avatar_id, {"Dungeon_rewardDone": 1})

    def left(self):
        """He has left the place, so the list is empty again."""
        self.run = {}
        self.session.set_props(self.session.avatar_id, {"Dungeon_rewardInfo": {}, "Dungeon_rewardDone": 0})

    def give(self, *rewards, show=True, times=1.0, box=None, **more):
        """Roll these rewards, keep what they hold and show it. more: {reward: what it holds as well}. times: see roll. box: the chest that it
        comes from."""
        session, avatar, got = self.session, self.session.avatar, {}
        found = collections.defaultdict(collections.Counter, more)
        for reward in filter(self.allowed, rewards):
            found[reward] += roll(reward, self.rank, times)
        for reward, things in found.items():
            shown = got[reward] = collections.defaultdict(list, {BAG_OTHER: collections.Counter()})
            for (item, gear), number in unpacked(things, self.rank).items():
                cls, bag, most = items().get(item, (None, None, 0))
                if bag != WEAPON:  # see add_record
                    session.triumphs.received(item, number)
                if item in (RARE_WEAPON, LEGENDARY_WEAPON):
                    picks = [(WEAPON, *self.random_weapon(item)) for _ in range(number)]
                    shown[RECORDS[WEAPON][3]] += filter(None, [self.add_record(*pick) for pick in picks])
                elif weapon := entry("ItemData", item).get("weaponItemID"):  # a certain weapon, with certain perks
                    picks = [self.add_record(WEAPON, weapon, gear or 1, entry("ItemData", item).get("perk")) for _ in range(number)]
                    shown[RECORDS[WEAPON][3]] += filter(None, picks)
                elif bag == STONE:
                    added = sum(bool(self.add_record(bag, item, gear)) for _ in range(number))
                    shown[BAG_OTHER][item] += added
                    blessing.count(session, "ReceiveItem", added, itemType=entry("ItemData", item).get("itemType"))
                elif bag in RECORDS:
                    shown[RECORDS[bag][3]] += filter(None, [self.add_record(bag, item, gear) for _ in range(number)])
                elif cls == TEAM_XP:
                    self.team_xp(number)
                    shown[BAG_OTHER][item] += number
                elif cls == TRAINING:
                    session.handbook.learn(number)
                    shown[BAG_OTHER][item] += number
                elif cls == SEASON_XP:
                    session.season.learn(number)
                    shown[BAG_OTHER][item] += number
                elif cls == PASS_XP:
                    session.battlepass.learn(item, number)
                    shown[BAG_OTHER][item] += number
                elif cls == REPUTATION:
                    session.bounties.learn(number)
                    shown[BAG_OTHER][item] += number
                elif cls == reputation.CLASS:
                    earned = session.reputation.learn(item, number)
                    shown[BAG_OTHER][item] += earned
                    session.season.events.happened("ReceiveItem", {"itemType": entry("ItemData", item).get("itemType")}, earned)
                elif cls == DUEL_XP:
                    session.duels.learn(number)
                    shown[BAG_OTHER][item] += number
                elif cls in (GATES_XP, EMBLEM):
                    (session.research.learn if cls == GATES_XP else session.research.emblems)(number)
                    shown[BAG_OTHER][item] += number
                elif cls == ROD:
                    for _ in range(number):
                        session.fishing.add_rod(item)
                    shown[BAG_OTHER][item] += number
                elif cls in archive.CLASSES:
                    session.archive.receive(item, number)
                    shown[BAG_OTHER][item] += number
                elif cls in playercard.CLASSES:
                    session.playercard.receive(item)
                    shown[BAG_OTHER][item] += number
                elif bag == ENGRAM:
                    level = gear or self.gear()
                    self.engrams(item, level, number)
                    self.latest(item)
                    shown[BAG_OTHER][item] += number
                    levels = shown.setdefault(LEVELS, {}).setdefault(item, {})
                    levels[level] = levels.get(level, 0) + number
                elif cls in WALLET or bag in BAGS:
                    shown[BAG_OTHER][item] += self.add(cls, bag, item, number, most)
                elif cls in WARDROBE or cls in DUEL or cls == ORNAMENT:
                    since = avatar.setdefault("wardrobe", {}).setdefault(str(item), int(time.time()))
                    name, key, value = self.place(item, since)
                    session.set_attr(session.avatar_id, [name, key], value)
                    shown[BAG_OTHER][item] += number
                else:
                    session.log(f"reward {reward}: {number} x item {item} ({cls}) left out")
        gate.DB.save()
        session.set_props(session.avatar_id, {"Backpack_latestItems": avatar.get("latestItems", [])})
        self.tell()
        for reward in got:
            session.triumphs.rewarded(reward)
        got = {reward: {kind: dict(+things) if kind == BAG_OTHER else things for kind, things in shown.items()}
               for reward, shown in got.items()}
        if show and any(things for shown in got.values() for things in shown.values()):
            if box:
                session.entity_call("Item.OnReceiveBoxItems", box.decode(), got, eid=session.avatar_id)
            else:
                session.entity_call("Item.OnReceiveItems", got, eid=session.avatar_id)
        return got

    def used_up(self, reward):
        """Whether the player has had a reward as often as he can. Does not count it."""
        control, most, refresh = limit(reward) or (None, 0, None)
        if kind := COUNTS.get(refresh):
            self.new_day()
            return self.counts(kind).get(str(control), (0,))[0] >= most
        return False

    def allowed(self, reward):
        """Count a reward that has a limit; False when the player has had it too often."""
        control, most, refresh = limit(reward) or (None, 0, None)
        if kind := COUNTS.get(refresh):
            self.new_day()
            times = self.counts(kind).get(str(control), (0,))[0] + 1
            if times > most:
                return False
            self.counts(kind)[str(control)] = [times, today()]
            self.session.set_attr(self.session.avatar_id, ["Reward_" + kind, control], times)
            if kind == "lifeCounts":
                self.session.season.events.happened("LimitRewardCount", {})
        return True

    def place(self, item, since):
        """Where something of the wardrobe is kept: the property, the key and the value."""
        cls = items()[item][0]
        if cls in DUEL:
            name, number = DUEL[cls]
            key = entry("ItemData", item)["clsParam"][number]
            return name, key, {"cardID": key} if number == "cardID" else {"new": 1}
        return ("Dress_dressBag", item, {"time": since}) if cls == ORNAMENT else (WARDROBE[cls], item, since)

    def add(self, cls, bag, item, number, most):
        """More of something that is only a number. Returns how many fit."""
        owned = self.session.avatar.setdefault("items", {})
        had = owned.get(str(item), 0)
        if had < most:
            owned[str(item)] = min(had + number, most)
            if cls in WALLET:
                self.session.set_attr(self.session.avatar_id, ["Currency_currencyData", item], owned[str(item)])
                self.moved[bag].append(item)
            else:
                self.put(bag, BAGS[bag], item, owned[str(item)])
            self.latest(item)
        return owned.get(str(item), 0) - had

    def engrams(self, item, level, number):
        """So many more engrams, or fewer. False if he does not have them."""
        owned, name = self.session.avatar.setdefault("engrams", {}), f"{item}_{level}"
        left = owned.get(name, 0) + number
        if left < 0:
            return False
        owned[name] = left
        self.put(ENGRAM, "bagCrystal", name, left or None, item)
        if not left:
            del owned[name]
        return True

    def pay(self, item, number):
        """The player gives so many of something away. False if he does not have them."""
        cls, bag, _ = items().get(item, (None, None, 0))
        owned = self.session.avatar.setdefault("items", {})
        left = owned.get(str(item), 0) - number
        if left < 0:
            return False
        if number:
            owned[str(item)] = left
            if cls in WALLET:
                self.session.set_attr(self.session.avatar_id, ["Currency_currencyData", item], left)
            else:
                self.put(bag, BAGS[bag], item, left or None)
        if not left:
            owned.pop(str(item), None)
        return True

    def spend(self, cost, make=False):
        """The player pays: {item: how many}. False, and he keeps everything, if he does not have it all. make: what is missing
        may be made of other things ("Auto-Compensate Materials" on the pages for upgrades, which show what it will be)."""
        had = collections.Counter(numbers(self.session.avatar.get("items", {})))
        cost = collections.Counter({int(item): number for item, number in cost.items()})
        have = make_up(had, cost) if make else had
        if any(have[item] < number for item, number in cost.items()):
            return False
        have = have - cost
        for item in had | have:
            if have[item] < had[item]:
                self.pay(item, had[item] - have[item])
            elif have[item] > had[item]:
                self.add(*items()[item][:2], item, have[item] - had[item], items()[item][2])
        self.tell()
        return True

    def use(self, item, number, how):
        """The player opens chests or bundles in the inventory. how: what he takes, where he has the choice ({"index":
        {key in RewardDetail: how many}})."""
        if "equipLvInfo" in how:
            return self.decrypt(item, number, how)
        reward, chosen = (entry("ItemData", item).get("clsParam") or {}).get("reward"), how.get("index", {})
        drops, found = entry("RewardDetail", reward), collections.Counter()
        if number < 1 or not drops or chosen and not (sum(chosen.values()) == number and {str(i) for i in chosen} <= {*drops}):
            self.session.log(f"cannot open {number} x item {item}: {how}")
            return
        if not self.pay(item, number):
            return
        for index, times in chosen.items():
            drop = drops[str(index)]
            found[int(drop["dropID"]), drop.get("LV")] += int(drop["dropWeight"]) * times
        for _ in range(0 if chosen else number):
            found += roll(reward, self.rank)
        self.session.entity_call("Item.OnUseItem", {item: number}, True, eid=self.session.avatar_id)
        self.give(OpenChooseBoxItem=found)

    def decrypt(self, item, number, how):
        """He opens engrams of one level: {"equipLvInfo": {item: {level: how many}}, "index": {key in RewardDrop: how many}}."""
        data = entry("ItemData", item)
        cls = items().get(item, [None])[0]
        choice = cls in (CHOICE, DECRYPTION)
        chosen = {str(key): times for key, times in (how.get("index") or {}).items()} if choice else {}
        picks, levels = entry("RewardDrop", (data.get("clsParam") or {}).get("dropId")), (how["equipLvInfo"] or {}).get(item, {})
        if number < 1 or len(levels) != 1 or not picks or choice and (
                min(chosen.values(), default=0) < 1 or sum(chosen.values()) != number or not {*chosen} <= {*picks} or
                cls == DECRYPTION and any(picks[key]["itemID"] not in self.session.avatar.get("acquired", ()) for key in chosen)):
            self.session.log(f"cannot open {number} x engram {item}: {how}")
            return
        level, = levels
        if self.engrams(item, level, -number):
            self.session.entity_call("Item.OnUseItem", {item: number}, True, eid=self.session.avatar_id)
            self.give(OpenChooseBoxItem=decrypted(item, level, number, chosen, self.session.avatar.get("acquired", ())))

    def gear(self):
        """The gear level of something new: the highest one that fits the team level."""
        levels = [int(level) for level in combat.table("WeaponLevelAttr").get("3", {"1": {}})]
        return max(n for n in levels if n <= max(1, self.session.avatar.get("teamLevel", 1)))

    def add_record(self, bag, item, gear, perks=None):
        saved, name, grids, _ = RECORDS[bag]
        if bag == ARTIFACT:
            item = self.session.artifacts.granted(item)
        record = {WEAPON: new_weapon, ARTIFACT: new_artifact, MOD: lambda item, gear: new_mod(item),
                  GEM: lambda item, gear: emanare.new_gem(item), STONE: lambda item, gear: enchant.new_stone(item)}[bag](item, gear)
        if record is None:
            self.session.log(f"item {item}: nothing about it in runtime/tables (WeaponData, ArtifactModuleLaunchData)")
            return None
        if perks:
            record["perkList"] = perks
        if bag == MOD:
            record["refining"] = self.session.weaponry.levels.get(str(record["id"]), 1)
        # The inventory reads off the uid of an Enchantment Stone what it is (BagMainUI.CreateEnchantItemData)
        record["uid"] = uid = (f"{item}_" if bag == STONE else "") + gate.object_id().hex()
        self.session.avatar.setdefault(saved, {})[uid] = record
        if bag == WEAPON:
            self.session.weapons[uid] = record
            self.acquired(item)
            self.session.triumphs.received(item, 1)
        self.session.set_attr(self.session.avatar_id, [name, uid], record)
        self.put(bag, grids, uid, 1)
        self.latest(uid)
        return uid

    def acquired(self, item):
        """He has had this weapon: the archive shows it, and Bazinet can decrypt it. The client has a set of bits for each."""
        known = self.session.avatar.setdefault("acquired", [])
        if item not in known:
            known.append(item)
        if item not in self.archived and "bitSetIndex" in entry("ItemData", item):
            self.archived.add(item)
            for name in "Equip.acquiredEquipItems", "Item.itemHasReceived":
                component, bits = name.split(".")
                self.session.entity_call(component + ".BitsetAutoSyncFunc", bits, entry("ItemData", item)["bitSetIndex"], True,
                                         eid=self.session.avatar_id)

    def look(self, item, level=None):
        """He has looked at something in the inventory, so that it is not new any more: a set of bits, and for engrams a list."""
        number, looked = entry("ItemData", item).get("bitSetIndex"), self.session.avatar.setdefault("looked", [])
        mark = number * 1000 + level if number and level else number
        if mark is not None and mark not in looked:
            looked.append(mark)
            gate.DB.soon()
            self.looked(mark)

    def looked(self, mark):
        if mark >= 1000000:  # as in a recording: 2061110 is level 110 of number 2061
            self.session.list_append(self.session.avatar_id, "Backpack_equipLvRedDotItemList", mark)
        else:
            self.session.entity_call("Backpack.BitsetAutoSyncFunc", "itemRedDotState", mark, True, eid=self.session.avatar_id)

    def arrive(self):
        """The player stands in a new place. After the login the client knows of no weapon that he has had, and nothing that he has looked at."""
        if not self.archived:
            for mark in self.session.avatar.get("looked", []):
                self.looked(mark)
            for item in [*self.session.avatar.get("acquired", []), *(item_of("weapons", w) for w in self.session.weapons.values())]:
                self.acquired(item)

    def put(self, bag, name, thing, number, item=None):
        """So many of it are in that bag now; None: it is gone. item: what it is, if the bag has another name for it."""
        grids = self.bags[name]
        if number is None:
            grids.pop(thing, None)
        else:
            grids[thing] = number
        self.session.set_attr(self.session.avatar_id, ["Backpack_" + name, "grids", thing], number)
        self.session.set_attr(self.session.avatar_id, ["Backpack_" + name, "usedCapacity"], len(grids))
        if items().get(thing, [None])[0] == CRYSTAL:
            role = entry("ItemData", thing)["clsParam"]["roleID"]
            self.session.set_attr(self.session.avatar_id, ["Reliquary_specialityItemDict", role], self.session.relics.crystals(role))
        self.moved[bag].append(item or thing)

    def tell(self):
        """The inventory looks at the bags again when we say what has changed in them."""
        if self.moved:
            self.session.entity_call("Backpack.BagItemChanged", dict(self.moved), eid=self.session.avatar_id)
            self.moved.clear()

    def lose(self, bag, uid):
        """A weapon, an artifact or a mod is gone. Returns what it was."""
        saved, name, grids, _ = RECORDS[bag]
        avatar = self.session.avatar
        if bag == ARTIFACT:
            self.session.artifacts.tag(uid)
        elif bag == WEAPON:
            self.session.weaponry.empty(uid)
        elif bag == MOD:
            self.session.weaponry.tag(uid)
        avatar["latestItems"] = [thing for thing in avatar.get("latestItems", []) if thing != uid]
        self.put(bag, grids, uid, None)
        self.session.set_attr(self.session.avatar_id, [name, uid], None)
        if uid in self.first:
            avatar.setdefault("gone", []).append(uid)
        record = avatar.setdefault(saved, {}).pop(uid, None)
        return self.session.weapons.pop(uid) if bag == WEAPON else record

    def break_down(self, uids):
        """The player dismantles weapons and mods for what ItemData says (rewardID), and artifacts for dust."""
        session, rewards, exp = self.session, [], 0
        uids = dict.fromkeys(uids)
        receipts = collections.Counter()
        for bag, (saved, _, grids, _) in RECORDS.items():
            free = {WEAPON: session.weaponry.free, ARTIFACT: lambda uid: not session.artifacts.kept(uid), MOD: session.weaponry.unused,
                    GEM: session.emanare.unused, STONE: lambda uid: True}[bag]
            for uid in [uid for uid in uids if uid in self.bags[grids] and free(uid)]:
                record = self.lose(bag, uid)
                more, quality = worth(record) if bag == ARTIFACT else (0, GOLDEN)
                exp += more
                if quality == GOLDEN:
                    reward = entry("ItemData", item_of(saved, record)).get("rewardID")
                    rewards.append(reward)
                    if bag == ARTIFACT and reward:
                        receipts[reward] += 1
        got = self.give(*filter(None, rewards), **({DUST_REWARD: dust(exp)} if exp else {}))
        for reward, number in receipts.items():
            if reward in got:
                session.season.events.happened("ReceiveReward", {"rewardNo": reward}, number)

    def random_weapon(self, bundle):
        """Which weapon it is, and its gear level."""
        picks = list(entry("RewardDrop", LEGENDARY.get(self.session.spaceno // 100, "Weapon_Legend")).values())
        if bundle == RARE_WEAPON:
            picks = [{"itemID": int(item)} for item, data in gate.game_table("ItemData").items()
                     if data.get("itemType") in (300, 310) and data.get("quality") == 3 and int(item) not in BROKEN]
        return weighted(picks)["itemID"], self.gear()

    # ---- what the enemies leave behind ----
    def leave(self, prefab_id, position):
        """An enemy has been killed there. The place says what it can have, and how likely that is."""
        rank = "Normal" if combat.table("BasePrefab/MonsterPrefab").get(prefab_id, {}).get("numericTier", 1) == 1 else "Elite"
        chances = combat.table("CombatSceneData").get(self.session.combat.scene, {}).get("rewardDrop", {}).get(rank, {})
        for name, chance in chances.items():
            if random.random() < chance:
                if picks := list(entry("RewardDrop", name).values()):
                    self.lay(weighted(picks)["itemID"], position)
                else:
                    self.give(name)
        self.leave_ammo(rank, position)

    def owner_drop(self, name, position):
        """Mutated Shield owner loot. Follow the same two table forms as combat scene drops."""
        picks = [row for row in entry("RewardDrop", name).values() if row.get("itemID") and row.get("weight", 1) > 0]
        if picks:
            pick = weighted(picks)
            item, count = pick["itemID"], pick.get("item_count", 1)
            # Only ground objects with a pickup handler can be collected. Cards go straight to inventory.
            if (item in (HEAVY_AMMO, legacy.ITEM, anomaly.NUCLEUS) or item in leviathan.MOTES or item in trove.DATA
                    or (entry("ItemData", item).get("itemArgs") or {}).get("reward")):
                for _ in range(count):
                    self.lay(item, position)
            elif count > 0:
                self.give(**{str(name): collections.Counter({(item, None): count})})
        elif entry("RewardDetail", name):
            self.give(name)

    def leave_ammo(self, rank, position):
        for ammo in entry("RewardDrop", AMMO_DROPS[rank]).values():
            chance = ammo.get("weight", 1.0)
            if ammo["itemID"] == HEAVY_AMMO and self.session.trove.scarce_ammo():
                chance *= 0.5  # Ammo Emissary: less from ordinary drops. The fraction is ours.
            if random.random() < chance:
                self.lay(ammo["itemID"], position)

    def supply(self, position):
        """One guaranteed heavy ammo pickup. The caller may remove it when the round ends."""
        return self.lay(HEAVY_AMMO, position)

    def lay(self, item, position):
        """Something lies on the ground: an engram, or ammunition. The client throws it up and tells us when the
        player walks over it (SpaceDropComponent)."""
        uid, seconds = gate.object_id().hex(), entry("ItemData", item).get("destroyTime", 90)
        x, y, z = position
        self.ground[uid] = item
        self.session.set_attr(self.session.avatar_id, ["SpaceDrop_dropData", uid], {
            "itemID": item, "pos": [x, y + 1.0, z], "owner": self.session.avatar_id.decode(),
            "destroyTime": time.time() + seconds})
        asyncio.get_running_loop().call_later(seconds, self.remove, uid)
        return uid

    def remove(self, uid):
        """It is gone. Returns what it was."""
        item = self.ground.pop(uid, None)
        if item:
            self.session.set_attr(self.session.avatar_id, ["SpaceDrop_dropData", uid], None)
        return item

    def pick_up(self, uid):
        if item := self.remove(uid):
            self.session.trove.took(uid)
        if item == missions.BUNDLE and self.session.acts.materials and uid in self.session.acts.materials.drops:
            self.session.acts.materials.pick(uid)
        elif item == HEAVY_AMMO:
            self.session.more_ammo(3)
        elif item == legacy.ITEM:
            self.session.legacy.pick()
        elif item == bulwark.POLYMER:
            self.session.bulwark.pick()
        elif item in leviathan.MOTES:
            self.session.leviathan.pick(item)
        elif item in trove.DATA or item == anomaly.NUCLEUS:
            self.session.trove.pick(item)
        elif item:
            self.give(entry("ItemData", item).get("itemArgs", {}).get("reward"))

    def put_on(self, uid, role):
        """The player takes another weapon into one of the two slots."""
        weapon = self.session.weapons.get(uid, {}).get("weaponID")
        if weapon is None or self.session.others.pvp.arsenal:
            return
        if role in self.session.characters.equips:
            self.session.characters.equip(role, gate.weapon_slot(weapon), uid)

    def seen(self, uid):
        """The player has looked at a new artifact or weapon in the inventory: its red dot goes."""
        for saved, name in (("artifacts", "artifactFragmentData"), ("weapons", "weaponData")):
            record = self.session.avatar.get(saved, {}).get(uid)
            if record and record["isNew"]:  # it tells us twice
                record["isNew"] = type(record["isNew"])(0)
                gate.DB.soon()
                self.session.set_attr(self.session.avatar_id, ["Backpack_" + name, uid, "isNew"], record["isNew"])

    def latest(self, thing):
        old = [i for i in self.session.avatar.get("latestItems", []) if i != thing]
        self.session.avatar["latestItems"] = old[1 - LATEST:] + [thing]

    def pending_levels(self):
        """The login list and GiveAllReward use the same saved lifetime counts."""
        level = self.session.avatar.get("teamLevel", 1)
        counts = self.session.avatar.get("rewardCounts", {}).get("lifeCounts", {})
        return {n: reward for n, (reward, control) in free_milestones().items()
                if n <= level and not counts.get(control, (0,))[0] and drops_at(reward, self.rank)}

    def team_xp(self, number):
        avatar = self.session.avatar
        before = avatar.get("teamLevel", 1)
        level, xp = before, avatar.get("teamExp", 0) + number
        while level + 1 in team_levels() and xp >= team_levels()[level]["exp"]:
            level, xp = level + 1, xp - team_levels()[level]["exp"]
        if level + 1 not in team_levels():
            xp, more = 0, xp
            self.session.season.learn(more)
        avatar.update(teamLevel=level, teamExp=xp)
        avatar.setdefault("pub_info", {})["teamLevel"] = level  # for the character list
        self.session.set_props(self.session.avatar_id, {"TeamLevel_level": level, "TeamLevel_exp": xp,
                                                        "Reward_rewardLevel": self.rank})
        if level > before:
            for milestone in self.pending_levels():
                if milestone > before:
                    self.session.list_append(self.session.avatar_id, "TeamLevel_freeReward", milestone)
            self.session.set_props(self.session.avatar_id, self.session.combat.props())
            self.session.highs.tell()
            self.session.relics.measure()
            self.session.relics.count()
            self.session.handbook.check()
            self.session.quests.grown()


class Handlers:
    """Reward claims and calls at a chest, for GateSession."""
    def cs_ShopCenter__OnBuy(self, eid, product=None, times=None, *rest):
        if type(product) is int and type(times) is int and 0 < product < 1 << 63 and 0 < times < 1 << 31 and not self.hunt.sold(product, times):
            self.shops.gift(product, times)

    def cs_Space__TakeDownloadReward(self, eid, *rest):
        self.bonuses.download()

    def cs_BlackMarketer__ReceiveAffectionLevelRewardList(self, eid, levels=(), *rest):
        self.bonuses.ranks(levels)

    def cs_TeamLevel__GiveAllReward(self, eid, *rest):
        pending = self.rewards.pending_levels()
        if pending:
            with gate.DB.whole():
                for index in reversed(range(len(pending))):
                    self.list_pop(self.avatar_id, "TeamLevel_freeReward", index)
                self.rewards.give(*pending.values())

    def cs_NeedUseSPB(self, eid, times=1, *rest):
        self.rewards.times[eid] = times
