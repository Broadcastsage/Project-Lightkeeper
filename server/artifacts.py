"""Artifacts: what a character wears besides his weapons, one in each of four places (docs/upgrades.md).

The client shows them and what they bring, and asks for one to be put on, taken off or refined. The server notes who wears
what (artifactDict in Role_roleData) and tells the client what it comes to for the character that the player is now:
- Artifact_effectAttr: the points of each attribute. The client makes numbers of them itself, such as how fast he reloads;
- Artifact_skillLevel and Artifact_suitSkillLevel: the levels of the skills that the artifacts and their attributes have;
- how much health and shield he has (combat.py).
Tables: ArtifactModuleLaunchData (what an artifact is), ArtifactAttrLaunchData (the attributes), ArtifactLevelExpLaunchData
(what a gear level counts for the Power), ArtifactStarLevelUpData (refining), ArtifactS5SuitData, and those which say what many
points together bring, for the highest gear level that he wears: ArtifactS4LevelUpData for the skills of the artifacts,
ArtifactS4AttrLevelUpData for those of the attributes, ArtifactS4ClassLevelExpData for the artifact class. ArtifactS4RandomGuaranteeData: refactoring."""
import collections
import math
import random

import combat
import gate
import relics
import rewards

SLOTS = 1, 2, 3, 4  # ArtifactTools.ArtifactSlotEnum
# What the attributes change (attributeLogicID, the numbers of AttributeData): how much health, shield, and how fast it comes back;
# the damage of Primary and Power weapons, of all abilities, of the two of a character, of Supers, and of an element (elementType);
# how much healing does; and how much less a hit hurts: every one, one from afar, one from nearby
HEALTH, SHIELD, RECOVERY = 1201, 1202, 1460
PRIMARY, POWER, ABILITIES, SIGNATURE, SUPERS = 1264, 1266, 1461, 1421, 1422
ELEMENTS = {1: 1406, 2: 1408, 3: 1407}  # Arc, Solar, Void
HEALING, TOUGH, FAR, CLOSE = 1285, 1281, 1337, 1339
LOCKED = 1  # ArtifactTools.ArtifactTagEnum
WISHED = 0.5  # how often an artifact becomes the one that he has wished for its place; ours, the client does not say it
SUIT_LEVELS = {2: 1, 4: 5}  # so many artifacts of a suit: the level of its skill (UConst.ArtifactSuitSkillLevel)
# An attribute has two parts, which the client shows as "60+90": what it was found with (fixAttr), and what refactoring has added. randAttr is both together
# Refining: Glimmer for each point; and above this gear level only a part of the points comes back
# (ARTIFACT_ENHANCE_GLIMMER_RATIO, ARTIFACT_ENHANCE_REVERT_LEVEL, ARTIFACT_ENHANCE_REVERT_BACK_RATE)
GLIMMER, PRICE, FULL_REFUND, REFUND = 2000001, 0.5, 60, 0.7
# Conversions, only for exotic artifacts (OpenArtifactCustomItem), one item each time: another attribute (Amorphous Dice), another set, other
# points that an attribute was found with, and more of them (ConstData.ARTIFACT_RANDOM_ATTR_ITEM_ID, _RAND_SUIT_, _VALUE_, _HIGH_VALUE_)
EXOTIC, DICE, SET_DICE, POINT_DICE, MORE_POINTS = 6, 4610302, 4610303, 4610304, 4610305
CONVERSIONS = ATTRIBUTE, POINTS, SET = "attrRandChangeResult", "attrValueRandResult", "suitRandResult"  # where the client looks for the result


def module(artifact):
    """What kind of artifact it is."""
    return combat.table("ArtifactModuleLaunchData").get(str(artifact["id"]), {})


def star(artifact, level=None):
    """What a refinement level of this artifact costs and brings."""
    table = combat.table("ArtifactStarLevelUpData").get(str(module(artifact).get("quality")), {}).get(str(artifact["level"]), {})
    return table.get(str(artifact["enLevel"] if level is None else level), {})


def attributes(artifact, which="randAttr"):
    """{attribute: points} of an artifact, in the order of the transfer pages."""
    return dict(sorted(rewards.numbers(artifact[which]).items()))


