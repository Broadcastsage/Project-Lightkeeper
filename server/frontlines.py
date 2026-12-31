"""The Front Lines of Jiangshi and the Red Sea Rift (docs/frontlines.md; in the client "flash events"). In each area three small fights come one
after the other, and then a boss. The chest of the boss gives more to a player who pays with a Front Lines Keycode.

Tables of the client: FlashEventBubbleData (which fights an area has), FlashEventData (where a fight is, its level script and its reward) and
GameplayRewardData (what the chest of a boss gives). The enemies and the chest stand in the level scripts. The client shows the fight that the
WorldDataEntity of the place names in flashEventInfo, and whether the player takes part (FlashEvent_joinStatusMap)."""
import functools
import math
import random
import re
import statistics
import time

import camps
import combat
import copies
import enemies
import fights
import hotfix
import seen
import steps
import strikes

NONE, PLAYING, OLD, BOSS_START, BOSS_END = range(5)  # UConst.FlashEventStage
APART, NEAR, JOINED = range(3)  # UConst.FlashEventJoinType: NONE, PreJoin, Join
BOSS = 2  # FlashEventData.eventType
FESTIVAL = -1  # a single round before the normal rotation
BLOOMING = {100201: (10020107, 10020108, 10020162), 100202: (10020208, 10020209, 10020210),
            100203: (10020308, 10020309, 10020310)}
FREE = "no_cost"  # what the chest of a boss gives without a key; the others are "rof", "aoe", "pen", "imp" or "default"
UNLOCKED = 80117  # Const.DestinationGameplayConditionID.FLASH_EVENT: chapter 4 of the story. Before it the client shows nothing of them
OPEN = 61  # InteractData: that of a chest
CHEST = "SceneTreasureBox"
# The rest is ours: the live server's numbers are not known
AWAY = 40.0  # metres beyond the range of a fight: whoever goes so far has given up, and it begins again when he comes back
MOST = 9  # so many enemies at the same time
CROWD = 12  # and in one wave
LEFT = 2  # the next wave comes when so many are left
PAUSE = 5.0  # seconds between two fights
FAR = 100.0  # metres: what is so far away from the others in a level script is not where the fight is
STAYS = 60.0  # seconds that a chest stays there
SQUADS = {"Fallen": ("Dreg_Pistol", "Dreg_Pistol", "Vandal_Rifle"), "Hive": ("Thrall_Claw", "Acolyte_Shredder", "Acolyte_Shredder"),
          "Cabal": ("Legionary_SlugRifle", "Legionary_SlugRifle", "Phalanx_SlugRifle"), "Vex": ("Goblin_SlapRifle",) * 3}
RACES = {"hive": "Hive", "vex": "Vex", "cabal": "Cabal", "卡巴尔": "Cabal", "fallen": "Fallen"}  # in the name of a group
LAST, HELP = 90, 50  # stages: the boss, and reinforcements that have no number
NUMBERS = "零一二三四五六七八九"


def bubbles():
    """{space: the row of its area}"""
    return {int(space): row for space, row in combat.table("FlashEventBubbleData").items() if row.get("isVaild")}


@functools.lru_cache(None)
def middle(script):
    """Where the fight of a level script is: the place of the group in the middle of them all, or None without the script."""
    places = [fights.place(thing) for thing in steps.level(script).values() if thing["Type"] in ("Monster", "BatchSpawn")]
    return min(places, key=functools.partial(math.dist, [statistics.median(axis) for axis in zip(*places)])) if places else None


def spot(script, thing):
    """Where something of a fight is. A few things are where nobody finds them: reinforcements 200 metres away, a chest 200 metres under the ground."""
    place = fights.place(thing)
    return place if math.dist(place, middle(script)) <= FAR else middle(script)


@functools.lru_cache(None)
def places():
    """{fight: its real place}, for those with a wrong one in the table. It has three: round numbers, about twice as far from the zero point of the
    area as the enemies, the chest and the sign ("定位点") in the level script are."""
    found, installed = {}, set(scripts())
    for number, row in combat.table("FlashEventData").items():
        place = middle(row["etsName"]) if row["etsName"] in installed else None
        if place and math.dist(place, row["position"]) > FAR:
            things = steps.level(row["etsName"]).values()
            found[int(number)] = tuple(next((fights.place(thing) for thing in things if "定位点" in fights.name(thing)), place))
    return found


