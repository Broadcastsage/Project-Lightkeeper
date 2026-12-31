"""Fireteams: players who stay together, whatever they do (docs/fireteams.md says what the client expects).

One invites, the other accepts, and from then on both see each other in the fireteam. Who joins comes to the leader. When the leader starts an
activity, all look for it together (Strikes.search, matches.join), and afterwards they are still a fireteam.

A player on his own has none here (Fireteam.team is None); his client sees a fireteam of one (strikes.team). Nothing is saved: when the server ends,
so do the fireteams."""
import secrets
import time

import copies
import finder
import friends
import others
import social

SIZE = 6  # the biggest fireteam of the client (TEAM_SIZE_TYPE_TO_SIZE). How many can go together is up to the activity
WAITS = 30.0  # seconds that an invitation counts if the client says nothing. It says after five that the time is over; ours
KEPT = 120.0  # seconds that the place of somebody who has lost the connection is kept: as long as gate.py keeps his session
EVERY = 1.0  # seconds between two looks at who is there
# UConst.TeamConst
OFFLINE, WAITING, INVITED, FULL, NO_ANSWER, REJECTED, ACCEPTED, IN_IT, BLOCKED = 3, 4, 5, 8, 9, 10, 17, 21, 22  # INVITE_RESULT_
HAS_ONE, TOO_LATE, NOT_INVITED, NO_ROOM, BEGUN, IS_BLOCKED = 1, 2, 3, 4, 7, 22  # ACCEPT_INVITE_RESULT_
J_FULL, J_IN_TEAM, J_WAITING, J_ASKED, J_REJECTED, J_NO_ANSWER, J_ACCEPTED, J_OFFLINE, J_BLOCKED = 2, 4, 5, 6, 7, 8, 20, 23, 31  # JOIN_RESULT_
L_TOO_LATE, L_FULL, L_OTHER, L_OFFLINE = 2, 4, 5, 13  # ACCEPT_JOIN_RESULT_, for the leader
ANYONE, FRIENDS, NOBODY = 0, 1, 2  # UserSettingData 156 and 157: who may invite him, and who may ask to join him
WANTS_NONE, ONLY_FRIENDS, J_WANTS_NONE, J_ONLY_FRIENDS = 25, 29, 28, 29  # INVITE_RESULT_, JOIN_RESULT_
SETTINGS = "Team_banInvite", "Team_banJoin"
JOINING, LEADING = 180.0, 10.0  # MaxApplyJoinTeamTime, MaxRequestLeaderTime: seconds that the leader has for an answer
VOTE, BYE = 12.0, 3.0  # seconds: a question to all is open for 10 (ConstData.VOTE_TIME, measured) and is closed after 2 more; the countdown after it (AllPlayerConfirmExit)
PREPARE, YES, NO = 0, 1, 2  # UConst.ConfirmState
HIMSELF, LOGGED_OUT, KICKED, ALONE = 0, 1, 4, 19  # QUIT_TEAM_REASON_
OWN = 1  # UConst.ExitDungeonType.EXIT_DUNGEON_OWN: out of the activity and the fireteam. 5: only out of the activity
MEMBERS = "Team_teamData", "teamMemberDict"


def name(session):
    return session.avatar.get("name", "")


def settings(avatar):
    """What he has chosen in the settings. At the login the client sets its own ones to this."""
    return {name: avatar.get(name, ANYONE) for name in SETTINGS}


def choose(session, name, value):
    import gate  # it has this module
    if type(value) is int and value in (ANYONE, FRIENDS, NOBODY) and session.avatar.get(name, ANYONE) != value:
        session.avatar[name] = value
        session.set_props(session.avatar_id, {name: value})
        gate.DB.save()


def refuses(avatar, name, who, codes):
    """Why he does not want to hear from this player, if so. codes: from nobody, and only from friends."""
    choice = avatar.get(name, ANYONE)
    if choice == NOBODY:
        return codes[0]
    if choice == FRIENDS and str(who) not in friends.of(str(avatar["roleid"])):
        return codes[1]


def gone(session, now=None):
    """Whether he has lost the connection, or another one plays his character now."""
    return bool(session.over or session not in getattr(session.proto, "sessions", {}).values()
                or (time.monotonic() if now is None else now) - session.last_seen > others.SILENT)


