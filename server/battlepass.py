"""The battle pass: its quests, its XP and the rewards of the free row (Ghost menu, docs/season.md).

Tables of the client: BattlePassSeasonData (the passes: two in a season), BattlePassRewardData (the rewards of the 50 levels),
BattlePassTaskData (the quests: weekly ones, and those of the whole act) and TargetListenData (what a quest waits for).

The client works out the level from the XP, a hundred for each. Property taskData says how often a quest's reward can be claimed; -1: it has
been, for good. A weekly quest begins anew each time it is finished (weekTaskRecived: how often it was claimed this week).
The premium row was sold for money: here nobody has it. See season.py for what the server does not have yet; quests that wait for it stay open."""
import functools
import time

import bounties
import combat
import gate
import handbook
import season

ACT, WEEKLY = 0, 1  # BattlePassTools.TaskType: Challenge ("Act Quests"), Weekly
XP = 100  # for a level (BattlePassConstantData.Levelupexp)
WEEK_XP = 1200  # more for each week of an act. Ours: a recording had 10800, in the ninth week of its act
CLAIMED = -1


def act():
    """(the pass of these weeks, since when). Each season has two acts."""
    passes = sorted(int(key) for key, row in combat.table("BattlePassSeasonData").items() if row.get("seasonID") == gate.SEASON)
    row = combat.table("SeasonData").get(str(gate.SEASON), {})
    if len(passes) < 2 or "partTwoTime" not in row:
        return gate.SEASON_PASS, time.time()
    begins = [season.moment(row[name]) for name in ("startTime", "partTwoTime")]
    later = time.time() >= begins[1]
    return passes[later], begins[later]


def number():
    return act()[0]


