"""Bulwark Ops (Activities > Season, docs/bulwark.md): enemies walk along a path to the base, and the player builds towers beside it. In the client
it is TowerDefense (Addons/TowerDefense).

Tables of the client: TowerDefDungeonConfData (gold, health of the base, how many towers), TowerDefWaveConfigData and TowerDefMonsterWaveData (who
comes in each round, and when), TowerDefMonsterConfigData (the enemies of each race), TowerDefensePerkGroupData (the race of a stage),
TowerExternalData, TowerInternalData and TowerBulletData (the towers). The level scripts have the places for the towers and the paths.

The server says whom a tower aims at, and since when. The client shows the rest by itself, but reports nothing: what a shot does is worked out
here and in towers.py."""
import math
import random
import time

import archive
import combat
import enemies
import missions
import season
from towers import Fight, Foe, Tower

TYPE = 37  # ActivityRuleData.gameplayType
ENTITY = "TowerDefenseDataEntity"
# These variants have the same map or tower sites and paths, but no wave list of their own.
WAVE_SOURCE = {3500111: 3500110, 3500205: 3500203, 3500206: 3500204}
EVOLUTION = 3500114
PRACTICE = {EVOLUTION: "Evolution practice", 3500301: "Bulwark PvP practice", 3500111: "Early endless practice",
            3500205: "Squad practice", 3500206: "Squad endless practice"}
STAGES = *PRACTICE, *range(3500101, 3500111), *range(3500201, 3500205)  # including the squad maps with waves, played solo
PATH, PLACE = "TowerDefenseBatchSpawn", "TowerCreator"
PREPARE = 45.0, 30.0  # seconds of preparation before the first round, and before the others; ours
GOLD = 43.5  # per goldWeight, from That1Guy: 348 for weight 8, 44 for weight 1
AFTER = 15.0  # seconds that a round has longer than its last enemy needs to the base; ours
SCHEDULE = "201005"  # UConst.ScheduleIDEnum.TOWERDEFENSE_CHALLENGE
ELEMENT, AFFIX, RACE = 1, 2, 5  # TowerDefensePerkData.type
AFFIXES = {2001: "invisibility", 2002: "shield", 2003: "fog", 2004: "warp"}  # its perks: the names in TowerDefMonsterHintData
LATE, STRONGER = 15, 1.2  # after so many rounds the endless stage always has the same wave. Its enemies have so many times the health of before; ours
GRANTS = 3  # rounds of the endless stage for one reward; from its page
CARDS, REFRESH = 3, 200  # what the shop shows, and what other cards cost (TowerCommonData.SHOP_REFRESH_COST)
CHIPS = range(59, 102)  # which ones of TowerShopData; there are older ones, too. Ours
TELL = 2.0  # seconds between two messages about the damage; ours
POLYMER, LYING = 9200023, 40  # ItemData: gold on the ground (TDCoinDrop). So many can lie there, from the texts of the towers
SPREAD = 2.0  # metres around the place where it falls; ours
RUNS = 4.0  # metres a second: who is faster runs; ours


def table(name):
    return combat.table(name)


def rule(gameplay):
    rules = table("TowerDefDungeonConfData")
    return rules.get(str(gameplay)) or (rules.get("3500110", {}) if gameplay == 3500111 else {})


def rounds(gameplay):
    waves = table("TowerDefWaveConfigData")
    return waves.get(str(gameplay)) or waves.get(str(WAVE_SOURCE.get(gameplay, gameplay)), {})


def layout(place):
    """Compare the numbered build sites and enemy routes before sharing a wave list."""
    paths, sites = {}, {}
    for thing in missions.script(place).values():
        if thing["Type"] == PATH:
            props = thing["Property"]
            paths[props["batchSpawnID"]] = missions.place(thing), [p["Property"]["node"] for p in props["bornPosList"]]
        elif thing["Type"] == PLACE:
            props = thing["Property"]
            sites[props.get("zoneID"), props["index"]] = missions.place(thing)
    return (paths, sites) if paths and sites else None


def dungeon(gameplay):
    """That of an activity, if we have its level script."""
    data = table("ActivityRuleData").get(str(gameplay), {})
    place = next(iter(data.get("dungeonList") or []), None) if data.get("gameplayType") == TYPE and int(gameplay) in STAGES else None
    if not place or not rule(int(gameplay)) or not rounds(int(gameplay)) or not missions.script(place):
        return None
    if source := WAVE_SOURCE.get(int(gameplay)):
        parent = rule(source).get("dungeonID")
        if not parent or not (paths := layout(place)) or paths != layout(parent):
            return None
    return place


