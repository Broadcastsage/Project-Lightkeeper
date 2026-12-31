"""Showdown on the Leviathan (Activities > Season, docs/leviathan.md): the raid of Season 7, in four parts that are activities of their own.

The level scripts (SCRIPTS) have the places of everything, and their folders say what belongs to which part. The groups of enemies are
named after who is in them (KINDS). What one has to do in each part comes from the texts of the client and from a video of a run
(docs/leviathan.md says which). The numbers are ours: they are for one player, where the live game had six."""
import functools
import math
import random
import time

import combat
import gate
import gifts
import ground
import missions
import orbs
import solo
import strikes

TYPE, ENTITY = 999, "RaidLeviathanDataEntity"  # ActivityRuleData.gameplayType
SCRIPTS = "LeviathanFlagship", "LeviathanFlagship3"  # the second one is that of the Normal Fair Play Mode
PROW, NARROW, CORNERED, ENDGAME = 1, 2, 3, 4  # the last digit of the dungeon
FOLDERS = {PROW: "Part1", NARROW: "Part3", CORNERED: "Part4", ENDGAME: "Part2"}  # what belongs to them in the level script
TITLES = {PROW: "1843771231", NARROW: "553828879", CORNERED: "1011863071", ENDGAME: "1834716581"}
ARC, SOLAR, VOID = ELEMENTS = 1, 2, 3  # as in fragmentNumMap
NAMES = {ARC: "电弧", SOLAR: "烈日", VOID: "虚空"}
CRYSTAL = {ARC: 3565, SOLAR: 3566, VOID: 3567}  # BuffInfo: the player has a crystal of this element
WARD = {ARC: 3548, SOLAR: 3550, VOID: 3552}  # the same: an enemy cannot be hurt, and looks like that
GAZE, INTERDICT = 3572, 3575  # Leviathan's Gaze, and "he cannot take another crystal"
# The device's level data names no model, and the client cannot make it without one: the shape without a model of legacy.SHAPE. Its size is ours
SHAPE = {"charid": "s3127", "configureRBData": True, "shapeType": 1, "shapeArgs": [2.0, 0.0, 0.0], "shapeOffset": [0.0, 0.6, 0.0],
         "scaleVec3": [1.0, 1.0, 1.0]}
MOTES = {9200030: ARC, 9200031: SOLAR, 9200032: VOID}  # ItemData: "Leviathan Drop"

# The texts of the client
LIGHT, SEEK, ORBS, BREAK, BOSS = "3529324140", "347924342", "4094074977", "979977417", "1244168356"
BEAST, DEVICE, SIX, STOKE = "760034292", "4218335861", "3304286664", "1469089162"
DIMS, APPEARED, SEWERS, SHIELD = "de00039", "de00033", "de00036", "de00035"  # MessageData

SHOWN, WARNED = 9.0, 5.0  # seconds that the braziers show their element, and after how many the client says that they go out; from the video
GAZES, MOST_GAZE, PAIN = 4.5, 10, 90.0  # seconds from one stack to the next, from the video; the most (BuffInfo), and what more costs him (ours)
WARM, REACH, TOUCH = 9.0, 4.5, 3.0  # metres: so near a fire helps against the gaze, one is at a brazier, and one picks up a crystal; ours
SEES, HIGH, LATE = 55.0, 30.0, 45.0  # metres: so near enemies come; seconds without any after which the next ones come to him; ours
CROWD, ALONE, TEAM = 14, 0.5, 6  # so many enemies at the same time, and so much of their damage for one player; ours. The raid is for six
AROUND = 8.0  # metres: so near an area is no place where one has to be; ours
GRAND_CORNERED = 200903  # six charges against Dadaak (#362)
GRAND_NARROW, GRAND_FULL = 200902, 20  # Grandmaster and Challenge (#362)
FULL, EACH = 9, 3  # motes for a brazier, and what an enemy leaves: 3 in the video, the other one is ours
AROUND_DEVICE = 14.0  # metres: enemies as near as that wear the device down; ours
WEARS = 5.0  # seconds in which the device loses one hundredth while there are enemies around it; ours
FIRES = {ARC: "e32407", SOLAR: "e32517", VOID: "e32519"}

# Who a group is, by its name: the first that fits. Those with two words for how strong they are are at the end
KINDS = (("火枪", "Incendior_MagmaThrower"), ("狙击", "Psion_SniperRifle"), ("枪", "Legionary_SlugRifle"), ("盾", "Phalanx_SlugRifle"),
         ("刀哥", "Gladiator_Cleaver"), ("十夫长", "Centurion_Bolter"), ("百夫长", "Centurion_BFG"), ("蝎子", "Scorpius_Default"),
         ("狗子", "WarBeast_Default"), ("高速勇士", "Centurion_BFG_Shinka_AOE"), ("触手", None))
TENTACLE = "DC_Cabal_Ahamkara_Tentacle"

# The six braziers. In the Prow they are where the script has a fire at the beginning ("初火"), in the Endgame where a Scorpius stands on each
BRAZIERS = {
    PROW: ((875.7, -117.7, -1617.1), (890.5, -117.7, -1617.1), (875.7, -117.7, -1586.9), (890.5, -117.7, -1586.9),
           (868.0, -116.4, -1744.3), (898.2, -116.4, -1744.4)),
    ENDGAME: ((919.8, -74.0, -1815.3), (844.6, -74.0, -1815.3), (890.6, -74.0, -1798.7), (875.3, -74.0, -1798.7),
              (858.6, -74.0, -1801.4), (905.8, -74.0, -1801.4))}
# Where the crystals lie. The script has them all in one place: in the video they are hidden. These are ours, at other things of the script:
# at both ends of the lower corridor, where the two cannons lead, and on the stairs at the sides
HIDDEN = {PROW: (((883.5, -138.3, -1650.0), (883.5, -138.3, -1733.0)), ((873.7, -120.1, -1698.1), (893.3, -120.1, -1653.8)),
                 ((857.7, -108.2, -1756.3), (908.6, -108.2, -1756.3))),
          ENDGAME: ((889.3, -93.1, -1787.9), (884.2, -84.7, -1991.8), (940.2, -85.7, -1806.6), (828.8, -85.7, -1802.8),
                    (969.6, -130.7, -1778.9), (800.4, -130.7, -1776.9))}
