"""Exercise solo launch and settlement with local tables and levels. Run python -I tools/test_activity_routes.py.

Teleport, client messages, inventory and combat are simulated. The test checks server transitions, not level traversal.
"""
import asyncio
import itertools
import math
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import activities
import breakin
import matches
import menace
import missions
import lasting
import nine
import duels
import fishing
import handbook
import hunt
import publicevents
import races
import frontlines
import strikes


def player():
    session = simfight.session()
    session.log, session.entity_call = Mock(), Mock()
    session.rewards.won, session.rewards.give = Mock(), Mock()
    session.characters.equips[session.characters.role] = {}
    session.arrived = session.settled = True
    session.space_id, session.in_space = "haven", {}

    def enter(dungeon, place=None, **opts):
        session.entry = opts
        session.begin_mission(dungeon)
        session.dungeon = dungeon
        session.spaceno = strikes.combat.table("DungeonData")[str(dungeon)]["spaceno"]
        session.space_id, session.in_space = "inside", {}
        session.strikes.leave()
        session.trove.leave()
        session.position, session.yaw = place or missions.begin(dungeon) or ((0, 0, 0), 0)

    ids = itertools.count()  # removing a helper must not reuse a live enemy's ID in the next round

    def create(kind, props, pos, *args, **kwargs):
        eid = str(next(ids)).encode()
        session.in_space[eid] = kind, props
        return eid

    session.create_in_space, session.enter_dungeon = create, enter
    return session


