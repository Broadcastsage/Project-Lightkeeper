"""Crota's End, the raid (dungeons 200601 to 200604, 200605 to 200608 are the harder form): the Abyss, the Bridge, Ir Yut on hard and Crota.
docs/crota.md has more. The Abyss, from the client: the way along the 16 lanterns, the respawn points, the groups (each has the number of its lantern in its name) and how many of
each kind there are. The general plan left out most of the Thralls, because it did not know where they belong.
Ours: how many Thralls come at which lantern, which five lanterns require the Chalice, and that the bridge at the end is there when
everybody is dead. In the game that takes the Chalice of Light, which players hand to each other, and the darkness slows them down."""
import collections
import functools
import math
import random
import re
import time

import combat
import crew
import missions
import prologue
import shields
import strikes

ABYSS, CROTA = (200601, 200605), (200604, 200608)  # normal, harder
CROSSING = (200602, 200606)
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
# From videos of the live game (docs/crota.md): the clash begins when one walks up to him with the sword; when it is won he kneels, and the
# shield loses what the sword takes; that takes two swords
HOLDS = 2.0  # swords that the shield takes
CLOSE, PAUSE = 6.0, 5.0  # metres; seconds after a clash that was not won, until there can be another
PLACE = 2102  # SkillInfo: the clash is a skill of the player, which the server starts. It opens the screen with the button
FREE = 17.5  # seconds from the start of a clash until there can be another one: so long the client keeps its screen, also when it is won at once
SPENT = 2.5  # seconds after he has won until the sword is used up, and its part of the shield is gone. In the live game he cuts it himself while Crota
# kneels, but after a clash the client starts no blow of the sword any more (docs/crota.md)
CLASH = 20.0  # seconds after which a clash that nobody has ended is over: the client opens its screen after 1.5 and closes it 15 later
OPEN = 30.0  # seconds, from when the player can shoot again, until it is back
CUTS = 1.0  # of the health of a common soldier: what a blow costs everybody else, and him without his shield
FORM, TAKE, RELIC = "10040", 204, "CrotaSwordRelic"  # TAKE: InteractData, Interact_Get_Sword of HiveCrotaMiscEnum (UConst.py), held for a second
LIGHT = 2790  # Enlightened (CrotasEndBuff, UConst.py): without it the client shows no button at a sword
# The Chalice of Light. Its buffs and its button are from the client. Ours: how fast its light grows, and that one player alone needs nobody to
# take it from him: when it is full he is Enlightened, and it is back at its place
CUP, GROWS, ENGULFED = "HiveChaliceOfLight", 2772, 2795  # its Type; the light in his hands, by stacks; "Engulfed in Light", for a full one
FULL, BEAT, LIFT = 10, 1.5, 200  # stacks (leviathan.buff tells the client that there are 10); seconds for each; InteractData, Interact_Get_Chalice
PASS_RANGE, PASS_TIME = 3.0, 5.0  # metres and seconds for a teammate to take a full Chalice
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
    dungeon = next(one for one in (*ABYSS, *CROSSING, *CROTA, IR_YUT) if missions.script(one) is things)  # it is read only once
    if dungeon in CROSSING:
        return crossing(plan, things)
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
                step = {**step, "wards": [(HALF, pair, None)], "ir_yut": True}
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
              {**soul, "oversoul": next(key for key, thing in things.items() if thing["Type"] == CUP),
               "fight": f"Charge the Chalice and destroy the Oversoul ({DEADLINE}s)"}]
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


TOTEM = "HiveAnnihilationTotems"


