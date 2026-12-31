"""What perks do to a weapon in the hands of the player (docs/upgrades.md): how fast it is reloaded, aimed, drawn and fired, how steady and how
precise it is. All of this is the client's part. It takes what the server puts into Attribute_attrSyncValueDict, as with the boost of a Sparrow:
{"attribute@how@who@slot": value}. The attributes are the `var` of its AttributeData, and the client itself adds up what several sources say.

What a perk does and when is from its text (PerkItemData.perkBaseDesc), the numbers are its own (descParam)."""
import time

import combat

ATTR = "Attribute_attrSyncValueDict"
BASE, MOST_PACE = "incBaseSpeed@", 0.4  # AttributeData 1205: its maxValue
PACES = "incSprintSpeed", "incFlexibleSpeed", "incSquatSpeed"  # running; walking, aiming and to the sides; crouching (PlayerBehavior._GetSpeedByLevel)
RELOAD_TIME, AIM_TIME, DRAW, STOW = "reloadTime", "aimTime", "switchInTime", "switchOutTime"  # seconds: a share more or less
RELOAD, HANDLING, STEADY, PRECISE, RANGE, WARHEAD = (  # points, up to 100 or 200
    "addonReloadTime", "addonOperationalCoe", "stabilityCoe", "advPrecision", "addonHitRange", "advWarheadSpeed")
RATE = "incFireSpeed"  # a share: 0.3 is 30 % more shots
TIMES = (RELOAD_TIME, AIM_TIME, DRAW, STOW)

ALWAYS, STACKS, LOW, FIGHTING, OWN, ALONE = "always", "stacks", "low", "fighting", "own", "alone"
# perk -> when, and what: (attribute, which number, 1 or -1)
# STACKS: as often as perks.GROWS has it. LOW: with less health than the number. FIGHTING: after that many seconds of a fight. ALONE: with nobody near
TURNS = {
    "102": (ALWAYS, [(AIM_TIME, "num_0", -1)]),  # Snapshot Sights
    "104": (ALWAYS, [(DRAW, "num_0", -1), (STOW, "num_0", -1)]),  # Quickdraw
    "204": (ALWAYS, [(WARHEAD, "num_0", 1), (RELOAD, "num_1", 1)]),
    "396": (ALWAYS, [(RELOAD, "num_2", -1)]),  # Polymer Chamber
    "347": (ALWAYS, [(RELOAD, "num_2", -1)]),
    "136": (LOW, [(RELOAD_TIME, "num_1", -1)]),
    "132": (LOW, [(HANDLING, "num_1", 1)]),  # Pulse Monitor
    "203": (FIGHTING, [(HANDLING, "num_2", 1), (RELOAD, "num_3", 1)]),  # Frenzy
    "346": (ALONE, [(RELOAD, "num_0", 1), (RANGE, "num_1", 1), (PRECISE, "num_2", 1)]),
    "186": (STACKS, [(RANGE, "num_0", 1)]),
    "194": (STACKS, [(RANGE, "num_0", 1), (HANDLING, "num_1", 1)]),
    "164": (STACKS, [(RELOAD, "num_0", 1)]),
    "177": (STACKS, [(RELOAD, "num_0", 1), (STEADY, "num_1", 1)]),
    "208": (STACKS, [(PRECISE, "num_0", 1), (STEADY, "num_1", 1)]),
    "288": (STACKS, [(STEADY, "num_1", 1)]),  # Blessed Assurance
    "377": (STACKS, [(RATE, "num_1", 1), (RELOAD_TIME, "num_1", -1)]),
    "e213": (STACKS, [(RATE, "num_0", 1)]),
    "149": (OWN, [(RATE, "num_0", 1)]),  # while Rampage is there
    "207": (OWN, [(PRECISE, "num_0", 1), (AIM_TIME, "num_1", -1)]),
    "185": (OWN, [(AIM_TIME, "num_1", 1)]),  # Dharana: until the first shot
    "613": (OWN, [(PRECISE, "num_0", 1)]),
    "373": (OWN, [(RATE, "num_3", 1), (RELOAD_TIME, "num_3", -1)]),
    "619": (OWN, [(RATE, "num_0", 1), (RANGE, "num_1", 1), (RELOAD, "num_3", 1)]),
}
HALVES = {RANGE: True, RELOAD: False}  # 619: with the first half of the magazine, or with the second
RAMPAGE = "101"


