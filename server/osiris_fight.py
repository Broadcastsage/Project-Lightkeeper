"""How Osiris (h113, osiris.py) fights: Burn and Seal with their second choice, his Solar energy, Weapon Mastery and traits (docs/osiris.md).

An ability is two presses. Burn (1841) or Seal (1848) is a gesture; for some seconds after it the two buttons offer how it goes on:

    Burn, then   first button: a phoenix that comes back to its enemies (1842)    second: a weak point on one of them (1845)
    Seal, then   first button: health for some seconds (1849)                     second: a field that strikes who comes near (1851)

The client has the skills, their effects and what they show. When a choice is offered, what it costs and what a hit does were the live server's
business and are not known. The rules here are from the Lightkeeper CN Character Lab by criersjs7030-ux (integrations/osiris/v12, 90dc08f; AGPL-3.0,
see NOTICE.md), https://github.com/criersjs7030-ux/Lightkeeper-CN-Character-Lab, rewritten for this server: they are GUESSES, all numbers below too,
but for those of 113_a1 in SkillLiteParamData and those of the artifacts. The phoenix that grows, Overload, Phoenix Pursuit, the second Super and the
echo are after its V40 (integrations/osiris/v40, 9d5cbac), with numbers of our own where it says so."""
import math
import time

import abilities
import relics

ROLE = "h113"
BURN, SEAL = 1841, 1848
FIRE, WEAKEN, MEND, FIELD = 1842, 1845, 1849, 1851
NEXT = {0: (BURN, SEAL), BURN: (FIRE, WEAKEN), SEAL: (MEND, FIELD)}  # after which gesture -> what is on the two buttons
BUTTONS = 10, 9  # UConst.UIEnum
CHOICES = FIRE, WEAKEN, MEND, FIELD
SKILLS = BURN, SEAL, *CHOICES
SLOTS = 50, 51, 52, 53, 54, 55  # their FireTypes
PASSIVE, MASTERY = 813, 824  # his Solar energy, and Weapon Mastery
PASSIVE_SLOT, MASTERY_SLOT = 90, 95
SUPER, SWORD, DASH, DIVE, RISE = 171, 2203, 2204, 2207, 2208  # his Super and its moves: the sword, a dash, down to the ground, and back up from there
# The second Super, Eye of Horus: he rises with his gun in his hand. The client has no skill for it, but 171 itself already brings him up (its
# event 5229). So the button stays the same, and when Burn: Reflection was his last attack he does not get the form that has the sword. (Another skill on that button is not drawn: only one of FireType 3 is.)
SUPER_SLOT, DASH_SLOT = 3, 56
DIVE_BUTTON, SUPER_SLOTS = 9, (57, 58)  # where the dive is; the FireTypes of those two
STANDS = 0.4  # seconds on the ground until that button brings him up again
WORDS, WISDOM, ECHO = 1, 2, 3  # his traits (902, 904 and 912): which one
WINGS, PATHS, FORESEEN, WARD, DAWN, REBIRTH = range(1, 7)  # his talents (osiris.TALENTS)
# Effects (spells) of the client
PHOENIX, FLARE, STRIKE, AROUND = 982, 1018, 512, 1035
# States (SkillLite/BuffInfo): what the client shows for them
MENDING, WISE, WORDED, WEAK, RECKONING, FIELDED = 2703, 2706, 2707, 2711, 2748, 2824
HOVERS = 3125  # "113 Super", without a picture: when it goes, the client ends his hovering
CMD_START, CMD_EFFECT, CMD_AIM, CMD_SKILL, CMD_STOP, CMD_OVER = 1, 2, 4, 5, 10, 11  # SkillLiteEventCMD
KEY_OWNER, KEY_PARENT, KEY_SPELL, KEY_LIST, KEY_AIM, KEY_PART, KEY_POS, KEY_CASTER, KEY_PHASE = 2, 3, 11, 16, 21, 26, 27, 50, 57
KEY_ID, KEY_SKILL, KEY_FROM, KEY_WAY, KEY_FIRST = 1, 10, 106, 107, 202
DONE = 3  # KEY_PHASE: the gesture has come to where it counts
WEAK_PART = "Buff2711"  # what a shot at the weak point says it has hit