def scripts():
    """For DRGATE_LEVELS (enemies.py)."""
    return [name for gameplay in STAGES for place in table("ActivityRuleData").get(str(gameplay), {}).get("dungeonList") or []
            for name in missions.names(place)]


def start(place):
    """Where he begins: (place, direction)."""
    things = missions.script(place)
    born = next(thing for thing in things.values() if thing["Type"] == missions.BORN)
    return tuple(missions.place(born)), math.radians(missions.turn(things, born))


def tower(number):
    return table("TowerInternalData").get(str(number), {})


def schedule():
    """Which enemies the endless stages have now (ScheduleMultipleData, extra.scheID): TowerDefense_scheAffixID. The last one goes on, as on the
    page of the client (ScheduleManager.GetCurTimeScheduleData)."""
    now = time.time()
    past = [(season.moment(row["startTime"]), row["extra"]["scheID"]) for row in table("ScheduleMultipleData").get(SCHEDULE, {}).values()]
    return max((one for one in past if one[0] <= now), default=(0, 0))[1]


def perks(gameplay, kind):
    """What a stage has (GetScheduleAffix of the client): [(number, perk)] of this type."""
    groups = table("TowerDefensePerkGroupData")
    own = groups.get(str(schedule()), {}).get(str(gameplay)) or groups.get("0", {}).get(str(gameplay), {})
    if not own and gameplay in WAVE_SOURCE:
        return perks(WAVE_SOURCE[gameplay], kind)
    found = [(number, table("TowerDefensePerkData").get(str(number), {})) for number in own.get("perkList", [])]
    return [(number, perk) for number, perk in found if perk.get("type") == kind]


def race(gameplay, index):
    """The race that a wave means (GetCurEnvRace of the client)."""
    found = [perk["race"] for _, perk in perks(gameplay, RACE)]
    return found[max(0, index - 1) % len(found)] if found else "Fallen"


def shield_tag(gameplay, wave):
    """Like raceIndex, elementShieldIndex selects a stage perk, starting at one."""
    index = wave.get("elementShieldIndex") or 0
    if index > 0:
        tags = [row.get("elementTag") for _, row in perks(gameplay, ELEMENT)]
        if index <= len(tags):
            return tags[index - 1]


def affix(gameplay, wave):
    """What some enemies of a wave have besides."""
    found = [AFFIXES[number] for number, _ in perks(gameplay, AFFIX)] if wave.get("monsterAffix") else []
    return found[max(0, wave["raceIndex"] - 1) % len(found)] if found else None


def kind(gameplay, wave):
    """Who comes in a part of a wave (TowerDefMonsterConfigData)."""
    rank, special = wave["rank"], bool(wave.get("feature"))
    found = table("TowerDefMonsterConfigData").get(race(gameplay, wave["raceIndex"]), [])
    return next((one for one in found if one["rank"] == rank and bool(one.get("feature")) == special), None) or next(
        (one for one in found if one["rank"] == rank), None)


