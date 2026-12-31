"""Morgran's Prey (Activities > Adventures, docs/prey.md): five rounds of a minute and a half against waves of enemies. In each one the player needs
a number of points. Before it he chooses one of two mutators, which make the enemies harder and worth more, and they all stay.

What the live server did with the mutators is known only by what the client says about each: that is done here for some of them
(EFFECTS), and how much it is, where the text has no number, is ours.

Tables of the client: MutatorDungeonConfData (rounds, seconds, points), MutatorsData, MutatorMonsterScoreData and MutatorPlaySkillScoreData (what a
kill is worth), GameplayModifierData (the numbers of some mutators: params), and the level scripts of the waves, one for each of the three areas
(Mutator_JSC_corridor), and one more for its bosses. They have the groups, their places and their order. Who belongs to a group only its name
says (KINDS)."""
import functools
import json
import math
import os
import random
import re
import time

import combat
import gate
import ground
import handling
import missions
import solo

TYPE = 7  # ActivityRuleData.gameplayType
ENTITY = "MutatorDataEntity"
HARD = "MutatorHighDifficultyDataEntity"  # the one of the hardest form
NUMBERS = {"lake": "1", "corridor": "2", "factory": "3"}
AREAS = "corridor", "factory", "lake"  # by the last digit of MutatorDungeonConfData.normalRegionsID
WAVES = "Mutator_JSC_"
BOX = "关底宝箱"
CHOOSE, SHOWN = 20.0, 9.0  # seconds that the client counts down for him to choose, and shows what he has got before he goes to the enemies
DRAWN = 2.0  # seconds until the window has drawn another mutator
READY = 6.0  # seconds until a round begins; ours
STREAK = 8.0  # seconds between two special kills of a streak (KILL_STREAK_TIME of the client)
CROWD, LEFT = 18, 3  # so many enemies at the same time, and so few are left when the next group comes; ours
BESIDE = 14.0  # metres: from where he comes to an area the enemies can walk to places that are so near; ours
MISSED = -1.0
SPECIAL = 1, 2, 3, 4, 5  # MutatorPlaySkillScoreData: in the air, precise, with a signature ability, unscathed, with the Super
AIRBORNE, PRECISE, SIGNATURE, UNSCATHED, SUPER = SPECIAL
UNHURT = 5.0  # seconds without a wound for an unscathed kill; ours
AGAIN, OTHER = 1, 2  # Mutator.SelectRetry
EASY = 3  # MutatorsData.mutatorCatagory of those on the left; the harder ones are on the right
STYLES = {"": 4, "近战": 2, "狙击": 2, "精英": 2, "飞行": 1}  # how the enemies of a round fight, and how often each is; ours

# The mutators that do something here, by their number in MutatorsData. Base enemies are the common ones, powerful the others
RAMPAGE, BLAST, PULSE, MANIA, GLASS, HELMET, IMPACT, NUKE, INJECTION = 1001, 1002, 1006, 1007, 1021, 1024, 1101, 1105, 1106
DIZZY, GROWTH, GENES, SICK, ENTANGLED, ALARM, CHAMELEON, LYSIS, ARMOR, SWEET = 1014, 1107, 1108, 1115, 1117, 1118, 1119, 1120, 1121, 1122
BUDDIES, REBUILT, SAFEGUARD = 1010, 1011, 1023
MEDIC = 1110
MEDICS = {"Cabal": "Morgran_Cabal_Psion_SniperRifle_Elite", "Fallen": "Morgran_Fallen_Dreg_Pistol_Elite",
          "Hive": "Morgran_Hive_Acolyte_Shredder_Elite", "Vex": "Morgran_Vex_Goblin_SlapRifle_Elite"}
EFFECTS = (MEDIC, RAMPAGE, BLAST, PULSE, MANIA, GLASS, HELMET, IMPACT, NUKE, INJECTION, DIZZY, GROWTH, GENES, SICK, ENTANGLED, ALARM, CHAMELEON, LYSIS,
           ARMOR, SWEET, BUDDIES, REBUILT, SAFEGUARD)
BOOMS = {BLAST: (0.3, 4.0, 100.0), MANIA: (1.5, 5.0, 150.0), NUKE: (3.0, 9.0, 250.0)}  # seconds, metres, damage; ours but for the 1.5

APART, RISEN = 8.0, 0.5  # mutatorGemini01: seconds in which both of a pair must fall, and the health with which one comes back
REBUILDS, REBUILT_TO = 7.0, 0.5  # seconds (text of 1011), and mutatorDeathRecombine01: healRatio
GUARDS = 5.0  # metres (text of 1023)

# The words in the name of a group, by race: who that is, and how many. The first that fits. Names of the makers are left as they are
KINDS = {
    "Fallen": (("狙击", "Vandal_WireRifle", 2), ("长矛", "Wretch_Spear", 3), ("劫匪", "Dreg_Pistol", 3), ("暴徒", "Marauder_Blade", 2),
               ("小队", "Dreg_Pistol", 4), ("飞机", "Shank_Pistol", 3), ("近战", "Captain_Blade", 1), ("精英", "Captain_Rifle", 1),
               ("", "Vandal_Rifle", 3)),
    "Cabal": (("狙击", "Psion_SniperRifle", 2), ("狗", "WarBeast_Default", 3), ("盾哥", "Phalanx_SlugRifle", 2), ("机枪", "Colossus_HeavySlugThrower", 1),
              ("火枪", "Incendior_MagmaThrower", 1), ("刀哥|近战", "Gladiator_Cleaver", 1), ("百夫长", "Centurion_Bolter", 1), ("炮台", "Scorpius_Default", 1),
              ("士兵", "Legionary_SlugRifle", 3), ("精英", "Centurion_BFG", 1), ("", "Legionary_SlugRifle", 3)),
    "Hive": (("狙击", "Acolyte_SoulfireRifle", 2), ("怨魂|狗", "Thrall_Default", 3), ("自爆", "Thrall_Cursed", 2), ("女巫", "Wizard_Default", 1),
             ("死灵|眼睛", "Shrieker_Default", 1), ("欧哥", "Ogre_Default", 1), ("盾哥|刀哥|近战", "Knight_Cleaver", 1), ("骑士", "Knight_Splinter", 1),
             ("精英", "Knight_Boomer", 1), ("", "Acolyte_Shredder", 3))}
