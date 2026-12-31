"""The public events (server/publicevents.py) without the game: python -I tools/test_publicevents.py. Needs your own runtime/tables and runtime/levels."""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import frontlines  # noqa: E402
import publicevents  # noqa: E402
import season  # noqa: E402
import hive  # noqa: E402
import servitor  # noqa: E402
import test_frontlines  # noqa: E402
import steps  # noqa: E402
import strikes  # noqa: E402

READY = bool(publicevents.scripts()) and all(steps.level(script) for script in publicevents.scripts())


WAVES = {space: row for space, row in publicevents.events().items() if row["eventID"] not in (servitor.SCRIPT, hive.SCRIPT)}  # that one is in test_the_servitor...


@unittest.skipUnless(READY, "PublicEventData or its level scripts are missing: run Prepare again")
class Event(unittest.TestCase):
    def setUp(self):
        self.clock = 1000.0
        for name in ("time", "monotonic"):
            timer = patch.object(publicevents.time, name, lambda: self.clock)
            timer.start()
            self.addCleanup(timer.stop)
        self.session = simfight.session()
        self.session.space_id = self.session.filled = "space"
        self.session.conditions.unlocked = lambda number: True
        self.props, self.given, self.gone, self.told, self.ended = {}, [], [], [], []
        self.session.create_in_space = self.create
        self.session.set_props = lambda eid, props: self.props.setdefault(eid, {}).update(props)
        self.session.remove_entity = self.gone.append
        self.session.enemies.come = self.come
        self.session.rewards.give = lambda *rewards, **more: self.given.extend(rewards)
        self.session.season.happened = lambda event, number, **facts: self.ended.append((event, facts))
        self.mine = self.session.publicevents

    def create(self, cls, props, position, eid=None):
        eid = f"{cls}{len(self.props)}".encode()
        self.props[eid] = dict(props)
        return eid

    def come(self, name, prefabs, point, yaw, arrival, props):
        group = type("Group", (), {})()
        group.guests = []
        group.owner = self.session
        group.members = [type("Enemy", (), {"eid": f"{prefab}{len(self.told)}/{i}", "parts": (), "prefab_id": prefab, "pos": list(point), "immune": False})() for i, prefab in enumerate(prefabs)]
        self.told.append(prefabs)
        self.session.monsters.update({enemy.eid: 100.0 for enemy in group.members})
        self.session.enemies.groups.append(group)
        return group

    def arrive(self, space=100201):
        self.session.spaceno = space
        self.mine.arrive()

    def wait(self, seconds=1.0):
        self.clock += seconds
        self.mine.tick(self.clock)

    def begin(self, space=100201):
        self.arrive(space)
        self.session.position = tuple(self.mine.row["pos"])
        self.wait(publicevents.FIRST + 1)
        self.assertEqual(self.mine.state, publicevents.PRE_ACTIVE)
        with patch("asyncio.get_running_loop"):
            self.assertTrue(self.mine.use(self.mine.eid))

    def win(self, seconds):
        """Defeats whoever comes, one round after the other, each so long."""
        for _ in range(60):
            self.wait(seconds)
            if self.mine.state != publicevents.ACTIVE:
                return
            for enemy in self.mine.alive():
                self.session.monsters[enemy.eid] = 0
        self.fail("it does not end")

    def test_ten_golden_chests_a_day(self):
        """The next one stays closed until the next day, and the client is told why. The purple one still opens."""
        rewards, day = self.session.rewards, [1]
        calls = []
        self.session.entity_call = lambda name, *args, **more: calls.append((name, *args))
        rewards.give = lambda reward, **more: rewards.allowed(reward) and self.given.append(reward)
        golden, purple = "Destination_PublicEvent_Hero", "Destination_PublicEvent_Hero_add"
        with patch.object(sys.modules["rewards"], "today", lambda: day[0]):
            for number in range(10):
                self.mine.boxes[number] = golden if number % 2 else "Destination2_PublicEvent_Hero", 0.0
                self.assertTrue(self.mine.use(number))
            self.assertEqual((len(self.given), self.mine.boxes, calls), (10, {}, []))
            self.mine.boxes.update({"g": (golden, 0.0), "p": (purple, 0.0)})
            self.assertTrue(self.mine.use("g") and self.mine.use("p"))
            self.assertEqual((self.given[10:], list(self.mine.boxes), calls), ([purple], ["g"], [("ShowTips", publicevents.NO_MORE, {})]))
            day[0] = 2
            self.mine.use("g")
            self.assertEqual((self.given[11:], self.mine.boxes), ([golden], {}))

    def test_the_flag_can_be_seen(self):
        looks = lambda: [props["charid"] for eid, props in self.props.items() if eid.startswith(b"SceneModelEffect") and eid not in self.gone]  # noqa: E731
        self.arrive()
        self.session.position = tuple(self.mine.row["pos"])
        self.assertEqual(looks(), [])
        self.wait(publicevents.FIRST + 1)
        self.assertEqual(looks(), [publicevents.STANDS])
        self.mine.use(self.mine.eid)
        self.assertEqual(looks(), [publicevents.TAKEN])
        self.mine.over(True)
        self.assertEqual(looks(), [])

    def test_the_button_of_the_flag(self):
        """It is there from the moment when the flag stands until somebody has used it."""
        self.arrive()
        flag = self.mine.eid
        self.session.position = tuple(self.mine.row["pos"])
        seen = [self.props[flag]["Interact_enable"]]
        self.wait(publicevents.FIRST + 1)
        seen.append(self.props[flag]["Interact_enable"])
        self.mine.use(flag)
        self.assertEqual([*seen, self.props[flag]["Interact_enable"]], [False, True, False])

    def test_each_area_has_one(self):
        """With its boss at the end, and the four chests."""
        self.assertEqual(sorted(publicevents.events()), [100201, 100202, 100203, 100301, 100302, 100303])
        for script in publicevents.scripts():
            with self.subTest(script=script):
                usual, _ = publicevents.waves(script)
                self.assertGreater(len(usual), 4)
                self.assertRegex(usual[-1][0][0][0], "Boss")
                self.assertTrue(all(publicevents.chest(script, kind) for kind in publicevents.CHESTS))
                self.assertEqual(len({publicevents.chest(script, kind)[0] for kind in publicevents.CHESTS}), 4)

    def test_the_flag(self):
        self.arrive()
        eid = self.mine.eid
        self.assertEqual(self.props[eid]["Status_state"], publicevents.NOT_ACTIVE)
        self.assertFalse(self.mine.use(eid))
        self.wait(publicevents.FIRST - 1)
        self.assertEqual(self.mine.state, publicevents.NOT_ACTIVE)
        self.wait(2)
        self.assertEqual(self.props[eid]["Status_state"], publicevents.PRE_ACTIVE)
        self.assertFalse(self.told)
        self.assertTrue(self.mine.use(eid))
        self.assertEqual((self.props[eid]["Status_state"], self.props[eid]["openTime"]), (publicevents.ACTIVE, self.clock))
        self.session.position = tuple(self.mine.row["pos"])
        self.wait()
        self.assertTrue(self.told)

    def test_won(self):
        for space, row in WAVES.items():
            with self.subTest(event=row["eventID"]):
                self.setUp()
                self.begin(space)
                self.win(row["totalTime"] / 16)
                (event, facts), = self.ended
                self.assertEqual((event, facts["eventID"], facts["destID"], facts["isHero"]), ("PublicEventEnd", row["eventID"], row["destID"], 0))
                self.assertEqual(len(self.mine.boxes), 1)
                self.assertFalse(self.given)
                box, = self.mine.boxes
                self.assertTrue(self.mine.use(box))
                self.assertFalse(self.mine.use(box))
                self.assertRegex(self.given[0], "PublicEvent_Normal$")
                self.assertEqual(self.props[box]["Status_state"], strikes.OPENED)
                self.assertEqual(self.mine.state, publicevents.NOT_ACTIVE)  # the next one is announced

    def test_heroic(self):
        for space in WAVES:
            with self.subTest(space=space):
                self.setUp()
                self.begin(space)
                if space == 100302:
                    cores = self.mine.front.cores
                    self.clock += self.mine.row["totalTime"] * 0.51
                    for spot in cores.spots:
                        self.session.position = spot
                        self.wait()
                        self.session.position = cores.socket
                        self.wait()
                    self.assertEqual(cores.delivered, {0, 1})
                elif space == 100303:
                    self.session.arrived = True
                    for rock in self.mine.front.platforms.rocks.values():
                        x, y, z = publicevents.fights.place(rock)
                        self.session.position = (x, y + 2, z)
                        self.wait()
                    self.assertEqual(len(self.mine.front.platforms.claimed), 2)
                self.win(1.0)
                self.assertEqual(self.ended[0][1]["isHero"], 1)
                for box in list(self.mine.boxes):
                    self.mine.use(box)
                self.assertRegex(" ".join(self.given), "PublicEvent_Hero .*PublicEvent_Hero_add$")

    def test_one_core_keeps_a_fast_clear_normal(self):
        self.begin(100302)
        cores = self.mine.front.cores
        self.wait()
        self.assertEqual(len(self.mine.markers), 2)
        self.session.position = cores.spots[0]
        self.wait()
        self.assertIn(self.mine, cores.carriers)
        self.session.position = cores.spots[1]
        self.wait()
        self.assertEqual(cores.carriers[self.mine], 0)
        self.session.position = cores.socket
        self.wait()
        self.wait()
        self.assertEqual(cores.delivered, {0})
        self.win(1)
        self.assertEqual(self.ended[0][1]["isHero"], 0)
        self.assertFalse(self.mine.markers)
        self.assertIsNone(self.mine.front.cores)

    def test_lost_core(self):
        self.begin(100302)
        cores = self.mine.front.cores
        self.session.position = cores.spots[0]
        self.wait()
        self.assertIn(self.mine, cores.carriers)
        self.session.combat.dead = True
        self.wait()
        self.assertFalse(cores.carriers)
        self.assertFalse(self.mine.markers)
        self.session.combat.dead = False
        self.wait()
        self.assertIn(self.mine, cores.carriers)
        self.mine.leave()
        self.assertFalse(cores.carriers)
        self.assertFalse(self.mine.markers)

    def test_lifts(self):
        self.begin(100303)
        self.wait()
        self.assertEqual(len(self.mine.lifts), 2)
        for key, (eid, spot) in list(self.mine.lifts.items()):
            self.session.position = (0, 0, 0)
            self.assertFalse(self.mine.use(eid))
            self.session.position = spot
            self.assertTrue(self.mine.use(eid))
            self.wait()
            self.assertNotIn(key, self.mine.front.platforms.claimed)
            self.session.arrived = True
            self.wait()
            self.assertIn(key, self.mine.front.platforms.claimed)
            self.assertIn(eid, self.gone)
            self.assertFalse(self.mine.use(eid))
        self.assertFalse(self.mine.lifts)

    def test_rock_needs_a_landing(self):
        self.begin(100303)
        self.wait()
        self.session.arrived = True
        rocks = self.mine.front.platforms
        self.assertEqual(len(self.mine.rocks), 2)
        x, y, z = publicevents.fights.place(next(iter(rocks.rocks.values())))
        self.session.position = (x, y + 2, z)
        self.session.landed = False
        self.wait()
        self.session.position = (x, y - 8, z)
        self.session.landed = True
        self.wait()
        self.assertFalse(rocks.claimed)
        self.session.position = (x, y + 2, z)
        self.wait()
        self.wait()
        self.assertEqual(len(rocks.claimed), 1)
        self.win(1.0)
        self.assertEqual(self.ended[0][1]["isHero"], 0)
        self.assertFalse(self.mine.rocks)
        self.assertFalse(self.mine.markers)

    def test_a_circle_keeps_what_it_has(self):
        """Whoever leaves one goes on later where he was. There is no more time limit for the heroic form."""
        self.begin()
        fight = self.mine.front.course
        self.wait()
        self.assertEqual(len(self.mine.points), 3)
        key, point = next(iter(self.mine.points.items()))
        self.session.position = point.spot
        self.wait()
        self.wait(hive.SECONDS * 0.6)
        self.session.position = self.mine.row["pos"]
        self.wait()
        self.wait(10)
        self.assertNotIn(key, fight.pads.claimed)
        self.assertAlmostEqual(fight.full(key), 0.6, delta=0.05)
        self.session.position = point.spot
        self.wait()
        self.wait(hive.SECONDS * 0.4 + 1)
        self.assertIn(key, fight.pads.claimed)
        self.assertIn(point.eid, self.gone)

    def test_lenses(self):
        import prologue
        self.begin(100301)
        self.clock += self.mine.row["totalTime"] * 0.51
        self.wait()
        shooting = self.mine.front.shooting
        self.assertEqual(len(self.mine.targets), 3)
        self.assertFalse(self.mine.hit(b"other"))
        for group in shooting.groups:
            self.assertEqual(set(self.mine.targets.values()), set(group))
            for eid in list(self.mine.targets):
                hit = {prologue.KEY_TARGET_ID: eid.decode(), prologue.KEY_HIT_POS: [0, 0, 0]}
                self.session.cs_SkillLite__HandleTotalSkillLiteEventFromRPC(self.session.avatar_id, [
                    (self.session.avatar_id.decode(), prologue.CMD_HIT, {prologue.KEY_ID: 1, 16: [hit]})])
                self.assertFalse(self.mine.hit(eid))
                self.assertIn(eid, self.gone)
        self.assertFalse(self.mine.targets)
        self.assertEqual(len(shooting.broken), 6)
        self.win(1)
        self.assertEqual(self.ended[0][1]["isHero"], 1)

    def test_vehicle(self):
        self.begin(100203)
        fleet, first = self.session.platforms, self.mine.truck
        self.assertEqual(self.props[first.eid]["charid"], "s4360")
        self.assertEqual(len(first.way), 25)
        self.assertFalse(first.has(first.pos))
        self.assertEqual(first.to, 1)
        self.mine.join(publicevents.NONE)
        self.assertNotIn(first.eid, fleet.all)
        self.assertIn(first.eid, self.gone)
        self.clock += 10
        with patch("asyncio.get_running_loop"):
            self.mine.join(publicevents.JOINED)
        second = self.mine.truck
        self.assertAlmostEqual(publicevents.math.dist(first.pos, second.pos), first.speed * 10)
        self.assertEqual(first.way[-1], second.way[-1])
        self.mine.join(publicevents.NONE)
        self.clock += 60
        self.mine.join(publicevents.JOINED)
        self.assertIsNone(self.mine.truck)
        self.assertFalse(fleet.all)

    def test_glimmer_tanks(self):
        self.begin(100203)
        self.clock += self.mine.row["totalTime"] * 0.51
        self.wait()
        for group, count in zip(self.mine.front.shooting.groups, (3, 4)):
            self.assertEqual(len(self.mine.targets), count)
            self.assertEqual(set(self.mine.targets.values()), set(group))
            for eid, key in list(self.mine.targets.items()):
                self.session.position = tuple(publicevents.fights.place(group[key]))
                self.wait(publicevents.LEAVE + 1)
                self.assertEqual(self.props[eid]["charid"], "s4535")
                self.assertTrue(self.mine.hit(eid))
        self.assertFalse(self.mine.targets)
        self.win(1)
        self.assertEqual(self.ended[0][1]["isHero"], 1)

    def test_speed_target(self):
        self.begin(100203)
        self.win(1.0)
        self.assertEqual(self.session.handbook.count(120130), 1)
        (_, facts), = self.ended
        speed = combat.table("TargetListenData")["18513"]["condition"]
        self.assertTrue(season.fits(facts, speed))
        self.assertTrue(season.fits(dict(facts, useTime=60), speed))
        self.assertFalse(season.fits(dict(facts, useTime=60.01), speed))
        self.assertFalse(season.fits(dict(facts, eventID="PE1"), speed))

    def test_time_is_over(self):
        self.begin()
        self.wait()
        self.wait(self.mine.row["totalTime"] + 1)
        self.assertFalse(self.ended)
        self.mine.use(*self.mine.boxes)
        self.assertEqual(self.given, ["Destination_PublicEvent_Lose"])
        self.assertFalse(self.mine.alive())

    def test_he_leaves(self):
        self.begin()
        self.wait()
        x, y, z = self.session.position
        self.session.position = x + 1000, y, z
        self.wait(publicevents.LEAVE - 2)
        self.assertEqual(self.mine.state, publicevents.ACTIVE)
        self.wait(5)
        self.assertEqual(self.mine.state, publicevents.NOT_ACTIVE)
        self.assertFalse(self.mine.alive() or self.ended)

    def test_he_goes_where_the_enemies_are(self):
        """In some they come far from the flag: he still takes part there, and wins."""
        for space, row in publicevents.events().items():
            for _, place in [group for form in publicevents.waves(row["eventID"]) for wave in form for group in wave]:
                with self.subTest(event=row["eventID"], place=place):
                    self.begin(space)
                    self.wait()
                    self.session.position = tuple(place)
                    for _ in range(3):
                        self.wait(publicevents.LEAVE)
                    self.assertEqual((self.mine.state, self.mine.status), (publicevents.ACTIVE, publicevents.JOINED))
                    self.assertTrue(self.mine.alive())
                    self.session.enemies.groups.clear()
                    self.session.monsters.clear()

    def test_before_chapter_4(self):
        self.session.conditions.unlocked = lambda number: number != publicevents.UNLOCKED
        self.arrive()
        self.assertIsNone(self.mine.row)

    def test_elsewhere(self):
        self.arrive(100101)
        self.wait(100)
        self.assertIsNone(self.mine.eid)


