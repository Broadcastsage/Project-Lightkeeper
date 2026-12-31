"""The fireteam finder and the fireteam codes (docs/fireteams.md says what the client expects).

Both belong to the leader: a listing says what he wants to play, and others find it in their list; a code lets somebody in who has got it from him.
Nothing is saved. Whoever is the next leader takes over both (Team.lead)."""
import math
import random
import time

import combat
import friends
import others
import social

CODES = 36 ** 5, 2 ** 31  # six letters and digits in the window. It does not take more than 31 bits
VALID = 600.0  # seconds that a code counts. Ours
CODE, UNTIL, LISTING, TARGET, LEVEL = "teamCode", "teamCodeValidTime", "teamRecruitment", "targetGameplayID", "targetTeamLevel"
NONE = {"id": "", "editTime": 0}  # an empty id: no listing (TeamConst.NO_RECRUIT_FLAG)
WRONG_CODE = 26  # JOIN_RESULT_
OK, FOUND_NOT, FOUND_FULL = 0, 1, 2  # RECRUITMENT_RESULT_
P_UNKNOWN, P_FULL, P_LISTED, P_NOT_LEADER, P_PLAYING, P_LOCKED = 1, 2, 3, 4, 5, 7  # POST_RECRUITMENT_RESULT_ (1: something is missing)
FOR_ANOTHER = 16  # QUIT_TEAM_REASON_QUIT_REQUEST_RECRUITMENT
T_OK, T_NOT_LEADER, T_UNKNOWN, T_PLAYING = 0, 1, 2, 3  # SET_GAMEPLAY_
# What a listing says besides its activity (UConst.RecruitmentKey): the kind of value, and the longest text or list
ALL, ANY = 0, -1  # the activity of "All Activities", and a filter or a wish that is not set
KEYS = {"title": str, "comments": str, "language": int, "templateID": int, "teamLevel": int, "troveRank": int, "chapterLevel": int, "pvpRank": int,
        "prestigeStrikeRank": int, "prestigeLayer": int, "prestigeModifierData": dict, "needVoice": bool, "autoJoin": bool, "tagList": list}
LONGEST, MOST = 200, 50
HISTORY, KEPT = "Team_teamRecruitmentHistory", 10  # his own earlier listings, {id: listing}, and how many of them (ours). Saved in avatar["listings"]


def rules(gameplay):
    return combat.table("ActivityRuleData").get(str(gameplay), {})


def number(value):
    """Of the client, which can send anything."""
    return int(value) if isinstance(value, (int, float)) and math.isfinite(value) else 0