class Totems:
    """Alone, either order. A team has to hold the two places together."""
    def __init__(self, acts, keys):
        self.acts, self.session = acts, acts.session
        self.left, self.since = {}, {}
        things = missions.script(self.session.dungeon)
        for key in keys:
            self.left[key] = tuple(missions.place(things[key])), things[key]["Property"]["countdown"]
            acts.set(key, {"GuideUI_visible": 1, "GuideUI_style": 1})
        self.session.later(0.25, self.session.step, self.tick)

    def tick(self):
        if not self.left:
            return
        now, session = time.monotonic(), self.session
        if len(self.left) == 2 and len(session.crew.members()) > 1:
            first, second = self.left.values()
            if not self.acts.together(first[0], second[0], 8):
                self.since.clear()
                session.later(0.25, session.step, self.tick)
                return
            if len(self.since) < 2:
                self.since.clear()  # a teammate joined during a solo hold
        for key, (spot, seconds) in list(self.left.items()):
            if not self.acts.near(spot, 8):
                self.since.pop(key, None)
            elif now - self.since.setdefault(key, now) >= seconds:
                self.acts.set(key, GONE)
                del self.left[key]
                if self.left:
                    next_spot, duration = next(iter(self.left.values()))
                    session.end_node()
                    session.start_node(prologue.NODE_TARGET_POS, session.quest, f"Hold the last totem for {duration:g}s.",
                                       **prologue.target(next_spot, 8))
        if self.left:
            session.later(0.25, session.step, self.tick)
        else:
            session.held()

    def clear(self):
        for key in self.left:
            self.acts.set(key, GONE)
        self.left.clear()


def crossing(plan, things):
    """The Bridge. SpaceData starts over a kilometre below the plate. On hard the general course visits the far bank first."""
    plate, bridge = (next(key for key, thing in things.items() if thing["Type"] == kind)
                     for kind in ("HiveSlateOccupyPoint", "HiveGroupBridge"))
    home = tuple(missions.place(things[plate]))
    far = min((tuple(missions.place(thing)) for thing in things.values() if thing["Type"] == "ProcessRebornPoint"),
              key=lambda spot: math.dist(home, spot))
    yaw = math.atan2(far[0] - home[0], far[2] - home[2])
    banks = {home: [], far: []}
    for index, fight in enumerate(plan):
        if "enemies" in fight:
            way = plan[index - 1]
            bank = min(banks, key=lambda pos: math.dist(pos, way["at"]))
            banks[bank].append(({**way, "floor": min(bank[1], way["at"][1]) - missions.FALL}, fight))

    def fights(bank):
        """Go from the bridge toward the back of the bank. Keep the waves at each place in order."""
        for way, fight in sorted(banks[bank], key=lambda pair: math.dist(bank, pair[0]["at"])):
            yield way
            yield fight

    def totems(bank):
        keys = sorted((key for key, thing in things.items() if thing["Type"] == TOTEM and
                       min(banks, key=lambda pos: math.dist(pos, missions.place(thing))) == bank), key=lambda key: missions.place(things[key])[2])
        if len(keys) != 2:
            return []
        return [{"hold": 180, "at": tuple(missions.place(things[keys[0]])), "text": "Hold both marked totems for 12s each.",
                 "totems": keys, "waves": [], "back": (bank, yaw), "floor": bank[1] - missions.FALL}]

    start = {"go": missions.GO, "at": home, "range": NEAR, "back": (home, yaw), "floor": home[1] - missions.FALL}
    across = {**start, "at": far, "sets": [(bridge, GROWING)]}
    other = [*totems(far), *fights(far)]
    if other:
        other[0]["back"] = (far, yaw)
    cup = next(key for key, thing in things.items() if thing["Type"] == CUP and name(thing) == "圣杯")
    relic = next(key for key, thing in things.items() if thing.get("PrefabID") == RELIC and name(thing) == "邪魔族刀剑1")
    fetch = {"hold": 240, "text": "Charge the Chalice, then take the sword.", "at": tuple(missions.place(things[cup])),
             "waves": [], "crossing": (cup, relic, far), "floor": start["floor"], "back": start["back"]}
    across.update(go="Cross with the sword, the Chalice or Enlightened. Bring the sword to the checkpoint.", sword_crossing=True)
    return_to_plate = dict(start)
    for step in [return_to_plate, across, *other]:
        step["blade"] = True
        if any(kind == BEARER + "_WithShield" for kind, *_ in step.get("enemies", ())):
            step["fight"] = "Defeat the shielded Knight with the sword."
            break
    return [start, *fights(home), *totems(home), fetch, return_to_plate,
            {"hold": 10 * STAND, "text": missions.GO, "at": home, "waves": [], "lines": (), "unmarked": True, "zone": (plate, STAND), "blade": True},
            across, *other]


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
    cup = next(key for key, thing in things.items() if thing["Type"] == CUP and missions.place(thing)[1] < DEEP)
    altars = {name(thing): tuple(missions.place(thing)) for thing in things.values() if thing["Type"] == "HiveLightAltar"}
    guardian = next((thing.get("PrefabID") for thing in things.values() if name(thing) == "圣杯守护者"), None)
    runes = collections.defaultdict(list)
    for key, thing in things.items():
        if thing["Type"] == "HiveRuneDestructible" and (match := re.fullmatch(r"Hive符文可破坏物(\d+)-\d+", name(thing))):
            runes[int(match[1])].append(key)
    # Five altars. On hard, use the last group with five runes in place of the last lamp.
    stops = (1, 4, 8, 12, 14 if runes[14] and "Hive光能领奖台14" in altars else 16)
    for n, (key, spot) in sorted(lanterns.items()):
        back = points.get(n) or back
        way = {"go": missions.GO, "at": spot, "range": NEAR, "back": (back, math.atan2(spot[0] - back[0], spot[2] - back[2])), "floor": spot[1] - 40}
        if n == 1:  # he would fall for a kilometre
            steps.append({**way, "at": back, "take": way["back"], "sets": [(other, DARK) for other, _ in lanterns.values()]})
        if n in stops:
            count = stops.index(n) + 1
            text = "Charge the Chalice and shoot the marked runes" if runes[n] else "Take the Chalice of Light and let it fill"
            steps.append({"hold": 240, "text": f"{text} ({count}/5).",
                          "at": altars[f"Hive光能领奖台{n}"], "waves": [], "altar": (cup, count), "runes": runes[n],
                          "back": way["back"], "floor": way["floor"]})
            if guardian and runes[n]:
                for key, (label, position) in groups.items():
                    if label == f"刷怪笼-锁台怪{n}":
                        steps[-1]["guardian"] = guardian, position, missions.turn(things, things[key])
                        steps[-1]["text"] = f"Charge the Chalice, shoot the marked runes and defeat the Knight ({count}/5)."
                        break
            way.update(go="Bring the Light to the lantern.", range=5.0, lantern=count)
        if n > 1:
            way["darkness"] = True
        steps += [way, {**fight, "enemies": who[n], "sets": [(key, LIT)]}]
    bridge, door = (next((key, tuple(missions.place(thing))) for key, thing in things.items() if name(thing) == label)
                    for label in ("Hive组合超灵桥-结尾", "Hive克洛塔第一关关底大门"))
    steps[-1]["sets"].append((door[0], {"Status_state": 1}))
    return [*steps, {"go": "Cross the bridge to the exit.", "at": (door[1][0] - NEAR, *door[1][1:]), "range": 5.0,
                     "floor": door[1][1] - 40, "back": (points[20], math.pi / 2), "sets": [(bridge[0], BRIDGE), (door[0], OPENED)]}]


