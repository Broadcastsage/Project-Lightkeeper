"""The Front Lines (server/frontlines.py) without the game: python -I tools/test_frontlines.py. Needs your own runtime/tables and runtime/levels."""
import os
import re
import sys
import unittest

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import fights  # noqa: E402
import frontlines  # noqa: E402
import rewards  # noqa: E402
import steps  # noqa: E402
import strikes  # noqa: E402

STATION, KEY = 100202, 5000003  # an area of Jiangshi; the item Front Lines Keycode
READY = bool(frontlines.scripts()) and all(steps.level(script) for script in frontlines.scripts())


@unittest.skipUnless(READY, "FlashEventData or its level scripts are missing: run Prepare again")
class Round(unittest.TestCase):
    def setUp(self):
        self.session = simfight.session()
        self.session.spaceno, self.session.space_id = STATION, "space"
        self.session.filled = "space"
        self.world, self.given, self.gone, self.made = {}, [], [], {}
        self.session.set_attr, self.session.set_props = self.set_attr, self.set_props
        self.session.create_in_space = self.create
        self.session.remove_entity = self.gone.append
        self.session.enemies.come = self.come
        self.session.rewards.give = lambda *rewards, **more: self.given.extend(rewards)
        self.session.later = lambda *args: None
        self.session.rewards.put = lambda *args: None  # he has no bags here
        self.numbers = iter(range(10 ** 6))
        self.mine = self.session.frontlines
        self.session.conditions.unlocked = lambda number: True
        self.mine.arrive()

    # ---- the client ----
    def create(self, cls, props, position, eid=None):
        eid = f"{cls}{next(self.numbers)}".encode()
        self.made[eid] = self.world[eid] = props
        return eid

    def set_attr(self, eid, path, value, *rest):
        where = self.world.setdefault(eid, {})
        for part in path[:-1]:
            where = where.setdefault(part, {})
        if value is None:
            del where[path[-1]]  # what is not there is an error for the client
        else:
            where[path[-1]] = value

    def set_props(self, eid, props):
        self.world.setdefault(eid, {}).update(props)

    def come(self, name, prefabs, point, yaw, arrival, props):
        class Group:
            members = []
        group = Group()
        group.members = [type("Enemy", (), {"eid": f"enemy{next(self.numbers)}".encode(), "prefab": prefab})() for prefab in prefabs]
        self.session.monsters.update({enemy.eid: 100.0 for enemy in group.members})
        self.session.enemies.groups.append(group)
        return group

    @property
    def info(self):
        return self.world[self.mine.data]["flashEventInfo"]

    # ---- the player ----
    def wait(self, seconds=1.0):
        simfight.clock[0] += seconds
        self.mine.tick(simfight.clock[0])

    def go(self, number=None, off=0.0):
        x, y, z = frontlines.event(number or self.mine.number)["position"]
        self.session.position = (x + off, y, z)
        self.wait()

    def win(self):
        """He defeats everybody. Returns how many there were."""
        dead, number = 0, self.mine.number
        for _ in range(200):
            if self.mine.number != number:
                return dead
            for enemy in self.mine.alive():
                self.session.monsters[enemy.eid], dead = 0, dead + 1
            self.wait()
        self.fail(f"{frontlines.event(number)['etsName']} never ends")

    def to_the_boss(self):
        for _ in range(3):
            self.go()
            self.win()
            self.wait(frontlines.PAUSE + 1)

    # ---- the tests ----
    def test_three_fights_and_a_boss(self):
        area = frontlines.bubbles()[STATION]
        order = []
        for _ in range(3):
            order.append(self.mine.number)
            self.assertEqual([*self.info["events"]], [self.mine.number])
            self.go()
            self.assertGreater(self.win(), 3)
            self.assertFalse(self.info["events"])
            self.wait(frontlines.PAUSE + 1)
        self.assertEqual(order, area["normalEventGroups"][0])
        self.assertEqual((self.info["progress"], self.info["stage"], self.mine.number), (3, frontlines.BOSS_START, area["advancedEventIDs"][0]))
        self.go()
        self.win()
        self.assertEqual(self.info["stage"], frontlines.BOSS_END)
        self.wait(area["advancedEventCD"] - 5)
        self.assertIsNone(self.mine.number)
        self.wait(10)
        self.assertEqual((self.info["progress"], self.info["stage"], self.mine.number),
                         (0, frontlines.PLAYING, area["normalEventGroups"][1][0]))

    def test_the_boss_ends_it(self):
        """When he is dead the others are gone, too."""
        self.to_the_boss()
        self.go()
        boss = self.mine.crowds[0].members[0]
        self.assertTrue(boss.prefab.endswith("_Boss"), boss.prefab)
        self.session.monsters[boss.eid] = 0
        self.wait()
        self.assertIsNone(self.mine.number)
        self.assertEqual(self.mine.alive(), [])

    @property
    def shown(self):
        return self.world[self.session.avatar_id].get("Gameplay_gameplayID", 0)

    def test_what_the_chest_looks_up(self):
        """The number of the boss is there with him and with his chest, and gone when he is given up, when the chest is gone, and after a travel."""
        self.to_the_boss()
        self.assertEqual(self.shown, 0)
        self.go()
        boss = self.mine.number
        self.assertEqual(self.shown, boss)
        self.go(off=10000)
        self.assertEqual((self.mine.joined, self.shown), (False, 0))
        for leave in (lambda: self.wait(frontlines.STAYS * 3 + 1), lambda: self.mine.arrive()):
            self.setUp()
            self.to_the_boss()
            self.go()
            self.win()
            self.assertEqual(self.shown, boss)
            eid = next(eid for eid, (number, _) in self.mine.boxes.items() if number == boss)
            self.mine.chosen[eid] = "aoe"
            self.session.cs_NeedUseSPB(eid, 2)
            leave()
            self.assertEqual((self.shown, self.mine.chosen, self.session.rewards.times), (0, {}, {}))

    def test_a_strike_has_its_own_number(self):
        """He looks for a team while the boss is there: the number is that of the strike until he has stopped."""
        self.to_the_boss()
        self.go()
        boss, self.session.strikes.gameplay = self.mine.number, 1503202
        self.set_props(self.session.avatar_id, {"Gameplay_gameplayID": 1503202})
        self.wait()
        self.assertEqual(self.shown, 1503202)
        self.session.strikes.gameplay = None
        self.wait()
        self.assertEqual(self.shown, boss)

    def test_after_a_strike(self):
        """He has played one before, and its plan is through."""
        looks = self.session.strikes
        looks.plan, looks.until = iter(()), 0.0
        self.to_the_boss()
        self.go()
        self.assertEqual(self.shown, 0)
        looks.until = frontlines.math.inf  # Strikes.tick
        self.wait()
        self.assertEqual(self.shown, self.mine.number)

    def test_a_search_has_its_own_number(self):
        """The same with a real search, which has no strike yet. He walks away from the boss meanwhile, or stays; then he stops looking."""
        for off, after in ((10000, 0), (0, None)):
            with self.subTest(off=off):
                self.setUp()
                self.to_the_boss()
                self.go()
                boss, looks = self.mine.number, self.session.strikes
                looks.plan = looks.search(1503202, [1503202])
                next(looks.plan)
                self.go(off=off)
                self.assertEqual((looks.gameplay, self.shown), (None, 1503202))
                looks.match(0)
                self.wait()
                self.assertEqual((looks.party, self.shown), (None, boss if after is None else after))

    multiple = None

    def boss_chest(self, keys, kind, level=60):
        self.session.avatar["items"] = {str(KEY): keys}
        self.session.conditions.unlocked = lambda number: level >= 46
        self.to_the_boss()
        self.go()
        number = self.mine.number
        self.win()
        eid, = [eid for eid, (one, _) in self.mine.boxes.items() if one == number]
        self.assertEqual(self.made[eid]["gameplayRewardType"], "FlashEvent")
        self.given.clear()
        if self.multiple:
            number, item, owned = self.multiple
            self.session.avatar["items"][str(item)] = owned
            self.session.cs_NeedUseSPB(eid, number)
        if kind:
            self.session.cs_SetFEReward(eid, kind)
        self.mine.use(eid)
        self.mine.use(eid)  # it is empty
        return self.given, self.session.avatar["items"].get(str(KEY), 0)

    def test_a_chest_with_a_key(self):
        self.assertEqual(self.boss_chest(2, "aoe"), (["shandian_JS_key_baozha"], 1))

    def test_a_chest_without_a_key(self):
        self.assertEqual(self.boss_chest(0, "aoe"), (["shandian_JS_normal"], 0))

    def test_a_chest_for_nothing(self):
        """The key stays with him when he does not ask for more."""
        self.assertEqual(self.boss_chest(2, None), (["shandian_JS_normal"], 2))

    def test_twice_and_three_times(self):
        """The basic reward, for something that the player has saved up."""
        for number, (_, item) in rewards.TIMES.items():
            for owned in (1, 0):
                with self.subTest(times=number, owned=owned):
                    self.setUp()
                    self.multiple = number, item, owned
                    self.assertEqual(self.boss_chest(1, None), (["shandian_JS_normal"] * (number if owned else 1), 1))
                    self.assertFalse(self.session.avatar["items"].get(str(item)))
        self.setUp()
        self.multiple = 2, rewards.TIMES[2][1], 1
        self.assertEqual(self.boss_chest(1, "rof")[0], ["shandian_JS_key_gaosu"])  # only the basic one

    def test_before_chapter_4(self):
        self.session.conditions.unlocked = lambda number: number != frontlines.UNLOCKED
        self.mine.arrive()
        self.wait()
        self.assertIsNone(self.mine.number)

    def test_a_key_before_level_46(self):
        self.assertEqual(self.boss_chest(2, "aoe", 45), (["shandian_JS_normal"], 2))

    def test_a_wrong_choice(self):
        self.assertEqual(self.boss_chest(2, "everything"), (["shandian_JS_normal"], 2))

    def test_the_chest_of_a_small_fight(self):
        number = self.mine.number
        self.go()
        self.win()
        eid, = self.mine.boxes
        self.assertEqual(self.given, [])
        self.mine.use(eid)
        self.assertEqual(self.given, [frontlines.event(number)["rewardID"]])
        self.assertEqual(self.world[eid]["Status_state"], strikes.OPENED)

    def test_he_goes_away(self):
        number = self.mine.number
        self.go()
        self.assertEqual(self.world[self.session.avatar_id]["FlashEvent_joinStatusMap"][number], frontlines.JOINED)
        self.go(off=frontlines.event(number)["tipsRange"] + frontlines.AWAY + 5)
        self.assertEqual((self.mine.alive(), self.mine.number, self.info["progress"]), ([], number, 0))
        self.assertEqual(self.world[self.session.avatar_id]["FlashEvent_joinStatusMap"][number], frontlines.APART)
        self.go()
        self.assertTrue(self.mine.alive())

    def test_only_in_its_areas(self):
        for spaceno, dungeon in ((100101, None), (STATION, 300301)):
            self.session.spaceno, self.session.dungeon = spaceno, dungeon
            self.mine.arrive()
            self.wait()
            self.assertIsNone(self.mine.data)

    def test_every_fight(self):
        """Each has enemies that we know, waves in their order, and the boss of an area is there."""
        for script in frontlines.scripts():
            with self.subTest(script):
                waves = frontlines.waves(script, "Fallen" if script.startswith("JSM") else "Cabal")
                self.assertTrue(waves)
                self.assertTrue(all(fights.known(prefab) for wave in waves for prefabs, _ in wave for prefab in prefabs))
                self.assertTrue(all(sum(len(prefabs) for prefabs, _ in wave) <= frontlines.CROWD for wave in waves))
                self.assertLessEqual(sum(prefab.endswith("MiniBoss") for wave in waves for prefabs, _ in wave for prefab in prefabs), 1)
                if "Boss" in script:
                    self.assertEqual(len(waves[-1]), 1)
                    self.assertTrue(any(re.search(r"_Boss(_\d)?$", prefab) for prefabs, _ in waves[-1] for prefab in prefabs), waves[-1])
                    self.assertTrue(frontlines.chest(script))

    def test_the_rewards_exist(self):
        known = combat.table("RewardDetail")
        for area in frontlines.bubbles().values():
            for number in (*area["advancedEventIDs"], *(one for group in area["normalEventGroups"] for one in group)):
                self.assertIn(frontlines.event(number)["rewardID"], known)
            for number in area["advancedEventIDs"]:
                self.assertTrue(all(prize["rewardID"] in known for prize in frontlines.prizes(number).values()))


class Names(unittest.TestCase):
    def test_the_waves(self):
        for name, prefab, want in (("2-1", None, 2), ("刷怪笼-vex-3-2", None, 3), ("敌人第三波A", None, 3), ("怪物初始右", None, 0), ("增援1", None, 50),
                                   ("前线队长", "Destination_FlashPoint_Fallen_Captain_Rifle_MiniBoss", 90), ("boss笼", None, 90)):
            self.assertEqual(frontlines.stage(name, prefab), want, name)


if __name__ == "__main__":
    unittest.main()