SEWER, CENTRE = (884.2, -84.7, -1991.8), (884.4, -79.2, -1809.0)  # the crystal down there, and the device
STANDS = {SOLAR: (897.4, -56.0, -1878.8), ARC: (898.4, -10.8, -1898.1), VOID: (872.6, -57.1, -1875.0), None: (868.1, -10.9, -1898.1)}


# The Endgame in Grandmaster Fair Play and the Endgame Challenge (Leviathan.grand). The rules are from a video of a run in Grandmaster, the places from
# the level script, which has the same things for the other modes. docs/leviathan.md has more
GRAND = 200904
GRAND_PROW, BRIEF = 200901, 5.0  # Grandmaster and Challenge, seconds to remember the elements (#362)
PLATFORMS = (898.2, -67.7, -1784.3), (868.1, -67.7, -1784.3)  # on top of the two pillars: "输出站台". Their large fire is the bubble
FLANKS = (969.6, -131.7, -1778.9), (800.4, -131.7, -1776.9), (1007.7, -86.9, -1874.7), (760.7, -86.7, -1873.2)  # the four Shinkas; ours, at others of the script
LURKS = (889.3, -93.1, -1787.9), (940.2, -85.7, -1806.6), (828.8, -85.7, -1802.8), SEWER  # where the two hidden crystals can be; all but the first ours
LEVEL = 2.0  # so far above or below the floor of the nearest place a Shinka still leaves the crystal where it dies; ours
KEY, LAST = (884.4, -78.8, -1809.0), (884.4, -73.4, -1809.0)  # "右侧密钥", and the crystal that comes after the run
ACCESS, GRAB = 1000028, 41  # as in Break In (courses.py): the player has the key, and what the button says
WIDE, TALL = 6.0, 9.0  # metres: so near the middle of a bubble one is in it, and so far above or below; ours
TRIAL, SLOWER = 15.0, 2.5  # seconds for the run over the six braziers, from the video, and how many times that for one player (ours)
CHANGES = 20.0  # seconds until the boss has the other shield, from the video: it changed once
RARER = 2.0  # so many times the seconds between two stacks of the gaze for one player: he has all the ways to go alone; ours
SEEN_AT = 3, 4  # so many small braziers burn when the first and the second hidden crystal come; ours


def part(place):
    return place % 10


def shut(place):
    """The areas where one has to turn back or dies that the client shall not watch in this part. Those that the script does not have from the
    start belong to single parts, but it does not say to which: we leave out the ones that a player or an enemy of this part comes near."""
    number, folder = part(place), FOLDERS[part(place)]
    crystals = [spot for group in HIDDEN.get(number, ()) for spot in (group if isinstance(group[0], tuple) else (group,))]
    spots = [*BRAZIERS.get(number, ()), *(STANDS.values() if number == NARROW else ()), *crystals, start(place)[0],
             *((*PLATFORMS, *FLANKS, *LURKS) if place == GRAND else ()),
             *(missions.place(thing) for path, (_, thing) in paths(place).items() if path.startswith(f"战斗/{folder}/Monster"))]
    things = missions.script(place)
    return {key for name in combat.table("DungeonData").get(str(place), {}).get("startEvent", [])
            for key, area in combat.table("Ets2Data/OfflineLandMineData").get(name, {}).items()
            if things.get(key, {}).get("Edit", {}).get("isStartEntity") is False
            and any(missions.inside({**area, "scaleXYZ": [size + AROUND for size in area["scaleXYZ"]]}, spot) for spot in spots)}


def raid(place):
    """Whether a dungeon is a part of this raid."""
    return missions.names(place)[:1] in ([one] for one in SCRIPTS)


def dungeon(gameplay):
    """That of an activity, if we have its level script."""
    rule = combat.table("ActivityRuleData").get(str(gameplay), {})
    place = next(iter(rule.get("dungeonList") or []), None) if rule.get("gameplayType") == TYPE else None
    return place if place and raid(place) and missions.script(place) else None


def fair_level(gameplay, place):
    """Three Leviathan variants use the same fixed level. The Challenge shares maps but uses a different power rule."""
    rule = combat.table("ActivityRuleData").get(str(gameplay), {})
    if rule.get("gameplayType") == TYPE and place in (rule.get("dungeonList") or ()):
        scene = combat.table("CombatSceneData").get(rule.get("combatSceneId"), {})
        if scene.get("powerEffectType") == 3 and not scene.get("dynamicLevel") and scene.get("level"):
            level = scene["level"][0]
            if str(level) in combat.table("RoleTeamLevelData"):
                return level
    return None


def scripts():
    """For DRGATE_LEVELS (enemies.py)."""
    return [*SCRIPTS]


@functools.lru_cache(None)
def paths(place):
    """{the names of the folders and its own: (key, thing)}. Two parts have the same names."""
    things, found = missions.script(place), {}
    for key, thing in things.items():
        names, at = [], thing
        while at:
            names.append(at["Edit"].get("editName") or "")
            at = things.get(at["Edit"].get("parent"))
        found["/".join(names[::-1])] = key, thing
    return found


@functools.lru_cache(None)
def who(name):
    """The enemy that a group is named after."""
    kind = next((kind for word, kind in KINDS if word in name), "Legionary_SlugRifle")
    if kind is None or "Shinka" in kind:
        return "Common_Cabal_" + kind if kind else TENTACLE
    tier = "Head" if name.startswith("H") or "双倍" in name else "Elite" if "E" in name or "黄血" in name else "Normal"
    known = combat.table("BasePrefab/MonsterPrefab")
    if kind == "Psion_SniperRifle" and tier == "Head":
        return "M13_Cabal_Psion_SniperRifle_Head"
    return next(prefab for prefab in (f"Common_Cabal_{kind}_{level}" for level in (tier, "Elite", "Head", "Normal")) if prefab in known)