class Team:
    """At least two sessions, in the order in which they came."""
    def __init__(self, leader):
        self.members, self.leader, self.next = [leader], leader, 0.0
        self.numbers = {leader: 1}  # the number beside the name
        self.channel = "T" + secrets.token_hex(8)  # where they write to each other (chat.py). It stays the same with another leader

    @property
    def id(self):
        return "0_" + self.leader.avatar_id.decode()

    def lead(self, session):
        """Somebody else is the leader. Everybody has to have him in the list already. What the old one was asked, he is asked now."""
        old, new = self.leader.strikes.fireteam, session.strikes.fireteam
        if old is not new:
            old.end_vote()
            old.end_leave()
            new.asks, old.asks = old.asks, {}
            old.board.hand(new.board)
            for eid in list(old.wishes):
                old.drop_wish(eid)
        self.leader = session
        for one in (old, new) if new.asks else ():
            one.tell_asks()
        for one in self.members:
            one.strikes.fireteam.tell_leader()
            one.set_attr(one.avatar_id, [*MEMBERS, one.avatar_id.decode(), "quitTeamTag"], session.avatar_id.decode())
        new.board.show(*self.members)

    def add(self, session, instead=None):
        """instead: the old session of the same player, who is back."""
        number = self.numbers.pop(instead, None) or next(n for n in range(1, SIZE + 1) if n not in self.numbers.values())
        self.numbers[session] = number
        mine = session.strikes.fireteam
        mine.team, mine.since = self, time.time()
        if not instead:
            mine.board.clear()  # what he has offered himself is over
        if instead:
            mine.since = instead.strikes.fireteam.since
            self.members[self.members.index(instead)] = session
        else:
            self.members.append(session)
        for one in self.members:
            if one is not session:
                one.strikes.fireteam.put(session)
                mine.put(one)
        mine.put(session)
        if self.leader is instead:
            self.lead(session)
        else:
            mine.tell_leader()
        self.leader.strikes.fireteam.board.show(session)
        if instead:
            instead.strikes.fireteam.team = None
            for one in self.members:
                if one is not session:
                    one.strikes.fireteam.drop(instead)

    def remove(self, session, reason):
        session.strikes.stop_looking(True)  # and with him, all who look together with him
        self.leader.strikes.fireteam.answer_vote(session, NO)
        self.leader.strikes.fireteam.answer_leave(session, NO)
        self.leader.strikes.fireteam.drop_wish(session.avatar_id.decode())
        self.members.remove(session)
        del self.numbers[session]
        if self.leader is session:
            self.lead(self.members[0])
        for one in self.members:
            one.strikes.fireteam.drop(session)
            one.entity_call("Team.OnMemberExitTeam", name(session), reason, eid=one.avatar_id)
        mine = session.strikes.fireteam
        mine.team = None
        for one in self.members:
            mine.drop(one)
        mine.tell_leader()
        mine.put(session)
        mine.board.show(session)
        session.entity_call("Team.RpcNotifyExitTeam", reason, eid=session.avatar_id)
        if len(self.members) == 1:
            last = self.members[0].strikes.fireteam
            last.team = None
            last.put(last.session)

    def tick(self, now):
        """Who is gone is shown so, and his place is kept for a while. If he comes back, he has a new session."""
        if now < self.next:
            return
        self.next = now + EVERY
        for one in self.members[:]:
            if len(self.members) < 2:
                return
            back = next((new for new in getattr(one.proto, "sessions", {}).values() if new is not one and not new.over and new.avatar_id
                         and str(new.avatar.get("roleid")) == str(one.avatar["roleid"])), None) if gone(one, now) else None
            if back and not back.arrived:
                continue  # he is on his way: however long he loads, the place stays his
            if back and not back.offline and not back.strikes.fireteam.team:
                self.add(back, instead=one)
            elif back or gone(one, now) and now - one.last_seen > KEPT:
                self.remove(one, LOGGED_OUT)
        for one in self.members:
            one.strikes.fireteam.look(now)