ORDER = "第一波|引入", "第二波|主要", "循环"  # the waves of a place, by the name of what they are in

import hardprey  # noqa: E402 (it needs the names above)


def conf(gameplay):
    return combat.table("MutatorDungeonConfData").get(str(gameplay), {})


@functools.lru_cache(None)
def script(name):
    try:
        with open(os.path.join(missions.LEVELS, name + ".json"), encoding="utf-8") as f:
            return json.load(f)["Entities"]
    except OSError:
        return {}


def entity(place):
    return combat.table("DungeonData").get(str(place), {}).get("dataEntity")


def dungeon(gameplay):
    """That of an activity which can be played here: the waves are there."""
    rule = combat.table("ActivityRuleData").get(str(gameplay), {})
    place = next(iter(rule.get("dungeonList") or []), None) if rule.get("gameplayType") == TYPE and conf(gameplay) else None
    if entity(place) not in (ENTITY, HARD):
        return None
    if entity(place) == HARD:
        # The same map can serve ordinary five-round activities and the hardest form.
        data = conf(gameplay)
        if data.get("hardcoreConfID"):
            if not (hardprey.rules(gameplay) and hardprey.rows("MutatorChallengeConfData")):
                return None
        elif not (data.get("maxScore") and data.get("maxRound")):
            return None
    return place if missions.script(place) and all(script(WAVES + area) and script(f"{WAVES}{area}_boss") for area in AREAS) else None


def scripts():
    """For DRGATE_LEVELS (enemies.py)."""
    return [name for area in AREAS for name in (WAVES + area, f"{WAVES}{area}_boss")] + ["Mutator_Iron_Total", "Mutator_HardCore_Total", "Mutator_HardCore_TotalFar"]


def names(things, thing):
    """What a thing is called, and all that it is in, from the inside."""
    found = []
    while thing:
        found.append(thing["Edit"].get("editName") or "")
        thing = things.get(thing["Edit"].get("parent"))
    return found


def who(race, name):
    """The enemies of a group: their prefabs."""
    kind, number = next((kind, number) for words, kind, number in KINDS[race] if re.search(words, name))
    known = combat.table("BasePrefab/MonsterPrefab")
    ranks = ("Elite", "Normal") if "精英" in name else ("Normal", "Elite")
    forms = [form for form in (f"Common_{race}_{kind}_{rank}" for rank in ranks) if form in known]
    return forms[:1] * (1 if "精英" in name else number)


@functools.lru_cache(None)
def groups(area, boss=False, barriers=False):
    """The groups of an area: {(race, style): {place: [[(prefabs, spot, direction)] for each wave]}}. Those with "洋葱" belong to a mutator."""
    things, found = script(f"{WAVES}{area}_boss" if boss else WAVES + area), {}
    for thing in things.values():
        if thing["Type"] != "BatchSpawn" or not missions.place(thing):
            continue
        name, *around = names(things, thing)
        inside = " ".join(around)
        race = next((race for race in KINDS if race in inside), None)
        number = next((at for at, words in enumerate(ORDER) if re.search(words, around[0] if around else "")), None)
        if not race or number is None or ("洋葱" in name) != barriers:
            continue
        style = next((style for style in STYLES if style and f"{race}{style}" in inside), "")
        place = name.split("-")[0] if not boss else ""
        waves = found.setdefault((race, style), {}).setdefault(place, [[], [], []])
        waves[number].append((who(race, name), tuple(missions.place(thing)), missions.turn(things, thing)))
    return found


@functools.lru_cache(None)
def lanes(area):
    """Where the enemies of an area can walk."""
    things = [thing for name in (WAVES + area, f"{WAVES}{area}_boss") for thing in script(name).values()]
    return ground.lanes([missions.place(thing) for thing in things if thing["Type"] in ("BatchSpawn", "Monster") and missions.place(thing)],
                        [[node["Property"]["node"] for node in thing["Property"].get("nodeList") or ()] for thing in things
                         if thing["Type"] == "MonsterAIPath"])


def bosses(area):
    """{race: (prefab, spot, direction)}"""
    things = script(f"{WAVES}{area}_boss")
    return {race: (thing["PrefabID"], tuple(missions.place(thing)), missions.turn(things, thing)) for thing in things.values()
            if thing["Type"] == "Monster" for race in KINDS if f"_{race}_" in thing.get("PrefabID", "")}


def start(place):
    """Where he begins: (place, direction)."""
    things = missions.script(place)
    return next((tuple(missions.place(thing)), math.radians(missions.turn(things, thing))) for thing in things.values()
                if thing["Type"] == missions.BORN)


def params(mutator):
    """The numbers that the tables have for a mutator."""
    perk = (combat.table("MutatorsData").get(str(mutator), {}).get("perk") or [None])[0]
    return combat.table("GameplayModifierData").get(perk, {}).get("params") or {}


def tier(prefab):
    """How great an enemy is, as the tables of points call it."""
    number = combat.table("BasePrefab/MonsterPrefab").get(prefab, {}).get("numericTier", 1)
    return number, combat.table("MonsterRank").get(str(number), {}).get("Property", {}).get("rank", "Normal")