def event(number):
    row = combat.table("FlashEventData").get(str(number), {})
    return {**row, "position": places()[int(number)]} if row and int(number) in places() else row


def openings(number=None):
    """First fights only. The destination must have the full route through the boss."""
    for space, area in bubbles().items():
        for turn, group in enumerate(area["normalEventGroups"]):
            bosses = area["advancedEventIDs"]
            if not group or not bosses or number is not None and group[0] != number:
                continue
            rows = [combat.table("FlashEventData").get(str(n), {}) for n in (*group, bosses[0])]
            if rows[0].get("position") and all(row.get("etsName") and steps.level(row["etsName"]) for row in rows):
                yield group[0], (space, turn)
        route = BLOOMING.get(space)
        if route and number in (None, route[0]) and blooming(space):
            yield route[0], (space, FESTIVAL)


def blooming(space):
    """The two spring fights and their boss. Offer only complete rounds on installations with those scripts."""
    table = combat.table("FlashEventData")
    route = BLOOMING[space]
    for number in route:
        row = table.get(str(number), {})
        script = row.get("etsName") or ""
        boss = number == route[-1]
        if not script.endswith("_Blooming") or not row.get("position") or row.get("eventType") != (BOSS if boss else 1):
            return False
        rounds = waves(script, "Fallen")
        if not rounds or row.get("flashVal") != 1:
            return False
        if boss:  # the spring Ogre is a MiniBoss. The first group after reordering must be the boss alone.
            last = [prefab for group, _ in rounds[-1] for prefab in group]
            if not chest(script) or len(last) != 1 or not last[0].endswith(("_MiniBoss", "_Boss")):
                return False
    return True


def scripts(prepare=False):
    """The level scripts of all fights, for DRGATE_LEVELS (enemies.py)."""
    table = combat.table("FlashEventData")
    regular = {table[str(number)]["etsName"] for row in bubbles().values() for number in
               [*(one for group in row["normalEventGroups"] for one in group), *row["advancedEventIDs"]] if str(number) in table}
    spring = {row["etsName"] for row in table.values() if (row.get("etsName") or "").endswith("_Blooming")}
    return sorted(regular | {script for script in spring if prepare or steps.level(script)})


def stage(name, prefab):
    """Which wave a group belongs to, as its name says: "2-1", "敌人第三波A", "初始" (at the beginning), "增援" (reinforcements)."""
    if re.search(r"Boss(_\d)?$", prefab or "") or re.search("boss", name, re.I):
        return LAST
    if found := re.search(r"(\d)-\d", name):
        return int(found[1])
    if found := re.search(f"第([{NUMBERS}])波", name):
        return NUMBERS.index(found[1])
    return HELP if re.search("增援|补怪|支援|涌出|补充", name) else 0


def squad(race, key):
    """Who is in a group whose name does not say it. The same ones each time."""
    return [f"Common_{race}_{kind}_Normal" for kind in random.Random(key).sample(SQUADS[race], 3)]


def crew(key, thing, usual):
    """The prefabs of a group. usual: its race if its name does not say it."""
    race = next((race for word, race in RACES.items() if word in fights.name(thing).lower()), usual)
    return [prefab for prefab in fights.prefabs(race, thing) or seen.crew(key) or squad(race, key) if fights.known(prefab)]


