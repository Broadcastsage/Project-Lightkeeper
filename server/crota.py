"""Crota's End, the raid (dungeons 200601 to 200604, 200605 to 200608 are the harder form): the Abyss, Ir Yut on hard and Crota.
docs/crota.md has more. The Abyss, from the client: the way along the 16 lanterns, the respawn points, the groups (each has the number of its lantern in its name) and how many of
each kind there are. The general plan left out most of the Thralls, because it did not know where they belong.
Ours: how many Thralls come at which lantern, that a lantern lights up as soon as he is there, and that the bridge at the end is there when
everybody is dead. In the game that takes the Chalice of Light, which players hand to each other, and the darkness slows them down."""
import collections
import functools
import math
import random
import re
import time

import combat
import missions
import prologue
import shields
import strikes

ABYSS, CROTA = (200601, 200605), (200604, 200608)  # normal, harder
IR_YUT = 200607  # only the harder roster includes the two phantoms
WIZARD, PHANTOM = "CE_Hive_Wizard_Default_Boss", "Wizard_Hive_Incarnation"
LANTERN, GROUP = re.compile(r"Hive光能灯笼(\d+)$"), re.compile(r"刷怪笼(\d+)-\d|刷怪笼-(?:勇士|锁台怪)(\d+)")
THRALL = re.compile("Thrall_Default")
DEEP = -500.0  # metres: the abyss is below that
NEAR = 12.0  # metres
BOSS, SOUL, HALF = "CE_Hive_Knight_Cleaver_Boss", "CE_Hive_Default_Oversoul_Boss", 0.5
DARK, LIT = 8192, 12288  # Status_state: CHARGING and CHARGE_END, HiveLamp.RefreshStateMaterial
# His shield and the swords. From the client: the sword's form (SkillLiteTransformData 10040, the weapon o1040), its light and its heavy blow
# (SkillInfo 2100 and 2101), where swords lie, and how large the shield is (initMaxShieldRatio of CE_Crota). Ours: all of the next five lines
BLOWS = {2100: 1.0, 2101: 2.0}  # how much a blow counts for everybody else
# From videos of the live game (docs/crota.md): the clash begins when one walks up to him with the sword; when it is won he kneels, and the sword
# cuts the shield until it is gone; that takes two swords
HOLDS = 2.0  # swords that the shield takes
CUT = 4.0  # blows (BLOWS) that a sword has in it
CLOSE, PAUSE = 6.0, 5.0  # metres; seconds after a clash that was not won, until there can be another
PLACE = 2102  # SkillInfo: the clash is a skill of the player, which the server starts. It opens the screen with the button
# How the clash ends. The client does not end a skill by itself that the server has started: these events of the skill have to come from the server
# (LogicEventComponent.TriggerSkillEventByServer), then its end. Ours: the seconds between them
OVER, EVENT = 11, 23  # LogicFlowCmd: CMD_END, CMD_SKILL_EVENT
WON, LOST, CLOSED, ENDS = 5136, 5137, 5135, 1.5  # SkillEventGamePlay
KEY_EVENTS, KEY_ABOUT, KEY_WHOSE = 203, 205, 206  # LogicContextKeyCode: KEY_TRIGGER_INFO, KEY_EVARGS, KEY_ENTITY_ID
ABOUT = {0: 17, 12: "", 13: {}}  # the client wants the data of some event (EvArgLiteEventTimelineCMD), and these three do not look at it
KNEELS = 12.0  # seconds; if the sword is not used up by then, he gets up and there is another clash
CLASH = 20.0  # seconds after which a clash that nobody has ended is over: the client opens its screen after 1.5 and closes it 15 later
OPEN = 30.0  # seconds until it is back
CUTS = 1.0  # of the health of a common soldier: what a blow costs everybody else, and him without his shield
FORM, TAKE, RELIC = "10040", 204, "CrotaSwordRelic"  # TAKE: InteractData, Interact_Get_Sword of HiveCrotaMiscEnum (UConst.py), held for a second
LIGHT = 2790  # Enlightened (CrotasEndBuff, UConst.py): without it the client shows no button at a sword
# The Chalice of Light. Its buffs and its button are from the client. Ours: how fast its light grows, and that one player alone needs nobody to
# take it from him: when it is full he is Enlightened, and it is back at its place
CUP, GROWS, ENGULFED = "HiveChaliceOfLight", 2772, 2795  # its Type; the light in his hands, by stacks; "Engulfed in Light", for a full one
FULL, BEAT, LIFT = 10, 1.5, 200  # stacks (leviathan.buff tells the client that there are 10); seconds for each; InteractData, Interact_Get_Chalice
INSIDE, BEARER = "克洛塔邪魔族刀剑测试内场", "CE_Hive_Knight_Cleaver_Head"
BRIDGE = {"Status_state": 2, "enterActiveTime": 1.0, "leaveActiveTime": 0.0, "beginChangeProgress": 0.0, "maxChangeTime": 3.0}  # it has long been there

