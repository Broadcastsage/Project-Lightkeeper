"""Operation Cordon: two towers of stages, on the maps of strikes (RealmStrike in the client, gameplayType 42; docs/cordon.md).

Tables of the client: ScheduleMultipleData (the cycles, two weeks each), RealmStrikePeriodData (which map a tower has in a cycle, and what
score is good there), RealmStrikeLevelData and RealmStrikeDiffcultyData (the stages), RealmStrikePassUnlockData (how far a score takes him),
RealmStrikeStarRewardData, RealmStrikeAffixGroupData and PrestigeModifierData (the modifiers).

strikes.py plays a run. This is what is around it: the stages that are open, the stars and the rewards, and the score. The client knows what a
whole run is worth, with its modifiers, and shows it before (RealmStrikeTools.EstimateScoreAndLevel). How the score grows on the way there is
ours: with each enemy, and all are worth the same. From a certain time on it falls again, each second."""
import itertools
import math
import time

import combat
import gate
import season

TYPE = 42  # UConst.GameplayType.RealmStrike
SCHEDULE = "201007"  # UConst.ScheduleIDEnum.REALM_STRIKE
DIFFUSION, CONTAINMENT = 1, 2  # the towers
STAGES = 10  # of a tower; after them the first one goes on without an end, and each stage from 11 on is like stage 11
STAR_ROLES = 2  # so many characters count for the stars of a tower (ConstData.REALMSTRIKE_LEVEL_STAR_ROLE), each in one of them
GEARS = {1: ("sConf", "incAffixsConf1"), 2: ("aConf", "incAffixsConf2")}  # RealmStrikeAffixGear: the two presets that one can vote for
# What some modifiers do to the enemies: how much more health they have, and how much harder they hit. Use the Cordon descriptions, see docs/cordon.md.
HARDER = {3001: (1.1, 1.1), 3003: (1.3, 1.2), 1102: (1.2, 1.0)}
LONGER = 1113  # they hit harder for every minute that the battle lasts, by a tenth, up to twice as hard
HYPERFUNCTION, COATING = 1101, 1104
RESISTANCE = {1111: 0.30, 1112: 0.60}
SLOTS = {"incAffixs": 3, "decAffixs": 1, "challengeAffixs": 3}  # RealmStrikeTools.EnumAffixKey, and how many of each


def period():
    """The cycle of these weeks."""
    now, found = time.time(), 0
    for row in combat.table("ScheduleMultipleData").get(SCHEDULE, {}).values():
        if season.moment(row["startTime"]) <= now:
            found = max(found, row["timeID"])
    return found


def conf(tower):
    return combat.table("RealmStrikePeriodData").get(str(period()), {}).get(str(tower), {})


def tower_of(gameplay):
    return next((int(key[0]) for key, row in combat.table("RealmStrikeDiffcultyData").items() if row["gameplayID"] == int(gameplay)), None)


def dungeon(gameplay):
    """The map of an activity in this cycle."""
    return conf(tower_of(gameplay)).get("ID")


def perks(gameplay):
    """What the enemies of an activity have in this cycle, like ActivityRuleData.challengeInfoNew."""
    return conf(tower_of(gameplay)).get("challengePerk", {}).get(str(gameplay), ())


def stage(tower, level):
    """A stage, with its difficulty."""
    row = combat.table("RealmStrikeLevelData").get(str(tower), {}).get(str(min(level, STAGES + 1)), {})
    return {**row, **combat.table("RealmStrikeDiffcultyData").get(row.get("levelDifficulty"), {})}


def stages(gameplay):
    """Stages of this difficulty. Diffusion repeats the final row for higher stages."""
    tower = tower_of(gameplay)
    if not tower:
        return []
    return [level for level in range(1, STAGES + 2) if stage(tower, level).get("gameplayID") == gameplay]