FULL, COST = 200.0, 40.0  # Solar energy: how much there is, and what a choice costs
BACK, SHOT, PRECISE = 5.0, 4.0, 4.0  # what comes back in a second (one second after he has used some), with a shot that hits, and more if it is precise
OFFERED, GESTURE = 10.0, 0.8  # seconds that the choice is there; how long a gesture takes at most, if the client does not say that it is over
FLIGHT, AGAIN, LONGEST = 5.0, 0.2, 10.0  # the phoenix: until its first hit, between two of the same enemy, and at most from the first on
WEAKNESS, POINTS, POINT_AGAIN = 6.0, 6, 0.2  # the weak point: seconds, how many hits it takes, and between two of them
MENDS, MENDS_MOST, MORE, MORE_AGAIN = 7.0, 15.0, 2.0, 0.3  # health: seconds, at most, more with a precise hit, and between two of those
GUARDS, STRIKES, NEAR, AIMS, STRIKE_AGAIN = 7.0, 3, 5.0, 0.29, 0.4  # the field: seconds, how often it strikes, metres, how long before a strike
SLOWED, SLOW = 3.0, 0.65  # whom it strikes: seconds, and how fast he still is
FIELD_GUARD, WORDS_GUARD, WORDS_LAST = 0.75, 0.9, 2.0  # how much of a hit gets through in the field, and after a gesture with the first trait
WISE_MOST, WISE_LAST, WISE_MORE = 10, 10.0, 0.02  # the second trait: every gesture makes precise shots stronger
ECHOES = 20.0  # the third trait, which is OURS like all that follows: Solar energy for an enemy who falls with the weak point
STRONGER_WINGS, WEAKER, WEAKER_LONGER = 1.25, 1.3, 2.0  # his talents: the phoenix; hits on the weak point, and how many seconds more it lasts
PATH_BACK, PATH_LASTS = 15.0, 10.0  # Solar energy for going from Burn to Seal or back, within so many seconds
DAWN_MORE, DAWN_MOST = 0.05, 0.4  # how much longer each enemy makes the Super, and at most
REBORN, REBORN_AGAIN, REBORN_SAFE = 0.3, 120.0, 1.5  # with how much of his health he rises again, how often, and how long nothing hurts him then
ASCENDED = 6.0  # seconds that Ascend holds after a choice
RECKONS, RECKONS_MOST = 3, 10  # Weapon Mastery: a choice gives so many more hits to his next shots
MASTERED = 0.0, 100.0, 125.0, 150.0, 175.0, 200.0  # Phoenix Pursuit: what one of them costs an enemy at the first level, with so many steps of it
GROWS, GROWN = 0.1, 10  # each second from its first hit makes the phoenix stronger, so often at most. V40: 0.15 and 16
LONGER, LONGER_LINEAR = 0.5, 1.5  # seconds more for the phoenix with a precise shot, and with one of a linear fusion rifle
OVERLOAD, OVERLOADS = 3, 0.5  # every third hit on the weak point: this share of what the last three shots did. V40: 0.8
SINGS = 3  # so many hits of the phoenix are in each blow of the sword while it flies. V40: 5 and 10
EYE_OFFERED, EYE = 8.0, 10.0  # seconds: until when Burn: Reflection makes the Super the second one, and how long that one lasts
EYE_GUARD, EYE_RECKONS = 0.7, 1  # how much of a hit gets through to him then; stacks of Reckoning in a second (V40: all of it, and 2)
RING, RING_HIGH, RING_LASTS, RING_SLOW, RING_MORE = 4.0, 2.0, 5, 0.7, 1.1  # Fire Ring: metres, seconds, how fast one is in it, and how much harder shots are
# The client goes into the form with the sword by itself when he uses 171. So it is told to leave it, so many seconds later; when it is not in it,
# it does nothing (SuperAbility.ExitTransform)
FORM, NO_SWORD = 100, (0.0, 0.3)
# That also ends his hovering, so the client then hears that he uses the move that brings him up again (RISE): its phases, and when they are
LIFTS = (0.4, (1, 2)), (0.95, (DONE, 5))
FLARE_FAR, FLARE_FAST = 70.0, 80.0  # how far Burn: Reflection flies, and how fast (its spell, 1018)
# His echo repeats the attacks of the last seconds of a Super, with this share of what they did. V40 has it at a second press on the button of the
# Super, but in the sword that button ends the Super, in the client itself. So here it comes with the end: whoever wants it sooner presses there
ECHO_LASTS, ECHOED = 4.0, 0.5
# Pictures of the client in the world
RING_LOOKS, BURST_LOOKS, ECHO_LOOKS = "e113a1_circle_preview", "e113a1_boom2", "e113p_mirage"
# What they do at the first level. They grow like the numbers of the other characters
NUMBERS = {FIRE: 65.0, WEAKEN: 400.0, "point": 150.0, MEND: 35.0, "second": 20.0, "precise": 25.0, FIELD: 55.0, "ward": 25.0}
CURVE = "@104_a1_02"
# Skills of artifacts for what one calls, as the phoenix is: always, after an ability, and against whom he has just hit himself
CALLED, CALLED_CAST, CALLED_TOO, TOO_LASTS = 1690, 1691, 1692, 3.0


