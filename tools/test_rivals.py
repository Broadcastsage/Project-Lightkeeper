"""Shifting Gates with several fireteams (server/rivals.py) without the game: python -I tools/test_rivals.py. Needs your own runtime/tables and
runtime/levels, see simfight.py."""
import asyncio
import os
import sys
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import gate  # noqa: E402
import matches  # noqa: E402
import missions  # noqa: E402
import pvp  # noqa: E402
import rivals  # noqa: E402
import strikes  # noqa: E402
import surprises  # noqa: E402
import trove  # noqa: E402

GATES, TUTORIAL, MAP = 7000103, 7000102, 490101


class Teams(unittest.TestCase):
    def test_strangers_are_rivals(self):
        found = rivals.teams([["a"], ["b"]], [101, 102, 103], 3)
        self.assertEqual(found, {101: ["a"], 102: ["b"], 103: []})

    def test_a_fireteam_stays_together(self):
        found = rivals.teams([["a"], ["b", "c", "d"], ["e", "f"], ["g"]], [101, 102, 103], 3)
        self.assertEqual(found, {101: ["b", "c", "d"], 102: ["e", "f"], 103: ["a", "g"]})

    def test_no_room(self):
        self.assertIsNone(rivals.teams([["a", "b"]] * 3, [101, 102], 3))