class Routes(unittest.TestCase):
    def test_solo_routes(self):
        entries = list(activities.routes(player()))
        if not entries:
            self.skipTest("No matching activity tables and levels. Run Prepare.")
        for number, name, place in entries:
            with self.subTest(number=number, name=name, place=place):
                rule = strikes.rules(number)
                if name == "Shadowshaper Duels":
                    for key, (pin, level, _) in duels.opponents().items():
                        with self.subTest(opponent=key):
                            self.duel(number, key, pin, level)
                elif name == "Fishing":
                    for pond in fishing.landings():
                        with self.subTest(pond=pond):
                            self.pond(number, pond)
                elif name == "Front Lines":
                    self.front(number)
                elif rule.get("gameplayType") == strikes.cordon.TYPE:
                    for level in strikes.cordon.stages(number):
                        with self.subTest(level=level):
                            self.cordon(number, level)
                elif rule.get("gameplayType") == publicevents.TYPE:
                    self.flag(number)
                elif name == "Shifting Gates tutorial":
                    self.trove_tutorial(number)
                elif rule.get("gameplayType") == 22:
                    for track in player().race.tracks(number):
                        with self.subTest(track=track):
                            self.race(number, track)
                elif name == "Character practice":
                    self.character_practice(number)
                elif not rule and number == strikes.training.SPACE:
                    self.range_visit(number)
                elif not rule and number in strikes.bootcamp.dungeons():
                    self.lesson(number)
                elif rule.get("gamePlayList") or rule.get("gamePlayListRotate"):
                    self.playlist(number)
                else:
                    self.run_activity(number)

    def duel(self, number, key, pin, level):
        with patch.dict(os.environ, {"DRGATE_ACTIVITY": f"{number}/{key}"}):
            session = player()
        session.enter_space = Mock()
        session.conditions.waiting = {strikes.rules(number)["conditionID"]: {}}
        session.strikes.tick(0)
        session.enter_space.assert_not_called()
        session.conditions.waiting.clear()
        if level > 1:
            session.strikes.requested, session.strikes.selection = number, key
            session.strikes.tick(1)
            session.enter_space.assert_not_called()
        session.duels.saved["level"] = level
        session.strikes.requested, session.strikes.selection = number, key
        session.strikes.tick(2)
        session.enter_space.assert_called_once()
        session.spaceno, session.position, session.yaw = session.enter_space.call_args.args
        session.people = set()
        session.create_in_space = Mock(side_effect=session.create_in_space)
        session.show_people()
        eid = next(e for e, (_, place) in session.duels.people.items() if place == pin)
        position = session.create_in_space.call_args_list[int(eid)].args[2]
        self.assertAlmostEqual(math.dist(position, session.position), 1.5)
        self.assertIsNone(session.duels.game)
        session.duels.start(eid, 1)
        self.assertEqual(session.duels.against, (pin, 1))

    def test_duel_teacher_and_unknown_opponent(self):
        if not duels.opponents():
            self.skipTest("No standing opponents")
        session = player()
        session.enter_space = Mock()
        session.conditions.waiting = {}
        session.strikes.requested, session.strikes.selection = duels.GAMEPLAY, 999999
        session.strikes.tick(0)
        session.enter_space.assert_not_called()
        session.strikes.requested = duels.GAMEPLAY
        session.strikes.tick(1)
        teacher = next(place for pin, _, place in duels.opponents().values() if f"{pin}_1" == duels.TEACHER)
        session.enter_space.assert_called_once_with(*teacher)

    def pond(self, number, pond):
        with patch.dict(os.environ, {"DRGATE_ACTIVITY": f"{number}/{pond}"}):
            session = player()
        session.enter_space, session.set_props = Mock(), Mock()
        session.conditions.waiting = {fishing.landings()[pond][1]["unlockCondition"]: {}}
        session.strikes.tick(0)
        session.enter_space.assert_not_called()
        session.conditions.waiting.clear()
        session.strikes.requested, session.strikes.selection = number, pond
        session.strikes.tick(1)
        session.strikes.tick(2)
        session.enter_space.assert_called_once()
        session.spaceno, session.position, _ = session.enter_space.call_args.args
        session.fishing.told = True
        session.fishing.arrive()
        session.fishing.tick(2)
        self.assertEqual(session.fishing.ponds[session.fishing.pond], pond)

    def front(self, number):
        with patch.dict(os.environ, {"DRGATE_ACTIVITY": str(number)}):
            session = player()
        session.enter_space, session.set_props = Mock(), Mock()
        session.conditions.waiting = {frontlines.UNLOCKED: {}}
        session.strikes.tick(0)
        session.enter_space.assert_not_called()
        self.assertIsNone(session.frontlines.opening)
        session.conditions.waiting.clear()
        session.strikes.requested = number
        session.strikes.tick(1)
        session.spaceno, session.position, _ = session.enter_space.call_args.args
        session.filled = session.space_id
        session.frontlines.arrive()
        self.assertIsNone(session.frontlines.opening)
        self.assertEqual(session.frontlines.number, number)
        self.assertEqual(session.frontlines.progress, 0)
        self.assertFalse(session.frontlines.boss)
        session.frontlines.tick(1)
        self.assertTrue(session.frontlines.joined)

    def flag(self, number):
        with patch.dict(os.environ, {"DRGATE_ACTIVITY": str(number)}):
            session = player()
        row = publicevents.destination(number)
        session.enter_space = Mock()
        session.conditions.waiting = {publicevents.UNLOCKED: {}}
        session.strikes.tick(0)
        session.enter_space.assert_not_called()
        self.assertIsNone(session.strikes.requested)
        session.conditions.waiting.clear()
        session.strikes.requested = number
        session.strikes.tick(1)
        session.strikes.tick(2)
        session.enter_space.assert_called_once_with(row["bubbleID"], row["pos"], 0.0)
        session.spaceno, session.position, _ = session.enter_space.call_args.args
        session.set_props = Mock()
        session.publicevents.arrive()
        self.assertEqual(session.publicevents.row["gameplayID"], number)
        self.assertIn(session.publicevents.eid, session.in_space)
        self.assertEqual(session.publicevents.state, publicevents.NOT_ACTIVE)
        session.publicevents.leave()

    def cordon(self, number, level):
        with patch.dict(os.environ, {"DRGATE_ACTIVITY": f"{number}/{level}"}):
            session = player()
        tower = strikes.cordon.tower_of(number)
        run = session.strikes
        state = session.cordon.state()
        state["towers"][str(tower)]["open"] = level
        run.tick(0)
        self.assertIsNone(run.selection)
        list(run.plan)
        self.assertEqual(session.cordon.wish, (tower, level))
        self.assertGreaterEqual(session.cordon.whole(), strikes.cordon.grades(tower, level)[0])
        self.assertFalse(any(any(ids) for ids in state["modifiers"][str(tower)].values()))
        self.assertEqual(session.in_space[run.data][1]["realmLevel"][session.avatar_id.decode()], level)
        run.arrive()
        self.assertEqual(session.dungeon, strikes.cordon.dungeon(number))
        run.begin()
        if session.story and all("go" in step or "fight" in step for step in session.story):
            asyncio.run(self.clear_course(session))
            self.assertTrue(run.done)
        else:
            self.assertTrue(session.cordon.won())
        self.assertEqual(state["towers"][str(tower)]["passed"], level)
        self.assertGreater(session.cordon.score, 0)

    def test_cordon_stage_limits(self):
        cordon = strikes.cordon
        if not cordon.stages(1700103):
            self.skipTest("No Cordon stage data")
        session = player()
        state = session.cordon.state()["towers"]["1"]
        state["open"] = 5
        self.assertFalse(session.cordon.solo(1700103, 6))
        self.assertFalse(session.cordon.solo(1700103, 4))
        self.assertTrue(session.cordon.solo(1700103, None))
        self.assertEqual(session.cordon.wish, (1, 5))
        state["open"] = 14
        self.assertTrue(session.cordon.solo(1700106, 14))
        self.assertEqual(session.cordon.wish, (1, 14))
        self.assertFalse(session.cordon.solo(1700205, 11))

    def race(self, number, track):
        with patch.dict(os.environ, {"DRGATE_ACTIVITY": f"{number}/{track}"}):
            session = player()
        run, race = session.strikes, session.race
        session.handbook.state().update(level=18, ready=[], claimed=[])
        session.handbook.told = {120161: 0}
        self.assertTrue(handbook.possible(120161))
        run.tick(0)
        self.assertIsNone(run.selection)
        for _ in range(10):
            if next(run.plan, None) is None:
                break
            race.ready = True
        self.assertEqual(session.dungeon, track)
        race.arrive()
        race.loaded = 100
        for _ in range(20):
            if next(race.plan, None) is None:
                break
            if race.since and not race.first:
                race.since -= 100
                self.assertEqual(len(race.racers), 6)
                self.assertTrue(race.points)
                if track == 340501:
                    with patch.object(session, "set_attr"), patch.object(session, "remove_entity"):
                        self.winter(session)
                else:
                    self.assertFalse(race.mines)
                    self.assertFalse(race.snow)
                for racer in race.racers.values():
                    for i in range(race.rule("totalCircle") * len(race.points) + 1):
                        race.passes(racer, i % len(race.points))
                    self.assertGreater(racer.seconds, 0)
        self.assertIn(str(track), session.avatar["tracks"])
        self.assertEqual(session.handbook.state()["ready"], [120161])
        session.rewards.give.assert_called_once()
        self.assertTrue(any(c.args[0] == "Dungeon.Succeed" for c in session.entity_call.call_args_list))

    def winter(self, session):
        race = session.race
        self.assertEqual(len(race.mines), 5)
        eid, place = next(iter(race.mines.items()))
        session.position = place
        race.stage = races.COUNTDOWN
        race.hazards(0)
        self.assertFalse(race.effects)
        race.stage = races.RACING
        session.position = tuple(x + 100 for x in place)
        race.hazards(0)
        self.assertFalse(race.effects)
        session.position = place
        with patch.object(races.time, "monotonic", return_value=10):
            race.boost(None)
            race.hazards(10)
            race.hazards(10)
        self.assertNotIn(eid, race.mines)
        self.assertEqual(len(race.effects), 2)
        speed = session.set_attr.call_args.args[1]
        self.assertEqual(session.set_attr.call_args.args[2], races.MINE_SLOW)
        race.until = float("inf")
        race.tick(10 + races.BOOST_SECONDS)
        self.assertEqual(len(race.effects), 1)
        race.tick(10 + races.MINE_SECONDS)
        self.assertFalse(race.effects)
        session.set_attr.assert_any_call(session.avatar_id, speed, None)
        session.remove_entity.assert_called_once_with(eid)
        session.position = race.places[0][0]
        race.tick(10 + races.REFILL)
        self.assertEqual(len(race.mines), 5)
        self.assertEqual(len(race.snow), 10)
        player = race.racers[session.avatar_id]
        bots = [bot for bot in race.racers.values() if bot.level is not None]
        key, (session.position, kind) = next(iter(race.snow.items()))
        bot = bots[0]
        race.configure(bot, True, 1)
        race.stage = races.COUNTDOWN
        race.hazards(50)
        self.assertIn(key, race.snow)
        race.stage = races.RACING
        race.hazards(51)
        race.hazards(51)
        self.assertNotIn(key, race.snow)
        race.pick_snow(key, 51)  # a late pickup message must not count twice
        session.entity_call.assert_any_call("AddNosPercentInRace", unittest.mock.ANY, "pickBottle", eid=session.avatar_id)
        self.assertEqual(player.hits[kind], 1)
        session.entity_call.assert_any_call("ForwardRPC", bot.eid.decode(), "Vehicle.ChangeVehicleConfig",
                                            [races.SLOW + 3 * bot.level, 1], eid=session.avatar_id)
        race.configure(bot, True, 2)
        self.assertEqual(race.info(player)[f"itemHitCnt{kind}"], 1)
        path = race.slowed[bots[0].eid]
        factor, duration = races.SNOW_HITS[kind]
        session.set_attr.assert_any_call(bots[0].eid, path, factor)
        race.throw(races.STUN, 51)
        self.assertEqual(set(race.slowed), {bots[0].eid, bots[1].eid})
        race.tick(51 + duration)
        self.assertFalse(race.slowed)
        session.set_attr.assert_any_call(bots[0].eid, path, None)
        session.entity_call.assert_any_call("ForwardRPC", bot.eid.decode(), "Vehicle.ChangeVehicleConfig",
                                            [races.FAST + 3 * bot.level, 2], eid=session.avatar_id)
        race.snowballs(1)
        self.assertEqual(len(race.snow), 13)
        race.throw(races.FREEZE, 60)
        race.clear_speed()
        self.assertFalse(race.slowed)
        race.until = 0

    def test_sparrow_speed_cleanup(self):
        for leave in (True, False):
            with self.subTest(leave=leave):
                session = player()
                session.set_attr = Mock()
                race = session.race
                race.mine, race.data = b"sparrow", b"race"
                race.speed(races.MINE_BUFF, races.MINE_SLOW, races.MINE_SECONDS)
                path = session.set_attr.call_args.args[1]
                if leave:
                    race.leave()
                else:
                    race.go_to(races.EVERYBODY)
                self.assertFalse(race.effects)
                session.set_attr.assert_any_call(session.avatar_id, path, None)

    def test_sparrow_timeout_and_podium(self):
        for number in (2200101, 2200201, 2200301):
            for place in (None, 1, 3, 4):
                with self.subTest(number=number, place=place):
                    session = player()
                    race = session.race
                    tracks = race.tracks(number)
                    if not tracks:
                        self.skipTest("Prepare the Sparrow tracks")
                    session.strikes.gameplay = number
                    session.dungeon = tracks[0]
                    session.season.won = Mock()
                    race.arrive()
                    race.data = b"race"
                    me = race.racers[session.avatar_id]
                    me.at = 5  # ahead of every unfinished bot
                    if place:
                        me.seconds = 110.0
                        for bot in [r for r in race.racers.values() if r is not me][:place - 1]:
                            bot.seconds = 100.0
                    race.won(number, me)
                    kind = "win" if place and place <= 3 else "lose"
                    prize = strikes.combat.table("GameplayRewardData")[str(number)]["Normal"][kind]["rewardID"]
                    session.rewards.give.assert_called_once_with(prize)
                    self.assertEqual(session.season.won.call_args.kwargs.get("sparrowRacingRank"), place)
                    self.assertEqual(str(tracks[0]) in session.avatar.get("tracks", {}), bool(place))
                    self.assertEqual(session.avatar["finished"][str(number)], 1)

    def test_sparrow_late_checkpoint(self):
        race = player().race
        me = races.Racer(b"me", "Player", "h104", 0, 6000014, "v1011")
        race.stage, race.end, race.points = races.RACING, 300.0, dict.fromkeys(range(10))
        race.note = Mock()
        me.at, me.laps = 9, race.rule("totalCircle") - 1
        with patch.object(races.time, "time", return_value=301.0):
            race.passes(me, 0)
        with patch.object(races.time, "time", return_value=299.0):
            for invalid in (-10, 10, False, None):
                race.passes(me, invalid)
        race.note.assert_not_called()
        self.assertEqual((me.at, me.seconds), (9, 0.0))

    def test_fishing_default_and_missing_pond(self):
        if 1 not in fishing.landings():
            self.skipTest("No Haven pond")
        for suffix in ("", "/999", "/0", "/bad"):
            with self.subTest(suffix=suffix), patch.dict(os.environ, {"DRGATE_ACTIVITY": str(fishing.ACTIVITY) + suffix}):
                session = player()
                session.enter_space = Mock()
                session.conditions.waiting = {}
                session.strikes.tick(0)
                if suffix:
                    session.enter_space.assert_not_called()
                else:
                    self.assertEqual(session.enter_space.call_args.args[0], strikes.HAVEN)

    def test_wrong_track_stays_in_haven(self):
        for value in ("2200101/340501", "2200101/", "2200101/x", "4500101/340201"):
            with self.subTest(value=value), patch.dict(os.environ, {"DRGATE_ACTIVITY": value}):
                session = player()
                session.strikes.tick(0)
                self.assertIsNone(session.strikes.plan)
                self.assertIsNone(session.dungeon)

    def test_locked_lesson_stays_in_haven(self):
        session = player()
        lesson = next((d for d, row in strikes.bootcamp.lessons().items() if row.get("unlockCond")), None)
        if not lesson:
            self.skipTest("No locked lesson in the prepared tables")
        session.strikes.requested = lesson
        session.conditions = Mock()
        session.conditions.locks.why.return_value = None
        session.conditions.locks.on = True
        session.conditions.unlocked.return_value = False
        session.strikes.tick(0)
        session.conditions.unlocked.assert_called_once_with(strikes.bootcamp.lessons()[lesson]["unlockCond"])
        self.assertIsNone(session.dungeon)

    def range_visit(self, number):
        session = player()
        session.enter_space = Mock()
        session.strikes.requested = number
        session.strikes.tick(0)
        self.assertEqual(session.enter_space.call_args.args[0], strikes.training.SPACE)
        self.assertEqual(session.enter_space.call_args.args[-1]["exitSpaceNo"], strikes.HAVEN)
        self.assertEqual(session.handbook.count(120138), 0)
        session.spaceno = strikes.training.SPACE
        session.training.arrive()
        self.assertTrue(session.training.data)
        self.assertEqual(session.handbook.count(120138), 1)

    def character_practice(self, number):
        with patch.dict(os.environ, {"DRGATE_ACTIVITY": str(number)}):
            session = player()
        session.strikes.tick(0)
        self.assertEqual(session.mission, number)
        self.assertTrue(session.practice)
        self.assertEqual(session.position, next(step["back"][0] for step in session.story if "back" in step))
        session.quests.won = Mock()
        asyncio.run(self.clear_course(session))
        session.enter_space = Mock()
        session.leave_mission()
        session.enter_space.assert_called_once()
        session.quests.won.assert_not_called()
        session.begin_mission(number)  # ordinary quest travel to the same space
        self.assertFalse(session.practice)
        self.assertIsNone(session.mission)

    def test_missing_character_practice(self):
        session = player()
        session.strikes.requested = 602404
        with patch.object(missions, "names", return_value=["other"]):
            session.strikes.tick(0)
        self.assertFalse(session.dungeon)
        self.assertIsNone(session.next_practice)

    def lesson(self, number):
        session = player()
        session.strikes.requested = number
        session.strikes.tick(0)
        self.assertEqual(session.mission, number)
        self.assertTrue(session.story)
        self.assertEqual(session.position, session.story[0]["back"][0])
        self.assertIsNone(session.strikes.gameplay)
        asyncio.run(self.clear_course(session))
        session.enter_space = Mock()
        session.leave_mission()
        self.assertIn(number, session.avatar["lessons"])
        session.enter_space.assert_called_once()

    def playlist(self, number):
        session = player()
        run = session.strikes
        choices = run.solo_choices(number)
        self.assertTrue(choices)
        if strikes.rules(number).get("gamePlayListRotate"):
            self.assertEqual(choices, [strikes.rotation(strikes.rewards.today())[number]])
        run.requested = number
        with patch.object(session.conditions.locks, "why", side_effect=lambda n: n != number):
            run.tick(0)
        self.assertIsNone(run.plan)
        self.assertIsNone(session.dungeon)
        run.requested = number
        with patch.object(session.conditions.locks, "why", return_value=None):
            run.tick(0)
        list(run.plan)
        self.assertIn(run.gameplay, choices)
        self.assertEqual(session.dungeon, strikes.course(run.gameplay))
        run.arrive()
        self.assertTrue(run.data)
        session.enter_space = Mock()
        run.exit()
        self.assertEqual(session.enter_space.call_args.args[0], strikes.HAVEN)

    def test_pack_hunt(self):
        points = strikes.combat.table("GuildTreasurePointData")
        available = {n for n, _, _ in activities.routes(player())}
        if not points or not available.intersection(hunt.FIGHTS):
            self.skipTest("Prepare Guild Treasure routes and points.")
        for number, point in hunt.FIGHTS.items():
            if number not in available:
                continue
            with self.subTest(gameplay=number):
                self.assertEqual(points[str(point)]["gamePlayId"], number)
                clan = {"id": "local", "members": {"1": {}}}
                board = hunt.look(clan)
                cell = next(c for c, n in board["points"].items() if n == point)
                board["explored"][cell] = {"who": 1, "time": 0}
                self.run_activity(number, clan)
                self.assertTrue(hunt.passed(board, cell))
                self.assertEqual(len(board["used"]), 1)

    def run_activity(self, number, clan=None):
        with patch.dict(os.environ, {"DRGATE_ACTIVITY": str(number)}):
            session = player()
        if clan:
            session.clan.state = lambda: clan
            session.clan.tell_all = Mock()
        run = session.strikes
        session.settled = False
        run.tick(0)
        self.assertEqual(run.requested, number)
        session.settled = True
        run.tick(0)
        self.assertIsNone(run.requested)
        kind = strikes.rules(number).get("gameplayType")
        if kind in missions.KINDS or kind in missions.EVENTS or not strikes.rules(number):
            if kind in missions.KINDS:
                self.assertEqual(session.mission, strikes.solo_mission(number))
            else:
                self.assertEqual(session.mission, next(strikes.event_maps(number)) if kind else number)
                self.assertTrue(any(step.get("enemies") for step in session.story))
                self.assertNotIn("matchData", session.entry)
                self.assertNotIn("isMatchEnter", session.entry)
            self.assertTrue(session.story)
            self.assertIsNone(run.gameplay)
            self.assertIsNone(run.plan)
            if session.mission in missions.dungeons(missions.ARENAS):
                self.assertEqual(len(session.story), 10)
            if all("go" in step or "fight" in step for step in session.story):
                asyncio.run(self.clear_course(session))
            else:  # films, vehicles and other scripted actions require their own tests
                session.later = Mock()
                session.finish()
                self.assertEqual(session.later.call_args.args[-1], session.leave_mission)
            session.enter_space = Mock()
            session.leave_mission()
            session.enter_space.assert_called_once()
            session.rewards.won.assert_not_called()
            return
        self.assertIsNotNone(run.plan)
        list(run.plan)
        self.assertEqual(run.gameplay, number)
        self.assertTrue(session.dungeon)
        if session.nine.tower:
            self.rooms(session.nine)
        else:
            run.arrive()
            self.assertTrue(run.data)
            if run.game is session.bulwark:
                if number in strikes.bulwark.PRACTICE:
                    session.archive.learn, session.season.won = Mock(), Mock()
                    session.avatar.setdefault("finished", {}).pop(str(number), None)
                    session.avatar.setdefault("records", {}).pop(str(number), None)
                self.waves(session.bulwark, run.data)
                if number in strikes.bulwark.PRACTICE:
                    session.archive.learn.assert_not_called()
                    session.season.won.assert_not_called()
                    session.rewards.won.assert_not_called()
                    self.assertNotIn(str(number), session.avatar["finished"])
                    self.assertNotIn(str(number), session.avatar["records"])
            else:
                self.assertNotIn("matchData", session.entry)
                self.assertNotIn("isMatchEnter", session.entry)
                self.assertEqual(matches.size(number), 1)
                self.assertTrue(missions.begin(session.dungeon))
                entity = strikes.combat.table("DungeonData")[str(session.dungeon)]["dataEntity"]
                self.assertEqual(session.in_space[run.data][0], entity)
                self.assertTrue(any(step.get("enemies") for step in session.story))
                asyncio.run(self.clear_course(session))
                session.rewards.won.assert_not_called()
        self.assertEqual(sum(call.args[0] == "Dungeon.Succeed" for call in session.entity_call.call_args_list), 1)

        session.enter_space = Mock()
        session.rewards.left = Mock()
        run.exit()
        self.assertEqual(session.enter_space.call_args.args[0], strikes.HAVEN)
        self.assertIsNone(run.gameplay)
        self.assertIsNone(run.requested)

    def test_joins_on_arrival(self):
        session, guest = player(), player()
        run = session.strikes
        if not run.known(1040101):
            self.skipTest("Prepare raid")
        session.season.events.joined, guest.season.events.joined = Mock(), Mock()
        run.requested = 1040101
        run.tick(0)
        list(run.plan)
        session.season.events.joined.assert_not_called()
        guest.crew.host, guest.crew.waiting = session, []
        session.crew.guests = [guest]
        run.arrive()
        run.arrive()
        session.season.events.joined.assert_called_once_with(1040101)
        guest.season.events.joined.assert_not_called()
        guest.crew.arrived()
        guest.season.events.joined.assert_called_once_with(1040101)

    def test_earlier_expanse_towers(self):
        numbers = [2000291, 2000292, *range(2000201, 2000207)]
        if not all(nine.Nine.known(number) for number in numbers):
            self.skipTest("Prepare the earlier Expanse towers and levels")
        for number in numbers:
            with self.subTest(number=number):
                self.assertNotIn(str(number), nine.expanse())
                self.assertEqual(nine.height(number, 10), 0)
                self.assertEqual(len(nine.pools(number)), 10)
                self.run_activity(number)

    def test_expanse_entry(self):
        session = player()
        tower, number = session.nine, 2000501
        if not tower.known(number):
            self.skipTest("Prepare Expanse")
        session.strikes.gameplay = number
        session.season.events.joined = Mock()
        tower.begin(number)
        session.season.events.joined.assert_not_called()
        tower.arrive()
        tower.go(2)
        tower.arrive()
        tower.keep()
        tower.begin(number, again=True)
        tower.arrive()
        session.season.events.joined.assert_called_once_with(number)

    def chaos_hall(self, tower):
        for _ in range(2 * len(tower.rooms)):
            tower.arrive()
            if tower.credited:
                break
            if not tower.halt:
                tower.cleared()
            if tower.portal:
                tower.choose()
            if tower.choice:
                tower.select(next(iter(tower.choice)))
            self.assertTrue(tower.wait)
            tower.tick(tower.wait + 1)
        self.assertTrue(tower.credited and tower.halt)
        self.assertEqual(tower.level, len(tower.rooms) - 1)

    def test_chaos_hall_counts_once(self):
        session = player()
        tower, number = session.nine, 2000301
        if not tower.known(number):
            self.skipTest("Prepare Chaos")
        session.strikes.gameplay = number
        session.season.won, session.quests.won_strike = Mock(), Mock()
        self.assertTrue(handbook.possible(120073))
        self.assertTrue(handbook.possible(120142))
        tower.begin(number)
        for attempt in (1, 2):
            if attempt == 2:
                tower.once_more()
            self.chaos_hall(tower)
            self.assertEqual(session.handbook.count(120073), 1)
            self.assertEqual(session.handbook.count(120142), attempt)
            tower.keep()
            tower.begin(number, again=True)
            tower.arrive()
            self.assertEqual(session.avatar["finished"][str(number)], attempt)
            self.assertEqual(session.season.won.call_count, attempt)
            self.assertEqual(session.quests.won_strike.call_count, attempt)

    def test_order_chapter_and_medals(self):
        session = player()
        tower, number = session.nine, 2000108
        if not tower.known(number):
            self.skipTest("Prepare Order")
        session.strikes.gameplay = number
        session.season.won, session.quests.won_strike = Mock(), Mock()
        self.assertTrue(handbook.possible(120072))
        self.assertEqual(session.handbook.count(120072), 0)
        self.assertEqual(session.handbook.count(120145), 0)
        limits = sorted(nine.tower(number)["scoreTime"][:2])
        for seconds, score in ((max(limits) + 1, 0), (max(limits), 1), (min(limits), 2), (max(limits) + 1, 2)):
            tower.begin(number)
            tower.total = seconds
            tower.go(len(tower.rooms) + 1)
            tower.arrive()
            self.assertEqual(session.handbook.count(120072), 1)
            self.assertEqual(session.handbook.count(120146), int(score >= 1))
            self.assertEqual(session.handbook.count(120145), int(score >= 2))

    def rooms(self, tower):
        for level in range(1, len(tower.rooms) + 1):
            self.assertEqual(tower.level, level)
            tower.arrive()
            self.assertTrue(tower.data and nine.plan(tower.room))
            tower.cleared()
            if tower.portal:
                tower.choose()
            if tower.choice:
                tower.select(next(iter(tower.choice)))
            self.assertTrue(tower.wait)
            tower.tick(tower.wait + 1)
            if tower.halt and nine.mode(tower.tower) == nine.EXPANSE:
                self.assertIn(level, (3, 6, 9))
                tower.arrive()
                self.assertTrue(tower.chests)
                tower.choose()
                if tower.choice:
                    tower.select(next(iter(tower.choice)))
                self.assertTrue(tower.wait)
                tower.tick(tower.wait + 1)
        tower.arrive()

    def waves(self, defense, data):
        defense.begin(data)
        next(defense.plan)
        self.assertTrue(defense.waves)
        for wave in range(1, len(defense.waves) + 1):
            defense.prepare(wave)
            defense.attack(wave)
            self.assertTrue(defense.coming, wave)
        defense.end(len(defense.waves), True)

    def test_bulwark_last_enemy_destroys_base(self):
        session = player()
        run, defense = session.strikes, session.bulwark
        if not run.known(3500205):
            self.skipTest("Prepare squad practice")
        run.requested = 3500205
        run.tick(0)
        list(run.plan)
        run.arrive()
        defense.begin(run.data)
        next(defense.plan)
        site = next(iter(defense.creators))
        for tower in defense.offered():
            defense.build(site, tower)
            if defense.towers:
                break
        self.assertIsNotNone(defense.on(site))
        next(defense.plan)
        defense.ready = True
        next(defense.plan)
        defense.coming = defense.coming[-1:]
        defense.spawn(float("inf"))
        enemy, = defense.walking
        self.assertTrue(enemy.way)
        defense.health = 1
        enemy.way = []
        defense.arrive()
        self.assertEqual(defense.health, 0)
        run.lost, run.won = Mock(), Mock()
        self.assertIsNone(next(defense.plan, None))
        run.lost.assert_called_once()
        run.won.assert_not_called()

    def test_bulwark_variant_layouts(self):
        defense = strikes.bulwark
        for number, source in defense.WAVE_SOURCE.items():
            with self.subTest(number=number):
                if not defense.dungeon(source):
                    self.skipTest("Prepare Bulwark")
                place = defense.dungeon(number)
                self.assertIsNotNone(place)
                self.assertIn(place, strikes.rules(number)["dungeonList"])
                self.assertEqual(len(defense.rounds(number)), 5 if number == 3500205 else 99)
                self.assertIn(number, defense.PRACTICE)
                with patch.object(defense, "layout", side_effect=[("paths", "sites"), ("other", "sites")]):
                    self.assertIsNone(defense.dungeon(number))
                with patch.object(defense, "layout", return_value=None):
                    self.assertIsNone(defense.dungeon(number))

    def test_legacy_clears(self):
        import legacy
        for number in range(1400001, 1400600, 100):
            if not legacy.dungeon(number):
                self.skipTest("Prepare the Legacy levels first.")
            with self.subTest(number=number):
                asyncio.run(self.legacy_clear(number))

    async def legacy_clear(self, number):
        """Launch, simulate pickups and movement, fight the boss and any Heroic guards, then settle."""
        import legacy
        session = player()
        session.teleport = lambda spot, yaw: setattr(session, "position", spot)
        run, game = session.strikes, session.legacy
        run.requested = number
        run.tick(0)
        list(run.plan)
        run.arrive()
        run.begin()
        self.assertEqual(game.place, 320101)
        heroic = game.rule["difficulty"] == 2
        boss = guards = reward = False
        self.assertIsNotNone(next(game.plan))
        crystal = next(iter(game.clusters))
        self.assertTrue(game.hit(crystal, lambda prefab: 1e9))
        self.assertNotIn(crystal, game.clusters)
        for _ in range(80):
            if next(game.plan, None) is None:
                break
            if game.stage == legacy.OVER:
                continue
            if game.guards:
                self.assertEqual(len(game.guards), legacy.SOLDIERS)
                for eid in list(game.guards):
                    session.damage(eid, {}, 1e9)
                self.assertFalse(game.guards)
                guards = True
                session.position = game.spot("传送门范围SRMA")
            elif game.inside:
                if "传送门特效SRMB1" in run.things:
                    if game.near("SMRB入场雷达", legacy.INTO):
                        spots = {tuple(spot) for name, (_, spot, *_) in legacy.things(game.place).items() if name.startswith("奖励水晶-")}
                        here = [eid for eid, (spot, *_) in game.clusters.items() if spot in spots]
                        if here:
                            self.assertEqual(len(here), 16)
                            self.assertTrue(game.hit(here[0], lambda prefab: 1e9))
                            self.assertNotIn(here[0], game.clusters)
                            reward = True
                            session.position = game.spot("传送门范围SRMB")
                elif game.boss and not game.near("传送门范围M", legacy.INTO):
                    room = next(room for room in legacy.ROOMS if f"传送门特效{room}1" in run.things)
                    session.damage(game.boss.eid, {}, 1e9)
                    self.assertIsNone(game.boss)
                    boss = True
                    session.position = game.spot("传送门范围" + room)
            elif game.boss or "传送门特效M1" in run.things:
                session.position = game.spot("传送门范围M")
            elif not game.stored or (boss and (guards or not heroic)):
                session.position = game.spot(legacy.STORE)
                goal = game.points[-1] if boss else game.points[0]
                for _ in range(min(legacy.MOST, goal - game.stored - game.carried)):
                    game.pick()
        self.assertTrue(boss)
        self.assertEqual(guards, heroic)
        self.assertEqual(reward, heroic)
        self.assertEqual(game.stored, game.points[-1])
        self.assertFalse(game.inside)
        self.assertTrue(run.done)

    def test_prey_supplies(self):
        import prey
        for place in range(310101, 310107):
            if not missions.script(place):
                self.skipTest("Prepare the Prey levels first.")
            with self.subTest(place=place):
                keys = set()
                for area in prey.AREAS:
                    for before in prey.AREAS:
                        if before != area:
                            at, _ = prey.way_in(place, area, before)
                            key, box = prey.supply_at(place, at)
                            self.assertEqual(box["Interact"]["radarRange"], 3)
                            keys.add(key)
                self.assertEqual(len(keys), 6)

        host, guest = player(), player()
        guest.avatar_id = b"G" * 16
        host.strikes.gameplay, host.dungeon = 3000101, 310101
        guest.strikes.lead = host.strikes
        game = host.prey
        host.more_ammo, guest.more_ammo = Mock(), Mock()
        host.remove_entity, game.prepare, game.together, game.tell = Mock(), Mock(), Mock(), Mock()
        game.gameplay = host.strikes.gameplay
        game.round = 1
        spot = prey.way_in(host.dungeon, "lake", "factory")
        for attempt in (1, 2):
            play = game.play("lake", False, spot)
            self.assertEqual(next(play), prey.READY)
            eid, pos, _ = game.supply
            for member in (host, guest):
                member.position = spot[0]
                member.strikes.use(eid)
                member.position, member.combat.dead = pos, True
                member.strikes.use(eid)
                self.assertEqual(member.more_ammo.call_count, attempt - 1)
                member.combat.dead = False
                for _ in range(2):
                    self.assertTrue(member.strikes.use(eid))
                self.assertEqual(member.more_ammo.call_count, attempt)
                member.more_ammo.assert_called_with(3)
            game.score = game.most
            list(play)
            host.remove_entity.assert_called_with(eid)
            self.assertFalse(host.strikes.use(eid))

    def test_prey_magazine(self):
        import prey
        if not missions.script(310101):
            self.skipTest("Prepare the Prey levels first.")
        member = player()
        member.strikes.gameplay = member.prey.gameplay = 3000101
        member.dungeon = 310101
        member.ammo["heavy"] = ["test", "aw16t01", 0, 0]
        member.perks.picked = Mock()
        member.prey.ammunition(prey.way_in(member.dungeon, "lake", "factory")[0])
        eid, member.position, _ = member.prey.supply
        for _ in range(2):
            self.assertTrue(member.strikes.use(eid))
            self.assertEqual(member.ammo["heavy"][3], 85)
        member.perks.picked.assert_called_once_with("heavy")

    def test_fixed_prey(self):
        import hardprey
        if not hardprey.rules(3001101):
            self.skipTest("Prepare Hard Prey first.")
        for number in (*range(3001101, 3002001, 100), 3002101):
            with self.subTest(number=number), patch.dict(os.environ, {"DRGATE_ACTIVITY": f"{number}/1"}):
                session = player()
                session.avatar["teamLevel"] = 71
                run, game = session.strikes, session.prey
                run.tick(0)
                list(run.plan)
                run.arrive()
                game.begin(run.data)
                expected = hardprey.rules(number)["challengeMutatorsSet"]
                self.assertEqual(game.hardest.fixed, expected)

                def play(area, boss, spot):
                    game.most = game.score = game.goal
                    yield 1.0

                game.play = play
                game.choose = Mock(side_effect=AssertionError("unexpected vote"))
                run.won = Mock()
                list(game.plan)
                self.assertEqual(game.chosen, [expected[str(r)] for r in range(2, 7)])
                run.won.assert_called_once()
                run.leave()
                self.assertFalse(run.fixed_prey)
        with patch.dict(os.environ, {"DRGATE_ACTIVITY": "3001101/1"}):
            session = player()
            session.avatar["teamLevel"] = 70
            session.strikes.tick(0)
            self.assertIsNone(session.strikes.plan)
        for value in ("3001101/2", "3000101/1"):
            with patch.dict(os.environ, {"DRGATE_ACTIVITY": value}):
                session = player()
                session.avatar["teamLevel"] = 71
                session.strikes.tick(0)
                self.assertIsNone(session.strikes.plan)

    def test_prey_schedule(self):
        import hardprey
        import prey
        for number in (*range(3001101, 3002001, 100), 3002101):
            if not prey.dungeon(number) or not hardprey.rules(number):
                self.skipTest("Prepare Hard Prey first.")
            with self.subTest(number=number):
                asyncio.run(self.scheduled_rounds(number))

    async def scheduled_rounds(self, number):
        import hardprey
        import prey
        session = player()
        session.avatar["teamLevel"] = 71
        run, game = session.strikes, session.prey
        run.requested = number
        run.tick(0)
        list(run.plan)
        run.arrive()
        game.begin(run.data)
        task = game.hardest
        session.back = prey.way_in(session.dungeon, "lake", "factory")
        for stage in (3, 5, 7, 9):
            game.round, game.running, game.race = stage, True, "Hive"
            start, score = strikes.time.monotonic(), game.score
            task.begin(start, "lake")
            self.assertEqual(task.task, task.rules["challengesSet"][str(stage)])
            if task.task in hardprey.PRISON or task.task == hardprey.DETRITUS:
                targets = task.crystals
                self.assertEqual(len(targets.live), 3)
                for eid in list(targets.live):
                    self.assertTrue(game.hit(eid))
                    self.assertFalse(game.hit(eid))
                if targets.exit:
                    self.assertEqual(game.score, score)
                    session.position = targets.exit
                    task.tick(start + 1)
                self.assertEqual(game.score, score + task.worth)
            elif task.task == hardprey.RITUAL:
                first, second = task.targets
                session.damage(first, {}, 1e9)
                self.assertEqual(game.score, score)
                session.damage(second, {}, 1e9)
                self.assertEqual(game.score, score + task.worth)
            task.stop()
            self.assertFalse(task.targets or task.crystals or task.bombs or task.runners or task.storm)

    def test_prey_torrent(self):
        import prey
        if not prey.dungeon(3001501):
            self.skipTest("Prepare Prey first.")
        asyncio.run(self.torrent())

    async def torrent(self):
        import prey
        s = player()
        s.avatar["teamLevel"] = 71
        run, game = s.strikes, s.prey
        run.requested = 3001501
        run.tick(0)
        list(run.plan)
        run.arrive()
        game.begin(run.data)
        game.round, game.running, game.chosen = 4, True, [3297]
        x, y, z = s.position
        first, near, far = [game.come(prey.MEDICS["Hive"], (x + dx, y, z), 0)[0] for dx in (0, 6, 12)]
        s.combat.full, s.combat.wound = {'hp': 1000}, Mock()
        s.guids[first.eid] = 1001  # the test player skips the client spawn acknowledgement
        s.enemies.put(first, first.pos)
        s.enemies.put(first, (x + 1, y, z), advancing=True)
        self.assertFalse(game.hardest.torrents)
        s.enemies.put(first, (x + 2, y, z))
        s.enemies.put(first, (x + 3, y, z))
        s.combat.wound.assert_called_once_with(None, 50.0, None)
        for enemy, left in ((first, 0.95), (near, 0.95), (far, 1.0)):
            self.assertAlmostEqual(s.monsters[enemy.eid] / s.full[enemy.eid], left)

    def test_prey_medics(self):
        import prey
        for number, modifier in ((3000101, 1110), (3001301, 3208)):
            if not prey.dungeon(number):
                self.skipTest("Prepare Prey first.")
            for race in prey.KINDS:
                with self.subTest(number=number, race=race):
                    asyncio.run(self.medic(number, modifier, race))

    async def medic(self, number, modifier, race):
        import prey
        s = player()
        s.avatar["teamLevel"] = 71
        run, game = s.strikes, s.prey
        run.requested = number
        run.tick(0)
        list(run.plan)
        run.arrive()
        game.begin(run.data)
        game.round, game.running, game.race, game.chosen = 2, True, race, [modifier]
        game.waves = [([], s.position, 0)]
        game.send_medic()
        self.assertEqual(s.enemies.find(game.medic).prefab_id, prey.MEDICS[race])
        ally, = game.come(prey.MEDICS[race], s.position, 0)
        s.monsters[ally.eid] = s.full[ally.eid] * 0.1
        game.treat()
        expected = 0.25 if modifier == 1110 else 0.3
        self.assertAlmostEqual(s.monsters[ally.eid], s.full[ally.eid] * expected)
        game.calm()
        self.assertIsNone(game.medic)
        self.assertFalse(game.soon)

    def test_prey_barriers(self):
        import hardprey
        import prey
        for number, modifier, radius in ((3001201, 3218, 8), (3002101, 3218, 8), (3001401, 3289, 10)):
            if not prey.dungeon(number) or not hardprey.rules(number):
                self.skipTest("Prepare Hard Prey first.")
            for area in prey.AREAS:
                for race in prey.KINDS:
                    with self.subTest(number=number, area=area, race=race):
                        asyncio.run(self.barrier(number, area, race, modifier, radius))

    async def barrier(self, number, area, race, modifier, radius):
        import prey
        s = player()
        s.avatar["teamLevel"] = 71
        run, game = s.strikes, s.prey
        run.requested = number
        run.tick(0)
        list(run.plan)
        run.arrive()
        game.begin(run.data)
        game.round, game.running, game.race, game.chosen = 6, True, race, [modifier]
        s.back = prey.way_in(s.dungeon, area, next(one for one in prey.AREAS if one != area))
        task = game.hardest
        task.begin(0, area)
        foe = task.barrier.enemy
        x, y, z = foe.pos
        s.position = (x + radius + 1, y, z)
        self.assertTrue(game.blocked(s.position, (x - radius - 1, y, z)))
        self.assertFalse(game.blocked(s.position, (x + radius + 1, y, z + 1)))
        self.assertEqual(game.taken(foe.eid, foe, 10, False, "gun"), 0)
        self.assertEqual(game.taken(foe.eid, foe, 10, False, 1), 10)
        s.combat.wound = Mock()
        s.combat.bullets[1] = foe, 10, 1
        s.combat.hit(1)
        s.combat.wound.assert_not_called()
        s.position = (x + radius - 1, y, z)
        self.assertEqual(game.taken(foe.eid, foe, 10, False, "gun"), 10)
        s.combat.bullets[2] = foe, 10, 1
        s.combat.hit(2)
        s.combat.wound.assert_called_once()
        s.damage(foe.eid, {}, 1e9)
        task.tick(1)
        self.assertIsNone(task.barrier)
        task.stop()

    def test_treasure_thieves(self):
        import hardprey
        import prey
        for number in (3001201, 3002101):
            if not prey.dungeon(number) or not hardprey.rules(number):
                self.skipTest("Prepare Hard Prey first.")
            for area in prey.AREAS:
                for race in hardprey.THIEVES:
                    with self.subTest(number=number, area=area, race=race):
                        asyncio.run(self.thief(number, area, race))

    async def thief(self, number, area, race):
        import prey
        s = player()
        s.avatar["teamLevel"] = 71
        run, game = s.strikes, s.prey
        run.requested = number
        run.tick(0)
        list(run.plan)
        run.arrive()
        game.begin(run.data)
        game.round, game.running, game.race, game.chosen = 6, True, race, [3268]
        s.back = prey.way_in(s.dungeon, area, next(one for one in prey.AREAS if one != area))
        task = game.hardest
        task.begin(0, area)
        thief = task.thief
        task.tick(0)
        self.assertIsNone(thief.enemy)
        task.tick(13)
        enemy = thief.enemy
        self.assertTrue(enemy.way and enemy.led)
        s.position = tuple(enemy.pos)
        s.combat.wound = Mock()
        s.combat.full = {"hp": 1000}
        task.tick(13.5)
        s.combat.wound.assert_not_called()
        task.tick(14)
        s.combat.wound.assert_called_once_with(None, 100, None)
        self.assertFalse(thief.mines)
        enemy.pos = [(x + y) / 2 for x, y in zip(s.position, enemy.way[-1])]
        task.tick(14.5)
        mine, = thief.mines
        enemy.pos = list(enemy.way[-1])
        if area == "lake":
            task.tick(15)
            self.assertEqual(game.score, 0)
        else:
            s.damage(enemy.eid, {}, 1e9)
            self.assertEqual(game.score, 1600)
        task.tick(18)
        self.assertIsNone(thief.enemy)
        self.assertIn(mine, thief.mines)
        s.remove_entity = Mock()
        if area == "corridor":
            s.position = thief.mines[mine][0]
            task.tick(24)
            s.combat.wound.assert_called_once()
        task.stop()
        s.remove_entity.assert_any_call(mine)
        self.assertFalse(thief.mines)

    def test_prey_runners(self):
        import hardprey
        import prey
        for number in (3001201, 3001501, 3001701, 3002101):
            if not prey.dungeon(number) or not hardprey.rules(number):
                self.skipTest("Prepare Hard Prey first.")
            for index, area in enumerate(prey.AREAS):
                race = ("Hive", "Fallen", "Cabal")[index]
                for stage, task in hardprey.rules(number)["challengesSet"].items():
                    if task in hardprey.DEFEND or task in hardprey.ESCAPE:
                        with self.subTest(number=number, area=area, stage=stage):
                            asyncio.run(self.runners(number, area, race, int(stage), task))

    async def runners(self, number, area, race, stage, expected):
        import hardprey
        import prey
        session = player()
        session.avatar["teamLevel"] = 71
        run, game = session.strikes, session.prey
        run.requested = number
        run.tick(0)
        list(run.plan)
        run.arrive()
        game.begin(run.data)
        game.round, game.running, game.race = stage, True, race
        session.back = prey.way_in(session.dungeon, area, next(one for one in prey.AREAS if one != area))
        task = game.hardest
        task.begin(0, area)
        self.assertEqual(task.task, expected)
        # In the factory let one too many through. Elsewhere stop just enough to save the bonus.
        passes = task.need - int(expected in hardprey.DEFEND) + int(area == "factory")
        for n in range(hardprey.RUNNERS):
            task.tick(n * hardprey.INTERVAL)
            enemy, = task.runners.live.values()
            self.assertTrue(enemy.way)
            self.assertTrue(enemy.led)
            if n < passes:
                enemy.pos = list(enemy.way[-1])
            else:
                session.damage(enemy.eid, {}, 1e9)
            before = game.score
            task.tick(n * hardprey.INTERVAL + 0.1)
            if not task.runners:
                break
        self.assertIsNone(task.runners)
        self.assertEqual(task.count, passes)
        self.assertEqual(game.score - before, 0 if area == "factory" else task.worth)
        self.assertIsNone(session.node)

    def test_annihilator_swarms(self):
        import prey
        import hardprey
        for number in (3001301, 3001601, 3001801):
            if not prey.dungeon(number) or not hardprey.rules(number):
                self.skipTest("Prepare Hard Prey first.")
            for area in prey.AREAS:
                for race in ("Hive", "Fallen", "Cabal"):
                    with self.subTest(number=number, area=area, race=race):
                        form, _, _ = hardprey.swarm_at(prey.dungeon(number), area, race)
                        self.assertIn("Knight" if race == "Cabal" else "Gladiator", form)
            with self.subTest(number=number):
                asyncio.run(self.swarm_rounds(number))

    async def swarm_rounds(self, number):
        session = player()
        session.avatar["teamLevel"] = 71
        run, game = session.strikes, session.prey
        run.requested = number
        run.tick(0)
        list(run.plan)
        run.arrive()
        game.begin(run.data)
        task = game.hardest
        for index, (area, race) in enumerate((("lake", "Hive"), ("factory", "Cabal"))):
            game.round, game.running, game.race = (5, 9)[index], True, race
            now = strikes.time.monotonic()
            task.begin(now, area)
            self.assertEqual(task.task, 27 + index)
            before = game.score
            for _ in range(2):
                self.assertEqual(len(task.targets), 3)
                for eid in list(task.targets):
                    session.damage(eid, {}, 1e9)
                task.tick(now + 1)
            self.assertEqual(task.count, 6)
            self.assertGreater(game.score, before + task.worth)
            self.assertFalse(task.targets)

    def test_prey_bomb_sites(self):
        import prey
        import hardprey
        for place in (310105, 310106):
            if not missions.script(place):
                self.skipTest("Prepare the Hard Prey levels first.")
            for area in prey.AREAS:
                for before in set(prey.AREAS) - {area}:
                    with self.subTest(place=place, area=area, before=before):
                        at, _ = prey.way_in(place, area, before)
                        sites = hardprey.sites_near(area, at)
                        self.assertEqual(len(set(sites)), 9)
                        self.assertTrue(all(math.dist(a, b) >= 6 for a, b in itertools.combinations(sites, 2)))

    def test_five_round_prey_on_shared_map(self):
        for number in (3000401, 3000402):
            if not strikes.prey.dungeon(number):
                self.skipTest("Prepare the five-round Prey maps first")
            with self.subTest(number=number):
                session = player()
                run, prey = session.strikes, session.prey
                run.requested = number
                run.tick(0)
                list(run.plan)
                run.arrive()
                self.assertEqual(session.in_space[run.data][0], strikes.prey.HARD)
                prey.begin(run.data)
                self.assertIsNone(prey.hardest)
                self.assertGreater(prey.goal, 0)
                self.assertGreater(next(prey.plan), 0)
                self.assertTrue(prey.offer)
                # Skip the vote timers, combat and movement. Use the map's real spawn points.
                prey.choose = Mock(return_value=())
                prey.play = Mock(return_value=())
                prey.together = Mock()
                run.won = Mock()
                list(prey.game())
                self.assertEqual(prey.play.call_count, 5)
                self.assertEqual([call.args[1] for call in prey.play.call_args_list], [False] * 4 + [True])
                run.won.assert_called_once()

    def test_tournament_stages_use_parent_lock(self):
        session = player()
        row = {"gameplayType": missions.IRON_FINAL, "interrelatedDungeon": [[123], [456]]}
        self.assertEqual(missions.maps(row), [123, 456])
        session.strikes.requested = 456
        with patch.object(strikes.combat, "table", return_value={"789": row}), \
                patch.object(session.conditions.locks, "why", return_value=True) as why:
            session.strikes.launch()
        why.assert_called_once_with(789)
        self.assertIsNone(session.dungeon)

    async def clear_course(self, session, *, miss_cores=False):
        """Move to each objective and deal lethal damage to each wave. Skip travel, loot and timers."""
        session.teleport = Mock()
        session.rewards.leave = Mock()
        session.later = Mock()
        session.next_step()
        for index, step in enumerate(session.story):
            self.assertEqual(session.step, index)
            if "go" in step:
                session.position = step["at"]
                session.gets_somewhere()
                if "zone" in step:
                    self.assertEqual(session.step, index)
                    zone = session.acts.zone
                    with patch("courses.time.monotonic", return_value=10) as now:
                        session.acts.hold()
                        session.position = (0, 0, 0)
                        now.return_value = 12
                        session.acts.hold()
                        self.assertEqual(zone.held, 2)
                        session.position = step["at"]
                        now.return_value = 50
                        session.acts.hold()
                        self.assertIs(session.acts.zone, zone)
                        now.return_value += zone.seconds - 1.9
                        session.acts.hold()
                    self.assertIsNone(session.acts.zone)
                    self.assertEqual(session.later.call_args.args[-1], session.held)
                    session.held()
                if "materials" in step:
                    self.assertEqual(index, session.step)
                    parts = session.acts.materials
                    self.assertEqual(len(parts.drops), 4)
                    old = next(iter(parts.drops))
                    session.rewards.remove(old)
                    parts.refresh()
                    self.assertNotIn(old, parts.drops)
                    self.assertEqual(len(parts.drops), 4)
                    for count, uid in enumerate(list(parts.drops), 1):
                        if count % 2:
                            session.position = parts.drops[uid]
                            parts.refresh()
                        else:
                            session.rewards.pick_up(uid)
                        session.rewards.pick_up(uid)
                        self.assertEqual(parts.score, count * 5)
                    self.assertIsNone(session.acts.materials)
                    parts.refresh()
                    self.assertFalse(parts.drops)
            elif "code" in step:
                for terminal in list(session.acts.code.right):
                    session.acts.use(terminal)
                self.assertTrue(session.acts.code.done)
                self.assertEqual(session.later.call_args.args[-1], session.held)
                session.held()
            elif "cell" in step:
                session.position = step["at"]
                session.acts.use(session.acts.cell)
                self.assertTrue(session.acts.own)
                if "take" in step:  # retry a delivery without replaying the control room
                    session.acts.dead()
                    self.assertTrue(session.acts.fell)
                    session.acts.revived()
                    self.assertEqual(session.step, index)
                    session.acts.use(session.acts.cell)
                    self.assertTrue(session.acts.own)
            elif "breaks" in step and session.dungeon in (200201, 200301):
                self.assertTrue(session.acts.cannons)
                session.acts.use(next(iter(session.acts.cannons)))
                self.assertTrue(session.acts.cannon)
                for core in list(session.acts.things):
                    self.assertTrue(session.acts.hit(core, lambda kind: 0))
                self.assertFalse(session.acts.things)
                self.assertEqual(session.later.call_args.args[-1], session.held)
                session.held()
            elif "key" in step:
                self.assertFalse(session.acts.keyed)
                session.acts.use(session.acts.key)
                self.assertTrue(session.acts.keyed)
            elif "breaks" in step and session.dungeon in (210101, 300205, 300206, 300501, 300601, 300602):
                self.assertTrue(session.acts.things)
                session.later.reset_mock()
                for target in list(session.acts.things):
                    self.assertTrue(session.acts.hit(target, lambda kind: 1e9))
                self.assertFalse(session.acts.things)
                self.assertEqual(session.later.call_args.args[-1], session.held)
                session.held()
            elif "breaks" in step:
                self.assertFalse(session.acts.keyed)
                self.assertFalse(session.acts.cannon)
                target, = session.acts.things
                gunner = next(eid for eid in session.helpers if "Vandal_Cannon" in session.enemies.find(eid).prefab_id)
                session.damage(gunner, {}, 1e9)
                session.acts.use(next(iter(session.acts.cannons)))
                self.assertTrue(session.acts.cannon)
                self.assertTrue(session.acts.hit(target, lambda kind: 0))
                self.assertFalse(session.acts.things)
                self.assertEqual(session.later.call_args.args[-1], session.held)
                session.held()
            elif "hold" in step and step.get("text") in (breakin.PREPARE, menace.INSERT, "Ride the elevator to the top."):
                session.held()
            elif "cannon" in step:
                gun = session.acts.gun
                session.acts.use(gun.eid)
                self.assertTrue(gun.own)
                session.later.reset_mock()
                with patch("guns.time.monotonic", return_value=100.0) as now:
                    for _ in range(gun.hits):
                        session.cs_OnHitGP2SpaceShip(gun.eid)
                        now.return_value += 2
                self.assertEqual(gun.hits, 0)
                self.assertEqual(session.later.call_args.args[-1], session.held)
                session.held()
            elif "zone" in step:
                zone = session.acts.zone
                session.position = zone.spot
                with patch("courses.time.monotonic", return_value=10.0) as now:
                    session.acts.hold()
                    now.return_value += zone.seconds + 1
                    session.acts.hold()
                self.assertIsNone(session.acts.zone)
                self.assertEqual(session.later.call_args.args[-1], session.held)
                session.held()
            elif "hold" in step and session.dungeon in (210201, 300205, 300206):
                self.assertIn((step["hold"], index, session.held), [c.args for c in session.later.call_args_list])
                session.held()
            elif "song" in step:
                self.choir(session)
            elif "altar" in step:
                session.position = step["at"]
                altar = session.acts.altar
                self.charge(session, altar)
                guardian = altar.guardian
                if step["runes"]:
                    self.assertTrue(guardian)
                    health = session.monsters[guardian]
                    session.damage(guardian, {}, 1e9)
                    self.assertEqual(session.monsters[guardian], health)
                for eid, (_, right) in list(altar.shots.items()):
                    if right:
                        self.assertTrue(session.acts.hit(eid, None, session))
                if guardian:
                    self.assertFalse(altar.ready)
                    self.assertFalse(session.enemies.find(guardian).immune)
                    session.damage(guardian, {}, 1e9)
                    self.assertEqual(session.later.call_args.args[-1], altar.complete)
                    session.later.call_args.args[-1]()
                self.assertTrue(altar.ready)
            elif "totems" in step:
                pair = session.acts.totems
                self.assertEqual(len(pair.left), 2)
                for number, (key, (spot, seconds)) in enumerate(reversed(list(pair.left.items()))):
                    self.assertEqual(seconds, 12)
                    session.position = spot
                    with patch("crota.time.monotonic", return_value=number * 20) as clock:
                        pair.tick()
                        clock.return_value += 11
                        pair.tick()
                        self.assertIn(key, pair.left)
                    with patch("crota.time.monotonic", return_value=number * 20 + 12):
                        pair.tick()
                    self.assertNotIn(key, pair.left)
                self.assertFalse(pair.left)
            elif "crossing" in step:
                duel = session.acts.duel
                session.position = step["at"]
                self.charge(session, duel.cup)
                session.acts.use(duel.sword)
                self.assertTrue(duel.own)
            elif "zone" in step:
                zone = session.acts.zone
                with patch("courses.time.monotonic", side_effect=[0, zone.seconds - 1, zone.seconds]):
                    session.acts.hold()
                    session.acts.hold()
                    self.assertIs(session.acts.zone, zone)
                    session.acts.hold()
                self.assertIsNone(session.acts.zone)
                self.assertEqual(session.later.call_args.args[-1], session.held)
                session.held()
            else:
                self.assertIn("fight", step)
                self.assertTrue(session.fight)
                self.assertEqual(len(session.fight), len(step["enemies"]))
                if miss_cores and "wave" in step:
                    import tabernacle
                    boss = session.fight[0]
                    close = next(c.args[-1] for c in session.later.call_args_list
                                 if c.args[:2] == (tabernacle.WINDOW, index))
                    if "until" in step:
                        session.monsters[boss] = 0.80 * session.full[boss]
                        close()
                        close()  # a late timer cannot advance the next room
                        self.assertAlmostEqual(session.acts.issakis_extra, 0.80 - tabernacle.HALF)
                        continue
                    self.assertAlmostEqual(session.monsters[boss] / session.full[boss], 0.80 - tabernacle.SPOT)
                    self.assertAlmostEqual(step["starts"], tabernacle.HALF - tabernacle.SPOT)
                    with patch.object(session.crew, "wipe") as wipe:
                        close()
                        close()
                        wipe.assert_called_once()
                    self.assertTrue(session.strikes.over)
                    self.assertIn("Dungeon.Failed", [c.args[0] for c in session.entity_call.call_args_list])
                    session.rewards.give.assert_not_called()
                    return
                if "oversoul" in step:
                    soul = session.acts.soul
                    self.assertIsNone(session.acts.duel)
                    self.assertIn(soul.eid, session.in_space)
                    session.acts.use(soul.eid)
                    grow = session.later.call_args.args[-1]
                    session.acts.dead()
                    grow()
                    self.assertEqual(soul.light, 0)
                    hp = session.monsters[soul.boss]
                    session.damage(soul.boss, {}, 1e9)
                    self.assertEqual(session.monsters[soul.boss], hp)
                    self.charge(session, soul)
                    self.assertEqual(session.acts.struck(soul.boss, None, {}, 1, object()), 0)
                    session.acts.dead()
                    self.assertFalse(soul.lit)
                    self.charge(session, soul)
                    with patch.object(session.crew, "wipe") as wipe:
                        soul.expire()
                        wipe.assert_called_once()
                        self.assertFalse(soul.lit)
                        self.assertEqual(session.later.call_args.args[-1], soul.expire)
                    self.charge(session, soul)
                session.later.reset_mock()
                for monster in session.fight:
                    duel = session.acts.duel
                    if "weak" in step or "core" in step:
                        if session.dungeon == 200301:
                            if "weak" in step:
                                self.assertIn(session.acts.intel, step["weak"])
                                self.assertEqual(session.acts.intel, session.acts.open)
                            else:
                                self.assertIsNone(session.acts.intel)
                        import combat
                        enemy = session.enemies.find(monster)
                        spot = combat.weak_spots(enemy.prefab_id)[session.acts.open]
                        session.damage(monster, {combat.KEY_HIT_PART: spot["activeBoneList"][0]}, 1e9)
                    elif monster == session.fight[0] and (session.acts.wards or session.acts.guards):
                        for guard in list(session.acts.guards):  # a wave may already protect him at full health
                            session.damage(guard, {}, 1e9)
                        self.assertFalse(session.acts.guards)
                        for _ in range(len(session.acts.wards)):
                            session.damage(monster, {}, 1e9)
                            self.assertTrue(session.acts.guards)
                            for guard in list(session.acts.guards):
                                session.damage(guard, {}, 1e9)
                            self.assertFalse(session.acts.guards)
                        session.damage(monster, {}, 1e9)
                    elif "swords" in step and duel.holds(monster):
                        self.clashes(session, duel, monster)
                        session.damage(monster, {}, 1e9)
                    elif duel and duel.holds(monster):
                        duel.strike(monster, {}, 2101, session)
                        duel.strike(monster, {}, 2101, session)
                    else:
                        session.damage(monster, {}, 1e9)
                # A skiff can schedule drops after the phase transition.
                self.assertEqual(sum(call.args[1:] == (index, session.held) for call in session.later.call_args_list), 1)
                session.held()
                if "oversoul" in step:
                    self.assertIsNone(soul.eid)
                    with patch.object(session.crew, "wipe") as wipe:
                        soul.expire()
                        wipe.assert_not_called()
        self.assertEqual(session.step, len(session.story))
        if not session.strikes.gameplay:
            self.assertEqual(session.later.call_args.args[-1], session.leave_mission)

    def trove_tutorial(self, number):
        import anomaly
        import trove
        session = player()
        run, game = session.strikes, session.trove
        run.requested = number
        run.tick(0)
        list(run.plan)
        run.arrive()
        session.teleport, session.quests.say = Mock(), Mock()
        session.rewards.lay, session.rewards.leave = Mock(), Mock()
        run.begin()
        lesson = game.lesson

        def advance(count=1):
            for _ in range(count):
                next(game.plan)

        def move(name):
            session.position = lesson.spot(name)

        def clear():
            for eid in session.monsters:
                session.monsters[eid] = 0

        def bank(name):
            move("存储器" + name)
            game.use(next(eid for eid, spot in game.terminals.items() if game.near(spot, 5)))

        advance(3)  # tower, campus, first wave
        clear()
        advance()
        game.pick(trove.PIECE)
        advance()
        self.assertIsNotNone(game.target)
        clear()
        advance()
        move("航占点5-交互物")
        advance()
        game.use(lesson.beacon)
        advance()
        move("航占点5-占点")
        advance()
        lesson.point.since -= lesson.point.seconds + 1
        advance()
        bank("A1")
        self.assertEqual(game.stored, 1)
        advance()
        move("单向传送门-A1(→B1)")
        advance(2)
        move("弹射器-B1新")
        advance()
        move("传入-欧哥传送门")
        advance(2)
        clear()
        advance()
        session.rewards.lay.assert_called_with(anomaly.NUCLEUS, unittest.mock.ANY)
        game.pick(anomaly.NUCLEUS)
        advance()
        game.hunt.tick(game.hunt.until + 1)
        self.assertEqual(game.hunt.count, 1)
        game.pick(trove.LARGE)
        advance()
        move("传出-欧哥传送门")
        advance(2)
        self.assertEqual(len(lesson.rivals), 2)
        bank("B1")
        advance()
        self.assertFalse(lesson.rivals)
        self.assertIsNone(next(game.plan, None))
        self.assertEqual(run.counts[game.SCORE], 11)
        self.assertTrue(run.done)
        self.assertTrue(any(c.args[0] == "Dungeon.Succeed" for c in session.entity_call.call_args_list))

    def test_trove_rivals(self):
        session = player()
        run = session.strikes
        run.requested = 7000102
        run.tick(0)
        list(run.plan)
        run.arrive()
        session.teleport = Mock()
        run.begin()
        lesson = session.trove.lesson
        lesson.ambush()
        self.assertEqual(len(lesson.rivals), 2)
        session.others.shown = session.others.there(0)
        session.others.place = Mock()
        session.combat.wound = Mock()
        session.trove.drop = Mock()
        session.position = next(iter(lesson.rivals.values())).position
        lesson.fight(1)
        lesson.fight(1.1)
        self.assertEqual(session.combat.wound.call_count, 2)
        for eid, bot in list(lesson.rivals.items()):
            pvp = session.others.pvp
            self.assertIs(pvp.rival(eid), bot)
            session.ammo[session.slot] = [0, "aw01c02"]
            self.assertTrue(pvp.hit(eid, {}, False, None))
            self.assertLess(bot.combat.life["shield"], bot.combat.full["shield"])
            self.assertGreater(bot.combat.life["shield"], 0)
            before = sum(bot.combat.life.values())
            bot.others.pvp.ails.add(session, lasting.FLAMES)  # what goes on hurting works on them, too
            bot.others.pvp.ails.tick(lasting.time.monotonic() + 1.05)
            self.assertAlmostEqual(before - sum(bot.combat.life.values()), 8.0)
            pvp.deal(bot, 10000, False, "", {})
            self.assertTrue(bot.combat.dead)
            self.assertIsNone(pvp.rival(eid))
            self.assertNotIn(eid, session.others.there(2))
        self.assertEqual(session.trove.drop.call_count, 2)
        self.assertFalse(lesson.rivals)
        session.position = lesson.spot("存储器B1")
        lesson.talk = Mock(return_value=[])
        session.trove.carried = 0
        store = lesson.store("B1")
        next(store)
        session.trove.drop.assert_called_with(8, session.position)
        session.trove.stored += 8
        self.assertIsNone(next(store, None))

    def test_shifting_gates_quests(self):
        import contracts
        for sector in contracts.LEVEL:
            if not contracts.script(sector):
                self.skipTest("Prepare all Shifting Gates sectors first.")
            sides = contracts.quests(sector)
            self.assertEqual(len(sides["金"]), 2)
            for side, plans in sides.items():
                for plan in plans:
                    with self.subTest(sector=sector, side=side, kind=plan["kind"]):
                        session = player()
                        session.remove_entity = session.list_pop = session.list_append = Mock()
                        session.combat.full, session.combat.life = {"shield": 100}, {"shield": 15}
                        game = session.trove
                        game.mark, game.drop, game.guard = Mock(), Mock(), Mock()
                        game.double = False
                        quest = contracts.Quest(game, sector, plan)
                        quest.use(quest.beacon[0])
                        self.assertTrue(quest.parts)
                        for n, (eid, key) in enumerate(list(quest.parts.items())):
                            self.assertEqual(session.combat.life["shield"], 15)
                            session.position = quest.spot(key)
                            if plan["kind"] == "point":
                                quest.tick(10 * n)
                                quest.tick(10 * n + 7)
                            elif plan["kind"] == "spheres":
                                self.assertTrue(quest.hit(eid))
                            else:
                                quest.use(eid)
                        self.assertFalse(quest.parts)
                        self.assertEqual(session.combat.life["shield"], 100 if side == "金" else 15)
                        self.assertEqual(sum(call.args[0] for call in game.drop.call_args_list), sum(plan["drops"].values()))
                        session.combat.life["shield"] = 0
                        quest.tick(100)
                        quest.use(eid)
                        self.assertFalse(quest.hit(eid))
                        self.assertEqual(session.combat.life["shield"], 0)

    def test_issakis(self):
        for number in (1010301, 1030301, 1070103):
            with self.subTest(number=number):
                session = player()
                run = session.strikes
                run.requested = number
                run.tick(0)
                list(run.plan)
                run.arrive()
                self.assertEqual(sum("weak" in step for step in session.story), 2)
                self.assertEqual(sum("core" in step for step in session.story), 2)
                asyncio.run(self.clear_course(session))

    def test_issakis_timeout(self):
        session = player()
        run = session.strikes
        run.requested = 1010301
        run.tick(0)
        list(run.plan)
        run.arrive()
        asyncio.run(self.clear_course(session, miss_cores=True))
        self.assertTrue(run.over)

    def test_tabernacle(self):
        for number in (1010301, 1030301, 1070103):
            with self.subTest(number=number):
                session = player()
                run = session.strikes
                run.requested = number
                run.tick(0)
                list(run.plan)
                run.arrive()
                things = missions.script(session.dungeon)
                pads = [i for i, step in enumerate(session.story) if "go" in step and any(
                    things[key]["Type"] == "UniversalPortal" for key, _ in step.get("sets", ()))]
                self.assertEqual(len(pads), 2)
                for i in pads:
                    room = session.story[i + 1]
                    self.assertIn("take", room)
                    for key, _ in session.story[i]["sets"]:
                        self.assertIn((key, menace.courses.GONE), room["sets"])
                asyncio.run(self.clear_course(session))

    def test_menace(self):
        for number in (1010201, 1030201, 1070102):
            with self.subTest(number=number):
                session = player()
                run = session.strikes
                run.requested = number
                run.tick(0)
                list(run.plan)
                run.arrive()
                deliveries = [step for step in session.story if step.get("go", "").startswith("Charge the elevator")]
                self.assertEqual([step["go"] for step in deliveries], [f"Charge the elevator ({n}/6)." for n in range(1, 7)])
                self.assertTrue(all(step["brings"] for step in deliveries))
                self.assertEqual(sum("breaks" in step for step in session.story), 4)
                things = missions.script(session.dungeon)
                pads = []
                for index, step in enumerate(session.story):
                    for key, state in step.get("sets", ()):
                        if things[key]["Type"] != "UniversalPortal" or state == menace.courses.GONE:
                            continue
                        pads.append(key)
                        self.assertEqual(tuple(missions.place(things[key])), step["at"])
                        self.assertEqual(state["Status_state"], menace.LIVE)
                        after = session.story[index + 1]
                        self.assertIn("take", after)
                        self.assertIn((key, menace.courses.GONE), after["sets"])
                        effect = next(k for k, _ in step["sets"] if things[k]["Type"] == "SceneEffect")
                        self.assertIn((effect, menace.courses.GONE), after["sets"])
                self.assertEqual(len(set(pads)), 4)
                self.assertEqual(pads, pads[:4] * 3)
                board, ride, top = session.story[-3:]
                self.assertEqual(board["go"], "Board the elevator.")
                lift, = ride["moves"]
                path = things[lift[0]]["MovingEnt"]
                self.assertEqual(ride["hold"], path["moveTotalTime"] + 1)
                self.assertLess(math.dist(path["destPositions"][-1]["Property"]["pos"], top["at"]), 25)
                self.assertEqual(len(ride["sets"]), 5)
                asyncio.run(self.clear_course(session))
                self.assertFalse(session.acts.own)

    def test_console_team(self):
        session, guest = player(), player()
        session.begin_mission(200101)
        if not session.story:
            self.skipTest("Prepare Break In")
        session.step = next(i for i, step in enumerate(session.story) if "paired" in step)
        step = session.story[session.step]
        session.next_step, session.later = Mock(), Mock()
        session.position, guest.position = step["at"], step["at"]
        session.crew.guests = [guest]
        session.there()
        session.next_step.assert_not_called()
        guest.position, guest.combat.dead = step["paired"], True
        session.later.call_args.args[-1]()
        session.next_step.assert_not_called()
        guest.combat.dead = False
        session.later.call_args.args[-1]()
        session.next_step.assert_called_once()
        session.crew.guests = []
        self.assertTrue(session.acts.consoles(step))

    def test_break_in(self):
        for number in (1010101, 1030101, 1070101):
            with self.subTest(number=number):
                session = player()
                run = session.strikes
                run.requested = number
                run.tick(0)
                list(run.plan)
                run.arrive()
                story = session.story
                self.assertEqual(sum("key" in step for step in story), 3)
                self.assertEqual(sum(step.get("go") == breakin.BRIDGE for step in story), 3)
                self.assertEqual(sum(step.get("go") == breakin.CONSOLE for step in story), 8)
                self.assertEqual(sum("paired" in step for step in story), 4)
                self.assertEqual(sum("take" in step for step in story), 2)
                cores = [step["breaks"][0][0] for step in story if "breaks" in step]
                self.assertEqual(len(set(cores)), 3)
                asyncio.run(self.clear_course(session))
                self.assertFalse(session.acts.cannon)

    def charge(self, session, cup):
        import crota
        session.acts.use(cup.eid)
        for _ in range(crota.FULL):
            session.later.call_args.args[-1]()
        self.assertIn(session, cup.lit)

    def clashes(self, session, duel, boss):
        import crota
        portal = duel.portal
        for remaining in (1, 0):
            self.charge(session, duel.cup)
            session.position = portal.spots[crota.OUTER]
            portal.tick(session.step)
            self.assertIn(session, portal.inside)
            knight = next(eid for eid in portal.there if session.enemies.find(eid).prefab_id == crota.BEARER)
            session.damage(knight, {}, 1e9)
            session.acts.use(duel.sword)
            self.assertTrue(duel.own)
            session.position = portal.spots[portal.right]
            portal.tick(session.step)
            self.assertNotIn(session, portal.inside)
            session.position = session.enemies.find(boss).pos
            duel.meet(duel.sword)
            self.assertTrue(duel.clash)
            duel.win(session)
            duel.spend(duel.sword)
            simfight.clock[0] += crota.FREE + 1
            duel.wake(duel.clashes)
            self.assertEqual(duel.left, remaining)
            self.assertEqual(session.triumphs.count(12802), 1)
            self.assertEqual(session.triumphs.count(12804), int(not remaining))

    def test_crota(self):
        self.addCleanup(simfight.clock.__setitem__, 0, simfight.clock[0])
        for number in (1050204, 1050104, 1050108):
            with self.subTest(number=number):
                session = player()
                run = session.strikes
                run.requested = number
                run.tick(0)
                list(run.plan)
                run.arrive()
                self.assertEqual(sum("swords" in step for step in session.story), 1)
                self.assertEqual(sum("oversoul" in step for step in session.story), 1)
                asyncio.run(self.clear_course(session))
                self.assertIsNone(session.acts.soul)
                self.assertEqual(session.triumphs.count(17031), 1)

    def choir(self, session):
        import crota
        import deathsingers
        song = session.acts.duel

        def kill(kind):
            eid = next(eid for eid in session.helpers if session.monsters.get(eid, 0) > 0 and session.enemies.find(eid).prefab_id == kind)
            session.damage(eid, {}, 1e9)

        for door in range(4):
            kill(deathsingers.KNIGHT)
            session.acts.use(song.rune)
            shot = next(eid for eid, rune in song.shots.items() if rune == song.index)
            self.assertTrue(session.acts.hit(shot, None))
            if door:
                kill(crota.BEARER)
                self.charge(session, song.cup)
                session.acts.use(song.sword)
                self.assertTrue(song.own)
                for _ in range(2):
                    song.strike(song.singer, {}, 2101, session)
                self.assertIsNone(song.singer)
        self.assertEqual(session.later.call_args.args[-1], session.held)
        session.held()

    def test_deathsingers(self):
        for number in (1050203, 1050103, 1050107):
            with self.subTest(number=number):
                session = player()
                run = session.strikes
                run.requested = number
                run.tick(0)
                list(run.plan)
                run.arrive()
                self.assertEqual(sum("song" in step for step in session.story), int(number != 1050203))
                asyncio.run(self.clear_course(session))
                self.assertEqual(session.triumphs.count(12803), int(number != 1050203))

    def test_abyss(self):
        for number in (1050201, 1050101, 1050105):
            with self.subTest(number=number):
                session = player()
                run = session.strikes
                run.requested = number
                run.tick(0)
                list(run.plan)
                run.arrive()
                self.assertEqual(sum("altar" in step for step in session.story), 5)
                self.assertEqual(sum("take" in step for step in session.story), 1)
                asyncio.run(self.clear_course(session))
                self.assertEqual(session.acts.lamps, 5)
                self.assertEqual(session.triumphs.count(12801), 1)
                self.assertIsNone(session.acts.altar)

    def test_bridge(self):
        for number in (1050202, 1050102, 1050106):
            with self.subTest(number=number):
                session = player()
                run = session.strikes
                run.requested = number
                run.tick(0)
                list(run.plan)
                run.arrive()
                self.assertEqual(session.position, missions.begin(session.dungeon)[0])
                asyncio.run(self.clear_course(session))
                self.assertIn("HiveGroupBridge", [kind for kind, props in session.in_space.values()])

    def test_rift_sections(self):
        import rifts
        if not all(missions.script(n) for n in (rifts.STATION, rifts.STARS)):
            self.skipTest("Prepare both Rift levels first")
        for dungeon, prefix, specialist in ((rifts.STATION, "Station_Explore_", "Hive_Knight_Cleaver_Head"),
                                             (rifts.STARS, "Vex_Stars_", "Vex_Hobgoblin_LineRifle_Elite")):
            with self.subTest(dungeon=dungeon):
                steps = missions.plan(dungeon)
                waves = [step["enemies"] for step in steps if "fight" in step]
                roster = [kind for wave in waves for kind, *_ in wave]
                self.assertIn(prefix + specialist, roster)
                self.assertGreater(len(roster), 100)
                self.assertTrue(all(0 < len(wave) <= missions.MOST for wave in waves))
                self.assertTrue(all(kind.startswith(prefix) for kind in roster))
                for wave in waves:
                    self.assertEqual(len(wave), len({enemy[1] for enemy in wave}))
                self.assertGreaterEqual(sum("take" in step for step in steps), 4 if dungeon == rifts.STATION else 7)
                markers = [step for step in steps if "go" in step]
                for before, after in zip(markers, markers[1:]):
                    if "take" not in after:
                        self.assertLess(math.dist(before["at"], after["at"]), 150)
                        self.assertLess(after["at"][1] - before["at"][1], 30)
                if dungeon == rifts.STARS:
                    self.assertEqual(roster.count(rifts.CORE + "_Clone"), 2)
                    self.assertEqual(roster.count(rifts.CORE), 1)
                    self.assertEqual(waves[-1][0][0], rifts.CORE)
                else:
                    self.assertEqual(waves[-1][0][0], rifts.WIZARD)

    def test_brute_walker(self):
        if not missions.listed(300901) or not all(missions.script(n) for n in (300902, 301108)):
            self.skipTest("Prepare the Strike7 roster and Strike7new levels first")
        boss = "Strike7_Hive_Knight_Cleaver_Boss"
        for dungeon in (300902, 301108):
            with self.subTest(dungeon=dungeon):
                steps = missions.plan(dungeon)
                roster = [kind for step in steps for kind, *_ in step.get("enemies", ())]
                self.assertEqual(steps[-1]["enemies"][0][0], boss)
                self.assertEqual(roster.count(boss), 1)
                self.assertEqual(roster.count(boss + "Ghost"), 3)
                self.assertEqual(roster.count("Common_Hive_Knight_Cleaver_Elite_WithShield"), 3)
                for kind in ("Common_Hive_Thrall_Default_Normal", "Common_Hive_Wizard_Default_Elite"):
                    self.assertEqual(roster.count(kind), missions.listed(300901)[kind])
                markers = [step for step in steps if "go" in step]
                self.assertEqual(sum("take" in step for step in markers), 1)
                for before, after in zip(markers, markers[1:]):
                    if "take" not in after:
                        self.assertLess(math.dist(before["at"], after["at"]), 150)

    def test_iron_square(self):
        import legacy
        if not legacy.things(320101) or not all(strikes.rules(n) for n in (1120101, 1120201)):
            self.skipTest("Prepare the Iron events and Legacy map first")
        for number, place, faction in ((1120101, 320111, "Fallen"), (1120201, 320201, "Cabal")):
            self.assertEqual(list(strikes.event_maps(number)), [place])
            steps = legacy.practice(place)
            self.assertEqual([len(step["enemies"]) for step in steps if "fight" in step], [5, 5])
            self.assertIn(faction, steps[2]["enemies"][0][0])
            self.assertIn("Elite", steps[2]["enemies"][-1][0])
            self.assertIn("Head", steps[4]["enemies"][-1][0])
            self.assertNotEqual(steps[1]["at"], steps[3]["at"])
            self.assertEqual(steps[-1]["at"], legacy.things(320101)[legacy.STORE][1])
            with patch.object(legacy, "things", return_value={}):
                self.assertFalse(legacy.practice(place))
        self.assertFalse(legacy.practice(320101))

    def test_guild_campaign_markers(self):
        import quests
        for dungeon, (quest, first, last) in missions.GUILD_TASKS.items():
            with self.subTest(dungeon=dungeon):
                number = dungeon - 420100 + 6010100
                if not quests.script(quest):
                    self.assertFalse(missions.guild_drill(dungeon))
                    continue
                self.assertEqual(list(strikes.event_maps(number)), [dungeon])
                route = missions.guild_drill(dungeon)
                self.assertEqual([len(step["enemies"]) for step in route if "fight" in step], [3, 4])
                self.assertEqual(route[0]["back"][0], route[0]["at"])
                self.assertEqual(route[2]["at"], route[-1]["at"])
                if dungeon in (420101, 420104, 420107):
                    self.assertEqual(route[-1]["materials"], 20)
                else:
                    self.assertNotIn("materials", route[-1])
                self.assertGreater(math.dist(route[0]["at"], route[1]["enemies"][0][1]), 3)
                self.assertEqual(route[3]["enemies"][0][0].endswith("_MiniBoss"), dungeon == 420110)
                with patch.object(missions, "names", return_value=["another_script"]):
                    self.assertFalse(missions.guild_drill(dungeon))
                with patch.object(quests, "script", return_value={}):
                    self.assertFalse(missions.guild_drill(dungeon))

    def test_guild_defense_sites(self):
        import quests
        for dungeon, quest in ((420102, 710000), (420105, 710010), (420108, 710020)):
            with self.subTest(dungeon=dungeon):
                if not quests.script(quest) or not missions.guild_waves(dungeon):
                    continue
                route = missions.guild_patrol(dungeon)
                zones = [step for step in route if "zone" in step]
                self.assertEqual(len(zones), 2)
                self.assertLess(math.dist(zones[0]["at"], route[0]["at"]), 5)
                self.assertGreater(math.dist(zones[0]["at"], zones[1]["at"]), 10)
                with patch.object(quests, "script", return_value={}):
                    self.assertFalse(any("zone" in step for step in missions.guild_patrol(dungeon)))

    def test_guild_campaign_needs_a_route(self):
        models = {"Common_Fallen_Dreg_Pistol_Normal": {}, "Common_Fallen_Vandal_Rifle_Normal": {},
                  "Common_Fallen_Captain_Rifle_Elite": {}}
        markers = {}
        tables = {"BasePrefab/MonsterPrefab": models, "Ets2Data/PyNeedEtsData": {"route": markers}}

        def point(kind, x):
            markers[len(markers)] = {"entityType": kind, "position": [x, 2, 3]}

        with patch.object(missions, "names", return_value=["route"]), patch.object(
                strikes.combat, "table", side_effect=tables.get):
            point("InteractEntity", 1)
            point("BatchSpawn", 20)
            point("BatchSpawn", 23)
            point("BatchSpawn", 50)
            self.assertFalse(missions.guild_patrol(1))
            point("MovingMultiRBEntity", 80)
            steps = missions.guild_patrol(1)
            self.assertEqual([len(s["enemies"]) for s in steps if "fight" in s], [4, 2])
            self.assertEqual(steps[-1]["at"], [80, 2, 3])
            del markers[4]
            point("OccupyPointPVE", 1)
            point("OccupyPointPVE", 55)
            self.assertFalse(missions.guild_patrol(1))
            point("Monster", 25)
            steps = missions.guild_patrol(1)
            self.assertEqual([len(s["enemies"]) for s in steps if "fight" in s], [3, 9])
            self.assertEqual(steps[-1]["at"], [55, 2, 3])
            del markers[0]
            self.assertFalse(missions.guild_patrol(1))

    def test_guild_treasure_bosses(self):
        points = strikes.combat.table("GuildTreasurePointData")
        models = strikes.combat.table("BasePrefab/MonsterPrefab")
        checked = 0
        for point in points.values():
            boss = point.get("bossPrefabId")
            if boss not in models:
                continue
            for dungeon in set(point.get("dungeonNos") or []):
                if dungeon not in missions.dungeons((32,)) or not missions.script(dungeon):
                    continue
                with self.subTest(dungeon=dungeon):
                    waves = [[kind for kind, *_ in step["enemies"]] for step in missions.plan(dungeon) if "fight" in step]
                    self.assertTrue(waves)
                    self.assertIn(boss, waves[-1])
                    self.assertEqual(sum(wave.count(boss) for wave in waves), 1)
                    checked += 1
        if not checked:
            self.skipTest("Prepare the Guild Treasure points and levels.")

    def test_arena_practice(self):
        row = {"gameplayType": 11, "dungeonQueue": {"123": 1, "456": 3}}
        self.assertEqual(missions.maps(row), [123, 456])
        session = player()
        session.strikes.requested = 456
        with patch.object(strikes.combat, "table", return_value={"789": row}), patch.object(
                session.conditions.locks, "why", return_value=True) as why:
            session.strikes.launch()
        why.assert_called_once_with(789)
        self.assertIsNone(session.dungeon)

        def point(kind, x):
            return {"Type": kind, "Edit": {"localPosition": [x, 1, 2]}}

        things = {1: point(missions.BORN, 0), 2: point("RebornPoint", 1), 3: point("OccupyPointPVP", 50),
                  4: point("RebornPoint", 100), 5: point("PVPWeaponStation", 25)}
        models = {"Common_Fallen_Dreg_Pistol_Normal": {}, "Common_Fallen_Vandal_Rifle_Normal": {}}
        with patch.object(strikes.combat, "table", return_value=models):
            steps = missions.arena(things)
            self.assertEqual([s["at"][0] for s in steps if "back" in s], [0, 25, 50, 100])
            self.assertEqual([len(s["enemies"]) for s in steps if "fight" in s], [2, 3, 4])
            del things[4]
            self.assertFalse(missions.arena(things))
            del things[1]
            self.assertFalse(missions.arena(things))

    def test_onboarding_and_chains_stay_with_quests(self):
        for places in ([strikes.prologue.M1], [123, 456], []):
            with patch.object(strikes, "rules", return_value={"gameplayType": 17, "dungeonList": places}):
                self.assertIsNone(strikes.solo_mission(123))

    def test_missing_route_stays_in_haven(self):
        session = player()
        session.strikes.requested = 999999999
        session.strikes.tick(0)
        self.assertIsNone(session.strikes.plan)
        self.assertIsNone(session.dungeon)


if __name__ == "__main__":
    unittest.main()