def opening(state, tower, cycle):
    """The last clear can open a stage in the next cycle. An unlock alone does not count."""
    passed = state.get("towers", {}).get(str(tower), {}).get("passed", 0)
    if not passed or not cycle or state.get("period") != cycle - 1:
        return 1
    field = "periodSettleLevel" if state.get("season", gate.SEASON) == gate.SEASON else "seasonSettleLevel"
    level = stage(tower, passed).get(field)
    return level if isinstance(level, int) and 1 <= level <= STAGES else 1


def penalty(tower, seconds):
    """What he has lost after so long."""
    steps = sorted((int(start), rate) for start, rate in conf(tower).get("TimePenalty", {}).items())
    return sum(rate * max(0.0, min(seconds, end) - start) for (start, rate), end in zip(steps, [*(start for start, _ in steps[1:]), math.inf]))


def grades(tower, level):
    """The scores for a B, an A and an S (GameplayUtil.GetRealmStrikeGearScore)."""
    whole, level = conf(tower)["PreTotalScore"] * stage(tower, level)["levelScoreRatio"], min(level, STAGES + 1)
    return [int(whole * max(rate for start, rate in conf(tower)["Score" + grade].items() if level >= int(start))) for grade in "BAS"]


def last(tower):
    """The last stage that can be open."""
    return math.inf if tower == DIFFUSION else STAGES