class Bulwark:
    """The run of a session's player."""
    box = None  # there is no chest

    def __init__(self, session):
        self.session = session
        self.leave()

    def leave(self):
        self.gameplay, self.data, self.plan, self.until = None, None, None, 0.0
        self.gold, self.health, self.round, self.ready = 0, 0, 0, False
        self.creators, self.towers, self.paths = {}, {}, {}  # entity -> (name, place, yaw), entity -> Tower, number -> (entity, way)
        self.flights = {}  # batchSpawnID -> route for flying enemies
        self.walking = {}  # enemy -> Foe
        self.coming = []  # (when, what (TowerDefMonsterConfigData), its affix, shield tag, number of its path) for the rest of the round
        self.fight, self.now = Fight(self), 0.0
        self.tokens, self.cards, self.had = 0, [], []  # how many chips he can still have; which the shop shows, which he has
        self.talents, self.choices = [], []
        self.sold, self.told = 0.0, 0.0  # the damage of towers that are not there any more; when he has heard of the damage last

    @property
    def waves(self):
        return rounds(self.gameplay)

    def run(self):
        """The properties of its data entity, for the beginning."""
        gameplay, me = self.session.strikes.gameplay, self.session.avatar_id.decode()
        conf = rule(gameplay)
        return {"curRound": 0, "maxRound": len(rounds(gameplay)), "curHp": conf["hpLimit"],
                "maxHp": conf["hpLimit"], "curTowerCntLimit": conf["towerInitialLimit"], "prepareDuration": 0.0, "prepareTime": 0.0,
                "roundDuration": 0.0, "battleStartTime": 0.0, "battleEndTime": 0.0, "prepareSkipConfirmList": [], "curMonsterCounts": {1: 0},
                "avatarTowerDict": {me: self.offered()}, "zoneID2AvatarID": {1: me}, "scheAffixID": schedule()}

    def offered(self):
        """The towers that he can build."""
        return [table("TowerExternalData")[group]["refIDs"][star - 1] for group, star in self.session.archive.state()["stars"].items()]

    def tell(self, **props):
        self.session.set_props(self.data, props)

    def begin(self, data):
        self.leave()
        self.data, self.gameplay = data, self.session.strikes.gameplay
        self.plan, self.until = self.game(), time.monotonic() + 1.0

    def tick(self, now):
        if not self.data:
            return
        self.now = now
        self.spawn(now)
        self.arrive()
        self.fight.tick(now)
        for one in list(self.towers.values()):
            self.aim(one)
            self.fire(one, now)
        if self.walking and now >= self.told + TELL:
            self.told = now
            self.session.entity_call("TowerDefense.ServerDamageStatisticsTop4", self.damage(4), eid=self.session.avatar_id)
        if self.plan and now >= self.until:
            self.until = now + next(self.plan, math.inf)

    # ---- the course ----
    def game(self):
        session, conf = self.session, rule(self.gameplay)
        self.gold, self.health = conf["initGoldCnt"], conf["hpLimit"]
        self.mine(zoneID=1, towerCnt=0, goldCnt=self.gold, scheAffixID=schedule(), shopGoldCnt=0, itemList=[], itemPerkList=[],
                  shopItemInfo={"shopItem": [], "isFreeChoice": False})
        self.set_up()
        yield 1.0
        for number in range(1, len(self.waves) + 1):
            self.prepare(number)
            until = time.monotonic() + PREPARE[number > 1]
            # On entry the loading and season pages can hide the first offer.
            pending = number == 1 and self.evolution()
            while time.monotonic() < until and not self.ready:
                if pending and until - time.monotonic() <= 15.0:
                    self.offer_talents()
                    pending = False
                yield 0.2
            if pending:  # skipped the first preparation before its offer
                self.offer_talents(show=False)
            if self.choices:
                self.select_talent(self.choices[0])
            self.attack(number)
            while self.health > 0 and (self.coming or self.walking):
                yield 0.2
            if self.health <= 0:  # the last enemy can take the last point of health
                self.over()
                self.end(number - 1)
                return
            if self.gameplay not in PRACTICE:
                session.archive.round(self.gameplay, number, {one.data["groupID"] for one in self.towers.values()})
        session.log(f"bulwark: won, {self.health} left")
        self.over()
        yield 1.0
        self.end(len(self.waves), True)

    def end(self, rounds, won=False):
        """The base is lost, or all rounds are over. The endless stage gives its reward again for every few rounds."""
        if self.gameplay in PRACTICE:
            return self.session.strikes.won() if won else self.session.strikes.lost()
        endless = rule(self.gameplay).get("endLess")
        times = rounds // GRANTS if endless else int(won)
        self.session.archive.learn(archive.FINISHED * times)
        if not times:
            self.session.strikes.lost()
            return
        self.session.strikes.won()
        for _ in range(times - 1):
            self.session.rewards.won(self.gameplay, self.session.strikes.reward())

    def set_up(self):
        """The places for the towers, and where the enemies come from."""
        strikes, me, infos = self.session.strikes, self.session.avatar_id.decode(), {}
        things = missions.script(self.session.dungeon)
        for key, thing in things.items():
            props, name = thing.get("Property", {}), thing["Edit"].get("editName") or key
            if thing["Type"] == PLACE:
                strikes.create(PLACE, name, index=props["index"], zoneID=1, cost=props["cost"], autoActive=True, ownerID=me, curTowerid="", active=1)
                self.creators[strikes.things[name]] = name, tuple(missions.place(thing)), missions.turn(things, thing)
            elif thing["Type"] == PATH:
                strikes.create(PATH, name, zoneID=1)
                way = [list(missions.place(thing)), *(point["Property"]["node"] for point in props["bornPosList"])]
                self.paths[props["batchSpawnID"]] = strikes.things[name], way
                flight = things.get(props.get("flyPath"), {}).get("Property", {}).get("nodeList", [])
                if flight:
                    self.flights[props["batchSpawnID"]] = [way[0], *(point["Property"]["node"] for point in flight), way[-1]]
                infos[strikes.things[name].decode()] = {"zoneID": 1, "position": way[0], "secondPathZoneID": 0,
                                                        "effectPosOffset": props.get("effectPosOffset") or [0.0, 0.0, 0.0]}
        self.tell(batchSpawnInfos=infos)

    def evolution(self):
        return self.gameplay == EVOLUTION and bool(table("TowerAdvancePerkData"))

    def prepare(self, number):
        self.round, self.ready = number, False
        seconds = PREPARE[number > 1]
        shop = self.waves[str(number)].get("openShop")
        evolution = self.evolution()
        if shop and not evolution:
            self.deal()  # before the client knows of the round: it opens the shop then
        signs = {}
        for path, (eid, _) in self.paths.items():
            parts = self.parts(number, path)
            whom = [one for part in parts if (one := kind(self.gameplay, part))]
            signs[eid.decode()] = {"hasMonster": bool(parts), "round": number, "isHighPressure": False,
                                   "affixList": sorted({name for part in parts if (name := affix(self.gameplay, part))}),
                                   "abilityList": sorted({name for one in whom for name in one.get("monsterAbility") or ()})}
        self.tell(roundDuration=0.0, battleStartTime=0.0, curRound=number, prepareSkipConfirmList=[], batchSpawnRoundInfos=signs)
        self.tell(prepareDuration=seconds, prepareTime=time.time())
        if evolution and shop:
            self.offer_talents()

    def parts(self, number, path):
        """Who comes on a path in a round (TowerDefMonsterWaveData)."""
        return table("TowerDefMonsterWaveData").get(self.waves[str(number)].get(f"batchSpawnID{path}"), [])

    def route(self, path, one):
        way = self.paths[path][1]
        if "fly" in (one.get("monsterAbility") or ()):
            return self.flights.get(path, [way[0], way[-1]])
        return way

    def attack(self, number):
        now, last = time.monotonic(), 0.0
        self.coming = []
        for one in self.towers.values():
            one.before = one.dealt
        for path in self.paths:
            for part in self.parts(number, path):
                if not (one := kind(self.gameplay, part)):
                    continue
                way = self.route(path, one)
                far = sum(map(math.dist, way, way[1:]))
                tag = shield_tag(self.gameplay, part)
                for i in range(part["maxCount"]):
                    after = part["initInterval"] + i // part["spawnCount"] * part["interval"]
                    own = affix(self.gameplay, part) if random.random() < part["monsterAffixProb"] else None
                    self.coming.append((now + after, one, own, tag, path))
                    last = max(last, after + far / one["moveSpeed"])
        self.coming.sort(key=lambda one: one[0], reverse=True)
        self.session.log(f"bulwark: round {number}, {len(self.coming)} enemies")
        self.tell(prepareDuration=0.0, prepareTime=0.0, curMonsterCounts={1: len(self.coming)})
        self.tell(roundDuration=last + AFTER, battleStartTime=time.time())

    def over(self):
        self.coming = []
        for enemy in list(self.walking):
            self.session.enemies.vanish(enemy)
        self.walking.clear()
        for one in self.towers.values():
            self.at(one, [])

    # ---- the enemies ----
    def spawn(self, now):
        while self.coming and now >= self.coming[-1][0]:
            _, one, own, tag, path = self.coming.pop()
            way = self.route(path, one)
            side = random.uniform(-1.0, 1.0)  # they do not walk all in one line; ours
            way = [[x + side, y, z + side] for x, y, z in way]
            enemy = self.session.enemies.come("bulwark", [one["prefab"]], way[0], enemies.direction(way[0], way[1]), None, {}).members[0]
            enemy.led = enemy.marches = True  # one without a way has reached the base (arrive), so nothing may stop it
            self.walking[enemy] = Foe(enemy, one, own)
            self.fight.come(enemy, self.walking[enemy], STRONGER ** max(0, self.round - LATE))
            if tag:
                self.session.shields.tower_shield(enemy.eid, one["rank"], tag)
            self.session.enemies.walk(enemy, way[1:], enemies.RUN if one["moveSpeed"] > RUNS else enemies.WALK)
            enemy.speed = one["moveSpeed"]

    def displaced(self, enemy, pos):
        """Return to the furthest point reached, even if pushed again during the return."""
        foe = self.walking.get(enemy)
        if not foe or not enemy.way or not math.dist(pos, enemy.pos):
            return
        if foe.rejoin is None or len(enemy.way) <= foe.remaining:
            foe.rejoin, foe.remaining = list(enemy.pos), len(enemy.way)
        back = None if "fly" in foe.can else self.session.enemies.ground.way(pos, foe.rejoin)
        enemy.way = [*(back or [foe.rejoin]), *enemy.way[-foe.remaining:]]
        self.session.entity_call("SetMoveNavPath", [pos, *enemy.way], eid=enemy.eid)

    def arrive(self):
        for enemy in [enemy for enemy in self.walking if not enemy.way]:
            one = self.walking.pop(enemy).data
            self.session.monsters[enemy.eid] = 0.0
            self.session.remove_entity(enemy.eid)
            self.health = max(0, self.health - one["subBaseHP"])
            self.tell(curHp=self.health, curMonsterCounts={1: len(self.coming) + len(self.walking)})

    def taken(self, enemy, amount):
        """What is left of a hit, by a tower or by the player."""
        return self.fight.taken(enemy, amount) if self.data else amount

    def killed(self, enemy):
        """An enemy is dead, by a tower or by the player."""
        if one := self.walking.pop(enemy, None):
            self.pay(math.floor(one.data["goldWeight"] * GOLD + 0.5))
            if self.now < one.golden:
                self.drop(enemy.pos, 3 * self.fight.minted)
            if (more := one.data.get("shopGoldCnt")) and not self.evolution():  # a boss
                self.tokens += more
                self.mine(shopGoldCnt=self.tokens)
            self.tell(curMonsterCounts={1: len(self.coming) + len(self.walking)})

    def pay(self, gold):
        self.gold += gold
        self.mine(goldCnt=self.gold)

    def drop(self, place, number):
        """Polymer falls there."""
        ground = self.session.rewards.ground
        for _ in range(min(number, LYING - sum(item == POLYMER for item in ground.values()))):
            turn, away = random.uniform(0, 2 * math.pi), random.uniform(0.0, SPREAD)
            self.session.rewards.lay(POLYMER, (place[0] + away * math.sin(turn), place[1], place[2] + away * math.cos(turn)))

    def pick(self):
        """The player has picked up one."""
        if self.data:
            self.pay(table("ItemData")[str(POLYMER)]["itemArgs"]["cnt"])

    def spot(self, one):
        """A place in reach of a tower where the player can walk: on the way of the enemies, or else at the tower."""
        spots = []
        for _, way in self.paths.values():
            for a, b in zip(way, way[1:]):
                spots += [[p + (q - p) * i / 8 for p, q in zip(a, b)] for i in range(9)]
        return random.choice([spot for spot in spots if math.dist(spot, one.place) < one.reach] or [one.place])

    def mine(self, **props):
        self.session.set_props(self.session.avatar_id, {"TowerDefense_" + name: value for name, value in props.items()})

    # ---- the shop: "Chip Decryption" ----
    def offer_talents(self, show=True):
        """One free pick. Only show upgrades that apply to at least one available tower."""
        groups = {str(tower(number)["groupID"]) for number in self.offered()}
        elements = {table("TowerExternalData")[group]["element"] for group in groups} | {4}
        pool = [row for row in table("TowerAdvancePerkData").values()
                if row["isEffect"] and row["itemID"] not in self.talents and (
                    groups.intersection(row["tagList"]) or elements.intersection(row.get("element", [])))]
        self.choices = []
        while pool and len(self.choices) < CARDS:
            item = random.choices(pool, [row["weight"] for row in pool])[0]
            pool.remove(item)
            self.choices.append(item["itemID"])
        if show and self.choices:
            self.session.entity_call("TowerDefense.ShowTalentSelection", self.choices, eid=self.session.avatar_id)

    def select_talent(self, number):
        if type(number) is not int or number not in self.choices:
            return
        self.choices = []
        self.talents.append(number)
        self.fight.talent(table("TowerAdvancePerkData")[str(number)])
        self.adjust()
        self.session.entity_call("TowerDefense.OnTalentSelected", number, eid=self.session.avatar_id)

    def deal(self):
        """Other cards: which kind (shopItemPickData), and then which chip of it. Only such as are of use for his towers, and each once."""
        groups = [tower(number)["groupID"] for number in self.offered()]
        tags = {0} | {tag for group in groups for tag in table("TowerExternalData")[str(group)]["shopTagList"]}
        stars = {tower(number)["groupID"]: tower(number)["star"] for number in self.offered()}
        left = [one for one in table("TowerShopData").values() if one["itemID"] in CHIPS and one["itemID"] not in self.had and (
            stars.get(one["effectTowerGroup"], 0) >= one["starLimit"] if "effectTowerGroup" in one else tags & {*one["tagList"]})]
        self.cards = []
        while left and len(self.cards) < CARDS:
            chance = rule(self.gameplay)["shopItemPickData"]
            kinds = [group for group in chance if chance[group] and any(one["itemGroupID"] == int(group) for one in left)]
            group = random.choices(kinds, [chance[group] for group in kinds])[0]
            one = random.choice([one for one in left if one["itemGroupID"] == int(group)])
            left.remove(one)
            self.cards.append(one["itemID"])
        self.mine(shopItemInfo={"shopItem": [{"itemID": card, "isValid": True, "isLock": False} for card in self.cards], "isFreeChoice": False})

    def buy(self, card):
        cost = table("TowerShopData").get(str(card), {}).get("costCnt", 0)
        if card not in self.cards or cost > self.tokens:
            return
        self.had.append(card)
        self.fight.chips = [table("TowerShopData")[str(one)]["perkID"] for one in self.had]
        self.tokens -= cost
        self.deal()
        self.mine(shopGoldCnt=self.tokens, itemList=list(self.had), itemPerkList=list(self.fight.chips))
        self.adjust()

    # ---- the towers ----
    def adjust(self):
        """Their range and their pace, when there is another chip or another aura."""
        for one in self.towers.values():
            now = self.fight.adjust(one)
            if now != one.synced:
                one.synced = now
                self.at(one, [])
                self.session.set_props(one.eid, {"syncAttrDict": now})

    def build(self, creator, number):
        cost = tower(number).get("uplevelCnt", {}).get("1")
        if creator not in self.creators or number not in self.offered() or cost is None or cost > self.gold or any(
                one.creator == creator for one in self.towers.values()) or len(self.towers) >= rule(self.gameplay)["towerInitialLimit"]:
            return
        _, place, yaw = self.creators[creator]
        one = Tower(None, creator, number, place)
        eid = self.session.create_in_space("BaseTower", {
            "groupID": tower(number)["groupID"], "towerID": number, "ownerID": self.session.avatar_id.decode(), "targetIDList": [],
            "beginAttackTime": 0.0, "creatTime": time.time(), "syncAttrDict": {}, "itemPerkList": [], "level": 1,
            "defaultYaw": math.radians(yaw), "alwaysAttackRPC": False, "hookEntityID": "", "rotation": [0.0, yaw, 0.0]}, place)
        one.eid, self.towers[eid] = eid, one
        self.session.set_props(creator, {"curTowerid": eid.decode()})
        self.pay(-cost)
        self.mine(towerCnt=len(self.towers))
        self.adjust()

    def on(self, creator):
        """The tower that stands there."""
        return next((one for one in self.towers.values() if one.creator == creator), None)

    def upgrade(self, creator):
        one = self.on(creator)
        cost = one and one.data["uplevelCnt"].get(str(one.level + 1))
        if cost and cost <= self.gold:
            one.level += 1
            self.session.set_props(one.eid, {"level": one.level})
            self.pay(-cost)
            if self.gameplay not in PRACTICE:
                self.session.triumphs.happened("TowerDefTowerUpgrade", level=one.level)

    def sell(self, creator):
        if one := self.on(creator):
            self.pay(int(one.worth * table("TowerExternalData")[str(one.data["groupID"])]["sellWeight"]))
            del self.towers[one.eid]
            self.sold += one.dealt
            self.session.set_props(creator, {"curTowerid": ""})
            self.session.remove_entity(one.eid)
            self.mine(towerCnt=len(self.towers))
            self.adjust()

    def reach(self, one, enemy):
        if enemy not in self.walking or enemy.immune or not self.fight.seen(enemy):
            return False
        return math.dist((one.place[0], one.place[2]), (enemy.pos[0], enemy.pos[2])) < one.reach

    def aim(self, one):
        """Whom it shoots at: those that it aims at already, as long as they are near, and then as its table says."""
        if self.fight.blind(one):
            if one.targets:
                self.at(one, [])
            return
        many = 1 + one.data.get("extraTargetMaxNum", 0)
        kept = [enemy for enemy in one.targets if self.reach(one, enemy)]
        if len(kept) < many:
            others = [enemy for enemy in self.walking if enemy not in kept and self.reach(one, enemy)]
            how = one.data["targetSelectMethod"]
            others.sort(key=(lambda enemy: -self.session.monsters[enemy.eid]) if how == "HpHigh" else
                        lambda enemy: math.dist(enemy.pos, one.place) * (-1 if how == "Far" else 1))
            if how == "Buff":  # who is shielded, or not marked yet
                others.sort(key=lambda enemy: self.fight.last(one, self.walking[enemy]))
            kept += others[:many - len(kept)]
        if kept != one.targets:
            self.at(one, kept)

    def at(self, one, targets):
        if targets and not one.targets:
            one.began, one.shot = time.monotonic(), 0
            self.session.set_props(one.eid, {"beginAttackTime": time.time()})
        one.targets = targets
        self.session.set_props(one.eid, {"targetIDList": [enemy.eid.decode() for enemy in targets]})

    def fire(self, one, now):
        while one.targets and now >= one.began + one.when(one.shot) + one.data["fireAnimTime"] / one.pace:
            one.shot += 1
            self.fight.shoot(one, now)

    def damage(self, most):
        """The page with the damage: of the player [name, character, damage], and of the towers [number, group, tower, level, damage]."""
        whole, session = sum(self.session.strikes.counts[rank] for rank in {*combat.DEALT}), self.session
        towers = sorted(self.towers.values(), key=lambda one: -one.dealt)
        mine = max(0.0, whole - self.sold - sum(one.dealt for one in towers))
        rows = {one.eid.decode(): [i, one.data["groupID"], one.number, one.level, round(one.dealt)] for i, one in enumerate(towers)}
        return {"total": round(whole), session.avatar_id.decode(): [session.avatar.get("name", ""), session.characters.role, round(mine)],
                **dict(list(rows.items())[:most])}