@functools.lru_cache(None)
def people(place, folder):
    """Everybody in a folder: [(name, prefab, spot, direction)]."""
    things = missions.script(place)
    return [(name.rsplit("/", 1)[1], thing.get("PrefabID") or who(name.rsplit("/", 1)[1]), tuple(missions.place(thing)),
             math.radians(missions.turn(things, thing))) for name, (_, thing) in paths(place).items()
            if name.startswith(f"战斗/{FOLDERS[part(place)]}/{folder}") and thing["Type"] in ("BatchSpawn", "Monster")]


def start(place):
    """Where he begins: (place, direction)."""
    x, y, z, yaw, *_ = combat.table("DungeonData")[str(place)]["bornPos"]["2"]
    return (x, y, z), yaw


class Fragment(orbs.Orb):
    """A teammate in the path of a thrown orb can catch it in the Narrow Encounter."""
    CATCH = 1.0  # metres from the chest, ours
    CLEAR = 2.0  # leave the thrower's hands before checking for a catch

    def __init__(self, session, element, home, hit, stand=None):
        self.stand = stand
        super().__init__(session, element, home, hit)

    def props(self, away):
        props = super().props(away)
        if self.stand and not away:
            props["candlelabrumID"] = self.stand.decode()
        return props

    def fly(self, spot):
        super().fly(spot)
        if not self.flies or self.holder.position is None or math.dist(spot, self.holder.position) < self.CLEAR:
            return
        closest, distance = None, self.CATCH
        for player in self.session.crew.standing():
            if player is self.holder or player.position is None:
                continue
            x, y, z = player.position
            away = math.dist(spot, (x, y + orbs.HIGHER, z))
            if away < distance:
                closest, distance = player, away
        if closest:
            # Stop the missile on all clients. Late hits and motion reports for the old
            # entity cannot move the fragment out of the new owner's hands.
            self.lie(tuple(closest.position))
            self.take(closest)