class Fireteam:
    """That of one player."""
    def __init__(self, session):
        self.session = session
        self.team, self.since = None, 0.0
        self.invites = {}  # of others to him: {entity id: (session, until when)}
        self.room = ""  # the channel that the client knows of
        self.asks = {}  # of the leader, who wants to join: {entity id: (session, until when, entry)}
        self.wishes = {}  # of the leader, who wants to be it: {entity id: until when}
        self.vote = None  # of the leader, whether they play once more: ({session: state}, until when)
        self.leave = None  # of the leader, whether all leave the mission: ({session: state}, until when)
        self.again = False  # they do not leave, but start it again
        self.bye = None  # after that: (who leaves, when)
        self.fields = {}  # what has changed in his entry since the login
        self.shown = {"online": True, "dead": False, "canRevive": False}
        self.board, self.board_told = finder.Board(session), {}  # his code and his listing if he leads; and what his client knows of those of his leader

    # ---- who is in it ----
    def mates(self):
        return [one for one in self.team.members if one is not self.session] if self.team else []

    @property
    def leads(self):
        """Whether he decides what is played. Alone he does."""
        return not self.team or self.team.leader is self.session

    def move(self, new):
        """The same player has another session now, and nothing changes for anybody (Crew.step_out)."""
        me, team, self.session, self.board.session = self.session, self.team, new, new
        new.strikes.fireteam, me.strikes.fireteam = self, Fireteam(me)
        if team:
            team.members[team.members.index(me)], team.numbers[new] = new, team.numbers.pop(me)
            if team.leader is me:
                team.leader = new
        for one in social.sessions.values():  # what he has asked others, and they have not answered yet
            for waiting in one.strikes.fireteam.invites, one.strikes.fireteam.asks:
                for eid, (who, *rest) in waiting.items():
                    if who is me:
                        waiting[eid] = new, *rest

    def together(self):
        """Those of the fireteam who are in the same mission as he is now."""
        match = self.session.trove.match  # there each has his own course of it (rivals.py)
        crew = match.members() if match else self.session.crew.members()
        return [one for one in self.mates() if one in crew]

    # ---- what the client sees ----
    def entry(self):
        """What the others see of him."""
        import strikes  # it has this module
        session, me = self.session, self.session.avatar_id.decode()
        mine = strikes.team(me, session.avatar, session.characters.role)[MEMBERS[0]][MEMBERS[1]][me]
        return {**mine, "spaceno": session.spaceno, **self.fields, **self.shown, "roleID": session.characters.role,
                "teamNo": self.team.numbers.get(session, 1) if self.team else 1,
                "quitTeamTag": self.team.leader.avatar_id.decode() if self.team else "", **({"joinTime": self.since} if self.since else {})}

    def put(self, session):
        """An entry in the list: a new one, or all of it again."""
        self.session.set_attr(self.session.avatar_id, [*MEMBERS, session.avatar_id.decode()], session.strikes.fireteam.entry())
        room = self.team.channel if self.team else ""
        if session is self.session and room != self.room:  # the client asks for what is there, and shows the tab of the fireteam
            self.room = room
            session.set_props(session.avatar_id, {"Chat_teamChannelId": room})

    def drop(self, session):
        self.session.set_attr(self.session.avatar_id, [*MEMBERS, session.avatar_id.decode()], None)

    def tell_leader(self):
        me = self.session.avatar_id
        leader = self.team.leader.avatar_id.decode() if self.team else me.decode()
        self.session.set_attr(me, [MEMBERS[0], "leaderID"], leader)
        self.session.set_props(me, {"Team_teamID": "0_" + leader})

    def changed(self, path, value, oper):
        """His client has been told something about himself. If it is in his entry, the others hear it, too (Crew.set)."""
        me = self.session.avatar_id.decode()
        if tuple(path[:2]) != MEMBERS or len(path) != 4 or path[2] != me:
            return
        self.fields[path[3]] = value
        for one in self.mates():
            one.set_attr(one.avatar_id, path, value, oper)

    def look(self, now):
        """The sign beside his name."""
        dead = bool(self.session.combat.dead)
        for field, value in {"online": not gone(self.session, now), "dead": dead, "canRevive": dead}.items():
            if self.shown[field] != value:
                self.shown[field] = value
                for one in self.team.members:
                    one.set_attr(one.avatar_id, [*MEMBERS, self.session.avatar_id.decode(), field], value)

    def tick(self, now):
        if self.team:
            self.team.tick(now)
        for eid, (who, until) in list(self.invites.items()):
            if now > until:
                self.reject(eid, True)
        for eid, (_, until, _) in list(self.asks.items()):
            if now > until:
                self.refuse_ask(eid, J_NO_ANSWER)
        for eid, until in list(self.wishes.items()):
            if now > until:
                self.drop_wish(eid)
        self.tick_vote(now)
        self.tick_leave(now)
        self.board.tick(now)

    # ---- an invitation ----
    def invite(self, uid):
        """He asks somebody. Any member can; that is ours, as is that the leader is not asked."""
        me, other = self.session, social.sessions.get(str(uid))

        def reply(code):
            me.entity_call("Team.InviteRequestReply", code, {"entityID": other.avatar_id.decode() if other else "", "uid": int(uid)}, eid=me.avatar_id)
        if other is me:
            return
        if not other or not other.avatar_id or me.offline or other.offline or gone(other):
            return reply(OFFLINE)
        mine, theirs = str(me.avatar["roleid"]), str(uid)
        if friends.has_blocked(theirs, mine) or friends.has_blocked(mine, theirs):
            return reply(BLOCKED)
        if code := refuses(other.avatar, SETTINGS[0], mine, (WANTS_NONE, ONLY_FRIENDS)):
            return reply(code)
        if other in self.mates():
            return reply(IN_IT)
        if self.team and len(self.team.members) >= SIZE:
            return reply(FULL)
        his, eid = other.strikes.fireteam, me.avatar_id.decode()
        if eid in his.invites:
            return reply(INVITED)
        his.invites[eid] = me, time.monotonic() + WAITS
        # The property first: the client shows the newest one in it
        other.set_attr(other.avatar_id, ["Team_teamInviteData", eid], {
            "id": eid, "uid": int(me.avatar["roleid"]), "name": name(me), "roleID": me.characters.role, "teamLevel": me.avatar.get("teamLevel", 1),
            "inviteTime": time.time()})
        other.entity_call("Team.BeInvitedToTeam", {"id": eid, "name": name(me)}, eid=other.avatar_id)
        reply(WAITING)

    def answered(self, eid):
        """The invitation is not there any more. Returns who sent it."""
        who, _ = self.invites.pop(eid, (None, 0))
        if who:
            self.session.set_attr(self.session.avatar_id, ["Team_teamInviteData", eid], None)
        return who

    # ---- somebody asks to join ----
    def ask(self, uid, listed=False):
        """He would like to join the fireteam of another player. Its leader decides. listed: it is in the finder, so requests are welcome."""
        me, other = self.session, social.sessions.get(str(uid))

        def reply(code):
            me.entity_call("Team.RequestJoinTeamReply", code, {}, eid=me.avatar_id)
        if other is me:
            return
        if other and other.avatar_id and other.strikes.fireteam.team:
            other = other.strikes.fireteam.team.leader
        if not other or not other.avatar_id or me.offline or other.offline or gone(other):
            return reply(J_OFFLINE)
        mine, theirs = str(me.avatar["roleid"]), str(other.avatar["roleid"])
        if friends.has_blocked(theirs, mine) or friends.has_blocked(mine, theirs):
            return reply(J_BLOCKED)
        if code := not listed and refuses(other.avatar, SETTINGS[1], mine, (J_WANTS_NONE, J_ONLY_FRIENDS)):
            return reply(code)
        if self.team:
            return reply(J_IN_TEAM)
        his, eid = other.strikes.fireteam, me.avatar_id.decode()
        if his.team and len(his.team.members) >= SIZE:
            return reply(J_FULL)
        if eid in his.asks:
            return reply(J_ASKED)
        his.asks[eid] = me, time.monotonic() + JOINING, {
            "id": eid, "uid": int(mine), "aid": mine, "name": name(me), "roleID": me.characters.role, "teamLevel": me.avatar.get("teamLevel", 1),
            "requestTime": time.time(), "read": False}
        his.tell_asks()
        reply(J_WAITING)

    def tell_asks(self):
        """The list has no listener of its own. The client looks at it when an entry of the members changes (_OnTeamMemberDataDictModify)."""
        me = self.session.avatar_id
        self.session.set_attr(me, [MEMBERS[0], "teamJoinList"], [entry for _, _, entry in self.asks.values()])
        self.put(self.session)

    def refuse_ask(self, eid, code=J_REJECTED):
        if eid in self.asks and self.leads:
            who, *_ = self.asks.pop(eid)
            self.tell_asks()
            who.entity_call("Team.JoinTeamApplicationRespToApplicant", code, "0_" + self.session.avatar_id.decode(), eid=who.avatar_id)

    def take(self, eid):
        """The leader lets him in."""
        me, (who, *_) = self.session, self.asks.pop(eid, (None,))
        if not self.leads:
            return
        self.tell_asks()
        code = (L_TOO_LATE if not who else L_OFFLINE if gone(who) or who.offline else L_OTHER if who.strikes.fireteam.team
                else L_FULL if self.team and len(self.team.members) >= SIZE else None)
        if code:
            me.entity_call("Team.ApplyJoinTeamRespToLeader", code, {"name": name(who) if who else ""}, eid=me.avatar_id)
            return
        me.strikes.stop_looking(True)  # those who look now are one more
        self.grow(who)
        who.entity_call("Team.JoinTeamApplicationRespToApplicant", J_ACCEPTED, self.team.id, eid=who.avatar_id)

    def read_asks(self, eids):
        for eid in eids if isinstance(eids, (list, tuple)) else ():
            if eid in self.asks:
                self.asks[eid][2]["read"] = True
        self.session.set_attr(self.session.avatar_id, [MEMBERS[0], "teamJoinList"], [entry for _, _, entry in self.asks.values()])

    # ---- somebody would like to be the leader ----
    def wish(self):
        if self.team and not self.leads:
            leader, eid = self.team.leader, self.session.avatar_id.decode()
            if eid not in leader.strikes.fireteam.wishes:
                leader.strikes.fireteam.wishes[eid] = time.monotonic() + LEADING
                leader.set_attr(leader.avatar_id, [MEMBERS[0], "leaderRequestDict", eid], {
                    "id": eid, "uid": int(self.session.avatar["roleid"]), "name": name(self.session), "roleID": self.session.characters.role,
                    "requestTime": time.time()})

    def drop_wish(self, eid):
        if self.wishes.pop(eid, None) is not None:
            self.session.set_attr(self.session.avatar_id, [MEMBERS[0], "leaderRequestDict", eid], None)
            return True

    def answer_wish(self, eid, yes):
        if self.drop_wish(eid) and (one := self.member(eid)):
            if yes:
                self.team.lead(one)
            else:
                one.entity_call("Team.RejectRequestLeaderReply", {"name": name(self.session)}, eid=one.avatar_id)

    # ---- once more, on the result ----
    def ask_again(self, match):
        """CHALLENGE AGAIN: the leader wants to, and the others who are here are asked first."""
        if self.vote or self.leave or self.bye:
            return
        here = [self.session, *self.together()]
        self.vote = {one: YES if one is self.session else PREPARE for one in here}, time.monotonic() + VOTE
        answers = {one.avatar_id.decode(): state for one, state in self.vote[0].items()}
        for one in here:  # againTime last: at that the client opens the window
            one.set_map(one.avatar_id, "Gameplay_againConfirm", answers)
            one.set_props(one.avatar_id, {"Gameplay_againGameplayID": self.session.strikes.gameplay, "Gameplay_againIsMatch": bool(match)})
            one.set_props(one.avatar_id, {"Gameplay_againTime": time.time()})

    def answer_vote(self, who, state):
        if self.vote and self.vote[0].get(who) == PREPARE:
            self.vote[0][who] = state
            for one in self.vote[0]:
                one.set_attr(one.avatar_id, ["Gameplay_againConfirm", who.avatar_id.decode()], state)

    def end_vote(self):
        (answers, _), self.vote = self.vote or ({}, 0), None
        for one in answers:
            one.set_props(one.avatar_id, {"Gameplay_againTime": 0.0, "Gameplay_againConfirm": {}})

    def tick_vote(self, now):
        """"Once all members agree in the vote": else all stay where they are. Who has gone meanwhile is not waited for."""
        if not self.vote:
            return
        here = [one for one in (self.session, *self.together()) if one in self.vote[0] and not gone(one, now)]
        answers = [self.vote[0][one] for one in here]
        if NO in answers or now > self.vote[1]:
            self.end_vote()
        elif PREPARE not in answers:
            self.end_vote()
            for one in here:
                one.entity_call("Gameplay.AllPlayerConfirm", False, eid=one.avatar_id)
            self.session.strikes.once_more([one for one in here if one is not self.session])

    # ---- all leave the mission, or start it again in the middle of it ----
    def ask_leave(self, who=None):
        """The leader has chosen to leave with all. The others are asked. Alone he goes at once. who: somebody of them wants to start again instead."""
        here = [self.session, *(one for one in self.together() if not gone(one))]
        if self.vote or self.leave or self.bye:
            return
        if not who and (not self.leads or len(here) < 2):
            return self.session.walk_out()
        self.again, who = bool(who), who or self.session
        self.leave = {one: YES if one is who else PREPARE for one in here}, time.monotonic() + VOTE
        answers, me = {one.avatar_id.decode(): state for one, state in self.leave[0].items()}, who.avatar_id.decode()
        for one in here:  # exitTime last: at that the client opens the window
            one.set_map(one.avatar_id, "Gameplay_againConfirm", answers)
            one.set_props(one.avatar_id, {"Gameplay_voteStarter": me, "Gameplay_exitPlayAgain": int(self.again)})
            one.set_props(one.avatar_id, {"Gameplay_exitTime": time.time()})

    def answer_leave(self, who, state):
        if self.leave and self.leave[0].get(who) == PREPARE:
            self.leave[0][who] = state
            for one in self.leave[0]:
                one.set_attr(one.avatar_id, ["Gameplay_againConfirm", who.avatar_id.decode()], state)

    def end_leave(self):
        (answers, _), self.leave = self.leave or ({}, 0), None
        for one in answers:
            one.set_props(one.avatar_id, {"Gameplay_exitTime": 0.0, "Gameplay_againConfirm": {}})
        return answers

    def tick_leave(self, now):
        """All do it together, or nobody does. Who has gone meanwhile is not waited for. But it is the leader who starts it again: not without him."""
        if self.again and (self.leave or self.bye) and gone(self.session, now):
            self.end_leave()
            self.bye = None
        if self.leave:
            here = [self.session, *self.together()]
            answers = [state for one, state in self.leave[0].items() if one in here and not gone(one, now)]
            if NO in answers or now > self.leave[1]:
                self.end_leave()
            elif PREPARE not in answers:
                self.bye = [one for one in self.end_leave() if one in here], now + BYE
                for one in self.bye[0]:
                    one.entity_call("Gameplay.AllPlayerConfirmExit", eid=one.avatar_id)
        elif self.bye and now > self.bye[1]:
            who, self.bye = self.bye[0], None
            here = self.session.crew.members()
            if self.again:
                return self.session.strikes.once_more([one for one in who if one in here and one is not self.session and not gone(one, now)])
            for one in who[::-1]:  # the leader is the last one
                if (one in here or one is self.session) and not gone(one, now):
                    one.walk_out()

    def result(self, code, about):
        """Whoever has invited hears what came of it."""
        self.session.entity_call("Team.InviteRequestResult", code, about.avatar_id.decode(), name(about), eid=self.session.avatar_id)

    def reject(self, eid, late):
        if who := self.answered(eid):
            who.strikes.fireteam.result(NO_ANSWER if late else REJECTED, self.session)

    def accept(self, eid):
        me, who = self.session, self.answered(eid)

        def why():
            if not who:
                return NOT_INVITED
            if gone(who) or who.offline or me.offline:
                return TOO_LATE
            mine, theirs = str(me.avatar["roleid"]), str(who.avatar["roleid"])
            if friends.has_blocked(theirs, mine) or friends.has_blocked(mine, theirs):
                return IS_BLOCKED
            if self.team:
                return HAS_ONE
            team = who.strikes.fireteam.team
            if team and len(team.members) >= SIZE:
                return NO_ROOM
            if (team.leader if team else who).strikes.party:
                return BEGUN
        if code := why():
            me.entity_call("Team.BeInviteReply", code, {}, eid=me.avatar_id)
            return
        who.strikes.fireteam.grow(me)
        who.strikes.fireteam.result(ACCEPTED, me)

    def grow(self, who):
        """One more in the fireteam of this player, who may have been alone."""
        his = who.strikes.fireteam
        who.strikes.stop_looking(True)
        for eid in list(his.asks):  # he is not a leader any more
            his.refuse_ask(eid)
        if not self.team:
            self.team, self.since = Team(self.session), time.time()
            self.put(self.session)
        self.team.add(who)
        for eid in list(his.invites):  # the others are for nothing now
            his.reject(eid, False)
        who.log(f"fireteam: {[name(one) for one in self.team.members]}")
        his.come()

    def come(self):
        """Who has joined comes to the leader: in the open world, or into his mission if that lets somebody in after its beginning."""
        me, leader = self.session, self.team.leader
        host = leader.crew.lead.strikes
        if me.arrived and not me.dungeon and not self.session.strikes.gameplay and not me.race.data and leader.arrived and leader.dungeon and host.open():
            if not me.conditions.locks.why(host.gameplay):
                host.bring(me)
            return
        free = all(one.arrived and not one.dungeon and not one.strikes.gameplay and not one.race.data for one in (me, leader))
        if free and (me.spaceno, copies.number(me)) != (leader.spaceno, copies.number(leader)):
            copies.join(me, leader)

    # ---- the members ----
    def member(self, eid):
        """One of the others, if he may decide about them."""
        return next((one for one in self.mates() if one.avatar_id.decode() == eid), None) if self.leads else None

    def quit(self, reason=HIMSELF):
        if self.team:
            self.team.remove(self.session, reason)


