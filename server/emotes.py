"""Emotes of one's own (docs/emotes.md), for the game's own quick menu. A player puts files with movements into runtime/emotes; three small ones of ours
are there from the start.

Every file becomes the same thing, a `Dance`: for each frame, where each bone of a person points (`dir`, to the next joint) and where its front is (`front`),
as seen by the person: left, up, forward. That fits any skeleton. The half in the client (client/emotes.py) turns the bones of the character that way.
Readers: `READERS` {ending: function(path) -> [Later]}. They only look what is in a file; it is read when the player picks it, in a thread of its own,
as that takes seconds for a long one. BVH is what motion capture and Blender write."""
import asyncio
import functools
import hashlib
import json
import math
import os
import re
import struct
import time

import clientcode
import hotfix

BONES = ("pelvis", "spine0", "spine1", "spine2", "spine3", "neck", "head",
         *(f"{side}_{bone}" for side in "lr" for bone in ("clav", "upper", "fore", "hand", "thigh", "calf", "foot", "toe")))
MAGIC, UNIT = b"LKEM1\0\0\0", 16384.0
MOST = 5400  # frames: three minutes
BIG = 256 << 20
TIDY = re.compile(r"[^A-Za-z0-9 '!?.,()&+-]")


class Dance:
    """frames: [(root, {bone: (dir, front)})], root in heights of the hip, 0 while he stands. It begins again at the frame `loop`; None: it ends."""
    def __init__(self, name, fps, frames, loop=0):
        self.name, self.fps, self.frames, self.loop = TIDY.sub("", name).strip()[:40] or "Emote", fps, frames, loop

    def pack(self):
        """For the client: magic, fps, frames, loop, bones; per frame 3 numbers for the root and 6 for each bone."""
        out = [MAGIC, struct.pack("<f3I", self.fps, len(self.frames), len(self.frames) if self.loop is None else min(self.loop, max(0, len(self.frames) - 2)), len(BONES))]
        line = struct.Struct(f"<{3 + 6 * len(BONES)}h")
        for root, bones in self.frames:
            numbers = [max(-32767, min(32767, round(v * UNIT / 2))) for v in root]
            for bone in BONES:
                numbers += [max(-32767, min(32767, round(v * UNIT))) for pair in bones[bone] for v in pair]
            out.append(line.pack(*numbers))
        return b"".join(out)


class Later:
    """A dance that is not read yet: its name, how long it is, and how to get it."""
    def __init__(self, name, seconds, make):
        self.name, self.seconds, self.make = TIDY.sub("", name).strip()[:40] or "Emote", seconds, make


# ---- vectors ----
def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def unit(a, other=(0.0, 1.0, 0.0)):
    size = math.sqrt(dot(a, a))
    return (a[0] / size, a[1] / size, a[2] / size) if size > 1e-6 else other


def across(a, along):
    """The part of a that is not along the other one."""
    much = dot(a, along)
    return a[0] - much * along[0], a[1] - much * along[1], a[2] - much * along[2]


def turn(m, v):
    return dot(m[0], v), dot(m[1], v), dot(m[2], v)


def times(a, b):
    columns = tuple(zip(*b))
    return tuple(tuple(dot(row, column) for column in columns) for row in a)


def about(axis, angle):
    """Rows of the matrix that turns a column by so many radians."""
    x, y, z = unit(axis)
    c, s = math.cos(angle), math.sin(angle)
    t = 1 - c
    return ((t * x * x + c, t * x * y - s * z, t * x * z + s * y), (t * x * y + s * z, t * y * y + c, t * y * z - s * x),
            (t * x * z - s * y, t * y * z + s * x, t * z * z + c))


