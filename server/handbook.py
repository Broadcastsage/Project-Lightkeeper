"""The Handbook (Ghost menu): the "Radiant Path", chapters of targets with a reward each (docs/quests.md).

Tables of the client: HandBookChapterData (the chapters: mustTargets, optionTargets, chapterReward), TargetListenData (what a
target waits for, how often, and its targetReward), RewardDetail (what the rewards hold).
The client works out the state of a target from two properties (HandBookComponent.GetTaskState): one in HandBook_listenTargets
is unfinished, one in HandBook_targetRewardData can be claimed, and one in neither has been claimed. So all the unfinished
targets have to be there, those of the later chapters too.

A target is not counted when something happens, but read from what the player has done and owns: what he did before the
chapter began counts too. The live server's rule for that is unknown; this one is ours. The events in COUNTED are those the
server knows. The story waits for the chapters (quests.py), so a target that a chapter cannot do without and that the server has
nothing for yet, such as a mode that is missing, is done when its chapter begins (the log says which)."""
import functools

import artifacts
import bootcamp
import combat
import diaries
import exploration
import gate
import relics
import rewards
import strikes
import weaponry

HANDBOOK, SEASON = 2046, 2049  # FunOpenData; in FunctionOpen_funStateDict 0 is open, 1 locked, and a missing one open
UNLOCK = "80032_"  # its unlockCond, and how a step of a quest names it (ex_unLockNewFuncs)


@functools.lru_cache(None)
def chapters():
    return {int(level): data for level, data in gate.game_table("HandBookChapterData").items()}


def targets(level, kinds=("mustTargets", "optionTargets")):
    return [target for kind in kinds for target in chapters().get(level, {}).get(kind, [])]


def wanted(target):
    return combat.table("TargetListenData").get(str(target), {})


# ---- how far the player is: event of a target -> how often it has happened ----
def step_done(session, quest, step=None):
    """Quests that are over do not keep their steps."""
    avatar = session.avatar
    return int(str(quest) in avatar.get("questsDone", {}) or step in avatar.get("quests", {}).get(str(quest), {}).get("done", []))


@functools.lru_cache(None)
def journeys():
    """Each character's Journey lists its quests in process. Some characters have no Journey."""
    return [frozenset(map(str, row["process"])) for row in combat.table("RoleStoryCtrlData").values() if row.get("process")]


def journeys_done(session, condition):
    done = session.avatar.get("questsDone", {}).keys()
    return sum(story <= done for story in journeys())


def weapons_worn(session, level=0, quality=0, role=None):
    """How many weapons of this gear level or a higher one the characters (or this one) have in their slots."""
    worn = {uid for who, equips in session.characters.equips.items() if role in (None, who) for uid in equips.values()}
    found = [session.weapons[uid] for uid in worn if uid in session.weapons]
    return sum(weapon["level"] >= level and (
        not quality or rewards.entry("ItemData", rewards.item_of("weapons", weapon)).get("quality", 0) >= quality) for weapon in found)


def grown(session, c):
    """How many steps the abilities of these kinds have gone up (SkillInfo.SkillType: 3 the Super, 4 the others)."""
    places = [place for kind, places in ((3, [relics.SUPER]), (4, [relics.FIRST, relics.SECOND])) if kind in c.get("skillType", (3, 4)) for place in places]
    return sum(levels[place] - 1 for levels in session.relics.levels.values() for place in places)


def dressed(session, c):
    """How many characters wear so many artifacts of this gear level."""
    return roles(session, lambda role, _: sum(a["level"] >= c.get("equipLv", 0) for a in session.artifacts.worn(role)) >= c.get("needModuleNum", 1))


def owned(session, condition):
    """How many weapons of a rarity he has. Some of these targets ask for more than that."""
    return sum(weaponry.quality(weapon) == str(condition.get("equipQuality")) for weapon in session.weapons.values()) if len(condition) == 1 else 0


