"""Which activities the player may start (server/locks.py). python -I tools/test_locks.py. Needs your own runtime/tables, see simfight.py."""
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import gate  # noqa: E402
import locks  # noqa: E402
import strikes  # noqa: E402

HUNT, ORDER, SECOND, LAST_MISSION, CLOSED = 3001101, 2000107, 2000108, 40014001, 1210401
STRIKES = 1300001  # the playlist of 1300101 and 1300201
FAIL = "Gameplay.ServerStartGameplayFail"


class Locks(unittest.TestCase):
    def setUp(self):
        self.session = simfight.session()
        self.avatar = self.session.avatar
        self.avatar.update(teamLevel=1, quests={}, questsDone={}, finished={}, limits=True)
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, DRGATE_LIMITS="1").start()
        self.locks, self.told = self.session.conditions.locks, []
        self.session.entity_call = lambda method, *args, **more: self.told.append((method, *args))

    def start(self, gameplay, **more):
        """Whether he gets in, and what the client is told if not."""
        self.told.clear()
        self.session.strikes.plan = None
        self.session.strikes.match(gameplay, **more)
        return self.session.strikes.plan is not None, [call for call in self.told if call[0] == FAIL]

    def test_off_by_default(self):
        with patch.dict(os.environ):
            del os.environ["DRGATE_LIMITS"]
            self.assertEqual(self.locks.all(), [])
            self.assertEqual(self.start(SECOND), (True, []))
            self.assertEqual(self.start(CLOSED), (True, []))
            self.assertFalse(self.start(HUNT)[0])  # its level is not part of the switch
            self.avatar["teamLevel"] = 71
            self.assertEqual(self.start(HUNT), (True, []))

    def test_legendary_campaign(self):
        """Four missions a week, each one twice in four weeks, with the other page the next time; and only with the switch."""
        weeks = [strikes.of_the_week(week) for week in range(4)]
        self.assertEqual(sorted(sum(weeks, [])), strikes.legends())
        for week in range(4):
            self.assertEqual({page // 10 for page in weeks[week]}, {page // 10 for page in weeks[week - 2]})
        self.avatar.update(teamLevel=120)
        shown = lambda: self.session.strikes.props()["Gameplay_legendMissionList"]  # noqa: E731
        for week in range(4):
            with patch.object(strikes.bounties, "week", return_value=week), patch.object(self.locks, "locked", return_value=False):
                self.assertEqual(shown(), weeks[week])
                for page in strikes.legends():
                    self.assertEqual(self.start(int(f"{page}01"))[0], page in weeks[week], (week, page))
        with patch.object(strikes.bounties, "week", return_value=1), patch.object(self.locks, "locked", return_value=False):
            old, new = weeks[0][0], weeks[1][0]
            with patch.object(strikes.bounties, "week", return_value=0):
                shown()
            self.assertTrue(self.start(int(f"{old}01"))[0])  # 4:00 has just gone by, and his page still has it
            self.session.set_props = Mock()
            self.session.strikes.new_day()
            self.session.set_props.assert_called_once_with(self.session.avatar_id, {"Gameplay_legendMissionList": weeks[1]})
            self.assertEqual([self.start(int(f"{page}01"))[0] for page in (old, new)], [False, True])
            self.session.set_props.reset_mock()
            self.session.strikes.new_day()
            self.session.set_props.assert_not_called()
        self.avatar["limits"] = False
        self.assertEqual(shown(), strikes.legends())
        self.assertTrue(self.start(1503201)[0] and self.start(1503101)[0])

    def test_only_for_who_begins_with_it(self):
        with patch.object(gate.DB, "save", Mock()) as save:
            for played in ({"teamLevel": 2}, {"finished": {"2000107": 1}}, {"questsDone": {"10001": 1}}):
                self.avatar.update({"teamLevel": 1, "finished": {}, "questsDone": {}, **played})
                self.avatar.pop("limits")
                self.assertFalse(self.locks.on)
                self.assertEqual((self.locks.all(), self.locks.why(SECOND)), ([], None))
            self.avatar.update(teamLevel=1, finished={}, questsDone={})
            self.assertFalse(self.locks.on)  # decided once
            self.avatar.pop("limits")
            self.assertTrue(self.locks.on)
            self.avatar["teamLevel"] = 50
            self.assertTrue(self.locks.on)
            self.assertEqual(save.call_count, 4)

    def test_team_level(self):
        with patch.object(locks, "condition", lambda gameplay: {}):
            for level, why in ((1, locks.LOW_LEVEL), (70, locks.LOW_LEVEL), (71, None), (120, None)):
                self.avatar["teamLevel"] = level
                self.assertEqual(self.locks.why(HUNT), why)

    def test_min_level_is_no_limit(self):
        rule = combat.table("ActivityRuleData")["2000115"]
        self.assertGreater(rule["minLevel"], rule["minRoleLevel"])
        self.avatar["finished"]["2000114"] = 1
        self.assertIsNone(self.locks.why(2000115))

    def test_the_form_before(self):
        self.assertEqual(self.locks.why(SECOND), locks.NOT_MET)
        self.avatar["finished"][str(ORDER)] = 1
        self.assertIsNone(self.locks.why(SECOND))

    def test_a_mission_of_the_story_counts(self):
        """Those are not in avatar["finished"]."""
        self.assertFalse(self.session.quests.played(LAST_MISSION))
        self.avatar["quests"]["10202"] = {"node": "x", "done": [9]}
        self.assertTrue(self.session.quests.played(LAST_MISSION))
        self.avatar.update(quests={}, questsDone={"10202": 1})
        self.assertTrue(self.session.quests.played(LAST_MISSION))

    def test_what_a_quest_asks_for_is_open(self):
        self.assertTrue(self.locks.locked(ORDER))
        with patch.object(self.session.quests, "missions", lambda: [(10164, {"gamePlayID": ORDER})]):
            self.assertFalse(self.locks.locked(ORDER))
            self.assertTrue(self.locks.locked(SECOND))

    def test_what_he_has_won_stays_open(self):
        self.assertTrue(self.locks.locked(SECOND))
        self.avatar["finished"][str(SECOND)] = 1
        self.assertFalse(self.locks.locked(SECOND))

    def test_what_nobody_can_open_is_open(self):
        self.assertEqual(locks.condition(CLOSED)["teamLevel"], 999)
        self.assertFalse(self.locks.locked(CLOSED))

    def test_each_lock_can_be_opened(self):
        """Each gameplay that a lock waits for is one that can be won here."""
        for gameplay in self.locks.all():
            for play in locks.condition(gameplay).get("gameplayID", []):
                self.assertTrue(locks.playable(self.session, play), (gameplay, play))

    def test_stage_of_the_season(self):
        self.avatar["teamLevel"] = 120
        top = next(int(g) for g, rule in combat.table("ActivityRuleData").items()
                   if set(locks.condition(g)) >= {"seasonPhase", "teamLevel"} and "chapterLevel" not in locks.condition(g))
        stage = locks.condition(top)["seasonPhase"]
        for now, locked in ((stage - 1, True), (stage, False)):
            self.session.season.state()["stage"] = now
            self.assertEqual(self.locks.locked(top), locked)

    def test_refused_and_let_in(self):
        me = self.session.avatar_id.decode()
        entered, said = self.start(SECOND)
        self.assertFalse(entered)
        self.assertEqual(said, [(FAIL, SECOND, locks.MEMBER_LOCK, {
            "avatarData": {me: locks.NOT_MET}, "avatarName": {me: self.avatar.get("name", "")}, "gameplayID": SECOND})])
        self.avatar["finished"][str(ORDER)] = 1
        self.assertEqual(self.start(SECOND), (True, []))

    def test_he_can_always_cancel(self):
        self.assertEqual(self.start(0), (False, []))

    def test_going_on_in_a_tower(self):
        self.assertEqual(self.start(SECOND, again=True), (True, []))

    def test_a_playlist_has_only_what_is_open(self):
        first, second = combat.table("ActivityRuleData")[str(STRIKES)]["gamePlayList"]
        asked = []
        with patch.object(self.locks, "why", lambda gameplay, asked=False: locks.NOT_MET if gameplay == second else None), \
                patch.object(self.session.strikes, "known", lambda gameplay: True), \
                patch.object(self.session.strikes, "search", lambda gameplay, wanted, *rest: asked.extend(wanted)):
            for _ in range(20):
                self.session.strikes.match(STRIKES)
        self.assertEqual(set(asked), {first})

    def test_a_playlist_with_nothing_open(self):
        children = combat.table("ActivityRuleData")[str(STRIKES)]["gamePlayList"]
        with patch.object(self.locks, "locked", lambda gameplay: gameplay in children), \
                patch.object(self.session.strikes, "known", lambda gameplay: True), \
                patch.object(self.session.strikes, "search", Mock()) as search:
            entered, said = self.start(STRIKES)
            self.assertFalse(entered)
            self.assertEqual([call[1:3] for call in said], [(STRIKES, locks.MEMBER_LOCK)])
            search.assert_not_called()
            with patch.object(self.session.quests, "missions", lambda: [(1, {"gamePlayID": STRIKES})]):  # a quest wants just this playlist
                self.assertEqual(self.start(STRIKES), (True, []))

    def test_a_quest_does_not_lift_the_team_level(self):
        found, levels = [101, 102, 103], {101: 1, 102: 71, 103: 80}  # as in 1210002, where a player of level 46 may start and 1210402 takes 71
        self.session.avatar["teamLevel"] = 46
        rules = locks.rules
        with patch.object(locks, "rules", lambda gameplay: {"minRoleLevel": levels[gameplay]} if gameplay in levels else rules(gameplay)), \
                patch.object(self.locks, "locked", lambda gameplay: gameplay in levels):
            self.assertEqual([self.locks.why(one) for one in found], [locks.NOT_MET] * 3)
            self.assertEqual([self.locks.why(one, asked=True) for one in found], [None, locks.LOW_LEVEL, locks.LOW_LEVEL])

    def test_the_client_is_told_once(self):
        sent = []
        self.session.set_props = lambda eid, props, **more: sent.append(props)
        self.locks.tell()
        self.locks.tell()
        self.assertEqual(len(sent), 1)
        self.assertIn(SECOND, sent[0]["Gameplay_lockGameplay"])
        self.avatar["finished"][str(ORDER)] = 1
        self.locks.tell()
        self.assertNotIn(SECOND, sent[1]["Gameplay_lockGameplay"])


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