@unittest.skipUnless(missions.script(MAP) and trove.enemies(), "needs the level scripts of Shifting Gates")
class Rivals(unittest.TestCase):
    def setUp(self):
        self.now, self.proto = 5000.0, types.SimpleNamespace(transport=types.SimpleNamespace(sendto=lambda *args: None), sessions={})
        clock = types.SimpleNamespace(monotonic=lambda: self.now, time=lambda: self.now + 1e9)
        for module in list(sys.modules.values()):
            if (getattr(module, "__file__", None) or "").startswith(simfight.SERVER) and hasattr(module, "time") and hasattr(module.time, "monotonic"):
                change = patch.object(module, "time", clock)
                change.start()
                self.addCleanup(change.stop)
        loop = patch.object(asyncio, "get_running_loop", lambda: types.SimpleNamespace(call_later=lambda *args: None))
        loop.start()
        self.addCleanup(loop.stop)

    def player(self, aid):
        one = simfight.session()
        one.proto, one.calls, one.props = self.proto, [], {}
        one.call = one.send = lambda *args, **more: None
        one.entity_call = lambda name, *args, eid=None: one.calls.append((name, *args))
        one.set_props = lambda eid, props: one.props.setdefault(eid, {}).update(props)
        one.set_attr = lambda eid, path, value, oper=None: one.props.setdefault(eid, {}).update({tuple(path): value})
        one.teleport = lambda position, yaw=0.0: setattr(one, "position", tuple(position))
        one.avatar.update(roleid=aid, name="P" + aid, troveFilm=True)
        one.avatar_id, one.last_seen, one.arrived, one.settled = aid.encode() * 16, self.now, True, True
        one.guids[one.avatar_id] = one.avatar_id
        one.space_id, one.reads, one.over = "same", 0.0, False
        self.proto.sessions[aid] = one
        return one

    def match(self, number=2, event=surprises.STREAM):
        self.players = [self.player(aid) for aid in "123456"[:number]]
        match = rivals.Match(GATES, self.players)
        match.event = event
        for one in self.players:
            one.dungeon, one.spaceno, one.strikes.gameplay = MAP, 4901, GATES
            one.trove.match = match
            one.others.shown = {other.avatar_id: other for other in self.players if other is not one}
            one.combat.life = {}
            one.combat.grow()
            one.position = trove.start(MAP)[0]
        for one in self.players:
            one.trove.begin(b"data")
        return match

    def go(self, seconds):
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            for one in self.players:
                one.last_seen = self.now
                one.trove.tick(self.now)

    def into(self, *ways):
        """The gates open, and each goes through one."""
        self.go(trove.READY + 2)
        for one, way in zip(self.players, ways):
            one.trove.arrive(way)
        self.go(1)

    def test_teams_and_clock(self):
        match = self.match(3)
        self.assertEqual([one.trove.camp for one in self.players], [101, 102, 103])
        self.go(2)
        self.assertEqual({one.trove.ends for one in self.players}, {match.ends})
        self.assertTrue(all(one.others.pvp.over for one in self.players))  # nobody is hurt on the tower
        self.go(trove.READY)
        self.assertFalse(any(one.others.pvp.over for one in self.players))

    def test_it_waits_for_who_is_loading(self):
        match = self.match()
        late = self.players.pop()
        self.go(rivals.WAIT - 5)
        self.assertIsNone(match.ends)
        self.players.append(late)
        self.go(2)
        self.assertIsNotNone(match.ends)

    def test_score_and_place(self):
        match = self.match()
        self.into("A1", "B1")
        a, b = self.players
        for one, number in ((a, 40), (b, 60)):
            one.trove.carried = number
            eid, spot = next(iter(one.trove.terminals.items()))
            one.position = spot
            one.trove.use(eid)
        self.assertEqual((match.stored, a.trove.place, b.trove.place), ({101: 40, 102: 60}, 2, 1))
        self.assertEqual(a.props[b"data"]["troveScore", 102, "teamScore"], 60)
        self.assertEqual((a.props[b"data"]["troveScore", 101, "ranking"], b.props[b"data"]["troveScore", 102, "ranking"]), (2, 1))
        self.assertEqual(a.trove.more(), {"campRanking": {101: 2, 102: 1}, "teamRanking": 2})

    def test_the_end_for_somebody_who_lies_there(self):
        """He has not pressed REVIVE when the time is over: he has the result all the same."""
        self.match()
        self.into("A1", "B1")
        a, b = self.players
        with patch.object(type(a.strikes), "won", lambda strikes: strikes.session.calls.append(("won",))):
            a.combat.dead, a.combat.back = True, ((0.0, 0.0, 0.0), 0.0)
            self.go(trove.PLAY + 8)
            self.assertFalse(a.combat.dead)
            for one in (a, b):
                self.assertIn(("won",), one.calls)

    def test_reward(self):
        """The place, the Data of the team, and 20 points for each rival (TroveDataEntity.GetExtraRewardPlayerData)."""
        match = self.match()
        a, b = self.players
        match.store(101, 160)
        match.store(102, 200)
        levels = {f"trove_lv_{level}": {"rewardID": level} for level in range(1, 6)}
        table = rivals.combat.table
        with patch.object(trove.combat, "table", lambda name: {str(GATES): {"Normal": levels}} if name == "GameplayRewardData" else table(name)):
            self.assertEqual((a.trove.extra(), b.trove.extra()), ([3], [4]))  # 300 + 300, 400 + 300
            a.trove.beaten = 5
            self.assertEqual(a.trove.extra(), [4])

    def test_the_same_enemies(self):
        match = self.match()
        self.into("A1", "A1")
        a, b = self.players
        self.go(3)
        groups = [group for group in match.standing["A"].values()]
        self.assertTrue(groups)
        both = [group for group in groups if group.guests]
        self.assertTrue(both)
        for group in both:
            for enemy in group.members:
                self.assertIn(enemy.eid, a.monsters)
                self.assertIn(enemy.eid, b.monsters)
        owner = both[0].owner
        other = b if owner is a else a
        owner.trove.arrive("B1")  # they stay for the other one
        self.assertIs(both[0].owner, other)
        self.assertIn(both[0].members[0].eid, other.monsters)

    def test_data_is_for_the_first_one(self):
        self.match()
        self.into("A1", "A1")
        a, b = self.players
        a.trove.drop(1, a.position)
        (mine,), (yours,) = a.rewards.ground, b.rewards.ground
        b.rewards.pick_up(yours)
        a.rewards.pick_up(mine)
        self.assertEqual((a.trove.carried, b.trove.carried), (0, 1))

    def test_a_defeated_rival_loses_data(self):
        self.match()
        self.into("A1", "A1")
        a, b = self.players
        b.trove.carried, b.position = 60, tuple(a.position)
        full = dict(b.combat.full)
        self.assertGreater(sum(full.values()), sum(pvp.bare()))  # as strong as he always is
        b.combat.hurt = 0.0
        self.assertTrue(b.others.pvp.hurt(a, 10.0, "aw16t01", False))
        lost = sum(full.values()) - sum(b.combat.life.values())
        self.assertAlmostEqual(lost / sum(full.values()), 10.0 / sum(pvp.bare()), places=2)
        for _ in range(100):
            self.now += 0.1
            b.others.pvp.hurt(a, 100.0, "aw16t01", False)
        self.assertTrue(b.combat.dead)
        self.assertEqual((a.trove.beaten, b.trove.carried), (1, 60 - trove.LOST))
        for uid in list(a.rewards.ground):
            a.rewards.pick_up(uid)
        self.assertEqual((a.trove.carried, len(b.rewards.ground)), (trove.LOST, 0))

    def test_a_fireteam_shares_its_score(self):
        with patch.object(rivals, "together", lambda sessions: [sessions]):
            match = self.match()
        self.assertEqual({one.trove.camp for one in self.players}, {101})
        self.into("A1", "A1")
        a, b = self.players
        self.assertIsNone(a.others.pvp.camp)  # they cannot hurt each other
        a.trove.carried, b.trove.carried = 5, 7
        match.tell()
        self.assertEqual(a.props[b"data"]["troveScore", 101, "preScore"], 12)

    def test_who_leaves(self):
        match = self.match()
        self.into("A1", "A1")
        a, b = self.players
        match.store(102, 30)
        b.trove.leave()
        self.players = [a]
        self.go(2)
        self.assertEqual((match.members(), match.stored[102]), ([a], 30))
        self.assertIsNone(b.trove.match)

    def test_size(self):
        self.assertEqual([matches.size(play) for play in (GATES, TUTORIAL)], [18, 1])


if __name__ == "__main__":
    unittest.main()