def refund(artifact):
    """What comes back of the points that refining has cost (ArtifactTools.GetProvideExpByStrengthen)."""
    spent = artifact["enExp"] + sum(star(artifact, level).get("exp", 0) for level in range(1, artifact["enLevel"] + 1))
    return spent * (1 if artifact["level"] <= FULL_REFUND else REFUND)


def points(worn):
    """The attributes of these artifacts together: {attribute: points} (EquipUtils.GetArtifactEffectAttrAllNew)."""
    total = collections.Counter()
    for artifact in worn:
        for attr, number in artifact["randAttr"].items():
            total[int(attr)] += int(number * (1 + star(artifact).get("atrAddRatio", 0)))
    return total


def reached(table, gear, value, name="value"):
    """How far so many points go: the level, and what it says there."""
    levels = combat.table(table).get(str(gear), {})
    level = sum(data[name] <= value for data in levels.values())
    return level, levels.get(str(level), {})


def bonus(attr, number, team_level):
    """What so many points of an attribute bring, for each thing that it changes: {thing: share} (ArtifactComponent.
    ChangePropertyParam). For some of them every point counts less than the one before, and less after team level 80."""
    data = combat.table("ArtifactAttrLaunchData").get(str(attr), {})
    found = {thing: data["value_PVE"][n] + data["value_PVE_Incremental"][n] * (number - 1) for n, thing in enumerate(data.get("attributeLogicID") or ())}
    for n, thing in enumerate(data.get("defAttributeLogicID") or ()):
        found[thing] = data["formulaX"][n] * number / (0.55 * number + 1.15 * max(team_level - 80, 0) + 90)
    return {thing: round(share, 4) for thing, share in found.items()}


def suit_skill(artifact):
    return combat.table("ArtifactS5SuitData").get(str(module(artifact).get("slotID")), {}).get(str(artifact.get("suitID")), {}).get("skillID")


def perk_level(worn, total=None):
    """The shared perk level of one character's equipped artifacts."""
    gear = max((artifact["level"] for artifact in worn), default=0)
    if total is None:
        total = points(worn)
    return reached("ArtifactS4LevelUpData", gear, sum(total.values()))[0]


def skills(worn):
    """The levels of what these artifacts can do: {skill: level}, with those of their attributes."""
    gear, total = max((artifact["level"] for artifact in worn), default=0), points(worn)
    level = perk_level(worn, total)
    levels = {module(artifact).get("skillID"): level for artifact in worn}
    for attr, number in total.items():
        levels[combat.table("ArtifactAttrLaunchData").get(str(attr), {}).get("skillID")] = reached("ArtifactS4AttrLevelUpData", gear, number)[0]
    levels.pop(None, None)
    return levels


def suits(worn):
    """The same for the suits, which need at least two artifacts."""
    count = collections.Counter(suit_skill(artifact) for artifact in worn if artifact.get("suitID"))
    return {skill: max(level for least, level in SUIT_LEVELS.items() if number >= least) for skill, number in count.items() if number >= min(SUIT_LEVELS)}