class Board:
    """That of one player. It has something in it only while he is the leader of a fireteam, or alone."""
    def __init__(self, session):
        self.session = session
        self.code, self.until = 0, 0.0
        self.listing, self.target, self.level = None, 0, 0
        self.watched = {}  # of his window: {team id: what it has been told}
        self.next = 0.0

    @property
    def team(self):
        return self.session.strikes.fireteam

    def members(self):
        return [self.session, *self.team.mates()]

    # ---- what the clients of his fireteam see ----
    def show(self, *those):
        """To these, or to all of them. The end of the code comes before the code: at that the window looks at both."""
        state = {UNTIL: self.until, CODE: self.code, TARGET: self.target, LEVEL: self.level, LISTING: self.listing or NONE}
        for one in those or self.members():
            told = one.strikes.fireteam.board_told
            for name, value in state.items():
                if told.get(name, NONE if name == LISTING else 0) != value:
                    told[name] = value
                    one.set_attr(one.avatar_id, ["Team_teamData", name], value)

    def hand(self, new):
        """Somebody else leads."""
        new.code, new.until, new.listing, new.target, new.level = self.code, self.until, self.listing, self.target, self.level
        self.clear()

    def clear(self):
        self.code, self.until, self.listing, self.target, self.level = 0, 0.0, None, 0, 0

    def tick(self, now):
        if now < self.next:
            return
        self.next = now + 1.0
        if self.code and time.time() > self.until:
            self.code, self.until = 0, 0.0
            self.show()
        if self.listing and self.session.strikes.gameplay:  # they play already. Ours
            self.end()
        elif self.listing and len(self.members()) >= self.room():
            gameplay = self.listing["gameplayID"]
            self.end()
            for one in self.members():
                one.entity_call("Team.SyncRecruitmentFull", gameplay, eid=one.avatar_id)
        if self.watched:
            self.watch()

    # ---- a code ----
    def new_code(self):
        if self.team.leads:
            used = {board.code for board in boards()}
            self.code = next(code for code in iter(lambda: random.randrange(*CODES), None) if code not in used)
            self.until = float(int(time.time() + VALID))
            self.show()

    def no_code(self):
        if self.team.leads and self.code:
            self.code, self.until = 0, 0.0
            self.show()

    def enter_code(self, code):
        """Who has the code is let in at once, whatever the leader has chosen for requests: he has given it away himself. Ours."""
        import fireteams  # it has this module
        me = self.session
        board = next((board for board in boards() if code and board.code == number(code) and time.time() <= board.until), None)

        def reply(code):
            me.entity_call("Team.RequestJoinTeamReply", code, {}, eid=me.avatar_id)
        if not board or board.session is me or strangers(me, board.session):
            return reply(WRONG_CODE)
        if self.team.team:
            return reply(fireteams.J_IN_TEAM)
        if len(board.members()) >= fireteams.SIZE:
            return reply(fireteams.J_FULL)
        board.let_in(me)
        me.entity_call("Team.TeamCodeAutoJoinSucceed", eid=me.avatar_id)

    def let_in(self, who):
        self.session.strikes.stop_looking(True)  # those who look now are one more
        self.team.grow(who)

    # ---- a listing ----
    def room(self, gameplay=None):
        """How many can be in the fireteam of the listing."""
        import fireteams
        return min(fireteams.SIZE, rules(self.listing["gameplayID"] if gameplay is None else gameplay).get("maxTeamAvatarNum") or fireteams.SIZE)

    def post(self, data, edit=False):
        me = self.session

        def reply(code):
            me.entity_call("Team.RequestPostRecruitmentReply", code, {}, eid=me.avatar_id)
        data = data if isinstance(data, dict) else {}
        if "gameplayID" not in data and not edit:  # "Post again" in the history sends only the id of the earlier one
            data = me.avatar.get("listings", {}).get(str(data.get("templateID")), {})
        gameplay = data.get("gameplayID") if type(data.get("gameplayID")) is int else -1
        if not self.team.leads:
            return reply(P_NOT_LEADER)
        if edit != bool(self.listing):
            return reply(P_LISTED) if self.listing else None
        if me.strikes.gameplay:
            return reply(P_PLAYING)
        if gameplay != ALL and not rules(gameplay) or "gameplayID" not in data:
            return reply(P_UNKNOWN)
        if gameplay != ALL and me.conditions.locks.why(gameplay):
            return reply(P_LOCKED)
        if len(self.members()) >= self.room(gameplay):
            return reply(P_FULL)
        said = {key: data[key] for key, kind in KEYS.items() if type(data.get(key)) is kind}
        said = {key: value[:LONGEST] if isinstance(value, str) else [str(tag)[:LONGEST] for tag in value[:10]] if isinstance(value, list)
                else dict(list(value.items())[:10]) if isinstance(value, dict) else value
                for key, value in said.items()}
        now = time.time()
        self.listing = {**said, "gameplayID": gameplay, "id": self.listing["id"] if edit else f"{me.avatar['roleid']}_{int(now * 1000)}", "editTime": now}
        self.show()
        self.remember()
        reply(OK)

    def remember(self):
        """In his history. One that says the same as an earlier one takes its place."""
        import gate  # it has this module
        me, new = self.session, dict(self.listing)
        past = me.avatar.setdefault("listings", {})

        def says(listing):
            return {key: value for key, value in listing.items() if key not in ("id", "editTime")}
        gone = [key for key, old in past.items() if key != new["id"] and says(old) == says(new)]
        gone += sorted((key for key in past if key not in (*gone, new["id"])), key=lambda key: -past[key]["editTime"])[KEPT - 1:]
        past[new["id"]] = new
        for key in gone:
            del past[key]
            me.set_attr(me.avatar_id, [HISTORY, key], None)
        me.set_attr(me.avatar_id, [HISTORY, new["id"]], new)
        gate.DB.save()

    def end(self):
        if self.listing:
            self.listing = None
            self.show()

    def entry(self):
        """In the list of the others."""
        return {"teamID": "0_" + self.session.avatar_id.decode(), "leaderID": self.session.avatar_id.decode(), LISTING: dict(self.listing),
                "teamMemberDict": {one.avatar_id.decode(): {**one.strikes.fireteam.entry(), "joinTime": one.strikes.fireteam.since or self.listing["editTime"]}
                                   for one in self.members()}}

    # ---- the list ----
    def found(self, wanted):
        me = self.session
        those = [board for board in boards() if board.listing and board.session not in self.members() and not strangers(me, board.session)
                 and fits(board.listing, wanted) and board.listing.get("teamLevel", 0) <= me.avatar.get("teamLevel", 1)
                 and not me.conditions.locks.why(board.listing["gameplayID"])]
        return sorted(those, key=lambda board: -board.listing["editTime"])

    def look(self, wanted, count):
        """An empty list, too: then the window says that there is none."""
        those = self.found(wanted if isinstance(wanted, dict) else {})[:max(0, min(MOST, number(count)))]
        entries = [board.entry() for board in those]
        self.watched = {entry["teamID"]: entry for entry in entries}
        self.session.entity_call("Team.OnGetRecruitmentList", entries, eid=self.session.avatar_id)

    def look_for(self, wanted, uids, reason):
        """The listings of these players."""
        uids = {str(uid) for uid in uids[:MOST]} if isinstance(uids, (list, tuple)) else set()
        entries = [board.entry() for board in self.found(wanted if isinstance(wanted, dict) else {}) if str(board.session.avatar["roleid"]) in uids]
        self.session.entity_call("Team.OnGetRecruitmentListByUIDList", entries, reason, eid=self.session.avatar_id)

    def watch(self):
        """What has changed in the list that he looks at."""
        now, me = {"0_" + board.session.avatar_id.decode(): board for board in boards() if board.listing}, self.session
        for team, old in list(self.watched.items()):
            if team not in now:
                del self.watched[team]
                me.entity_call("Team.SyncDelRecruitment", team, eid=me.avatar_id)
                continue
            new = self.watched[team] = now[team].entry()
            changed = {name: new[name] for name in (LISTING, "teamMemberDict") if new[name] != old[name]}
            gone = {eid: {} for eid in old["teamMemberDict"] if eid not in new["teamMemberDict"]}
            if changed or gone:
                me.entity_call("Team.SyncUpdateRecruitment", team, {"teamMemberDict": {}, **changed}, {"teamMemberDict": gone}, eid=me.avatar_id)

    def answer(self, uid, listing):
        """He wants to join them: at once if the leader has said so, else the leader is asked. If he is in a fireteam his client has asked him before
        whether he wants to leave it."""
        import fireteams
        me = self.session
        board = next((board for board in boards() if board.listing and board.listing["id"] == listing and str(board.session.avatar["roleid"]) == str(uid)), None)

        def reply(code):
            me.entity_call("Team.RequestRecruitmentReply", code, {}, eid=me.avatar_id)
        if not board or board.session in self.members() or strangers(me, board.session):
            return reply(FOUND_NOT)
        if len(board.members()) >= board.room():
            return reply(FOUND_FULL)
        self.team.quit(FOR_ANOTHER)
        if not board.listing.get("autoJoin"):
            return self.team.ask(uid, listed=True)
        board.let_in(me)
        me.entity_call("Team.JoinTeamApplicationRespToApplicant", fireteams.J_ACCEPTED, board.team.team.id, eid=me.avatar_id)

    def aim(self, gameplay, level):
        """What the fireteam is for."""
        me = self.session
        code = (T_NOT_LEADER if not self.team.leads else T_PLAYING if me.strikes.gameplay else T_UNKNOWN if gameplay and not rules(number(gameplay)) else T_OK)
        if code == T_OK:
            self.target, self.level = number(gameplay), number(level)
            self.show()
        me.entity_call("Team.SetTargetGameplayIDReply", code, {}, eid=me.avatar_id)