# The way down, from the level script: who stands on the plate lets the first bridge grow, and at its end a pad throws him into the shaft
NOW, GONE = "now", -1  # courses.Acts.set puts the time there; it is not there any more (courses.GONE)
GROWING = {**BRIDGE, "enterActiveTime": NOW}
# The way behind the portal in Crota's hall, from the level script. OUTER: the portal; DOOR, SPAN: the three doors and the bridges to them; SERF: the Thralls
# that float around him at the end. RUNES: HiveRuneIndexMap. Ours: the metres, and what the last two lines say
OUTER, DOOR, SPAN, SERF = "外场传送门", re.compile(r"内场传送门(\d)$"), re.compile(r"Hive组合超灵桥(\d)$"), re.compile(r"奴仆\d?$")
OPENED, RUNES, DOORWAY, FALL = {"Status_state": 2}, range(1, 9), 2.5, 20.0
EATS, MEAL = 30.0, 0.05  # seconds after which he eats a Thrall that still floats there, and how much of his health that gives him
PLATE, FIRST, LAUNCH, STAND = "Hive石板占领点", "Hive组合超灵桥-教学", "抛物线弹射板", 20.0  # STAND: seconds on the plate; ours


def name(thing):
    return (thing.get("Edit") or {}).get("editName") or ""


def number(label):
    """The lantern that a group belongs to, 16 for those of the last fight."""
    found = GROUP.match(label)
    return int(found[1] or found[2]) if found else 16


def story(plan, things):
    """The course of a part of the raid (missions.plan)."""
    dungeon = next(one for one in (*ABYSS, *CROTA, IR_YUT) if missions.script(one) is things)  # it is read only once
    if dungeon == IR_YUT:
        return ir_yut(plan)
    return abyss(plan, things, dungeon) if dungeon in ABYSS else crota(plan, things)


def ir_yut(plan):
    """Move the two incarnations from the approach to Ir Yut's fight. The half-health trigger is ours."""
    pair = [enemy for step in plan for enemy in step.get("enemies", ()) if enemy[0] == PHANTOM]
    boss = next((step for step in plan if step.get("enemies") and step["enemies"][0][0] == WIZARD), None)
    if len(pair) != 2 or boss is None:
        return plan
    steps = []
    for step in plan:
        if "enemies" in step:
            group = [enemy for enemy in step["enemies"] if enemy[0] != PHANTOM]
            if not group:
                continue
            if step is boss:
                step = {**step, "wards": [(HALF, pair, None)]}
            step = {**step, "enemies": group}
        steps.append(step)
    return steps


def spot_of(things, label):
    return next(tuple(missions.place(thing)) for thing in things.values() if name(thing) == label)