class Artifacts:
    """Those that a session's characters wear. Saved in avatar["roles"], next to their levels (relics.py)."""
    def __init__(self, session):
        self.session = session

    @property
    def owned(self):
        return self.session.avatar.setdefault("artifacts", {})

    def places(self, role):
        """What a character wears: {place: uid}, the place as text (characters.pack)."""
        return self.session.relics.saved(role).get("artifactDict", {})

    def worn(self, role):
        return [self.owned[uid] for uid in self.places(role).values() if uid in self.owned]

    def wearers(self, uid):
        """Which characters wear it, and where."""
        return [(role, int(place)) for role in self.session.relics.levels for place, other in self.places(role).items() if other == uid]

    @property
    def tags(self):
        """Those that the player has locked, or marked as something to throw away: {uid: tag}."""
        return self.session.avatar.setdefault("artifactTags", {})

    def kept(self, uid):
        """Whether it must not be used up."""
        return bool(self.wearers(uid)) or self.tags.get(uid) == LOCKED

    def tag(self, uid, tag=0):
        """The player has locked it, or marked it as something to throw away, or neither (0)."""
        if uid in self.owned and tag != self.tags.get(uid, 0):
            self.tags[uid] = tag
            if not tag:
                del self.tags[uid]
            gate.DB.save()
            self.session.set_attr(self.session.avatar_id, ["Backpack_artifactTag", uid], tag or None)

    # ---- the Challenger's Wish: which artifacts he would like to find in an activity ----
    @property
    def wishes(self):
        """{activity: {place: templateID}}, as the client says it (Artifact.SetArtifactWish): one artifact for each of the four places."""
        return self.session.avatar.setdefault("artifactWishes", {})

    def wish(self, gameplay, wanted):
        self.wishes[str(gameplay)] = {str(place): thing for place, thing in wanted.items()}
        gate.DB.save()
        self.session.set_attr(self.session.avatar_id, ["Artifact_launchWishDict", gameplay], wanted)

    def granted(self, item):
        """An artifact that he finds: this one, or as often as WISHED says the one that he has wished for its place here, as good as this one."""
        here = self.session.nine.tower or self.session.strikes.gameplay
        wanted, table = {*self.wishes.get(str(here), {}).values()}, combat.table("ArtifactModuleLaunchData")
        found = next((data for data in table.values() if data["itemID"] == item), None) if wanted else None
        if not found or random.random() >= WISHED:
            return item
        return next((data["itemID"] for data in table.values() if data["slotID"] == found["slotID"] and data["quality"] == found["quality"] and
                     wanted & {data["templateID"], data["id"], data["itemID"]}), item)

    # ---- what the client knows ----
    def props(self, role=None):
        """At the login, and when something about the character that the player is has changed."""
        worn = self.worn(role or self.session.characters.role)
        return {"Artifact_effectAttr": dict(points(worn)), "Artifact_skillLevel": skills(worn), "Artifact_suitSkillLevel": suits(worn)}

    def login(self):
        """What the client needs to know besides."""
        wishes = {int(gameplay): {int(place): thing for place, thing in wanted.items()} for gameplay, wanted in self.wishes.items()}
        for waiting in (self.offers, self.seen, *map(self.results, CONVERSIONS)):  # what is about an artifact that he has no more
            for uid in waiting.keys() - self.owned.keys():
                del waiting[uid]
        return {**self.props(), "Artifact_launchWishDict": wishes, "Backpack_artifactTag": dict(self.tags), "Artifact_attrRandResult": dict(self.offers),
                "Artifact_attrRandChangeDedup": dict(self.seen), **{"Artifact_" + kind: dict(self.results(kind)) for kind in CONVERSIONS}}

    def become(self):
        """The player is another character now, or this one wears something else."""
        session = self.session
        session.set_props(session.avatar_id, {**self.props(), **session.combat.grow()})

    def set(self, role, place, uid):
        places = self.session.relics.saved(role).setdefault("artifactDict", {})
        if uid:
            places[str(place)] = uid
        else:
            places.pop(str(place), None)
        self.session.set_attr(self.session.avatar_id, ["Role_roleData", role, "artifactDict", place], uid)

    def answer(self, role, call, *args):
        gate.DB.save()
        if role == self.session.characters.role:
            self.become()
        self.session.relics.measure(role)
        self.session.entity_call("Artifact." + call, role, *args, eid=self.session.avatar_id)
        self.session.handbook.check()

    # ---- on and off ----
    def put_on(self, role, things):
        """A character wears these now, and nobody else does: {place: uid}. Returns what was there before."""
        before = {}
        for place, uid in things.items():
            if role in self.session.relics.levels and uid in self.owned and module(self.owned[uid]).get("slotID") == place:
                for other, there in self.wearers(uid):
                    self.set(other, there, None)
                before[place] = self.places(role).get(str(place), "")
                self.set(role, place, uid)
        return before

    def put_off(self, role, *things):
        """And these no longer: their places. Returns what was there."""
        before = {place: self.places(role)[str(place)] for place in things if role in self.session.relics.levels and str(place) in self.places(role)}
        for place in before:
            self.set(role, place, None)
        return before

    # ---- refining ----
    def refined(self, artifact, things):
        """What these things, {item or uid: how many}, make of an artifact (EquipUtils.GetArtifactEnhanceResult): its new level,
        the points towards the next one, the price, and the points that are too many."""
        level, exp, price, had = artifact["enLevel"], artifact["enExp"], collections.Counter(), self.session.avatar.get("items", {})
        given = {thing: number if thing in self.owned else min(number, had.get(str(thing), 0)) for thing, number in things.items()}
        # Dust first, the small one before the big one, then the other artifacts, those of the lowest gear level first
        pile = [(size, item) for size, item in rewards.dust_sizes() if item in given]
        pile += [(rewards.worth(self.owned[uid])[0], uid) for uid in sorted(self.owned.keys() & given, key=lambda uid: self.owned[uid]["level"])]
        while True:
            step = star(artifact, level + 1)
            material, needed = step.get("additionalMaterials", (None, 0))
            if (level >= step.get("starMaxLevel", 0) or self.session.relics.team_level < step.get("teamLevel", 0)
                    or given.get(material, 0) < price[material] + needed):
                return level, 0, +price, exp
            for size, thing in pile:
                number = min(math.ceil(max(step["exp"] - exp, 0) / size), given[thing] - price[thing])
                price.update({thing: number, GLIMMER: int(number * size * PRICE)})
                exp += number * size
            if exp < step["exp"]:
                return level, exp, +price, 0
            price[material] += needed
            level, exp = level + 1, exp - step["exp"]

    def refine(self, uid, things):
        """The player makes an artifact better with dust and with other ones for the same place, which nobody wears."""
        artifact, belongings = self.owned.get(uid), self.session.rewards
        place = artifact and module(artifact).get("slotID")
        things = {thing: number for thing, number in things.items() if number > 0 and (thing not in self.owned or (
            thing != uid and module(self.owned[thing]).get("slotID") == place and not self.kept(thing)))}
        if not artifact:
            return
        level, exp, price, rest = self.refined(artifact, things)
        used = self.owned.keys() & price
        if price and belongings.spend({thing: number for thing, number in price.items() if thing not in used}):
            for other in used:
                belongings.lose(rewards.ARTIFACT, other)
            belongings.tell()
            self.change(uid, enLevel=level, enExp=exp)
            if rest:
                belongings.give(ArtifactEquipLevelOver=rewards.dust(rest))  # UConst.RoleAddSrc
            self.session.entity_call("Artifact.StrengthenArtifactRes", uid, eid=self.session.avatar_id)

    def unrefine(self, uid):
        """He takes it back, and gets dust for it."""
        artifact = self.owned.get(uid)
        if artifact and (exp := refund(artifact)):
            self.change(uid, enLevel=0, enExp=0)
            self.session.rewards.give(ArtifactRevertRefine=rewards.dust(rewards.rounded(exp)))
            self.session.entity_call("Artifact.RevertRefineCB", uid, eid=self.session.avatar_id)

    # ---- refactoring ----
    def refactor(self, uid, locked, things):
        """ARTIFACT REFACTOR: for dust and other materials the attributes get more points, each of them so many from randLow to randHigh, up
        to refinedMax. The price goes by the points that refactoring has added so far (ArtifactTools.GetArtifactPolishingConfig). The table
        has no middle value for the draw: halfway is ours. Auto-Refactor is the client's, which asks again and again."""
        artifact, sizes = self.owned.get(uid), {item: size for size, item in rewards.dust_sizes()}
        if not artifact:
            return
        now, base, gear = attributes(artifact), attributes(artifact, "fixAttr"), str(artifact["level"])
        added = {attr: number - base.get(attr, 0) for attr, number in now.items()}
        most = combat.table("ArtifactAttrIntervalRandomData").get(gear, {}).get("refinedMax", 0)
        open_ones = [attr for attr, number in added.items() if number < most and attr not in locked]
        average = sum(added.values()) // max(len(added), 1)
        steps = combat.table("ArtifactS4RandomGuaranteeData").get(gear, {})
        step = steps.get(str(max((int(least) for least in steps if int(least) <= average), default="")))
        dust = {item: number for item, number in things.items() if item in sizes and number > 0}
        exp = sum(sizes[item] * number for item, number in dust.items())
        if not step or not open_ones or exp < step["exp"]:
            return
        material, needed = step.get("additionalMaterials", (None, 0))
        with gate.DB.whole():
            if not self.session.rewards.spend({**dust, **({material: needed} if needed else {}), GLIMMER: math.ceil(exp * PRICE)}):
                return
            low, high = step["randLow"], step["randHigh"]
            for attr in open_ones:
                more = min(max(round(random.gauss((low + high) / 2, step["randStd"])), low), high)
                now[attr] = base.get(attr, 0) + min(added[attr] + int(more), most)
            self.change(uid, randAttr=now)
        self.session.entity_call("Artifact.AttributeRandomRes", uid, eid=self.session.avatar_id)

    # ---- transfers: they use up another artifact, of the same kind and just as rare ----
    @property
    def offers(self):
        """What the player has not decided about yet: {uid: [one of its attributes, the one that would take its place]}."""
        return self.session.avatar.setdefault("artifactOffers", {})

    def use_up(self, uid, other):
        """The player pays with that other artifact, and with what CostData says. Returns what it was."""
        kinds = [module(self.owned[each]) for each in (uid, other) if each in self.owned]
        if uid == other or len({(kind["templateID"], kind["quality"]) for kind in kinds}) != 1 or len(kinds) < 2 or self.kept(other):
            return None
        if not self.session.rewards.spend(relics.price(f"artifact_transfer_{kinds[0]['quality']}")):  # ArtifactTransferData
            return None
        gone = self.session.rewards.lose(rewards.ARTIFACT, other)
        self.session.rewards.tell()
        return gone

    def other_attribute(self, uid, other):
        """ATTRIBUTE TRANSFER. The client says "one not-repeated attribute at random": one that only the other artifact has takes the
        place of one that only this one has, and its points. The player looks at it and decides."""
        mine, theirs = [set(attributes(self.owned[each])) if each in self.owned else set() for each in (uid, other)]
        if uid in self.results(ATTRIBUTE):  # he has to decide about that first: both could bring the same attribute
            return
        if mine != theirs and self.use_up(uid, other):
            self.offers[uid] = [random.choice(sorted(mine - theirs)), random.choice(sorted(theirs - mine))]
            gate.DB.save()
            self.session.set_attr(self.session.avatar_id, ["Artifact_attrRandResult", uid], self.offers[uid])
            self.session.entity_call("Artifact.TransferArtifactRes", uid, eid=self.session.avatar_id)

    def decide(self, uid, take):
        if offer := self.offers.pop(uid, None):
            self.session.set_attr(self.session.avatar_id, ["Artifact_attrRandResult", uid], None)
            old, new = offer if take else (0, 0)
            if uid not in self.owned or new in attributes(self.owned[uid]):  # it is gone, or has that one by now
                return gate.DB.soon()
            self.change(uid, **{name: {new if attr == old else attr: number for attr, number in attributes(self.owned[uid], name).items()}
                                for name in ("randAttr", "fixAttr")})

    # ---- conversions: the player looks at the result, and keeps it or not; the item is gone either way ----
    def results(self, kind):
        """What he has not decided about yet: {uid: [before, after]}, for points with the attribute first."""
        return self.session.avatar.setdefault("artifactConversions", {}).setdefault(kind, {})

    @property
    def seen(self):
        """{uid: the attributes that the dice have shown}. They do not come again before all the others have
        (ArtifactSelectAttrTips.SetData)."""
        return self.session.avatar.setdefault("artifactSeen", {})

    def convert(self, kind, uid, item, draw):
        """draw(artifact) says what comes. While a result waits he gets that one again, for nothing."""
        artifact, waiting = self.owned.get(uid), self.results(kind)
        if not artifact or module(artifact).get("quality") != EXOTIC or uid in self.offers:
            return
        if uid not in waiting:
            result = draw(artifact)
            with gate.DB.whole():
                if not result or not self.session.rewards.spend({item: 1}):
                    return
                waiting[uid] = result
                if kind == ATTRIBUTE:
                    seen = self.seen.get(uid, [])
                    self.seen[uid] = [result[1]] if result[1] in seen else [*seen, result[1]]
                gate.DB.save()
        if kind == ATTRIBUTE:
            self.session.set_attr(self.session.avatar_id, ["Artifact_attrRandChangeDedup", uid], self.seen.get(uid, []))
        self.session.set_attr(self.session.avatar_id, ["Artifact_" + kind, uid], waiting[uid])

    def convert_attribute(self, uid, attr):
        """RANDOM CONVERSION: another attribute of its slot in the place of this one, which the player has chosen."""
        def draw(artifact):
            now = attributes(artifact)
            pool = [data for data in rewards.entry("ArtifactAttrPoolLaunchData", module(artifact)["attrPoolID"]).values() if data["attributeID"] not in now]
            pool = [data for data in pool if data["attributeID"] not in self.seen.get(uid, [])] or pool
            return [attr, rewards.weighted(pool)["attributeID"]] if attr in now and pool else None
        self.convert(ATTRIBUTE, uid, DICE, draw)

    def convert_points(self, uid, attr, more=False):
        """The points that this attribute was found with are drawn again; more: they do go up."""
        def draw(artifact):
            base, size = attributes(artifact, "fixAttr").get(attr, 0), combat.table("ArtifactAttrIntervalRandomData").get(str(artifact["level"]))
            if attr not in attributes(artifact) or not size or base >= size["high"]:
                return None
            return [attr, base, min(max(round(random.gauss(size["mid"], size["std"])), size["low"], base + 1 if more else 0), size["high"])]
        self.convert(POINTS, uid, MORE_POINTS if more else POINT_DICE, draw)

    def convert_set(self, uid):
        def draw(artifact):
            sets = [data for data in rewards.entry("ArtifactS5SuitData", module(artifact)["slotID"]).values() if data["suitID"] != artifact.get("suitID")]
            return [artifact["suitID"], rewards.weighted(sets)["suitID"]] if artifact.get("suitID") else None
        self.convert(SET, uid, SET_DICE, draw)

    def settle(self, kind, uid, keep):
        """Kept, if the artifact is still as it was then: the new attribute has the points of the old one, also those of refactoring."""
        result, artifact = self.results(kind).pop(uid, None), self.owned.get(uid)
        if not result:
            return
        self.session.set_attr(self.session.avatar_id, ["Artifact_" + kind, uid], None)
        what = {}
        if keep and artifact:
            old, new = result[0], result[-1]
            total, base = attributes(artifact), attributes(artifact, "fixAttr")
            if kind == SET:
                what = {"suitID": new} if artifact.get("suitID") == old else {}
            elif kind == POINTS and old in total and base.get(old, 0) == result[1]:
                what = {"randAttr": {**total, old: total[old] - result[1] + new}, "fixAttr": {**base, old: new}}
            elif kind == ATTRIBUTE and old in total and new not in total:
                what = {name: {new if attr == old else attr: number for attr, number in numbers.items()} for name, numbers in (("randAttr", total), ("fixAttr", base))}
        if what:
            self.change(uid, **what)
        else:
            gate.DB.soon()  # if this is lost, he is asked again

    def other_points(self, uid, other, refined):
        """POINT TRANSFER: the points of the other one, in their order, on the attributes of this one (as
        CharacterArtifactTransferPointUI shows it). refined: also those on top of its own ones (fixAttr)."""
        if gone := self.use_up(uid, other):
            names, on_top = attributes(self.owned[uid]), gone if refined else self.owned[uid]
            own = [attributes(gone, "fixAttr").get(attr, 0) for attr in attributes(gone)]
            more = [number - attributes(on_top, "fixAttr").get(attr, 0) for attr, number in attributes(on_top).items()]
            self.change(uid, randAttr={attr: a + b for attr, a, b in zip(names, own, more)}, fixAttr={attr: a for attr, a in zip(names, own) if a})
            self.session.entity_call("Artifact.TransferArtifactRes", uid, eid=self.session.avatar_id)

    def change(self, uid, **what):
        """Something about an artifact is different now, and with it the character who wears it."""
        self.owned[uid].update(what)
        for name, value in what.items():
            self.session.set_attr(self.session.avatar_id, ["Backpack_artifactFragmentData", uid, name], value)
        gate.DB.save()
        for role, _ in self.wearers(uid):
            if role == self.session.characters.role:
                self.become()
            self.session.relics.measure(role)
        self.session.handbook.check()

    # ---- what they bring ----
    def bonuses(self, role=None):
        """What all the attributes of what he wears bring: {thing: share}."""
        found = collections.Counter()
        for attr, number in points(self.worn(role or self.session.characters.role)).items():
            found.update(bonus(attr, number, self.session.relics.team_level))
        return found

    # ---- Power ----
    def power(self, role):
        """What they count for the Power of a character (ScoreUtils.CalArtifactScoreNew)."""
        worn, total = self.worn(role), points(self.worn(role))
        gear = max((artifact["level"] for artifact in worn), default=0)
        kinds, attrs = combat.table("ArtifactLevelExpLaunchData"), combat.table("ArtifactAttrLaunchData")
        together = reached("ArtifactS4LevelUpData", gear, sum(total.values()))[1].get("power", 0)
        return (sum(kinds.get(str(module(artifact).get("quality")), {}).get(str(artifact["level"]), {}).get("power", 0) + together for artifact in worn)
                + sum(int(number * attrs.get(str(attr), {}).get("power", 1)) for attr, number in total.items())
                + sum(reached("ArtifactS4AttrLevelUpData", gear, number)[1].get("power", 0) for number in total.values())
                + sum(combat.table("ArtifactS4LevelUpData").get(str(gear), {}).get(str(level), {}).get("power", 0) for level in suits(worn).values())
                + self.artifact_class(worn).get("power", 0))

    def artifact_class(self, worn=None):
        """All the points together make a class, from a certain team level on: more health, shield, defence and damage."""
        worn, least = self.worn(self.session.characters.role) if worn is None else worn, combat.table("ArtifactGildExpData").get("1", {}).get("teamLevel", 0)
        if not worn or self.session.relics.team_level < least:
            return {}
        return reached("ArtifactS4ClassLevelExpData", max(artifact["level"] for artifact in worn), sum(points(worn).values()), "attrValue")[1]