def won(session, condition):
    """How often he has won a mission of this number, or of one of these kinds. Some of these targets ask for more than that."""
    if condition == {"isMentorTutorial": 1}:
        return session.avatar.get("mentor", {}).get("tutorials", 0)
    if condition.keys() == {"gamePlayType", "scoreStage"} and condition["gamePlayType"] == 2:
        records = session.avatar.get("nine", {}).get("records", {})
        return sum(record.get("finishScore", 0) >= condition["scoreStage"] for play, record in records.items()
                   if meant(int(play), {"gamePlayType": 2}))
    return sum(times for play, times in session.avatar.get("finished", {}).items() if meant(int(play), condition))


def meant(play, condition):
    """Whether an activity is one that a target or a quest waits for."""
    rules = combat.table("ActivityRuleData").get(str(play), {})
    facts = {"gamePlayId": play, "gamePlayType": rules.get("gameplayType"), "gamePlayDifficulty": rules.get("difficulty")}
    return bool(condition) and play != condition.get("ignoreGamepaly") and all(
        name in facts and (facts[name] in value if isinstance(value, list) else facts[name] == value)
        for name, value in condition.items() if name != "ignoreGamepaly")


def nucleus(condition):
    """The Shifting Gates carrier buff, with the tutorial excluded."""
    import anomaly
    return condition == {"buffID": anomaly.CARRIES, "gamePlayType": 20, "ignoreGamepaly": 7000102}


def goal_condition(target):
    """These Handbook descriptions ask for Heroic. In ActivityRuleData that is difficulty 2."""
    condition = wanted(target).get("condition", {})
    heroic = {120094: 8, 120149: 7, 120150: 9}
    if target in heroic and condition == {"gamePlayType": heroic[target], "gamePlayDifficulty": 3}:
        return dict(condition, gamePlayDifficulty=2)
    return condition


def parts(want):
    """The Handbook's grouped goals give one point per distinct completed target."""
    if want.get("handleType") == "addSubTargetValue":
        return [int(t) for t, value in want.get("subTargets", {}).items() if value == 1]
    return []


@functools.lru_cache(None)
def possible(target):
    """Whether the server has what a target waits for."""
    want = wanted(target)
    if want.get("handleType") == "addSubTargetValue":
        goals = parts(want)
        return len(goals) >= want.get("targetValue", 1) and all(
            wanted(t).get("listenEvent") in COUNTED and possible(t) for t in goals)
    if want.get("listenEvent") == "ChatClientSendMsg":
        return want.get("condition") == {"chatChannelType": 2}
    if want.get("listenEvent") == "ArriveSpace":
        return want.get("condition") == {"idValue": strikes.training.SPACE, "idType": "map"}
    if want.get("listenEvent") == "AddBuff":
        return nucleus(want.get("condition"))
    if want.get("listenEvent") == "FinishRoleStory":
        return bool(journeys())
    if want.get("listenEvent") == "CompleteDungeon":
        return want.get("condition", {}).get("dungeonId") in bootcamp.lessons()
    if want.get("listenEvent") == "CardGamePlayFinished" and want.get("condition"):
        return want["condition"] == {"gameType": 1}
    if want.get("listenEvent") == "GamePlaySucceed":
        import nine
        import races
        condition = goal_condition(target)
        if condition == {"isMentorTutorial": 1}:
            return any(rule.get("mentorTutorial") and strikes.course(int(play)) for play, rule in combat.table("ActivityRuleData").items())
        if condition.keys() == {"gamePlayType", "scoreStage"} and condition["gamePlayType"] == nine.ORDER:
            condition = {"gamePlayType": nine.ORDER}
        return any(meant(int(play), condition) and (strikes.course(int(play)) or nine.Nine.known(int(play))
                                                    or strikes.rules(int(play)).get("gameplayType") == races.RACE and races.tracks(int(play)))
                   for play in combat.table("ActivityRuleData"))
    return want.get("listenEvent") in COUNTED


def roles(session, enough):
    """How many characters it is true for."""
    return sum(enough(role, levels) for role, levels in session.relics.levels.items())


def duels_played(session, condition):
    import duels
    if condition == {"gameType": 1}:
        return session.avatar.get("duels", {}).get("pvp", 0)
    return 0 if condition else session.avatar.get("finished", {}).get(str(duels.GAMEPLAY), 0)