def crota(plan, things):
    """Outside first: his guards, Crota himself, the Oversoul. Then the inner arena, where he stands once more: the
    chest is there. The general plan had him last, but outside. Ours: at what health he goes."""
    fights = [step for step in plan if "enemies" in step]
    boss = next(step for step in fights if step["enemies"][0][0] == BOSS)
    soul = next(step for step in fights if step["enemies"][0][0] == SOUL)
    outside = [step for step in fights if step["enemies"][0][1][1] < DEEP and step not in (boss, soul)]
    inside = [step for step in fights if step["enemies"][0][1][1] > DEEP]
    stand, home = spot_of(things, "克洛塔"), spot_of(things, "外场复活点")
    back = home, math.atan2(stand[0] - home[0], stand[2] - home[2])
    steps = []
    for step in outside:
        spot = step["enemies"][0][1]
        steps += [{"go": missions.GO, "at": spot, "range": NEAR, "back": back, "floor": spot[1] - 60}, step]
    steps += [{"go": missions.GO, "at": stand, "range": NEAR, "back": back, "floor": stand[1] - 60},
              {**boss, "until": HALF, "swords": next(key for key, thing in things.items() if name(thing) == INSIDE)},
              soul]
    points = {name(thing): tuple(missions.place(thing)) for thing in things.values() if re.match(r"内场复活点\d", name(thing))}
    spot, arena = points[max(points)], spot_of(things, "负剑者")  # the last one: on the way there, three of them have no ground
    back = spot, math.atan2(arena[0] - spot[0], arena[2] - spot[2])
    steps.append({"go": missions.GO, "at": spot, "range": NEAR, "back": back, "floor": spot[1] - 60, "take": back})
    last = {**boss, "starts": HALF, "enemies": [(BOSS, arena, 180.0), *boss["enemies"][1:]]}
    # those who are inside come each time that he fetches a sword (Portal); the four Thralls belong to the end
    crew = [enemy for step in inside for enemy in step["enemies"] if not THRALL.search(enemy[0])]
    next(step for step in steps if "swords" in step)["beyond"] = {"to": back, "crew": sorted(crew, key=lambda enemy: enemy[0] == BEARER)}
    last["eats"] = [(thing["PrefabID"], tuple(missions.place(thing)), missions.turn(things, thing)) for thing in things.values() if SERF.match(name(thing))]
    return [*steps, last]


def abyss(plan, things, dungeon):
    lanterns = {int(found[1]): (key, tuple(missions.place(thing))) for key, thing in things.items() if (found := LANTERN.match(name(thing)))}
    points = {missions.number(r"阶段复活点(\d+)", name(thing)): tuple(missions.place(thing)) for thing in things.values()
              if thing["Type"] == "ProcessRebornPoint"}
    groups = {key: (name(thing), tuple(missions.place(thing))) for key, thing in things.items() if thing["Type"] == "BatchSpawn"
              and missions.place(thing)[1] < DEEP}
    fight = next(step for step in plan if "enemies" in step)
    below = next(at for at, step in enumerate(plan) if "at" in step and step["at"][1] < DEEP)
    who = {n: [] for n in lanterns}
    for enemy in (enemy for step in plan[below:] for enemy in step.get("enemies", ())):
        if not THRALL.search(enemy[0]):
            who[number(min(groups.values(), key=lambda group: math.dist(group[1], enemy[1]))[0])].append(enemy)
    there = collections.Counter(enemy[0] for step in plan[:below] for enemy in step.get("enemies", ()))
    left = [kind for kind, count in sorted(missions.listed(dungeon).items()) if THRALL.search(kind) for _ in range(count - there[kind])]
    hordes = sorted((number(label), label, spot, key) for key, (label, spot) in groups.items() if re.match(r"刷怪笼\d+-\d", label))
    for place, (n, _, spot, key) in enumerate(hordes):
        who[n] += missions.stand(left[place::len(hordes)], spot, missions.turn(things, things[key]))
    plate, first, launch = (next((key, tuple(missions.place(thing))) for key, thing in things.items() if name(thing) == label) for label in (PLATE, FIRST, LAUNCH))
    top = {"back": (plate[1], math.atan2(first[1][0] - plate[1][0], first[1][2] - plate[1][2])), "floor": plate[1][1] - 40}
    steps, back = [*plan[:below], {"go": missions.GO, "at": plate[1], "range": NEAR, **top},
                   {"hold": 10 * STAND, "text": missions.GO, "at": plate[1], "waves": [], "lines": (), "unmarked": True, "zone": (plate[0], STAND)},
                   {"go": missions.GO, "at": launch[1], "range": 5.0, "sets": [(first[0], GROWING)], **top}], None
    for n, (key, spot) in sorted(lanterns.items()):
        back = points.get(n) or back
        way = {"go": missions.GO, "at": spot, "range": NEAR, "back": (back, math.atan2(spot[0] - back[0], spot[2] - back[2])), "floor": spot[1] - 40}
        if n == 1:  # he would fall for a kilometre
            steps.append({**way, "at": back, "take": way["back"], "sets": [(other, DARK) for other, _ in lanterns.values()]})
        steps += [way, {**fight, "enemies": who[n], "sets": [(key, LIT)]}]
    bridge, door = (next((key, tuple(missions.place(thing))) for key, thing in things.items() if name(thing) == label)
                    for label in ("Hive组合超灵桥-结尾", "Hive克洛塔第一关关底大门"))
    return [*steps, {**steps[-2], "at": (door[1][0] - NEAR, *door[1][1:]), "back": (points[20], math.pi / 2), "sets": [(bridge[0], BRIDGE)]}]