class Cordon:
    """What a session's player has done there. If there are several (crew.py), the stage, the modifiers and the score of a run are those of the host, and each
    has his own stars and rewards. Saved in avatar["cordon"]: the cycle (period), whether he has seen its beginning (seen), by
    tower the stage that is open (open), the last one he has cleared (passed), the stages whose first reward he has had (first), and how far
    each character got (roles) and got stars (stars); the star rewards that he has had (paid), and the modifiers that he has chosen."""
    def __init__(self, session):
        self.session = session
        self.wish = DIFFUSION, 1  # the tower and the stage that he wants to play, or plays
        self.with_, self.score, self.sent = {}, 0, 0.0  # with these modifiers; what the client has been told, and when
        self.gear = 1  # the preset that he has voted for
        self.facts = {}  # about the last run, for quests

    @property
    def lead(self):
        """That of the host."""
        return self.session.crew.lead.cordon

    def team(self):
        return [one.cordon for one in self.session.crew.members()]

    def cleared(self):
        """Highest actual clear in this season, including records made before the first reset."""
        state = self.session.avatar.get("cordon", {})
        if state.get("season", gate.SEASON) != gate.SEASON:
            return 0
        return max([state.get("seasonBest", 0), *(tower.get("passed", 0) for tower in state.get("towers", {}).values())])

    def state(self):
        state = self.session.avatar.setdefault("cordon", {})
        cycle = period()
        if state.get("period") != cycle or state.get("season", gate.SEASON) != gate.SEASON:
            towers = {str(tower): {"open": opening(state, tower, cycle), "passed": 0, "first": [], "roles": {}, "stars": {}}
                      for tower in (DIFFUSION, CONTAINMENT)}
            best = self.cleared()
            state.clear()
            state.update(period=cycle, season=gate.SEASON, seasonBest=best, seen=False, paid=[], towers=towers,
                         modifiers={str(tower): {name: [0] * number for name, number in SLOTS.items()} for tower in (DIFFUSION, CONTAINMENT)})
        return state

    def stars(self):
        """As the client counts them (GameplayUtil.GetRealmStrikeStarNum): two characters for each tower, nobody twice."""
        towers = {tower: self.state()["towers"][str(tower)]["stars"] for tower in (DIFFUSION, CONTAINMENT)}
        roles = {role for stars in towers.values() for role in stars}
        worth = {tower: {role: stage(tower, level).get("levelStarNum", 0) for role, level in stars.items()} for tower, stars in towers.items()}
        few = {tower: sorted(roles, key=lambda role: -worth[tower].get(role, 0))[:2 * STAR_ROLES] for tower in towers}
        return max((sum(worth[DIFFUSION].get(role, 0) for role in one) + sum(sorted((
            worth[CONTAINMENT].get(role, 0) for role in few[CONTAINMENT] if role not in one), reverse=True)[:STAR_ROLES])
            for one in itertools.combinations([*few[DIFFUSION], None, None], STAR_ROLES)), default=0)

    def levels(self):
        return {int(tower): {"unlockLevel": it["open"], "maxPassLevel": it["passed"], "firstRewardData": list(it["first"]),
                             "rolePassLevel": dict(it["roles"]), "roleStarLevel": dict(it["stars"])} for tower, it in self.state()["towers"].items()}

    def props(self):
        """For the login, and when a new cycle begins."""
        if not conf(DIFFUSION):
            return {}
        state = self.state()
        found = {"isUnlock": True, "periodID": state["period"], "maxStarNum": self.stars(), "realmLevelData": self.levels(),
                 "starRewardData": list(state["paid"]), "roleHistory": {}, "periodHistory": [], "seasonPosterFlag": state["seen"],
                 "periodPosterFlag": state["seen"], "affixGroupData": {int(tower): it for tower, it in state["modifiers"].items()},
                 "singleAffixTemplate": {DIFFUSION: [], CONTAINMENT: []}, "teamAffixTemplate": {DIFFUSION: [], CONTAINMENT: []},
                 "plaqueLevel": 0, "plaqueMaxLevel": 0}
        return {"RealmStrike_" + name: value for name, value in found.items()}

    def tell(self, **props):
        self.session.set_props(self.session.avatar_id, {"RealmStrike_" + name: value for name, value in props.items()})

    def seen(self):
        self.state()["seen"] = True
        gate.DB.save()
        self.tell(seasonPosterFlag=True, periodPosterFlag=True)

    # ---- the rewards ----
    def claim_first(self, tower, levels):
        """The first rewards of stages."""
        it, found = self.state()["towers"][str(tower)], []
        for level in dict.fromkeys(levels):
            if 0 < level <= it["passed"] and level not in it["first"]:
                it["first"].append(level)
                found.append(stage(tower, level).get("firstReward"))
        if found:
            gate.DB.save()
            self.session.set_attr(self.session.avatar_id, ["RealmStrike_realmLevelData", tower], self.levels()[tower], gate.PROP_AMAP)
            self.session.rewards.give(*filter(None, found))

    def claim_stars(self, wishes):
        state, rows, found = self.state(), combat.table("RealmStrikeStarRewardData").get(str(period()), {}), []
        for number in dict.fromkeys(wishes):
            if number <= self.stars() and str(number) in rows and number not in state["paid"]:
                state["paid"].append(number)
                self.session.list_append(self.session.avatar_id, "RealmStrike_starRewardData", number)
                found.append(rows[str(number)]["rewardID"])
        if found:
            gate.DB.save()
            self.session.rewards.give(*found)

    # ---- the modifiers ----
    def solo(self, gameplay, level):
        """Apply the same stage limit and saved modifiers as LAUNCH in the tower."""
        tower = tower_of(gameplay)
        if level is None:
            level = next(iter(stages(gameplay)), None)
        if not tower or not level or not 1 <= level <= last(tower) or stage(tower, level).get("gameplayID") != gameplay:
            return False
        state = self.state()
        if level > state["towers"][str(tower)]["open"]:
            return False
        self.wish, self.with_ = (tower, level), state["modifiers"][str(tower)]
        # The launcher has no gear vote. Use the menu's default preset if a clean
        # run with these modifiers cannot even reach B. Keep the player's choices.
        if self.whole() < grades(tower, level)[0]:
            self.preset(1)
        return True

    def choose(self, tower, kind, modifiers):
        """He takes modifiers for his runs."""
        chosen = self.state()["modifiers"].get(str(tower), {})
        if kind in chosen:
            chosen[kind] = list(modifiers)[:SLOTS[kind]]
            gate.DB.save()
            self.session.set_attr(self.session.avatar_id, ["RealmStrike_affixGroupData", tower], chosen, gate.PROP_AMAP)

    def preset(self, gear):
        """He has voted for one of the two presets, before a match."""
        if gear in GEARS:
            self.gear = gear
            group, (hard, own) = combat.table("RealmStrikeAffixGroupData").get(str(conf(self.wish[0]).get("modifierGroup")), {}), GEARS[gear]
            self.with_ = {"challengeAffixs": group[hard][0], "decAffixs": group[hard][1], "incAffixs": group[own]}

    def agree(self, others):
        """What most have voted for goes. That the first one decides if it is even is ours."""
        gears = [self.gear, *(one.gear for one in others)]
        for one in (self, *others):
            one.preset(max(gears, key=gears.count))

    # ---- a run ----
    def wishes(self, own=True):
        """What the window before a run shows of him. own: it is his window. Those who have found each other by the search are in no fireteam
        together, so in his window each is the leader: for anybody else the client looks up the name in the fireteam, fails, and the window
        never closes."""
        return {"is_leader": own, "realmLevel": self.wish[1], "realmAffixGroup": self.with_}

    def modifiers(self, kind):
        """Those that count at his stage."""
        most = {"challengeAffixs": "challengeAffixNum", "decAffixs": "decAffixNum", "incAffixs": "incAffixNum"}[kind]
        return [modifier for modifier in self.lead.with_.get(kind, [])[:stage(*self.lead.wish).get(most, 0)] if modifier]

    def run(self):
        """The properties of the entity that has the state of a run."""
        team = [one.session.avatar_id.decode() for one in self.team()]
        return {"realmLevel": dict.fromkeys(team, self.wish[1]), "nodeScore": 0, "realmChallengeAffixs": self.modifiers("challengeAffixs"),
                "realmDecAffixs": self.modifiers("decAffixs"), "realmIncAffixs": {one: self.modifiers("incAffixs") for one in team}}

    def begin(self):
        """The clock starts, and the score is on the screen."""
        self.score, self.sent = 0, 0.0
        for one in self.session.crew.members():
            one.entity_call("Dungeon.SetGameTime", self.session.strikes.started, eid=one.avatar_id)

    def welcome(self, one):
        """Somebody comes back after a lost connection: with the stage and the modifiers of the run."""
        mine, eid, data = one.cordon, one.avatar_id.decode(), self.session.strikes.data
        mine.wish, mine.with_ = self.wish, mine.state()["modifiers"].get(str(self.wish[0]), mine.with_)
        self.session.set_attr(data, ["realmLevel", eid], self.wish[1])
        self.session.set_attr(data, ["realmIncAffixs", eid], mine.modifiers("incAffixs"))
        one.entity_call("Dungeon.SetGameTime", self.session.strikes.started, eid=one.avatar_id)

    def whole(self):
        """What the run is worth."""
        table = combat.table("PrestigeModifierData")
        more = sum(table.get(str(one), {}).get("scoreRatio", 0) for kind in ("challengeAffixs", "decAffixs") for one in self.modifiers(kind))
        return int(conf(self.wish[0])["PreTotalScore"] * stage(*self.wish)["levelScoreRatio"] * max(1, more))

    def count(self, over=False):
        """The score now. over: the boss is dead, that is all of it."""
        strikes = self.session.strikes
        enemies = sum(len(step["enemies"]) for step in self.session.story if "enemies" in step)
        done = 1.0 if over else min(1.0, sum(one.kills for one in strikes.team) / max(1, enemies))
        return max(0, int(self.whole() * done - penalty(self.wish[0], time.time() - strikes.started)))

    def tick(self, now):
        if self.lead is self and self.session.strikes.started and now > self.sent + 1:  # one score, and only the host knows all enemies
            score, self.sent = self.count(), now
            if score != self.score:
                self.score = score
                self.session.set_props(self.session.strikes.data, {"nodeScore": score})

    def pace(self, eid):
        """Hyperfunction affects movement below half health, even for elites."""
        if self.session.strikes.cordon and 0 < self.session.monsters.get(eid, 0) < self.session.full.get(eid, 0) / 2:
            if HYPERFUNCTION in self.modifiers("challengeAffixs"):
                return 1.3
        return 1.0

    def taken(self, eid, amount, blast):
        """Resistance to weapon explosions, then the ceiling on a single hit."""
        selected = self.modifiers("challengeAffixs")
        if blast:
            amount *= 1 - max((RESISTANCE.get(one, 0) for one in selected), default=0)
        full = self.session.full.get(eid)
        return min(amount, full * 0.05) if full and COATING in selected else amount

    def harder(self):
        """How much more health the enemies have, and how much harder they hit."""
        if not self.session.strikes.cordon:
            return 1.0, 1.0
        found = [HARDER[modifier] for kind in ("challengeAffixs", "decAffixs") for modifier in self.modifiers(kind) if modifier in HARDER]
        longer = LONGER in self.modifiers("challengeAffixs") and time.time() - self.lead.session.strikes.started
        return math.prod(health for health, _ in found), math.prod(hits for _, hits in found) * (1 + min(1.0, longer // 60 / 10))

    def won(self):
        """The boss is dead. Returns whether the score is enough."""
        (tower, level), score = self.wish, self.count(over=True)
        self.score, self.sent = score, math.inf
        self.session.set_props(self.session.strikes.data, {"nodeScore": score})
        grade = "CBAS"[sum(score >= needed for needed in grades(tower, level))]
        self.session.log(f"operation cordon: tower {tower}, stage {level}, score {score}: {grade}")
        for one in self.team():
            one.passed(tower, level, score, grade)
        return grade != "C"

    def passed(self, tower, level, score, grade):
        """What this player has of it."""
        role, self.facts = self.session.characters.role, {"realmStrikeLevel": level, "realmStrikeScoreLevel": grade}
        far, it = combat.table("RealmStrikePassUnlockData").get(grade, {}), self.state()["towers"][str(tower)]
        first, before = level > it["passed"], it["open"]
        if grade != "C":
            best = it.setdefault("best", {})
            if str(level) not in best or score > best[str(level)]["score"]:
                best[str(level)] = {"score": score, "role": role}
            it["passed"], it["open"] = max(it["passed"], level), max(it["open"], min(last(tower), level + 1 + far.get("normal", 0)))
            it["roles"][role] = max(it["roles"].get(role, 0), level)
            if far.get("starRecord"):
                it["stars"][role] = max(it["stars"].get(role, 0), level)
            gate.DB.save()
            if first:
                self.session.season.check()
        self.tell(isFirstPass=first and grade != "C", addLevel=it["open"] - before, maxStarNum=self.stars())
        self.session.set_attr(self.session.avatar_id, ["RealmStrike_realmLevelData", tower], self.levels()[tower], gate.PROP_AMAP)


class Handlers:
    """The client's calls about Operation Cordon, for GateSession."""
    def cs_Gameplay__RealmStrikeSetGamePlay(self, eid, tower, level, gameplay, matching, *rest):
        """START MATCHING, or LAUNCH with his own modifiers. Who does not vote gets the preset S; that is ours."""
        if level <= self.cordon.state()["towers"].get(str(tower), {}).get("open", 0):
            self.cordon.wish, self.cordon.with_ = (tower, level), self.cordon.state()["modifiers"][str(tower)]
            if matching:
                self.cordon.preset(1)
            self.strikes.match(gameplay, matching)

    def cs_RealmStrike__AfterShowPoster(self, eid, *rest):
        self.cordon.seen()

    def cs_RealmStrike__ReceiveFirstReward(self, eid, tower, levels, *rest):
        self.cordon.claim_first(tower, levels)

    def cs_RealmStrike__ReceiveStarReward(self, eid, wishes, *rest):
        self.cordon.claim_stars(wishes)

    def cs_RealmStrike__SetAffix(self, eid, tower, kind, modifiers, *rest):
        self.cordon.choose(tower, kind, modifiers)