def strong(session, condition):
    """How many characters have, or once had, so much Power, or have it from their weapons, relic or artifacts."""
    part = {"weaponScore": lambda role: sum(session.weaponry.power(session.weapons[uid]) for uid in session.characters.equips.get(role, {}).values()
                                            if uid in session.weapons),
            "reliquaryScore": session.relics.relic_power, "artifactScore": session.artifacts.power}
    part = part.get(condition.get("scoreType"), lambda role: session.relics.saved(role).get("maxScore", 0))
    return sum(part(role) >= condition["score"] for role in session.relics.levels)


def built(session, condition):
    if not condition:
        return sum(len(weapon["moduleDict"]) for weapon in session.weapons.values())
    # New Light asks for several weapons with enough different slots filled.
    def slots(weapon):
        return {slot for slot, mod in session.weaponry.fitted(weapon).items()
                if weaponry.kind(mod).get("quality", 0) >= condition["moduleQuality"]}

    return sum(len(slots(weapon)) >= condition["moduleNum"] for weapon in session.weapons.values())


def trained(session, condition):
    """Distinct character lessons, excluding general courses and trials."""
    if condition != {"isRoleLevel": 1}:
        return 0
    done = set(session.avatar.get("lessons", []))
    return sum(bootcamp.category(row) == "2" for dungeon, row in bootcamp.lessons().items() if dungeon in done)


COUNTED = {"ExplorationChanged": lambda s, c: exploration.records(s.avatar).get(c["bubbleID"], {}).get("value", 0),
           "AddBuff": lambda s, c: int(nucleus(c) and s.avatar.get("nucleusPicked", False)),
           "ArriveSpace": lambda s, c: int(c == {"idValue": strikes.training.SPACE, "idType": "map"} and s.avatar.get("visitedRange", False)),
           "RoleDiaryUnlock": lambda s, c: diaries.count(s.handbook.diaries.records, c),
           "SayHiDone": lambda s, c: s.triumphs.count(18006),
           "ChatClientSendMsg": lambda s, c: s.avatar.get("packMessages", 0) if c == {"chatChannelType": 2} else 0,
           "JoinGuild": lambda s, c: int(bool(s.avatar.get("clan") or s.avatar.get("joinedClan"))),
           "GuildTreasureActionFinish": lambda s, c: int(bool(s.avatar.get("hunt", {}).get("finished"))),
           "FinishRoleStory": journeys_done,
           "DailyTaskComplete": lambda s, c: s.avatar.get("commissionTotals", {}).get(str(c["destID"]), 0),
           "CompleteDungeon": lambda session, c: int(c.get("dungeonId") in session.avatar.get("lessons", [])),
           "FinishTrainingLevel": trained, "CardGamePlayFinished": duels_played,
           "FishFishingFinish": lambda session, c: sum(fish["historyCount"] for fish in session.avatar.get("fishing", {}).get("fish", {}).values()),
           "PublicEventEnd": lambda session, c: int(session.avatar.get("publicEventWon", False)),
           "TaskStepSuccess": lambda session, c: step_done(session, c["taskID"], c["stepIdx"]),
           "EquipCondWeaponNum": lambda session, c: weapons_worn(session, c.get("equipLv", 0), c.get("equipQuality", 0), c.get("roleID")),
           "TeamLevelChange": lambda session, c: session.avatar.get("teamLevel", 1),
           "SkillLevelUp": grown,
           "PrestigeLevelChange": lambda session, c: session.reputation.level(c["destId"]),
           "EquipCondArtifactRoleNum": dressed,
           "ArtifactFeatureLevelChange": lambda s, c: max((artifacts.perk_level(s.artifacts.worn(role))
                                                          for role in s.relics.levels), default=0),
           "SkillLevelRoleNum": lambda session, c: roles(session, lambda role, levels: max(levels[place] for place in relics.GROWING) >= c["skillLevel"]),
           "UnlockSpecialRoleNum": lambda session, c: roles(session, lambda role, _: session.relics.number(role, relics.TRAITS) >= c["specialNum"]),
           "UnlockReliquaryPassiveSkill2": lambda session, c: roles(session, lambda role, _: session.relics.number(role, relics.MASTERY) > 0),
           "UnlockPassiveSkill2RoleNum": lambda session, c: roles(session, lambda role, _: session.relics.number(role, relics.MASTERY) >= c["skillLevel"]),
           "UnlockReliquaryTalent": lambda session, c: sum(session.relics.number(role, relics.TALENTS) for role in session.relics.levels),
           "ScoreRoleNum": strong,
           "EquipCondRoleNum": lambda session, c: roles(session, lambda role, _: weapons_worn(
               session, quality=c["equipQuality"], role=role) >= c["needEquipNum"]),
           "FishLevelUp": lambda session, c: session.fishing.saved["level"],
           "GetStarLevelWeapon": lambda session, c: sum(weapon["enhanceLevel"] >= c["level"] for weapon in session.weapons.values()),
           "WeaponModuleBuild": built,
           "WeaponModuleStatusChange": lambda session, c: sum(level >= c["refineLevel"] for level in session.avatar.get("modLevels", {}).values()),
           "AcquireNewEquip": owned, "GamePlaySucceed": won,
           "ReceiveReward": lambda session, c: sum(session.avatar.get("received", {}).get(reward, 0) for reward in c["rewardNo"])}