class Handlers:
    """The client's calls on the Artifacts page, for GateSession."""
    def cs_Artifact__SetArtifactWish(self, eid, gameplay, wanted, *rest):
        self.artifacts.wish(gameplay, wanted if isinstance(wanted, dict) else dict(enumerate(wanted or (), 1)))

    def cs_Artifact__PutOnArtifactFragment(self, eid, role, place, uid, *rest):
        if before := self.artifacts.put_on(role, {place: uid}):
            self.artifacts.answer(role, "PutOnRefresh", place, uid, before[place])

    def cs_Artifact__PutOnArtifactFragmentQuick(self, eid, role, things, *rest):
        if before := self.artifacts.put_on(role, things):
            self.artifacts.answer(role, "PutOnAllRefresh", {place: things[place] for place in before})

    def cs_Artifact__PutOffArtifactFragment(self, eid, role, place, *rest):
        if before := self.artifacts.put_off(role, place):
            self.artifacts.answer(role, "PutOffRefresh", place, before[place])

    def cs_Artifact__PutOffArtifactFragmentQuick(self, eid, role, *rest):
        if self.artifacts.put_off(role, *SLOTS):
            self.artifacts.answer(role, "PutOffAllRefresh")

    def cs_Artifact__RefineArtifact(self, eid, uid, things, *rest):
        self.artifacts.refine(uid, things)

    def cs_Artifact__RevertRefine(self, eid, uid, *rest):
        self.artifacts.unrefine(uid)

    def cs_Artifact__AttributeRandom(self, eid, uid, locked, things, *rest):
        self.artifacts.refactor(uid, locked or (), things)

    def cs_Artifact__RandAttrID(self, eid, uid, other, *rest):
        self.artifacts.other_attribute(uid, other)

    def cs_Artifact__RandAttrIDConfirm(self, eid, uid, take, *rest):
        self.artifacts.decide(uid, take)

    def cs_Artifact__TransferAttr(self, eid, uid, other, refined=False, *rest):
        self.artifacts.other_points(uid, other, refined)

    def cs_Artifact__AttrRandChange(self, eid, uid, attr, *rest):
        self.artifacts.convert_attribute(uid, attr)

    def cs_Artifact__ConfirmAttrRandChange(self, eid, uid, keep, *rest):
        self.artifacts.settle(ATTRIBUTE, uid, keep)

    def cs_Artifact__RandAttrValue(self, eid, uid, attr, *rest):
        self.artifacts.convert_points(uid, attr)

    def cs_Artifact__RandAttrHighValue(self, eid, uid, attr, *rest):
        self.artifacts.convert_points(uid, attr, more=True)

    def cs_Artifact__ConfirmRandAttrValue(self, eid, uid, keep, *rest):
        self.artifacts.settle(POINTS, uid, keep)

    def cs_Artifact__RandSuit(self, eid, uid, *rest):
        self.artifacts.convert_set(uid)

    def cs_Artifact__ConfirmRandSuit(self, eid, uid, keep, *rest):
        self.artifacts.settle(SET, uid, keep)

    def cs_Backpack__SetArtifactTag(self, eid, uid, tag, *rest):
        self.artifacts.tag(uid, tag)