def strangers(one, other):
    """Whether one of the two has blocked the other."""
    a, b = str(one.avatar["roleid"]), str(other.avatar["roleid"])
    return friends.has_blocked(a, b) or friends.has_blocked(b, a)


def boards():
    """Of all who are here and lead."""
    now = time.monotonic()
    return [one.strikes.fireteam.board for one in social.sessions.values()
            if one.avatar_id and not one.over and not one.offline and now - one.last_seen <= others.SILENT and one.strikes.fireteam.leads]


def fits(listing, wanted):
    """Whether somebody with these filters sees it (GameplayUtil.UCheckRequestRecruitmentFilter)."""
    rule, conditions = rules(listing["gameplayID"]), wanted.get("gameplayCondition")
    if isinstance(conditions, dict) and conditions:
        kind, found = rule.get("gameplayType"), None
        for want, condition in conditions.items():
            kinds = combat.table("ActivityTierData").get(str(want), {}).get("childNode") or [want]  # one that stands for several
            if str(kind) in map(str, kinds):
                found = condition if isinstance(condition, dict) else {}
        if found is None:
            return False
        for key, field in (("entranceIDList", "entranceID"), ("difficultyList", "difficulty")):
            if found.get(key) and rule.get(field) not in found[key]:
                return False
    language = wanted.get("language")
    return (listing.get("teamLevel", 0) >= number(wanted.get("teamLevel")) and
            (language in (None, ANY) or listing.get("language") == language) and (not wanted.get("needVoice") or bool(listing.get("needVoice"))))


