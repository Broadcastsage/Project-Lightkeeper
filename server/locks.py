"""Which activities the player may start, as in the live game (docs/live.md).

The check is in the code that the client shares with the live server (GameplayUtil.UValidSetGameplay): nobody gets into an activity that is
locked for him (Gameplay_lockGameplay), and nobody below its team level (ActivityRuleData.minRoleLevel). minLevel, which most activities have
too, is only for what the client shows. The condition that opens an activity is its conditionID (UnlockConditionData, conditions.py): a chapter
of the Handbook, a step of a quest, a team level, the form before it, a stage of the season.

Ours: what nobody could ever open here stays open (possible), and so does what a quest of the player asks for, and what he has won before."""
import functools

import combat
import conditions
import handbook
import quests
import rewards
import strikes

LOW_LEVEL, NOT_MET = 1, 9  # UConst.ActivityLockState: LOW_LEVEL, CONDITION_NOT_MEET
MEMBER_LOCK, LEVEL_LESS = 16, 18  # UConst.MatchStatusCode: GAMEPLAY_MEMBER_LOCK, MAX_ROLE_LEVEL_LESS


def rules(gameplay):
    return combat.table("ActivityRuleData").get(str(gameplay), {})


def condition(gameplay):
    return combat.table("UnlockConditionData").get(str(rules(gameplay).get("conditionID")), {})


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

    def locked(self, gameplay):
        """Whether its condition is not met yet."""
        wants, session = condition(gameplay), self.session
        return (bool(wants) and not conditions.met(session, wants) and self.possible(str(rules(gameplay)["conditionID"]))
                and str(gameplay) not in session.avatar.get("finished", {}) and not session.quests.asks_for(gameplay))

    def why(self, gameplay, asked=False):
        """Why the player may not start it (UConst.ActivityLockState), or None. asked: a quest wants the playlist that it is in, so its own
        condition does not count, but its team level does."""
        if not asked and self.locked(gameplay):
            return NOT_MET
        return LOW_LEVEL if self.session.avatar.get("teamLevel", 1) < rules(gameplay).get("minRoleLevel", 1) else None

    def refusal(self, gameplay, why):
        """The code and the details for the client, as UValidSetGameplay returns them."""
        me, name = self.session.avatar_id.decode(), self.session.avatar.get("name", "")
        if why == LOW_LEVEL:
            return LEVEL_LESS, {"avatarList": [me], "avatarName": {me: name}}
        return MEMBER_LOCK, {"avatarData": {me: why}, "avatarName": {me: name}, "gameplayID": gameplay}

    def all(self):
        return [int(gameplay) for gameplay in combat.table("ActivityRuleData") if self.locked(gameplay)]

    def tell(self):
        """The client shows a lock and what is missing. The property is a list: a map is a TypeError for the client."""
        if (now := self.all()) != self.told:
            self.told = now
            self.session.set_props(self.session.avatar_id, {"Gameplay_lockGameplay": now})