class Portal:
    """The way behind the large portal, for a session's player: in with the light, the Knight with the sword, and out through one of three doors.
    beyond: where one arrives, and who is there (crota)."""
    def __init__(self, session, duel, beyond):
        self.session, self.duel, (self.start, self.yaw), self.crew = session, duel, beyond["to"], beyond["crew"]
        script = missions.script(session.dungeon)
        self.keys = {name(thing): key for key, thing in script.items() if name(thing) == OUTER or DOOR.match(name(thing)) or SPAN.match(name(thing))}
        self.doors = sorted(label for label in self.keys if DOOR.match(label))
        self.spots = {label: tuple(missions.place(script[key])) for label, key in self.keys.items()}
        self.inside, self.right, self.there = False, None, []  # right: the door that leads out, once there are doors; there: who is inside
        session.later(0.3, session.step, functools.partial(self.tick, session.step))

    def tick(self, step):
        """Where he is, is asked three times a second."""
        session, acts, duel = self.session, self.session.acts, self.duel
        if acts.duel is not duel or duel.portal is not self:
            return
        if not self.inside:
            lit = duel.cup.lit and not duel.own
            if lit != (self.keys[OUTER] in acts.scene):
                acts.set(self.keys[OUTER], OPENED if lit else GONE)
            if lit and acts.near(self.spots[OUTER], DOORWAY):
                self.enter()
        elif session.position[1] < self.start[1] - FALL:
            session.teleport(self.start, self.yaw)
        elif self.right:
            door = next((label for label in self.doors if acts.near(self.spots[label], DOORWAY)), None)
            if door == self.right:
                self.out()
            elif door:
                session.teleport(self.start, self.yaw)
        session.later(0.3, step, functools.partial(self.tick, step))

    def enter(self):
        self.inside, before = True, set(self.session.helpers)
        self.session.teleport(self.start, self.yaw)
        self.session.reinforce(self.crew)
        self.there = [monster for monster in self.session.helpers if monster not in before]

    def lead(self):
        """He has the sword: three bridges grow. In the live game those outside light two pillars for that, and tell him the rune of the right door."""
        runes = random.sample(RUNES, len(self.doors))
        self.right = random.choice(self.doors)
        for label, rune in zip(self.doors, runes):
            self.session.acts.set(self.keys[label], {"Status_state": 2, "runeIndex": rune, "trueRuneIdx": rune,
                                                     "GuideUI_visible": int(label == self.right)})
        for label, key in self.keys.items():
            if SPAN.match(label):
                self.session.acts.set(key, GROWING)

    def out(self):
        """Back in the hall, beside the portal."""
        x, y, z = self.spots[OUTER]
        self.shut()
        self.session.teleport((x, y + 0.3, z + 2 * DOORWAY), 0.0)

    def shut(self):
        """Nothing is left inside."""
        session, self.inside, self.right = self.session, False, None
        for label, key in self.keys.items():
            session.acts.set(key, GONE)
        for monster in self.there:
            if monster in session.helpers:
                session.helpers.remove(monster)
            if session.monsters.pop(monster, 0) > 0 or monster in session.guids:
                session.remove_entity(monster)
        self.there = []