class Handlers(finder.Handlers):
    """The client's calls about the fireteam, for GateSession."""
    def cs_Team__RequestInvitePlayer(self, eid, who, uid, *rest):
        self.strikes.fireteam.invite(uid)

    def cs_Team__AcceptBeInvited(self, eid, who, *rest):
        self.strikes.fireteam.accept(who)

    def cs_Team__RejectBeInvited(self, eid, who, late=False, *rest):
        self.strikes.fireteam.reject(who, late)

    def cs_Team__BanInviteOption(self, eid, value, *rest):
        choose(self, SETTINGS[0], value)

    def cs_Team__BanJoinOption(self, eid, value, *rest):
        choose(self, SETTINGS[1], value)

    def cs_Team__RequestQuitTeamFromRPC(self, eid, *rest):
        self.strikes.fireteam.quit()

    def cs_Team__RequestKickMember(self, eid, who, *rest):
        if one := self.strikes.fireteam.member(who):
            one.strikes.fireteam.quit(KICKED)

    def cs_Team__RequestChangeLeader(self, eid, who, *rest):
        if one := self.strikes.fireteam.member(who):
            one.strikes.fireteam.team.lead(one)

    def cs_Team__RequestJoinTeam(self, eid, uid, *rest):
        self.strikes.fireteam.ask(uid)

    def cs_Team__AcceptJoinTeam(self, eid, who, *rest):
        self.strikes.fireteam.take(who)

    def cs_Team__RejectJoinTeam(self, eid, who, *rest):
        self.strikes.fireteam.refuse_ask(who)

    def cs_Team__ReadJoinRequest(self, eid, who=(), *rest):
        self.strikes.fireteam.read_asks(who)

    def cs_Team__RequestLeader(self, eid, *rest):
        self.strikes.fireteam.wish()

    def cs_Team__AcceptRequestLeader(self, eid, who, *rest):
        self.strikes.fireteam.answer_wish(who, True)

    def cs_Team__RejectRequestLeader(self, eid, who, *rest):
        self.strikes.fireteam.answer_wish(who, False)

    def cs_Gameplay__ExitDungeonConfirm(self, eid, yes, *rest):
        if team := self.strikes.fireteam.team:
            team.leader.strikes.fireteam.answer_leave(self, YES if yes else NO)

    def cs_Gameplay__PlayAgainConfirm(self, eid, yes, *rest):
        if team := self.strikes.fireteam.team:
            team.leader.strikes.fireteam.answer_vote(self, YES if yes else NO)