class Handlers:
    """What the client asks for."""
    def cs_SyncServerTimeCB(self, eid, *rest):
        self.entity_call("TickLoopSyncTime", time.time(), eid=eid)

    def cs_CreateTower(self, eid, number, *rest):
        self.bulwark.build(eid, number)

    def cs_UpgradeTower(self, eid, *rest):
        self.bulwark.upgrade(eid)

    def cs_DestroyTower(self, eid, *rest):
        self.bulwark.sell(eid)

    def cs_TowerDefense__ConfirmSkipPreparation(self, eid, *rest):
        self.bulwark.ready = True
        self.bulwark.tell(prepareSkipConfirmList=[self.avatar_id.decode()])

    def cs_TowerDefense__GetDamageStatisticsPrepareRound(self, eid, *rest):
        """What each tower has done in the last round."""
        self.entity_call("TowerDefense.ServerDamageStatisticsPrepareRound", {
            one.eid.decode(): round(one.dealt - one.before) for one in self.bulwark.towers.values()}, eid=self.avatar_id)

    def cs_TowerDefense__GetDamageStatisticsAll(self, eid, *rest):
        self.entity_call("TowerDefense.ServerDamageStatistics", self.bulwark.damage(99), eid=self.avatar_id)

    def cs_TowerDefense__SelectTalent(self, eid, number, *rest):
        self.bulwark.select_talent(number)

    def cs_TowerDefense__ShowTalentList(self, eid, *rest):
        if self.bulwark.evolution():
            self.entity_call("TowerDefense.OnTalentListSync", list(self.bulwark.talents), eid=self.avatar_id)

    def cs_TowerDefense__BuyItem(self, eid, card, *rest):
        self.bulwark.buy(card)

    def cs_TowerDefense__RefreshShopItems(self, eid, *rest):
        if self.bulwark.cards and self.bulwark.gold >= REFRESH:
            self.bulwark.pay(-REFRESH)
            self.bulwark.deal()