class Chalice:
    """The Chalice of Light of a level script, for a session's player."""
    def __init__(self, session, key):
        self.session, self.key, self.eid = session, key, None
        self.light = 0  # how many stacks he has while he carries it
        self.lit = False  # whether he is Enlightened
        self.turn = 0  # how often it was taken or put back: an old timer does nothing

    def lay(self):
        """It is at its place."""
        script = missions.script(self.session.dungeon)
        self.eid = self.session.create_in_space(CUP, {
            **missions.ids(script, self.key), "carryOwnerID": "", "chaliceBuffID": GROWS, "engulfedInLightBuffID": ENGULFED, "enlightenedBuffID": LIGHT,
            "exhaustedLightBuffID": 2901, "mustLightArea": False, **strikes.usable(LIFT, 0, None)}, missions.place(script[self.key]))

    def use(self, eid):
        """He takes it, and its light begins to grow."""
        if eid != self.eid or self.light:
            return
        self.session.set_props(eid, {"carryOwnerID": self.session.avatar_id.decode()})
        self.turn += 1
        self.grow(self.turn)

    def grow(self, turn):
        session = self.session
        if turn != self.turn:
            return
        self.light += 1
        session.leviathan.buff(session.avatar_id, GROWS, self.light)
        if self.light < FULL:
            session.later(BEAT, session.step, functools.partial(self.grow, turn))
            return
        session.leviathan.buff(session.avatar_id, ENGULFED)  # the client says that it is full
        session.later(BEAT, session.step, functools.partial(self.bless, turn))

    def bless(self, turn):
        """He is Enlightened."""
        if turn == self.turn:
            self.back()
            self.lit = True
            self.session.leviathan.buff(self.session.avatar_id, LIGHT)

    def dim(self):
        """The light is gone."""
        self.lit = False
        self.session.leviathan.buff(self.session.avatar_id, LIGHT, 0)

    def back(self):
        """It is out of his hands, and at its place again."""
        if self.light:
            for buff in (GROWS, ENGULFED):
                self.session.leviathan.buff(self.session.avatar_id, buff, 0)
            self.session.set_props(self.eid, {"carryOwnerID": ""})
        self.light, self.turn = 0, self.turn + 1

    def leave(self):
        self.back()
        if self.eid in self.session.guids:
            self.session.remove_entity(self.eid)
        self.eid = None