DARK_SECONDS = 60


class Darkness:
    """A minute to reach the next lantern. Combat and Chalice stops are untimed locally."""
    def __init__(self, acts):
        self.acts, self.session = acts, acts.session
        self.start()

    def start(self):
        session = self.session
        session.set_props(session.strikes.data, {"darknessWipeOutConfCountDown": DARK_SECONDS, "darknessWipeOutStartTime": time.time()})
        session.later(DARK_SECONDS, session.step, self.expire)

    def expire(self):
        if self.acts.darkness is self:
            self.session.crew.wipe()
            if self.acts.darkness is self:
                self.start()

    def clear(self):
        if self.session.strikes.data:
            self.session.set_props(self.session.strikes.data, {"darknessWipeOutStartTime": 0.0, "darknessWipeOutConfCountDown": 0})


RETURN_SECONDS, RETURN_NODE = 90, "crotaReturn"  # local window shared by the players behind the portal


class Portal:
    """The way behind the large portal, for the team of a session: in with the light, the Knight with the sword, and out through one of three doors.
    beyond: where one arrives, and who is there (crota)."""
    def __init__(self, session, duel, beyond):
        self.session, self.duel, (self.start, self.yaw), self.crew = session, duel, beyond["to"], beyond["crew"]
        script = missions.script(session.dungeon)
        self.keys = {name(thing): key for key, thing in script.items() if name(thing) == OUTER or DOOR.match(name(thing)) or SPAN.match(name(thing))}
        self.doors = sorted(label for label in self.keys if DOOR.match(label))
        self.spots = {label: tuple(missions.place(script[key])) for label, key in self.keys.items()}
        self.deadline, self.remaining = None, 0
        self.inside, self.right, self.there = [], None, []  # the players inside; the door that leads out, once there are doors; the enemies inside
        session.later(0.3, session.step, functools.partial(self.tick, session.step))

    def tick(self, step):
        """Where they are, is asked three times a second."""
        session, acts, duel = self.session, self.session.acts, self.duel
        if acts.duel is not duel or duel.portal is not self:
            return
        if self.inside:
            remaining = math.ceil(self.deadline - time.monotonic())
            if remaining <= 0:
                # A sword already carried back into the hall belongs to the player outside.
                if duel.sword and (not duel.own or duel.holder in self.inside):
                    duel.drop()
                self.empty()
            elif remaining != self.remaining:
                self.remaining = remaining
                for who in self.inside:
                    strikes.progress(who, RETURN_NODE, remaining, RETURN_SECONDS)
        opened = bool(self.inside or duel.cup.lit and not duel.own)
        if opened != (self.keys[OUTER] in acts.scene):
            acts.set(self.keys[OUTER], OPENED if opened else GONE)
        for who in session.crew.standing():
            if not who.position:
                continue
            if who not in self.inside:
                if who in duel.cup.lit and not duel.own and math.dist(who.position, self.spots[OUTER]) < DOORWAY:
                    self.enter(who)
            elif who.position[1] < self.start[1] - FALL:
                self.begin(who)
            elif self.right:
                door = next((label for label in self.doors if math.dist(who.position, self.spots[label]) < DOORWAY), None)
                if door == self.right:
                    self.out(who)
                elif door:
                    self.begin(who)
        session.later(0.3, step, functools.partial(self.tick, step))

    def put(self, who, spot, yaw):
        """Each has a place of his own there: two in one spot can fall through the floor (crew.beside)."""
        who.teleport(crew.beside(spot, yaw, self.session.crew.members().index(who)), yaw)

    def begin(self, who):
        """Where one arrives."""
        self.put(who, self.start, self.yaw)

    def enter(self, who):
        """The enemies are there from the first player on."""
        if not self.inside:
            self.deadline, self.remaining = time.monotonic() + RETURN_SECONDS, RETURN_SECONDS
        self.inside.append(who)
        strikes.objective(who, RETURN_NODE, "Return through the portal", "Seconds left", self.remaining, RETURN_SECONDS)
        self.begin(who)
        if len(self.inside) == 1:
            before = set(self.session.helpers)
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

    def out(self, who):
        """Back in the hall, beside the portal. The last one shuts it."""
        x, y, z = self.spots[OUTER]
        self.gone(who)
        self.put(who, (x, y + 0.3, z + 2 * DOORWAY), 0.0)

    def gone(self, who):
        """He is not inside any more."""
        who.set_attr(who.avatar_id, ["Task_taskUIControlNodes", RETURN_NODE], None)
        self.inside.remove(who)
        if not self.inside:
            self.shut()

    def empty(self):
        """There is no sword to be had in there any more: everybody back into the hall."""
        for who in reversed(self.inside):
            self.out(who)

    def shut(self):
        """Nothing is left inside."""
        for who in self.inside:
            who.set_attr(who.avatar_id, ["Task_taskUIControlNodes", RETURN_NODE], None)
        self.deadline, self.remaining = None, 0
        session, self.inside, self.right = self.session, [], None
        for label, key in self.keys.items():
            session.acts.set(key, GONE)
        for monster in self.there:
            if monster in session.helpers:
                session.helpers.remove(monster)
            if session.monsters.pop(monster, 0) > 0 or monster in session.guids:
                session.remove_entity(monster)
        self.there = []


