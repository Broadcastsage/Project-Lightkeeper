"""What traits, Weapon Mastery, Ascend and the talents that wait for something do in a fight (docs/upgrades.md). The talents that always make one
ability stronger or sooner are in talents.py; energies, stacks and hits that come later are in kits.py.

The numbers are in SkillLiteParamData ("308_p3_01"). Which of them a skill uses is in SkillInfo (TEXT_TOKEN): the name does not always say it, the
third talent of Ikora has "102_t6_01". When they count is from the English texts of the game, as the Destinypedia has them.

Ours: that everything that makes a hit stronger is added up, but for the part of Weapon Mastery, which multiplies it; that this part is not shown as a
hit of its own; and all that OURS says."""
import math
import time

import abilities
import combat
import kits
import relics
import scenery
import weaponry

NEVER = -math.inf
FAR = 150.0  # OURS: metres; nothing that he throws goes farther
ONE, TWO, SUPER = "activeSkill_1", "activeSkill_2", "superAbility"  # Abilities.place
SIGNATURES = ONE, TWO
IKORA, GWYNN, TAN, ATTAL, ESTELA, ROSSI, HIDDEN = "h102", "h103", "h104", "h105", "h108", "h109", "h115"
JOLDER, MARU, FINNALA, RESOLUTE = "h204", "h206", "h207", "h211"  # the last one is the second Kabr
SIORRA, JAREN, NING, WOLF, HELHEST, UMEKO, TARIQ, EFRIDEET = "h301", "h303", "h305", "h308", "h309", "h310", "h311", "h312"
# Their skills that something depends on
SUNSET, SUNRISE, SHIFT, SIDETRICK, SALVO, DRONES, THREADS = 1814, 1813, 1815, 1627, 2805, (1055, 1060), 2621
MISSILE, VOIDSTEP = 1652, 217
# Seconds that the texts say and no number does: how long Ascend counts after what it waits for, the curse of Siorra ("Corrupt"), the damage
# resistance of Jaren, how fast hits have to follow each other
SPIRIT, SHIFTED, OVERSHIELD, CORRUPT, RESISTS, PULLED, ROW = 6.0, 6.0, 6.0, 8.0, 8.0, 15.0, 5.0
CHARGED = JOLDER, MARU, EFRIDEET  # Ascend counts for them while they have energy: Rage, Resonance, Competitive Advantage
# character: the numbers of Weapon Mastery for each of its five steps. It is so much of the shot
MASTERY = {
    GWYNN: ("103_g1_03", "103_g1_04", "103_g1_05", "103_g1_05", "103_g1_06"),
    NING: ("305_g1_02", "305_g1_07", "305_g1_08", "305_g1_08", "305_g1_15"),
    WOLF: ("308_g1_01", "308_g1_02", "308_g1_03", "308_g1_03", "308_g1_05"),
    HELHEST: ("309_g1_03", "309_g1_04", "309_g1_05", "309_g1_05", "309_g1_06"),
    UMEKO: ("310_g1_01", "310_g1_02", "310_g1_03", "310_g1_03", "310_g1_07"),
    SIORRA: ("301_g1_01", "301_g2_01", "301_g3_01", "301_g3_01", "301_g5_01"),
}
SWORD = ("301_g1_02", "301_g2_02", "301_g3_02", "301_g3_02", "301_g5_02")  # Siorra's for a sword
# character: [(which talent, the effect (spell) that hurts more, by how much)]
SPELLS = {
    GWYNN: [(3, 2065, "103_t3_01"), (5, 871, "103_t5_01")],  # Void Dance, and the Void Spirits that it sends
    TAN: [(4, 1218, "104_t4_01")],  # Sunset
}
# character: {the skill whose hit leaves something on the enemy: for how many seconds}
MARKS = {
    ESTELA: {2029: "@108_a2_04"},  # Misfortune
    SIORRA: {979: CORRUPT, 951: CORRUPT},
    UMEKO: {737: "@310_a1_04", 481: "@310_s1_04"},  # Shadow's Curse
    EFRIDEET: {855: "@312_a2_04"},  # a javelin
}
SHROUD = 950  # Siorra
LEAST = 0.1  # OURS: so much of a hit always gets through
RESISTANCE = TAN, JOLDER, RESOLUTE, HELHEST, TARIQ  # Ascend makes hits weaker for these, too


