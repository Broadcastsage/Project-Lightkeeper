"""Which activities the player may start, as in the live game (docs/live.md). Only with DRGATE_LIMITS=1, and only for a character who begins with
it: one stuck mission would close the raids, and many of the missions are still guesses. Without it all is open but Morgran's Hunt below its level.

The check is in the code that the client shares with the live server (GameplayUtil.UValidSetGameplay): nobody gets into an activity that is
locked for him (Gameplay_lockGameplay), and nobody below its team level (ActivityRuleData.minRoleLevel). minLevel, which most activities have
too, is only for what the client shows. The condition that opens an activity is its conditionID (UnlockConditionData, conditions.py): a chapter
of the Handbook, a step of a quest, a team level, the form before it, a stage of the season.

Ours: what nobody could ever open here stays open (possible), and so does what a quest of the player asks for, and what he has won before."""
import functools
import os

import combat
import conditions
import gate
import handbook
import hardprey
import quests
import rewards
import strikes

LOW_LEVEL, NOT_MET = 1, 9  # UConst.ActivityLockState: LOW_LEVEL, CONDITION_NOT_MEET
MEMBER_LOCK, LEVEL_LESS = 16, 18  # UConst.MatchStatusCode: GAMEPLAY_MEMBER_LOCK, MAX_ROLE_LEVEL_LESS


def rules(gameplay):
    return combat.table("ActivityRuleData").get(str(gameplay), {})


def condition(gameplay):
    return combat.table("UnlockConditionData").get(str(rules(gameplay).get("conditionID")), {})


def wanted():
    """The switch, off by default."""
    return os.environ.get("DRGATE_LIMITS") == "1"


def begins(avatar):
    """Whether this character has not done anything yet."""
    return not (avatar.get("finished") or avatar.get("questsDone")) and avatar.get("teamLevel", 1) <= 1


def playable(session, gameplay):
    """Whether one can win it here."""
    return bool(quests.steps_for(gameplay) or strikes.course(gameplay) or strikes.game(gameplay)
                or session.nine.known(gameplay) or session.race.known(gameplay))


POSSIBLE = {"teamLevel": lambda session, level: level <= max(rewards.team_levels(), default=1),  # 999: the live game had closed it
            "chapterLevel": lambda session, chapter: chapter in handbook.chapters(),
            "targetID": lambda session, target: handbook.possible(target),
            "taskInfo": lambda session, wanted: all(quests.script(int(quest)) for quest in (wanted if isinstance(wanted, dict) else [wanted])),
            "gameplayID": lambda session, plays: all(playable(session, play) for play in plays)}


def possible(session, wants):
    """Whether the server has what a condition waits for."""
    found = [kind in conditions.KINDS and bool(POSSIBLE.get(kind, lambda *_: True)(session, wanted))
             for kind, wanted in wants.items() if kind not in conditions.WORDS]
    return bool(found) and (any if wants.get("orLogic") else all)(found)


class Locks:
    """Those of a session's player."""
    def __init__(self, session):
        self.session = session
        self.told = None  # Gameplay_lockGameplay, as the client has it
        self.possible = functools.lru_cache(None)(lambda number: possible(session, combat.table("UnlockConditionData")[number]))

    @property
    def on(self):
        """Whether the limits are for this player. That is decided once, at his first login with the switch: whoever has played before never gets
        them."""
        if not wanted():
            return False
        avatar = self.session.avatar
        if "limits" not in avatar:
            avatar["limits"] = begins(avatar)
            gate.DB.save()
        return avatar["limits"]

    def locked(self, gameplay):
        """Whether its condition is not met yet."""
        wants, session = condition(gameplay), self.session
        return (bool(wants) and not conditions.met(session, wants) and self.possible(str(rules(gameplay)["conditionID"]))
                and str(gameplay) not in session.avatar.get("finished", {}) and not session.quests.asks_for(gameplay))

    def away(self, gameplay):
        """Whether it is a mission of the Legendary Campaign that does not come this week."""
        rule = rules(gameplay)
        return (rule.get("gameplayType") == strikes.LEGENDARY and strikes.on_page(f"{rule['entranceID']}01")
                and rule["entranceID"] not in self.session.strikes.week
                and not self.session.quests.asks_for(gameplay))

    def why(self, gameplay, asked=False):
        """Why the player may not start it (UConst.ActivityLockState), or None. asked: a quest wants the playlist that it is in, so its own
        condition does not count, but its team level does."""
        on = self.on
        if on and not asked and (self.locked(gameplay) or self.away(gameplay)):
            return NOT_MET
        if not on and not hardprey.rules(gameplay):  # the Hunt always has its level: it is as new as that
            return None
        return LOW_LEVEL if self.session.avatar.get("teamLevel", 1) < rules(gameplay).get("minRoleLevel", 1) else None

    def refusal(self, gameplay, why):
        """The code and the details for the client, as UValidSetGameplay returns them."""
        me, name = self.session.avatar_id.decode(), self.session.avatar.get("name", "")
        if why == LOW_LEVEL:
            return LEVEL_LESS, {"avatarList": [me], "avatarName": {me: name}}
        return MEMBER_LOCK, {"avatarData": {me: why}, "avatarName": {me: name}, "gameplayID": gameplay}

    def all(self):
        return [int(gameplay) for gameplay in combat.table("ActivityRuleData") if self.locked(gameplay)] if self.on else []

    def tell(self):
        """The client shows a lock and what is missing. The property is a list: a map is a TypeError for the client."""
        if (now := self.all()) != (self.told or []):
            self.told = now
            self.session.set_props(self.session.avatar_id, {"Gameplay_lockGameplay": now})
