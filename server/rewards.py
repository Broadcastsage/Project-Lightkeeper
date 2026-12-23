"""What the player owns, and the rewards that add to it.

The client has all the tables of the rewards, because it shows previews of them (runtime/tables, tools/tables.py):
- DestBoxRewardData: which reward a chest or butterfly gives (entityRewardIndex in OfflineTreasureBoxData);
- RewardDetail: the drops of a reward. dropID is an item, or a list in RewardDrop from which one is picked at a
  time; dropWeight says how many; LV is the gear level of an artifact;
- RewardControlData: how often a player can have a reward, on one day or at all;
- ItemData, ItemTypeData, ItemClassData: what an item is, and in which bag it lies;
- RoleTeamLevelData: the team XP that a level takes;
- Artifact..., WeaponModule...: what artifacts and weapon mods can be like.

Most things are only a number: {item: how many}. Artifacts and weapon mods are records, each with an id of its own
(uid). The character in the database keeps them. The client gets them as properties, and shows what has been added
when it gets Item.OnReceiveItems. Weapons are left out of the rewards for now."""
import collections
import functools
import random
import time

import gate

BAGS = {20: "bagCurrency", 40: "bagGrowMaterial", 50: "bagConsumeItem", 80: "bagPropTask", 120: "bagRoleFragment"}  # UConst.BackpackStruct
WALLET = "glimmer", "primaryCurrency", "secondaryCurrency"  # UConst.ItemClass.CURRENCY_ITEM: Glimmer, Lumia Leaf, Silver
TEAM_XP = "teamLevelExp"
ARTIFACT, MOD = 70, 100  # bags with records: the name in the database, the property, UConst.SendItemType
RECORDS = {ARTIFACT: ("artifacts", "artifactFragmentData", "bagArtifact", 3), MOD: ("mods", "weaponModuleData", "bagModule", 7)}
BAG_OTHER = 1  # UConst.SendItemType of everything else
COUNTS = {0: "lifeCounts", 1: "dailyCounts"}  # UConst.RewardRefreshType
LATEST = 30  # places under LATEST ACQUISITIONS in the inventory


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


def reward_level(level):
    return team_levels().get(level, {}).get("rewardLevel", 1)


@functools.lru_cache(None)
def limit(reward):
    """(controlId, how often, RewardRefreshType) of a reward; None if a player can always have it."""
    for control, rewards in gate.game_table("RewardControlData").items():
        if reward in rewards:
            return int(control), rewards[reward]["limit"], rewards[reward]["refreshType"]


def today():
    """The number of the day. A day begins at 4:00 (SystemScheduleControlData: refreshTime 240, in minutes)."""
    return int(time.time() - 4 * 3600) // 86400


def weighted(choices, weight="weight"):
    return random.choices(choices, [choice.get(weight, 1) for choice in choices])[0]


def roll(reward, level):
    """What a reward holds this time for a player of this team level: {(item, gear level): how many}."""
    rank = reward_level(level)
    drops, groups = [], collections.defaultdict(list)
    for drop in entry("RewardDetail", reward).values():
        low, high = drop.get("rankRange", (rank, rank))
        if (drop.get("deprecated") or "dropID" not in drop or not low <= rank <= high
                or not drop.get("levelS", level) <= level <= drop.get("levelE", level)):
            continue
        if "Group" in drop:
            groups[drop["Group"]].append(drop)
        elif random.random() < drop.get("Rate", 1.0):
            drops.append(drop)
    drops += [weighted(group, "Weight") for group in groups.values()]
    found = collections.Counter()
    for drop in drops:
        number, gear = int(drop["dropWeight"] + random.random()), drop.get("LV")  # 0.15: in 15 of 100 cases
        if drop["dropID"].isdigit():
            found[int(drop["dropID"]), gear] += number
        elif picks := list(entry("RewardDrop", drop["dropID"]).values()):
            for pick in (weighted(picks) for _ in range(number)):
                found[pick["itemID"], gear] += pick["item_count"]
    return found


def new_artifact(item, gear):
    """An artifact with as many attributes as its quality allows (ArtifactTools.GetAttrNumByQuality), from the ones
    of its slot. Their size depends on the gear level."""
    data = next((a for a in gate.game_table("ArtifactModuleLaunchData").values() if a["itemID"] == item), None)
    if data is None:  # such as an artifact of the player's choice
        return None
    pool = list(entry("ArtifactAttrPoolLaunchData", data["attrPoolID"]).values())
    size = max((s for s in gate.game_table("ArtifactAttrIntervalRandomData").values() if s["level"] <= gear), key=lambda s: s["level"])
    attrs = {}
    while len(attrs) < data["quality"] - 2:
        value = round(random.gauss(size["mid"], size["std"]))
        attrs.setdefault(weighted(pool)["attributeID"], min(max(value, size["low"]), size["high"]))
    return {"id": data["id"], "exp": 0, "level": gear, "enExp": 0, "enLevel": 0, "isNew": True, "lockFlag": False,
            "randAttr": attrs, "fixAttr": {}, "gotTime": int(time.time()), "suitID": 0}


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


def numbers(d):
    """The database is JSON: its keys are texts."""
    return {int(k) if isinstance(k, str) and k.isdigit() else k: v for k, v in d.items()}


def bag_property(grids):
    return {"grids": grids, "sortMode": 3, "usedCapacity": len(grids)}