@unittest.skipUnless(READY, "PublicEventData or its level scripts are missing: run Prepare again")
class Together(test_frontlines.Players):
    """Several players in one area: the same flag, the same fight and the same end, but chests for each."""
    FIELD, PLACE = "publicevents", 100201

    def setUp(self):
        super().setUp()
        for name in ("time", "monotonic"):
            patch.object(publicevents.time, name, lambda: simfight.clock[0]).start()

    def go(self, *who):
        for one in who:
            one.position = tuple(one.publicevents.row["pos"])

    def start(self, one):
        self.go(one)
        self.tick(publicevents.FIRST + 1)
        self.assertTrue(one.publicevents.use(one.publicevents.eid))
        self.tick()
        self.tick()

    def win(self, *who, seconds=1.0):
        event = who[0].publicevents.front
        for turn in range(400):
            self.tick(seconds)
            if event.state != publicevents.ACTIVE:
                return
            for enemy in who[0].publicevents.alive():
                who[turn % len(who)].damage(enemy.eid, {combat.KEY_HIT_POS: [0, 0, 0]}, 1e9)
        self.fail("it does not end")

    def prizes(self, one):
        return len(one.boxes) + len(one.got)

    def test_one_takes_the_flag_for_all(self):
        a, b, c = self.player("1"), self.player("2"), self.player("3")
        self.go(b)
        self.start(a)
        self.assertEqual({one.publicevents.state for one in (a, b, c)}, {publicevents.ACTIVE})
        self.assertEqual([one.publicevents.status for one in (a, b, c)], [publicevents.JOINED, publicevents.JOINED, publicevents.NONE])
        self.assertTrue(self.foes(a))
        self.assertEqual(self.foes(a), self.foes(b))
        self.assertEqual(self.foes(c), [])
        self.assertFalse(b.publicevents.use(b.publicevents.eid))  # it is taken already
        self.win(a, b)
        self.assertEqual(a.triumphs.so_far(11503), 0)  # c only watched
        self.assertGreater(self.prizes(a), 0)
        self.assertEqual([self.prizes(one) for one in (b, c)], [self.prizes(a), 0])
        self.assertEqual({one.publicevents.opens for one in (a, b, c)}, {a.publicevents.opens})
        self.assertEqual(len({one.publicevents.eid for one in (a, b, c)}), 3)

    def test_two_couriers(self):
        self.PLACE = 100302
        a, b = self.player("1"), self.player("2")
        self.go(b)
        self.start(a)
        cores = a.publicevents.front.cores
        a.position = b.position = cores.spots[0]
        self.tick()
        self.assertEqual(len(cores.carriers), 1)
        a.position = b.position = cores.spots[1]
        self.tick()
        self.assertEqual(set(cores.carriers.values()), {0, 1})
        a.position = b.position = cores.socket
        self.tick()
        self.assertEqual(cores.delivered, {0, 1})
        self.win(a, b)
        self.assertEqual([self.prizes(s) for s in (a, b)], [2, 2])

    def test_circles_can_be_split(self):
        a, b = self.player("1"), self.player("2")
        self.go(b)
        self.start(a)
        pads = a.publicevents.front.course.pads
        first, second, third = a.publicevents.points.values()
        a.position, b.position = first.spot, second.spot
        self.tick()
        self.tick(hive.SECONDS / 2)
        self.assertFalse(pads.claimed)
        self.tick(hive.SECONDS / 2 + 1)
        self.assertEqual(len(pads.claimed), 2)
        a.position = b.position = third.spot
        self.tick()
        self.tick(hive.SECONDS / 2)
        self.assertEqual(len(pads.claimed), 2)  # two in one circle are not faster
        self.tick(hive.SECONDS / 2 + 1)
        self.assertEqual(len(pads.claimed), 3)
        self.tick()
        self.assertFalse(a.publicevents.points or b.publicevents.points)

    # ---- the Prime Servitor ----
    def servitor(self, *who):
        """The event has begun, and all of them take part."""
        self.PLACE = 100202
        players = [self.player(name) for name in who]
        for one in players:
            one.ammo, one.slot, one.combat.dead = {}, "kinetic", False
        self.go(*players)
        self.start(players[0])
        fight = players[0].publicevents.front.course
        self.assertEqual(fight.stage, servitor.SHIELD)
        return players, fight

    def shoot(self, one, enemy, amount=1e9):
        """As Session does it with a hit of his weapon: the event first."""
        if not one.publicevents.hit(enemy.eid):
            one.damage(enemy.eid, {combat.KEY_HIT_POS: [0, 0, 0]}, amount)

    def charge(self, one, fight):
        """He defeats a Vandal, and takes what it leaves."""
        for _ in range(40):
            if fight.lying:
                break
            for group in fight.carriers:
                self.shoot(one, group.members[0])
            self.tick(0.5)
        self.tick()
        charge = fight.lying[0]
        one.position = charge.spot
        self.assertTrue(one.publicevents.use(charge.things[one.publicevents]))
        self.assertIn(one.publicevents, fight.held)

    def throw(self, one, fight, enemy):
        self.charge(one, fight)
        self.turn = getattr(self, "turn", 0) + 1
        one.publicevents.hit(enemy.eid, 1000 + self.turn)  # a shot from before
        one.publicevents.cast(servitor.THROW + 1, 3000 + self.turn)  # his grenade
        one.publicevents.flies(3000 + self.turn, 2000 + self.turn)
        one.publicevents.hit(enemy.eid, 2000 + self.turn)
        self.assertNotIn(one.publicevents, fight.flying)
        one.publicevents.cast(servitor.THROW, 4000 + self.turn)
        one.publicevents.flies(4000 + self.turn, self.turn)
        before = fight.stage, fight.hits, enemy.immune
        for _ in range(2):  # it counts once
            self.assertTrue(one.publicevents.hit(enemy.eid, self.turn) or not enemy.immune)
        self.assertNotEqual((fight.stage, fight.hits, enemy.immune), before)
        if fight.stage == before[0] and fight.stage != servitor.HEROIC:
            self.assertEqual(fight.hits, before[1] + 1)
        self.tick(servitor.LEAVES + 0.1)
        self.assertNotIn(one.publicevents, fight.held)
        self.assertNotIn(strikes.HAND, one.ammo)

    def test_the_servitor(self):
        """Without the pumps: charges, half of its health, charges, the rest."""
        (a, b), fight = self.servitor("1", "2")
        boss = fight.boss.members[0]
        full = fight.health(fight.boss)[0]
        self.shoot(a, boss)
        self.assertEqual(fight.health(fight.boss)[0], full)  # its shield
        for number in range(servitor.HITS):
            self.throw((a, b)[number % 2], fight, boss)
        self.assertEqual(fight.stage, servitor.OPEN)
        self.assertFalse(a.publicevents.targets)
        self.shoot(b, boss)
        self.assertAlmostEqual(fight.health(fight.boss)[0], full * servitor.FLEES, delta=1.0)  # it flees, however hard the hit was
        self.tick()
        self.assertEqual(fight.stage, servitor.SECOND)
        self.tick()
        self.assertEqual((len(a.publicevents.targets), len(b.publicevents.targets)), (3, 3))
        self.shoot(a, boss)
        self.assertGreater(fight.health(fight.boss)[0], 1.0)
        for _ in range(servitor.HITS):
            self.throw(a, fight, boss)
        self.tick()
        self.assertEqual((fight.stage, len(a.publicevents.targets)), (servitor.LAST, 0))
        self.shoot(a, boss)
        self.tick()
        self.assertFalse(a.publicevents.hero)
        self.assertEqual((self.prizes(a), self.prizes(b)), (1, 1))
        self.assertIsNone(a.publicevents.front.course)

    def test_the_heroic_servitor(self):
        """All three pumps before the second shield is broken. Then others hold it."""
        (a, b), fight = self.servitor("1", "2")
        boss = fight.boss.members[0]
        for _ in range(servitor.HITS):
            self.throw(a, fight, boss)
        self.shoot(a, boss)
        self.tick()
        self.tick()
        for one in (a, b, a):
            self.assertTrue(one.publicevents.hit(next(iter(one.publicevents.targets))))
        self.tick()
        self.assertEqual((fight.stage, a.publicevents.hero), (servitor.HEROIC, True))
        self.tick()
        self.assertFalse(a.publicevents.targets or b.publicevents.targets)
        for group in fight.small:
            small = group.members[0]
            self.shoot(b, small)
            self.assertGreater(fight.health(group)[0], 0)
            self.throw(b, fight, small)
            self.shoot(b, small)
            self.assertLessEqual(fight.health(group)[0], 0)
        for group in fight.small:
            group.members.clear()  # as some time after they are dead
        self.tick()
        self.tick()
        self.assertEqual(fight.stage, servitor.LAST)
        self.shoot(b, boss)
        self.tick()
        self.assertEqual((self.prizes(a), self.prizes(b)), (2, 2))

    # ---- the Hive ----
    def hive(self, *who):
        self.PLACE = 100201
        players = [self.player(name) for name in who]
        for one in players:
            one.ammo, one.slot, one.combat.dead, one.arrived = {}, "kinetic", False, True
        self.go(*players)
        self.start(players[0])
        fight = players[0].publicevents.front.course
        self.assertIsInstance(fight, hive.Hive)
        return players, fight

    def circle(self, fight, number):
        return next(key for key, thing in fight.pads.sites.items() if hive.number(thing) == number)

    def hold(self, one, fight, number, seconds):
        """He stands in a circle for so long, and away from all of them afterwards."""
        one.position = tuple(publicevents.fights.place(fight.pads.sites[self.circle(fight, number)]))
        for _ in range(int(seconds) + 1):
            self.tick(1.0)
        x, y, z = one.publicevents.row["pos"]
        one.position = (x, y, z)
        self.tick()

    def test_a_sword_in_the_air(self):
        """A Knight can die on his way down from an edge. The sword comes down to whoever stands under it, and not to others."""
        (a, b), fight = self.hive("1", "2")
        x, y, z = a.publicevents.row["pos"]
        fight.drop((x, y + 9, z), 1e9)
        a.position, b.position, a.landed, b.landed = (x + 1, y, z), (x + 10, y, z), False, True
        self.tick(0)
        self.assertEqual(fight.lying[0].spot[1], y + 9)
        a.landed = True
        self.tick(0)
        self.tick(0)
        self.assertEqual(fight.lying[0].spot, (x, y, z))
        self.assertEqual(len(fight.lying[0].things), 2)
        self.assertTrue(a.publicevents.use(fight.lying[0].things[a.publicevents]))
        self.assertIn(a.publicevents, fight.held)

    def test_the_hive(self):
        """Three full circles, and the Wizard."""
        (a, b), fight = self.hive("1", "2")
        for number in (1, 2, 3):
            self.hold(a, fight, number, hive.SECONDS)
        self.assertEqual((fight.stage, a.publicevents.hero), (hive.BOSS, False))
        self.tick()
        self.assertFalse(a.publicevents.points or b.publicevents.points or a.publicevents.targets)
        self.shoot(a, fight.wizard.members[0])
        self.tick()
        self.assertEqual((self.prizes(a), self.prizes(b)), (1, 1))

    def test_the_heroic_hive(self):
        """The circles only as far as the Knights come. The sword breaks the shield."""
        (a, b), fight = self.hive("1", "2")
        self.assertFalse(fight.swords)
        for number in (1, 2, 3):
            self.hold(a, fight, number, hive.SECONDS * hive.SWORD)
            self.assertIn(number, fight.swords)
            self.shoot(b, fight.swords[number].members[0])
            self.tick()
            self.tick()
            shield, sword = fight.shields[number].members[0], fight.lying[-1]
            full = a.monsters.get(shield.eid) or fight.health(fight.shields[number])[0]
            self.shoot(b, shield)
            self.assertEqual(fight.health(fight.shields[number])[0], full)
            b.position = sword.spot
            self.assertTrue(b.publicevents.use(sword.things[b.publicevents]))
            self.assertNotIn(sword, fight.lying)
            b.abilities.skills[77] = 210013
            self.assertFalse(b.publicevents.hit(shield.eid, 77))
            self.shoot(b, shield)
            self.assertLessEqual(fight.health(fight.shields[number])[0], 0)
            fight.put_down(b.publicevents)
            self.assertNotIn(strikes.HAND, b.ammo)
        self.assertTrue(fight.crystals)
        self.assertFalse(a.publicevents.hero)
        self.assertGreater(fight.targets.total, 3)
        self.assertEqual(len(a.publicevents.targets), fight.targets.total)
        for eid in list(a.publicevents.targets):
            self.assertTrue(a.publicevents.hit(eid))
        self.tick()
        self.assertEqual((fight.stage, a.publicevents.hero), (hive.BOSS, True))
        self.tick()
        self.shoot(a, fight.wizard.members[0])
        self.tick()
        self.assertEqual((self.prizes(a), self.prizes(b)), (2, 2))

    def test_another_sword(self):
        """Nobody took the first one in time: another one lies there, as long as a shield is up. Not after that."""
        (a,), fight = self.hive("1")
        self.hold(a, fight, 1, hive.SECONDS * hive.SWORD)
        self.shoot(a, fight.swords[1].members[0])
        self.tick()
        first = fight.lying[0]
        self.tick(hive.Hive.LIES + 1)
        self.tick()
        self.assertEqual(len(fight.lying), 1)
        self.assertIsNot(fight.lying[0], first)
        self.assertEqual(fight.lying[0].spot[::2], first.spot[::2])
        self.shoot(a, fight.shields[1].members[0])
        self.assertTrue(fight.shielded(1))
        fight.stage = hive.BOSS  # also while the Wizard is there
        first = fight.lying[0]
        self.tick(hive.Hive.LIES + 1)
        self.tick()
        self.assertEqual(len(fight.lying), 1)
        self.assertIsNot(fight.lying[0], first)
        fight.protect(fight.shields[1], False)
        self.tick(hive.Hive.LIES + 1)
        self.tick()
        self.assertFalse(fight.lying)

    def test_too_late_for_the_crystals(self):
        """The last circle is full before they are shot: the usual form."""
        (a,), fight = self.hive("1")
        for number in (1, 2, 3):
            self.hold(a, fight, number, hive.SECONDS * hive.SWORD)
            self.shoot(a, fight.swords[number].members[0])
            self.tick()
        self.tick()
        self.assertTrue(a.publicevents.targets)
        for number in (1, 2, 3):
            self.hold(a, fight, number, hive.SECONDS)
        self.tick()
        self.assertEqual((fight.stage, a.publicevents.hero, len(a.publicevents.targets)), (hive.BOSS, False, 0))

    def test_what_he_follows(self):
        """The client shows the objective of the event instead of his quest only while it has one."""
        (a, b), fight = self.servitor("1", "2")
        self.assertTrue(a.publicevents.followed and b.publicevents.followed)
        a.cs_Task__SetSpecialTopTask(a.avatar_id, publicevents.PUBLIC, False)
        self.tick()
        self.assertFalse(a.publicevents.followed)
        a.cs_Task__SetSpecialTopTask(a.avatar_id, publicevents.PUBLIC, True)
        self.assertTrue(a.publicevents.followed)
        a.publicevents.over(False)
        self.assertFalse(a.publicevents.followed or b.publicevents.followed)
        a.cs_Task__SetSpecialTopTask(a.avatar_id, publicevents.PUBLIC, True)
        self.assertFalse(a.publicevents.followed)  # there is none

    def test_the_text_changes(self):
        """The client takes a new text only if the old one has gone, and a new number only in the list of numbers."""
        (a, b), fight = self.servitor("1", "2")
        told = []
        a.set_attr = lambda eid, path, value, *rest: told.append((path[1:], value)) if path[0] == "Task_taskUIControlNodes" else None
        fight.hits = 1
        self.tick()
        self.assertIn(([publicevents.CORE_NODE, "bbValueList"], [1.0]), told)
        self.assertNotIn(([publicevents.CORE_NODE], None), told)
        told.clear()
        fight.to(a.publicevents, servitor.OPEN)
        self.tick()
        self.assertEqual(told[0], ([publicevents.CORE_NODE], None))
        self.assertEqual(told[1][1]["startDataJs"]["bbList"][0]["nodeDesc"], servitor.TEXTS[servitor.OPEN])
        self.assertEqual(told[1][1]["startDataJs"]["taskType"], publicevents.PUBLIC)

    def test_it_begins_again(self):
        """Who had the enemies on his screen goes while the other one still loads: that is no victory."""
        (a, b), fight = self.servitor("1", "2")
        first = fight.boss
        b.publicevents.there = lambda: False
        b.camps.follow([], b.publicevents.field)
        a.publicevents.leave()
        del b.publicevents.there
        self.tick()
        self.assertIs(b.publicevents.front.course, fight)
        self.assertEqual((b.publicevents.state, fight.stage), (publicevents.ACTIVE, servitor.SHIELD))
        self.assertIsNot(fight.boss, first)
        self.assertFalse(b.boxes if hasattr(b, "boxes") else b.publicevents.boxes)

    def test_charges(self):
        """Only one has it. Death, a miss, or too long, and his own weapon is back. Nobody takes two."""
        (a, b), fight = self.servitor("1", "2")
        for end in "dead", "missed", "late", "gone":
            with self.subTest(end=end):
                self.charge(a, fight)
                self.assertFalse([charge for charge in fight.lying if a.publicevents in charge.things and b.publicevents not in charge.things])
                if end == "dead":
                    a.combat.dead = True
                    self.tick()
                    a.combat.dead = False
                elif end == "missed":
                    a.publicevents.cast(servitor.THROW, 5)
                    self.tick(servitor.FLIES + 0.5)  # he aims
                    self.assertIn(a.publicevents, fight.held)
                    a.publicevents.flies(5, 1)
                    self.tick()
                    self.assertIn(a.publicevents, fight.held)
                    self.tick(servitor.FLIES + 0.5)
                    self.tick()
                    a.publicevents.hit(fight.boss.members[0].eid, 1)  # too late
                elif end == "late":
                    self.tick(servitor.Servitor.HOLDS / 2)
                    self.tick(servitor.Servitor.HOLDS / 2 + 1)
                else:
                    a.publicevents.leave()
                self.assertNotIn(a.publicevents, fight.held)
                self.assertNotIn(strikes.HAND, a.ammo)
        self.assertEqual(fight.stage, servitor.SHIELD)

    def test_lenses_are_shared(self):
        self.PLACE = 100301
        a, b = self.player("1"), self.player("2")
        self.go(b)
        self.start(a)
        target = next(iter(a.publicevents.targets))
        self.assertTrue(a.publicevents.hit(target))
        self.assertEqual(len(b.publicevents.targets), 2)
        self.assertTrue(b.publicevents.hit(next(iter(b.publicevents.targets))))
        self.assertEqual(len(a.publicevents.targets), 1)
        self.assertTrue(a.publicevents.hit(next(iter(a.publicevents.targets))))
        self.assertEqual(len(b.publicevents.targets), 3)
        self.win(a, b)
        self.assertFalse(a.publicevents.targets or b.publicevents.targets)

    def test_three_in_the_rift(self):
        self.PLACE = 100301
        a, b, c = [self.player(str(n)) for n in range(1, 4)]
        self.go(b, c)
        self.start(a)
        self.win(a, b, c)
        self.assertEqual([one.triumphs.so_far(11603) for one in (a, b, c)], [1, 1, 1])
        self.assertEqual(a.triumphs.so_far(11503), 0)

    def test_team_target_counts_only_participants(self):
        a, b, c, d, spectator = [self.player(str(n)) for n in range(1, 6)]
        self.go(b, c, d)
        self.start(a)
        fight = a.publicevents.front.course
        for one in (a, b, c, d):
            one.ammo, one.combat.dead, one.arrived = {}, False, True
        for number in (1, 2, 3):
            self.hold(a, fight, number, hive.SECONDS)
        self.tick()
        self.shoot(a, fight.wizard.members[0])
        self.tick()
        self.assertEqual([one.triumphs.so_far(11503) for one in (a, b, c, d, spectator)], [1, 1, 1, 1, 0])
        self.assertEqual(a.triumphs.so_far(11603), 0)

    def test_who_comes_during_it(self):
        a = self.player("1")
        self.start(a)
        b = self.player("2")
        self.assertEqual(b.publicevents.state, publicevents.ACTIVE)
        self.go(b)
        self.tick()
        self.tick()
        self.assertEqual(self.foes(a), self.foes(b))
        self.win(b, a)
        self.assertEqual(self.prizes(a), self.prizes(b))

    def test_who_took_the_flag_goes(self):
        a, b = self.player("1"), self.player("2")
        self.go(b)
        self.start(a)
        foes = self.foes(a)
        self.go_away(a)
        self.tick()
        self.assertEqual(self.foes(b), foes)
        self.win(b)
        self.assertGreater(self.prizes(b), 0)

    def test_everybody_goes(self):
        a, b = self.player("1"), self.player("2")
        self.go(b)
        self.start(a)
        for one in (a, b):
            one.position = (5000.0, 0.0, 0.0)
        for _ in range(3):
            self.tick(publicevents.LEAVE)
        self.assertEqual({one.publicevents.state for one in (a, b)}, {publicevents.NOT_ACTIVE})
        self.assertFalse(self.foes(a) or self.foes(b) or a.publicevents.crowds)
        self.assertEqual(self.prizes(a), self.prizes(b))

    def test_the_last_one_leaves_the_place(self):
        a, b = self.player("1"), self.player("2")
        self.start(a)
        self.go_away(a)
        self.tick()
        self.assertEqual((b.publicevents.state, self.foes(b), self.prizes(b)), (publicevents.NOT_ACTIVE, [], 0))

    def test_somebody_comes_as_the_last_one_leaves(self):
        """Their enemies go with him: that is not a victory of the one who comes."""
        a, b = self.player("1"), self.player("2")
        self.start(a)
        self.go_away(a)
        self.go(b)
        for _ in range(3):
            self.tick()
        self.assertEqual((b.publicevents.state, b.publicevents.hero, self.foes(b), self.prizes(b)), (publicevents.NOT_ACTIVE, False, [], 0))
        self.tick(publicevents.AGAIN)
        self.start(b)  # and the next one is a whole one again
        self.assertTrue(self.foes(b))
        self.win(b)
        self.assertGreater(self.prizes(b), 0)

    def test_the_last_one_leaves_and_others_were_in_it(self):
        """One of them had only walked away: he gets what is for a lost one, as when all walk away."""
        a, b = self.player("1"), self.player("2")
        self.go(b)
        self.start(a)
        b.position = (5000.0, 0.0, 0.0)
        self.tick(publicevents.LEAVE)
        self.tick(publicevents.LEAVE)
        self.assertEqual((b.publicevents.status, b.publicevents.state), (publicevents.NONE, publicevents.ACTIVE))
        self.go_away(a)
        self.assertEqual((b.publicevents.state, self.prizes(b), self.prizes(a)), (publicevents.NOT_ACTIVE, 1, 0))

    def test_beside_a_front_line(self):
        """Both are in the same area, and each leaves the enemies of the other alone."""
        a, b = self.player("1"), self.player("2")
        for one in (a, b):
            one.frontlines.arrive()
            one.position = tuple(frontlines.event(one.frontlines.number)["position"])
        joined, join = [], b.camps.join
        b.camps.join = lambda group: (joined.append(group.key), join(group))
        for _ in range(5):
            for one in (a, b):
                one.frontlines.tick(simfight.clock[0])
            self.tick()
        self.assertTrue(self.foes(a))
        self.assertEqual(self.foes(a), self.foes(b))
        self.assertEqual(len(joined), len(set(joined)))  # each group comes once and stays

    def test_not_with_everybody(self):
        a, b, c = self.player("1"), self.player("2", offline=True), self.player("3", copy=2)
        self.assertEqual(len({id(one.publicevents.front) for one in (a, b, c)}), 3)


if __name__ == "__main__":
    unittest.main()