@functools.lru_cache(None)
def waves(script, usual):
    """[[(prefabs, place)]] of a fight: the waves in their order. usual: the race of the place."""
    found, things = {}, steps.level(script)
    for key, thing in things.items():
        name = fights.name(thing)
        if thing["Type"] not in ("Monster", "BatchSpawn") or "球" in name and thing["Type"] == "BatchSpawn":  # those bring orbs, not enemies
            continue
        if fights.caged(things, thing):  # where somebody appears who is in the script himself
            continue
        number, named, prefabs = stage(name, thing.get("PrefabID")), thing["Type"] == "Monster", crew(key, thing, usual)
        if prefabs:
            found.setdefault(number, []).append((not named, key, prefabs, spot(script, thing)))
    if LAST in found and not all(group[0] for group in found[LAST]):  # the boss himself, and not the cage that he comes from
        found[LAST] = [group for group in found[LAST] if not group[0]]
    result = []
    for number in sorted(found):
        wave, total = [], 0
        for _, _, prefabs, place in sorted(found[number], key=lambda group: group[:2]):  # those with a name come first
            if not wave or total + len(prefabs) <= CROWD:
                wave.append((prefabs, place))
                total += len(prefabs)
        result.append(wave)
    return result


def chest(script):
    """(key, thing) of the chest in the level script of a fight. The small fights of the Red Sea Rift have none."""
    return next(((key, thing) for key, thing in steps.level(script).items() if thing["Type"] == CHEST), None)


class Front:
    """What is going on in one area, the same for all players in the same copy of it (docs/others.md). Whoever is alone has one for himself."""
    def __init__(self):
        self.people = []  # the Fights of everybody who is there
        self.crowds, self.waiting, self.coming = [], [], False  # the enemies that are there; the waves that have not come yet, or not all of one


def shared(name):
    """A field of the Fights of a player that is the same for all."""
    return property(lambda self: getattr(self.front, name), lambda self, value: setattr(self.front, name, value))


class Fights:
    """Enemies that come in waves, for all who are there. boss: whether it is over with the first of them. done(): what happens then. field: under
    which name a session has this. An own Front of each kind (FRONT) says what is the same for all; the rest each player has for himself."""
    boss, field, FRONT = False, None, Front
    crowds, waiting, coming = map(shared, ("crowds", "waiting", "coming"))

    def meet(self):
        """The Front of those who are there already, or None."""
        others = copies.players(self.session, self.session.spaceno).get(copies.number(self.session), ())
        return next((one.front for one in (getattr(session, self.field) for session in others) if one in one.front.people), None)

    def takes_part(self):
        return self.joined

    def fighters(self):
        return [one for one in self.front.people if one.takes_part()]

    def there(self):
        return self.session.filled == self.session.space_id

    def leads(self):
        """One of them does it for all."""
        return next((one for one in self.fighters() if one.there()), None) is self

    def see(self, place, far):
        """He sees the enemies if he is near, whether he takes part or not."""
        self.session.camps.follow(self.crowds if place and math.dist(self.session.position, place) <= far else [], self.field)

    def leave(self):
        """He goes to another place, or out of the game. To be called before his enemies are thrown away. The others go on."""
        if self not in self.front.people:
            return
        self.give_up()
        self.front.people.remove(self)
        self.pass_on()
        self.front = self.FRONT()

    def pass_on(self):
        """Enemies that have only just come are still his alone, and would go with him. Those who fight get them now (camps.hand_over). If all of
        them are still loading, everything that is alive comes once more."""
        def living(group):
            return [enemy.prefab_id for enemy in group.members if group.owner.monsters.get(enemy.eid, 0) > 0]

        if not any(group.owner is self.session and not group.guests and living(group) for group in self.crowds):
            return
        if here := [one for one in self.fighters() if one.there()]:
            for one in here:
                one.session.camps.follow(self.crowds, self.field)
            return
        again, waiting = [(living(group), tuple(group.points[0])) for group in self.crowds if living(group)], self.waiting
        won = self.boss and not living(self.crowds[0])
        self.remove()
        if not won:
            self.waiting = [again, *waiting]

    def alive(self):
        return [enemy for group in self.crowds for enemy in group.members if group.owner.monsters.get(enemy.eid, 0) > 0]

    def remove(self):
        """Nobody is there any more."""
        for group in self.crowds:
            theirs = group.owner.enemies
            if group in theirs.groups:
                theirs.remove(group)
                theirs.groups.remove(group)
            camps.Camps.over(group)
        self.crowds, self.waiting = [], []

    def fight(self):
        alive = self.alive()
        if self.boss and self.crowds and not any(self.crowds[0].owner.monsters.get(enemy.eid, 0) > 0
                                                 for enemy in self.crowds[0].members):  # the others flee when he is dead
            self.remove()
            return self.done()
        if not self.waiting:
            return None if alive else self.done()
        if self.crowds and len(alive) > LEFT and not self.coming:
            return
        wave = self.waiting[0]
        while wave and (not alive or len(alive) + len(wave[0][0]) <= MOST):
            prefabs, place = wave.pop(0)
            group = self.session.enemies.come(None, prefabs, place, random.uniform(-math.pi, math.pi), None, {})
            self.session.camps.share(group, self.field)
            self.crowds.append(group)
            alive += group.members
        self.coming = bool(wave)  # the rest of a wave follows as soon as there is room
        if not wave:
            self.waiting.pop(0)