class Handlers:
    """The client's calls, for GateSession (with those of fireteams.py)."""
    def cs_Team__RequestNewTeamCode(self, eid, *rest):
        self.strikes.fireteam.board.new_code()

    def cs_Team__RequestReleaseTeamCode(self, eid, *rest):
        self.strikes.fireteam.board.no_code()

    def cs_Team__RequestJoinTeamByTeamCode(self, eid, code, *rest):
        self.strikes.fireteam.board.enter_code(code)

    def cs_Team__PostRecruitment(self, eid, data, *rest):
        self.strikes.fireteam.board.post(data)

    def cs_Team__EditRecruitment(self, eid, data, *rest):
        self.strikes.fireteam.board.post(data, edit=True)

    def cs_Team__CancelRecruitment(self, eid, *rest):
        if self.strikes.fireteam.leads:
            self.strikes.fireteam.board.end()

    def cs_Team__GetRecruitmentList(self, eid, wanted, count=MOST, *rest):
        self.strikes.fireteam.board.look(wanted, count)

    def cs_Team__GetRecruitmentListByUIDList(self, eid, wanted, uids, *rest):
        self.strikes.fireteam.board.look_for(wanted, uids, rest[-1] if rest else None)

    def cs_Team__CancelSyncRecruitment(self, eid, *rest):
        self.strikes.fireteam.board.watched = {}

    def cs_Team__RequestRecruitment(self, eid, team, uid, listing, *rest):
        self.strikes.fireteam.board.answer(uid, listing)

    def cs_Team__SetTargetGameplayID(self, eid, gameplay, level=0, *rest):
        self.strikes.fireteam.board.aim(gameplay, level)
