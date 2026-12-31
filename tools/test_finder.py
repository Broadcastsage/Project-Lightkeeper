"""The fireteam finder and the codes (server/finder.py) without the game: python -I tools/test_finder.py. Needs your own runtime/tables, see simfight.py."""
import os
import sys
import types
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import test_fireteams  # noqa: E402
import finder  # noqa: E402
import fireteams  # noqa: E402
import gate  # noqa: E402
import strikes  # noqa: E402

PIT, OTHER = test_fireteams.PIT, test_fireteams.OTHER
RULES = {str(PIT): {"gameplayType": 8, "entranceID": 13002, "difficulty": 1, "maxTeamAvatarNum": 3},
         str(OTHER): {"gameplayType": 5, "entranceID": 13001, "difficulty": 2, "maxTeamAvatarNum": 3}}


class Finder(unittest.TestCase):
    setUp_, player = test_fireteams.Fireteams.setUp, test_fireteams.Fireteams.player
    heard, run_for, invite, join = (getattr(test_fireteams.Fireteams, name) for name in ("heard", "run_for", "invite", "join"))

    def setUp(self):
        self.setUp_()
        tables = {"ActivityRuleData": RULES, "ActivityTierData": {"2001": {"childNode": [8, 42]}}}
        self.enterContext(unittest.mock.patch.object(finder.combat, "table", lambda name: tables.get(name, {})))
        clock = types.SimpleNamespace(monotonic=lambda: self.now, time=lambda: self.now)
        self.enterContext(unittest.mock.patch.object(finder, "time", clock))
        self.locked = set()
        for one in (self.a, self.b, self.c, self.d):
            one.conditions = types.SimpleNamespace(locks=types.SimpleNamespace(why=lambda strike, one=one: (one, strike) in self.locked))

    def post(self, one, **more):
        one.cs_Team__PostRecruitment(one.avatar_id, {"title": "Come along", "gameplayID": PIT, **more})
        return self.heard(one, "Team.RequestPostRecruitmentReply")[-1][0]

    def list(self, one, **wanted):
        one.cs_Team__GetRecruitmentList(one.avatar_id, wanted, 30)
        return self.heard(one, "Team.OnGetRecruitmentList")[-1][0]

    def answer(self, one, entry):
        leader = entry["teamMemberDict"][entry["leaderID"]]
        one.cs_Team__RequestRecruitment(one.avatar_id, entry["teamID"], int(leader["aid"]), entry["teamRecruitment"]["id"])

    def data(self, one):
        return one.has["Team_teamData"]

    # ---- his earlier listings ----
    def test_history(self):
        past = lambda: self.a.avatar["listings"]
        with unittest.mock.patch.object(gate.DB, "save") as save:
            self.assertEqual(self.post(self.a, title="First", autoJoin=True), finder.OK)
            save.assert_called()
            first = next(iter(past()))
            self.assertEqual(self.a.has[finder.HISTORY][first]["title"], "First")
            self.a.cs_Team__EditRecruitment(self.a.avatar_id, {"title": "Better", "gameplayID": PIT})
            self.assertEqual([one["title"] for one in past().values()], ["Better"])  # still the same one
            self.a.cs_Team__CancelRecruitment(self.a.avatar_id)
            self.now += 5
            self.a.cs_Team__PostRecruitment(self.a.avatar_id, {"templateID": first})  # post again
            self.assertEqual(self.heard(self.a, "Team.RequestPostRecruitmentReply")[-1][0], finder.OK)
            again = self.a.strikes.fireteam.board.listing
            self.assertEqual((again["title"], again["gameplayID"], again["id"] == first), ("Better", PIT, False))
            self.assertEqual([*past()], [again["id"]])  # it says the same: only once in the list
            self.assertIsNone(self.a.has[finder.HISTORY].get(first))
            for number in range(finder.KEPT + 3):
                self.a.cs_Team__CancelRecruitment(self.a.avatar_id)
                self.now += 5
                self.post(self.a, title=str(number))
            self.assertEqual([one["title"] for one in past().values()], [str(number) for number in range(3, finder.KEPT + 3)])
            self.a.cs_Team__CancelRecruitment(self.a.avatar_id)
            for wrong in ({"templateID": "nothing"}, {"templateID": [1]}, {}):
                self.a.cs_Team__PostRecruitment(self.a.avatar_id, wrong)
                self.assertEqual(self.heard(self.a, "Team.RequestPostRecruitmentReply")[-1][0], finder.P_UNKNOWN)
        self.assertEqual(strikes.team("me", self.a.avatar, "h101")[finder.HISTORY], past())  # at the next login

    # ---- codes ----
    def test_a_code(self):
        self.a.cs_Team__RequestNewTeamCode(self.a.avatar_id)
        code = self.data(self.a)["teamCode"]
        self.assertTrue(36 ** 5 <= code < 2 ** 31)
        self.assertEqual(self.data(self.a)["teamCodeValidTime"], int(self.now + finder.VALID))
        self.b.avatar["Team_banJoin"] = self.a.avatar["Team_banJoin"] = fireteams.NOBODY
        self.b.cs_Team__RequestJoinTeamByTeamCode(self.b.avatar_id, code)
        self.assertEqual(self.a.strikes.fireteam.team.members, [self.a, self.b])
        self.assertEqual(len(self.heard(self.b, "Team.TeamCodeAutoJoinSucceed")), 1)
        self.assertEqual(self.data(self.b)["teamCode"], code)  # he sees it, but cannot change it
        self.b.cs_Team__RequestReleaseTeamCode(self.b.avatar_id)
        self.b.cs_Team__RequestNewTeamCode(self.b.avatar_id)
        self.assertEqual(self.data(self.a)["teamCode"], code)
        self.a.cs_Team__RequestQuitTeamFromRPC(self.a.avatar_id)  # the next leader has it now
        self.assertEqual((self.data(self.a)["teamCode"], self.data(self.b)["teamCode"]), (0, code))
        self.b.cs_Team__RequestReleaseTeamCode(self.b.avatar_id)
        self.assertEqual(self.data(self.b)["teamCode"], 0)

    def test_a_wrong_code(self):
        def says(code, value):
            self.b.cs_Team__RequestJoinTeamByTeamCode(self.b.avatar_id, value)
            self.assertEqual(self.heard(self.b, "Team.RequestJoinTeamReply")[-1][0], code)
            self.assertIsNone(self.a.strikes.fireteam.team)
        self.a.cs_Team__RequestNewTeamCode(self.a.avatar_id)
        code = self.data(self.a)["teamCode"]
        for wrong in (0, code + 1, "x", None, [], float("nan")):
            says(finder.WRONG_CODE, wrong)
        self.blocked.add(("1", "2"))
        says(finder.WRONG_CODE, code)
        self.blocked.clear()
        self.run_for(finder.VALID + 2)
        self.assertEqual((self.data(self.a)["teamCode"], self.data(self.a)["teamCodeValidTime"]), (0, 0.0))
        says(finder.WRONG_CODE, code)

    # ---- listings ----
    def test_nobody_is_there(self):
        self.assertEqual(self.list(self.a), [])

    def test_a_listing(self):
        self.assertEqual(self.post(self.a, teamLevel=1, autoJoin=False, secret="x", needVoice="yes"), finder.OK)
        listing = self.data(self.a)["teamRecruitment"]
        self.assertEqual({key: listing[key] for key in listing if key not in ("id", "editTime")}, {
            "title": "Come along", "gameplayID": PIT, "teamLevel": 1, "autoJoin": False})
        self.assertEqual(self.list(self.a), [])  # not his own: his client puts it there
        entry, = self.list(self.b)
        self.assertEqual((entry["teamID"], entry["leaderID"]), ("0_" + self.a.avatar_id.decode(), self.a.avatar_id.decode()))
        self.a.avatar["Team_banJoin"] = fireteams.NOBODY  # who looks for others does not mean them
        self.answer(self.b, entry)
        self.assertEqual(self.heard(self.b, "Team.RequestJoinTeamReply")[-1][0], fireteams.J_WAITING)
        self.a.cs_Team__AcceptJoinTeam(self.a.avatar_id, self.b.avatar_id.decode())
        self.assertEqual(self.a.strikes.fireteam.team.members, [self.a, self.b])
        self.assertEqual(self.data(self.b)["teamRecruitment"]["id"], listing["id"])

    def test_at_once_until_it_is_full(self):
        self.post(self.a, autoJoin=True)
        entry, = self.list(self.b)
        self.assertEqual(self.list(self.d), [entry])
        self.answer(self.b, entry)
        self.assertEqual(self.heard(self.b, "Team.JoinTeamApplicationRespToApplicant")[-1][0], fireteams.J_ACCEPTED)
        self.run_for(2)
        team, more, gone = self.heard(self.d, "Team.SyncUpdateRecruitment")[-1]
        self.assertEqual((team, len(more["teamMemberDict"]), gone), (entry["teamID"], 2, {"teamMemberDict": {}}))
        self.b.cs_Team__RequestQuitTeamFromRPC(self.b.avatar_id)
        self.run_for(2)
        self.assertEqual([*self.heard(self.d, "Team.SyncUpdateRecruitment")[-1][2]["teamMemberDict"]], [self.b.avatar_id.decode()])
        self.answer(self.b, entry)
        self.answer(self.c, entry)
        self.answer(self.d, entry)  # three are enough for this one
        self.assertEqual(self.heard(self.d, "Team.RequestRecruitmentReply")[-1][0], finder.FOUND_FULL)
        self.run_for(2)
        for one in (self.a, self.b, self.c):
            self.assertEqual(self.heard(one, "Team.SyncRecruitmentFull"), [[PIT]])
            self.assertEqual(self.data(one)["teamRecruitment"]["id"], "")
        self.assertEqual(self.heard(self.d, "Team.SyncDelRecruitment"), [[entry["teamID"]]])
        self.answer(self.d, entry)
        self.assertEqual(self.heard(self.d, "Team.RequestRecruitmentReply")[-1][0], finder.FOUND_NOT)

    def test_he_leaves_his_fireteam_for_it(self):
        self.join(self.b, self.c)
        self.post(self.a, autoJoin=True)
        self.answer(self.c, self.list(self.c)[0])
        self.assertEqual(self.a.strikes.fireteam.team.members, [self.a, self.c])
        self.assertIsNone(self.b.strikes.fireteam.team)

    def test_what_cannot_be_posted(self):
        self.assertEqual(self.post(self.a, gameplayID=1), finder.P_UNKNOWN)
        self.locked.add((self.a, PIT))
        self.assertEqual(self.post(self.a), finder.P_LOCKED)
        self.locked.clear()
        self.assertEqual(self.post(self.a), finder.OK)
        self.assertEqual(self.post(self.a), finder.P_LISTED)
        self.join(self.c, self.d)
        self.assertEqual(self.post(self.d), finder.P_NOT_LEADER)
        for wrong in (None, [], {"gameplayID": "x"}, {"gameplayID": float("inf")}):
            self.b.cs_Team__PostRecruitment(self.b.avatar_id, wrong)
            self.assertEqual(self.heard(self.b, "Team.RequestPostRecruitmentReply")[-1][0], finder.P_UNKNOWN)

    def test_for_all_activities(self):
        self.assertEqual(self.post(self.a, gameplayID=finder.ALL, autoJoin=True), finder.OK)
        self.assertEqual(len(self.list(self.b)), 1)
        self.assertEqual(self.list(self.b, gameplayCondition={8: {}}), [])
        for one in (self.b, self.c, self.d):
            self.answer(one, self.list(one)[0])
        self.assertEqual(len(self.a.strikes.fireteam.team.members), 4)  # there is room for six

    def test_changed_and_taken_back(self):
        self.post(self.a)
        first = self.data(self.a)["teamRecruitment"]
        self.list(self.b)
        self.now += 5
        self.a.cs_Team__EditRecruitment(self.a.avatar_id, {"title": "Another one", "gameplayID": OTHER})
        second = self.data(self.a)["teamRecruitment"]
        self.assertEqual((second["id"], second["gameplayID"]), (first["id"], OTHER))
        self.assertGreater(second["editTime"], first["editTime"])
        self.run_for(2)
        self.assertEqual(self.heard(self.b, "Team.SyncUpdateRecruitment")[-1][1]["teamRecruitment"], second)
        self.run_for(10)
        self.assertEqual(len(self.heard(self.b, "Team.SyncUpdateRecruitment")), 1)  # nothing more has changed
        self.a.cs_Team__CancelRecruitment(self.a.avatar_id)
        self.assertEqual((self.data(self.a)["teamRecruitment"]["id"], self.list(self.b)), ("", []))

    def test_it_ends(self):
        self.post(self.a)
        self.assertEqual(len(self.list(self.b)), 1)
        self.a.strikes.gameplay = PIT  # they play
        self.a.strikes.fireteam.board.tick(self.now + 5)
        self.assertEqual(self.list(self.b), [])
        self.post(self.c)
        self.assertEqual(len(self.list(self.b)), 1)
        self.run_for(30, gone=[self.c])  # the connection is lost
        self.assertEqual(self.list(self.b), [])

    def test_filters(self):
        self.post(self.a, teamLevel=5, language=101)
        self.b.avatar["teamLevel"] = 9
        for wanted, there in (({}, 1), ({"gameplayCondition": {8: {}}}, 1), ({"gameplayCondition": {"2001": {}}}, 1), ({"gameplayCondition": {5: {}}}, 0),
                              ({"gameplayCondition": {8: {"entranceIDList": [13002], "difficultyList": [1]}}}, 1),
                              ({"gameplayCondition": {8: {"entranceIDList": [13001]}}}, 0), ({"gameplayCondition": {8: {"difficultyList": [2]}}}, 0),
                              ({"language": 101}, 1), ({"language": finder.ANY}, 1), ({"language": 102}, 0), ({"needVoice": True}, 0), ({"teamLevel": 6}, 0)):
            self.assertEqual(len(self.list(self.b, **wanted)), there, wanted)
        self.b.avatar["teamLevel"] = 4  # they want somebody stronger
        self.assertEqual(self.list(self.b), [])
        self.b.avatar["teamLevel"] = 9
        self.locked.add((self.b, PIT))
        self.assertEqual(self.list(self.b), [])
        self.locked.clear()
        self.blocked.add(("2", "1"))
        self.assertEqual(self.list(self.b), [])

    def test_the_goal(self):
        self.join(self.a, self.b)
        self.a.cs_Team__SetTargetGameplayID(self.a.avatar_id, PIT, 3)
        self.assertEqual([(self.data(one)["targetGameplayID"], self.data(one)["targetTeamLevel"]) for one in (self.a, self.b)], [(PIT, 3)] * 2)
        self.b.cs_Team__SetTargetGameplayID(self.b.avatar_id, OTHER, 1)
        self.assertEqual(self.heard(self.b, "Team.SetTargetGameplayIDReply")[-1][0], finder.T_NOT_LEADER)
        self.assertEqual(self.data(self.a)["targetGameplayID"], PIT)


if __name__ == "__main__":
    unittest.main()