def supply_at(place, arrival):
    """The box with the same pair of numbers as the arrival point. Older scripts may lack it."""
    if not isinstance(place, int):
        return None
    things = missions.script(place)
    for point in things.values():
        if point["Type"] != "ProcessRebornPoint" or tuple(missions.place(point)) != tuple(arrival):
            continue
        route = re.sub("[^0-9-]", "", point["Edit"].get("editName") or "")
        if re.fullmatch("[123]-[123]", route):
            for key, item in things.items():
                if item["Type"] == "InteractEntity" and item["Edit"].get("editName") == "弹药箱" + route:
                    return key, item


def way_in(place, area, before):
    """Where he comes to an area from another one: (position, direction). The points are called "复活点 1-2": 1 is the lake, 2 the corridor,
    3 the factory."""
    things, numbers = missions.script(place), NUMBERS
    points = {re.sub("[^0-9-]", "", thing["Edit"].get("editName") or ""): thing for thing in things.values() if thing["Type"] == "ProcessRebornPoint"}
    fits = [thing for name, thing in sorted(points.items()) if name.endswith("-" + numbers[area])]
    thing = points.get(f"{numbers.get(before)}-{numbers[area]}") or random.choice(fits)
    return tuple(missions.place(thing)), math.radians(missions.turn(things, thing))


def offers(chosen):
    """The two mutators that he can choose from before a round: an easy one and a harder one. Which ones the live server had in its groups is not
    known: here it is those that do something (EFFECTS), without those that do not go with the ones he has."""
    table = combat.table("MutatorsData")
    out = {*chosen, *(int(other) for one in chosen for other in table[str(one)].get("conflict") or ())}
    found = [one for one in EFFECTS if str(one) in table and one not in out and not set(chosen) & set(table[str(one)].get("conflict") or ())]
    random.shuffle(found)
    found.sort(key=lambda one: table[str(one)].get("mutatorCatagory") != EASY)
    return [found[0], found[-1]] if len(found) > 1 else []


def drop_mine(session, mines, spot, now):
    props = {"charid": "s4850", "Interact_enable": 0, "GuideUI_visible": 1, "GuideUI_style": 1}
    eid = session.create_in_space("InteractEntity", props, spot)
    mines[eid] = spot, now + 1


def triggered(session, mines, now):
    for eid, (spot, armed) in list(mines.items()):
        if now < armed:
            continue
        caught = [] if now >= armed + 8 else [one for one in session.crew.standing() if one.position and math.dist(spot, one.position) <= 2]
        if caught or now >= armed + 8:
            session.remove_entity(eid)
            del mines[eid]
            yield from caught


def slow(one, value):
    for pace in handling.PACES:
        one.set_attr(one.avatar_id, [handling.ATTR, f"{pace}@add@Prey@entity"], value)