class Chalice:
    """The Chalice of Light of a level script, for the team of a session. One carries it at a time."""
    def __init__(self, session, key):
        self.session, self.key, self.eid = session, key, None
        self.who = session  # the session of the player who carries it, or has carried it last
        self.light = 0  # how many stacks he has while he carries it
        self.lit = []  # the sessions of those who are Enlightened
        self.turn = 0  # how often it was taken or put back: an old timer does nothing

    def lay(self, spot=None):
        """It is at its place or on one of the altars in the Abyss."""
        script = missions.script(self.session.dungeon)
        self.eid = self.session.create_in_space(CUP, {
            **missions.ids(script, self.key), "carryOwnerID": "", "chaliceBuffID": GROWS, "engulfedInLightBuffID": ENGULFED, "enlightenedBuffID": LIGHT,
            "exhaustedLightBuffID": 2901, "mustLightArea": False, **strikes.usable(LIFT, 0, None)}, spot or missions.place(script[self.key]))

    def use(self, eid, who):
        """He takes it, and its light begins to grow."""
        if self.eid is None or eid != self.eid or who in self.lit or who.combat.dead:
            return
        if self.light:
            if self.light == FULL and self.near(who):
                self.bless(self.turn, who)
            return
        self.take(who)

    def near(self, who):
        return (who is not self.who and who not in self.lit and who.position is not None and self.who.position is not None
                and math.dist(who.position, self.who.position) <= PASS_RANGE)

    def take(self, who):
        eid = self.eid
        self.who = who
        self.session.set_props(eid, {"carryOwnerID": who.avatar_id.decode()})
        self.turn += 1
        self.grow(self.turn)

    def grow(self, turn):
        who = self.who
        if turn != self.turn:
            return
        self.light += 1
        who.leviathan.buff(who.avatar_id, GROWS, self.light)
        if self.light == FULL:
            who.leviathan.buff(who.avatar_id, ENGULFED)  # the client says that it is full
        self.schedule()

    def schedule(self):
        """Timers belong to one mission step. Continue a handoff on the next step without adding a stack."""
        session = self.session
        if self.light < FULL:
            session.later(BEAT, session.step, functools.partial(self.grow, self.turn))
            return
        delay = PASS_TIME if any(self.near(one) for one in session.crew.standing()) else BEAT
        session.later(delay, session.step, functools.partial(self.bless, self.turn))

    def bless(self, turn, receiver=None):
        """The outgoing carrier is Enlightened. Without a handoff it returns to its place."""
        if turn == self.turn:
            self.back()
            self.lit = [*(one for one in self.lit if one is not self.who), self.who]
            self.who.leviathan.buff(self.who.avatar_id, LIGHT)
            if receiver:
                self.take(receiver)

    def dim(self, who):
        """His light is gone."""
        self.lit = [one for one in self.lit if one is not who]
        who.leviathan.buff(who.avatar_id, LIGHT, 0)

    def back(self):
        """It is out of his hands, and at its place again."""
        if self.light:
            for buff in (GROWS, ENGULFED):
                self.who.leviathan.buff(self.who.avatar_id, buff, 0)
            self.session.set_props(self.eid, {"carryOwnerID": ""})
        self.light, self.turn = 0, self.turn + 1

    def leave(self):
        self.back()
        for who in self.lit:  # he has the light, and never took a sword with it
            self.dim(who)
        if self.eid in self.session.guids:
            self.session.remove_entity(self.eid)
        self.eid = None

    def dead(self, who):
        if self.who is who:
            self.back()
        if who in self.lit:
            self.dim(who)


