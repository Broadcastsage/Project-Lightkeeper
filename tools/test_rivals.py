"""Shifting Gates with several fireteams (server/rivals.py) without the game: python -I tools/test_rivals.py. Needs your own runtime/tables and
runtime/levels, see simfight.py."""
import asyncio
import os
import sys
import types
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import contracts  # noqa: E402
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

    def match(self, number=2, event=surprises.STREAM, bots=0):
        self.players = [self.player(aid) for aid in "123456"[:number]]
        match = rivals.Match(GATES, self.players, bots)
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

    def back(self, seconds):
        """The first player loses the connection; after some seconds he has logged in again."""
        a = self.players[0]
        a.trove.carried, a.trove.stored, a.trove.beaten, a.strikes.kills = 60, 40, 2, 7
        self.players = self.players[1:]
        self.go(seconds)
        return a, self.again(a, b"9" * 16)

    def again(self, before, aid):
        """He logs in once more."""
        c = self.player("1")
        c.avatar_id, c.dungeon, before.over = aid, None, True
        c.guids[c.avatar_id] = c.avatar_id
        c.trips = []
        c.enter_space = lambda *args, **more: c.trips.append((args, more))
        c.crew.later = lambda what, *args: c.trips.append((what, args))
        c.strikes.back()
        return c

    def test_back_after_a_lost_connection(self):
        for number in 2, 1:  # also if he was alone
            with self.subTest(number):
                match = self.match(number)
                self.into("A1", "B1")
                a, c = self.back(60)
                (place, _, _, more), where = c.trips[0]
                self.assertEqual((place, more["dungeon"], where["space_id"]), (4901, MAP, "same"))
                self.assertIn(c.avatar_id.decode(), more["matchData"]["avatarData"])
                self.assertNotIn(a.avatar_id.decode(), more["matchData"]["avatarData"])
                ends, c.dungeon, c.spaceno, c.combat.life = match.ends, MAP, 4901, {}
                c.combat.grow()
                c.trove.leave()  # out of Haven, into the match
                c.position = trove.start(MAP)[0]
                c.trove.begin(b"new")
                what, args = c.trips[1]
                what(*args)
                self.players.append(c)
                self.go(2)
                self.assertEqual((c.trove.match, c.trove.ends, c.trove.camp, match.beside(c)), (match, ends, 101, 0))
                self.assertEqual((c.trove.stored, c.trove.beaten, c.strikes.kills), (40, 2, 7))
                self.assertEqual(c.trove.carried, 60 - min(trove.LOST, 60))
                self.assertEqual(len(match.members()), number)
                if number == 2:
                    known = self.players[0].props[b"data"]
                    self.assertIsNone(known["avatarInfo", a.avatar_id.decode()])
                    self.assertEqual(known["avatarInfo", c.avatar_id.decode()]["id"], c.avatar_id.decode())
                c.trove.arrive("A1")
                self.go(3)
                self.assertEqual(c.trove.sector, "A")

    def test_the_connection_is_lost_again_on_the_way_back(self):
        """He has not arrived yet: what he had is still his, and he does not lose Data twice."""
        match = self.match()
        self.into("A1", "B1")
        a, c = self.back(60)
        self.assertIsNone(c.trove.match)
        self.assertIs(c.trove.coming, match)
        c.dungeon, c.spaceno = MAP, 4901
        d = self.again(c, b"8" * 16)
        self.assertEqual(len(d.trips), 2)
        self.assertEqual((match.kept, match.beside(d), rivals.lost(d)), ({d: (60 - min(trove.LOST, 60), 40, 2, 7, a.strikes.deaths, a.strikes.counts)}, 0, None))
        self.assertIsNone(c.trove.coming)
        d.trove.leave()
        self.assertEqual(match.members(), [self.players[0], d])

    def test_no_way_back(self):
        """By the door, and shortly before the end."""
        self.match()
        self.into("A1", "B1")
        self.players[0].trove.leave()
        self.assertEqual(self.back(60)[1].trips, [])
        self.match()
        self.into("A1", "B1")
        self.assertEqual(self.back(trove.PLAY - rivals.LEFT)[1].trips, [])

    def test_who_goes_through_no_gate(self):
        """The match ends for him, too."""
        self.match(1)
        won = self.players[0].strikes.won = Mock()
        self.go(trove.READY + trove.PLAY + 10)
        won.assert_called_once()

    def test_the_loading_screen_shows_the_event(self):
        """It closes when the client says that it has done so, or after a while."""
        self.match(1)
        a = self.players[0]
        run, closed = a.strikes, ("Match.MatchLoaded",)
        for says in True, False:
            with self.subTest(says):
                run.events, run.since = [], self.now
                a.calls.clear()
                run.percent = 99
                run.loaded()
                self.assertEqual([event[1] for event in run.events], ["loaded"])
                self.assertNotIn(closed, a.calls)
                if says:
                    a.cs_Match__SyncMatchLoadingProgress(a.avatar_id, 100)
                else:
                    self.now += strikes.WHEEL
                run.events = []
                run.loaded()
                self.assertEqual([event[1] for event in run.events], ["begin"])
                self.assertIn(closed, a.calls)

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

    # ---- quests and weapons, the same for everybody ----
    def sector(self, number=2, sector="A", bots=0):
        """All players are in a sector, far from each other's teams or not: nothing else happens."""
        match = self.match(number, bots=bots)
        match.ends = self.now + 1e9 + 480.0
        for one in self.players:
            one.trove.ends, one.trove.sector = match.ends, sector
            one.made, one.removed = {}, []
            one.create_in_space = lambda cls, props, spot, one=one, **more: self.make(one, cls, props, spot)
            one.remove_entity = one.removed.append
            one.list_append = one.list_pop = lambda *args: None
            one.trove.drop, one.trove.guard = lambda number, spot, *more, one=one: self.fell.append((one, number)), lambda *args: None
        self.fell = []
        return match

    def make(self, one, cls, props, spot):
        eid = f"{one.avatar['roleid']} {len(one.made)}".encode()
        one.made[eid] = cls, props, spot
        return eid

    def turn(self, seconds=0.4):
        self.now += seconds
        for one in self.players:
            one.last_seen = self.now
            one.trove.quests.tick(self.now)

    def quest(self, kind):
        """Both see a quest of this kind. Returns that of each."""
        for sector in "ABC":
            for side, those in contracts.quests(sector).items():
                for turn, plan in enumerate(those):
                    if plan["kind"] == kind and side != "金":
                        match = self.sector(sector=sector)
                        match.turns[sector, side] = turn
                        self.turn()
                        return [one.trove.quests.now[side] for one in self.players]
        self.skipTest("no " + kind)

    def test_a_quest_is_the_same_for_everybody(self):
        mine, theirs = self.quest("spheres")
        self.assertIs(mine.deed, theirs.deed)
        self.players[0].trove.use(mine.beacon[0])
        self.turn()
        self.assertTrue(theirs.begun)
        self.assertEqual({*mine.parts.values()}, {*theirs.parts.values()})
        shot, *rest = [*mine.parts]
        key = mine.parts[shot]
        other = next(eid for eid, one in theirs.parts.items() if one == key)
        self.assertTrue(mine.hit(shot))
        self.assertTrue(theirs.hit(other))  # at the same moment: it counts once
        self.assertEqual(len(mine.deed.left), len(rest))
        self.turn()
        self.assertEqual(self.players[1].props[other]["Status_state"], contracts.BROKEN)
        for eid in rest:
            mine.hit(eid)
        self.turn()
        self.assertFalse(theirs.parts)
        self.assertEqual(sum(number for _, number in self.fell), sum(mine.plan["drops"].values()))  # once, for whoever takes it
        self.assertEqual({one for one, _ in self.fell}, {self.players[0]})
        self.assertIn(("ShowTipsByMessageID", contracts.DONE), self.players[0].calls)
        self.assertNotIn(("ShowTipsByMessageID", contracts.DONE), self.players[1].calls)  # a rival
        self.turn(contracts.STAYS + 1.0)
        self.assertFalse(any(one in quests.trove.quests.now.values() for one, quests in zip((mine, theirs), self.players)))
        self.turn(contracts.AGAIN + 1.0)
        again = [next(one for one in player.trove.quests.now.values() if one.plan in contracts.quests(player.trove.sector)[self.side(mine)])
                 for player in self.players]
        self.assertIs(again[0].deed, again[1].deed)
        self.assertIsNot(again[0].plan, mine.plan)

    def side(self, quest):
        return next(side for side, those in contracts.quests(self.players[0].trove.sector).items() if any(one is quest.plan for one in those))

    def test_only_one_opens_the_chest(self):
        mine, theirs = self.quest("chest")
        mine.use(mine.beacon[0])
        self.turn()
        for one in (mine, theirs):
            eid, key = next(iter(one.parts.items()))
            one.session.position = one.spot(key)
            one.use(eid)
        self.turn()
        self.assertEqual(sum(number for _, number in self.fell), sum(mine.plan["drops"].values()))
        self.assertFalse(theirs.parts)

    def test_nobody_holds_a_point_with_a_rival_in_it(self):
        mine, theirs = self.quest("point")
        a, b = self.players
        mine.use(mine.beacon[0])
        self.turn()
        spot = mine.spot(next(iter(mine.parts.values())))
        a.position, b.position = spot, (spot[0] + 100.0, *spot[1:])
        for _ in range(8):
            self.turn()
        half = max(mine.deed.held.values())
        self.assertGreater(half, 2.0)
        b.position = spot
        for _ in range(30):
            self.turn()
        self.assertLess(max(mine.deed.held.values()), half + 0.9)
        self.assertTrue(mine.deed.left)
        a.position = (spot[0] + 100.0, *spot[1:])  # he goes, and the rival does the rest
        for _ in range(int((contracts.HOLD - half) / 0.4) + 3):
            self.turn()
        self.assertFalse(mine.deed.left)
        self.assertIs(mine.deed.by, b)
        self.assertFalse(mine.parts)

    def test_who_comes_later_finds_what_is_left(self):
        mine, theirs = self.quest("spheres")
        a, b = self.players
        b.trove.quests.clear()
        b.trove.sector = None
        mine.use(mine.beacon[0])
        mine.hit(next(iter(mine.parts)))
        b.trove.sector = a.trove.sector
        self.turn()
        found = b.trove.quests.now[self.side(mine)]
        self.assertTrue(found.begun)
        self.assertEqual({*found.parts.values()}, {*mine.parts.values()})
        a.trove.clear()  # he goes: for the other one it stays
        self.assertIn(mine.deed, a.trove.match.deeds.values())
        a.trove.sector = None
        b.trove.clear()  # nobody is there any more
        self.assertNotIn(mine.deed, a.trove.match.deeds.values())

    def test_events_that_live_had(self):
        """Those that the client has switched on, and they stay until the end."""
        rows = surprises.strikes.combat.table("TroveGameplayEventData")
        if rows:
            self.assertEqual({*surprises.WHOLE, *surprises.SUDDEN}, {int(key) for key, row in rows.items() if row["enable"]})
        self.match()
        a, b = self.players
        for one in self.players:
            one.combat.wound = lambda *args, **more: None  # while somebody lies there the events wait
        self.into("A1", "B1")
        self.go(surprises.BEGIN)
        self.assertIn(a.trove.surprises.kind, surprises.SUDDEN)
        for kind in surprises.SUDDEN:
            a.trove.surprises.come(kind)
            self.go(80)
            self.assertEqual(a.trove.surprises.kind, kind)
        a.trove.surprises.come(surprises.DANGER)
        self.go(surprises.LASTS + 1)
        self.assertIsNone(a.trove.surprises.kind)

    def test_weapons_under_a_cover(self):
        self.sector()
        a, b = self.players
        for one in self.players:
            one.trove.surprises.come(surprises.WEAPONS)
        self.assertTrue(a.trove.surprises.shell and b.trove.surprises.shell)
        self.assertEqual([*a.trove.surprises.arms.values()], [*b.trove.surprises.arms.values()])
        self.assertTrue(a.trove.surprises.hit(a.trove.surprises.shell))
        b.trove.surprises.tick(self.now)
        self.assertIsNone(b.trove.surprises.shell)
        eid, key = next(iter(a.trove.surprises.arms.items()))
        theirs = next(eid for eid, one in b.trove.surprises.arms.items() if one == key)
        with patch.object(strikes, "arm", return_value=1) as arm, patch.object(strikes, "disarm"):
            a.trove.surprises.use(eid)
            b.trove.surprises.use(theirs)  # too late
            self.assertEqual(arm.call_count, 1)
            b.trove.surprises.tick(self.now)
            self.assertIn(theirs, b.removed)
            self.assertNotIn(key, b.trove.surprises.arms.values())
            b.trove.surprises.arrive()  # he goes and comes back
            self.assertIsNone(b.trove.surprises.shell)
            self.assertNotIn(key, b.trove.surprises.arms.values())
            a.trove.surprises.put_down()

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