class Lines(Front):
    def __init__(self, turn=0):
        super().__init__()
        self.turn = turn  # how many bosses have been defeated: the groups of three come in turns
        self.stage = PLAYING
        self.number, self.progress = None, 0  # the fight that is there now; how many small fights are done
        self.next = None  # when the next fight begins, and which


class FrontLines(Fights):
    """Those of the area that a session's player is in. What he has for himself: whether he takes part, his chests and what he chooses there."""
    field, FRONT = "frontlines", Lines
    number, progress, next = map(shared, ("number", "progress", "next"))

    def __init__(self, session):
        self.session = session
        self.opening = None  # optional local choice for the next arrival only
        self.turn = {}  # space -> how many bosses he has defeated there: the groups of three come in turns
        self.shown = 0  # the fight that the client has as Gameplay_gameplayID
        self.corrected = False  # whether the client knows the real places (places)
        self.clear()

    def clear(self):
        """Another place. The client drops what was there."""
        self.data, self.area = None, None  # the WorldDataEntity; the row of the area
        self.front = Lines()
        self.joined, self.told = False, APART
        self.boxes = {}  # chest -> (its fight, when it goes)
        self.chosen = {}  # chest -> what the player wants from it

    def arrive(self):
        opening, self.opening = self.opening, None
        for eid in list(self.boxes):
            self.forget(eid)
        self.clear()
        self.show()
        if self.session.dungeon or not (area := bubbles().get(self.session.spaceno)) or not scripts() or not self.session.conditions.unlocked(UNLOCKED):
            return
        self.area = area
        if places() and not self.corrected:  # before it shows the first fight
            hotfix.send(self.session, hotfix.rows({"FlashEventData": [(number, number, {"position": place}) for number, place in places().items()]}))
            self.corrected = True
        self.data = self.session.create_in_space("WorldDataEntity", {
            "spaceid": self.session.space_id, "flashEventInfo": {"stage": PLAYING, "progress": 0, "events": {}}}, self.session.position)
        if there := self.meet():
            self.come(there)
            return
        turn = opening[1] if opening and opening[0] == self.session.spaceno else self.turn.get(self.session.spaceno, 0)
        self.front = Lines(turn)
        self.front.people.append(self)
        self.open(self.group()[0])

    def come(self, front):
        """Somebody else is there already: he finds it as it is."""
        self.front = front
        front.people.append(self)
        for path, value in ((["stage"], front.stage), (["progress"], front.progress), *(
                [(["events", self.number], {"eventID": self.number, "startTime": int(time.time())})] if self.number else [])):
            self.session.set_attr(self.data, ["flashEventInfo", *path], value)
        self.session.log(f"front lines: with {len(front.people) - 1} others, {self.number}")

    def group(self):
        if self.front.turn == FESTIVAL:
            return BLOOMING[self.session.spaceno][:-1]
        groups = self.area["normalEventGroups"]
        return groups[self.front.turn % len(groups)]

    # ---- what the client knows ----
    def info(self, *path, value):
        """For everybody."""
        if path == ("stage",):
            self.front.stage = value
        for one in self.front.people:
            one.session.set_attr(one.data, ["flashEventInfo", *path], value)

    def tell(self, status):
        """Whether he takes part in the fight: the client lists it on the left of the screen then."""
        if status != self.told:
            self.told, me = status, self.session.avatar_id
            self.session.set_props(me, {"FlashEvent_curJoinEventID": self.number if status == JOINED else 0})
            self.session.set_attr(me, ["FlashEvent_joinStatusMap", self.number], status)

    def open(self, number):
        """This fight is there from now on."""
        self.number, self.next = number, None
        for one in self.front.people:
            one.joined, one.told = False, APART
        self.info("events", number, value={"eventID": number, "startTime": int(time.time())})
        if self.boss:
            self.info("stage", value=BOSS_START)
        self.session.log(f"front lines: {event(number)['etsName']}")

    @property
    def boss(self):
        return event(self.number).get("eventType") == BOSS

    # ---- the fight ----
    def begin(self):
        others, self.joined = self.fighters(), True
        self.show()
        if others:  # he helps them
            return
        race = enemies.RACES.get(self.session.spaceno // 100, "Fallen")
        self.waiting = [list(wave) for wave in waves(event(self.number)["etsName"], race)]
        if self.boss and len(self.waiting) > 1:  # he is there from the beginning, and the others come to his help
            self.waiting[0] = self.waiting.pop() + self.waiting[0]

    def show(self):
        """The chest of a boss looks up its rewards with Gameplay_gameplayID: that is the boss while he fights and while his chest is there. If the
        player plays something else or looks for a team, it is the number of that (strikes.py)."""
        there = [self.number] if self.joined and self.boss else [number for number, _ in self.boxes.values() if event(number).get("eventType") == BOSS]
        number, other = there[0] if there else 0, self.session.strikes
        if other.gameplay or other.party or other.plan and other.until < math.inf:  # a plan that is through stays there
            self.shown = None
        elif number != self.shown:
            self.shown = number
            self.session.set_props(self.session.avatar_id, {"Gameplay_gameplayID": number})

    def give_up(self):
        """He goes away from the fight. It is over when nobody else is in it."""
        self.joined = False
        if not self.fighters():
            self.remove()

    def done(self):
        """The fight is won."""
        number, boss = self.number, self.boss
        self.remove()
        for one in self.front.people:
            if one.joined:  # each has a chest of his own
                one.treasure(number, boss)
            one.tell(APART)
        self.info("events", number, value=None)
        for one in self.front.people:
            one.joined = False
        self.number, now = None, time.monotonic()
        if boss:
            self.front.turn += 1
            for one in self.front.people:
                one.turn[one.session.spaceno] = self.front.turn
            self.progress = 0
            self.info("stage", value=BOSS_END)
            self.next = now + self.area["advancedEventCD"], self.group()[0]
            return
        self.progress += event(number).get("flashVal", 1)
        self.info("progress", value=self.progress)
        group = self.group()
        if self.front.turn == FESTIVAL:
            full, next_boss = self.progress >= len(group), BLOOMING[self.session.spaceno][-1]
        else:
            full, next_boss = self.progress >= self.area["advancedFlashVal"], self.area["advancedEventIDs"][0]
        self.next = now + PAUSE, next_boss if full else group[self.progress % len(group)]

    # ---- the chest ----
    def treasure(self, number, boss):
        """What he gets. Without a chest in the level script he gets it at once."""
        found, me = chest(event(number)["etsName"]), self.session.avatar_id.decode()
        if not found:
            self.session.rewards.give(event(number)["rewardID"])
            return
        key, thing = found
        props = dict(strikes.CHEST, GuideUI_avatars=[me]) if boss else {
            "Status_state": strikes.CLOSED, "BornStatus_bornState": 2, **strikes.usable(OPEN, 0, None)}
        if boss:
            props.update(gameplayRewardType="FlashEvent", gameplayRewardEnumDict={me: list(prizes(number))})
        eid = self.session.create_in_space(CHEST, {
            "belongEtsName": event(number)["etsName"], "entityKey": key, "charid": thing["Property"].get("charid"), **props}, spot(event(number)["etsName"], thing))
        self.boxes[eid] = number, time.monotonic() + STAYS * (3 if boss else 1)

    def choose(self, eid, kind):
        """The button that he has pressed at the chest of a boss; it opens a moment later (use)."""
        prize = prizes(self.boxes[eid][0]).get(kind) if eid in self.boxes else None
        if prize and (not prize.get("conditionID") or self.session.conditions.unlocked(prize["conditionID"])):  # from team level 46 on
            self.chosen[eid] = kind

    def use(self, eid):
        if eid not in self.boxes:
            return
        (number, _), times = self.boxes.pop(eid), 1
        prize, receipt = event(number)["rewardID"], None
        if event(number).get("eventType") == BOSS:
            kind = self.chosen.pop(eid, FREE)
            for item, price in (prizes(number)[kind].get("cost") or {}).items():
                if self.session.rewards.pay(int(item), price):
                    self.session.season.happened("DeleteItem", price, itemID=int(item), reason="RewardCost")  # TargetListenData 710207
                else:
                    kind = FREE  # he has no key
            self.session.rewards.tell()
            prize = prizes(number)[kind]["rewardID"]
            times = self.session.rewards.multiplied(eid, prizes(number)[kind])
            if names := RECEIPTS.get(self.area["destId"]):
                receipt = names[kind != FREE]
        self.show()
        self.session.set_props(eid, {"Status_state": strikes.OPENED})
        self.session.rewards.give(*[prize] * times)
        if receipt and times:
            if receipt != prize:  # rewards.give already reports the actual prize
                self.session.handbook.diaries.happened("ReceiveReward", 1, dict(rewardNo=receipt))
            self.session.handbook.receive(receipt)  # one chest, even with the reward multiplier
        self.session.later(5.0, self.session.step, functools.partial(self.gone, eid, self.session.space_id))

    def forget(self, eid):
        """A chest that nobody has opened, and what he had chosen there."""
        del self.boxes[eid]
        self.chosen.pop(eid, None)
        self.session.rewards.times.pop(eid, None)

    def gone(self, eid, space):
        if self.session.space_id == space:
            self.session.remove_entity(eid)

    def tick(self, now):
        if self.data is None or self.session.filled != self.session.space_id:
            return
        for eid in [eid for eid, (_, until) in self.boxes.items() if now > until]:
            self.forget(eid)
            self.session.remove_entity(eid)
        self.look()
        if self.next and now >= self.next[0]:
            if self.progress == 0:  # a new round
                self.info("stage", value=PLAYING)
                self.info("progress", value=0)
            self.open(self.next[1])
        self.show()
        if self.number is None or self.session.quests.inside:
            return
        away, row = math.dist(self.session.position, event(self.number)["position"]), event(self.number)
        if not self.joined and away < row["eventRange"] and not self.session.combat.dead:
            self.begin()
        elif self.joined and away > row["tipsRange"] + AWAY:
            self.give_up()
            self.look()
        self.tell(JOINED if self.joined else NEAR if away < row["tipsRange"] else APART)
        if self.joined and self.leads():
            self.fight()
        self.show()

    def there(self):
        return super().there() and not self.session.quests.inside

    def look(self):
        row = event(self.number) if self.number else {}
        self.see(row.get("position"), row.get("tipsRange", 0.0) + AWAY)


# TargetListenData 120097, 30731 and 93037 use the older names for the two kinds of boss chest.
RECEIPTS = {1002: ("Destination_flash_no_cost", "shandian_key"),
            1003: ("Destination2_flash_no_cost", "Destination2_shandian_key")}


def prizes(number):
    """{what the player can choose at the chest of a boss: {"rewardID", "cost"}}"""
    return combat.table("GameplayRewardData").get(str(number), {}).get("FlashEvent") or {FREE: {"rewardID": event(number)["rewardID"]}}


class Handlers:
    """The client's calls about the Front Lines, for GateSession. The server sees by itself how near the player is."""
    def cs_FlashEvent__OnEnterEventRange(self, eid, number, *rest):
        pass

    def cs_FlashEvent__OnEnterTipsRange(self, eid, number, inside, *rest):
        pass

    def cs_SetFEReward(self, eid, kind, *rest):
        self.frontlines.choose(eid, kind)