DEADLINE = 60  # local estimate, includes time to charge the Chalice


class Oversoul(Chalice):
    """After the first duel. Anyone can take the Chalice, but only the Enlightened can damage the Oversoul."""
    def __init__(self, session, key):
        super().__init__(session, key)
        self.boss = session.fight[0]
        self.lay()
        self.arm()

    def arm(self):
        self.session.later(DEADLINE, self.session.step, self.expire)

    def expire(self):
        session = self.session
        if session.acts.soul is self and session.monsters.get(self.boss, 0) > 0:
            self.back()
            for player in self.lit:
                self.dim(player)
            session.crew.wipe()
            self.arm()


RUNE_MODEL = "s3127"


def show_rune(acts, key, rune, right):
    """The level has no model here. The client needs an invisible one (BaseModel) to show the rune."""
    return acts.set(key, {"charid": RUNE_MODEL, "runeIndex": rune, "Status_state": 2, "maxhp": 1.0, "hp": 1.0, "camp": 3,
                          "GuideUI_visible": int(right)})


class Altar(Chalice):
    """Abyss. One player fills the Chalice for the team, then the lantern can be lit."""
    def __init__(self, session, key, count, spot):
        super().__init__(session, key)
        self.count, self.ready = count, False
        self.shots = {}
        self.guardian = None
        self.lay(spot)

    def bless(self, turn, receiver=None):
        if self.turn != turn or self.ready or self.shots:
            return
        super().bless(turn, receiver)
        acts = self.session.acts
        keys = acts.step.get("runes", ())
        if not keys:
            self.complete()
            return
        self.turn += 1  # a teammate who took the Chalice keeps it without charging again
        if guard := acts.step.get("guardian"):
            before = set(self.session.helpers)
            self.session.reinforce([guard])
            for eid in set(self.session.helpers) - before:
                if (enemy := self.session.enemies.find(eid)) and enemy.prefab_id == guard[0]:
                    self.guardian = eid
                    self.session.strikes.protect(enemy, True)
                    break
        right = random.sample(keys, max(1, len(keys) - 2))
        reader = self.lit[0]
        together = any(one is not reader for one in self.session.crew.standing())
        for key, rune in zip(keys, random.sample(RUNES, len(keys))):
            eid = show_rune(acts, key, rune, key in right and not together)
            self.shots[eid] = key, key in right
            if together and key in right:
                with reader.crew.only():
                    reader.set_props(eid, {"GuideUI_visible": 1})

    def dead(self, who):
        reader = who in self.lit
        super().dead(who)
        if reader:  # the remaining players must still be able to see the clues
            for eid, (_, right) in self.shots.items():
                if right:
                    self.session.set_props(eid, {"GuideUI_visible": 1})

    def shot(self, eid, who):
        if eid not in self.shots:
            return False
        key, right = self.shots[eid]
        if not right or who in self.lit and any(one is not who for one in self.session.crew.standing()):
            self.session.entity_call("RuneHitFailure", eid=eid)
            return True
        del self.shots[eid]
        self.session.acts.set(key, GONE)
        if not any(marked for _, marked in self.shots.values()):
            if self.guardian and (enemy := self.session.enemies.find(self.guardian)):
                self.hide()
                self.session.strikes.protect(enemy, False)
                self.session.set_props(self.guardian, {"GuideUI_visible": 1})
            else:
                self.complete()
        return True

    def hide(self):
        for key, _ in self.shots.values():
            self.session.acts.set(key, GONE)
        self.shots.clear()

    def complete(self):
        self.hide()
        self.ready = True
        self.session.held()

    def leave(self):
        self.hide()
        super().leave()