# ---- BVH ----
JOINTS = {  # our bone: what others call it, without the case, spaces and signs. {} is l or r, or the whole word
    "pelvis": r"hips?|pelvis|root", "neck": r"neck\d?|neck1", "head": r"head",
    "clav": r"{}(shoulder|clavicle|collar|collarbone|clav)", "upper": r"{}(arm|upperarm|shldr|uparm)", "fore": r"{}(forearm|lowerarm|elbow|loarm)",
    "hand": r"{}(hand|wrist)", "thigh": r"{}(upleg|thigh|upperleg|hip)", "calf": r"{}(leg|shin|calf|lowerleg|knee|lowleg)", "foot": r"{}(foot|ankle)",
    "toe": r"{}(toe|toebase|toes|ball)"}


class Joint:
    def __init__(self, name, parent):
        self.name, self.parent, self.offset, self.channels, self.children = name, parent, (0.0, 0.0, 0.0), [], []


def title(path):
    return os.path.splitext(os.path.basename(path))[0].replace("_", " ")


def bvh_list(path):
    count = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for number, line in enumerate(f):
            if line.strip().startswith("Frames:"):
                count = int(line.split(":")[1])
            if line.strip().startswith("Frame Time:"):
                return [Later(title(path), count * float(line.split(":")[1]), lambda: bvh(path))]
            if number > 20000:
                break
    raise ValueError("no BVH file")