class Handbook:
    """That of a session's player. Saved in avatar["handbook"]: the chapter he is at (level; 0: he does not have the Handbook
    yet), the targets whose reward waits for him (ready) and those he has claimed, and his New Light XP (score)."""
    def __init__(self, session):
        self.session = session
        self.diaries = diaries.Diaries(session)
        self.told = {}  # HandBook_listenTargets, as the client has it
        self.season = True  # whether the client has the season open

    def state(self):
        return self.session.avatar.setdefault("handbook", {"level": 0, "ready": [], "claimed": [], "score": 0})

    def level(self):
        return self.state()["level"]

    def quests(self):
        """Those that the targets of the chapters so far ask for."""
        found = [wanted(t) for level in range(1, self.level() + 1) for t in targets(level)]
        return {want["condition"]["taskID"] for want in found if want.get("listenEvent") == "TaskStepSuccess"}

    def count(self, target):
        """At most as often as the target wants it."""
        want = wanted(target)
        if want.get("handleType") == "addSubTargetValue" and possible(target):
            done = sum(self.count(t) >= wanted(t).get("targetValue", 1) for t in parts(want))
            return min(done, want.get("targetValue", 1))
        if want.get("listenEvent") not in COUNTED:
            return 0
        return min(COUNTED[want["listenEvent"]](self.session, goal_condition(target)), want.get("targetValue", 1))

    def tell(self, **props):
        self.session.set_props(self.session.avatar_id, {"HandBook_" + name: value for name, value in props.items()})

    def props(self):
        """What the client has to know from the login on."""
        if not chapters():
            return {}
        state, self.season = self.state(), True
        self.told = {t: 0 for level in chapters() for t in targets(level) if t not in state["ready"] + state["claimed"]}
        # 1 from the start, as in recordings: pages that name a chapter fail with 0
        return {**self.diaries.props(), "HandBook_chapterLevel": max(1, state["level"]), "HandBook_listenTargets": dict(self.told), "HandBook_trainingScore": state["score"],
                "HandBook_targetRewardData": list(state["ready"]), "HandBook_chapterRewardData": []}

    def functions(self):
        """The same, for FunctionOpen_funStateDict."""
        return {HANDBOOK: 1} if chapters() and not self.level() else {}

    def open(self, tell=True):
        """The player gets the Handbook: "New chapter unlocked". The client announces it when the function opens."""
        if self.level() or not chapters():
            return
        self.state()["level"] = min(chapters())
        gate.DB.save()
        if tell:
            self.tell(chapterLevel=self.level())
            self.check()
            self.session.set_attr(self.session.avatar_id, ["FunctionOpen_funStateDict", HANDBOOK], 0)

    def show_season(self, shown):
        """The Ghost menu has one card for both, and shows the season as long as that is open (GhostUI._IsFinalStage). On the live
        server it opens after the last chapter. Here it is locked only while a quest waits for the Handbook; that is ours."""
        if shown != self.season:
            self.season = shown  # taken away, not 0: the client would announce it
            self.session.set_attr(self.session.avatar_id, ["FunctionOpen_funStateDict", SEASON], None if shown else 1)

    def check(self):
        """Something has changed that targets may wait for."""
        self.diaries.check()
        state, me, ready = self.state(), self.session.avatar_id, []
        must = [t for level in range(1, self.level() + 1) for t in targets(level, ("mustTargets",)) if t in self.told and not possible(t)]
        if must:
            self.session.log(f"handbook: nothing counts yet for targets {must}, they are done")
        for target in [t for level in range(1, self.level() + 1) for t in targets(level) if t in self.told]:
            count = self.count(target)
            if count >= wanted(target).get("targetValue", 1) or target in must:
                del self.told[target]
                ready.append(target)
            elif count != self.told[target]:
                self.told[target] = count
                self.session.set_attr(me, ["HandBook_listenTargets", target], count)
        if ready:
            state["ready"] += ready
            gate.DB.save()
            for target in ready:  # the client shows that it is done
                self.session.log(f"handbook: target {target} is done")
                self.session.set_attr(me, ["HandBook_listenTargets", target], None)
                self.session.list_append(me, "HandBook_targetRewardData", target)
        self.session.conditions.check()
        self.session.season.check()

    def claim(self, *wishes):
        """The rewards of these targets."""
        state = self.state()
        wishes = [target for target in dict.fromkeys(wishes) if target in state["ready"]]
        if not wishes:
            return
        for target in wishes:
            self.session.list_pop(self.session.avatar_id, "HandBook_targetRewardData", state["ready"].index(target))
            state["ready"].remove(target)
        state["claimed"] += wishes
        gate.DB.save()
        self.session.rewards.give(*filter(None, [wanted(target).get("targetReward") for target in wishes]))

    def claim_chapter(self, chapter):
        """The reward of a chapter, once all its targets are claimed. The next one begins before the reward is shown: the client
        announces the chapter it is at when the player closes the reward (HandBookComponent._RewardUIClose)."""
        state, must = self.state(), targets(chapter, ("mustTargets",))
        if chapter != self.level() or not must or not {*must} <= {*state["claimed"]} or chapter + 1 not in chapters():
            return
        state["level"] = chapter + 1
        gate.DB.save()
        self.session.log(f"handbook: chapter {chapter} is over")
        # the client works out the new chapter when HandBook_chapterRewardData changes (_OnChapterRewardReceive)
        self.session.list_append(self.session.avatar_id, "HandBook_chapterRewardData", chapter)
        self.tell(chapterLevel=state["level"])
        self.check()
        self.session.list_pop(self.session.avatar_id, "HandBook_chapterRewardData", 0)
        self.session.rewards.give(chapters()[chapter]["chapterReward"])
        self.session.quests.grown()
        self.session.mentor.chapter()

    def receive(self, reward):
        """The player has got a reward (RewardDetail) that targets wait for."""
        got = self.session.avatar.setdefault("received", {})
        got[reward] = got.get(reward, 0) + 1
        gate.DB.save()
        self.session.season.happened("ReceiveReward", rewardNo=reward)
        self.check()

    def learn(self, number):
        """New Light XP (rewards.py)."""
        self.state()["score"] += number
        self.tell(trainingScore=self.state()["score"])


class Handlers:
    """The client's calls about the Handbook, for GateSession."""
    def cs_HandBook__StartTraining(self, eid, dungeon, *rest):
        """BEGIN of a lesson or of a trial."""
        bootcamp.begin(self, dungeon)

    def cs_HandBook__ReceiveTargetReward(self, eid, target, *rest):
        self.handbook.claim(target)

    def cs_HandBook__ReceiveMultiTargetReward(self, eid, wishes, *rest):
        self.handbook.claim(*wishes)

    def cs_HandBook__ReceiveChapterReward(self, eid, chapter, *rest):
        self.handbook.claim_chapter(chapter)
