"""Iron Bar (server/ironbar.py) without the game: python -I tools/test_ironbar.py. Needs your own runtime/tables and runtime/levels, see simfight.py."""
import math
import os
import sys
import time
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import arsenal  # noqa: E402
import combat  # noqa: E402
import ironbar  # noqa: E402
import matches  # noqa: E402
import missions  # noqa: E402
import prologue  # noqa: E402
import pvp  # noqa: E402
import social  # noqa: E402
import strikes  # noqa: E402

IRON_BAR, CLASH, RUMBLE = 1100101, 1100201, 1100401


@unittest.skipUnless(missions.script(400201), "needs the level scripts of the PvP maps")
class IronBar(unittest.TestCase):
    def setUp(self):
        self.proto, self.now = types.SimpleNamespace(transport=types.SimpleNamespace(sendto=lambda *args: None), sessions={}), 1000.0
        clock = types.SimpleNamespace(monotonic=lambda: self.now, time=time.time)
        for module in ironbar, pvp, combat, arsenal:
            change = patch.object(module, "time", clock)
            change.start()
            self.addCleanup(change.stop)
        self.players = [self.player(aid) for aid in "1234"]
        self.a, self.silent = self.players[0], []
        for one in self.players[1:]:
            one.crew.host = self.a
            self.a.crew.guests.append(one)
        for one in self.players:
            one.others.shown = {other.avatar_id: other for other in self.players if other is not one}
        self.bar = self.a.strikes.ironbar

    def player(self, aid):
        one = simfight.session()
        one.proto, one.calls, one.props = self.proto, [], {}
        one.call = lambda *args, **more: None
        one.entity_call = lambda name, *args, eid=None: one.calls.append((name, *args))
        one.set_props = lambda eid, props: one.props.setdefault(eid, {}).update(props)
        one.set_attr = lambda eid, path, value, oper=None: len(path) == 2 and one.props.get(eid, {}).get(path[0], {}).update({path[1]: value})
        one.list_append = lambda eid, name, value: one.props[eid].setdefault("list", []).append(value)
        one.list_pop = lambda eid, name, index: one.props[eid]["list"].pop(index)
        one.create_in_space = lambda kind, props, spot: one.props.setdefault(b"%s %d" % (kind.encode(), len(one.props)), dict(props)) and [*one.props][-1]
        one.teleport = lambda position, yaw=0.0: setattr(one, "position", tuple(position))
        one.avatar.update(roleid=aid, name="P" + aid)
        one.rewards.won = lambda gameplay, reward: one.calls.append(("prize", gameplay, reward))  # his bags are not there
        one.avatar_id, one.position, one.last_seen = aid.encode() * 16, (0.0, 0.0, 0.0), self.now
        one.arrived, one.space_id, one.dungeon, one.reads, one.back = True, "same", 400201, 0.0, None
        one.slot, one.ammo = "kinetic", {"kinetic": ["gun", "aw16t01", 30, 30]}
        one.strikes.gameplay = IRON_BAR
        self.proto.sessions[aid] = one
        return one

    def go(self, seconds):
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            for one in self.players:
                if one not in self.silent:
                    one.last_seen = self.now
            self.bar.tick(self.now)

    def other(self, gameplay, place):
        """The same players in another activity."""
        for one in self.players:
            one.strikes.gameplay, one.dungeon = gameplay, place
        self.bar.begin(b"data")
        self.go(ironbar.ready(self.players[0].dungeon) + 0.2)
        self.match = self.bar.match

    def test_begins_after_the_film(self):
        """Also the usual ones: every map of theirs has a film of 11 or 14.5 seconds."""
        for one in self.players:
            one.strikes.gameplay, one.dungeon = CLASH, 400102
        self.bar.begin(b"data")
        self.go(11)
        self.assertIsNone(self.bar.match.game)
        self.go(2)
        self.assertTrue(self.bar.match.game)
        self.assertEqual((ironbar.ready(400301), ironbar.ready(400401)), (16.0, 5.0))  # the last one has none

    def test_clash(self):
        self.other(CLASH, 400102)
        (red, _), (blue, *_) = self.match.team.values()
        self.assertEqual((self.match.points, self.match.game.wins), ({}, 80))
        self.now += 5
        blue.others.pvp.hurt(red, 5000.0, "aw16t01", False)
        self.assertEqual(self.a.props[b"data"]["camp2Score"], {101: 1, 102: 0})  # nobody holds a zone: one point
        self.assertIn(blue.combat.back[0], [spot for spot, _ in ironbar.births(400102)])

    def test_rumble(self):
        self.assertTrue(ironbar.opponents(RUMBLE, self.players[:2]))
        with patch.object(ironbar, "together", lambda members: [members]):  # a fireteam: here each is on his own
            self.assertFalse(ironbar.opponents(CLASH, self.players))
            self.assertTrue(ironbar.opponents(RUMBLE, self.players))
            self.other(RUMBLE, 400104)
        self.assertEqual([len(team) for team in self.match.team.values()], [1, 1, 1, 1, 0, 0])
        spots = [one.position for one in self.players]
        self.assertGreater(min(math.dist(one, other) for one in spots for other in spots if one is not other), 15.0)
        self.now += 5
        first, second = self.players[:2]
        self.match.game.points[first.others.pvp.camp] = 14
        self.assertIs(first.others.pvp.rival(second.avatar_id), second)
        second.others.pvp.hurt(first, 5000.0, "aw16t01", False)
        self.assertTrue(self.match.over)
        self.assertEqual(next(call[1] for call in second.calls if call[0] == "Dungeon.Succeed")["winnerCamp"], first.others.pvp.camp)

    def begin(self):
        self.bar.begin(b"data")
        self.go(ironbar.ready(self.players[0].dungeon) + 0.2)
        self.match = self.bar.match
        self.red, self.blue = self.match.team.values()

    def test_the_maps(self):
        self.assertEqual(sorted(ironbar.maps(IRON_BAR)), [400101, 400201])
        for place in 400101, 400201:
            (one, _), (other, _) = ironbar.ends(place)
            self.assertGreater(math.dist(one, other), 60.0)
        self.assertEqual({ironbar.draw(IRON_BAR) for _ in range(100)}, {400101, 400201})
        self.assertEqual(strikes.game(IRON_BAR), "ironbar")
        self.assertEqual((ironbar.maps(CLASH), ironbar.maps(RUMBLE)), ([400102], [400104]))
        self.assertEqual([strikes.game(play) for play in (CLASH, RUMBLE, 1100301, 1100603)], ["ironbar"] * 4)  # Elimination; Arsenal Unleashed
        self.assertEqual([matches.size(play) for play in (IRON_BAR, CLASH, RUMBLE)], [12, 12, 6])

    def test_teams(self):
        self.assertEqual({camp: len(team) for camp, team in ironbar.sides([[1], [2, 3, 4], [5], [6]], (101, 102)).items()}, {101: 3, 102: 3})
        self.assertEqual(sorted(ironbar.sides([[1], [2, 3]], (101, 102)).values()), [[1], [2, 3]])

        groups = [[(size, place)] * size for place, size in enumerate((3, 3, 2, 2, 2))]
        self.assertEqual({len(team) for team in ironbar.sides(groups, (101, 102)).values()}, {6})  # 3 + 3 against 2 + 2 + 2

    def test_only_groups_that_fit(self):
        def look(size):
            group = [self.player(f"{number + len(self.proto.sessions)}") for number in range(size)]
            for one in group:
                one.strikes.fireteam.mates = lambda group=group, me=one: [other for other in group if other is not me]
                one.offline = False
            social.sessions.update({one.avatar["roleid"]: one for one in group})
            leader, *mates = [one.strikes for one in group]
            party = matches.join(leader, [IRON_BAR], mates)
            for one in group:
                one.strikes.party = party
            return party
        self.addCleanup(social.sessions.clear)
        with patch.object(social, "online", lambda aid: True), patch.object(matches, "same", lambda *two: True):
            first = look(4)
            self.assertIs(look(4), first)
            other = look(4)  # 8 against 4: they look for others
            self.assertIsNot(other, first)
            self.assertIs(look(2), first)
            self.assertIs(look(2), first)
            self.assertEqual((len(first.members), first.open), (12, False))
            self.assertIs(look(2), other)

    def test_offline_there_are_only_bots(self):
        for offline in True, False:
            self.a.offline = offline
            self.assertTrue(self.a.strikes.known(IRON_BAR))
            with patch.object(ironbar, "BOTS", ()):  # a mode without them
                self.assertEqual(bool(self.a.strikes.known(IRON_BAR)), not offline)

    def test_both_buttons_look_for_opponents(self):
        self.a.crew.guests, self.a.offline = [], False
        self.a.strikes.match(IRON_BAR, False)
        self.assertTrue(self.a.strikes.voting)

    def test_who_is_alone_goes_on_looking(self):
        with patch.object(ironbar, "BOTS", ()):
            self.assertEqual(matches.Party(self.a.strikes, [IRON_BAR]).wait(), math.inf)
        party = matches.Party(self.a.strikes, [IRON_BAR])
        self.assertLess(party.wait(), 60)  # then come bots
        party.members.append(self.players[1].strikes)
        self.a.offline = False
        self.assertLess(party.wait(), 60)

    def arsenal(self, place):
        self.other(1100603, place)
        self.go(15)
        return self.match.rules

    def test_arsenal_maps_and_weapons(self):
        self.assertEqual(set(ironbar.maps(1100603)), {400122, 400222})
        self.assertEqual(matches.size(1100603), 12)
        rules = self.arsenal(400122)
        self.assertEqual(self.match.game.wins, 80)
        self.assertEqual(len(rules.stations), 4)
        self.assertEqual({s.form for s in rules.stations}, {"10038", "10039"})
        self.assertTrue(all(s.eid is None for s in rules.stations))
        for one in self.players:
            self.assertEqual(one.ammo["kinetic"][1], "pvp1000")
            self.assertIn(210010, one.abilities.known["SkillLite_skillData"])  # its own shot (WeaponData.weaponSkillLiteID): else the fire button does nothing
            self.assertEqual(one.abilities.known["Slot_slotData"][0]["skillID"], 210010)
        self.go(25)
        station = next(s for s in rules.stations if s.eid)
        who = self.players[1]
        who.position = station.spot
        eid = station.eid
        self.assertTrue(who.strikes.use(eid))
        self.assertEqual(who.ammo[strikes.HAND][1], "pvp1002")
        self.a.position = station.spot
        self.assertFalse(rules.take(self.a, eid))
        who.combat.dead = True
        self.go(0.2)
        self.assertNotIn(who, rules.held)
        self.assertEqual(who.slot, "kinetic")
        self.go(31)
        self.assertIsNotNone(station.eid)
        self.assertTrue(all(s.eid for s in rules.stations))

    def test_arsenal_cannon_and_core(self):
        rules = self.arsenal(400222)
        self.go(60)
        red, blue = (team[0] for team in self.match.team.values())
        p = red.others.pvp
        red.cs_Weapon__OnSetWeapon(None, "energy")
        self.assertEqual(red.slot, "kinetic")
        self.assertTrue(p.hit(blue.avatar_id, {}, True, None))
        self.assertLess(blue.combat.life["shield"], blue.combat.full["shield"])
        core = next(s for s in rules.stations if s.form == "10039")
        red.position = core.spot
        red.arrived = False
        self.assertFalse(rules.take(red, core.eid))
        red.arrived = True
        self.assertTrue(rules.take(red, core.eid))
        self.assertEqual(red.ammo[strikes.HAND][1:], ["pvp1003", 1, 0])
        self.assertTrue(p.hit(blue.avatar_id, {}, True, None))
        self.assertEqual(self.match.game.points[p.camp], 1)
        red.cs_SuperAbility__OnExitTransform(None)
        self.assertNotIn(strikes.HAND, red.ammo)

    def test_arsenal_two_players_at_one_station(self):
        rules = self.arsenal(400222)
        self.go(30)
        station = next(s for s in rules.stations if s.eid)
        first, other = self.players[:2]
        first.position = other.position = station.spot
        eid = station.eid
        with patch.object(self.match.session, "set_props", wraps=self.match.session.set_props) as told:
            self.assertTrue(rules.take(first, eid))
        self.assertTrue(any(call.args[0] == eid and call.args[1].get("visible") is False for call in told.call_args_list))  # it does not float there any more
        self.assertFalse(rules.take(other, eid))
        self.go(29)
        self.assertIsNone(station.eid)
        self.go(2)
        self.assertIsNotNone(station.eid)
        self.assertFalse(rules.take(first, station.eid))
        self.assertTrue(rules.take(other, station.eid))
        self.assertEqual(len(rules.held), 2)
        other.others.pvp.leave()
        self.assertNotIn(other, rules.held)
        self.assertIn(first, rules.held)
        self.assertEqual(other.ammo["kinetic"][1], "aw16t01")

    def test_arsenal_leave_and_finish(self):
        old = self.a.ammo
        rules = self.arsenal(400222)
        self.go(60)
        self.assertEqual({s.form for s in rules.stations}, {"10037", "10039"})
        station = next(s for s in rules.stations if s.form == "10037")
        self.a.position = (9999, 0, 0)
        self.assertFalse(rules.take(self.a, station.eid))
        self.a.position = station.spot
        self.assertTrue(rules.take(self.a, station.eid))
        self.a.ammo[strikes.HAND][2] = 0
        self.go(0.2)
        self.assertIn(self.a, rules.held)
        self.go(1.1)
        self.assertNotIn(self.a, rules.held)
        guest = self.players[1]
        guest.others.pvp.leave()
        self.assertEqual(guest.ammo["kinetic"][1], "aw16t01")
        self.assertNotIn(210010, guest.abilities.known["SkillLite_skillData"])
        self.assertNotIn(guest, rules.original)
        self.match.finish()
        self.assertIs(self.a.ammo, old)
        self.assertFalse(rules.original)

    def test_the_beginning(self):
        self.begin()
        self.assertEqual((len(self.red), len(self.blue)), (2, 2))
        self.assertEqual({one.others.pvp.camp for one in self.red}, {101})
        self.assertGreater(math.dist(self.red[0].position, self.blue[0].position), 60.0)
        self.assertEqual([self.a.props[eid]["name"] for eid in self.match.points.values()], ["A", "B", "C"])
        self.assertEqual(self.a.props[b"data"]["camp2Score"], {101: 0, 102: 0})
        self.assertGreater(self.a.props[b"data"]["endTime"], time.time() + 290)

    def test_a_zone_is_taken(self):
        self.begin()
        key, (_, spot) = next(iter(ironbar.zones(400201).items()))
        self.red[0].position = tuple(spot)
        self.go(9)
        zone = self.a.props[self.match.points[key]]
        self.assertEqual((zone["occupyCamp"], zone["statusCode"], zone["list"]), (101, 4, [self.red[0].avatar_id.decode()]))
        self.assertEqual(self.a.props[b"data"]["camp2Score"], {101: 1, 102: 0})

    def test_somebody_is_shot(self):
        self.begin()
        shooter, victim = self.red[0], self.blue[0]
        self.now += 5
        victim.others.pvp.hurt(shooter, 5000.0, "aw16t01", True)
        self.assertTrue(victim.combat.dead)
        self.assertEqual(self.match.game.points, {101: 1, 102: 0})
        self.assertEqual([name for name, *_ in self.blue[1].calls].count("Dungeon.SyncKillInfo"), 1)
        self.assertIn(victim.combat.back[0], [spot for spot, _ in ironbar.births(400201)])
        self.assertGreater(math.dist(victim.combat.back[0], shooter.position), ironbar.SAFE)

    def test_a_team_leaves(self):
        self.begin()
        self.assertIn(self.a, self.red)
        for one in self.blue:
            self.assertFalse(self.match.over)
            one.others.pvp.leave()
            self.a.crew.guests.remove(one)
            self.go(ironbar.GONE - 1)
        self.go(2)
        self.assertTrue(self.match.over)
        self.assertEqual(self.a.props[b"data"]["camp2Score"], {101: 100, 102: 0})
        self.assertEqual([[call[0] for call in one.calls].count("Dungeon.Succeed") for one in (*self.red, *self.blue)], [1, 1, 0, 0])

    def test_no_word_from_a_team(self):
        self.begin()
        key, (_, spot) = next(iter(ironbar.zones(400201).items()))
        self.silent = list(self.blue)
        self.go(ironbar.others.SILENT + 1)
        self.blue[0].position = tuple(spot)
        self.go(ironbar.GONE - 2)
        self.assertEqual((self.match.over, self.match.game.points[102]), (False, 0))  # he takes no zone
        self.go(3)
        self.assertEqual((self.match.over, self.match.game.points), (True, {101: 100, 102: 0}))
        self.assertIn("Dungeon.Succeed", [call[0] for call in self.blue[0].calls])  # he may come back

    def test_the_end(self):
        self.begin()
        self.now += 5
        self.match.game.points[102] = 99
        self.red[0].others.pvp.hurt(self.blue[0], 5000.0, "aw16t01", False)
        for one in self.players:
            result = next(call[1] for call in one.calls if call[0] == "Dungeon.Succeed")
            self.assertAlmostEqual(result["finishTime"], time.time(), delta=60)  # the board counts down from it
            self.assertEqual((result["allScore"], result["winnerCamp"]), ({101: 0, 102: 100}, 102))
            self.assertEqual(len(result["mvp"]), 2)  # the best of each team
            self.assertIn(self.blue[0].avatar_id.decode(), result["mvp"])
            self.assertEqual(len(result["avatarInfo"]), 4)
            self.assertEqual({info["weapons"]["gun"]["weaponID"] for info in result["avatarInfo"].values()}, {"aw16t01"})
        self.assertFalse(self.blue[0].others.pvp.hurt(self.red[1], 5000.0, "aw16t01", False))  # nobody dies any more
        self.go(400)
        self.assertEqual([call[0] for call in self.a.calls].count("Dungeon.Succeed"), 1)

    def test_ammunition(self):
        self.a.equipped = {"kinetic": ("one", "aw01c02"), "energy": ("two", "aw13c02")}
        self.begin()
        (small, _), (big, usual) = (prologue.magazine(weapon) for _, weapon in self.a.equipped.values())
        self.assertEqual([gun[2:] for gun in self.a.ammo.values()], [[small, pvp.ENDLESS], [big, 0]])
        self.a.ammo["kinetic"][2:] = 1, 980
        type(self.a).show_ammo(self.a, "kinetic")
        self.assertEqual(self.a.ammo["kinetic"][3], pvp.ENDLESS)
        self.a.more_ammo(pvp.HEAVY)
        self.assertEqual(self.a.ammo["energy"][2:], [big, big])
        self.a.others.pvp.leave()
        self.a.arm()
        self.assertEqual(self.a.ammo["energy"][2:], [big, usual])

    def test_heavy_ammunition_is_shared(self):
        self.begin()
        box, now, got = self.match.depot, [time.time()], []
        for one in self.players:
            one.more_ammo = lambda kind, one=one: got.append((one, kind))
            one.position = box.spot
        a, c = self.red
        with patch.object(ironbar.time, "time", lambda: now[0]):
            a.cs_AchieveHeavyBullet(box.eid)
            self.assertEqual(got, [])  # not there yet
            now[0] += 61
            for one in a, c, a:
                one.cs_AchieveHeavyBullet(box.eid)
            self.blue[0].position = (0.0, 0.0, 0.0)
            self.blue[0].cs_AchieveHeavyBullet(box.eid)  # too far away
            self.assertEqual(got, [(a, 3), (c, 3)])
            now[0] += 11
            box.tick()
            self.blue[1].cs_AchieveHeavyBullet(box.eid)  # too late
            now[0] += 121
            self.blue[1].cs_AchieveHeavyBullet(box.eid)
        self.assertEqual(got[2:], [(self.blue[1], 3)])

    def test_nobody_is_hurt_before_it_begins(self):
        self.bar.begin(b"data")
        self.match = self.bar.match
        victim, by = self.match.team[102][0], self.match.team[101][0]
        victim.combat.life = {"hp": 250.0, "shield": 500.0}
        self.assertFalse(victim.others.pvp.hurt(by, 5000.0, "aw16t01", False))
        self.assertTrue(self.match.feed.first)
        self.go(ironbar.ready(self.players[0].dungeon) + 0.2)
        self.assertTrue(victim.others.pvp.hurt(by, 5000.0, "aw16t01", False))

    def test_a_fall_ends_a_streak(self):
        self.begin()
        feed = self.match.feed
        feed.row[self.a], feed.hurts[self.a] = 5, {self.blue[0]: self.now}
        self.a.combat.dead = True
        self.go(0.2)
        self.assertEqual((feed.row[self.a], self.a in feed.hurts), (0, False))

    def test_medals_assists_and_streaks(self):
        self.begin()
        (a, c), (b, d) = self.red, self.blue
        b.others.pvp.hurt(c, 10.0, "aw16t01", False)
        b.others.pvp.hurt(a, 5000.0, "aw16t01", True)
        mine = [call[1] for call in a.calls if call[0] == "Dungeon.SyncMyKillInfo"]
        helped = [call[1] for call in c.calls if call[0] == "Dungeon.SyncMyKillInfo"]
        self.assertEqual([(len(mine), mine[0]["point"], mine[0]["firstKill"], mine[0]["killerID"])], [(1, 1, True, a.avatar_id.decode())])
        self.assertEqual([(info["point"], info["killerID"]) for info in helped], [(0, a.avatar_id.decode())])
        self.assertEqual([self.match.person(one)["assistNum"] for one in (a, c)], [0, 1])
        for _ in range(2):
            self.match.killed(d, a, "aw16t01", False)
        for one in self.players:
            self.assertEqual([call[1]["killNum"] for call in one.calls if call[0] == "Dungeon.SyncKeepKillInfo"], [3])
        self.match.killed(a, b, "aw16t01", False)
        self.assertEqual([call[0] for call in b.calls if "Kill" in call[0] or "Revenge" in call[0]][-3:],
                         ["Dungeon.SyncKillInfo", "Dungeon.SyncMyKillInfo", "Dungeon.SyncRevengeInfo"])

    def prizes(self, one):
        return [call[1:] for call in one.calls if call[0] == "prize"]

    def test_a_match_is_not_started_again_while_it_runs(self):
        """Whoever is losing could begin anew, and take the opponents along."""
        self.other(IRON_BAR, 400201)
        strikes = self.a.strikes
        strikes.plan = None
        self.a.cs_Gameplay__TryExitDungeon(None, True)
        self.assertIsNone(strikes.plan)
        self.match.finish()
        self.a.cs_Gameplay__TryPlayAgain(None)
        self.assertIsNotNone(strikes.plan)

    def test_prizes(self):
        for points, wanted in ({101: 5, 102: 3}, ["PvP_Win", "PvP_Lose"]), ({101: 4, 102: 4}, ["PvP_Tie", "PvP_Tie"]):
            for one in self.players:
                one.calls.clear()
            self.begin()
            self.match.game.points = points
            self.go(340)
            for team, reward in zip((self.red, self.blue), wanted):
                self.assertEqual([self.prizes(one) for one in team], [[(IRON_BAR, reward)]] * 2)
        names = [call[0] for call in self.a.calls]
        self.assertLess(names.index("prize"), names.index("Dungeon.Succeed"))  # the board lists it

    def test_no_prizes_where_the_tables_have_none(self):
        self.other(CLASH, 400102)
        self.go(340)
        self.assertEqual((self.match.over, self.prizes(self.a)), (True, []))

    def test_the_client_hears_only_once_that_it_is_over(self):
        self.begin()
        self.now += 5
        with patch.object(self.a.strikes, "state") as state:
            self.match.game.points[102] = 99
            self.red[1].others.pvp.hurt(self.blue[0], 5000.0, "aw16t01", False)
            self.a.strikes.over_and_out()
            state.assert_called_once_with(0, strikes.IDLE)
            self.a.strikes.over, self.a.strikes.gameplay = False, IRON_BAR  # somebody who leaves before the end
            self.a.strikes.over_and_out()
            self.assertEqual(state.call_count, 2)


if __name__ == "__main__":
    unittest.main()
