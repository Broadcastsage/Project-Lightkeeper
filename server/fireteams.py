"""Fireteams: players who stay together, whatever they do (docs/fireteams.md says what the client expects).

One invites, the other accepts, and from then on both see each other in the fireteam. Who joins comes to the leader. When the leader starts an
activity, all look for it together (Strikes.search, matches.join), and afterwards they are still a fireteam.

A player on his own has none here (Fireteam.team is None); his client sees a fireteam of one (strikes.team). Nothing is saved: when the server ends,
so do the fireteams."""
import time

import copies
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
HIMSELF, LOGGED_OUT, KICKED, ALONE = 0, 1, 4, 19  # QUIT_TEAM_REASON_
OWN = 1  # UConst.ExitDungeonType.EXIT_DUNGEON_OWN: out of the activity and the fireteam. 5: only out of the activity
MEMBERS = "Team_teamData", "teamMemberDict"


def name(session):
    return session.avatar.get("name", "")


def gone(session, now=None):
    """Whether he has lost the connection, or another one plays his character now."""
    return bool(session.over or session not in getattr(session.proto, "sessions", {}).values()
                or (time.monotonic() if now is None else now) - session.last_seen > others.SILENT)


class Team:
    """At least two sessions, in the order in which they came."""
    def __init__(self, leader):
        self.members, self.leader, self.next = [leader], leader, 0.0
        self.numbers = {leader: 1}  # the number beside the name

    @property
    def id(self):
        return "0_" + self.leader.avatar_id.decode()

    def lead(self, session):
        """Somebody else is the leader. Everybody has to have him in the list already."""
        self.leader = session
        for one in self.members:
            one.strikes.fireteam.tell_leader()

    def add(self, session, instead=None):
        """instead: the old session of the same player, who is back."""
        number = self.numbers.pop(instead, None) or next(n for n in range(1, SIZE + 1) if n not in self.numbers.values())
        self.numbers[session] = number
        mine = session.strikes.fireteam
        mine.team, mine.since = self, time.time()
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
        if instead:
            instead.strikes.fireteam.team = None
            for one in self.members:
                if one is not session:
                    one.strikes.fireteam.drop(instead)

    def remove(self, session, reason):
        session.strikes.stop_looking(True)  # and with him, all who look together with him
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
        self.fields = {}  # what has changed in his entry since the login
        self.shown = {"online": True, "dead": False, "canRevive": False}

    # ---- who is in it ----
    def mates(self):
        return [one for one in self.team.members if one is not self.session] if self.team else []

    @property
    def leads(self):
        """Whether he decides what is played. Alone he does."""
        return not self.team or self.team.leader is self.session

    def together(self):
        """Those of the fireteam who are in the same mission as he is now."""
        crew = self.session.crew.members()
        return [one for one in self.mates() if one in crew]

    # ---- what the client sees ----
    def entry(self):
        """What the others see of him."""
        import strikes  # it has this module
        session, me = self.session, self.session.avatar_id.decode()
        mine = strikes.team(me, session.avatar, session.characters.role)[MEMBERS[0]][MEMBERS[1]][me]
        return {**mine, "spaceno": session.spaceno, **self.fields, **self.shown, "roleID": session.characters.role,
                "teamNo": self.team.numbers[session] if self.team else 1, **({"joinTime": self.since} if self.since else {})}

    def put(self, session):
        """An entry in the list: a new one, or all of it again."""
        self.session.set_attr(self.session.avatar_id, [*MEMBERS, session.avatar_id.decode()], session.strikes.fireteam.entry())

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
        me.strikes.stop_looking(True)
        his = who.strikes.fireteam
        if not his.team:
            his.team, his.since = Team(who), time.time()
            his.put(who)
        his.team.add(me)
        for one in list(self.invites):  # the others are for nothing now
            self.reject(one, False)
        his.result(ACCEPTED, me)
        me.log(f"fireteam: {[name(one) for one in his.team.members]}")
        self.come()

    def come(self):
        """Who has joined comes to the leader, if both are in the open world."""
        me, leader = self.session, self.team.leader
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


class Handlers:
    """The client's calls about the fireteam, for GateSession."""
    def cs_Team__RequestInvitePlayer(self, eid, who, uid, *rest):
        self.strikes.fireteam.invite(uid)

    def cs_Team__AcceptBeInvited(self, eid, who, *rest):
        self.strikes.fireteam.accept(who)

    def cs_Team__RejectBeInvited(self, eid, who, late=False, *rest):
        self.strikes.fireteam.reject(who, late)

    def cs_Team__RequestQuitTeamFromRPC(self, eid, *rest):
        self.strikes.fireteam.quit()

    def cs_Team__RequestKickMember(self, eid, who, *rest):
        if one := self.strikes.fireteam.member(who):
            one.strikes.fireteam.quit(KICKED)

    def cs_Team__RequestChangeLeader(self, eid, who, *rest):
        if one := self.strikes.fireteam.member(who):
            one.strikes.fireteam.team.lead(one)
