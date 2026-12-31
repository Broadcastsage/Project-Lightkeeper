"""The three event templates in the loot recording. Run python -I tools/test_gameevents.py after Prepare."""
import json
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import gameevents
import gate
import season
from gameevents import STAGES, RAPID, PROGRESS


@unittest.skipUnless(all(gameevents.targets(n) for n in gameevents.FIELDS), "Run Prepare for event targets")
class Claims(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(gate, "SEASON", 7))
        self.clock = season.moment("[GT]2026-12-28 14:00:00")
        self.enterContext(patch.object(gameevents.time, "time", side_effect=lambda: self.clock))
        self.enterContext(patch.object(gameevents.rewards.time, "time", side_effect=lambda: self.clock))
        self.s = s = simfight.session()
        s.avatar["teamLevel"] = 54
        s.entity_call, s.set_attr, s.log, s.list_append = Mock(), Mock(), Mock(), Mock()
        s.conditions.unlocked = Mock(return_value=True)
        s.rewards.props({"Backpack_weaponData": {}, "Role_roleData": {}})
        s.rewards.give = Mock(wraps=s.rewards.give)
        s.season.props()
        self.notify = lambda event: s.cs_GameEvent__NotifyGameEvent(None, event)
        self.claim = lambda event, target: s.cs_GameEvent__ReceiveTargetReward(None, event, target)

    def test_capture(self):
        s = self.s
        self.notify(STAGES)
        self.notify(PROGRESS)
        self.claim(PROGRESS, 35451)
        self.notify(RAPID)
        self.claim(RAPID, 33711)
        self.assertEqual(s.avatar["teamExp"], 2000)
        self.assertEqual(s.avatar["items"]["2700048"], 2)
        self.claim(STAGES, 30728)
        self.assertEqual(s.rewards.give.call_count, 2)
        s.set_attr.reset_mock()
        s.avatar["teamLevel"] = 57
        s.season.check()
        fields = [(path[-2], value) for call in s.set_attr.call_args_list for path, value in [call.args[1:3]]
                  if path[-1] == 30728]
        self.assertEqual(fields, [("listenTargets", 57), ("listenTargets", None), ("targetRewards", 1)])
        self.claim(STAGES, 30728)
        self.assertEqual(s.avatar["items"]["5200128"], 7)
        self.assertEqual(s.rewards.give.call_count, 3)
        s.avatar = json.loads(json.dumps(s.avatar))
        s.season = season.Season(s)
        props = s.season.props()
        for event, target in ((PROGRESS, 35451), (RAPID, 33711), (STAGES, 30728)):
            self.assertEqual(props[gameevents.FIELDS[event]][event]["targetRewards"][target], 0)
            self.claim(event, target)
        self.assertEqual(s.rewards.give.call_count, 3)
        self.clock += 86400
        self.claim(STAGES, 30728)
        self.claim(RAPID, 33711)
        self.claim(PROGRESS, 35451)
        self.assertEqual(s.rewards.give.call_count, 5)

    def test_wrong_event_and_closed(self):
        self.claim(RAPID, 33711)
        self.s.conditions.unlocked.return_value = False
        self.notify(RAPID)
        self.claim(RAPID, 33711)
        self.notify(STAGES)
        for event, target in ((STAGES, 33711), (True, 30705), (STAGES, "30705"), (0, 0), (STAGES, 1)):
            self.claim(event, target)
        self.notify(PROGRESS)
        self.clock += 40 * 86400
        self.claim(PROGRESS, 35451)
        self.assertNotIn(PROGRESS, self.s.season.events.sent)
        self.s.rewards.give.assert_not_called()

    def test_win_progress(self):
        s = self.s
        s.season.won(1300201, 120)
        self.notify(RAPID)
        self.notify(STAGES)
        current = s.season.events.current
        self.assertEqual(current()[RAPID]["listenTargets"][33713], 0)
        s.season.won(2200101, 60)
        self.assertEqual(current()[RAPID]["listenTargets"][33713], 0)
        s.season.won(1300201, 120)
        self.assertEqual(current()[RAPID]["targetRewards"][33712], 1)
        self.assertEqual(current()[STAGES]["listenTargets"][30708], 1)
        s.set_attr.reset_mock()
        s.season.won(1300201, 120)
        self.assertEqual(current()[STAGES]["listenTargets"][30720], 0)
        fields = [(path[-2], value) for call in s.set_attr.call_args_list for path, value in [call.args[1:3]]
                  if path[-1] == 30708]
        self.assertEqual(fields, [("listenTargets", 2), ("listenTargets", None), ("targetRewards", 1)])
        self.clock += 86400
        self.assertEqual(current()[RAPID]["listenTargets"][33713], 0)
        self.assertEqual(current()[STAGES]["targetRewards"][30708], 1)

    def test_dismantle_artifacts(self):
        import artifacts
        import rewards
        s = self.s
        rows = list(gameevents.combat.table("ArtifactModuleLaunchData").values())
        exotic = next(row for row in rows if row.get("suitItemID") and row["quality"] == rewards.GOLDEN)
        plain = next(row for row in rows if row["quality"] == 5)
        self.notify(PROGRESS)
        def add(item):
            return s.rewards.add_record(rewards.ARTIFACT, item, 1)

        suit, first, second, kept = (add(exotic[key]) for key in ("suitItemID", "itemID", "itemID", "itemID"))
        s.artifacts.tag(kept, artifacts.LOCKED)
        self.assertEqual(rewards.item_of("artifacts", s.artifacts.owned[suit]), exotic["suitItemID"])
        batch = [suit, first, second, kept, suit, add(plain["itemID"])]
        s.rewards.break_down(batch)
        names = s.rewards.give.call_args.args
        self.assertEqual(names.count("Decomposition_SuitArtifact"), 1)
        self.assertEqual(names.count("Decomposition_ExoticArtifact"), 2)
        s.rewards.break_down(batch)
        self.assertIn(kept, s.artifacts.owned)
        self.assertEqual(s.season.events.sent[PROGRESS]["listenTargets"][35452], 3)
        s.artifacts.tag(kept)
        s.rewards.break_down([kept])
        self.assertEqual(s.season.events.sent[PROGRESS]["targetRewards"][35452], 1)
        s.rewards.give = Mock()
        self.claim(PROGRESS, 35452)
        self.claim(PROGRESS, 35452)
        s.rewards.give.assert_called_once_with("S7_Welfare_daily_2")
        self.clock += 86400
        self.assertEqual(s.season.events.current()[PROGRESS]["listenTargets"][35452], 0)

    def test_season_expanse_height(self):
        self.enterContext(patch.object(season.time, 'time', side_effect=lambda: self.clock))
        import nine
        s = self.s
        tower = s.nine
        s.set_props = Mock()
        tower.portal, tower.data, tower.rooms = b"portal", b"room", [None] * 10
        state = s.season.state()
        state.update(level=5, stage=1)
        row = season.stage(1)
        self.clock = season.moment(row["phaseUpTimeMin"]) - 1
        for number, room in ((2000291, 10), (2000501, 6), (2000513, 4)):
            tower.tower, tower.level, tower.done = number, room, False
            tower.cleared()
        self.assertEqual(nine.highest(s.avatar), 6)
        self.assertEqual(s.season.count(720101), 5)
        self.assertIn(720101, state["ready"])
        self.assertEqual(s.season.count(720102), 6)
        tower.tower, tower.level, tower.done = 2000501, 10, False
        tower.cleared()
        self.assertIn(720102, state["ready"])
        self.assertEqual(state["stage"], 1)
        self.clock += 1
        state["level"] = 4
        s.season.check()
        self.assertEqual(state["stage"], 1)
        state["level"] = 5
        s.season.check()
        self.assertEqual(state["stage"], 2)
        tower.tower, tower.level, tower.done = 2000509, 10, False
        tower.cleared()
        s.avatar = json.loads(json.dumps(s.avatar))
        self.assertEqual(nine.highest(s.avatar), 90)
        for phase in range(1, 11):
            for target in (720001 + phase * 100, 720002 + phase * 100):
                self.assertEqual(s.season.count(target), gate.game_table("TargetListenData")[str(target)]["targetValue"])

    def test_season_late_phase_date(self):
        self.enterContext(patch.object(season.time, 'time', side_effect=lambda: self.clock))
        s = self.s
        s.set_props = Mock()
        state = s.season.state()
        state.update(level=5, stage=1)
        self.clock = season.moment(season.stage(1)["phaseUpTimeMax"]) - 1
        s.season.check()
        self.assertEqual(state["stage"], 1)
        self.clock += 1
        s.season.check()
        self.assertEqual(state["stage"], 2)

    def test_expanse_room_clears(self):
        import nine
        s = self.s
        self.notify(STAGES)
        tower = s.nine
        current = lambda: s.season.events.current()[STAGES]
        s.set_props, s.triumphs.climbed = Mock(), Mock()
        tower.portal, tower.data = b"portal", b"room"
        tower.rooms = [None] * 10
        for number, level, ready in ((2000291, 5, set()), (2000292, 4, set()), (2000292, 5, {30773}),
                                     (2000291, 10, {30773, 30764}), (2000292, 10, {30773, 30764, 30777})):
            self.assertEqual(nine.mode(number), nine.EXPANSE)
            tower.tower, tower.level, tower.done, tower.halt = number, level, False, False
            tower.cleared()
            tower.cleared()
            self.assertEqual({30773, 30764, 30777}.intersection(current()["targetRewards"]), ready)
        s.triumphs.climbed.assert_not_called()
        s.avatar = json.loads(json.dumps(s.avatar))
        for target in (30764, 30773, 30777):
            self.claim(STAGES, target)
            self.assertEqual(current()["targetRewards"][target], 0)

    def test_deploy_start(self):
        s = self.s
        self.notify(STAGES)
        import relics
        roles = ["r1", "r2", "r3"]
        for role in roles:
            s.relics.levels[role] = dict.fromkeys(relics.FIELDS, 0)
        s.relics.power = Mock(return_value=1000)
        s.avatar.setdefault("finished", {})["1400501"] = 1
        s.rewards.pay = Mock(return_value=False)
        s.rewards.tell, s.set_props = Mock(), Mock()
        s.commander.start(1400501, roles + roles[:1])
        s.rewards.pay.assert_not_called()
        s.commander.start(1400501, roles)
        s.rewards.pay.assert_called_once_with(5000020, 1)
        self.assertEqual(s.season.events.current()[STAGES]["listenTargets"][30726], 0)
        s.rewards.pay.return_value = True
        s.commander.start(1400501, roles)
        self.assertEqual(len(s.commander.teams()), 1)
        self.assertEqual(s.season.events.current()[STAGES]["targetRewards"][30726], 1)

    def test_gold_counts_for_open_medals_only(self):
        s = self.s
        run = s.strikes
        run.gameplay = 1504101
        run.count_cores, s.rewards.give, s.set_props = Mock(), Mock(), Mock()
        run.legend_won(400)
        self.notify(STAGES)
        current = lambda: s.season.events.current()[STAGES]
        for target in (30752, 30776):
            self.assertEqual(current()["listenTargets"][target], 0)
        with patch.object(gate, "OPENED", self.clock - 3 * 86400):
            run.legend_won(400)
            self.assertEqual(current()["targetRewards"][30752], 1)
            self.assertNotIn(30776, current()["targetRewards"])
        self.assertEqual(current()["listenTargets"][30776], 0)
        run.legend_won(400)
        self.assertEqual(current()["targetRewards"][30776], 1)

    def test_legendary_medals(self):
        s = self.s
        run = s.strikes
        run.gameplay = 1504101
        run.count_cores, s.rewards.give, s.set_props = Mock(), Mock(), Mock()
        self.notify(STAGES)
        current = lambda: s.season.events.current()[STAGES]
        run.legend_won(601)
        self.assertEqual(current()["listenTargets"][30752], 0)
        run.legend_won(421)
        self.assertEqual(current()["targetRewards"][30752], 1)
        self.assertEqual(current()["listenTargets"][30776], 0)
        self.claim(STAGES, 30752)
        run.legend_won(420)
        self.assertEqual(current()["targetRewards"][30752], 0)
        self.assertEqual(current()["targetRewards"][30776], 1)
        s.avatar = json.loads(json.dumps(s.avatar))
        self.claim(STAGES, 30776)
        run.legend_won(200)
        self.assertEqual(current()["targetRewards"][30776], 0)

    def test_cordon_clear_across_periods(self):
        import cordon
        s = self.s
        self.notify(STAGES)
        with patch.object(cordon, "period", return_value=19) as period:
            state = s.cordon.state()
            state["towers"]["2"]["open"] = 8
            s.cordon.passed(2, 4, 0, "C")
            self.assertEqual(s.cordon.cleared(), 0)
            self.assertEqual(s.season.count(720106), 0)
            s.cordon.passed(2, 4, 10000, "B")
            self.assertEqual(s.season.count(720106), 1)
            self.assertEqual(s.season.count(720309), 0)
            self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][30778], 1)
            period.return_value = 20
            self.assertEqual(s.cordon.state()["towers"]["2"]["passed"], 0)
            self.assertEqual(s.cordon.cleared(), 4)
            s.cordon.passed(1, 20, 50000, "S")
            s.avatar = json.loads(json.dumps(s.avatar))
            self.assertEqual(s.cordon.cleared(), 20)
            for quest in (720106, 720208, 720309, 720409, 720509, 720610, 720708, 720808, 720905, 721005):
                self.assertEqual(s.season.count(quest), 1)
            period.return_value = 21
            with patch.object(gate, "SEASON", 8):
                s.cordon.state()
                self.assertEqual(s.cordon.cleared(), 0)

    def test_joins(self):
        s = self.s
        join = s.season.events.joined
        join(1700103)
        self.notify(PROGRESS)
        self.notify(STAGES)
        self.assertNotIn(35456, gameevents.targets(PROGRESS))  # Iron practice
        self.assertEqual(s.season.events.sent[STAGES]["listenTargets"][30746], 0)
        for game in (1700103, 3500101, 1040101):
            join(game)
        for goal in (35454, 35455):
            self.assertEqual(s.season.events.sent[PROGRESS]["listenTargets"][goal], 1)
        self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][30746], 1)
        for game in (1700103, 3500101, 1040101, 1503202, 2000501):
            join(game)
        for event, goals in ((PROGRESS, (35454, 35455)), (STAGES, (30740, 30741, 30758))):
            for goal in goals:
                self.assertEqual(s.season.events.sent[event]["targetRewards"][goal], 1)
        s.rewards.give.assert_not_called()
        s.rewards.give = Mock()
        self.claim(PROGRESS, 35454)
        self.clock += 86400
        self.claim(PROGRESS, 35454)
        s.rewards.give.assert_called_once()
        self.assertEqual(s.season.events.sent[PROGRESS]["targetRewards"][35455], 1)
        self.clock += 6 * 86400
        self.claim(PROGRESS, 35455)
        s.rewards.give.assert_called_once()
        for goal in (35454, 35455):
            self.assertEqual(s.season.events.sent[PROGRESS]["listenTargets"][goal], 0)
        join(1700103)
        join(1700103)
        self.claim(PROGRESS, 35454)
        self.assertEqual(s.rewards.give.call_count, 2)

    def test_bounty_progress(self):
        s = self.s
        self.notify(PROGRESS)
        self.notify(STAGES)
        s.handbook.receive("Bounty_Reward_Common")
        for _ in range(3):
            s.handbook.receive("Bounty_Reward_High")
        self.claim(PROGRESS, 35453)
        s.rewards.give.assert_not_called()
        s.avatar = json.loads(json.dumps(s.avatar))
        s.season = season.Season(s)
        s.season.props()
        s.handbook.receive("Bounty_Reward_High")
        self.claim(PROGRESS, 35453)
        self.claim(PROGRESS, 35453)
        s.rewards.give.assert_called_once_with("S7_Welfare_daily_3")
        self.clock += 86400
        s.handbook.receive("Bounty_Reward_High")
        current = s.season.events.current()
        self.assertEqual(current[PROGRESS]["listenTargets"][35453], 1)
        self.assertEqual(current[STAGES]["targetRewards"][30709], 1)

    def test_destination_progress(self):
        s = self.s
        self.notify(STAGES)
        self.notify(RAPID)
        s.rewards.give(show=False, Test={(2600001, None): 235})
        current = s.season.events.sent
        self.assertEqual(current[STAGES]["targetRewards"][30703], 1)
        self.assertEqual(current[STAGES]["listenTargets"][30710], 3)
        self.assertEqual(current[RAPID]["targetRewards"][33716], 1)
        self.assertEqual(current[RAPID]["listenTargets"][33725], 3)
        self.assertEqual(current[RAPID]["listenTargets"][33724], 1)
        s.season.happened("FishFishingFinish", 2)
        self.assertEqual(s.season.events.sent[STAGES]["listenTargets"][30716], 2)
        s.season.happened("FishFishingFinish", 2)
        self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][30716], 1)
        self.clock += 86400
        self.assertEqual(s.season.events.current()[RAPID]["listenTargets"][33716], 0)

    def test_reward_sources(self):
        s = self.s
        self.notify(RAPID)
        self.notify(STAGES)
        for _ in range(4):
            s.triumphs.rewarded("Bounty_Reward_Normal")
        self.assertEqual(s.season.events.sent[RAPID]["targetRewards"][33714], 1)
        self.assertEqual(s.season.events.sent[RAPID]["listenTargets"][33715], 4)
        s.triumphs.rewarded("Treasure_cat")
        self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][30704], 1)

    def test_chest_history(self):
        s = self.s
        self.assertTrue(s.rewards.allowed("DungeonCrawl_Basic_02"))
        self.notify(STAGES)
        self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][30706], 1)
        self.assertFalse(s.rewards.allowed("DungeonCrawl_Basic_02"))
        self.assertTrue(s.rewards.allowed("DungeonCrawl_Basic_03"))
        self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][30707], 1)
        self.assertEqual(s.season.events.sent[STAGES]["listenTargets"][30712], 0)
        self.claim(STAGES, 30706)
        self.claim(STAGES, 30706)
        s.rewards.give.assert_called_once_with("Ops_NewLightChallenge2_1")

    def test_weapon_goals(self):
        s = self.s
        self.notify(STAGES)
        mods = s.weaponry.mods
        for key in (1101, 1106, 1111):
            mods[str(key)] = {"id": key}
        slots = {"1": "1101", "2": "1106", "3": "1111"}
        for uid in ("a", "b", "c"):
            s.weapons[uid] = {"weaponID": "aw11a03", "level": 1, "moduleDict": dict(slots)}
        s.weapons["c"]["moduleDict"]["3"] = "missing"
        s.characters.equips["r1"] = {1: "a", 2: "a"}
        s.avatar["modLevels"] = {"1101": 10, "1106": 8, "1111": 7}
        import relics
        s.relics.levels["r1"] = dict.fromkeys(relics.FIELDS, 0)
        s.season.events.update()
        data = s.season.events.sent[STAGES]
        self.assertEqual(data["listenTargets"][30737], 0)
        self.assertEqual(data["listenTargets"][30753], 2)
        self.assertEqual(data["targetRewards"][30761], 1)
        self.assertEqual(data["listenTargets"][30765], 1)
        s.characters.equips["r1"][2] = "b"
        s.weapons["c"]["moduleDict"] = slots
        s.avatar["modLevels"].update({"1106": 10, "1111": 10})
        s.season.events.update()
        for goal in (30737, 30753, 30765):
            self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][goal], 1)

    def test_handbook_power_sources(self):
        import relics
        s = self.s
        for role in ("r1", "r2"):
            s.relics.levels[role] = dict.fromkeys(relics.FIELDS, 0)
            s.relics.saved(role)["maxScore"] = 50000
            s.characters.equips[role] = {1: role}
            s.weapons[role] = {}
        s.weaponry.power, s.artifacts.power = Mock(return_value=0), Mock(return_value=0)
        self.assertEqual(s.handbook.count(120091), 2)
        for goal in (120116, 120115, 120110, 120104, 120121, 120122):
            self.assertEqual(s.handbook.count(goal), 0)
        s.weaponry.power.return_value = 8000
        s.artifacts.power.return_value = 6200
        self.assertEqual(s.handbook.count(120116), 2)
        self.assertEqual(s.handbook.count(120115), 2)
        for goal in (120104, 120121, 120122):
            self.assertEqual(s.handbook.count(goal), 0)

    def test_artifact_perk(self):
        s = self.s
        import relics
        for role in ("r1", "r2"):
            s.relics.levels[role] = dict.fromkeys(relics.FIELDS, 0)
        values = {"r1": 587, "r2": 300}
        s.artifacts.worn = Mock(side_effect=lambda role: [
            dict(id=101043, level=70, enLevel=0, randAttr={"104": values[role]})] if role in values else [])
        self.notify(STAGES)
        self.assertEqual(s.season.events.sent[STAGES]["listenTargets"][30770], 2)
        self.claim(STAGES, 30770)
        s.rewards.give.assert_not_called()
        values["r1"] = 588
        s.season.events.update()
        self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][30770], 1)
        values.clear()
        s.avatar = json.loads(json.dumps(s.avatar))
        s.season = season.Season(s)
        s.season.props()
        self.claim(STAGES, 30770)
        self.claim(STAGES, 30770)
        s.rewards.give.assert_called_once()

    def test_character_growth(self):
        import relics
        s = self.s
        roles = ("r1", "r2", "r3")
        for role in roles:
            levels = s.relics.levels[role] = dict.fromkeys(relics.FIELDS, 0)
            levels.update(dict.fromkeys([*relics.TRAITS, *relics.MASTERY], 1))
            levels[relics.FIRST] = 16
            s.relics.saved(role)["maxScore"] = 45000
        artifact = dict(id=101043, level=70, enLevel=0, randAttr={})
        s.artifacts.worn = Mock(side_effect=lambda role: [artifact] * (4 if role == roles[0] else 3))
        s.season.events.update()
        self.assertNotIn("eventPeaks", s.avatar)
        self.notify(STAGES)
        data = s.season.events.sent[STAGES]
        for target in (30748, 30767, 30772, 30747, 30742, 30766, 30756, 30760, 30755, 30750, 30749):
            self.assertEqual(data["targetRewards"][target], 1, target)
        self.assertEqual(data["listenTargets"][30774], 0)
        self.assertEqual(data["listenTargets"][30754], 0)  # high overall Power alone is insufficient
        for role in roles[:2]:
            s.relics.levels[role].update(dict.fromkeys(relics.GROWING, 18))
        s.season.events.update()
        self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][30754], 1)
        self.assertEqual(data["listenTargets"][30771], 1)
        s.artifacts.worn = Mock(return_value=[])
        s.avatar = json.loads(json.dumps(s.avatar))
        s.season = season.Season(s)
        s.season.props()
        data = s.season.events.sent[STAGES]
        self.assertEqual(data["listenTargets"][30771], 1)
        self.assertEqual(data["targetRewards"][30760], 1)
        s.rewards.give = Mock()
        self.claim(STAGES, 30771)
        s.rewards.give.assert_not_called()
        s.artifacts.worn = Mock(return_value=[artifact] * 4)
        s.season.events.update()
        s.artifacts.worn = Mock(return_value=[])
        self.claim(STAGES, 30771)
        self.claim(STAGES, 30771)
        s.rewards.give.assert_called_once()

    def test_front_lines_chest(self):
        import frontlines
        s = self.s
        self.notify(STAGES)
        s.space_id = b"test"
        s.later = Mock()
        s.rewards.give = Mock()
        for area in (100201, 100301):
            s.frontlines.area = frontlines.bubbles()[area]
            number = s.frontlines.area["advancedEventIDs"][0]
            s.frontlines.boxes[b"chest"] = number, 100.0
            s.frontlines.use(b"chest")
            s.frontlines.use(b"chest")
            ready = s.season.events.sent[STAGES]["targetRewards"]
            self.assertEqual(30731 in ready, area == 100301)
        self.assertEqual(s.rewards.give.call_count, 2)
        self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][30731], 1)

    def test_seven_gold_chests(self):
        self.notify(STAGES)
        s = self.s
        for number in (21, 22, 23, 24, 25, 30):
            self.assertTrue(s.rewards.allowed(f"DungeonCrawl_Basic_{number}"))
        self.assertFalse(s.rewards.allowed("DungeonCrawl_Basic_21"))
        self.assertEqual(s.season.events.sent[STAGES]["listenTargets"][30759], 6)
        self.assertTrue(s.rewards.allowed("DungeonCrawl_Basic_31"))
        self.assertEqual(s.season.events.sent[STAGES]["targetRewards"][30759], 1)

    def test_max_level(self):
        self.s.avatar["teamLevel"] = 80
        self.notify(RAPID)
        self.claim(RAPID, 33711)
        self.s.rewards.give.assert_not_called()
        self.claim(RAPID, 33723)
        self.s.rewards.give.assert_called_once()


if __name__ == "__main__":
    unittest.main()