class Leviathan:
    """The run of a session's player. If there are several (crew.py), the raid is that of the host: his fires, crystals, enemies and tasks. What he
    carries (held, motes) and Leviathan's Gaze is each player's own."""
    def __init__(self, session):
        self.session, self.orb = session, None
        self.buffs = set()  # those that his client shows on him. They are not of a place, so `leave` keeps them
        self.leave()

    def leave(self):
        if self.orb:
            self.orb.put_away()
        self.data, self.plan, self.until, self.place = None, None, 0.0, None
        self.fires, self.lit = {}, {}  # brazier -> the entity of its fire; -> the element that it burns with
        self.delivered = set()  # players who have lit a brazier in the Grandmaster Prow
        self.crystals = {}  # entity -> (element, spot)
        self.held = None  # the element of the crystal or the energy that he carries
        self.gaze, self.stares = 0, math.inf  # how often he has been looked at, and when that happens again
        self.wards = {}  # enemies with a shield: id -> (enemy, element)
        self.least = None, 0.0  # the boss, and the share of his health that he keeps in this part of the fight
        self.motes, self.filled = {}, {}  # those that he carries; those in a brazier of the Narrow Encounter
        self.resupply = None  # a missing element for a short team after the original enemies are gone
        self.orb = None  # the Narrow orb or the current throw in Cornered
        self.stands = []  # pedestals for the orbs of Narrow and Cornered
        self.charges = []  # the unused charges in Cornered
        self.to_come, self.quiet = [], 0.0  # enemies that wait until he is near; since when nobody has been there
        self.tasks, self.device, self.health, self.wears = [], None, 100, math.inf
        self.drops = []  # the elements of the crystals that the Shinkas of the Endgame leave (grand)
        self.shield = None  # the element of the boss's shield there, while it is up
        self.key, self.keyed = None, False  # the key that lies there; somebody has it
        self.keeper = self  # who that is

    @property
    def lead(self):
        """That of the host."""
        return self.session.crew.lead.leviathan

    def team(self):
        """Those of all players."""
        return [one.leviathan for one in self.session.crew.members()]

    def up(self):
        """Those who are there and alive."""
        return [one.leviathan for one in self.session.crew.standing() if one.position is not None]

    def nearest(self, spot):
        """How far the player who is nearest is from there."""
        return min((math.dist(one.session.position, spot) for one in self.up()), default=math.inf)

    @property
    def harder(self):
        """What a hit of an enemy counts."""
        return solo.between(self.session, ALONE, TEAM) if self.lead.data else 1.0

    @property
    def box(self):
        """The name of the chest."""
        return f"{FOLDERS[part(self.session.dungeon)].lower()}通关宝箱"

    def run(self):
        """The properties of its data entity, for the beginning."""
        return {"avatarFragmentData": {one.avatar_id.decode(): {"fragmentNumMap": dict.fromkeys(ELEMENTS, 0)} for one in self.session.crew.members()}}

    def begin(self, data):
        self.leave()
        self.data, self.place = data, self.session.dungeon
        for one in self.session.crew.members():
            one.back = start(self.place)
        spots = [spot for _, _, spot, _ in people(self.place, "")]
        for a, b in ground.lanes([start(self.place)[0], *spots]):
            self.session.enemies.ground.learn(a, b, 1)
        self.plan = {PROW: self.prow, NARROW: self.narrow, CORNERED: self.cornered, ENDGAME: self.grand if self.place == GRAND else self.endgame}[
            part(self.place)]()
        self.until = time.monotonic() + 1.0

    def welcome(self, one):
        """Somebody comes back after a lost connection, with nothing in his hands."""
        one.back = start(self.place)
        self.session.set_attr(self.data, ["avatarFragmentData", one.avatar_id.decode()], {"fragmentNumMap": dict.fromkeys(ELEMENTS, 0)})

    def tick(self, now):
        if self.charges:
            for charge in self.charges:
                charge.tick(now)
        elif self.orb:
            self.orb.tick(now)
        if self.plan and now >= self.until:
            self.until = now + next(self.plan, math.inf)
        if self.data and self.up():
            self.take()
            self.stare(now)
            if now > self.wears and any(math.dist(enemy.pos, CENTRE) < AROUND_DEVICE for enemy in self.session.enemies.alive()):
                self.wears = now + WEARS
                self.wear()

    # ---- what stands there ----
    def make(self, name, spot=None, **props):
        """A thing of the level script, or the same somewhere else."""
        things = missions.script(self.place)
        key, thing = paths(self.place)[f"战斗/{FOLDERS[part(self.place)]}/{name}"]
        return self.session.create_in_space(thing["Type"], {**missions.ids(things, key), **props}, spot or missions.place(thing))

    def near(self, spot, metres):
        """Whether this player is there."""
        return math.dist(self.session.position, spot) < metres

    def anybody(self, spot, metres):
        return self.nearest(spot) < metres

    def tell(self, *texts, at=None):
        """What he has to do now. at: with a mark in the world."""
        for node in self.tasks:  # what the host is told about these the others are told, too (crew.CALLS)
            self.session.entity_call("Task.EndEtsTaskNode", node, True, eid=self.session.avatar_id)
        self.tasks = [f"leviathan{next(self.session.combat.numbers)}" for _ in texts]
        for node, text in zip(self.tasks, texts):
            title = TITLES[part(self.place)]
            self.session.entity_call("Task.StartEtsTaskNode", node, 1, {
                "taskTitle": title, "nodeTitle": title, "nodeDesc": text, "style1_type": "Text", "guideModType": int(bool(at)),
                "targetType": 1, "position": list(at or self.session.position), "shapeType": 1, "range": 0.1}, {}, eid=self.session.avatar_id)

    def say(self, message):
        for one in self.session.crew.members():
            one.entity_call("ShowTipsByMessageID", message, eid=one.avatar_id)

    def buff(self, eid, number, stacks=1):
        """The client shows it. 0 stacks: not any more."""
        me = self.session.avatar_id.decode()
        if eid == self.session.avatar_id:
            if not stacks and number not in self.buffs:  # the client reports an error when it has to take away what is not there
                return
            (self.buffs.add if stacks else self.buffs.discard)(number)
        if stacks > 1:  # it has the buff already
            self.session.set_attr(eid, ["BuffLite_syncBuffData", number, "stackNum"], stacks, gate.PROP_INT)
            return
        for name, value in (("syncBuffData", {"cid": number, "buffID": number, "buffLevel": 1, "stackNum": stacks, "casterID": me}),
                            ("detailBuffData", {"cid": number, "maxStackNum": 10, "startTime": time.time(), "endTime": -1.0, "duration": -1.0,
                                                "effectInterval": 1.0, "targetID": eid.decode()})):
            self.session.set_attr(eid, ["BuffLite_" + name, number], value if stacks else None)

    def ward(self, enemy, element, on=True):
        """Nothing hurts an enemy, until somebody comes with the energy of this element."""
        self.session.strikes.protect(enemy, on)
        self.buff(enemy.eid, WARD[element], int(on))

    # ---- fires ----
    def burn(self, brazier, spot, element, name="大火"):
        """A brazier burns with another flame, or not at all (element 0)."""
        if brazier in self.fires:
            self.session.remove_entity(self.fires.pop(brazier))
        if element:
            twin = brazier % 2 and part(self.place) != NARROW
            self.fires[brazier] = self.make(self.flame(element, name) + ("1" if twin else ""), spot)

    def flame(self, element, name):
        return f"机制/{NAMES[element]}系/{NAMES[element]}{name}" if part(self.place) == NARROW else f"机制/{NAMES[element]}{name}"

    def glows(self):
        """The places of the fires that burn."""
        spots = BRAZIERS.get(part(self.place)) or [*STANDS.values()]
        return [spots[brazier] for brazier in self.fires if self.lit.get(brazier)] if part(self.place) != CORNERED else [
            missions.place(paths(self.place)[f"战斗/Part4/场景模型特效{number}"][1]) for number in ("", 1, 2)]

    def stare(self, now):
        """Leviathan's Gaze grows, unless he is near a fire. With ten stacks it hurts."""
        if now < self.stares or self.session.strikes.done:
            return
        self.stares = now + GAZES * (solo.between(self.session, RARER, TEAM) if self.place == GRAND else 1.0)
        glows, players = self.glows(), self.up()
        exposed = [one for one in players if not any(one.near(spot, WARM) for spot in glows)]
        if self.place == GRAND and any(one.gaze + 1 >= MOST_GAZE for one in exposed):
            for one in players:
                one.calm()
                one.session.combat.fall(*one.session.back)
            return
        for one in players:
            if one in exposed:
                one.seen()
            else:
                one.calm()

    def seen(self):
        """One more stack for a player away from the fires."""
        if self.gaze == MOST_GAZE:
            self.session.combat.wound(None, PAIN, None)
        self.gaze = min(MOST_GAZE, self.gaze + 1)
        self.buff(self.session.avatar_id, GAZE, self.gaze)

    def calm(self):
        if self.gaze:
            self.gaze = 0
            self.buff(self.session.avatar_id, GAZE, 0)

    # ---- crystals ----
    def lay(self, element, spot, twin=""):
        name = "机制/最终电弧水晶" if element == ARC and part(self.place) == ENDGAME else f"机制/{NAMES[element]}水晶{twin}"
        self.crystals[self.make(name, spot)] = element, spot

    def take(self):
        """They walk over crystals. Each can only have one."""
        if not self.crystals:
            return
        limit = self.place == GRAND_PROW and solo.players(self.session) >= TEAM
        for eid, (element, spot) in [*self.crystals.items()]:
            # the last one hangs almost six metres above the floor: who stands below it has it too; ours
            one = next((one for one in self.up() if not one.held and (not limit or one.session.avatar_id not in self.delivered)
                        and (one.near(spot, TOUCH) or spot == LAST and one.near(CENTRE, TOUCH))), None)
            if one:
                del self.crystals[eid]
                self.session.remove_entity(eid)
                one.carry(element)

    def carry(self, element):
        me, had, self.held = self.session.avatar_id, self.held, element
        for number in (CRYSTAL[had], INTERDICT) if had else ():
            self.buff(me, number, 0)
        for number in (CRYSTAL[element], INTERDICT) if element else ():
            self.buff(me, number)

    def remember(self):
        """The six braziers show for a moment which crystal each needs. Returns that."""
        elements = [*ELEMENTS, *ELEMENTS]
        random.shuffle(elements)
        spots = BRAZIERS[part(self.place)]
        for brazier, (spot, element) in enumerate(zip(spots, elements)):
            self.burn(brazier, spot, element, "初火")
        shown = BRIEF if self.place == GRAND_PROW else SHOWN
        yield shown - (SHOWN - WARNED)
        self.say(DIMS)
        yield SHOWN - WARNED
        for brazier, spot in enumerate(spots):
            self.burn(brazier, spot, 0)
        return elements

    def light(self, elements, name="大火"):
        """Somebody stands at a brazier with the right crystal."""
        for brazier, spot in enumerate(BRAZIERS[part(self.place)]):
            one = next((one for one in self.up() if one.held == elements[brazier] and one.near(spot, REACH)), None)
            if one and brazier not in self.lit:
                if self.place == GRAND_PROW:
                    self.delivered.add(one.session.avatar_id)
                self.lit[brazier] = one.held
                self.burn(brazier, spot, one.held, name)
                one.carry(None)
                one.calm()
                self.session.log(f"leviathan: {len(self.lit)} braziers burn")

    # ---- enemies ----
    def crowd(self, folder):
        """They come when he is near."""
        self.to_come += people(self.place, folder)
        self.quiet = time.monotonic()

    def come(self, name, prefab, spot, yaw):
        return self.session.enemies.come(name, [prefab], spot, yaw, None, {}).members[0]

    def beaten(self):
        """Whether all of them are dead. Twice a second."""
        session, now = self.session, time.monotonic()
        room = CROWD - len(session.enemies.alive(["leviathan"]))
        places = [one.session.position for one in self.up()]
        for one in sorted(self.to_come, key=lambda one: self.nearest(one[2]))[:max(0, room)]:
            name, prefab, spot, yaw = one
            if any(math.dist(spot, place) < SEES and abs(spot[1] - place[1]) < HIGH for place in places):
                self.to_come.remove(one)
                self.come("leviathan", prefab, spot, yaw)
        alive = session.enemies.alive(["leviathan"])
        if alive:
            self.quiet = now
            session.enemies.hunt()
        elif self.to_come and now > self.quiet + LATE:  # he does not find them
            name, prefab, _, yaw = self.to_come.pop(0)
            self.come("leviathan", prefab, places[0] if places else session.position, yaw)
        return not alive and not self.to_come

    def killed(self, enemy, how=None):
        """The player has killed an enemy with a weapon (its id) or a skill."""
        self.lead.dies(enemy, self.session, how)

    def dies(self, enemy, killer, how=None):
        if self.data and self.drops and "Shinka" in enemy.prefab_id:
            # over an edge or in the air nobody would reach it, and without it the braziers cannot all burn: then it lies at one of their places; ours
            away = lambda spot: math.dist(spot, enemy.pos)
            fine = abs(enemy.pos[1] - min((*FLANKS, CENTRE), key=away)[1]) < LEVEL
            self.lay(self.drops.pop(), tuple(enemy.pos) if fine else min(FLANKS, key=away))
        if self.data and part(self.place) == NARROW and not self.session.strikes.done:
            stand = min((one for one in STANDS if one), key=lambda one: math.dist(STANDS[one], enemy.pos))
            if self.place == GRAND_NARROW:
                element = self.resupply or gifts.element(killer, how if isinstance(how, str) else None)
                if element in ELEMENTS:
                    stand = element
            item = next(item for item, element in MOTES.items() if element == stand)
            for number in range(EACH):
                turn = math.tau * (number + random.random()) / EACH
                killer.rewards.lay(item, (enemy.pos[0] + 1.5 * math.sin(turn), enemy.pos[1], enemy.pos[2] + 1.5 * math.cos(turn)))

    # ---- the four parts ----
    def prow(self):
        """Six braziers, and six crystals of the same elements, which are there when the enemies are dead."""
        self.tell(LIGHT)
        elements = yield from self.remember()
        self.stares = time.monotonic() + GAZES
        left = random.sample(range(6), 6)
        for folder, spots in zip(("MonsterT0/上长廊", "MonsterT0/下长廊", "MonsterT0/下半山腰"), HIDDEN[PROW]):
            self.crowd(folder)
            while not self.beaten():
                self.light(elements)
                yield 0.5
            for spot in spots:
                self.lay(elements[left.pop()], spot, "1" if spot is spots[1] else "")
            self.say(APPEARED)
        while len(self.lit) < 6:
            self.light(elements)
            yield 0.3
        yield from self.won()

    def supplies(self, elements):
        """After the last wave, can the team still make an orb for any remaining shield?"""
        if self.orb or not self.wards:
            return True
        spare = dict.fromkeys(ELEMENTS, 0)
        for one in self.team():
            for element, count in one.motes.items():
                spare[element] += count
            for item in one.session.rewards.ground.values():
                if item in MOTES:
                    spare[MOTES[item]] += 1
        return any(self.filled[i] + spare[element] >= GRAND_FULL for i, element in elements.items()
                   if any(shield == element for _, shield in self.wards.values()))

    def stand(self, name):
        """The level places the stand. The fragment keeps its own pickup button."""
        stand = self.make(name, charid="s3115", Interact_enable=0, immediatelySubmit=True)
        self.stands.append(stand)
        return stand

    def narrow(self):
        """Enemies leave motes. A brazier that is full of them gives the energy that breaks the shield of one of four enemies."""
        self.tell(ORBS)
        grand = self.place == GRAND_NARROW
        full = GRAND_FULL if grand else FULL
        extra = random.choice(ELEMENTS)
        elements = {number: element or extra for number, element in enumerate(STANDS)}
        spots = [*STANDS.values()]
        for number, element in elements.items():
            name = NAMES[element]
            self.stand(f"机制/{name}系/{name}球台1" if number < 3 else f"机制/随机{name}系/s{name}球台1")
            self.burn(number, spots[number], element, "初火")
            self.lit[number], self.filled[number] = element, 0
        self.stares = time.monotonic() + GAZES
        for one in self.team():
            one.motes = dict.fromkeys(ELEMENTS, 0)
        crowd = people(self.place, "MonsterT0")
        guarded, shields = [one for one in crowd if one[0].startswith("Head")], random.sample([*elements.values()], 4)
        self.to_come, self.wards = [one for one in crowd if one not in guarded], {}
        for (_, prefab, spot, yaw), element in zip(guarded, shields):
            enemy = self.come("warded", prefab, spot, yaw)
            self.wards[enemy.eid] = enemy, element
            self.ward(enemy, element)
        told = False
        while guards := self.session.enemies.alive(["warded"]):
            if self.beaten() and (not grand or len(guards) == len(self.wards) and not self.supplies(elements)):
                if grand:
                    if solo.players(self.session) >= TEAM:
                        self.finish()
                        return self.session.strikes.lost()
                    # A smaller team may have no weapon of a required element.
                    self.resupply = next(iter(self.wards.values()))[1]
                self.crowd("MonsterT0/左边" if random.random() < 0.5 else "MonsterT0/右边")
                self.to_come = [one for one in self.to_come if not one[0].startswith("Head")]
            for number, element in elements.items():
                for one in self.up():
                    if one.near(spots[number], REACH) and one.motes.get(element):
                        self.filled[number] += one.motes[element]
                        one.motes[element] = 0
                        one.motes_shown(element)
                        self.burn(number, spots[number], element, "小火" if self.filled[number] < full / 2 else "中火")
                        one.calm()
                if self.anybody(spots[number], REACH):
                    if self.filled[number] >= full and not self.orb and any(shield == element for _, shield in self.wards.values()):
                        self.filled[number] -= full
                        self.burn(number, spots[number], element, "大火")
                        self.orb = Fragment(self.session, element, spots[number], self.strike, self.stands[number])
                        if not told:
                            told = True
                            self.tell(ORBS, BREAK)
            yield 0.4
        yield from self.won()

    def pick(self, item):
        """He has walked over a mote."""
        if self.lead.data and self.motes:
            self.motes[MOTES[item]] += 1
            self.motes_shown(MOTES[item])

    def motes_shown(self, element):
        self.lead.session.set_attr(self.lead.data, ["avatarFragmentData", self.session.avatar_id.decode(), "fragmentNumMap", element],
                                   self.motes[element], gate.PROP_INT)

    def hold(self, boss, until):
        """This boss has no less health than such a share, until the next part of the fight: one strong blow would else pass over a part, and the raid
        could not go on. Ours."""
        self.least = boss.eid, until

    def spare(self, monster, hp, amount):
        """What a hit may take of an enemy who has so much health."""
        eid, until = self.least
        return min(amount, max(0.0, hp - until * self.session.full[monster])) if monster == eid else amount

    def share(self, enemy):
        return self.session.monsters.get(enemy.eid, 0.0) / self.session.full.get(enemy.eid, 1.0)

    def use(self, eid):
        """He has used something."""
        lead = self.lead
        if lead.charges and (not lead.orb or not (lead.orb.own or lead.orb.flies)):
            lead.orb = next((charge for charge in lead.charges if charge.eid == eid), lead.orb)
        if lead.orb and eid == lead.orb.eid:
            lead.orb.take(self.session)
        if lead.key and eid == lead.key:
            lead.session.remove_entity(lead.key)
            lead.key, lead.keyed, lead.keeper = None, True, self
            self.buff(self.session.avatar_id, ACCESS)

    def fallen(self):
        """He has died: the orb that he carried is back at its brazier. The key is gone, and trial brings another one."""
        lead = self.lead
        if lead.keeper is self:
            lead.lose()
        if lead.place == GRAND:  # else ten stacks would kill him again at once; ours
            self.calm()
        if lead.orb and lead.orb.own and lead.orb.holder is self.session:
            lead.orb.lie(lead.orb.home)

    def goes(self):
        """A guest leaves the others: what he carried stays there. A crystal lies beside the host, else the braziers could not all burn; ours."""
        lead = self.lead
        self.fallen()
        if self.held and lead.data:
            lead.lay(self.held, tuple(lead.session.position or start(lead.place)[0]))
        if lead.data:
            self.carry(None)
            self.calm()

    def strike(self, eid):
        """The orb has hit an enemy. Says whether that has broken his shield."""
        enemy, element = self.wards.get(eid, (None, None))
        if not enemy or element != self.orb.element:
            return False
        del self.wards[eid]
        self.ward(enemy, element, False)
        self.orb = None
        return True

    def volley(self, boss, stands):
        """Match the shield of Dadaak six times. A wrong throw leaves the charge available."""
        order = [element for element, _, _ in stands]
        random.shuffle(order)

        def hit(eid):
            if eid != boss.eid or not self.orb or self.orb.element != order[-1]:
                return False
            self.charges.remove(self.orb)
            self.orb = None
            order.pop()
            self.guard(boss, order[-1] if order else None)
            return True

        self.charges = [Fragment(self.session, element, spot, hit, self.stand(name)) for element, spot, name in stands]
        self.guard(boss, order[-1])
        self.tell(BREAK, at=boss.pos)
        while order:
            self.beaten()
            yield 0.4

    def cornered(self):
        """At half health, throw charges at Dadaak in Grandmaster, or defeat the war beast."""
        for number in ("", 1, 2):
            self.make(f"场景模型特效{number}")
        _, *beast = next(one for one in people(self.place, "MonsterT0") if "WarBeast_Default_Boss" in one[1])
        _, *chief = next(one for one in people(self.place, "MonsterT0") if "MiniBoss" in one[1])
        self.tell(BOSS, at=chief[1])
        self.stares = time.monotonic() + GAZES
        self.crowd("MonsterT0/第1波")
        boss = self.come("boss", *chief)
        self.hold(boss, 0.5)
        while self.share(boss) > 0.5:
            self.beaten()
            yield 0.4
        self.crowd("MonsterT0/第2波")
        stands = []
        if self.place == GRAND_CORNERED:
            for element, name in NAMES.items():
                for suffix in ("", "1"):
                    _, thing = paths(self.place).get(f"战斗/Part4/机制/{name}球台{suffix}", (None, {}))
                    if thing.get("Type") == "RaidSeductionCandlelabrum" and (spot := missions.place(thing)):
                        stands.append((element, spot, f"机制/{name}球台{suffix}"))
        if len(stands) == 6:
            yield from self.volley(boss, stands)
        else:
            self.session.strikes.protect(boss, True)
            self.tell(BEAST, at=beast[1])
            dog = self.come("beast", *beast)
            while self.share(dog) > 0:
                self.beaten()
                yield 0.4
            self.session.strikes.protect(boss, False)
        self.tell(BOSS, at=boss.pos)
        self.hold(boss, 0)
        waves = ["第3波", "第4波", "第5波"]
        while self.share(boss) > 0:
            if self.beaten() and waves:
                self.crowd("MonsterT0/" + waves.pop(0))
            yield 0.4
        yield from self.won()

    def endgame(self):
        """Zau'ul. From two thirds of his health on nothing hurts him until there is a crystal from the sewers, and from one third on until the
        six braziers burn."""
        _, *chief = next(one for one in people(self.place, "Monster") if "Centurion_BFG_Boss" in one[1])
        self.tell(BOSS, at=chief[1])
        self.stares = time.monotonic() + GAZES
        waves = ["第一波", "第二波", "第三波"]
        self.crowd("Monster/中间/" + waves[0])
        boss = self.come("boss", *chief)

        def fight(until):
            nonlocal waves
            self.hold(boss, until)
            while self.share(boss) > until:
                if self.beaten():
                    waves = waves[1:] + waves[:1]
                    self.crowd("Monster/中间/" + waves[0])
                yield 0.4

        yield from fight(2 / 3)
        self.session.strikes.protect(boss, True)
        self.device = self.make("机制/0506爬塔保护装置", Status_state=2, maxhp=100.0, hp=99.9,
                                finalValue={"maxHP": 100.0}, **SHAPE)
        self.session.set_props(self.device, {"hp": 100.0})  # its display follows the changes
        self.wears = time.monotonic() + WEARS
        self.say(SEWERS)
        self.tell(DEVICE, SEEK, at=SEWER)
        self.crowd("Monster/里面")
        while not self.beaten():
            yield 0.4
        self.lay(SOLAR, SEWER)
        while not (one := next((one for one in self.up() if one.held and one.near(CENTRE, REACH)), None)):
            self.beaten()
            yield 0.4
        one.carry(None)
        one.calm()
        elements = yield from self.remember()
        self.session.strikes.protect(boss, False)
        self.tell(DEVICE, BOSS, at=boss.pos)
        yield from fight(1 / 3)
        self.session.strikes.protect(boss, True)
        self.tell(DEVICE, SIX)
        self.say(APPEARED)
        self.crowd("Monster/两侧斜坡")
        for number, (spot, element) in enumerate(zip(HIDDEN[ENDGAME], random.sample(elements, 6))):
            self.lay(element, spot)
        while len(self.lit) < 6:
            self.light(elements)
            self.beaten()
            yield 0.4
        self.wears = math.inf
        self.session.strikes.protect(boss, False)
        self.tell(STOKE, at=boss.pos)
        yield from fight(0)
        yield from self.won()

    # ---- the Endgame of the harder modes ----
    def grand(self):
        """Zau'ul as in Grandmaster. From two thirds of his health on he has a shield, and only who is in the bubble of its element hurts him. The
        crystal from the sewers makes the first bubble. From half on: six small braziers, a run with the key, the second bubble, and he changes his shield."""
        _, *chief = next(one for one in people(self.place, "Monster") if "Centurion_BFG_Boss" in one[1])
        self.tell(BOSS, at=chief[1])
        self.stares = time.monotonic() + GAZES
        sides = random.sample((SOLAR, ARC), 2)  # the element of each pillar
        for number, element in enumerate(sides):
            self.pillar(number, element, "初火")
        shown = time.monotonic() + SHOWN
        waves = ["第一波", "第二波", "第三波"]
        self.crowd("Monster/中间/" + waves[0])
        boss = self.come("boss", *chief)

        def fight(until, *shields):
            """Until he has so much left. shields: the elements that his shield goes through, or none if he has no shield."""
            nonlocal waves, shown
            turn, inside = time.monotonic() + CHANGES, False
            self.hold(boss, until)
            while self.share(boss) > until:
                now = time.monotonic()
                if now > shown:
                    shown = math.inf
                    for number in range(2):
                        self.pillar(number)
                if len(shields) > 1 and now > turn:
                    turn, shields, inside = now + CHANGES, shields[1:] + shields[:1], False
                if shields:
                    here = self.within(PLATFORMS[sides.index(shields[0])])
                    if here and not inside and len(shields) > 1 and solo.players(self.session) == 1:
                        self.calm()  # one player alone does not hurt him as fast as six; ours
                    inside = here
                    self.guard(boss, None if here else shields[0])
                if self.beaten():
                    waves = waves[1:] + waves[:1]
                    self.crowd("Monster/中间/" + waves[0])
                yield 0.4
            self.guard(boss, None)

        def bring(element):
            """He has to take the crystal of this element to its pillar. Then the bubble is there."""
            number = sides.index(element)
            while not (one := next((one for one in self.up() if one.held == element and one.inside(PLATFORMS[number])), None)):
                self.beaten()
                yield 0.4
            one.carry(None)
            one.calm()
            self.pillar(number, element, "大火")

        yield from fight(2 / 3)
        for number in range(2):  # also if that was faster than they go out
            self.pillar(number)
        shown = math.inf
        for one in self.team():
            one.calm()
        self.guard(boss, SOLAR)
        self.device = self.make("机制/0506爬塔保护装置", Status_state=2, maxhp=100.0, hp=99.9,
                                finalValue={"maxHP": 100.0}, **SHAPE)
        self.session.set_props(self.device, {"hp": 100.0})  # its display follows the changes
        self.wears = time.monotonic() + WEARS
        self.say(SEWERS)
        self.tell(DEVICE, SEEK, at=SEWER)
        self.crowd("Monster/里面")
        while not self.beaten():
            yield 0.4
        self.lay(SOLAR, SEWER)
        yield from bring(SOLAR)
        self.tell(DEVICE, BOSS, at=boss.pos)
        yield from fight(1 / 2, SOLAR)

        self.guard(boss, SOLAR)
        self.tell(DEVICE, SIX)
        elements = yield from self.remember()
        crystals = random.sample(elements, 6)
        self.drops, hidden = crystals[:4], [*zip(crystals[4:], random.sample(LURKS, 2), SEEN_AT)]
        self.crowd("Monster/两侧斜坡")
        shinkas = [one for one in self.to_come if "Shinka" in one[1]]  # the script has all four in one place
        self.to_come = [one for one in self.to_come if one not in shinkas] + [
            (name, prefab, spot, yaw) for (name, prefab, _, yaw), spot in zip(shinkas, FLANKS)]
        while len(self.lit) < 6:
            self.light(elements, "小火")
            if hidden and len(self.lit) >= hidden[0][2]:
                element, spot, _ = hidden.pop(0)
                self.lay(element, spot)
                self.say(APPEARED)
            self.beaten()
            yield 0.4
        yield from self.trial(elements)

        self.lay(ARC, LAST)
        self.tell(DEVICE, SEEK, at=LAST)
        yield from bring(ARC)
        if solo.players(self.session) == 1:  # nobody else can look after it; ours
            self.wears = math.inf
        self.tell(DEVICE, BOSS, at=boss.pos)
        yield from fight(0, ARC, SOLAR)
        yield from self.won()

    def trial(self, elements):
        """The run: with the key from the middle he has to step on all six small braziers in time, or he dies and begins anew."""
        self.tell(DEVICE, STOKE, at=KEY)
        spots = BRAZIERS[ENDGAME]
        while True:
            self.key = self.make("机制/右侧密钥", KEY, **strikes.usable(GRAB, 0, None))
            while self.key:  # until he takes it. He can die in the same moment: then there is another one
                self.beaten()
                yield 0.4
            end, done = time.monotonic() + TRIAL * solo.between(self.session, SLOWER, TEAM), set()
            while self.keyed and len(done) < 6 and time.monotonic() < end:
                for brazier, spot in enumerate(spots):
                    if brazier not in done and self.keeper.near(spot, REACH):
                        done.add(brazier)
                        self.burn(brazier, spot, elements[brazier])
                yield 0.2
            if len(done) == 6:
                self.lose()
                for one in self.team():
                    one.calm()
                return
            if self.keyed:
                self.session.log(f"leviathan: too late, {len(done)} of 6 braziers")
                self.lose()
                self.keeper.session.combat.fall(*self.session.back)
            for brazier in done:
                self.burn(brazier, spots[brazier], elements[brazier], "小火")
            while self.keeper.session.crew.down:
                yield 0.4

    def lose(self):
        """Nobody has the key any more."""
        if self.keyed:
            self.keyed = False
            self.keeper.buff(self.keeper.session.avatar_id, ACCESS, 0)

    def pillar(self, number, element=None, name="初火"):
        """The fire on one of the two pillars: a small one that shows the element, or the bubble. Without an element it goes out. They do not help
        against the gaze, so they are not among `lit`."""
        eid = self.fires.pop(("pillar", number), None)
        if eid:
            self.session.remove_entity(eid)
        if element:
            self.fires["pillar", number] = self.make(f"机制/输出站台{NAMES[element]}{name}", PLATFORMS[number])

    def within(self, spot):
        """Whether one of them is on top of this pillar. Then all can hurt the boss; ours."""
        return any(one.inside(spot) for one in self.up())

    def inside(self, spot):
        x, y, z = self.session.position
        return math.hypot(x - spot[0], z - spot[2]) < WIDE and abs(y - spot[1]) < TALL

    def guard(self, boss, element):
        """The shield of the boss, or None: he can be hurt."""
        if element != self.shield:
            if self.shield:
                self.ward(boss, self.shield, False)
            if element:
                self.ward(boss, element)
            self.shield = element

    def wear(self):
        """The device has been hit."""
        self.health = max(0, self.health - 1)
        self.session.set_props(self.device, {"hp": float(self.health)})
        if not self.health:
            self.plan = None
            self.finish()
            self.session.strikes.lost()

    def finish(self):
        self.stares, self.wears, self.to_come = math.inf, math.inf, []
        self.tell()
        self.lose()
        if self.orb and self.orb not in self.charges:
            self.orb.remove()
        self.orb = None
        for charge in self.charges:
            charge.remove()
        self.charges.clear()
        for eid in self.stands:
            self.session.remove_entity(eid)
        self.stands.clear()
        for one in self.team():
            one.carry(None)
            one.calm()

    def won(self):
        self.finish()
        while self.session.crew.down:
            yield 0.5
        yield 1.0
        self.session.strikes.won()