class Handling:
    """Of the weapons that a session's player has with him."""
    def __init__(self, session):
        self.session = session
        self.sent = {}

    def reset(self):
        """The client makes the player anew, without them."""
        self.sent = {}
        self.session.fittings.reset()

    def often(self, uid, perk, p, what, now):
        """How often a perk counts right now."""
        perks, when = self.session.perks, TURNS[perk][0]
        if when == ALWAYS:
            return 1
        if when == LOW:
            return int(perks.life() < p.get("num_0", 0.0))
        if when == FIGHTING:
            return int(perks.fighting(now) >= p.get("num_0", 0.0))
        if when == ALONE:
            return int(not self.session.nine.gifts.near(self.session.position, combat.NEAR))
        if when == STACKS:
            stacks, until = perks.grown.get((uid, perk), (0, 0.0))
            return stacks if until > now else 0
        size, left, load = perks.size(uid), perks.left(uid), perks.loads[uid]
        if perk == "149":
            stacks, until = perks.grown.get((uid, RAMPAGE), (0, 0.0))
            return min(stacks, int(p.get("num_1", 1))) if until > now else 0
        if perk == "207":
            return int(perks.until.get((uid, perk), 0.0) > now)
        if perk == "185":
            return int(uid in perks.loaded and not load["shots"])
        if perk == "613":
            return int(perks.standing(now))
        if perk == "373":
            return int(perks.life() <= 0.6)
        return int(HALVES.get(what, left >= size / 2) == (left >= size / 2))  # 619

    def wanted(self, now):
        found, perks = {**self.session.fittings.hands(), **self.session.feats.hands(now), **self.session.traits.hands(),
                        **self.session.research.hands(), **self.session.exotics.hands()}, self.session.perks
        for slot, ammo in list(self.session.ammo.items()):
            for perk, p in perks.of(ammo[0]).items():
                for what, number, way in TURNS.get(perk, (None, ()))[1]:
                    value = p.get(number, 0.0) * way * self.often(ammo[0], perk, p, what, now)
                    if value:
                        found[f"{what}@{'multi' if what in TIMES else 'add'}@Perk{perk}@{slot}"] = round(value, 4)
        if self.session.dungeon == 360001:
            found["incBaseSpeed@add@Snowball@entity"] = self.session.crew.lead.acts.gift_bonus("speedRatio")
        if self.session.dungeon in (200601, 200605) and self.session.crew.lead.acts.darkness:
            # Weight of Darkness. Our penalty between lanterns, separate from bonuses and their cap.
            for pace in ("incSprintSpeed", "incFlexibleSpeed"):
                found[f"{pace}@add@Darkness@entity"] = -0.2
        return self.paced(found)

    @staticmethod
    def paced(found):
        """incBaseSpeed (how much faster he goes, whatever the reason) into what the client looks at. Nothing there reads that one: the real server worked
        it into others. Measured in the game: 7 m/s running and 3.8 walking, with it the same, with these so much more."""
        faster = sum(value for key, value in found.items() if key.startswith(BASE))
        found = {key: value for key, value in found.items() if not key.startswith(BASE)}
        if faster:
            found.update({f"{one}@add@Pace@entity": round(min(faster, MOST_PACE), 4) for one in PACES})
        return found

    def tick(self, now=None):
        self.session.fittings.tick()
        wanted = self.wanted(time.monotonic() if now is None else now)
        if wanted == self.sent:
            return
        me = self.session.avatar_id
        for key in self.sent.keys() - wanted.keys():
            self.session.set_attr(me, [ATTR, key], None)
        for key, value in wanted.items():
            if self.sent.get(key) != value:
                self.session.set_attr(me, [ATTR, key], value)
        self.sent = wanted