def limit():
    """How much XP the weekly quests can have given in this act by now."""
    return WEEK_XP * max(1, bounties.week() - (int(act()[1] - 4 * 3600) // 86400 - 4) // 7 + 1)


@functools.lru_cache(None)
def quests():
    return {int(quest): row for quest, row in combat.table("BattlePassTaskData").items()}


def levels():
    return combat.table("BattlePassRewardData").get(str(number()), {})


class BattlePass:
    """That of a session's player. Saved in avatar["pass"]: its number (id), his XP (exp) and that of the weekly quests (gained), whether he has seen
    the poster, how far his quests are (counts), how often their rewards can be claimed (ready) and were claimed this week (rounds), and the
    levels whose reward waits for him (free); full: the chests for levels above the last one."""
    def __init__(self, session):
        self.session = session

    def state(self):
        state = self.session.avatar.setdefault("pass", {})
        if state.get("id") != number():
            state.clear()
            state.update(id=number(), exp=0, gained=0, week=bounties.week(), poster=False, counts={}, ready={}, rounds={}, free=[], full=0)
        if state["week"] != bounties.week():  # what can be claimed stays; that is ours
            weekly = {str(quest) for quest, row in quests().items() if row["type"] == WEEKLY}
            state.update(week=bounties.week(), rounds={}, counts={quest: n for quest, n in state["counts"].items() if quest not in weekly})
        return state

    def level(self):
        return self.state()["exp"] // XP

    def props(self):
        """For the login, and when a new week or a new pass begins."""
        state = self.state()
        found = {"seasonID": state["id"], "exp": state["exp"], "level": self.level(), "weekExp": state["gained"], "weekExpLimit": limit(),
                 "posterShow": state["poster"], "freeReward": list(state["free"]), "advReward": [], "advState": 0,
                 "fullLvRewardCounts": state["full"], "weekTaskRecived": {int(quest): n for quest, n in state["rounds"].items()},
                 "targetData": {quest: state["counts"].get(str(quest), 0) for quest in quests()},
                 "taskData": {quest: state["ready"].get(str(quest), 0) for quest in quests()}}
        return {"Seasonpass_" + name: value for name, value in found.items()} if quests() else {}

    def tell(self, **props):
        self.session.set_props(self.session.avatar_id, {"Seasonpass_" + name: value for name, value in props.items()})

    def change(self, name, quest, value):
        self.session.set_attr(self.session.avatar_id, ["Seasonpass_" + name, quest], value, gate.PROP_INT)

    def tick(self):
        """Now and then: a week or an act can end while he plays."""
        before = self.session.avatar.get("pass", {})
        before = before.get("id"), before.get("week")
        state = self.state()
        if before != (state["id"], state["week"]):
            gate.DB.save()
            self.session.set_props(self.session.avatar_id, self.props())

    # ---- the quests ----
    def happened(self, event, times=1, **facts):
        """Something that quests may wait for."""
        state = self.state()
        for quest, row in quests().items():
            want, key = handbook.wanted(quest), str(quest)
            over = row["type"] == ACT and state["ready"].get(key)
            if over or want.get("listenEvent") != event or not season.fits(facts, want.get("condition") or {}):
                continue
            count, goal = state["counts"].get(key, 0) + times, want.get("targetValue", 1)
            if count >= goal:
                done, left = (1, goal) if row["type"] == ACT else divmod(count, goal)
                state["ready"][key], count = state["ready"].get(key, 0) + done, left
                self.session.log(f"battle pass: quest {quest} is finished")
            state["counts"][key] = count
            gate.DB.save()
            self.change("targetData", quest, count)
            if state["ready"].get(key):
                self.change("taskData", quest, state["ready"][key])

    def claim(self, kind):
        """The rewards of all finished quests of a kind."""
        state, found = self.state(), []
        for quest, row in quests().items():
            key, times = str(quest), state["ready"].get(str(quest), 0)
            if row["type"] != kind or times <= 0:
                continue
            found += [row["rewardID"]] * times
            state["ready"][key] = CLAIMED if kind == ACT else 0
            if kind == WEEKLY:
                state["rounds"][key] = state["rounds"].get(key, 0) + times
                self.change("weekTaskRecived", quest, state["rounds"][key])
            self.change("taskData", quest, state["ready"][key])
        gate.DB.save()
        if found:
            self.session.rewards.give(*found)

    # ---- the levels ----
    def learn(self, item, more):
        """Battle Pass XP. There are two items for it: what comes from the weekly quests has a limit."""
        state = self.state()
        if (combat.table("ItemData").get(str(item), {}).get("clsParam") or {}).get("weekLimit", 1):
            more = min(more, max(0, limit() - state["gained"]))
            state["gained"] += more
        before, chests = self.level(), state["full"]
        state["exp"] += more
        now = self.level()
        for level in range(before + 1, now + 1):
            if "FreeReward" in levels().get(str(level), {}):
                state["free"].append(level)
                self.session.list_append(self.session.avatar_id, "Seasonpass_freeReward", level)
            elif level > len(levels()):
                state["full"] += 1
        gate.DB.save()
        self.tell(exp=state["exp"], weekExp=state["gained"], **({"level": now} if now != before else {}),
                  **({"fullLvRewardCounts": state["full"]} if state["full"] != chests else {}))
        self.session.season.check()

    def claim_levels(self, *, chests_only=False):
        state = self.state()
        found = [combat.table("BattlePassSeasonData")[str(state["id"])]["seasonChestRewards"]] * state["full"]
        if not chests_only:
            found += [levels()[str(level)]["FreeReward"] for level in state["free"]]
            while state["free"]:
                state["free"].pop()
                self.session.list_pop(self.session.avatar_id, "Seasonpass_freeReward", len(state["free"]))
        if state["full"]:
            state["full"] = 0
            self.tell(fullLvRewardCounts=0)
        gate.DB.save()
        if found:
            self.session.rewards.give(*found)

    def seen(self):
        """He has seen the poster of this pass."""
        self.state()["poster"] = True
        gate.DB.save()
        self.tell(posterShow=True)


class Handlers:
    """The client's calls about the battle pass, for GateSession."""
    def cs_Seasonpass__PosterShowed(self, eid, *rest):
        self.battlepass.seen()

    def cs_Seasonpass__ReceiveAllTaskReward(self, eid, kind, *rest):
        self.battlepass.claim(kind)

    def cs_Seasonpass__ReceiveRewardAll(self, eid, *rest):
        self.battlepass.claim_levels()

    def cs_Seasonpass__ReceiveFullReward(self, eid, *rest):
        self.battlepass.claim_levels(chests_only=True)