def number(name, level=1):
    return abilities.number("@" + name, level) or 0.0


def fine(place):
    """Whether the client has said three numbers."""
    return isinstance(place, (list, tuple)) and len(place) == 3 and all(isinstance(one, (int, float)) and math.isfinite(one) for one in place)


class Traits:
    """Those of the character that a session's player is."""
    def __init__(self, session):
        self.session = session
        self.many = 1  # how many enemies this hit reaches
        self.scenery = scenery.Scenery(session)
        self.reset()

    def reset(self):
        """He comes to another place, is another character or dies."""
        self.role = self.session.characters.role
        self.scenery.clear()
        self.favors = {}  # what he or somebody near him has done for him -> [until when, {what it gives: how much}]
        self.until = {}  # what -> until when it holds
        self.marks = {}  # enemy -> until when he has the mark of MARKS
        self.row = {}  # enemy -> [hits of the Super in a row, when the last one was]
        self.extended = self.stacks = 0  # seconds that Gwynn has won; shots of Ning Fei
        self.given = {}  # which ability -> the share of its energy that this use has given back
        self.dusk = None  # whether Tan-2 is in Duskstar; not known until she uses one of the two
        self.song = []  # [when Mint heals again, until when]
        self.array = []  # [when the Void Healing of Umeko heals again, until when, how much]
        self.stepped = NEVER  # when she used Voidstep last
        self.waltz = []  # until when each stack of Attal's second talent holds
        self.mends = NEVER  # when the favors heal him again
        self.danced = False  # whether Void Dance (Gwynn) has not hit anybody yet
        self.weak = self.was_marked = False  # of the last hit with a weapon, and of the last enemy that has died
        self.kit = kits.of(self)

    # ---- what he has ----
    @property
    def usable(self):
        """In Bulwark Ops everybody is the same, as with the perks. Somebody else now: nothing of the one before holds."""
        if self.role != self.session.characters.role:
            self.reset()
        return not self.session.beginner and not self.session.bulwark.data

    def level(self, place):
        return self.session.relics.levels.get(self.role, {}).get(place, 0)

    def talent(self, role, which):
        """Whether he is this character and has it: 1 to 6. The same for the traits: 1 to 3."""
        return self.role == role and self.level([*relics.TALENTS][which - 1]) > 0

    def trait(self, role, which):
        return self.role == role and self.level([*relics.TRAITS][which - 1]) > 0

    @property
    def mastery(self):
        """How many steps of Weapon Mastery he has."""
        return sum(self.level(place) > 0 for place in relics.MASTERY)

    @property
    def prime(self):
        """His level of Ascend."""
        return self.session.relics.saved(self.role).get("primeLevel", 0)

    def holds(self, what):
        return self.until.get(what, NEVER) > time.monotonic()

    def start(self, what, seconds):
        self.until[what] = max(self.until.get(what, NEVER), time.monotonic() + seconds)

    def wall(self, seconds):
        """He has put up a barrier, where he is."""
        self.start("barrier", seconds)
        self.walled = tuple(self.session.position)

    # ---- what one player does for another. Each of the numbers is a share, but "mend" is health per second ----
    def favor(self, what, seconds, **gives):
        self.favors[what] = [time.monotonic() + seconds, gives]

    @property
    def quick(self):
        """Whether an ability makes him faster."""
        return self.kit.pace + self.favored("pace") > 0

    @property
    def tough(self):
        """Whether hits hurt him less because of an ability."""
        return self.kit.guard + self.favored("guard") > 0 or bool(self.ricochets)

    def favored(self, name):
        now = time.monotonic()
        return sum(gives.get(name, 0.0) for until, gives in self.favors.values() if until > now)

    def hands(self):
        """How fast he walks, reloads and shoots: what the client has to know (handling.py)."""
        if not self.usable:
            return {}
        found, faster = {}, self.kit.pace + self.favored("pace")
        if faster:
            found["incBaseSpeed@add@Kit@entity"] = round(faster, 4)
        for slot, (_, weapon, *_) in list(self.session.ammo.items()):
            if sooner := self.kit.reloads + self.favored("reloads"):  # so much faster: the time is divided by it
                found[f"reloadTime@multi@Kit@{slot}"] = round(1 / (1 + sooner) - 1, 4)
            if rate := self.kit.rate + self.favored("rate"):
                found[f"incFireSpeed@add@Kit@{slot}"] = round(rate, 4)
            if swing := self.kit.swing(weapon):
                found[f"SwingSpeedUpRatio@add@Kit@{slot}"] = round(swing, 4)  # swordSpeed, of the weapon, does nothing. Measured in the game
        return found

    def marked(self, monster):
        return self.marks.get(monster, NEVER) > time.monotonic()

    def burns(self, monster):
        return monster in self.session.abilities.fires

    # ---- how hard hits are ----
    def rises(self, monster):
        """Whether Ascend counts now, for a hit of this enemy."""
        if self.role == WOLF:
            return self.burns(monster)
        if self.role == NING:  # while he is faster
            return self.kit.pace + self.favored("pace") > 0
        if self.role in CHARGED:
            return self.kit.energy > 0
        return self.marked(monster) if self.role == SIORRA else self.holds("ascend")

    def always(self, monster):
        """How much more everything that he does hurts."""
        more = number(f"{self.role[1:]}_prime_1", self.prime) if self.prime and self.rises(monster) else 0.0
        if self.trait(WOLF, 3) and self.burns(monster) and self.tier(monster) >= weaponry.ELITE:  # Bane of the Mighty
            more += number("308_p3_01")
        if self.talent(TAN, 1) and self.dusk:  # Condensed Glow
            more += number("104_t1_02")
        if self.talent(ATTAL, 6) and self.holds("fusion"):  # Light Fusion
            more += number("105_t6_01")
        if self.talent(NING, 2):  # Phantom Strike: his first hit ends the invisibility
            if self.holds("hidden") and not self.holds("seen"):
                del self.until["hidden"]
                self.until["seen"] = time.monotonic() + number("305_t3_03")
            more += number("305_t3_02") * self.holds("seen")
        return more + self.favored("harm") + self.kit.always(monster)

    def tier(self, monster):
        enemy = self.session.enemies.find(monster)
        return combat.table("BasePrefab/MonsterPrefab").get(enemy.prefab_id, {}).get("numericTier", 1) if enemy else 1

    def gun(self, monster, weapon, weak=False):
        """How much harder a hit with a weapon is."""
        if not self.usable:
            return 1.0
        self.weak = weak
        near = weak and self.trait(RESOLUTE, 3) and self.holds("ascend")  # OURS, as with Ascend: that he is near his barrier
        return (1 + self.always(monster) + (number("211_p3_01") if near else 0.0)) * (
            1 + self.shot(monster, weapon) + self.kit.shot(monster, weapon, weak))

    @property
    def ricochets(self):
        """How many stacks Attal has of her second talent."""
        self.waltz = [until for until in self.waltz if until > time.monotonic()]
        return len(self.waltz)

    def shot(self, monster, weapon):
        """The part of Weapon Mastery."""
        step, names = self.mastery, MASTERY.get(self.role)
        if not step or not names:
            return 0.0
        if self.role == SIORRA and abilities.info(abilities.shots(weapon)[0]).get("clsName") == "SkillSword":
            names = SWORD
        ready = {GWYNN: self.holds("piercing"), NING: self.stacks > 0, WOLF: self.burns(monster), HELHEST: self.holds("overclocked")}
        if not ready.get(self.role, self.marked(monster)):
            return 0.0
        return number(names[step - 1]) + number("309_t3_02") * self.talent(HELHEST, 3)

    def skill(self, monster, skill, spell):
        """The same for an ability. spell: its effect that has hit."""
        if not self.usable:
            return 1.0
        more = 1 + self.always(monster)
        for which, one, name in SPELLS.get(self.role, ()):
            if one == spell and self.talent(self.role, which):
                more *= 1 + number(name)
        if self.session.abilities.place(skill) == SUPER:
            if self.trait(IKORA, 2):  # Engulfing Supernova
                more *= 1 + min(self.many * number("102_p2_01"), number("102_p2_02"))
            if self.trait(NING, 2):  # Acme of Perfection
                hits, last = self.row.get(monster, (0, NEVER))
                hits = hits + 1 if time.monotonic() - last < ROW else 0
                self.row[monster] = hits, time.monotonic()
                more *= 1 + min(hits * number("305_p3_01"), number("305_p3_02"))
        return more * self.kit.ability(monster, skill, spell)

    @property
    def guard(self):
        """How much of a hit gets through to him."""
        if not self.usable:
            return 1.0
        less = number(f"{self.role[1:]}_prime_2", self.prime) if self.prime and self.role in RESISTANCE and self.rises(None) else 0.0
        if self.talent(TAN, 1) and self.dusk is False:
            less += number("104_t1_03")
        return max(LEAST, 1 - less - self.ricochets * number("105_t2_03") - self.favored("guard") - self.kit.guard)

    @property
    def healing(self):
        """How much more health he gets when something heals him."""
        if not self.usable:
            return 0.0
        return number("103_t4_01") * self.talent(GWYNN, 4) + self.ricochets * number("105_t2_04") + self.kit.healing  # Void Wave

    # ---- the Overshields that they give him ----
    def shield(self, amount, seconds):
        over, had = self.session.overshield, self.session.overshield.now
        over.add(amount, seconds)
        if self.trait(ROSSI, 3) and self.session.feats.life() < number("109_p3_02"):  # Deep Breath
            self.session.combat.heal((over.now - had) * number("109_p3_01"))

    def converge(self, name):
        """Light's Convergence of Ikora the Hidden. If she has an Overshield already, it heals her."""
        amount, had = number(name, self.level([*relics.TRAITS][1])) * (1 + number("115_t3_01") * self.talent(self.role, 3)), self.session.overshield.now
        self.shield(amount, number("115_p2_03"))
        if had:
            self.session.combat.heal(amount * number("115_p2_04"))

    def reveal(self):
        """Siorra hits somebody: her invisibility is over, which gives her an Overshield (with the second trait)."""
        if self.role == SIORRA and self.holds("veiled"):
            del self.until["veiled"]
            self.kit.uncovered()
            if self.trait(SIORRA, 2):
                self.shield(number("301_p2_03"), number("301_p2_04"))

    # ---- what happens ----
    def cast(self, skill, place):
        """He uses an ability. place: Abilities.place."""
        if not self.usable:
            return
        role, now = self.role, time.monotonic()
        self.given.pop(place, None)
        if place in SIGNATURES or place == SUPER:
            if role == NING:
                self.stacks = min(int(number("305_g1_04")), self.stacks + int(number("305_g1_01")))
            if self.trait(HIDDEN, 2):  # Light's Convergence: an Overshield
                self.start("ascend", OVERSHIELD)
                self.converge("115_p2_01")
        if role == TAN and skill in (SUNSET, SUNRISE):
            self.dusk = skill == SUNSET
        elif role == TAN and skill == SHIFT:
            self.dusk = None if self.dusk is None else not self.dusk
            self.start("ascend", SHIFTED)
        elif role == JOLDER and place == SUPER:  # OURS: that she stays in the barrier for its whole time
            self.shield(self.session.overshield.most, number("204_s1_03"))
            self.wall(number("204_s1_03"))
        elif role == UMEKO and skill == VOIDSTEP:
            level = self.session.abilities.number
            self.array = [now + 1.0, now + number("310_a2_03"), level("@310_a2_04")]
            if self.talent(UMEKO, 1) and now - self.stepped <= number("310_t1_01"):  # the second one
                self.session.combat.heal(level("@310_t1_02"))
                self.stepped = NEVER
            else:
                self.stepped = now
        elif role == SIORRA and skill == SHROUD:
            self.until["veiled"] = now + number("301_a1_02")
        elif role == GWYNN and place in SIGNATURES:
            self.danced = place == ONE
            self.until["piercing"], self.extended = now + number("103_g1_07"), 0
        elif role == GWYNN and place == SUPER:  # it brings Void Spirits
            self.start("ascend", SPIRIT)
        elif role == ATTAL and place == SUPER and self.trait(ATTAL, 1):  # Song of Peace
            self.song = [now + number("105_p1_02"), now + number("105_p1_04")]
        elif role == ATTAL and place == TWO and self.session.abilities.form:
            self.start("fusion", number("105_t6_02"))
        elif role == ESTELA and place == TWO:  # an illusion
            self.start("ascend", number("108_t4_01" if self.talent(ESTELA, 3) else "108_a1_06"))
        elif role == RESOLUTE and place == ONE:  # a barrier
            self.start("ascend", number("211_a1_03"))
            self.wall(number("211_a1_03"))
        elif role == JAREN and place == TWO:
            self.start("ascend", RESISTS)
            self.start("odds", number("303_t2_02"))
        elif role == NING and skill == SIDETRICK:  # a clone, next to whom he is faster
            self.start("ascend", number("305_a1_04"))
            self.until["hidden"] = now + number("305_t3_01")
            self.until["seen"] = NEVER
        elif role == HELHEST and skill in DRONES:
            self.start("ascend", number("309_a1_03"))
        elif role == HELHEST and skill == SALVO:
            self.start("overclocked", number("309_g1_01"))
        self.kit.casts[skill] += 1
        self.kit.cast(skill, place)

    def told(self, news):
        """Something of a skill has got somewhere (CMD_NEWS): {64: [effect, entity, skill], 205: {what it is about}}. In there, 9 is what a
        projectile has reached, 13 what the skill makes (as "CreatShield"), 5 what he aimed at."""
        source, about = news.get(64), news.get(205)
        if not (self.usable and isinstance(source, list) and len(source) > 2 and isinstance(about, dict)):
            return
        place = about.get(9) or about.get(13) or {}
        spot, way = place.get("pos") or (about.get(5) or {}).get("aimTarget"), place.get("direction")
        if fine(spot) and math.dist(spot, self.session.position) <= FAR:
            self.kit.placed(source[2], tuple(spot), math.atan2(way[0], way[2]) if fine(way) and any(way) else None)

    def blow(self, skill):
        """An attack of his Super."""
        if self.usable:
            self.kit.blow(skill)

    def struck(self, monster, base, weapon=None, weak=False, amount=0.0, pellets=1):
        """A hit with a weapon, after its damage. base: what the bullet does by itself; amount: what it has cost."""
        self.session.abilities.corruption.struck()
        if not self.usable:
            return
        self.kit.last = time.monotonic()
        self.kit.struck(monster, weapon, weak, amount, pellets)
        self.stacks = max(0, self.stacks - 1)
        self.reveal()
        if self.role == GWYNN and self.mastery >= 4 and self.holds("piercing") and self.extended < number("103_g1_08"):
            self.extended += 1
            self.until["piercing"] += 1
        self.drain(monster, base)

    def landed(self, monster, skill, base, spell=None):
        """A hit with an ability, after its damage. base: its number; spell: the effect that has hit."""
        self.session.abilities.corruption.landed(skill)
        if not self.usable:
            return
        self.kit.last = time.monotonic()
        seconds = MARKS.get(self.role, {}).get(skill)
        if seconds:
            self.marks[monster] = time.monotonic() + abilities.number(seconds) + (
                number("312_t4_02") - number("312_a2_04") if self.talent(EFRIDEET, 4) else 0.0)
        place = self.session.abilities.place(skill)
        if self.role == TARIQ and place == TWO:  # it pulls them
            self.start("ascend", PULLED)
        elif self.trait(HIDDEN, 2):
            self.start("ascend", OVERSHIELD)
            self.converge("115_p2_02")
        level = self.session.abilities.number
        if self.role == ROSSI and skill == THREADS:
            self.shield(level("@109_a2_03"), number("109_a2_04"))
        elif self.talent(ATTAL, 2) and skill == MISSILE:  # OURS: that each of its hits is a ricochet
            self.waltz = [*self.waltz, time.monotonic() + number("105_t2_06")][-int(number("105_t2_05")):]
        elif self.role == GWYNN and place == ONE and self.danced:
            self.danced = False
            spare = self.session.combat.heal(level("@103_a1_08"))
            if self.trait(GWYNN, 3):  # Light Drain
                self.shield(spare * number("103_p3_01"), number("103_p2_01"))
        self.reveal()
        if self.trait(JAREN, 2):  # Light's Requite
            self.session.combat.heal(base * number("303_p2_01"))
        self.drain(monster, base)
        self.kit.landed(monster, skill, spell, base)

    def drain(self, monster, base):
        """A hit that gives him health."""
        share = 0.0
        if self.talent(SIORRA, 2) and self.marked(monster):  # Hungry Blade
            share = number("301_p1_01")
        elif self.talent(ESTELA, 1) and self.marked(monster):  # Battle for Battle
            share = number("108_t1_01")
        elif self.talent(JAREN, 2) and self.holds("odds"):  # Against the Odds
            share = number("303_t2_03")
        self.session.combat.heal(base * share)

    def killed(self, monster, how):
        """how: the id of the weapon, or the number of the skill; None: something else."""
        fight, skills = self.session.combat, self.session.abilities
        marked, usable = self.marked(monster), self.usable
        self.marks.pop(monster, None)
        self.row.pop(monster, None)
        if not usable:
            return
        self.was_marked = marked
        self.kit.killed(monster, how)
        place = skills.place(how) if isinstance(how, int) else None
        if self.role == GWYNN:  # a Void Spirit
            self.start("ascend", SPIRIT)
        if self.talent(SIORRA, 2) and marked:
            fight.heal(number("301_p1_02") * fight.full["hp"])
        if self.talent(EFRIDEET, 1) and marked:  # Lightning Recovery
            fight.heal(number("312_t1_01"))
            skills.refund(855, number("312_t1_02"))
        if self.trait(FINNALA, 1) and place == ONE:  # Unending Stream
            skills.refund(how, self.give(place, number("207_p1_01"), number("207_p1_02")))
        if self.trait(NING, 1) and place == ONE:  # Mind Meld
            skills.refund(SIDETRICK, number("305_t4_01"))
        if self.trait(MARU, 3) and place == SUPER and skills.form:  # Final Wish
            tier = self.tier(monster)
            share = number("206_p3_01" if tier < weaponry.ELITE else "206_p3_02" if tier == weaponry.ELITE else "206_p3_03")
            skills.prolong(self.give(place, share, number("206_p3_04")))

    def give(self, place, share, most):
        """A share of the energy, but not more than so much for one use."""
        share = max(0.0, min(share, most - self.given.get(place, 0.0)))
        self.given[place] = self.given.get(place, 0.0) + share
        return share

    def hurt(self, enemy=None, share=0.0):
        """An enemy has hurt him: it has cost this share of his health and shield."""
        if self.usable:
            self.kit.wounded(enemy, share)

    def absorb(self, damage):
        """What of a hit gets past a barrier around him."""
        return self.kit.absorb(damage) if self.usable else damage

    def dealt(self, monster, amount, how):
        """Anything of his has cost an enemy so much."""
        if self.usable:
            self.kit.dealt(monster, amount, how)

    def reloaded(self, slot):
        if self.usable:
            self.kit.reloaded(slot)

    def tick(self, now):
        """Ten times a second."""
        if not self.usable:
            return
        self.kit.tick(now)
        self.scenery.tick(now)
        if now >= self.mends:
            self.mends = now + 1.0
            self.favors = {what: one for what, one in self.favors.items() if one[0] > now}
            self.session.combat.heal(self.favored("mend"))
        if self.until.get("hidden", math.inf) <= now:  # nobody was hit: it counts from here on
            self.until["seen"] = self.until.pop("hidden") + number("305_t3_03")
        if self.array and now >= self.array[0]:
            self.session.combat.heal(self.array[2])
            self.array[0] += 1.0
            if self.array[0] > self.array[1] + 0.01:
                self.array = []
        if self.song and now >= self.song[0]:
            self.session.combat.heal(number("105_p1_03"))
            self.song[0] += number("105_p1_02")
            if self.song[0] > self.song[1] + 0.01:
                self.song = []