class Fight:
    """That of a session's player, while he is Osiris."""
    def __init__(self, session):
        self.session = session
        self.buffs = {}  # (who, state) -> its number
        self.field = None
        self.mode = 0
        self.pictures = 0
        self.reborn_at = -math.inf  # when he last rose again. Another place or character does not change that
        self.clear()

    def clear(self):
        self.energy, self.back = FULL, 0.0
        self.mode, self.offered = 0, 0.0  # which gesture he has made, and until when he can choose
        self.running = False  # whether the client has his passive skills on
        self.casts = {}  # number of a skill in use -> [skill, since when, whether it has come to where it counts]
        self.effects = {}  # number of an effect -> (spell, the skill in use that it comes from)
        self.birds = {}  # skill in use -> the phoenix
        self.points = {}  # enemy -> [until when he has the weak point, how many hits it still takes, not before]
        self.slow = {}  # enemy -> until when
        self.reckoning = self.wisdom = 0
        self.wise = self.worded = self.fielded = 0.0  # until when
        self.mending = self.mends_most = self.mends = self.more = 0.0
        self.strikes, self.aim, self.strikes_at = 0, None, 0.0
        self.called, self.too, self.shots = 0.0, {}, {}
        self.bullet = None
        self.low, self.flew = None, 0.0  # in his Super: whether he stands on the ground, and when he last did not
        self.eye, self.eye_until, self.risen, self.reckons = 0.0, 0.0, None, 0.0  # until when it is offered and lasts; from which height; the next stack
        self.unarm = []  # when the client hears that he has no sword, or the phases of the move that lifts him
        self.lift = None  # the number of that
        self.rung = None  # Fire Ring: None before it, then the number of the cast, then True
        self.flares = {}  # what Burn: Reflection has sent out in it -> (where it lands, when)
        self.ring = None  # [the middle, the next hurt, how many are left]
        self.breaks = {}  # enemy -> what the last shots at his weak point did
        self.log, self.echo = [], []  # what he did in this Super: (when, enemy, how much). What the echo is still to repeat
        self.ticked = None
        self.path = None, 0.0  # the gesture of his last choice, and until when the other one gives energy back

    def reset(self):
        """He is somebody else, or comes to another place."""
        self.end_field()
        for who, buff in list(self.buffs):
            self.unbuff(who, buff)
        self.mode = 0
        self.eye = self.eye_until = 0.0
        self.give_dash(self.session.abilities.known, False)
        self.arrange()
        self.clear()
        self.meter()

    # ---- what the client is told ----
    @property
    def there(self):
        return getattr(self.session, "avatar_id", None) in self.session.guids

    @property
    def on(self):
        s = self.session
        return s.characters.role == ROLE and s.settled and not s.beginner and not s.combat.dead

    def set(self, *path, value):
        if self.there:
            self.session.abilities.set(*path, value=value)

    def number(self):
        return 11300000 + 2 * next(self.session.combat.numbers)

    def loadout(self, made):
        """The skills that he gets with a weapon (prologue.skills), as they are now."""
        known, slots = made.get("SkillLite_skillData", {}), made.get("Slot_slotData", {})
        before = self.session.abilities.known.get("SkillLite_skillData", {})
        for skill, button in self.shown().items():
            if skill in known:
                known[skill]["button"] = button
        if self.eye_until:
            self.give_dash(made, True)
        if WEAKEN in known:
            known[WEAKEN]["enable"] = not (self.eye_until and self.rung)
        for skill, slot, energy in ((PASSIVE, PASSIVE_SLOT, self.energy), (MASTERY, MASTERY_SLOT, self.reckoning * 10.0)):
            if skill in known:
                known[skill]["cid"] = before.get(skill, {}).get("cid", 0) if self.running else 0
                slots[slot]["curEnergy"] = energy
        for slot in SLOTS:
            if slot in slots:
                slots[slot]["curEnergy"] = self.worth(slot)
        for slot in (*SLOTS, PASSIVE_SLOT, MASTERY_SLOT):
            if slot in slots:
                slots[slot]["rateData"]["base"]["rate"] = 0.0  # what comes back is said from here
        return made

    def shown(self):
        """What is on which button. In the first Super the client's own moves are on the two of the abilities (Abilities.enter)."""
        if self.eye_until:
            buttons = {DASH: BUTTONS[0], WEAKEN: BUTTONS[1]}
        else:
            buttons = dict(zip(NEXT[self.mode], BUTTONS)) if not self.in_super else {}
        return {skill: buttons.get(skill, 0) for skill in (*SKILLS, DASH)}

    def arrange(self):
        """Tells the client what is on the buttons now, if that is something else than before."""
        known, changed = self.session.abilities.known.get("SkillLite_skillData", {}), False
        form = self.session.abilities.form
        for skill, button in sorted(self.shown().items(), key=lambda one: one[1]):  # first off the button, then the others on it
            if skill in known and known[skill]["button"] != button and not (form and skill in form["ReplaceSkills"]):
                known[skill]["button"], changed = button, True
                self.set("SkillLite_skillData", skill, "button", value=button)
        if changed:
            for slot in SLOTS:
                self.show(slot, self.worth(slot))
            self.tell(*SLOTS, DASH_SLOT)

    def offer(self, mode):
        """What is on the two buttons from here on."""
        if self.mode != mode:
            self.mode, self.offered = mode, time.monotonic() + OFFERED
            self.arrange()

    def worth(self, slot):
        """The energy that a button shows. In a Super what is on it costs nothing."""
        return COST if self.in_super else min(COST, self.energy)

    # ---- his second Super, and the echo in both ----
    @property
    def in_super(self):
        return bool(self.eye_until or self.session.abilities.form)

    def full(self):
        """Whether the Super is ready. The client counts its energy by itself: from what we have told it."""
        slot = self.session.abilities.known.get("Slot_slotData", {}).get(SUPER_SLOT)
        if not slot:
            return False
        energy, since = self.session.abilities.charged.get(SUPER_SLOT, (slot["maxEnergy"], 0.0))
        return energy + slot["rateData"]["base"]["rate"] * (time.monotonic() - since) >= slot["maxEnergy"]

    def rise_with_gun(self, now):
        """Eye of Horus begins."""
        self.session.log("osiris: Eye of Horus")
        self.mode, self.eye, self.eye_until, self.rung = 0, 0.0, now + EYE, None
        self.risen = self.session.position[1] if self.session.position else None
        self.lift = None
        self.reckons, self.unarm = now + 1.0, [(now + seconds, None) for seconds in NO_SWORD] + [(now + seconds, phases) for seconds, phases in LIFTS]
        self.begin()
        self.buff(self.session.avatar_id, HOVERS, EYE)  # its end lets go of him, in the client
        self.arrange()
        self.give_dash(self.session.abilities.known, True)  # after what was on that button is off it: a button shows the last one it was given
        self.tell(DASH_SLOT)

    def give_dash(self, known, on):
        """The dash is his only in the second Super (the first has its own): the client puts it on the button of its table (10) if it hears 0."""
        import prologue
        mine = prologue.skills((DASH,), buttons={DASH: BUTTONS[0]})
        for name, key in ("SkillLite_skillData", DASH), ("Slot_slotData", DASH_SLOT):
            if on:
                known[name][key] = mine[name][key]
            elif known.get(name, {}).pop(key, None) is None:
                continue
            if known is self.session.abilities.known:
                self.set(name, key, value=mine[name][key] if on else None)

    def begin(self):
        """One of the two Supers begins: what the echo can repeat is new."""
        self.log = []

    def come_down(self):
        self.eye_until = 0.0
        self.unbuff(self.session.avatar_id, HOVERS)
        self.give_dash(self.session.abilities.known, False)
        known = self.session.abilities.known.get("SkillLite_skillData", {})
        if WEAKEN in known and not known[WEAKEN]["enable"]:
            known[WEAKEN]["enable"] = True
            self.set("SkillLite_skillData", WEAKEN, "enable", value=True)
        self.arrange()
        self.repeat()

    def press(self, skill, number):
        """He uses something that is only there in a Super, or begins the second one. Whether it was such a thing."""
        now, skills = time.monotonic(), self.session.abilities
        if not self.on:
            return False
        if skill == SUPER and self.eye and not self.in_super:
            skills.skills[number] = skill
            skills.spend(SUPER)
            self.rise_with_gun(now)
            return True
        if self.eye_until and skill in (*SKILLS, DASH):
            skills.skills[number] = skill
            if skill == WEAKEN and self.rung is None:
                self.rung = number
            return True
        return False

    def did(self, eid, amount):
        """An attack in a Super has hit: the echo can repeat it."""
        now = time.monotonic()
        if amount > 0 and self.talent(REBIRTH) and (self.eye_until or self.session.abilities.form and not self.session.abilities.leaving):
            self.log = [one for one in self.log if one[0] >= now - ECHO_LASTS] + [(now, eid, amount)]

    def repeat(self):
        """The Super is over. The echo: each of his last attacks once more, as long after it as the echo lasts."""
        now = time.monotonic()
        self.echo = [(when + ECHO_LASTS, eid, amount * ECHOED) for when, eid, amount in self.log if when >= now - ECHO_LASTS]
        self.log = []
        if self.echo:
            self.session.log(f"osiris: echo of {len(self.echo)} attacks")
            self.picture(ECHO_LOOKS, self.session.position, ECHO_LASTS, 1.0)

    def echo_strikes(self, now):
        due, self.echo = [one for one in self.echo if one[0] <= now], [one for one in self.echo if one[0] > now]
        for _, eid, amount in due:
            if not self.alive(eid):  # another one who is near him
                eid = self.nearest(self.session.position, FLARE_FAR)
            if eid:
                self.picture(BURST_LOOKS, self.session.places[eid], 0.5, 0.7)
                self.session.damage(eid, {KEY_POS: self.breast(eid)}, amount, how=SUPER)

    def nearest(self, place, far):
        near = [(math.dist(there, place), eid) for eid, there in self.session.places.items()
                if math.dist(there, place) <= far and self.alive(eid)] if place else []
        return min(near)[1] if near else None

    def breast(self, eid):
        x, y, z = self.session.places[eid]
        return [x, y + 1.0, z]

    def picture(self, name, place, seconds, size, key=None):
        """An effect of the client in the world."""
        if self.there and place:
            self.pictures = (self.pictures + 1) % 32
            x, y, z = place
            self.session.entity_call("SFX.PlayEffectInWorldByServer", key or f"osiris_{self.pictures}", name, [float(x), y + 0.85, float(z)], [0.0, 0.0, 0.0],
                                     float(seconds), [float(size)] * 3, eid=self.session.avatar_id)

    # Fire Ring
    def land(self, number, place, now):
        """What he has sent out in Eye of Horus comes down here."""
        self.flares.pop(number, None)
        self.ring = [list(place), now, RING_LASTS]
        self.picture(RING_LOOKS, (place[0], place[1] - 0.8, place[2]), RING_LASTS, 1.0, "osiris_ring")

    def in_ring(self, eid):
        place = self.session.places.get(eid)
        if not self.ring or not place:
            return False
        (x, y, z), *_ = self.ring
        return abs(place[1] - y) <= RING_HIGH and math.hypot(place[0] - x, place[2] - z) <= RING

    def ring_burns(self, now):
        if not self.ring or now < self.ring[1]:
            return
        if not self.ring[2]:
            self.ring = None
            return
        self.ring[1:] = self.ring[1] + 1.0, self.ring[2] - 1
        for eid in [eid for eid in self.session.places if self.in_ring(eid) and self.alive(eid)]:
            self.damage(eid, {}, 5 * self.much(FIRE), WEAKEN)  # as much as the phoenix in a second

    def hover(self, now):
        """In his Super he stays in the air (hotfix.osiris_hover) until he dives. The button of the dive then has the move that brings him
        up again. The client's table has that one on the jump button, which makes the dash instead: he could not fly any more.
        The server has to say when the Super is over, with the state that the client's table gives him for it. Without that he goes on
        hovering afterwards."""
        skills = self.session.abilities
        if self.eye_until:
            return
        if not skills.form or skills.form["skillID"] != SUPER:
            if self.low is not None:
                self.low = None
                self.unbuff(self.session.avatar_id, HOVERS)
            return
        if self.low is None:
            self.buff(self.session.avatar_id, HOVERS, -1)
        if self.low is None or not self.session.landed:
            self.flew = now
        low = now - self.flew > STANDS
        if low == self.low:
            return
        self.low = low
        off, on = (DIVE, RISE) if low else (RISE, DIVE)
        for skill, button in ((off, 0), (on, DIVE_BUTTON)):  # first off the button, then the other on it
            self.set("SkillLite_skillData", skill, "button", value=button)
        self.tell(*SUPER_SLOTS)

    def tell(self, *slots):
        if self.there:
            self.session.entity_call("Slot.UpdateSlot", list(slots), True, eid=self.session.avatar_id)

    def show(self, slot, energy):
        slots = self.session.abilities.known.get("Slot_slotData", {})
        if slot in slots and slots[slot]["curEnergy"] != energy:
            slots[slot]["curEnergy"] = energy
            self.set("Slot_slotData", slot, "curEnergy", value=float(energy))
            self.set("Slot_slotData", slot, "refreshTime", value=time.time())
            return [slot]
        return []

    def gain(self, energy):
        """More Solar energy, or less."""
        self.energy = max(0.0, min(FULL, self.energy + energy))
        self.meter()

    def meter(self):
        changed = self.show(PASSIVE_SLOT, self.energy)
        for slot in SLOTS:
            changed += self.show(slot, self.worth(slot))
        if changed:
            self.tell(*changed)

    def buff(self, who, buff, seconds, count=1, most=1):
        """A state that the client shows; with seconds None it only gets another number."""
        s, now = self.session, time.time()
        if who not in s.guids or not self.there:
            return
        known = self.buffs.get((who, buff))
        if known and seconds is None:
            s.set_attr(who, ["BuffLite_syncBuffData", known, "stackNum"], count)
            return
        self.unbuff(who, buff)
        seconds = -1.0 if seconds is None else float(seconds)
        cid = self.buffs[who, buff] = self.number()
        s.set_attr(who, ["BuffLite_syncBuffData", cid], {
            "cid": cid, "buffID": buff, "buffLevel": 1, "stackNum": count, "casterID": s.avatar_id.decode()})
        s.set_attr(who, ["BuffLite_detailBuffData", cid], {
            "cid": cid, "maxStackNum": most, "casterCamp": 2, "startTime": now, "endTime": now + seconds if seconds > 0 else -1.0,
            "duration": seconds, "effectInterval": 0.0, "cancelType": 0, "KeepMaxDuration": 0, "targetID": who.decode(),
            **({"customArgs": {"weakCnt": POINTS}} if buff == WEAK else {})})

    def unbuff(self, who, buff):
        cid = self.buffs.pop((who, buff), None)
        if cid is not None and who in self.session.guids:
            for name in ("BuffLite_syncBuffData", "BuffLite_detailBuffData"):  # in this order: the client looks at the second when the first goes
                self.session.set_attr(who, [name, cid], None)

    def event(self, command, data):
        """Something that happens to an effect, said by the server."""
        if self.there:
            me = self.session.avatar_id
            self.session.entity_call("SkillLite.HandleTotalSkillLiteEventFromRPC", [[me.decode(), command, data]], eid=me)

    # ---- what he can do ----
    def level(self, skill):
        place = relics.SECOND if skill in (SEAL, MEND, FIELD) else relics.FIRST
        return max(1, self.session.relics.levels.get(ROLE, {}).get(place, 1))

    def much(self, what, skill=None):
        """One of NUMBERS at the level that the ability has."""
        first = abilities.number(CURVE)
        return NUMBERS[what] * (abilities.number(CURVE, self.level(skill or what)) / first if first else 1.0)

    @property
    def mastered(self):
        return self.session.traits.mastery if self.session.traits.usable else 0

    def trait(self, which):
        return self.session.traits.usable and self.session.traits.trait(ROLE, which)

    def talent(self, which):
        return self.session.traits.usable and self.session.traits.talent(ROLE, which)

    def cast(self, skill, number):
        """He uses one of SKILLS. Whether it is one that counts: a gesture does not yet, and nothing does without energy."""
        self.session.abilities.skills[number] = skill  # so that what it hits is not taken for a shot
        if not self.on or number in self.casts or self.session.abilities.form or skill not in NEXT[self.mode] or self.energy < COST:
            self.meter()
            return False
        self.casts[number] = [skill, time.monotonic(), False]
        return skill in CHOICES

    def release(self, number):
        """It has come to where it counts."""
        cast, now = self.casts.get(number), time.monotonic()
        if not cast or cast[2]:
            return
        cast[2], skill = True, cast[0]
        if skill not in NEXT[self.mode] or self.session.abilities.form:
            return
        self.session.log(f"osiris: skill {skill}, {self.energy:g} energy")
        if skill in (BURN, SEAL):
            self.offer(skill)
            self.gesture(now)
            return
        gesture = self.mode
        self.offer(0)
        self.back = now + 1.0
        self.gain(-COST)
        if self.talent(PATHS) and self.path[0] not in (None, gesture) and now < self.path[1]:
            self.gain(PATH_BACK)
        self.path = gesture, now + PATH_LASTS
        if skill in (FIRE, WEAKEN):  # his last attack says which Super it is
            self.eye = now + EYE_OFFERED if skill == WEAKEN and self.full() else 0.0
            self.arrange()
        self.session.traits.start("ascend", ASCENDED)
        self.called = now + self.session.feats.number(CALLED_CAST, "duration") if CALLED_CAST in self.session.feats.levels else 0.0
        if self.mastered:
            self.reckon(self.reckoning + RECKONS)
        if skill == FIRE:
            self.birds[number] = {"cid": None, "until": now + FLIGHT, "end": None, "again": {}}
        elif skill == MEND:
            self.mend(now)
            self.session.combat.heal(self.much(MEND))
        elif skill == FIELD:
            self.end_field()
            self.fielded, self.strikes, self.strikes_at, self.aim = now + GUARDS, STRIKES, now + 0.25, None
            self.field, me = self.number(), self.session.avatar_id.decode()
            self.event(CMD_EFFECT, {KEY_ID: self.field, KEY_OWNER: me, KEY_PARENT: number, KEY_CASTER: me, KEY_SPELL: AROUND})
            self.buff(self.session.avatar_id, FIELDED, GUARDS, STRIKES, STRIKES)

    def mend(self, now):
        """Health for some seconds."""
        self.mending, self.mends_most, self.mends = now + MENDS, now + MENDS_MOST, now + 1.0
        self.buff(self.session.avatar_id, MENDING, MENDS)

    def gesture(self, now):
        """What his traits make of a gesture."""
        if self.trait(WORDS):
            self.worded = now + WORDS_LAST
            self.buff(self.session.avatar_id, WORDED, WORDS_LAST)
        if self.trait(WISDOM):
            self.wisdom = min(WISE_MOST, self.wisdom + 1)
            self.wise = now + WISE_LAST
            self.buff(self.session.avatar_id, WISE, WISE_LAST, self.wisdom, WISE_MOST)

    def reckon(self, hits):
        self.reckoning = min(RECKONS_MOST, hits)
        if self.reckoning:
            self.buff(self.session.avatar_id, RECKONING, None, self.reckoning, RECKONS_MOST)
        else:
            self.unbuff(self.session.avatar_id, RECKONING)
        if changed := self.show(MASTERY_SLOT, self.reckoning * 10.0):
            self.tell(*changed)

    def happened(self, command, data):
        """What the client says about his skills and their effects (prologue.py)."""
        number = data.get(KEY_ID)
        if command == CMD_EFFECT and self.rung not in (None, True) and data.get(KEY_PARENT) == self.rung:
            if data.get(KEY_SPELL) == FLARE:
                self.send_ring(number, data)
            else:
                self.rung = number  # the one that sends it out
            return
        if command == CMD_SKILL and data.get(KEY_PHASE) == DONE:
            self.release(number)
        elif command == CMD_EFFECT and KEY_SPELL in data:
            parent = data.get(KEY_PARENT)
            root = self.effects[parent][1] if parent in self.effects else parent
            if root not in self.casts:
                return
            self.effects[number] = data[KEY_SPELL], root
            if self.casts[root][0] in CHOICES:
                self.release(root)
            if data[KEY_SPELL] == PHOENIX and root in self.birds and self.birds[root]["cid"] is None:
                self.birds[root]["cid"] = number
        elif command == CMD_OVER and number in self.effects:
            root = self.effects[number][1]
            if self.birds.get(root, {}).get("cid") == number:
                del self.birds[root]

    def send_ring(self, number, data):
        """Burn: Reflection in Eye of Horus is on its way. It comes down where it meets somebody, or on the ground that he rose from."""
        now, start, way = time.monotonic(), data.get(KEY_FROM), data.get(KEY_WAY)
        place, far = None, FLARE_FAR
        if start and way and self.risen is not None and way[1] < -0.01 and (self.risen - start[1]) / way[1] <= FLARE_FAR:
            far = max(0.0, (self.risen - start[1]) / way[1])
            place = [a + b * far for a, b in zip(start, way)]
        self.rung = True
        self.flares[number] = place, now + far / FLARE_FAST + 0.1
        known = self.session.abilities.known.get("SkillLite_skillData", {})
        if WEAKEN in known:
            known[WEAKEN]["enable"] = False
            self.set("SkillLite_skillData", WEAKEN, "enable", value=False)

    # ---- what they do ----
    def alive(self, eid):
        s = self.session
        enemy = s.enemies.find(eid) if s.monsters.get(eid, 0) > 0 and eid in s.places else None
        return enemy if enemy and not enemy.immune and not s.guarded(eid) else None

    def damage(self, eid, hit, amount, skill, weak=False, spell=None):
        """Returns how much it was, with all his strength."""
        s = self.session
        x, y, z = s.places[eid]
        amount *= s.combat.skilled(s.abilities.place(skill)) * s.traits.skill(eid, skill, spell)
        s.damage(eid, {KEY_POS: [x, y + 1.0, z], **hit}, amount, weak, how=skill)
        return amount

    def hit(self, number, eid, hit):
        """One of the effects of SKILLS has hit an enemy."""
        if number in self.flares:
            if self.on and self.alive(eid):
                self.land(number, self.session.places[eid], time.monotonic())
            return
        spell, root = self.effects.get(number, (None, None))
        if spell is None or not self.on or not self.casts[root][2] or not self.alive(eid):
            return
        now = time.monotonic()
        if spell == PHOENIX:
            self.burn(self.birds.get(root), number, eid, hit, now)
        elif spell == FLARE and len(self.casts[root]) == 3:  # only the first that it reaches
            self.casts[root].append(eid)
            self.damage(eid, hit, self.much(WEAKEN), WEAKEN, spell=spell)
            if self.alive(eid):
                lasts = WEAKNESS + WEAKER_LONGER * self.talent(FORESEEN)
                self.points[eid] = [now + lasts, POINTS, now]
                self.breaks[eid] = []
                self.buff(eid, WEAK, lasts)
        elif spell == STRIKE and eid == self.aim:
            self.strike(now)

    def burn(self, bird, number, eid, hit, now):
        if not bird or bird["cid"] != number or now >= bird["until"] or now < bird["again"].get(eid, 0.0) - 1e-6:
            return
        if bird["end"] is None:
            bird["until"], bird["end"], bird["since"] = now + abilities.number("@113_a1_01"), now + LONGEST, now
        bird["again"][eid] = now + AGAIN
        self.damage(eid, hit, self.burns(bird, eid, now), FIRE, spell=PHOENIX)
        if self.session.monsters.get(eid, 0) <= 0:
            bird["until"] = min(bird["end"], bird["until"] + abilities.number("@113_a1_02"))

    def burns(self, bird, eid, now):
        """What a hit of the phoenix costs. It grows from second to second."""
        feats = self.session.feats
        more = 1 + feats.number(CALLED, "ratio") + (feats.number(CALLED_CAST, "ratio") if now < self.called else 0.0)
        more += feats.number(CALLED_TOO, "ratio") if now < self.too.get(eid, 0.0) else 0.0
        more *= 1 + GROWS * min(GROWN, int(now - bird["since"] + 1e-6))
        return self.much(FIRE) * more * (STRONGER_WINGS if self.talent(WINGS) else 1.0)

    @property
    def bird(self):
        """The phoenix that has found an enemy, or None."""
        return next((bird for bird in reversed(self.birds.values()) if bird["end"] is not None and time.monotonic() < bird["until"]), None)

    def slash(self, eid, hit, amount):
        """A blow of the sword has hit. While the phoenix flies it is in the blow, too."""
        self.did(eid, amount)
        if (bird := self.bird) and self.alive(eid):
            more = SINGS * self.burns(bird, eid, time.monotonic())
            self.did(eid, self.damage(eid, hit, more, FIRE, spell=PHOENIX))

    def strike(self, now):
        """The field strikes whom it has aimed at."""
        eid, self.aim = self.aim, None
        if not self.alive(eid):
            return
        self.strikes, self.strikes_at = self.strikes - 1, now + STRIKE_AGAIN
        self.slow[eid] = now + SLOWED
        self.damage(eid, {}, self.much(FIELD), FIELD, spell=STRIKE)
        if self.talent(WARD):
            self.session.combat.heal(self.much("ward", FIELD))
        self.buff(self.session.avatar_id, FIELDED, None, self.strikes, STRIKES)
        if not self.strikes:
            self.end_field()

    def end_field(self):
        if self.field is not None:
            self.event(CMD_STOP, {KEY_ID: self.field})
            self.unbuff(self.session.avatar_id, FIELDED)
            self.field = None
        self.strikes, self.aim, self.fielded = 0, None, 0.0

    # ---- his weapon ----
    def gun(self, weak, eid=None):
        """How much harder a shot is."""
        ring = RING_MORE if self.ring and self.on and self.in_ring(eid) else 1.0
        return ring * (1 + WISE_MORE * self.wisdom if weak and self.on and time.monotonic() < self.wise else 1.0)

    def fired(self):
        """In Eye of Horus the weapon reloads itself, from what he has in reserve."""
        import combat
        s = self.session
        if self.eye_until and self.on and s.slot in s.ammo:
            _, weapon, loaded, reserve = s.ammo[s.slot]
            more = max(0, min(reserve, combat.magazine(weapon)[0] - loaded))
            s.ammo[s.slot][2:] = loaded + more, reserve - more

    def shot(self, eid, hit, weak, amount=0.0, linear=False):
        """A shot has hit. One that hits an enemy with several bullets counts once. amount: what it did."""
        now = time.monotonic()
        if not self.on or self.session.abilities.form:
            return
        self.did(eid, amount)
        if (self.bullet, eid) in self.shots:
            return
        self.shots[self.bullet, eid] = now
        self.too[eid] = now + TOO_LASTS
        point = self.points.get(eid)
        point = point if point and (hit.get(KEY_PART) == WEAK_PART or self.eye_until) and point[2] <= now < point[0] else None
        if (weak or point) and (bird := self.bird):
            bird["until"] = min(bird["end"], bird["until"] + (LONGER_LINEAR if linear else LONGER))
        self.gain(SHOT + (PRECISE if weak or point else 0.0))
        if (weak or point) and self.more <= now < self.mending:
            self.more, self.mending = now + MORE_AGAIN, min(self.mends_most, self.mending + MORE)
            self.buff(self.session.avatar_id, MENDING, self.mending - now)
            self.session.combat.heal(self.much("precise", MEND))
        if point and self.alive(eid):
            point[1:] = point[1] - 1, now + POINT_AGAIN
            more = self.much("point", WEAKEN) * (WEAKER if self.talent(FORESEEN) else 1.0)
            more = self.damage(eid, hit, more, WEAKEN, weak=True)
            self.did(eid, more)
            if eid in self.breaks:
                self.breaks[eid].append(amount + more)
            if len(self.breaks.get(eid, ())) == OVERLOAD:
                more, self.breaks[eid] = OVERLOADS * sum(self.breaks[eid]), []
                if self.alive(eid):
                    self.picture(BURST_LOOKS, self.session.places[eid], 0.6, 1.0)
                    self.session.damage(eid, {KEY_POS: self.breast(eid)}, more, True, how=WEAKEN)  # what is in it has all his strength already
                    self.did(eid, more)
            if not point[1] and eid in self.points:
                if self.eye_until and self.alive(eid):  # there it takes hits until the end
                    point[1] = POINTS
                    self.buff(eid, WEAK, point[0] - now)
                else:
                    self.forget(eid)
        if self.reckoning and self.alive(eid):
            self.reckon(self.reckoning - 1)
            more = MASTERED[self.mastered] * self.much(FIRE) / NUMBERS[FIRE]
            self.picture(BURST_LOOKS, self.session.places[eid], 0.4, 0.5)
            self.did(eid, self.damage(eid, hit, more, MASTERY))

    def killed(self, eid, how):
        """An enemy has fallen. how: the id of the weapon, or the number of the skill."""
        if not self.on:
            return
        skills, traits = self.session.abilities, self.session.traits
        if self.trait(ECHO) and eid in self.points and time.monotonic() < self.points[eid][0]:
            self.gain(ECHOES)
        if self.talent(DAWN) and skills.form and isinstance(how, int) and skills.place(how) == "superAbility":
            skills.prolong(traits.give("superAbility", DAWN_MORE, DAWN_MOST))

    def rise(self):
        """A hit would be his last. With how much of his health he rises again and how long nothing hurts him then, or None."""
        now = time.monotonic()
        if not self.on or not self.talent(REBIRTH) or now < self.reborn_at + REBORN_AGAIN:
            return None
        self.reborn_at = now
        self.session.log("osiris: rises again")
        self.gain(FULL)
        self.mend(now)
        return REBORN, REBORN_SAFE

    def forget(self, eid):
        self.breaks.pop(eid, None)
        del self.points[eid]
        self.unbuff(eid, WEAK)

    @property
    def guard(self):
        """How much of a hit gets through to him."""
        now = time.monotonic()
        return EYE_GUARD if self.eye_until else FIELD_GUARD if now < self.fielded else WORDS_GUARD if now < self.worded else 1.0

    def pace(self, eid):
        """How fast an enemy still is."""
        return SLOW if self.slow.get(eid, 0.0) > time.monotonic() else RING_SLOW if self.in_ring(eid) else 1.0

    # ---- ten times a second ----
    def tick(self, now):
        if not self.on:
            if self.running and self.session.combat.dead:
                self.reset()
            return
        if not self.running and self.there and PASSIVE in self.session.abilities.known.get("SkillLite_skillData", {}):
            self.running = True
            for skill in (PASSIVE, MASTERY):
                if skill in self.session.abilities.known["SkillLite_skillData"]:
                    cid = self.session.abilities.known["SkillLite_skillData"][skill]["cid"] = self.number()
                    self.set("SkillLite_skillData", skill, "cid", value=cid)
            self.tell(PASSIVE_SLOT, MASTERY_SLOT)
        self.hover(now)
        self.supers(now)
        if now >= self.back:
            self.back = now + 1.0
            if self.energy < FULL:
                self.gain(BACK)
        for number, cast in list(self.casts.items()):
            if not cast[2] and cast[0] in (BURN, SEAL) and now - cast[1] > GESTURE:
                self.release(number)
            elif now - cast[1] > 45.0:
                del self.casts[number]
                self.effects = {effect: one for effect, one in self.effects.items() if one[1] != number}
        if self.mode and now >= self.offered:
            self.offer(0)
        for root, bird in list(self.birds.items()):
            if now >= bird["until"]:
                del self.birds[root]
                if bird["cid"] is not None:
                    self.event(CMD_STOP, {KEY_ID: bird["cid"]})  # by itself it would fly for much longer
        for eid, point in list(self.points.items()):
            if now >= point[0] or not self.alive(eid):
                self.forget(eid)
        if self.wisdom and now >= self.wise:
            self.wisdom = 0
            self.unbuff(self.session.avatar_id, WISE)
        if self.worded and now >= self.worded:
            self.worded = 0.0
            self.unbuff(self.session.avatar_id, WORDED)
        if self.mending:
            if now >= self.mends and self.mends <= self.mending + 0.05:
                self.mends += 1.0
                self.session.combat.heal(self.much("second", MEND))
            if now >= self.mending:
                self.mending = 0.0
                self.unbuff(self.session.avatar_id, MENDING)
        if self.strikes:
            self.guards(now)
        for known, seconds in ((self.shots, 5.0), (self.too, 0.0), (self.slow, 0.0)):
            for key in [key for key, when in known.items() if now > when + seconds]:
                del known[key]

    def supers(self, now):
        """The clocks of the second Super. While he is in it, that of the weak points stands still."""
        passed, self.ticked = now - self.ticked if self.ticked is not None else 0.0, now
        if self.eye and now >= self.eye:
            self.eye = 0.0
            self.arrange()
        if self.eye_until:
            for point in self.points.values():
                point[0] += passed
            while self.unarm and now >= self.unarm[0][0]:
                _, phases = self.unarm.pop(0)
                if not phases:
                    self.session.entity_call("SuperAbility.ExitTransformServer", FORM, eid=self.session.avatar_id)
                    continue
                if self.lift is None:
                    self.lift = self.number()
                    self.event(CMD_START, {KEY_ID: self.lift, KEY_SKILL: RISE, KEY_FIRST: True})
                for phase in phases:
                    self.event(CMD_SKILL, {KEY_ID: self.lift, KEY_PHASE: phase})
            if now >= self.reckons:
                self.reckons += 1.0
                if self.mastered:
                    self.reckon(self.reckoning + EYE_RECKONS)
            if now >= self.eye_until:
                self.come_down()
        for number, (place, when) in list(self.flares.items()):
            if now >= when:
                self.flares.pop(number)
                if place:
                    self.land(number, place, now)
        self.ring_burns(now)
        if self.echo:
            self.echo_strikes(now)

    def guards(self, now):
        """The field aims at the nearest enemy, and strikes him a moment later."""
        if now >= self.fielded:
            self.end_field()
        elif now >= self.strikes_at:
            if self.aim is not None:
                self.strike(now)
                return
            near = [(math.dist(place, self.session.position), eid) for eid, place in self.session.places.items()
                    if math.dist(place, self.session.position) <= NEAR and self.alive(eid)]
            if near:
                self.aim, self.strikes_at = min(near)[1], now + AIMS
                name = self.aim.decode()
                self.event(CMD_AIM, {KEY_ID: self.field, KEY_AIM: name, KEY_LIST: [{KEY_AIM: name}]})