class Rewards:
    """The belongings of a session's player."""
    def __init__(self, session):
        self.session = session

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

    def props(self, weapons):
        """The properties for the login. weapons: the uids of the player's weapons."""
        avatar = self.session.avatar
        wallet, bags = {}, {name: {} for name in BAGS.values()}
        for item, number in numbers(avatar.get("items", {})).items():
            cls, bag, _ = items().get(item, (None, None, 0))
            if cls in WALLET:
                wallet[item] = number
            elif bag in BAGS:
                bags[BAGS[bag]][item] = number
        props = {"Currency_currencyData": wallet, "Backpack_latestItems": avatar.get("latestItems", []),
                 "TeamLevel_level": avatar.get("teamLevel", 1), "TeamLevel_exp": avatar.get("teamExp", 0),
                 "TeamLevel_openLevel": max(team_levels(), default=1), "Reward_rewardLevel": reward_level(avatar.get("teamLevel", 1))}
        bags["bagWeapon"] = dict.fromkeys(weapons, 1)
        for saved, name, bag, _ in RECORDS.values():
            records = avatar.get(saved, {})
            props["Backpack_" + name] = {uid: {k: numbers(v) if isinstance(v, dict) else v for k, v in record.items()}
                                         for uid, record in records.items()}
            bags[bag] = dict.fromkeys(records, 1)
        props.update({"Backpack_" + bag: bag_property(grids) for bag, grids in bags.items()})
        self.new_day(tell=False)
        props.update({"Reward_" + kind: {int(control): times for control, (times, _) in self.counts(kind).items()}
                      for kind in COUNTS.values()})
        return props

    def open_box(self, box):
        """The player has opened a chest or touched a butterfly (OfflineTreasureBoxData)."""
        reward = entry("DestBoxRewardData", box.get("entityRewardIndex")).get("rewardID")
        if reward:
            self.give(reward)

    def give(self, reward):
        """Roll a reward, keep what it holds and show it, unless the player has had it too often."""
        session, avatar = self.session, self.session.avatar
        control, most, refresh = limit(reward) or (None, 0, None)
        if kind := COUNTS.get(refresh):
            self.new_day()
            times = self.counts(kind).get(str(control), (0,))[0] + 1
            if times > most:
                return
            self.counts(kind)[str(control)] = [times, today()]
            session.set_attr(session.avatar_id, ["Reward_" + kind, control], times)
        got = collections.defaultdict(list)
        shown = {}
        for (item, gear), number in roll(reward, avatar.get("teamLevel", 1)).items():
            cls, bag, most = items().get(item, (None, None, 0))
            if bag in RECORDS:
                got[RECORDS[bag][3]] += [uid for _ in range(number) if (uid := self.add_record(bag, item, gear))]
            elif cls == TEAM_XP:
                self.team_xp(number)
                shown[item] = number
            elif cls in WALLET or bag in BAGS:
                if number := self.add(cls, bag, item, number, most):
                    shown[item] = number
            else:
                session.log(f"reward {reward}: {number} x item {item} ({cls}) left out")
        gate.DB.save()
        session.set_props(session.avatar_id, {"Backpack_latestItems": avatar.get("latestItems", [])})
        if shown or got:
            session.entity_call("Item.OnReceiveItems", {reward: {BAG_OTHER: shown, **got}}, eid=session.avatar_id)

    def add(self, cls, bag, item, number, most):
        """More of something that is only a number. Returns how many fit."""
        owned = self.session.avatar.setdefault("items", {})
        had = owned.get(str(item), 0)
        if had < most:
            owned[str(item)] = min(had + number, most)
            where = ["Currency_currencyData"] if cls in WALLET else ["Backpack_" + BAGS[bag], "grids"]
            self.session.set_attr(self.session.avatar_id, [*where, item], owned[str(item)])
            self.latest(item)
        return owned.get(str(item), 0) - had

    def add_record(self, bag, item, gear):
        saved, name, grids, _ = RECORDS[bag]
        record = new_artifact(item, gear) if bag == ARTIFACT else new_mod(item)
        if record is None:
            self.session.log(f"item {item}: no such artifact in runtime/tables/ArtifactModuleLaunchData.json")
            return None
        record["uid"] = uid = gate.object_id().hex()
        self.session.avatar.setdefault(saved, {})[uid] = record
        self.session.set_attr(self.session.avatar_id, ["Backpack_" + name, uid], record)
        self.session.set_attr(self.session.avatar_id, ["Backpack_" + grids, "grids", uid], 1)
        self.latest(uid)
        return uid

    def seen(self, uid):
        """The player has looked at a new artifact in the inventory: its red dot goes."""
        record = self.session.avatar.get("artifacts", {}).get(uid)
        if record and record["isNew"]:  # it tells us twice
            record["isNew"] = False
            gate.DB.save()
            self.session.set_attr(self.session.avatar_id, ["Backpack_artifactFragmentData", uid, "isNew"], False)

    def latest(self, thing):
        old = [i for i in self.session.avatar.get("latestItems", []) if i != thing]
        self.session.avatar["latestItems"] = old[1 - LATEST:] + [thing]

    def team_xp(self, number):
        avatar = self.session.avatar
        level, xp = avatar.get("teamLevel", 1), avatar.get("teamExp", 0) + number
        while level + 1 in team_levels() and xp >= team_levels()[level]["exp"]:
            level, xp = level + 1, xp - team_levels()[level]["exp"]
        more = level > avatar.get("teamLevel", 1)
        avatar.update(teamLevel=level, teamExp=xp)
        avatar.setdefault("pub_info", {})["teamLevel"] = level  # for the character list
        self.session.set_props(self.session.avatar_id, {"TeamLevel_level": level, "TeamLevel_exp": xp,
                                                        "Reward_rewardLevel": reward_level(level)})
        if more:
            self.session.set_props(self.session.avatar_id, self.session.combat.props())