class Duel:
    """Crota's shield, which only a sword breaks, for a session's player. key: that of the sword in the level script. It lies where the Knight behind
    the portal dies. beyond: see Portal."""
    def __init__(self, session, key, beyond):
        self.session, self.key, self.beyond = session, key, beyond
        self.cup = Chalice(session, next(key for key, thing in missions.script(session.dungeon).items() if thing["Type"] == CUP))
        self.boss, self.left = None, 0.0  # Crota; how many swords his shield still holds
        self.kneels, self.rest = 0.0, 0.0  # until when he does; how many blows the sword still has in it
        self.calm = 0.0  # no clash before that
        self.clash = 0  # the number of the clash that is on, else 0
        self.clashes = 0
        self.full = 0.0  # what the client shows of it
        self.portal = None  # the way to the sword
        self.sword = self.own = None  # the sword that is there, and the slot of his own weapon while he carries it

    def face(self, boss):
        """Crota is there."""
        self.boss = boss
        self.rise()

    def rise(self):
        """His shield is up, and there is a sword."""
        session = self.session
        if session.monsters.get(self.boss, 0) <= 0:
            return
        prefab = combat.table("BasePrefab/MonsterPrefab").get(BOSS, {})
        ratio = combat.rules(prefab, session.combat.scene).get("Property", {}).get("initMaxShieldRatio", 1.0)
        self.full = ratio * combat.by_rank(prefab, combat.growth(session.combat.level).get("baseShield", [100.0]))
        self.left = HOLDS
        session.set_props(self.boss, {"shield": self.full, "maxshield": self.full,
                                      "finalValue": {"maxHP": session.full[self.boss], "maxShield": self.full}})
        self.ward(True)
        if not self.cup.eid:
            self.cup.lay()
        if not self.portal:
            self.portal = Portal(session, self, self.beyond)

    def ward(self, on):
        """The client shows that nothing else hurts him. He goes on fighting, so he is not `immune` (strikes.protect)."""
        self.session.set_props(self.boss, {"protectedParts": dict.fromkeys(("all", "body", *combat.weak_spots(BOSS)), int(on))})

    def lay(self, spot):
        """A sword lies there."""
        session, script = self.session, missions.script(self.session.dungeon)
        self.sword = session.create_in_space("InteractWeaponEntity", {
            **missions.ids(script, self.key), "sunshinePrefabID": RELIC, "GuideUI_visible": 1, "GuideUI_style": 1, "GuideUI_offset": [0, 2.0, 0],
            **strikes.usable(TAKE, 0, None, pickUpLiteTransformID=int(FORM))}, spot)

    def gone(self, enemy):
        """An enemy is dead."""
        if enemy.prefab_id == BEARER and not self.sword:
            self.lay(tuple(enemy.pos))

    def use(self, eid):
        """He takes the chalice or the sword."""
        if not self.own:
            self.cup.use(eid)
        if eid != self.sword or self.own:
            return
        self.own = strikes.arm(self.session, FORM, eid, {"belongEtsName": missions.script(self.session.dungeon)[self.key]["script"],
                                                         "entityType": "InteractWeaponEntity", "entityKey": self.key}, loaded=True)
        if self.own:
            self.session.set_props(eid, {"visible": False, "GuideUI_visible": 0})
            self.rest = CUT
            self.portal.lead()
            self.meet(self.sword)

    def meet(self, sword):
        """Whether he has come close to Crota with the sword is asked twice a second."""
        session = self.session
        if sword != self.sword or not self.own:
            return
        now, enemy = time.monotonic(), session.enemies.find(self.boss)
        if self.kneels and now >= self.kneels:
            self.stand()
        if enemy and self.holds(self.boss) and not (self.clash or self.kneels) and now >= self.calm and session.acts.near(enemy.pos, CLOSE):
            self.clashes += 1
            self.clash = self.clashes
            me = session.avatar_id
            session.entity_call("SkillLite.HandleTotalSkillLiteEventFromRPC", [[me.decode(), prologue.CMD_START, {
                prologue.KEY_SKILL: PLACE, prologue.KEY_ID: PLACE + self.clash}]], eid=me)
            session.later(CLASH, session.step, functools.partial(self.end, self.clash))
        session.later(0.5, session.step, functools.partial(self.meet, sword))

    def stand(self):
        """He gets up again."""
        if not self.kneels:
            return
        enemy = self.session.enemies.find(self.boss)
        self.kneels, self.calm = 0.0, time.monotonic() + PAUSE
        if enemy:
            enemy.dazed = 0.0
            self.session.entity_call("State.HandleFromRPC", shields.AWAKE, {}, eid=self.boss)

    def drop(self):
        """The sword is gone, and he has his own weapon again."""
        self.stand()
        if self.clash:
            self.lose()
        eid, own, self.sword, self.own = self.sword, self.own, None, None
        if own:
            strikes.disarm(self.session, FORM, own)
        if eid in self.session.guids:
            self.session.remove_entity(eid)
        if eid:
            self.cup.dim()

    def dead(self):
        """He has died: the sword and the light are gone, the chalice is back, and he has to begin again with it, in the hall."""
        self.cup.back()
        self.cup.dim()
        self.drop()
        if self.portal and self.portal.inside:
            self.portal.shut()

    def leave(self):
        self.drop()
        self.cup.leave()
        if self.portal:
            self.portal, portal = None, self.portal
            portal.shut()

    def holds(self, monster):
        return monster == self.boss and self.left > 0

    def strike(self, monster, hit, skill):
        """A blow with the sword."""
        session = self.session
        if not self.own:
            return
        if not self.holds(monster):
            session.damage(monster, hit, CUTS * BLOWS[skill] * combat.growth(session.combat.level).get("baseHp", [100.0])[0], how=skill)
            return
        if not self.kneels:
            return
        blow = min(BLOWS[skill], self.rest)
        self.rest -= blow
        self.left = max(0.0, self.left - blow / CUT)
        session.set_props(self.boss, {"shield": self.full * self.left / HOLDS})
        if self.rest:
            return
        self.drop()
        if self.left:
            return
        session.entity_call("Behavior.RpcNotifyShieldExplode", True, 1.0, session.avatar_id.decode(), eid=self.boss)
        self.ward(False)
        session.later(OPEN, session.step, self.rise)

    def end(self, clash):
        """Nobody has said how it ended."""
        if self.clash == clash:
            self.lose()

    def lose(self):
        """He was too slow. In the live game Crota hits him then; here that is what he does anyway."""
        if self.clash:
            self.over(LOST)
            self.calm = time.monotonic() + PAUSE

    def over(self, how):
        """The client plays the end of the clash, and then it has the player's own screen and skills again."""
        clash, self.clash = PLACE + self.clash, 0
        self.tell(EVENT, clash, how)
        self.session.later(ENDS, self.session.step, functools.partial(self.release, clash))

    def release(self, clash):
        self.tell(EVENT, clash, CLOSED)
        self.tell(OVER, clash)

    def tell(self, command, clash, event=None):
        """Something about the skill of the clash, for the client."""
        me = self.session.avatar_id
        more = {KEY_EVENTS: [[clash, event]], KEY_WHOSE: me.decode(), KEY_ABOUT: ABOUT} if event else {prologue.KEY_ID: clash}
        self.session.entity_call("SkillLite.HandleTotalSkillLiteEventFromRPC", [[me.decode(), command, more]], eid=me)

    def win(self):
        """He has won the clash: Crota kneels, and the sword can cut the shield."""
        enemy = self.session.enemies.find(self.boss)
        if not self.clash or not self.own or not self.holds(self.boss) or not enemy:
            return
        self.over(WON)
        enemy.strike = []  # a blow that comes after this is an error for the client (coliseum.py)
        self.kneels = enemy.dazed = time.monotonic() + KNEELS
        self.session.enemies.stop(enemy, True)
        self.session.entity_call("State.HandleFromRPC", shields.DAZED, {}, eid=self.boss)


def meal(session, serfs):
    """The end: he eats a Thrall that nobody has killed, and that heals him."""
    boss = session.fight[0]
    left = [serf for serf in serfs if session.monsters.get(serf, 0) > 0]
    if not left or session.monsters.get(boss, 0) <= 0:
        return
    session.damage(left[0], {}, 1e9)
    session.monsters[boss] = min(session.full[boss], session.monsters[boss] + MEAL * session.full[boss])
    session.set_props(boss, {"hp": session.monsters[boss]})
    session.later(EATS / 3, session.step, functools.partial(meal, session, left[1:]))