class Prey:
    """The run of a session's player. If there are several (crew.py), it is that of the host, and the others have the same one."""
    box = BOX

    def __init__(self, session):
        self.session = session
        self.webs, self.slowed = {}, {}
        self.leave()

    def leave(self):
        self.webs.clear()  # the space and its entities have gone
        self.gameplay, self.data, self.plan, self.until = None, None, None, 0.0
        self.round, self.score, self.most, self.chosen, self.offer = 0, 0, 0, [], []
        self.special, self.streak, self.last, self.running = AIRBORNE, 0, 0.0, False
        self.at = None  # where this round is: position, yaw
        self.area = None
        self.supply, self.supplied = None, set()  # one magazine for each player per attempt
        self.hardest = None  # hardprey.Hard, in the hardest form
        self.by = self.session  # who has hit or killed an enemy just now
        self.votes, self.agreed = {}, []  # session -> what he has tapped in the window; those who have confirmed it
        self.vote, self.sure, self.taught = None, False, set()  # taught: the areas where the enemies know their way
        self.waves, self.stock = [], []  # the groups that are still to come in this round, and all of them
        self.calm()

    def calm(self):
        """Nothing goes on that a mutator has begun."""
        for eid in self.webs:
            self.session.remove_entity(eid)
        self.webs.clear()
        for one in self.slowed:
            slow(one, None)
        self.slowed.clear()
        self.soon = []  # (when, what, *with what)
        self.born, self.struck_at, self.dizzy = {}, {}, set()  # enemy -> since when, when it was hit last; those that a blow has hit
        self.colours = {}  # enemy -> (the element that does not hurt it, since when)
        self.pairs, self.risen = {}, set()  # enemy -> the one it is linked with; those that came back
        self.rebuilds = {}  # enemy -> until when it gets its health back. It does so once
        self.medic = None
        self.sick, self.healed = {}, 0.0  # session -> until when nothing heals that player; when the enemies were healed last

    def run(self):
        """The properties of its data entity, for the beginning."""
        more = {"roundChallenge": 0, "challengeStartTime": MISSED, "challengeEndTime": MISSED, "challengeState": 0, "challengeCurValue": 0,
                "challengeTargetValue": 0, "roundSettlementTime": 0.0, "roundSettlementDuration": 0.0} if self.entity == HARD else {}
        return {**more, "curRound": 0, "maxRound": conf(self.session.strikes.gameplay)["maxRound"], "roundDuration": self.seconds, "curScore": 0,
                "maxScore": self.goal, "lastRoundMaxScore": 0, "curKillStreakLevel": 0, "killStreakTime": 0.0,
                "roundStartTime": 0.0, "roundEndTime": 0.0, "curMutator1": 0, "curMutator2": 0,
                "curMutator3": 0, "mutatorsChoseTime": MISSED, "retryChoseTime": MISSED,
                "mutator1List": [], "mutator2List": [], "mutator3List": [], "confirmList": [], "againList": [], "changeAgainList": [],
                "selectedMutators": []}

    @property
    def hard(self):
        return self.entity == HARD and bool(conf(self.session.strikes.gameplay).get("hardcoreConfID"))

    @property
    def entity(self):
        return entity(dungeon(self.session.strikes.gameplay)) or ENTITY

    @property
    def seconds(self):
        if self.hardest:
            return self.hardest.seconds(self.round)
        return float(conf(self.session.strikes.gameplay).get("roundDuration", 90))

    @property
    def goal(self):
        """The points that a round needs."""
        if self.hard:
            return self.hardest.goal(self.round) if self.hardest else 0
        return solo.points(self.session, conf(self.session.strikes.gameplay)["maxScore"][0])

    @property
    def before(self):
        """The points that he has at the beginning of a round. In the hardest form those of all rounds are added up."""
        return self.hardest.total if self.hardest else 0

    def tell(self, **props):
        self.session.set_props(self.data, props)

    def lists(self, name, values):
        """The client only listens to a list when one of its elements changes."""
        mine = self.shown.setdefault(name, [])
        while mine and mine != values[:len(mine)]:
            self.session.list_pop(self.data, name, len(mine) - 1)
            mine.pop()
        for value in values[len(mine):]:
            self.session.list_append(self.data, name, value)
            mine.append(value)

    def begin(self, data):
        self.leave()
        self.gameplay, self.data, self.shown = self.session.strikes.gameplay, data, {}
        self.special = random.choice(SPECIAL)
        if self.hard:
            self.hardest = hardprey.Hard(self)
        for one in self.session.crew.members():
            one.set_props(one.avatar_id, {"Mutator_playSkillScoreID": self.special})
        self.plan, self.until = (self.hardest or self).game(), time.monotonic() + 3.0

    def open(self):
        """Whether somebody can still come into it (Strikes.open)."""
        return self.data is not None and self.plan is not None

    def welcome(self, one):
        """Somebody has come after the beginning. The points and the mutators he has from the data entity, which all have; the goal stays as it was."""
        one.set_props(one.avatar_id, {"Mutator_playSkillScoreID": self.special})
        if self.at:
            one.back = self.at

    def tick(self, now):
        if self.plan and now >= self.until:
            self.until = now + next(self.plan, math.inf)
        for event in [event for event in self.soon if event[0] <= now]:
            self.soon.remove(event)
            event[1](*event[2:])
        if self.running and (self.webs or self.slowed or self.has(3221)):
            self.snares(now)
        if self.hardest and self.running:
            self.hardest.tick(now)
        if GENES in self.chosen and now > self.healed + 0.5:
            self.healed = now
            for enemy in self.session.enemies.alive():
                if self.base(enemy) and now - self.struck_at.get(enemy.eid, -math.inf) < 3:
                    self.mend(enemy.eid, 0.05)

    # ---- the course ----
    def game(self):
        rounds, area, place = conf(self.gameplay)["maxRound"], None, self.session.dungeon
        for self.round in range(1, rounds + 1):
            before, area = area, random.choice([one for one in AREAS if one != area])
            spot = way_in(place, area, before)
            yield from self.choose()
            yield from self.play(area, self.round == rounds, spot)
            while self.score < self.most:
                yield from self.ask()
                yield from self.play(area, self.round == rounds, spot)
        while self.session.combat.dead:
            yield 0.5
        self.together(*start(place))  # where the chest is
        yield 3.0
        self.session.strikes.won()

    def choose(self):
        """He gets one of two mutators. If he does not say which, it is the first."""
        if not self.hardest:
            self.offer = offers(self.chosen)
        if not self.offer:
            return
        self.vote, self.sure, self.votes, self.agreed = None, False, {}, []
        for name in ("mutator1List", "mutator2List", "confirmList"):
            self.lists(name, [])
        self.tell(curMutator1=self.offer[0], curMutator2=self.offer[1], curRound=self.round, curScore=self.before, maxScore=self.goal)
        self.tell(mutatorsChoseTime=time.time())
        end = time.monotonic() + CHOOSE
        while not self.sure and time.monotonic() < end:
            yield 0.2
        yield from self.chose(self.offer[self.vote or 0])
        self.tell(mutatorsChoseTime=MISSED)

    def chose(self, mutator):
        self.chosen = [*self.chosen, mutator]
        self.session.log(f"prey: round {self.round}, mutators {self.chosen}")
        self.lists("selectedMutators", self.chosen)  # the window shows it, then all of them, and closes
        yield SHOWN

    def ask(self):
        """The round is lost: he tries it again with the same mutators, or gets another one, by chance, for the last of them."""
        self.vote, self.sure, self.votes, self.agreed = None, False, {}, []
        for name in ("againList", "changeAgainList", "confirmList"):
            self.lists(name, [])
        self.tell(retryChoseTime=time.time())
        end = time.monotonic() + CHOOSE
        while not self.sure and time.monotonic() < end:
            yield 0.2
        others = offers(self.chosen[:-1])
        if self.vote == OTHER and others:
            self.chosen = [*self.chosen[:-1], next(one for one in others if one != self.chosen[-1])]
            self.lists("selectedMutators", self.chosen)
        self.tell(retryChoseTime=MISSED)
        if self.vote == OTHER:  # the window draws the new one, and only goes on when it hears of it once more
            yield DRAWN
            self.session.list_put(self.data, "selectedMutators", len(self.chosen) - 1, self.chosen[-1])
        yield SHOWN

    def select(self, number, who=None, lists=((0, "mutator1List"), (1, "mutator2List"))):
        """What one of them has tapped in the window. What most have goes; that the first one decides if it is even is ours."""
        self.votes[who or self.session] = number
        given = list(self.votes.values())
        self.vote = max(given, key=given.count)
        for place, name in lists:
            self.lists(name, [one.avatar_id.decode() for one, vote in self.votes.items() if vote == place])

    def select_again(self, number, who=None):
        """The same after a lost round."""
        self.select(number, who, ((AGAIN, "againList"), (OTHER, "changeAgainList")))

    def confirm(self, who=None):
        who = who or self.session
        self.agreed = [*(one for one in self.agreed if one is not who), who]
        self.sure = all(one in self.agreed for one in self.session.crew.members())
        if self.vote != OTHER:
            self.lists("confirmList", [one.avatar_id.decode() for one in self.agreed])

    def together(self, position, yaw):
        """All of them go there, on their feet."""
        for one in self.session.crew.here():
            one.combat.wake()
        self.session.crew.go(position, yaw)

    def ammunition(self, arrival):
        """A shared box. A missing box leaves the original heavy ammunition pickup at the checkpoint."""
        found = supply_at(self.session.dungeon, arrival)
        if not found:
            return [(one, one.rewards.supply(arrival)) for one in self.session.crew.members()]
        import strikes
        key, item = found
        where = tuple(missions.place(item))
        props = {**missions.ids(missions.script(self.session.dungeon), key), "charid": item["Property"]["charid"],
                 "GuideUI_visible": 1, "GuideUI_style": 1, "GuideUI_offset": [0, 1.5, 0], **strikes.usable(84, 0, None)}
        eid = self.session.create_in_space(item["Type"], props, where)
        self.supply = eid, where, item["Interact"]["radarRange"]
        self.supplied.clear()
        return []

    def hit(self, eid):
        return bool(self.hardest and self.hardest.crystals and self.hardest.crystals.hit(eid))

    def use(self, eid, who):
        if self.hardest and self.hardest.defuse(eid, who):
            return True
        if not self.supply or self.supply[0] != eid:
            return False
        _, spot, radius = self.supply
        if who.avatar_id not in self.supplied and not who.combat.dead and who.position and math.dist(who.position, spot) <= radius:
            self.supplied.add(who.avatar_id)
            who.more_ammo(3)
            with who.crew.only():
                who.set_props(eid, {"Interact_num": 0, "GuideUI_visible": 0})
        return True

    def travel(self, area, spot):
        """Move to the departing pad. The client handles the flight, with a fallback for a missed landing."""
        session, before, self.area = self.session, self.area, area
        if not before or before == area:
            return self.together(*spot)
        script = missions.script(session.dungeon)
        name = f"喷气机{NUMBERS[before]}-{NUMBERS[area]}"
        for key, pad in script.items():
            if pad["Type"] != missions.PAD or pad["Edit"].get("editName") != name:
                continue
            props = pad["Property"]
            start, end = props.get("startPos"), props.get("endPos")
            if not start or not end or math.dist(end, spot[0]) > 12:
                break
            eid = session.pad(script, key, missions.place(pad))
            self.together(tuple(start), math.atan2(end[0] - start[0], end[2] - start[2]))
            yield props.get("launcherUseTime", 4.0) + 5.0  # allow for delayed position updates
            session.remove_entity(eid)
            for one in (session, *session.crew.here()):
                if not one.position or math.dist(one.position, spot[0]) > 15:
                    one.combat.wake()
                    one.teleport(*spot)
            return
        self.together(*spot)

    def play(self, area, boss, spot):
        """One round. Start the timer only after travelling to the next arena."""
        self.score, self.most, self.streak = self.before, self.goal, 0
        self.tell(curRound=self.round, curScore=self.score, maxScore=self.most, curKillStreakLevel=0, roundDuration=self.seconds)
        self.tell(roundEndTime=time.time())  # the client says which round comes, and opens the page with the points
        while self.session.combat.dead:
            yield 0.5
        self.at = spot
        for one in self.session.crew.members():
            one.back = spot
        yield from self.travel(area, spot)
        self.prepare(area, boss)
        supplies = self.ammunition(spot[0])
        yield READY
        self.tell(roundStartTime=time.time())
        end, self.running = time.monotonic() + self.seconds, True
        if self.has(MEDIC) and self.waves:
            self.send_medic()
        if self.hardest:
            self.hardest.begin(time.monotonic(), area)
        while self.score < self.most and time.monotonic() < end:
            self.reinforce()
            yield 0.5
        if self.hardest:
            self.hardest.stop()
        self.running, self.waves = False, []
        if self.supply:
            self.session.remove_entity(self.supply[0])
            self.supply = None
        for one, supply in supplies:
            one.rewards.remove(supply)
        self.calm()
        for enemy in self.session.enemies.alive():
            self.session.enemies.vanish(enemy)
        self.session.log(f"prey: round {self.round}: {self.score} of {self.most}")
        self.tell(roundEndTime=time.time())
        yield 3.0

    def prepare(self, area, boss):
        """Who comes in this round: one race in one style, in both places of the area in turn, again and again."""
        found = groups(area, boss)
        if area not in self.taught:
            self.taught.add(area)
            for a, b in [*lanes(area), *((self.session.back[0], a) for a, _ in lanes(area) if math.dist(a, self.session.back[0]) < BESIDE)]:
                self.session.enemies.ground.learn(a, b, 1)
        kinds = list(found)
        race, style = random.choices(kinds, [STYLES[style] for _, style in kinds])[0]
        self.race = race
        places = list(found[race, style].values())
        self.waves = [group for number in range(len(ORDER)) for place in places for group in place[number]]
        if boss:
            prefab, spot, yaw = bosses(area)[race]
            self.waves.insert(0, ([prefab], spot, yaw))
        self.stock = list(self.waves)
        self.session.log(f"prey: {area}, {race} {list(STYLES).index(style)}, {len(self.waves)} groups")

    def reinforce(self):
        number = len(self.session.enemies.alive())
        fusion = self.hardest and self.hardest.has(hardprey.FUSION)
        while number < CROWD:
            if not self.waves:
                if number > LEFT:
                    break
                self.waves = [group for group in self.stock if not missions.is_boss(group[0])]
            prefabs, spot, yaw = self.waves.pop(0)
            if self.hardest and self.hardest.has(hardprey.TINY) and prefabs and tier(prefabs[0])[1] == "Normal":
                prefabs = prefabs * 2  # OURS: twice as many. That they are smaller is not there
            for prefab, place, turned in missions.stand(prefabs, spot, yaw):
                if fusion and self.hardest.fuse(prefab):
                    continue
                members = self.come(prefab, place, turned)
                if fusion and members:
                    rank = tier(prefab)[1]
                    if rank == "Elite" or rank in hardprey.GREAT:
                        self.hardest.waiting[rank] = members[0].eid
                number += 1
        self.session.enemies.hunt()

    def come(self, prefab, place, turned, other=None):
        """other: the enemy that it is linked with (Buddy System). Otherwise it is one that has nobody."""
        members = self.session.enemies.come("prey", [prefab], place, math.radians(turned), None, {}).members
        for enemy in members:
            self.born[enemy.eid] = time.monotonic()
            if self.has(BUDDIES) and not self.base(enemy):
                self.pair(enemy, other)
        return members

    # ---- the mutators ----
    def snares(self, now):
        """Web mines and overlord fields share one movement penalty, even where they overlap."""
        caught = {one: now + 3 for one in triggered(self.session, self.webs, now)}
        if self.has(3221):
            sources = [enemy.pos for enemy in self.session.enemies.alive() if hardprey.great(enemy)]
            for one in self.session.crew.standing():
                if one.position and any(math.dist(one.position, pos) <= 8 for pos in sources):
                    caught.setdefault(one, now)
        for one, until in caught.items():
            if one not in self.slowed:
                slow(one, -0.35)
            self.slowed[one] = max(until, self.slowed.get(one, now))
        for one, until in list(self.slowed.items()):
            if one not in caught and now >= until:
                slow(one, None)
                del self.slowed[one]

    def send_medic(self):
        """One extra elite near the first wave. Our choice of carrier for the medic passive."""
        prefab = MEDICS.get(self.race)
        if prefab not in combat.table("BasePrefab/MonsterPrefab"):
            return
        _, spot, yaw = self.waves[0]
        members = self.come(prefab, spot, yaw)
        if members:
            self.medic = members[0].eid
            self.session.set_props(self.medic, {"GuideUI_visible": 1, "GuideUI_style": 1, "GuideUI_offset": [0, 2.0, 0]})
            self.soon.append((time.monotonic() + self.numbers(MEDIC)["interval"], self.treat))

    def treat(self):
        """The medic helps the nearby ally missing the greatest share of health."""
        if not self.has(MEDIC) or self.session.monsters.get(self.medic, 0) <= 0:
            return
        numbers = self.numbers(MEDIC)
        hp, full = self.session.monsters, self.session.full
        injured = [eid for eid in self.near(self.medic, 12) if 0 < hp[eid] < full[eid]]
        if injured:
            eid = min(injured, key=lambda eid: hp[eid] / full[eid])
            rank = tier(self.session.enemies.find(eid).prefab_id)[1]
            key = "bossAndHeadRatio" if rank in hardprey.GREAT else "eliteRatio" if rank == "Elite" else "otherRatio"
            self.mend(eid, numbers[key])
        self.soon.append((time.monotonic() + numbers["interval"], self.treat))

    def pair(self, enemy, other=None):
        """Links it with another powerful enemy."""
        other = other or next((one.eid for one in self.session.enemies.alive()
                               if one.eid != enemy.eid and one.eid not in self.pairs and not self.base(one)), None)
        if other:
            self.pairs[enemy.eid], self.pairs[other] = other, enemy.eid

    def rise(self, prefab, place, turned, other):
        """The first of a pair comes back if the second one still lives."""
        if self.session.monsters.get(other, 0) <= 0:
            return
        for enemy in self.come(prefab, place, turned, other):
            self.risen.add(enemy.eid)
            self.session.monsters[enemy.eid] = RISEN * self.session.full[enemy.eid]
            self.session.set_props(enemy.eid, {"hp": self.session.monsters[enemy.eid]})

    def fatal(self, monster, enemy, hp, amount):
        """What a hit takes at last. With Reconstruction the first one that would kill a powerful enemy does not: for a while nothing hurts it."""
        now = time.monotonic()
        if self.rebuilds.get(monster, 0.0) > now:
            return 0.0
        if not enemy or amount < hp or not self.has(REBUILT) or monster in self.rebuilds or self.base(enemy) or (
                3291 in self.chosen and not hardprey.great(enemy)):
            return amount
        self.rebuilds[monster] = now + REBUILDS
        for second in range(1, int(REBUILDS) + 1):
            self.soon.append((now + second, self.mend, monster, self.numbers(REBUILT).get("healRatio", REBUILT_TO) / REBUILDS))
        return max(0.0, hp - 1.0)

    def base(self, enemy):
        """Whether it is a common enemy. The others are the powerful ones."""
        return tier(enemy.prefab_id)[1] == "Normal"

    def has(self, *mutators):
        return self.running and any(hardprey.ALIKE.get(mutator, mutator) in mutators for mutator in self.chosen)

    def numbers(self, mutator):
        """The numbers of the table for one that he has, or for the one of the hardest form that is like it."""
        return params(next((one for one in self.chosen if hardprey.ALIKE.get(one, one) == mutator), mutator))

    def near(self, monster, radius):
        """Other enemies there."""
        return self.session.nine.gifts.near(self.session.places[monster], radius, monster)

    def mend(self, monster, share):
        session, most = self.session, self.session.full.get(monster, 0.0)
        if 0 < session.monsters.get(monster, 0) < most:
            session.monsters[monster] = min(most, session.monsters[monster] + share * most)
            session.set_props(monster, {"hp": session.monsters[monster]})

    def taken(self, monster, enemy, amount, weak, how):
        """What is left of a hit of the player's, or becomes of it. how: the id of the weapon, or the number of the skill."""
        if not self.running or how is None:
            return amount
        gun, now = isinstance(how, str), time.monotonic()
        if gun and self.blocked(self.by.position, enemy.pos):
            return 0.0
        if self.rebuilds.get(monster, 0.0) > now or self.has(SAFEGUARD) and self.base(enemy) and any(
                other and not self.base(other) for other in map(self.session.enemies.find, self.near(monster, GUARDS))):
            return 0.0
        amount *= (2.0 if self.has(GLASS) else 1.0) * (
            1 + self.numbers(ARMOR).get("ratio", 0.4) if self.has(ARMOR) else 1.0) * (
            1 + self.numbers(ENTANGLED).get("ratio", -0.6) if self.has(ENTANGLED) else 1.0)
        if self.has(HELMET):
            amount *= 0.47 if weak else 1.3  # mutatorHelmet01
        if self.has(SWEET) and (gun or self.hardest):
            numbers = self.numbers(SWEET)
            amount *= 1 + numbers.get("incDamageRatio", 0.5) if weak else 1 - numbers.get("decDamageRatio", 0.5)
        if self.hardest:
            amount = self.hardest.taken(monster, enemy, amount, weak, gun)
        if not self.base(enemy):
            if self.has(INJECTION) and self.near(monster, 8.0):
                amount *= 0.5
            if self.has(DIZZY):
                if not gun and self.by.abilities.place(how) == "activeSkill_3":
                    self.dizzy.add(monster)
                amount *= 1.0 if monster in self.dizzy else 0.25
            if self.has(CHAMELEON):
                role = combat.table("RoleData").get(self.by.characters.role, {})
                element = (combat.table("WeaponData").get(how, {}) if gun else role).get("elementType")
                kind, since = self.colours.get(monster, (None, -math.inf))
                if element and kind == element:
                    amount = 0.0
                elif element and now - since > 5:
                    self.colours[monster] = element, now
        return min(amount, 0.25 * self.session.full[monster]) if self.has(ARMOR) else amount

    def struck(self, monster, amount, how):
        """A hit was that hard."""
        if self.running and how is not None:
            now, before = time.monotonic(), self.struck_at.get(monster, -math.inf)
            self.struck_at[monster], enemy = now, self.session.enemies.find(monster)
            if self.hardest:
                self.hardest.struck(monster, enemy, amount)
            if self.has(ENTANGLED):
                self.session.nine.gifts.blast(self.session.places[monster], 8.0, amount, monster)
            if self.has(PULSE) and enemy and self.base(enemy) and now - before > 1:
                self.session.nine.gifts.blast(self.session.places[monster], 8.0, 0.3 * amount, monster)
                self.hurt(enemy, 8.0, 40.0)

    def rampaging(self, enemy):
        """Common enemies at or below half health, while Rampage is active."""
        return (self.has(RAMPAGE) and 0 < self.session.monsters.get(enemy.eid, 0) <= self.session.full.get(enemy.eid, 0) / 2
                and self.base(enemy))

    def ill(self, who):
        """Until when nothing heals this player."""
        return self.sick.get(who, 0.0)

    def blocked(self, start, end):
        return bool(self.running and self.hardest and self.hardest.barrier and self.hardest.barrier.blocks(start, end))

    def wounded(self, who):
        """Hard anti-heal applies to the player hurt, never to a hit on a barricade."""
        if self.hardest and self.has(hardprey.ANTI_HEAL):
            self.sick[who] = time.monotonic() + params(hardprey.ANTI_HEAL)["duration"]

    def harder(self, enemy, who=None):
        """How much more an enemy hurts this player."""
        who = who or self.session
        if not self.running:
            return 1.0
        if self.has(SICK):
            self.sick[who] = time.monotonic() + 5.0
        more = 1.8 if self.has(GLASS) else 1.0
        if self.hardest:
            growth = self.numbers(GROWTH) if self.has(GROWTH) else {}
            grown = self.hardest.grown.get(enemy.eid, (0,))[0]
            impact = 0.9 if self.has(IMPACT) and tier(enemy.prefab_id)[1] == "Elite" else 1.0  # text of 3217
            more *= self.hardest.fused.get(enemy.eid, 1.0)
            return more * impact * self.hardest.harder(who) * (1 + growth.get(f"damageRatio{grown}", 0.0))
        if self.rampaging(enemy):
            return more * 1.3
        if self.base(enemy):
            return more
        age = time.monotonic() - self.born.get(enemy.eid, time.monotonic())
        return more * (0.7 if self.has(IMPACT) else 1.0) * (1 + 0.2 * min(5, age // 10) if self.has(GROWTH) else 1.0)

    def ends(self, enemy):
        """What a mutator makes of the death of an enemy."""
        monster, base, session = enemy.eid, self.base(enemy), self.session
        if self.hardest:
            self.hardest.died(enemy)
        if base and self.has(3103, 3212) and random.random() < 0.25:
            drop_mine(session, self.webs, tuple(session.places[monster]), time.monotonic())
        if self.has(ALARM):
            for other in self.near(monster, 10.0):  # in the live game they get a shield
                self.soon.append((time.monotonic() + 1.0, self.mend, other, 0.25))
        if self.has(SICK):  # in the live game they leave something that heals him
            self.sick.pop(self.by, None)
            self.by.combat.heal(0.1 * self.by.combat.full["hp"])
        other = self.pairs.pop(monster, None)
        if self.has(BUDDIES) and session.monsters.get(other, 0) > 0:
            self.soon.append((time.monotonic() + APART, self.rise, enemy.prefab_id, list(session.places[monster]), math.degrees(enemy.yaw), other))
        for mutator in (BLAST, MANIA) if base else (NUKE,):
            if self.has(mutator) and (3272 not in self.chosen or hardprey.great(enemy)):
                self.soon.append((time.monotonic() + BOOMS[mutator][0], self.boom, enemy, *BOOMS[mutator][1:]))
        race = next((race for race in KINDS if race in enemy.prefab_id), None)
        if self.has(LYSIS) and not base and race:
            parts = self.numbers(LYSIS)
            mine = parts.get(f"{race}_{tier(enemy.prefab_id)[1]}")  # the hardest form has them by rank, too
            split = [mine["prefabID"]] * mine["num"] if mine else [parts[race]] * parts.get("num", 3) if race in parts else who(race, "")
            for prefab, place, turned in missions.stand(split, session.places[monster], 0.0):
                self.soon.append((time.monotonic() + 1.0, self.come, prefab, place, turned))

    def boom(self, enemy, radius, damage):
        """What is left of an enemy goes off (as combat.burst does it)."""
        session, eid = self.session, enemy.eid
        if eid not in session.guids or session.position is None:
            return
        session.entity_call("Audio.PlaySkillEventByServer", combat.BLAST_SOUND, eid=eid)
        session.set_attr(eid, ["BuffLite_syncBuffData", combat.BLAST_CID], {
            "buffID": combat.BLAST_BUFF, "stackNum": 1, "casterID": eid.decode(), "cid": combat.BLAST_CID, "buffLevel": 1}, gate.PROP_AMAP)
        session.entity_call("Behavior.HandleWFExplodeShake", combat.BLAST_SHAKE, list(enemy.pos), radius, 2.0, eid=eid)
        self.hurt(enemy, radius, damage)

    def hurt(self, enemy, radius, damage):
        """Whoever is near an enemy is hurt."""
        prefab = combat.table("BasePrefab/MonsterPrefab").get(enemy.prefab_id, {})
        for session in self.session.crew.standing():
            away = math.dist(session.position, enemy.pos)
            if away < radius:
                session.combat.wound(enemy, damage * (1 - away / radius / 2) * combat.strength(prefab, session.combat.scene, session.combat.level), None)

    # ---- the points ----
    def specially(self, weak, how, special=None):
        """Whether a kill was of the kind that brings more points in this run, or of another one."""
        special = special or self.special
        if special == AIRBORNE:
            return not self.by.landed
        if special == PRECISE:
            return weak
        if special == UNSCATHED:
            return time.monotonic() - self.by.combat.hurt > UNHURT
        place = None if how is None or isinstance(how, str) else self.by.abilities.place(how)
        return place == "superAbility" if special == SUPER else place in ("activeSkill_1", "activeSkill_2")

    def killed(self, enemy, weak, how):
        """The player has killed an enemy."""
        if not self.running:
            return
        if self.hardest and self.hardest.task == hardprey.RITUAL and enemy.prefab_id in hardprey.KEEPERS:
            # The normal MiniBoss score would end a solo round before the second keeper died.
            self.ends(enemy)
            return
        if enemy.eid in self.risen:  # he has had the points for it
            self.ends(enemy)
            return
        now, data, more = time.time(), conf(self.gameplay), {}
        number, rank = tier(enemy.prefab_id)
        points = combat.table("MutatorMonsterScoreData")[str(data["monsterScoreConfID"])]["rankScores"].get(rank, 50)
        if self.hardest:  # no more points for special kills (banPlaySkill), but there is the task
            self.score += self.hardest.killed(weak, how)
            if self.hardest.thief and self.hardest.thief.enemy is enemy:
                self.hardest.thief.enemy = None
                points *= 2
        elif self.specially(weak, how):
            special = combat.table("MutatorPlaySkillScoreData")[str(self.special)]
            self.streak = self.streak + 1 if now - self.last < STREAK else 1
            level, self.last = sum(self.streak > n for n in special["killStreakNums"]), now
            points += special["playKillScore"] * special["scoreRatios"][level]
            self.tell(curKillStreakLevel=level, killStreakTime=now)
            more = {"SkillScoreID": self.special}
        self.score += int(points * (1 + sum(combat.table("MutatorsData")[str(one)].get("mutatorScore", 0.0) for one in self.chosen)))
        self.tell(curScore=self.score)
        self.by.entity_call("Mutator.SyncMutatorScoreInfo", {"InfoType": 0, "RankTier": number, **more}, eid=self.by.avatar_id)
        self.ends(enemy)


class Handlers:
    """The client's calls about Morgran's Prey, for GateSession."""
    def cs_Mutator__SelectMutator(self, eid, number, *rest):
        self.prey.select(number, self)

    def cs_Mutator__SelectRetry(self, eid, number, *rest):
        self.prey.select_again(number, self)

    def cs_Gameplay__SetMutatorWish(self, eid, gameplay, wish, *rest):
        self.highs.wish(gameplay, wish)

    def cs_Mutator__ConfirmSelect(self, eid, *rest):
        self.prey.confirm(self)