class Duel:
    """Crota's shield, which only a sword breaks, for the team of a session. One at a time has a sword. key: that of the sword in the level script. It lies where the Knight behind
    the portal dies. beyond: see Portal."""
    def __init__(self, session, key, beyond):
        self.session, self.key, self.beyond = session, key, beyond
        self.cup = Chalice(session, next(key for key, thing in missions.script(session.dungeon).items() if thing["Type"] == CUP))
        self.boss, self.left = None, 0.0  # Crota; how many swords his shield still holds
        self.kneels = 0.0  # since when he does
        self.calm = 0.0  # no clash before that
        self.clash = 0  # the number of the clash that is on, else 0
        self.clashes = 0
        self.free = 0.0  # when the client has closed the screen of the last clash
        self.full = 0.0  # what the client shows of it
        self.portal = None  # the way to the sword
        self.sword = self.own = None  # the sword that is there, and the slot of his own weapon while he carries it
        self.holder = session  # the session of the player who has it, or had it last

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

    def use(self, eid, who):
        """One of them takes the chalice or the sword."""
        if not (self.own and self.holder is who):
            self.cup.use(eid, who)
        if eid != self.sword or self.own or who not in self.portal.inside or who not in self.cup.lit or self.cup.light and self.cup.who is who:
            return
        self.holder = who
        self.own = strikes.arm(who, FORM, eid, {"belongEtsName": missions.script(self.session.dungeon)[self.key]["script"],
                                                         "entityType": "InteractWeaponEntity", "entityKey": self.key}, loaded=True)
        if self.own:
            self.session.set_props(eid, {"visible": False, "GuideUI_visible": 0})
            self.portal.lead()
            self.meet(self.sword)

    def meet(self, sword):
        """Whether he has come close to Crota with the sword is asked twice a second."""
        session = self.session
        if sword != self.sword or not self.own:
            return
        now, enemy, who = time.monotonic(), session.enemies.find(self.boss), self.holder
        if enemy and self.holds(self.boss) and not (self.clash or self.kneels) and now >= self.calm and who in session.crew.standing() and (
                who.position and math.dist(who.position, enemy.pos) < CLOSE):
            self.clashes += 1
            self.clash, self.free = self.clashes, now + FREE
            me = who.avatar_id
            who.entity_call("SkillLite.HandleTotalSkillLiteEventFromRPC", [[me.decode(), prologue.CMD_START, {
                prologue.KEY_SKILL: PLACE, prologue.KEY_ID: PLACE + self.clash}]], eid=me)
            session.later(CLASH, session.step, functools.partial(self.end, self.clash))
            session.later(FREE + 0.5, session.step, functools.partial(self.wake, self.clash))
        session.later(0.5, session.step, functools.partial(self.meet, sword))

    def wake(self, clash):
        """The client has closed the screen of the clash: Crota gets up."""
        if clash == self.clashes:
            self.stand()

    def stand(self):
        """He gets up again."""
        if not self.kneels:
            return
        enemy = self.session.enemies.find(self.boss)
        self.kneels, self.calm = 0.0, max(time.monotonic(), self.free)
        if enemy:
            enemy.dazed = 0.0
            self.session.entity_call("State.HandleFromRPC", shields.AWAKE, {}, eid=self.boss)

    def drop(self):
        """The sword is gone, and he has his own weapon again."""
        if self.clash:
            self.lose()
        eid, own, self.sword, self.own = self.sword, self.own, None, None
        if own:
            strikes.disarm(self.holder, FORM, own)
        if eid in self.session.guids:
            self.session.remove_entity(eid)
        if own:
            self.cup.dim(self.holder)
        if self.portal and self.portal.right:  # the next sword needs the next Knight
            self.portal.empty()

    def dead(self, who):
        """One of them has died, or has left: his sword and his light are gone, and so is the chalice from his hands. If nobody else has a sword or
        looks for one, they begin again in the hall."""
        if self.cup.who is who:
            self.cup.back()
        self.cup.dim(who)
        if self.portal and who in self.portal.inside:
            self.portal.gone(who)
        if self.own and self.holder is who:
            self.stand()
            self.drop()
        elif not self.own and self.sword and not (self.portal and self.portal.inside):  # it lay in there
            self.drop()

    def leave(self):
        self.drop()
        self.cup.leave()
        if self.portal:
            self.portal, portal = None, self.portal
            portal.shut()

    def holds(self, monster):
        return monster == self.boss and self.left > 0

    def strike(self, monster, hit, skill, who):
        """A blow with the sword. His shield it does not hurt: only a won clash does."""
        if self.own and self.holder is who and not self.holds(monster):
            who.damage(monster, hit, CUTS * BLOWS[skill] * combat.growth(who.combat.level).get("baseHp", [100.0])[0], how=skill)

    def spend(self, sword):
        """The sword that has won is used up, and its part of the shield is gone."""
        session = self.session
        if sword != self.sword or not self.own or not self.holds(self.boss):
            return
        self.left = max(0.0, self.left - 1)
        session.set_props(self.boss, {"shield": self.full * self.left / HOLDS})
        self.drop()
        if self.left:
            return
        self.holder.triumphs.happened("CustomEnumTrigger", crotaBeakShield=1)
        session.entity_call("Behavior.RpcNotifyShieldExplode", True, 1.0, self.holder.avatar_id.decode(), eid=self.boss)
        self.ward(False)
        session.later(OPEN + max(0.0, self.free - time.monotonic()), session.step, self.rise)

    def end(self, clash):
        """Nobody has said how it ended."""
        if self.clash == clash:
            self.lose()

    def lose(self, who=None):
        """He was too slow. In the live game Crota hits him then; here that is what he does anyway. who: the player who says so."""
        if self.clash and who in (None, self.holder):
            self.clash, self.calm = 0, max(time.monotonic(), self.free) + PAUSE

    def win(self, who):
        """He has won the clash: Crota kneels, and his shield loses what a sword takes."""
        enemy = self.session.enemies.find(self.boss)
        if not self.clash or not self.own or who is not self.holder or not self.holds(self.boss) or not enemy:
            return
        self.clash, enemy.strike = 0, []  # a blow that comes after this is an error for the client (coliseum.py)
        self.kneels, self.calm = time.monotonic(), self.free
        enemy.dazed = self.kneels + CLASH  # he gets up when the player can do something again (wake)
        self.session.later(SPENT, self.session.step, functools.partial(self.spend, self.sword))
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
