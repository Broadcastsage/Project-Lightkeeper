"""Fireteams (server/fireteams.py) without the game: python -I tools/test_fireteams.py. Needs your own runtime/tables, see simfight.py."""
import copy
import os
import sys
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import copies  # noqa: E402
import crew  # noqa: E402
import cordon  # noqa: E402
import fireteams  # noqa: E402
import friends  # noqa: E402
import matches  # noqa: E402
import social  # noqa: E402
import strikes  # noqa: E402

HAVEN, JIANGSHI, SPOT = 100101, 100201, (1.0, 2.0, 3.0)
PIT, OTHER, ALONE = 1300201, 1300101, 1050101
SIZE = {PIT: 3, OTHER: 3, ALONE: 1}


class Fireteams(unittest.TestCase):
    def setUp(self):
        self.now, self.gone = 1000.0, {}
        self.proto = types.SimpleNamespace(transport=types.SimpleNamespace(sendto=lambda *args: None), sessions={})
        clock = types.SimpleNamespace(monotonic=lambda: self.now, time=lambda: self.now)
        self.blocked = set()
        for change in (patch.dict(social.sessions, clear=True), patch.object(social, "online", lambda aid: not social.sessions[aid].offline),
                       patch.object(matches, "size", lambda strike: SIZE.get(strike, 3)), patch.object(friends, "has_blocked", lambda a, b: (a, b) in self.blocked),
                       *(patch.object(module, "time", clock) for module in (fireteams, matches, strikes))):
            self.enterContext(change)
        self.a, self.b, self.c, self.d = (self.player(aid) for aid in "1234")

    def player(self, aid, eid=None):
        one = simfight.session()
        one.proto, one.spaceno, one.avatar["roleid"], one.avatar["name"] = self.proto, HAVEN, aid, "P" + aid
        one.avatar_id = (eid or aid).encode() * 16
        one.arrived, one.settled, one.last_seen, one.offline, one.space_id = True, True, self.now, False, "haven"
        me = one.avatar_id.decode()
        one.has, one.told = {"Team_teamInviteData": {}, **strikes.team(me, one.avatar, "h104")}, []

        def set_attr(eid, path, value, oper=None):
            one.crew.set(path, value, oper)
            at = one.has
            for name in path[:-1]:
                at = at.setdefault(name, {})
            if value is None:
                del at[path[-1]]  # KeyError: the client has never had it
            else:
                at[path[-1]] = copy.deepcopy(value)
        one.set_attr = set_attr
        one.set_props = lambda eid, props: one.has.update(copy.deepcopy(props))
        one.entity_call = lambda name, *args, eid=None: one.told.append((name, *args))
        one.strikes.enter = lambda strike, others=None: self.gone.__setitem__(aid, (strike, [other.avatar["roleid"] for other in others or ()]))
        self.proto.sessions[eid or aid] = social.sessions[aid] = one
        return one

    def heard(self, one, name):
        return [args for what, *args in one.told if what == name]

    def invite(self, who, whom):
        who.cs_Team__RequestInvitePlayer(who.avatar_id, whom.avatar_id.decode(), int(whom.avatar["roleid"]), 0)

    def join(self, who, whom):
        self.invite(who, whom)
        whom.cs_Team__AcceptBeInvited(whom.avatar_id, who.avatar_id.decode())

    def check(self, *members, leader=None):
        """What the clients of all of them show."""
        ids = {one.avatar_id.decode() for one in members}
        for one in members:
            data = one.has["Team_teamData"]
            self.assertEqual({*data["teamMemberDict"]}, ids, one.avatar["name"])
            self.assertEqual(data["leaderID"], (leader or members[0]).avatar_id.decode())
            self.assertEqual(one.has["Team_teamID"], "0_" + data["leaderID"])
            numbers = [entry["teamNo"] for entry in data["teamMemberDict"].values()]
            self.assertEqual(len({*numbers}), len(members))
            self.assertTrue(all(entry["aid"] == str(entry["uid"]) for entry in data["teamMemberDict"].values()))  # without it the client does not count him
            self.assertEqual({eid: entry["id"] for eid, entry in data["teamMemberDict"].items()}, {eid: eid for eid in ids})
            self.assertEqual(data["teamMemberDict"], members[0].has["Team_teamData"]["teamMemberDict"])  # all see the same
        if len(members) == 1:
            self.assertIsNone(members[0].strikes.fireteam.team)

    def run_for(self, seconds, ready=(), gone=()):
        end = self.now + seconds
        while self.now < end:
            for one in list(self.proto.sessions.values()):
                if one not in gone:
                    one.last_seen = self.now
                one.strikes.tick(self.now)
            for one in ready:
                if one.strikes.party and one.strikes.party.strike and not one.strikes.ready:
                    one.cs_Match__ConfirmOperate(one.avatar_id, True)
            self.now += 0.1

    # ---- invitations ----
    def test_invite_and_accept(self):
        self.invite(self.a, self.b)
        me = self.a.avatar_id.decode()
        self.assertEqual(self.b.has["Team_teamInviteData"][me]["name"], "P1")
        self.assertEqual(self.heard(self.b, "Team.BeInvitedToTeam")[0][0]["id"], me)
        self.assertEqual(self.heard(self.a, "Team.InviteRequestReply"), [[fireteams.WAITING, {"entityID": self.b.avatar_id.decode(), "uid": 2}]])
        self.check(self.a)
        self.b.cs_Team__AcceptBeInvited(self.b.avatar_id, me)
        self.check(self.a, self.b)
        self.assertEqual(self.b.has["Team_teamInviteData"], {})
        self.assertEqual(self.heard(self.a, "Team.InviteRequestResult"), [[fireteams.ACCEPTED, self.b.avatar_id.decode(), "P2"]])

    def test_a_member_invites_too(self):
        self.join(self.a, self.b)
        self.join(self.b, self.c)
        self.check(self.a, self.b, self.c)

    def test_no(self):
        for late, code in ((False, fireteams.REJECTED), (True, fireteams.NO_ANSWER)):
            self.invite(self.a, self.b)
            self.b.cs_Team__RejectBeInvited(self.b.avatar_id, self.a.avatar_id.decode(), late)
            self.assertEqual(self.heard(self.a, "Team.InviteRequestResult")[-1][0], code)
            self.assertEqual(self.b.has["Team_teamInviteData"], {})
        self.check(self.a)

    def test_who_may_ask_him(self):
        """The settings: anyone, friends, nobody. They are saved, and the client gets them back at the login."""
        import gate
        known, saved = {"2": {}}, []
        self.enterContext(patch.object(friends, "of", lambda aid: known.get(aid, {})))
        self.enterContext(patch.object(gate, "DB", types.SimpleNamespace(save=lambda: saved.append(1))))
        for call, name, ask, reply, none, only, fine in (
                (self.b.cs_Team__BanInviteOption, "Team_banInvite", lambda: self.invite(self.a, self.b), "Team.InviteRequestReply",
                 fireteams.WANTS_NONE, fireteams.ONLY_FRIENDS, fireteams.WAITING),
                (self.b.cs_Team__BanJoinOption, "Team_banJoin", lambda: self.a.cs_Team__RequestJoinTeam(self.a.avatar_id, 2), "Team.RequestJoinTeamReply",
                 fireteams.J_WANTS_NONE, fireteams.J_ONLY_FRIENDS, fireteams.J_WAITING)):
            known["2"] = {}
            self.assertEqual(strikes.team("x", self.b.avatar, "h104")[name], fireteams.ANYONE)
            for value, code in ((fireteams.NOBODY, none), (fireteams.FRIENDS, only)):
                call(self.b.avatar_id, value)
                ask()
                self.assertEqual(self.heard(self.a, reply)[-1][0], code)
                self.assertEqual(strikes.team("x", self.b.avatar, "h104")[name], value)
            known["2"] = {"1": {}}
            ask()
            self.assertEqual(self.heard(self.a, reply)[-1][0], fine)
            for wrong in (7, "2", None, True):
                call(self.b.avatar_id, wrong)
            self.assertEqual(self.b.avatar[name], fireteams.FRIENDS)
        self.assertEqual(len(saved), 4)

    def test_nobody_answers(self):
        self.invite(self.a, self.b)
        self.run_for(fireteams.WAITS + 1)
        self.assertEqual(self.heard(self.a, "Team.InviteRequestResult")[-1][0], fireteams.NO_ANSWER)
        self.b.cs_Team__AcceptBeInvited(self.b.avatar_id, self.a.avatar_id.decode())
        self.assertEqual(self.heard(self.b, "Team.BeInviteReply"), [[fireteams.NOT_INVITED, {}]])
        self.check(self.b)

    def test_who_cannot_be_invited(self):
        def says(code):
            self.invite(self.a, self.b)
            self.assertEqual(self.heard(self.a, "Team.InviteRequestReply")[-1][0], code)
        self.b.offline = True
        says(fireteams.OFFLINE)
        self.b.offline, self.b.last_seen = False, self.now - 60
        says(fireteams.OFFLINE)
        self.b.last_seen = self.now
        for pair in (("1", "2"), ("2", "1")):
            self.blocked = {pair}
            says(fireteams.BLOCKED)
        self.blocked = set()
        says(fireteams.WAITING)
        says(fireteams.INVITED)
        self.b.cs_Team__AcceptBeInvited(self.b.avatar_id, self.a.avatar_id.decode())
        says(fireteams.IN_IT)
        self.a.cs_Team__RequestInvitePlayer(self.a.avatar_id, "nobody", 77, 0)
        self.assertEqual(self.heard(self.a, "Team.InviteRequestReply")[-1], [fireteams.OFFLINE, {"entityID": "", "uid": 77}])
        self.invite(self.a, self.a)  # nothing
        self.assertEqual(self.a.has["Team_teamInviteData"], {})

    def test_full(self):
        rest = [self.player(aid) for aid in "567"]
        self.invite(self.a, rest[2])
        for one in (self.b, self.c, self.d, *rest[:2]):
            self.join(self.a, one)
        self.check(self.a, self.b, self.c, self.d, *rest[:2])
        rest[2].cs_Team__AcceptBeInvited(rest[2].avatar_id, self.a.avatar_id.decode())
        self.assertEqual(self.heard(rest[2], "Team.BeInviteReply"), [[fireteams.NO_ROOM, {}]])
        self.invite(self.a, rest[2])
        self.assertEqual(self.heard(self.a, "Team.InviteRequestReply")[-1][0], fireteams.FULL)

    def test_accepting_what_does_not_work(self):
        self.join(self.a, self.b)
        self.invite(self.c, self.b)
        self.b.cs_Team__AcceptBeInvited(self.b.avatar_id, self.c.avatar_id.decode())
        self.assertEqual(self.heard(self.b, "Team.BeInviteReply")[-1][0], fireteams.HAS_ONE)
        self.invite(self.a, self.d)
        self.a.cs_Gameplay__SetGamePlay(self.a.avatar_id, PIT)
        self.run_for(0.5)
        self.d.cs_Team__AcceptBeInvited(self.d.avatar_id, self.a.avatar_id.decode())
        self.assertEqual(self.heard(self.d, "Team.BeInviteReply")[-1][0], fireteams.BEGUN)
        self.check(self.a, self.b)

    def test_two_invite_each_other(self):
        self.invite(self.a, self.b)
        self.invite(self.b, self.a)
        self.b.cs_Team__AcceptBeInvited(self.b.avatar_id, self.a.avatar_id.decode())
        self.a.cs_Team__AcceptBeInvited(self.a.avatar_id, self.b.avatar_id.decode())
        self.check(self.a, self.b)

    # ---- leaving ----
    def test_leaving(self):
        self.join(self.a, self.b)
        self.join(self.a, self.c)
        self.b.cs_Team__RequestQuitTeamFromRPC(self.b.avatar_id)
        self.check(self.a, self.c)
        self.check(self.b)
        self.assertEqual(self.heard(self.a, "Team.OnMemberExitTeam"), [["P2", fireteams.HIMSELF]])
        self.assertEqual(self.heard(self.b, "Team.RpcNotifyExitTeam"), [[fireteams.HIMSELF]])
        self.join(self.c, self.b)  # and back, with the number that is free
        self.check(self.a, self.c, self.b)
        self.a.cs_Team__RequestQuitTeamFromRPC(self.a.avatar_id)
        self.check(self.c, self.b)
        self.b.cs_Team__RequestQuitTeamFromRPC(self.b.avatar_id)
        for one in (self.a, self.b, self.c):
            self.check(one)
            self.assertEqual(one.has["Team_teamData"]["teamMemberDict"][one.avatar_id.decode()]["teamNo"], 1)
        self.b.cs_Team__RequestQuitTeamFromRPC(self.b.avatar_id)  # nothing to leave

    def test_only_the_leader_decides(self):
        self.join(self.a, self.b)
        self.join(self.a, self.c)
        self.b.cs_Team__RequestKickMember(self.b.avatar_id, self.c.avatar_id.decode())
        self.b.cs_Team__RequestChangeLeader(self.b.avatar_id, self.b.avatar_id.decode())
        self.a.cs_Team__RequestKickMember(self.a.avatar_id, self.d.avatar_id.decode())  # not one of his
        self.check(self.a, self.b, self.c)
        self.a.cs_Team__RequestChangeLeader(self.a.avatar_id, self.b.avatar_id.decode())
        self.check(self.a, self.b, self.c, leader=self.b)
        self.b.cs_Team__RequestKickMember(self.b.avatar_id, self.a.avatar_id.decode())
        self.check(self.b, self.c)
        self.check(self.a)
        self.assertEqual(self.heard(self.a, "Team.RpcNotifyExitTeam"), [[fireteams.KICKED]])

    # ---- the connection ----
    def test_lost(self):
        self.join(self.a, self.b)
        self.join(self.a, self.c)
        self.run_for(20, gone=[self.b])
        entry = self.a.has["Team_teamData"]["teamMemberDict"][self.b.avatar_id.decode()]
        self.assertFalse(entry["online"])
        self.run_for(2)
        self.check(self.a, self.b, self.c)
        self.assertTrue(self.a.has["Team_teamData"]["teamMemberDict"][self.b.avatar_id.decode()]["online"])
        self.run_for(fireteams.KEPT + 2, gone=[self.b])
        self.check(self.a, self.c)
        self.assertEqual(self.heard(self.a, "Team.OnMemberExitTeam"), [["P2", fireteams.LOGGED_OUT]])

    def test_back_with_another_connection(self):
        """The same player has a new session and a new entity id. He keeps his place, his number, and the lead."""
        self.join(self.a, self.b)
        self.join(self.a, self.c)
        old, old.over = self.a, True
        new = self.player("1", eid="9")
        new.arrived = False
        self.run_for(3)
        self.assertNotIn(new, self.b.strikes.fireteam.mates())  # he is still loading
        new.arrived = True
        self.run_for(2)
        self.check(new, self.b, self.c)
        self.assertEqual(new.has["Team_teamData"]["teamMemberDict"]["9" * 16]["teamNo"], 1)
        self.assertIsNone(old.strikes.fireteam.team)
        self.assertEqual(self.heard(self.b, "Team.OnMemberExitTeam"), [])

    def test_back_after_a_long_loading(self):
        """The new connection is there in time, but it loads longer than the place would be kept."""
        self.join(self.a, self.b)
        self.run_for(fireteams.KEPT - 5, gone=[self.a])
        new = self.player("1", eid="9")
        new.arrived, self.a.over = False, True
        self.run_for(60, gone=[self.a])
        self.check(self.a, self.b)
        new.arrived = True
        self.run_for(2, gone=[self.a])
        self.check(new, self.b)

    def test_everybody_is_gone(self):
        self.join(self.a, self.b)
        self.run_for(fireteams.KEPT + 3, gone=[self.a, self.b])
        self.assertIsNone(self.a.strikes.fireteam.team)
        self.assertIsNone(self.b.strikes.fireteam.team)

    def test_what_he_does_is_seen(self):
        self.join(self.a, self.b)
        me = self.a.avatar_id.decode()
        self.a.strikes.state(PIT, strikes.PLAYING)
        self.assertEqual(self.b.has["Team_teamData"]["teamMemberDict"][me]["activityState"], strikes.PLAYING)
        self.join(self.a, self.c)  # who comes later sees it, too
        self.assertEqual(self.c.has["Team_teamData"]["teamMemberDict"][me]["gameplayID"], PIT)
        self.a.combat.dead = True
        self.run_for(1.5)
        self.assertTrue(self.b.has["Team_teamData"]["teamMemberDict"][me]["canRevive"])

    # ---- places ----
    def test_he_comes_to_the_leader(self):
        went = []
        with patch.object(copies, "join", lambda who, to: went.append((who, to))):
            self.join(self.a, self.b)
            self.assertEqual(went, [])  # in the same place already
            self.a.spaceno = JIANGSHI
            self.a.strikes.arrive()
            self.join(self.b, self.c)
            self.assertEqual(went, [(self.c, self.a)])
            self.d.dungeon = 300301  # he is in a mission: he is not taken out of it
            self.join(self.a, self.d)
            self.assertEqual(len(went), 1)
        self.check(self.a, self.b, self.c, self.d)

    def test_the_copy_of_his_fireteam(self):
        for one, number in ((self.a, 1), (self.c, 1), (self.b, 2), (self.d, None)):
            one.copy = number or 1
        self.d.spaceno = JIANGSHI
        self.assertEqual(copies.choose(self.d, HAVEN), 1)
        with patch.object(copies, "join"):
            self.join(self.b, self.d)
        self.assertEqual(copies.choose(self.d, HAVEN), 2)

    # ---- together into an activity ----
    def look(self, one, gameplay=PIT, *match):
        with patch.object(strikes.Strikes, "known", lambda *args: True):
            one.cs_Gameplay__SetGamePlay(one.avatar_id, gameplay, *match)

    def test_start_and_matching(self):
        """START: with those he has. MATCHING: with others, too."""
        self.join(self.a, self.b)
        self.look(self.c, PIT, True)
        self.run_for(0.5)
        self.look(self.a, PIT, False)
        self.run_for(1)
        self.look(self.d, PIT, True)
        self.run_for(1)
        self.assertEqual({one.session for one in self.a.strikes.party.members}, {self.a, self.b})
        self.assertIs(self.c.strikes.party, self.d.strikes.party)
        self.run_for(8, ready=[self.a, self.b])
        self.assertEqual(self.gone, {"1": (PIT, ["2"])})

    def test_matching_takes_him(self):
        self.join(self.a, self.b)
        self.look(self.c, PIT, True)
        self.run_for(0.5)
        self.look(self.a, PIT, True)
        self.run_for(0.5)
        self.assertEqual(len(self.c.strikes.party.members), 3)

    def test_the_leader_starts(self):
        for one in (self.c, self.d):
            one.offline = True
        self.join(self.a, self.b)
        self.look(self.b)  # he is not the leader
        self.run_for(1)
        self.assertIsNone(self.a.strikes.party)
        self.look(self.a)
        self.run_for(1)
        self.assertIs(self.a.strikes.party, self.b.strikes.party)
        self.assertEqual(self.b.has["Match_matchCount"], 2)
        self.run_for(9, ready=[self.a, self.b])  # nobody else is online: it does not wait for the time of the bots
        self.assertEqual(self.gone, {"1": (PIT, ["2"])})
        self.assertEqual(self.b.has["Gameplay_activityState"], strikes.PLAYING)
        self.check(self.a, self.b)

    def test_with_a_stranger(self):
        self.join(self.a, self.b)
        self.look(self.c)
        self.run_for(1)
        self.look(self.a)
        self.run_for(12, ready=[self.a, self.b, self.c])
        self.assertEqual(self.gone, {"3": (PIT, ["1", "2"])})

    def test_no_place_for_both(self):
        """A party with one place left does not take half of a fireteam."""
        self.join(self.a, self.b)
        for one in (self.c, self.d):
            self.look(one)
            self.run_for(0.5)
        self.look(self.a)
        self.run_for(1)
        self.assertEqual(len(self.c.strikes.party.members), 2)
        self.assertIsNot(self.a.strikes.party, self.c.strikes.party)

    def test_one_stops_the_search(self):
        for who in (0, 1):
            with self.subTest(who):
                if not who:
                    self.join(self.a, self.b)
                self.look(self.a)
                self.run_for(1)
                (self.a, self.b)[who].cs_Match__CancelMatch(None)
                self.run_for(1)
                for one in (self.a, self.b):
                    self.assertIsNone(one.strikes.party)
                    self.assertEqual(one.has["Gameplay_activityState"], strikes.IDLE)
        self.assertEqual(self.gone, {})

    def ready_window(self, *who):
        self.run_for(20)
        for one in who:
            self.assertEqual(one.has["Gameplay_activityState"], strikes.CONFIRMING)

    def test_a_teammate_says_no(self):
        for who in (0, 1):
            with self.subTest(who):
                if not who:
                    self.join(self.a, self.b)
                self.look(self.a)
                self.ready_window(self.a, self.b)
                (self.a, self.b)[who].cs_Match__ConfirmOperate(None, False)
                self.run_for(8)
                for one in (self.a, self.b):
                    self.assertIsNone(one.strikes.party)
                    self.assertEqual(one.has["Gameplay_activityState"], strikes.IDLE)
        self.assertEqual(self.gone, {})

    def test_a_stranger_says_no(self):
        """The fireteam looks again, together."""
        self.join(self.a, self.b)
        self.look(self.a)
        self.run_for(1)
        self.look(self.c)
        self.run_for(3)
        self.assertEqual(self.c.has["Gameplay_activityState"], strikes.CONFIRMING)
        self.c.cs_Match__ConfirmOperate(None, False)
        self.run_for(5)
        self.assertIs(self.a.strikes.party, self.b.strikes.party)
        self.assertEqual({one.session for one in self.a.strikes.party.members}, {self.a, self.b})
        self.run_for(25, ready=[self.a, self.b])
        self.assertEqual(self.gone, {"1": (PIT, ["2"])})

    def test_leaving_while_they_look(self):
        self.join(self.a, self.b)
        self.look(self.a)
        self.run_for(1)
        self.b.cs_Team__RequestQuitTeamFromRPC(None)
        self.assertIsNone(self.a.strikes.party)
        self.assertEqual(self.b.has["Gameplay_activityState"], strikes.IDLE)
        self.check(self.a)

    def test_who_cannot_come(self):
        self.join(self.a, self.b)
        self.b.dungeon = 300301
        self.look(self.a)
        self.run_for(1)
        self.assertIsNone(self.a.strikes.party)
        gameplay, code, more = self.heard(self.a, "Gameplay.ServerStartGameplayFail")[-1]
        self.assertEqual((gameplay, code, more["avatarName"]), (PIT, 16, {self.b.avatar_id.decode(): "P2"}))
        self.b.dungeon = None
        self.b.conditions.locks.why = lambda gameplay, asked=False: 1
        self.look(self.a)
        self.assertIsNone(self.a.strikes.plan)
        self.assertEqual(len(self.heard(self.a, "Gameplay.ServerStartGameplayFail")), 2)
        self.assertEqual(self.b.has.get("Gameplay_activityState", strikes.IDLE), strikes.IDLE)

    def test_who_is_gone_stays_behind(self):
        self.join(self.a, self.b)
        self.run_for(20, gone=[self.b])
        for one in (self.c, self.d):
            one.offline = True
        self.look(self.a)
        self.run_for(10, ready=[self.a], gone=[self.b])
        self.assertEqual(self.gone, {"1": (PIT, [])})

    def test_for_one_player(self):
        self.join(self.a, self.b)
        with patch.object(self.a.conditions.locks, "why", lambda *args: None):
            self.look(self.a, ALONE)
        self.run_for(10, ready=[self.a])
        self.assertEqual(self.gone, {"1": (ALONE, [])})
        self.assertIsNone(self.b.strikes.party)

    def test_cordon(self):
        """The others go to the stage of the leader."""
        play = next(int(g) for g, rule in strikes.combat.table("ActivityRuleData").items() if rule.get("gameplayType") == cordon.TYPE)
        self.join(self.a, self.b)
        tower = next(iter(self.a.cordon.state()["towers"]))
        self.a.cordon.wish = (int(tower), 1)
        self.look(self.a, play)
        self.run_for(1)
        self.assertEqual(self.b.cordon.wish, (int(tower), 1))
        self.assertIs(self.a.strikes.party, self.b.strikes.party)

    # ---- in the mission ----
    def mission(self, *members):
        host = members[0]
        host.crew.guests = [*members[1:]]
        for one in members:
            one.dungeon = 300301
            one.crew.host = None if one is host else host
            one.strikes.gameplay = PIT

    def running(self, **more):
        """The leader is alone in a strike that has begun."""
        self.mission(self.a)
        self.a.position, self.a.strikes.data = (1.0, 2.0, 3.0), b"data"
        for name, value in more.items():
            setattr(self.a.strikes, name, value)
        came = []
        with patch.object(strikes.Strikes, "bring", lambda lead, guest: came.append((lead.session, guest))):
            self.join(self.a, self.b)
            self.check(self.a, self.b)
        return came

    def test_into_a_running_mission(self):
        self.assertEqual(self.running(), [(self.a, self.b)])

    def test_not_into_one_that_is_over(self):
        self.assertEqual(self.running(done=True), [])

    def test_not_into_one_for_which_he_is_not_ready(self):
        self.b.conditions.locks.why = lambda gameplay, asked=False: 1
        self.assertEqual(self.running(), [])

    def test_not_into_one_that_lets_nobody_in(self):
        with patch.object(strikes, "rules", lambda gameplay: {"joinAfterStart": False}):
            self.assertEqual(self.running(), [])

    def test_not_into_a_full_one(self):
        with patch.dict(SIZE, {PIT: 1}):
            self.assertEqual(self.running(), [])

    def test_the_door_out(self):
        """1: out of the activity and the fireteam. 5: out of the activity."""
        self.join(self.a, self.b)
        self.mission(self.a, self.b)
        with patch.object(strikes.Strikes, "exit"):
            self.b.cs_Dungeon__OnPlayerExitDungeon(None, 5)
            self.check(self.a, self.b)
            self.b.cs_Dungeon__OnPlayerExitDungeon(None, fireteams.OWN)
        self.check(self.a)
        self.check(self.b)
        self.assertEqual(self.heard(self.a, "Team.OnMemberExitTeam"), [["P2", fireteams.ALONE]])

    def test_the_door_out_of_a_mission_of_his_own(self):
        self.join(self.a, self.b)
        self.b.dungeon = 300301
        with patch.object(strikes.Strikes, "exit"):
            self.b.cs_Dungeon__OnPlayerExitDungeon(None, fireteams.OWN)
        self.check(self.a, self.b)

    def test_once_more(self):
        self.join(self.a, self.b)
        self.mission(self.b, self.a, self.c)  # the leader is not the host, and there is a stranger
        self.a.cs_Gameplay__TryPlayAgain(None, False)
        ids = [one.avatar_id.decode() for one in (self.a, self.b)]
        self.assertEqual(self.b.has["Gameplay_againConfirm"], {ids[0]: fireteams.YES, ids[1]: fireteams.PREPARE})
        self.assertNotIn("Gameplay_againTime", self.c.has)
        self.run_for(3)
        self.assertEqual(self.gone, {})
        self.b.cs_Gameplay__PlayAgainConfirm(None, True)
        self.assertEqual(self.a.has["Gameplay_againConfirm"][ids[1]], fireteams.YES)
        self.run_for(2)
        self.assertEqual(self.gone, {"1": (PIT, ["2"])})
        self.assertEqual(self.a.has["Gameplay_againConfirm"], {})

    def test_on_the_result_only_the_leader_can_ask(self):
        self.join(self.a, self.b)
        self.mission(self.b, self.a)
        self.b.cs_Gameplay__TryPlayAgain(None)
        self.run_for(2)
        self.assertEqual((self.gone, self.a.strikes.fireteam.vote), ({}, None))
        self.assertNotIn("Gameplay_againTime", self.a.has)

    def test_a_member_wants_to_and_the_leader_is_not_here(self):
        for one in (self.b, self.c):
            self.join(self.a, one)
        self.mission(self.b, self.c)
        self.b.cs_Gameplay__TryPlayAgain(None)
        self.b.cs_Gameplay__TryExitDungeon(None, True)
        self.run_for(2)
        self.assertEqual((self.gone, self.a.strikes.fireteam.vote, self.a.strikes.fireteam.leave), ({}, None, None))

    def test_not_all_want_to_once_more(self):
        for says in (lambda: self.b.cs_Gameplay__PlayAgainConfirm(None, False), lambda: self.run_for(fireteams.VOTE + 1)):
            self.gone.clear()
            if not self.a.strikes.fireteam.team:
                self.join(self.a, self.b)
            self.mission(self.a, self.b, self.c)
            self.a.cs_Gameplay__TryPlayAgain(None)
            self.a.cs_Gameplay__TryPlayAgain(None)  # twice: the same question
            says()
            self.run_for(2)
            self.assertEqual((self.gone, self.a.strikes.fireteam.vote, self.b.has["Gameplay_againTime"]), ({}, None, 0.0))

    def test_two_and_one_leaves_the_fireteam(self):
        """The real way into the mission: he is a stranger now, and those come along with the host."""
        self.join(self.a, self.b)
        self.mission(self.a, self.b)
        home = []
        enter = patch.object(self.a, "enter_dungeon", lambda dungeon, *args, **more: self.a.enter_space(dungeon, [1.0, 2.0, 3.0], 0.0, {"dungeon": dungeon}))
        del self.a.strikes.enter  # the real one
        with enter, patch.object(crew.Crew, "home", lambda guest: home.append(guest.session)):
            self.a.cs_Gameplay__TryPlayAgain(None)
            self.b.cs_Team__RequestQuitTeamFromRPC(None)
            self.run_for(2)
        self.assertEqual((home, self.a.crew.guests, self.a.dungeon), ([], [self.b], strikes.course(PIT)))

    def test_he_leaves_while_they_are_asked(self):
        for who in (self.b, self.a):
            self.join(self.a, self.b)
            self.mission(self.a, self.b)
            self.a.cs_Gameplay__TryPlayAgain(None)
            who.cs_Team__RequestQuitTeamFromRPC(None)
            self.run_for(2)
            self.assertIsNone(self.a.strikes.fireteam.vote)
            self.gone.clear()

    # ---- all leave ----
    def leaving(self):
        """The leader leaves with all. Returns who has left."""
        left = []
        for one in (self.a, self.b, self.c):
            one.walk_out = lambda one=one: left.append(one)
        self.a.cs_Gameplay__TryExitDungeon(None, None)
        return left

    def test_who_is_the_leader_for_the_way_out(self):
        self.join(self.a, self.b)
        tags = lambda one: {entry["quitTeamTag"] for entry in one.has["Team_teamData"]["teamMemberDict"].values()}
        self.assertEqual((tags(self.a), tags(self.b)), ({self.a.avatar_id.decode()},) * 2)
        self.a.cs_Team__RequestChangeLeader(None, self.b.avatar_id.decode())
        self.assertEqual((tags(self.a), tags(self.b)), ({self.b.avatar_id.decode()},) * 2)
        self.a.cs_Team__RequestQuitTeamFromRPC(None)
        self.assertEqual((tags(self.a), tags(self.b)), ({""},) * 2)

    def test_all_leave(self):
        self.join(self.a, self.b)
        self.mission(self.b, self.a, self.c)  # the leader is not the host, and there is a stranger
        left = self.leaving()
        self.assertEqual((self.b.has["Gameplay_voteStarter"], self.b.has["Gameplay_exitTime"] > 0), (self.a.avatar_id.decode(), True))
        self.assertNotIn("Gameplay_exitTime", self.c.has)
        self.run_for(3)
        self.assertEqual(left, [])
        self.b.cs_Gameplay__ExitDungeonConfirm(None, True)
        self.run_for(1)
        self.assertEqual([len(self.heard(one, "Gameplay.AllPlayerConfirmExit")) for one in (self.a, self.b, self.c)], [1, 1, 0])
        self.assertEqual((left, self.b.has["Gameplay_exitTime"]), ([], 0.0))
        self.run_for(fireteams.BYE + 1)
        self.assertEqual(left, [self.b, self.a])
        self.check(self.a, self.b)

    def test_not_all_leave(self):
        for says in (lambda: self.b.cs_Gameplay__ExitDungeonConfirm(None, False), lambda: self.run_for(fireteams.VOTE + 1)):
            if not self.a.strikes.fireteam.team:
                self.join(self.a, self.b)
            self.mission(self.a, self.b)
            left = self.leaving()
            self.a.cs_Gameplay__TryPlayAgain(None)  # one question at a time
            says()
            self.run_for(fireteams.BYE + 2)
            self.assertEqual((left, self.a.strikes.fireteam.vote, self.a.has["Gameplay_exitTime"]), ([], None, 0.0))

    def test_he_goes_while_they_are_asked(self):
        self.join(self.a, self.b)
        self.join(self.a, self.c)
        self.mission(self.a, self.b, self.c)
        left = self.leaving()
        self.b.cs_Team__RequestQuitTeamFromRPC(None)
        self.c.cs_Gameplay__ExitDungeonConfirm(None, True)
        self.run_for(fireteams.BYE + 2)
        self.assertEqual((left, self.b.has["Gameplay_exitTime"]), ([self.c, self.a], 0.0))

    def test_the_leader_goes_while_they_are_asked(self):
        self.join(self.a, self.b)
        self.mission(self.a, self.b)
        left = self.leaving()
        self.a.cs_Team__RequestQuitTeamFromRPC(None)
        self.run_for(fireteams.VOTE + 5)
        self.assertEqual((left, self.b.has["Gameplay_exitTime"]), ([], 0.0))

    def test_again_in_the_middle_of_it(self):
        """It is asked in the same window. A member wants to, and it is the leader who starts it."""
        self.join(self.a, self.b)
        self.mission(self.b, self.a, self.c)
        self.b.cs_Gameplay__TryExitDungeon(None, True)
        self.assertNotIn("Gameplay_againTime", self.a.has)
        self.assertEqual((self.a.has["Gameplay_voteStarter"], self.a.has["Gameplay_exitPlayAgain"], self.a.has["Gameplay_againConfirm"][self.a.avatar_id.decode()]),
                         (self.b.avatar_id.decode(), 1, fireteams.PREPARE))
        self.a.cs_Gameplay__ExitDungeonConfirm(None, True)
        self.run_for(1)
        self.assertEqual((self.gone, len(self.heard(self.b, "Gameplay.AllPlayerConfirmExit"))), ({}, 1))
        self.run_for(fireteams.BYE + 1)
        self.assertEqual(self.gone, {"1": (PIT, ["2"])})

    def test_not_again_without_the_leader(self):
        """He loses the connection while they are asked, or in the countdown after it."""
        for answered in (False, True):
            if not self.a.strikes.fireteam.team:
                self.join(self.a, self.b)
            self.mission(self.a, self.b)
            self.a.last_seen = self.now
            self.b.cs_Gameplay__TryExitDungeon(None, True)
            if answered:
                self.a.cs_Gameplay__ExitDungeonConfirm(None, True)
                self.run_for(0.5)
                self.assertTrue(self.a.strikes.fireteam.bye)
            self.a.last_seen = self.now - 60
            self.run_for(fireteams.VOTE + fireteams.BYE, gone=[self.a])
            mine = self.a.strikes.fireteam
            self.assertEqual((self.gone, mine.leave, mine.bye), ({}, None, None))
            self.a.last_seen = self.now

    def test_not_again_and_then_all_leave(self):
        self.join(self.a, self.b)
        self.mission(self.a, self.b)
        self.a.cs_Gameplay__TryExitDungeon(None, True)
        self.b.cs_Gameplay__ExitDungeonConfirm(None, False)
        self.run_for(fireteams.BYE + 2)
        self.assertEqual(self.gone, {})
        left = self.leaving()
        self.assertEqual(self.b.has["Gameplay_exitPlayAgain"], 0)
        self.b.cs_Gameplay__ExitDungeonConfirm(None, True)
        self.run_for(fireteams.BYE + 2)
        self.assertEqual((self.gone, left), ({}, [self.b, self.a]))

    def test_nobody_to_ask(self):
        self.mission(self.a, self.c)
        self.assertEqual(self.leaving(), [self.a])
        self.join(self.a, self.b)  # not in the mission
        self.assertEqual(self.leaving(), [self.a])

    # ---- the chat ----
    def test_the_channel(self):
        """All have the same one, also with another leader, and none when it is over (chat.py)."""
        self.join(self.a, self.b)
        self.join(self.a, self.c)
        room = self.a.has["Chat_teamChannelId"]
        self.assertEqual((room[0], [one.has["Chat_teamChannelId"] for one in (self.b, self.c)]), ("T", [room] * 2))
        self.a.cs_Team__RequestChangeLeader(None, self.b.avatar_id.decode())
        self.assertEqual({one.has["Chat_teamChannelId"] for one in (self.a, self.b, self.c)}, {room})
        self.a.cs_Team__RequestQuitTeamFromRPC(None)
        self.assertEqual([one.has["Chat_teamChannelId"] for one in (self.a, self.b, self.c)], ["", room, room])
        self.c.cs_Team__RequestQuitTeamFromRPC(None)
        self.assertEqual([one.has["Chat_teamChannelId"] for one in (self.b, self.c)], ["", ""])
        self.join(self.a, self.b)
        self.assertNotIn(self.a.has["Chat_teamChannelId"], ("", room))

    def test_the_channel_with_another_connection(self):
        """He is in the same one, and still sees what was said since he came."""
        self.join(self.a, self.b)
        since, room = self.b.strikes.fireteam.since, self.b.has["Chat_teamChannelId"]
        new = self.player("2", eid="9")
        self.b.over = True
        self.run_for(2)
        self.assertEqual((new.strikes.fireteam.since, new.has["Chat_teamChannelId"]), (since, room))

    # ---- asking ----
    def test_asking_to_join(self):
        self.join(self.a, self.b)
        self.c.cs_Team__RequestJoinTeam(None, 2)  # the leader is asked, whoever of them is meant
        entry, = self.a.has["Team_teamData"]["teamJoinList"]
        self.assertEqual((entry["name"], entry["read"]), ("P3", False))
        self.assertEqual(self.b.has["Team_teamData"]["teamJoinList"], [])
        self.c.cs_Team__RequestJoinTeam(None, 1)
        self.assertEqual([code for code, _ in self.heard(self.c, "Team.RequestJoinTeamReply")], [fireteams.J_WAITING, fireteams.J_ASKED])
        self.a.cs_Team__ReadJoinRequest(None, [entry["id"]])
        self.assertTrue(self.a.has["Team_teamData"]["teamJoinList"][0]["read"])
        self.b.cs_Team__AcceptJoinTeam(None, entry["id"])  # he does not decide that
        self.assertIsNone(self.c.strikes.fireteam.team)
        self.a.cs_Team__AcceptJoinTeam(None, entry["id"])
        self.check(self.a, self.b, self.c)
        self.assertEqual(self.heard(self.c, "Team.JoinTeamApplicationRespToApplicant"), [[fireteams.J_ACCEPTED, "0_" + self.a.avatar_id.decode()]])

    def test_asking_somebody_who_is_alone(self):
        self.b.cs_Team__RequestJoinTeam(None, 1)
        self.a.cs_Team__AcceptJoinTeam(None, self.b.avatar_id.decode())
        self.check(self.a, self.b)

    def test_asked_and_no(self):
        me = self.c.avatar_id.decode()
        for says, code in ((lambda: self.a.cs_Team__RejectJoinTeam(None, me), fireteams.J_REJECTED), (lambda: self.run_for(fireteams.JOINING + 1), fireteams.J_NO_ANSWER)):
            self.c.cs_Team__RequestJoinTeam(None, 1)
            says()
            self.assertEqual(self.heard(self.c, "Team.JoinTeamApplicationRespToApplicant")[-1][0], code)
            self.assertEqual(self.a.has["Team_teamData"]["teamJoinList"], [])
        self.a.cs_Team__AcceptJoinTeam(None, me)
        self.assertEqual(self.heard(self.a, "Team.ApplyJoinTeamRespToLeader")[-1][0], fireteams.L_TOO_LATE)
        self.check(self.c)

    def test_asked_and_he_is_in_another_one(self):
        self.c.cs_Team__RequestJoinTeam(None, 1)
        self.join(self.d, self.c)
        self.a.cs_Team__AcceptJoinTeam(None, self.c.avatar_id.decode())
        self.assertEqual(self.heard(self.a, "Team.ApplyJoinTeamRespToLeader")[-1][0], fireteams.L_OTHER)
        self.check(self.d, self.c)

    def test_the_new_leader_is_asked(self):
        self.join(self.a, self.b)
        self.c.cs_Team__RequestJoinTeam(None, 1)
        self.a.cs_Team__RequestChangeLeader(None, self.b.avatar_id.decode())
        self.assertEqual(self.a.has["Team_teamData"]["teamJoinList"], [])
        self.b.cs_Team__AcceptJoinTeam(None, self.c.avatar_id.decode())
        self.check(self.a, self.b, self.c, leader=self.b)

    def test_asking_for_the_lead(self):
        self.join(self.a, self.b)
        me = self.b.avatar_id.decode()
        self.a.cs_Team__RequestLeader(None, "")  # he is it
        self.assertEqual(self.a.has["Team_teamData"]["leaderRequestDict"], {})
        for says in (lambda: self.a.cs_Team__RejectRequestLeader(None, me), lambda: self.run_for(fireteams.LEADING + 1)):
            self.b.cs_Team__RequestLeader(None, "")
            self.assertEqual(self.a.has["Team_teamData"]["leaderRequestDict"][me]["name"], "P2")
            says()
            self.assertEqual(self.a.has["Team_teamData"]["leaderRequestDict"], {})
        self.a.cs_Team__AcceptRequestLeader(None, me)  # too late
        self.check(self.a, self.b)
        self.b.cs_Team__RequestLeader(None, "")
        self.a.cs_Team__AcceptRequestLeader(None, me)
        self.check(self.a, self.b, leader=self.b)


if __name__ == "__main__":
    unittest.main()