def bvh(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        head, _, motion = f.read().partition("MOTION")
    joints, here = [], None
    for line in head.splitlines():
        word, *rest = line.split() or [""]
        if word in ("ROOT", "JOINT", "End"):
            here = Joint(" ".join(rest) if word != "End" else "", here)
            joints.append(here)
            if here.parent:
                here.parent.children.append(here)
        elif word == "OFFSET":
            here.offset = tuple(map(float, rest[:3]))
        elif word == "CHANNELS":
            here.channels = [one.lower() for one in rest[1:]]
        elif word == "}":
            here = here.parent
    numbers = re.search(r"Frames:\s*(\d+)\s+Frame Time:\s*([\d.eE+-]+)\s*(.*)", motion, re.S)
    if not joints or not numbers or float(numbers[2]) <= 0:
        raise ValueError("no BVH file")
    names = {}
    for joint in joints:
        clean = re.sub(r"[^a-z0-9]", "", joint.name.split(":")[-1].lower())
        clean = re.sub(r"^(mixamorig\d*|bip0*1|b(?=[lr](?:hand|foot|thigh|calf|clav|upperarm|forearm|toe)))", "", clean)
        for bone, pattern in JOINTS.items():
            for side, words in (("", ("",)),) if "{}" not in pattern else (("l_", ("left", "l")), ("r_", ("right", "r"))):
                if side + bone not in names and any(re.fullmatch(pattern.replace("{}", word), clean) for word in words):
                    names[side + bone] = joint
    needed = ["pelvis", "head", *(f"{side}_{bone}" for side in "lr" for bone in ("upper", "fore", "hand", "thigh", "calf", "foot"))]
    if missing := [bone for bone in needed if bone not in names]:
        raise ValueError("it has no " + ", ".join(missing[:3]))
    spine, joint = [], names["head"].parent
    while joint and joint is not names["pelvis"]:
        if joint is not names.get("neck") and not joint.name.lower().startswith("neck"):
            spine.insert(0, joint)
        joint = joint.parent
    spine = spine or [names["pelvis"]]
    for n in range(4):
        names[f"spine{n}"] = spine[round(n * (len(spine) - 1) / 3)]
    names.setdefault("neck", names["head"])

    rest = {}
    for joint in joints:
        base = rest.get(joint.parent, (0.0, 0.0, 0.0))
        rest[joint] = tuple(a + b for a, b in zip(base, joint.offset))

    def between(a, b):
        return tuple(y - x for x, y in zip(rest[a], rest[b]))

    def axis(v):  # skeletons stand along the axes
        n = max(range(3), key=lambda k: abs(v[k]))
        return tuple(math.copysign(1.0, v[k]) if k == n else 0.0 for k in range(3))
    up = axis(between(names["pelvis"], names["head"]))
    left = axis(across(between(names["r_thigh"], names["l_thigh"]), up))
    forward = cross(left, up)
    own = left, up, forward
    high = abs(dot(between(names["l_foot"], names["pelvis"]), up)) or 1.0

    # In the pose of the offsets: where each bone points and has its front
    nexts = {"clav": "upper", "upper": "fore", "fore": "hand", "thigh": "calf", "calf": "foot", "foot": "toe"}
    still = {}
    for bone in BONES:
        side, _, kind = bone.rpartition("_")
        joint = names.get(bone)
        if joint is None:
            continue
        to = names.get(f"{side}_{nexts[kind]}") if side and kind in nexts else None
        if not side:
            along = up
        elif to:
            along = unit(between(joint, to))
        elif kind == "hand":
            along = unit(between(names[f"{side}_fore"], joint))
        else:
            along = forward  # a foot without toes, and the toes
        front = up if kind in ("foot", "toe") else forward
        still[bone] = along, unit(across(front, along), forward)

    values = list(map(float, numbers[3].split()))
    wide = sum(len(joint.channels) for joint in joints)
    count = min(int(numbers[1]), len(values) // max(1, wide))
    pace = max(1, round(1 / float(numbers[2]) / 30))  # 30 a second are enough
    axes = {"xrotation": (1, 0, 0), "yrotation": (0, 1, 0), "zrotation": (0, 0, 1)}
    places, frames, begin = ("xposition", "yposition", "zposition"), [], None
    for number in range(0, count, pace):
        row, at, turned, place = values[number * wide:(number + 1) * wide], 0, {}, names["pelvis"].offset
        for joint in joints:
            m = turned.get(joint.parent) or ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
            moved = list(joint.offset)
            for channel in joint.channels:
                if channel in axes:
                    m = times(m, about(axes[channel], math.radians(row[at])))
                elif channel in places:
                    moved[places.index(channel)] = row[at]
                at += 1
            turned[joint] = m
            if joint is names["pelvis"]:
                place = moved
        spot = turn(own, place)
        begin = begin or (spot[0], turn(own, rest[names["pelvis"]])[1] if abs(spot[1]) > high / 2 else spot[1], spot[2])
        bones = {bone: tuple(turn(own, turn(turned[names[bone]], v)) for v in pair) for bone, pair in still.items()}
        frames.append((tuple(max(-1.9, min(1.9, (a - b) / high)) for a, b in zip(spot, begin)), complete(bones)))
        if len(frames) >= MOST:
            break
    if len(frames) < 2:
        raise ValueError("it has no movement")
    return Dance(title(path), 1 / float(numbers[2]) / pace, frames)


def complete(bones):
    """What a skeleton does not have goes with its neighbour."""
    for side in "lr":
        foot = bones[f"{side}_foot"]
        bones.setdefault(f"{side}_toe", foot)
        if f"{side}_clav" not in bones:
            chest = bones["spine3"]
            aside = cross(chest[0], chest[1])
            bones[f"{side}_clav"] = aside if side == "l" else tuple(-v for v in aside), chest[1]
    return bones


READERS = {".bvh": bvh_list}


# ---- ours ----
def person(root=(0.0, 0.0, 0.0), **turns):
    """A person who stands with his arms down, bent: {bone: (forwards, to his left, about himself)} in degrees, each with all that hangs on it."""
    down, up, front = (0.0, -1.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
    bones = {}

    def bend(m, bone):
        ahead, left, round_ = (math.radians(v) for v in turns.get(bone, (0, 0, 0)))
        return times(times(times(m, about((1, 0, 0), ahead)), about((0, 0, 1), -left)), about((0, 1, 0), round_))

    def put(m, bone, along, face):
        bones[bone] = turn(m, along), turn(m, face)
    m = pelvis = bend(((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), "pelvis")
    put(m, "pelvis", up, front)
    for n in range(4):
        m = bend(m, f"spine{n}")
        put(m, f"spine{n}", up, front)
    chest = m
    for bone in "neck", "head":
        m = bend(m, bone)
        put(m, bone, up, front)
    for side, way in ("l", 1.0), ("r", -1.0):
        put(chest, f"{side}_clav", (way, 0.0, 0.0), front)
        m = chest
        for bone in "upper", "fore", "hand":
            m = bend(m, f"{side}_{bone}")
            put(m, f"{side}_{bone}", down, front)
        m = pelvis
        for bone in "thigh", "calf":
            m = bend(m, f"{side}_{bone}")
            put(m, f"{side}_{bone}", down, front)
        m = bend(m, f"{side}_foot")
        put(m, f"{side}_foot", front, up)
        put(m, f"{side}_toe", front, up)
    return root, bones


def knees(much, side):
    """A leg that is bent by so many degrees at the hip, with the foot flat on the ground. How far the hip comes down is in `sink`."""
    return {f"{side}_thigh": (-much, 0, 0), f"{side}_calf": (2 * much, 0, 0), f"{side}_foot": (-much, 0, 0)}


def sink(much):
    return math.cos(math.radians(much)) - 1.0


def beat(frames, make):
    return [make(2 * math.pi * n / frames) for n in range(frames)]


def bounce(t):
    low = 16 + 12 * math.cos(2 * t)
    swing = math.sin(t)
    return person((0.05 * swing, sink(low), 0.0), **knees(low, "l"), **knees(low, "r"), spine1=(6, 9 * swing, 10 * swing), head=(-4, -8 * swing, 0),
                  l_upper=(-25 - 25 * swing, 14, 0), r_upper=(-25 + 25 * swing, -14, 0), l_fore=(-85 - 15 * swing, 0, 0), r_fore=(-85 + 15 * swing, 0, 0))


def hello(t):
    low = 8 + 4 * math.cos(2 * t)
    return person((0.0, sink(low), 0.0), **knees(low, "l"), **knees(low, "r"), spine1=(0, 5 * math.sin(t), 0), head=(0, 8 * math.sin(t), 0),
                  l_upper=(-6, 10, 0), l_fore=(-14, 0, 0), r_upper=(0, -118, 0), r_fore=(0, -38 + 26 * math.sin(3 * t), 0))


def machine(t):
    """In steps, as a robot."""
    step = int(t / (2 * math.pi) * 8)
    part = min(1.0, (t / (2 * math.pi) * 8 - step) * 4)

    def at(*values):
        a, b = values[(step - 1) % 8], values[step % 8]
        return a + (b - a) * part
    return person((0.0, sink(8), 0.0), **knees(8, "l"), **knees(8, "r"), pelvis=(0, 0, at(0, 0, 25, 25, 0, 0, -25, -25)),
                  spine2=(at(0, 15, 15, 0, 0, 15, 15, 0), 0, 0), head=(0, 0, at(0, 40, 40, 0, 0, -40, -40, 0)),
                  l_upper=(at(0, -90, -90, 0, 0, 0, 0, 0), 12, 0), l_fore=(at(-90, 0, -90, -90, -90, 0, -90, -90), 0, 0),
                  r_upper=(at(0, 0, 0, 0, 0, -90, -90, 0), -12, 0), r_fore=(at(-90, 0, -90, -90, -90, 0, -90, -90), 0, 0))


def ours():
    return [Later(name, frames / 30, lambda name=name, frames=frames, make=make: Dance(name, 30.0, beat(frames, make)))
            for name, frames, make in (("Bounce", 36, bounce), ("Hello", 60, hello), ("Robot", 120, machine))]


# ---- the player ----
OURS = "lightkeeper emotes"  # how the half in the client marks its own messages (battlepass.cs_Recharge__CheckRechargeValid)
HERE = os.path.dirname(os.path.abspath(__file__))
CLIENT = os.path.join(HERE, "client", "emotes.json")
RUNTIME = os.path.join(HERE, "..", "runtime")
SDCARD = os.path.join(RUNTIME, "sdcard")  # the game's /sdcard (loader/src/vfs.c)
OFTEN = 0.5  # seconds between two looks at what has changed
FIRST, MANY = 1_930_000_000, 50_000_000  # the numbers that stand for them where the game has one for an emote. None of its own is there
WAITS, TRIES = 12.0, 8  # seconds until the client's half is sent again if it does not answer, and how often


@functools.lru_cache(1)
def client():
    """The half that runs inside the client, as tools/clientmods.py makes it."""
    with open(CLIENT, encoding="utf-8") as f:
        return json.load(f)


class Emotes:
    """Those of a session's player. The ones in his quick menu are saved in avatar["looks"][role]["own"]: {place: number}, apart from the game's own
    (wardrobe.py): a server without this goes on with those."""
    folder = os.path.join(RUNTIME, "emotes")

    def __init__(self, session, wardrobe):
        self.session, self.wardrobe, self.found, self.seen, self.wrong = session, wardrobe, [], None, []
        self.numbers = {}  # number -> which one of those that were found
        self.turn = 0  # only the last one that he has picked is played
        self.ticking = False
        self.sent, self.alive, self.tried, self.since = False, False, 0, 0.0  # the half in the client
        self.shared = None, 0.0  # the list that the client has, and when to look again
        self.shown = {}  # (role, place) -> number, as the client has it

    def look(self):
        """What is in the folder, if it has changed."""
        try:
            files = sorted((entry.name, entry.stat().st_size, entry.stat().st_mtime) for entry in os.scandir(self.folder)
                           if entry.is_file() and os.path.splitext(entry.name)[1].lower() in READERS)
        except OSError:
            files = []
        if files == self.seen:
            return
        self.seen, self.found, self.wrong, self.numbers = files, [(one, "") for one in ours()], [], {}
        for name, size, _ in files:
            try:
                if size > BIG:
                    raise ValueError("it is too big")
                self.found += [(one, name) for one in READERS[os.path.splitext(name)[1].lower()](os.path.join(self.folder, name))]
            except Exception as e:  # noqa: BLE001  anything can be in such a file
                self.wrong.append((name, str(e) if isinstance(e, ValueError) and str(e) else "it could not be read"))
                self.session.log(f"emotes: {name}: {type(e).__name__}: {e}")
        for k, (one, where) in enumerate(self.found):  # the same one has the same number tomorrow, whatever else is there
            number = FIRST + int.from_bytes(hashlib.sha256(f"{where}/{one.name}".encode()).digest()[:6]) % MANY
            while number in self.numbers:
                number += 1
            self.numbers[number] = k

    # ---- the half in the client ----
    def arrive(self):
        """The first time, the clock of the emotes begins. Without the folder this is all switched off, and the game is as it was live."""
        if not self.ticking and os.path.isdir(self.folder) and hotfix.opnames():  # nothing can be sent without runtime/opmap.json (hotfix.py)
            self.ticking = True
            asyncio.get_running_loop().call_later(OFTEN, self.again)

    def again(self):
        if self.session.over:
            return
        asyncio.get_running_loop().call_later(OFTEN, self.again)
        self.tick()

    def tick(self):
        session, now = self.session, time.monotonic()
        if not session.settled or not session.avatar_id:
            return
        if self.sent and not self.alive and now > self.since + WAITS and self.tried < TRIES:
            self.sent = False
        if not self.sent:
            self.sent, self.since, self.tried = True, now, self.tried + 1
            self.send(client()["mod"])
        if self.alive:
            self.share(now)

    def send(self, tree):
        hotfix.send(self.session, [clientcode.body(tree, hotfix.opnames())])

    def say(self, *do):
        """A message to the half in the client: LKE('{"do": [...]}')."""
        call = json.loads(json.dumps(client()["call"]))
        call["module"]["consts"] = [json.dumps({"do": do}) if const == "@" else const for const in call["module"]["consts"]]
        self.send(call)

    def answered(self, text):
        """What it says."""
        said = json.loads(text)
        if said.get("alive"):
            self.session.log("emotes: they run inside the game")
            self.alive, self.shared, self.shown = True, (None, 0.0), {}
        if "pick" in said:
            self.pick(said["pick"], said.get("where"))
        if said.get("emote"):
            self.session.log(f"emotes: {said['emote']} {said.get('detail', '')}")
        if said.get("error"):
            self.session.log(f"emotes: inside the game: {said['error']}")

    def share(self, now):
        """The client gets the list when it is another one, and then what he has in his quick menu."""
        if now < self.shared[1]:
            return
        self.look()
        numbers, hint = {k: number for number, k in self.numbers.items()}, "Put your own .bvh files into runtime/emotes"
        found = [[numbers[k], one.name, os.path.splitext(where)[0] or hint] for k, (one, where) in enumerate(self.found)]
        found += [[None, name, why] for name, why in self.wrong]
        if found != self.shared[0]:
            self.say("dances", found)
        self.shared = found, now + 5
        self.wear()

    # ---- his quick menu ----
    def chosen(self, role):
        return self.wardrobe.saved(role).setdefault("own", {})

    def wear(self):
        """The client hears what has changed in the places of his characters. One whose file is gone gives its place back to the game's own."""
        looks, wardrobe = self.session.avatar.get("looks", {}), self.wardrobe
        wanted = {(role, int(place)): number for role in wardrobe.emotes for place, number in looks.get(role, {}).get("own", {}).items() if number in self.numbers}
        for role, place in {*wanted, *self.shown}:
            if wanted.get((role, place)) != self.shown.get((role, place)):
                wardrobe.tell(role, "roleEmoteSlots", place, value=wanted.get((role, place)) or wardrobe.emotes[role]["Emote"].get(place))
        self.shown = wanted

    def equip(self, role, place, number):
        """He puts something into a place (wardrobe.emote). Whether it was one of ours; one of the game's own takes the place of ours."""
        if number not in self.numbers:
            if self.chosen(role).pop(str(place), None) is not None:
                self.shown.pop((role, place), None)
            return False
        self.chosen(role)[str(place)] = number
        self.wear()
        return True

    def spread(self, role):
        """Everybody gets his places (wardrobe.spread)."""
        mine = dict(self.chosen(role))
        for other in self.wardrobe.emotes:
            if other != role:
                self.wardrobe.saved(other)["own"] = dict(mine)
        self.wear()

    # ---- one of them ----
    def pick(self, number, where):
        """He has chosen one: on the game's page the character there shows it (page), else he does it himself."""
        if number not in self.numbers:
            return
        later, self.turn = self.found[self.numbers[number]][0], self.turn + 1
        place = ["page"] if where == "page" else []
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # a test
            return self.play(self.turn, place, *self.read(later))
        turn = self.turn
        loop.run_in_executor(None, lambda: loop.call_soon_threadsafe(self.play, turn, place, *self.read(later)))
        return None

    def read(self, later):
        """(what the client gets, None), or (None, what is wrong)."""
        try:
            return later.make().pack(), None
        except Exception as e:  # noqa: BLE001  anything can be in such a file
            self.session.log(f"emotes: {later.name}: {type(e).__name__}: {e}")
            return None, f"{later.name}: " + (str(e) if type(e) is ValueError and str(e) else "it could not be read")

    def play(self, turn, place, data, wrong):
        if turn != self.turn:
            return
        if wrong:
            self.say("tip", wrong)
            return
        os.makedirs(SDCARD, exist_ok=True)
        with open(os.path.join(SDCARD, "lightkeeper_emote.bin"), "wb") as f:
            f.write(data)
        self.say("emote", "/sdcard/lightkeeper_emote.bin", *place)
