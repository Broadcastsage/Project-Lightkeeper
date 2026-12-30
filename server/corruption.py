"""Corruption, the energy of Estela (h108) for her Bewitched Illusions (docs/upgrades.md).

The client keeps it in a slot of its own (FireType 90), that of her passive skill 2184. Without that slot, or with too little in
it, it refuses the ability (Skill2212.CanUse), so she could never use it. How much there is, is the server's business. The
numbers are those of SkillLiteParamData, and what they mean is in the texts of the skills."""
import math
import time

import combat

ROLE, PASSIVE, SLOT = "h108", 2184, 90
ILLUSION, MISFORTUNE = 2212, 2029
FULL = 100.0  # maxEnergy of the passive skill
NEEDS = "108_a1_02", "108_a1_03", "108_a1_04"  # for an Illusion of each level
BACK = "108_a1_21", "108_a1_22", "108_a1_23"  # what comes back when one of that level is gone


def number(name):
    return combat.table("SkillLiteParamData").get(name, {}).get("PVEVal", 0)


class Corruption:
    def __init__(self, session):
        self.session = session
        self.clear()

    def clear(self):
        self.amount = FULL  # OURS: what she begins with, as every other energy
        self.running = 0  # the number of her passive skill, once the client has it on
        self.hits = []  # when each hit of the last second was
        self.illusions = []  # [until when it is there, its level], the oldest first
        self.reverie = self.fought = -math.inf  # until when that of the Super is there; the last hit
        self.rested = time.monotonic()

    @property
    def on(self):
        s = self.session
        return s.characters.role == ROLE and s.settled and not s.beginner and not s.combat.dead

    @property
    def there(self):
        return getattr(self.session, "avatar_id", None) in self.session.guids

    def reset(self):
        """She is somebody else, comes to another place or dies."""
        self.clear()
        self.show(True)

    # ---- what the client is told ----
    def loadout(self, made):
        """The skills that she gets with a weapon (prologue.skills), as they are now."""
        skill, slot = made.get("SkillLite_skillData", {}).get(PASSIVE), made.get("Slot_slotData", {}).get(SLOT)
        if skill and slot:
            skill["cid"] = self.running
            slot.update(curEnergy=self.amount, refreshTime=time.time())
            slot["rateData"]["base"]["rate"] = 0.0  # what comes back is said from here

    def show(self, again=False):
        skills = self.session.abilities
        skill = skills.known.get("SkillLite_skillData", {}).get(PASSIVE)
        slot = skills.known.get("Slot_slotData", {}).get(SLOT, {})
        if not skill or slot.get("skillID") != PASSIVE or not self.there:
            return
        if skill["cid"] != self.running:
            skill["cid"] = self.running
            skills.set("SkillLite_skillData", PASSIVE, "cid", value=self.running)
            again = True
        if again or slot["curEnergy"] != self.amount:
            slot.update(curEnergy=self.amount, refreshTime=time.time())
            for key in ("curEnergy", "refreshTime"):
                skills.set("Slot_slotData", SLOT, key, value=slot[key])
            self.session.entity_call("Slot.UpdateSlot", [SLOT], True, eid=self.session.avatar_id)

    def gain(self, more):
        """More of it. Her second trait: faster while the Illusion of the Super is there."""
        traits = self.session.traits
        if more > 0 and time.monotonic() < self.reverie and traits.usable and traits.trait(ROLE, 2):
            more *= 1 + number("108_p2_02")
        self.amount = max(0.0, min(FULL, self.amount + more))
        self.show()

    # ---- what happens ----
    def struck(self):
        """She has hit somebody with a weapon."""
        now = time.monotonic()
        self.fought, self.hits = now, [hit for hit in self.hits if now - hit < 1.0]
        if self.on and len(self.hits) < number("108_b1_02"):
            self.hits.append(now)
            self.gain(number("108_b1_01"))

    def landed(self, skill):
        """An ability of hers has hit somebody."""
        self.fought = time.monotonic()
        if self.on and skill == MISFORTUNE:
            self.gain(number("108_a2_07"))

    def cast(self, skill, place):
        """She uses an ability. An Illusion takes what one of its level needs. OURS: the rest stays."""
        if not self.on:
            return
        now, traits = time.monotonic(), self.session.traits
        if place == "superAbility":
            self.reverie = now + number("108_s1_02")
        level = sum(self.amount >= number(name) for name in NEEDS) if skill == ILLUSION else 0
        if level:
            self.gain(-number(NEEDS[level - 1]))
            self.illusions.append([now + number("108_t4_01" if traits.usable and traits.talent(ROLE, 3) else "108_a1_06"), level])
            if len(self.illusions) > number("108_a1_08"):  # only so many at a time: the new one takes the place of the oldest
                self.illusions[0][0] = now

    def tick(self, now):
        """Ten times a second."""
        if not self.on:
            if self.running and self.session.combat.dead:
                self.reset()
            return
        if not self.running and self.there and PASSIVE in self.session.abilities.known.get("SkillLite_skillData", {}):
            self.running = 10800000 + 2 * next(self.session.combat.numbers)
            self.show(True)
        gone = [level for until, level in self.illusions if now >= until]
        self.illusions = [one for one in self.illusions if now < one[0]]
        for level in gone:
            self.gain(number(BACK[level - 1]))
        if now - self.rested >= 1.0:
            self.rested = now
            traits = self.session.traits
            if self.amount < FULL and traits.usable and traits.talent(ROLE, 6):
                fights = now - max(self.fought, self.session.combat.hurt) < combat.HEALTH_AFTER
                self.gain(number("108_t6_05" if fights else "108_t6_06"))
