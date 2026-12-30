"""The kits (kits.py) of Siorra, Jaren, Ning Fei, Wolf, Helhest, Umeko and Efrideet."""
import math

import abilities
import rewards
import weaponry
from kits import HAND_CANNON, LINEAR, NEVER, ONE, SCOUT, SHOTGUN, SIGNATURES, SNIPER, SUPER, TWO, Kit, kind_of, kit


def sword(weapon):
    return abilities.info(abilities.shots(weapon)[0]).get("clsName") == "SkillSword"


@kit("h301")
class Siorra(Kit):
    """Night Energy."""
    SHROUD, STRIKE, TOUCH, WALKER, NIGHT = 950, 951, 979, 952, 935
    BLADE = 404  # the attack of her Super
    FINISH = 0.05  # OURS: whom she can finish off has no more than this of his health

    def begin(self):
        self.pursuits = {}  # enemy -> hits since the last one that was stronger
        self.strong = False
        self.again = 0  # how often she was invisible again without an ability
        self.revealed = NEVER

    def night(self, more):
        before = self.energy
        self.gain(more)
        if self.energy > before:
            self.skills.refund(self.SHROUD, (self.energy - before) * self.n("b1_02") / 26.0)

    def veil(self, seconds):
        self.traits.until["veiled"] = max(self.traits.until.get("veiled", NEVER), self.now + seconds)
        if self.talent(6):
            self.night(self.n("t2_02"))

    @property
    def veiled(self):
        return self.traits.holds("veiled")

    @property
    def pace(self):
        return 0.4 * self.veiled

    def cast(self, skill, place):
        if skill == self.STRIKE:
            self.withdraw(self.SHROUD)
        elif skill == self.SHROUD:
            self.again = 0
            self.offer(self.SHROUD, self.STRIKE, self.n("a1_02"))
            if self.talent(6):
                self.night(self.n("t2_02"))
        elif place == SUPER:
            for one in (self.SHROUD, self.TOUCH):
                self.skills.refund(one, 2.0)

    def uncovered(self):
        """Her invisibility is over (Traits.reveal)."""
        self.revealed = self.now
        if self.talent(1):
            self.stack("ambush", self.n("t1_02"))

    def night_blade(self, monster, skill):
        """Night Energy goes into a blow: as much as it takes to kill him."""
        each = self.n("b1_01") * (1 + self.n("t4_01") * self.talent(4))
        left = self.session.monsters.get(monster, 0)
        used = self.energy if self.talent(6) else min(self.energy, math.ceil(left / max(1.0, each * self.power(monster, skill))))
        if used:
            self.gain(-used * (0.5 if self.talent(6) else 1.0))
            self.strike(monster, used * each, skill, skill)

    def landed(self, monster, skill, spell, base):
        place = self.place(skill)
        if not base or not place:
            return
        if place == SUPER:
            if self.once("cross", skill) or self.cooled("cross", 0.3):
                self.night(5)
        elif skill in (self.STRIKE, self.SHROUD):
            self.night_blade(monster, skill)
        elif skill == self.TOUCH and self.trait(1) and self.cooled("touch", 1.0):
            self.veil(self.n("t6_02"))
        self.finish(monster, skill)

    def finish(self, monster, skill):
        """The third trait."""
        left = self.session.monsters.get(monster, 0)
        if self.trait(3) and self.tier(monster) <= weaponry.ELITE and 0 < left <= self.FINISH * self.session.full.get(monster, math.inf):
            self.deal(monster, left * 10, skill)

    def struck(self, monster, weapon, weak, amount, pellets):
        if self.step and self.traits.marked(monster):
            blade = sword(weapon)
            if self.strong:
                self.pursuits[monster] = 0
                self.night(self.n("g4_05" if blade else "g4_04"))
            else:
                self.pursuits[monster] = self.pursuits.get(monster, 0) + 1
            self.finish(monster, 936)

    def shot(self, monster, weapon, weak):
        """What the fourth step gives besides. The rest is in traits.py."""
        self.strong = False
        if self.step >= 4 and self.traits.marked(monster):
            self.strong = monster not in self.pursuits or self.pursuits[monster] >= (1 if sword(weapon) else 4)
        return self.n("g4_03") * self.strong

    def always(self, monster):
        return self.n("t1_01") * self.many("ambush")

    @property
    def guard(self):
        return self.n("t1_03") * self.many("ambush")

    def killed(self, monster, how):
        self.pursuits.pop(monster, None)
        if self.traits.was_marked:
            tier = self.tier(monster)
            self.night(1 + (0 if tier < weaponry.ELITE else 3 if tier == weaponry.ELITE else 6))
        if self.trait(2) and self.now - self.revealed <= 2.0 and self.again < self.n("p2_02"):
            self.again += 1
            self.veil(self.n("p2_01"))

    def second(self):
        if self.talent(6) and self.cooled("night", self.n("t2_01")):
            self.night(1)


@kit("h303")
class Jaren(Kit):
    """Stag Totem and Welling Light."""
    SHOT, EVASION, DUEL, STAG, WELLING = 1896, 1895, 385, 3095, 106

    def begin(self):
        self.rewarded = 0
        self.row = {}  # (what, enemy) -> [hits in a row, the last one]
        self.targets = 1  # of this Blazing Shot
        self.protected = False  # whether this Blazing Shot is an enhanced one

    @property
    def stag(self):
        return self.many("stag") > 0

    def totem(self, more):
        before = self.energy
        self.gain(more)
        if before < self.energy >= self.full():
            self.skills.refund(self.EVASION, 1.0)

    def cast(self, skill, place):
        if place in SIGNATURES and self.energy >= self.full():
            self.amounts[self.STAG] = 0.0
            self.stack("stag", 12.0)
            if self.step:
                self.stack("welling", self.n("g1_02"), 8, more=4)
            if self.talent(6):
                self.skills.refund(self.SHOT, 1.0)
        if skill == self.SHOT:
            self.protected = self.stag
        elif skill == self.EVASION:
            self.refill(slots=[slot for slot in ("kinetic", "energy") if slot in self.session.ammo])
            self.stack("evades", 8.0)
            self.stack("runs", 6.0)
            self.stack("sidesteps", 8.0) if self.stag else None
        elif place == SUPER:
            self.skills.refund(self.EVASION, 2.0)

    @property
    def pace(self):
        return 0.4 * self.many("runs")

    def runs(self, what, monster, seconds):
        """How many times this has hit him in a row before."""
        count, last = self.row.get((what, monster), (0, NEVER))
        count = count + 1 if self.now - last <= seconds else 0
        self.row[what, monster] = [count, self.now]
        return count

    def ability(self, monster, skill, spell):
        if skill == self.SHOT:
            run = self.runs("vow", monster, 2.0)
            marked = self.skills.marked
            more = self.n("t1_01") * self.talent(1) * max(0, 6 - len({*(marked or [monster])})) / 5
            return (1 + self.n("b1_08") if self.protected else max(1 - self.n("a1_09"), 1 - 0.1 * run)) * (1 + more)
        if skill == self.EVASION:
            return 1 + self.n("a2_10") * self.stag
        if self.place(skill) == SUPER:
            return (1 + min(0.5, 0.1 * self.runs("duel", monster, 5.0)) * self.trait(3)) * (1 + 0.2 * self.talent(3))
        return 1.0

    def always(self, monster):
        duel = self.many("duel", monster)
        return self.n("h0_03") * self.many("wanted", monster) + (self.n("t6_01") + self.n("t6_02") * duel if duel else 0.0)

    @property
    def guard(self):
        return (self.n("a2_12") + self.n("a2_13") * self.many("sidesteps")) * self.many("evades")

    def landed(self, monster, skill, spell, base):
        if not base:
            return
        if skill == self.SHOT or self.place(skill) == SUPER:
            self.totem(1)
        if skill == self.SHOT:
            if self.protected and self.talent(6):
                self.stack("duel", self.n("t6_04"), int(self.n("t6_03")), monster)
            if self.halo() and self.stack("sought", 60.0, 99, monster) >= self.n("h0_01"):
                self.stack("wanted", self.n("h0_02"), who=monster)
        elif skill == self.EVASION:
            self.hold(monster, self.n("a2_11") + self.talent(5))

    def shot(self, monster, weapon, weak):
        if not self.step or kind_of(weapon) not in (HAND_CANNON, SHOTGUN) or not (self.many("welling") or self.many("welled")):
            return 0.0
        if self.many("welling") and self.cooled("shot", 0.05):  # the pellets of a shot are one hit
            self.take("welling")
            self.stack("welled", 0.05)
            self.run = self.runs("welling", monster, 6.0)
        more = min(self.n("g1_08"), self.n("g1_07") * self.run) if self.step >= 4 else 0.0
        return self.steps("g1_03", "g1_04", "g1_05", "g1_05", "g1_06") * (1 + more) + self.n("t4_01") * self.talent(4)

    def struck(self, monster, weapon, weak, amount, pellets):
        if self.cooled("totem", 0.2):
            self.totem(1 + (kind_of(weapon) == SHOTGUN and pellets >= 6))  # OURS: twelve pellets in a shot
            if weak and self.trait(1):
                self.rewarded += 1
                if self.rewarded >= 3:
                    self.rewarded = 0
                    self.totem(2)
        if self.many("welled") and self.trait(2):
            self.heal(amount * 0.3 * self.n("p2_01"))  # OURS: which part of the shot was Welling Light

    def killed(self, monster, how):
        self.totem(1 + (self.tier(monster) >= weaponry.ELITE))


@kit("h305")
class Ning(Kit):
    """His Clones, Arc Disarray and what is left of Overloaded Arc: whom it reaches besides."""
    STRIKE, TRICK, STAFF, CHAIN, OVERLOAD = 1635, 1627, 1728, 1991, 2988
    FINAL, AT_ONCE = 1104, 0.2  # a spell; its first blow comes with it, the second a third of a second later

    def begin(self):
        self.clones, self.made = [], 0  # [where, until when, when it attacks again, whether it is a Trickster, its key in scenery.py]; how many there were
        self.arcs = {}  # enemy -> what the last hits of Overloaded Arc have cost

    def cast(self, skill, place):
        if skill == self.TRICK:  # OURS: at the enemy that is nearest to the point before him
            spot = self.before(self.n("a1_03") / 2)
            self.made += 1
            self.clones = [*self.clones, [spot, self.now + self.n("a1_04"), self.now + self.n("a1_05"), False, ("clone", self.made)]][-int(self.n("a1_15")):]
            self.scenery.only("clone", [one[4] for one in self.clones])
            self.scenery.clone(self.clones[-1][4], spot, self.n("a1_04"), self.session.yaw)
        if self.trait(3) and place in SIGNATURES:  # Lightning Fast Reload
            self.stack("quick", 60.0)

    def reloaded(self, slot):
        self.take("quick")

    @property
    def reloads(self):
        return self.n("p2_01") * self.many("quick")

    @property
    def pace(self):
        return self.n("a1_09") * bool(self.beside or self.many("beside"))

    def blow(self, skill):
        if self.talent(5):
            self.sparing(0.3)

    def ability(self, monster, skill, spell):
        """The final strike of the Arts of Staff. Held down, the button makes one effect (1070) with three blows and then, again and again, one (1104) that
        begins with the fourth, half a second later, and goes on with the three. Seen in the game."""
        final = spell == self.FINAL and self.now - self.skills.began.get(spell, NEVER) < self.AT_ONCE
        return 1 + self.n("t5_02") * final * self.talent(5)

    def disarray(self, monster):
        """Chain Lightning has hit him."""
        if self.stack("disarray", self.n("b1_01"), 9, monster) >= self.n("b1_02"):
            self.take("disarray", monster, 9)
            for one in self.blast(self.spot(monster), self.n("b1_05"), self.leveled("b1_06"), self.CHAIN):
                self.stack("slow", self.n("b1_03"), who=one)

    def clone(self, one, monster, amount):
        """A Clone hits somebody."""
        more = 1 + self.n("s1_05") * bool(self.skills.form)
        self.minion(monster, amount * more, self.TRICK, self.TRICK)
        self.heal(amount * more * self.n("a1_16"))
        if one[3]:
            self.traits.stacks = min(int(self.n("g1_04")), self.traits.stacks + int(self.n("h0_03")))

    def landed(self, monster, skill, spell, base):
        spot = self.spot(monster)
        if not base or not spot:
            return
        if skill == self.STRIKE:
            for one in self.clones:
                if math.dist(one[0], spot) <= self.n("a1_06") and self.once(("clone", id(one)), skill):
                    one[3] = one[3] or self.halo()
                    for target in self.near(spot, self.n("a2_03")):
                        self.clone(one, target, self.leveled("a2_04") * (1 + self.n("t3_05") * self.talent(3)))
        elif self.place(skill) == SUPER:
            self.disarray(monster)
            if self.talent(6) and self.cooled("staff", 0.2):
                for one in self.clones:
                    for target in self.near(one[0], self.n("a1_06")):
                        self.clone(one, target, base * 0.2)

    def shot(self, monster, weapon, weak):
        """The fourth talent: the first target. The rest is in traits.py."""
        return self.steps("g1_02", "g1_07", "g1_08", "g1_08", "g1_15") * self.n("t4_02") * self.talent(4) if self.traits.stacks else 0.0

    def struck(self, monster, weapon, weak, amount, pellets):
        if not self.step or not self.traits.stacks or not self.cooled("arc", self.n("g1_03")):
            return
        each = amount * self.steps("g1_02", "g1_07", "g1_08", "g1_08", "g1_15")
        hit = [monster, *self.near(self.spot(monster), self.n("g1_05"), (monster,), int(self.n("g1_06")))]
        for one in hit[1:]:  # that of the first is a part of the shot
            self.deal(one, each, self.OVERLOAD)
        if self.step >= 4:
            for one in hit:
                self.arcs[one] = [*self.arcs.get(one, []), each][-int(self.n("g1_13")):]
                if self.stack("overload", self.n("g1_09"), 9, one) >= self.n("g1_10"):
                    self.take("overload", one, 9)
                    tremor = sum(self.arcs.pop(one)) * self.n("g1_14")
                    for n, other in enumerate(self.near(self.spot(one), self.n("g1_11"), most=int(self.n("g1_12")))):
                        self.deal(other, tremor * (1 + self.n("t4_02") * self.talent(4) * (n == 0)), self.OVERLOAD)

    @property
    def beside(self):
        """The Clones near him, and for a moment after that."""
        near = [one for one in self.clones if one[1] > self.now and math.dist(one[0], self.session.position) <= self.n("a1_08")]
        if near:
            self.stack("beside", self.n("a1_11"))
        return near

    def always(self, monster):
        return self.n("h0_04") * any(one[3] for one in self.beside)

    @property
    def guard(self):
        return self.n("a1_10") * bool(self.beside or self.many("beside"))

    def tick(self, now):
        self.clones = [one for one in self.clones if one[1] > now]
        for one in self.clones:
            if now >= one[2]:
                one[2] = now + self.n("a1_05")
                for target in self.near(one[0], self.n("a1_06"), most=1):
                    self.clone(one, target, self.leveled("a1_07"))
                    self.disarray(target)
        super().tick(now)


@kit("h308")
class Wolf(Kit):
    """Lupine Nature."""
    FLAMES, STRIKE, BUTCHERY, NATURE, COMBUSTION = 1792, 1743, 1781, 308001, 555
    BETTER = {STRIKE: 1052, FLAMES: 1053}  # the enhanced ones, which the client shows by itself: the flames go off twice there
    IGNITES, SLASH = 1143, 1245
    FINISH = 0.05  # OURS: below this much health the second trait ends it

    def begin(self):
        self.enhanced = {}  # skill -> whether this use of it is an enhanced one
        self.kept = {}  # enemy -> what Wolf's Combustion has cost him while he burns

    def cast(self, skill, place):
        usual = next((one for one, other in self.BETTER.items() if other == skill), skill)
        if usual in self.BETTER:
            strong = skill != usual or self.energy >= self.full() and (skill == self.STRIKE or self.trait(1))
            self.enhanced[skill] = strong
            if skill != usual:
                self.skills.recharge(usual, 0.0)
            skill = usual
            if skill == self.FLAMES and self.trait(1):  # Wolf's Dash
                self.stack("dash", self.n("s1_10"))
            if strong:
                if self.talent(2):
                    for one in self.allies(self.n("t6_01")):
                        one.favor("dash", self.n("s1_10"), pace=self.n("s1_11"))
                    self.stack("dash", self.n("s1_10"))
                self.amounts[self.NATURE] = 0.0
                for one in self.BETTER:
                    self.withdraw(one)
                self.traits.shield(self.leveled("b1_03"), self.n("b1_04" if skill == self.STRIKE else "p1_04"))
                if self.skills.form:
                    self.skills.prolong(self.n("t6_04"))
            if skill == self.STRIKE and self.talent(1):
                self.traits.shield(self.leveled("b1_03"), self.n("t1_02"))
        elif place == SUPER and self.once("super", self.BUTCHERY):
            self.nature(self.n("s1_08") * self.full())

    @property
    def pace(self):
        return self.n("s1_11") * self.many("dash")

    def nature(self, more):
        before = self.energy
        self.gain(more)
        if before < self.energy >= self.full():
            self.skills.refund(self.STRIKE, 1.0)
            if self.trait(1):
                self.skills.refund(self.FLAMES, 1.0)
            if not self.skills.form:
                for one in (self.STRIKE, self.FLAMES)[:2 if self.trait(1) else 1]:
                    self.offer(one, self.BETTER[one])

    def ability(self, monster, skill, spell):
        return 1 + self.n("b1_02") if skill in (self.STRIKE, self.BETTER[self.STRIKE]) and self.enhanced.get(skill) else 1.0

    def landed(self, monster, skill, spell, base):
        spot = self.spot(monster)
        if spell == self.IGNITES and self.enhanced.get(skill) and spot and self.once("twice", skill):
            center = tuple(spot)
            self.later(0.3, lambda: self.blast(center, self.n("a2_02") * (1 + self.n("p1_02")), self.leveled("a2_03"), skill, skill))
        elif spell == self.SLASH and self.talent(6) and self.cooled("beam", 0.3):
            for one in self.ahead(20.0, 2.5):
                self.strike(one, base * 0.6, skill, skill)
                if self.session.monsters.get(one, 0) > 0:
                    self.skills.burn(one, self.leveled("a2_05") * self.power(one, self.FLAMES), 12.0, self.FLAMES)
        left = self.session.monsters.get(monster, 0)
        if self.trait(2) and base and self.tier(monster) <= weaponry.ELITE and 0 < left <= self.FINISH * self.session.full.get(monster, math.inf):
            self.deal(monster, left * 10, skill)
            self.skills.refund(self.STRIKE, 1.0)

    def shot(self, monster, weapon, weak):
        """The fifth talent. The rest is in traits.py."""
        return 0.2 if self.step and self.talent(5) and self.traits.burns(monster) else 0.0

    def struck(self, monster, weapon, weak, amount, pellets):
        if self.step >= 4 and self.traits.burns(monster):
            share = self.steps("g1_01", "g1_02", "g1_03", "g1_03", "g1_05") + 0.2 * self.talent(5)
            self.kept[monster] = self.kept.get(monster, 0.0) + amount * share / (1 + share)

    def bang(self, monster, spot):
        if kept := self.kept.pop(monster, 0.0):
            for one in self.near(spot, self.n("g1_04")):
                self.deal(one, kept * self.n("g1_04_01"), self.COMBUSTION)

    def killed(self, monster, how):
        self.bang(monster, self.spot(monster))
        if isinstance(how, int) and self.place(how):
            self.nature(self.n("b1_07" if self.tier(monster) < weaponry.ELITE else "b1_08"))

    def second(self):
        self.nature(self.n("b1_05" if self.fighting else "b1_06"))

    def tick(self, now):
        for monster in [one for one in self.kept if not self.traits.burns(one)]:
            self.bang(monster, self.spot(monster))
        super().tick(now)


@kit("h309")
class Helhest(Kit):
    """Drones, Salvo and Data Fragments."""
    BOOST, HEAL, SALVO, STORM, DATA, ANALYSIS = 1055, 1060, 2805, 233, 230, 2079
    ROCKET = {107, 1972}

    def begin(self):
        self.drones = {}  # skill -> [level, until when, when it fires again, where it is]
        self.storm = [NEVER, 0.0]  # until when her Super Drone is there, and when it fires again
        self.aim = None

    @property
    def top(self):
        return int(self.n("t6_01" if self.talent(6) else "a1_22"))

    @property
    def stormy(self):
        return self.storm[0] > self.now

    @property
    def better(self):
        return 1 + (self.n("s1_03") if self.stormy else self.n("p1_01") * self.many("deployed"))

    def drone(self, skill):
        one = self.drones.get(skill)
        return one[0] if one and one[1] > self.now else 0

    def cast(self, skill, place):
        if skill in (self.BOOST, self.HEAL):
            full = self.talent(1) and self.many("full")
            level = self.top if full or self.trait(3) and self.stormy else min(self.top, self.drone(skill) + 1)
            self.drones[skill] = [level, self.now + self.n("a1_03"), self.now + 1.0, self.before(self.n("a1_02"))]
            self.put_up(skill, lambda spot, yaw: self.send(skill, spot), 1.0)
            if self.trait(1):
                self.stack("deployed", self.left("deployed") + self.n("p1_02"))
        elif skill == self.SALVO:
            self.stack("salvo", 30.0, 99, more=int(self.n("t5_01" if self.talent(5) else "a2_02")))
        elif place == SUPER:
            self.storm = [self.now + self.n("s1_02"), self.now + 1.0]
            self.scenery.summon("storm", "npc309_s", self.session.position, self.n("s1_02"), yaw=self.session.yaw)
            for skill, one in self.drones.items():
                one[2] = self.now
                if self.trait(3) and one[1] > self.now:
                    one[:2] = self.top, self.now + self.n("a1_03")
                    self.fly(skill)

    def send(self, skill, spot):
        """To where she aimed, but no farther than it flies."""
        if skill in self.drones:
            if spot:
                here = self.session.position
                share = min(1.0, self.n("a1_04") / max(0.1, math.dist(here, spot)))
                self.drones[skill][3] = tuple(a + (b - a) * share for a, b in zip(here, spot))
            self.fly(skill)

    def fly(self, skill):
        """A drone as the client shows it: in the air, with its level and its time beside the health bar."""
        level, until, _, spot = self.drones[skill]
        self.scenery.local(("drone", skill), "npc309_4" if skill == self.BOOST else "npc309_5", spot, until - self.now, level, self.session.yaw)

    def reach(self, skill):
        """How far a drone helps."""
        return self.n("a1_07" if skill == self.BOOST else "a1_11") * (1 + self.n("t6_02") * (self.drone(skill) > 2))

    @property
    def pace(self):
        return self.n("p2_01") * self.many("wind")

    def support_all(self):
        """What the drones do for the others, and the second trait for everybody. OURS: for her they work wherever she is."""
        for skill in (self.BOOST, self.HEAL):
            if not self.drone(skill):
                continue
            if math.dist(self.drones[skill][3], self.session.position) > self.n("a1_20"):  # it flies back to her
                self.skills.refund(skill, (self.drones[skill][1] - self.now) / self.n("a1_03"))
                del self.drones[skill]
                self.scenery.gone(("drone", skill))
                continue
            for one in self.party(self.reach(skill), self.drones[skill][3]):
                if one is self.traits:
                    if self.trait(2):
                        self.stack("wind", self.n("p2_02"))
                    continue
                if self.trait(2):
                    one.favor("wind", self.n("p2_02"), pace=self.n("p2_01"))
                if skill == self.BOOST:
                    one.favor("boost", self.n("a1_10"), harm=self.always(None))
                else:
                    one.favor("drone", 1.2, mend=self.mending)

    @property
    def mending(self):
        level = self.drone(self.HEAL)
        return self.leveled("a1_12" if level == 1 else "a1_13") * (1.5 if level > 2 else 1.0) * self.better if level else 0.0

    def always(self, monster):
        level = self.drone(self.BOOST)
        return (self.n("a1_08" if level == 1 else "a1_09") * (1.5 if level > 2 else 1.0) * self.better) if level else 0.0  # OURS: the third level

    def volley(self, spot):
        """All drones and her prosthetic."""
        idle = 2 - sum(self.drone(one) > 0 for one in (self.BOOST, self.HEAL))
        self.blast(spot, self.n("a2_04"), self.leveled("a2_05") + self.leveled("a2_17") * idle / 2, self.SALVO, self.SALVO)
        self.support(spot)

    def support(self, spot):
        """What the drones do when she fires a volley."""
        for skill in (self.BOOST, self.HEAL):
            if self.drone(skill):
                for monster in self.blast(spot, self.n("a2_04"), self.leveled("a2_05"), skill, self.SALVO):
                    if skill == self.BOOST:
                        self.stack("residue", self.n("a2_07"), int(self.n("a2_11")), monster)
        if self.drone(self.HEAL):
            self.stack("recovery", self.n("a2_09"), int(self.n("a2_13")))

    def landed(self, monster, skill, spell, base):
        if self.place(skill):
            self.data(monster)
        if skill == self.SALVO and base:
            self.hold(monster, self.n("a2_06"))
            if self.spot(monster) and self.once("support", skill):
                self.support(tuple(self.spot(monster)))

    def data(self, monster):
        self.aim = monster
        self.stack("analysis", self.n("b1_02"), who=monster)

    def struck(self, monster, weapon, weak, amount, pellets):
        self.data(monster)
        if self.many("salvo") and self.cooled("volley", 0.4):
            if self.step >= 4 and kind_of(weapon) == LINEAR:
                self.refill(1e-6)
            self.take("salvo")
            self.volley(tuple(self.spot(monster)))
        if self.talent(6) and self.cooled("directed", self.n("a1_14")):
            for skill in (self.BOOST, self.HEAL):
                if self.drone(skill) >= 3:
                    self.deal(monster, amount * self.n("t6_03"), skill)

    def killed(self, monster, how):
        if self.take("analysis", monster):
            self.gain(self.n("b1_09"))

    def second(self):
        self.heal(self.mending)
        self.support_all()
        if self.many("recovery"):
            self.heal(self.leveled("a2_12") * self.many("recovery"))
        if self.stormy:
            self.heal(self.leveled("s1_08"))
        for what, monster in list(self.stacks):
            if what == "residue" and self.many(what, monster):
                self.strike(monster, self.leveled("a2_10") * self.many(what, monster), self.SALVO, self.SALVO)
        if self.talent(2) and any(what == "analysis" and self.many(what, who) for what, who in list(self.stacks)) and self.cooled("data", self.n("t2_03")):
            self.gain(self.n("t2_04"))
        needs = self.n("t4_01" if self.talent(4) else "b1_05")
        if self.energy >= needs and any(self.drone(one) for one in (self.BOOST, self.HEAL)):  # OURS: at once, without going to the drone
            self.gain(-needs)
            self.session.rewards.lay(rewards.HEAVY_AMMO, self.session.position)

    def tick(self, now):
        slot = (self.skills.known.get("Slot_slotData") or {}).get(abilities.info(self.BOOST).get("FireType"))
        if slot and self.skills.energy(slot["fireType"]) >= slot["maxEnergy"]:
            self.stack("full", 0.3)
        target = self.aim if self.session.monsters.get(self.aim, 0) > 0 else None
        for skill, one in self.drones.items():
            if one[1] > now >= one[2]:
                one[2] = now + self.n("a1_14") * (self.n("s1_09") if self.stormy else 1.0)
                for monster in [target] if target else self.near(self.session.position, self.n("a1_15"), most=1):
                    self.minion(monster, self.leveled("a1_17" if one[0] == 1 else "a1_18"), skill, self.BOOST)
        if self.stormy and now >= self.storm[1]:
            self.storm[1] = now + self.n("s1_05")
            for monster in [target] if target else self.near(self.session.position, self.n("s1_04"), most=1):
                self.minion(monster, self.leveled("s1_07") * self.n("s1_06"), self.STORM, self.STORM)
        super().tick(now)


@kit("h310")
class Umeko(Kit):
    """Shadow Energy and the stacks of Shadow's Curse."""
    SHURIKEN, VOIDSTEP, SINGULARITY, SHADOW, WEAKNESS, LIGHT = 737, 217, 481, 734, 745, 782
    TEARS = 428, 463  # what the Singularity costs besides

    def begin(self):
        self.reached = set()  # whom this throw has hit
        self.torn = 0
        self.spite = set()  # who has Spite Entanglement
        self.heavy = False  # whether this throw is the one of the sixth talent
        self.lights = []  # until when each Redeeming Light heals

    def cast(self, skill, place):
        if skill == self.SHURIKEN:
            self.reached = set()
            self.heavy = self.talent(6) and self.cooled("heavy", self.n("t6_01"))
        elif place == SUPER:
            self.reached = set()

    def curse(self, monster, more, most, seconds):
        before = self.many("curse", monster)
        count = self.stack("curse", max(seconds, self.left("curse", monster)), max(most, before), monster, more)
        self.traits.marks[monster] = max(self.traits.marks.get(monster, NEVER), self.now + seconds)
        self.hold(monster, seconds if count >= self.n("a1_14") else 0.0)
        if before < 3 <= count:
            if self.step >= 4:
                self.spite.add(monster)
            if self.talent(2):
                self.stack("next", 30.0)
        return count

    def cursed(self, skip=()):
        return [who for what, who in list(self.stacks) if what == "curse" and who not in skip and self.many(what, who)]

    def landed(self, monster, skill, spell, base):
        if skill == self.SHURIKEN:
            if base and self.many("curse", monster) >= self.n("a1_06"):
                spot = self.spot(monster)
                for one in self.cursed((monster,)):
                    if math.dist(self.spot(one) or (math.inf,) * 3, spot) <= self.n("a1_07"):
                        self.strike(one, self.leveled("a1_08"), skill, skill)
            self.curse(monster, int(self.n("t6_03")) if self.heavy else int(self.n("a1_03")), int(self.n("a1_11")), self.n("a1_04"))
            if monster not in self.reached:
                self.reached.add(monster)
                if self.trait(1) and len(self.reached) in (self.n("p1_01"), self.n("p1_03")):
                    self.shadow(self.n("p1_02"))
        elif skill == self.SINGULARITY:
            if self.spot(monster) and self.once("wraith", skill):
                self.scenery.summon("wraith", "npc310_s", self.spot(monster), 6.0, yaw=self.session.yaw)
            self.reached.add(monster)
            self.curse(monster, int(self.n("s1_03")), int(self.n("s1_03")), self.n("s1_04"))

    def ability(self, monster, skill, spell):
        return 1 + min(self.n("s1_09"), len(self.reached) * self.n("s1_08")) if spell in self.TEARS else 1.0

    def shadow(self, more):
        """More Shadow Energy. A full one is another shuriken."""
        spare = self.gain(more * (1 + self.n("b1_05") * (self.now - self.traits.stepped < self.n("a2_03"))))
        if self.energy >= self.full():
            kind = abilities.info(self.SHURIKEN).get("FireType")
            slot = (self.skills.known.get("Slot_slotData") or {}).get(kind)
            if slot and self.skills.energy(kind) < slot["maxEnergy"]:
                self.amounts[self.SHADOW] = 0.0
                self.skills.refund(self.SHURIKEN, self.n("b1_04"))
            elif spare:
                self.skills.refund(self.VOIDSTEP, min(self.n("b1_07"), spare * self.n("b1_06")))

    def struck(self, monster, weapon, weak, amount, pellets):
        self.shadow(amount * self.n("b1_01") * (self.n("b1_08") if kind_of(weapon) == SCOUT else 1.0))
        self.strengthen()
        if monster in self.spite:
            self.spite.discard(monster)
            for one in self.cursed():
                if math.dist(self.spot(one) or (math.inf,) * 3, self.spot(monster)) <= self.n("g1_05"):
                    self.deal(one, amount * self.n("g1_06"), self.WEAKNESS)
        if self.take("next"):
            for one in self.near(self.spot(monster), 20.0, (monster,), 1):
                self.curse(one, int(self.n("t2_03")), int(self.n("a1_11")), self.n("t2_04"))

    def strengthen(self):
        """Void Healing gets better with each hit. OURS: how fast."""
        if self.traits.array and self.cooled("healing", 0.5):
            best = self.leveled("a2_04") * self.n("a2_06")
            self.traits.array[2] = min(best, self.traits.array[2] + self.leveled("a2_04") * 0.5)

    def shot(self, monster, weapon, weak):
        return self.n("t2_02") * self.many("next")

    def always(self, monster):
        return self.many("curse", monster) * self.n("a1_10")

    def killed(self, monster, how):
        self.spite.discard(monster)
        if self.take("curse", monster, 9):
            self.shadow(self.n("b1_02"))
            if self.trait(3) and self.tier(monster) >= weaponry.ELITE:
                count = int(self.n("t5_01" if self.talent(5) else "p3_01"))
                self.lights += [self.now + self.n("p3_04")] * count

    def second(self):
        self.lights = [until for until in self.lights if until > self.now - 0.5]
        self.heal(len(self.lights) * self.leveled("p3_03") * (1 + self.n("t5_02") * self.talent(5)))
        if self.traits.array:
            left = max(1.2, self.traits.array[1] - self.now)
            for one in self.allies(self.n("a2_02")):
                one.favor("array", 1.2, mend=self.traits.array[2] * self.n("a2_13"))
                if self.trait(2):
                    one.favor("step", left, pace=self.n("a2_10"))

    @property
    def pace(self):
        return self.n("a2_10") * bool(self.traits.array)

    @property
    def reloads(self):
        return 0.4 * bool(self.traits.array)  # OURS: how much; the text only says that it is faster


@kit("h312")
class Efrideet(Kit):
    """Competitive Advantage, Competition and Electrostatic Energy."""
    COMPETITION, JAVELIN, STORM, EDGE, BURST = 837, 855, 857, 838, 841
    SHOT, THROW, LOST, FADES = 8.0, 20.0, 150.0, 2.0  # OURS: Competitive Advantage for a shot and a javelin; for a hit that costs everything; per second
    LANDS = 478, 476

    def begin(self):
        self.score = 0.0
        self.playing = NEVER  # until when Competition lasts
        self.pinned = {}  # enemy -> [until when, Electrostatic Energy]
        self.free = 0.0  # that of the second talent
        self.field = [None, NEVER]

    @property
    def plays(self):
        return self.playing > self.now

    @property
    def pace(self):
        return self.n("a1_04") * self.plays

    @property
    def rate(self):
        return self.n("a1_03") * self.plays

    def point(self, more):
        had = self.score
        self.score = min(self.n("t5_02" if self.talent(5) else "a1_08"), self.score + more)
        if self.trait(3):
            self.skills.refund(self.JAVELIN, (self.score - had) * self.n("p3_01"))

    def cast(self, skill, place):
        if skill == self.COMPETITION:
            self.playing, self.score = self.now + self.n("a1_02"), 0.0
            self.point(self.n("a1_05"))
            self.free = self.n("t2_01") if self.talent(2) else 0.0
            self.later(self.n("a1_02"), self.ends)
            if self.trait(2):
                for slot in ("kinetic", "energy"):
                    self.refill(1e-6, [slot], self.n("p2_02"))
        elif skill == self.STORM:
            self.put_up(skill, lambda spot, yaw: self.storm(spot) if spot else None, 6.0)

    def ends(self):
        if not self.plays and self.score:
            if self.trait(3):
                self.skills.refund(self.JAVELIN, self.score * 2 * self.n("p3_01"))
            self.score = 0.0

    def landed(self, monster, skill, spell, base):
        spot = self.spot(monster)
        if skill == self.JAVELIN and base:
            seconds = self.n("t4_02" if self.talent(4) else "a2_04")
            first = self.once("hit", skill)
            if first:
                self.gain(self.THROW)
            self.pin(monster, seconds)
            if first and spot:  # the Phantom Javelins look for others
                for one in self.near(spot, 15.0, (monster,), self.trait(1) + self.talent(6)):
                    self.strike(one, self.leveled("a2_02") * self.n("p1_01"), skill, skill)
                    if self.session.monsters.get(one, 0) > 0:
                        self.pin(one, seconds)
        elif self.place(skill) == SUPER and base and spot:
            self.storm(tuple(spot))

    def storm(self, spot):
        """The field of lightning where the javelin of her Super has come down."""
        if self.once("storm", self.STORM):
            self.field = [spot, self.now + self.n("s1_10")]
            self.every(1 / self.n("s1_05"), self.n("s1_10"), self.lightning)
            self.scenery.summon("tree", "npc312a2", spot, self.n("s1_10"), 9)
            self.scenery.effect("storm", "e312a2_area", spot, self.n("s1_10"))

    def pin(self, monster, seconds):
        self.pinned[monster] = [self.now + seconds, self.n("g1_01")]
        self.hold(monster, seconds)

    def lightning(self):
        found = self.near(self.field[0], self.n("s1_04"))
        if found:
            monster = found[int(self.now * 1000) % len(found)]
            self.strike(monster, self.leveled("s1_06"), self.STORM, self.STORM)
            self.stack("storm", max(0.1, self.field[1] - self.now), who=monster)
            self.hold(monster, self.n("s1_07"))

    def struck(self, monster, weapon, weak, amount, pellets):
        kind = kind_of(weapon)
        if self.plays:
            self.gain(self.SHOT)
            self.point(self.n("a1_06" if kind == HAND_CANNON else "a1_07") * (2 if weak else 1))
        until, energy = self.pinned.get(monster, (NEVER, 0.0))
        if not self.step or kind not in (HAND_CANNON, SNIPER):
            return
        if until > self.now and energy >= 1 and self.cooled("burst", self.n("g1_05")):
            used = min(energy, self.n("g1_02" if kind == HAND_CANNON else "g1_03"))
            self.pinned[monster][1] -= used
            self.burst(monster, used, weak)
        elif self.plays and self.free >= self.n("t2_02") and self.cooled("burst", self.n("g1_05")):
            self.free -= self.n("t2_02")
            self.burst(monster, self.n("t2_02"), weak)

    def burst(self, monster, used, weak):
        names = ("", "g1_09", "g1_10", "g1_10", "g1_11") if weak else ("", "g1_06", "g1_07", "g1_07", "g1_08")
        amount = used * self.leveled("g1_04") * (1 + self.steps(*names) + self.n("t4_01") * self.talent(4))
        spot = self.spot(monster)
        self.strike(monster, amount, self.BURST)
        if self.step >= 4 and spot:
            others = self.near(spot, self.n("g1_12"), (monster,))
            for one in others[:1]:
                self.strike(one, amount * self.n("g1_13"), self.BURST)
            for one in [one for one in others if self.pinned.get(one, (NEVER,))[0] > self.now][:1]:  # the other javelin
                self.strike(one, amount, self.BURST)
                self.strike(monster, amount * self.n("g1_13"), self.BURST)

    def always(self, monster):
        low, high = self.n("b1_01"), self.n("t5_01" if self.talent(5) else "b1_02")
        return ((low + (high - low) * self.share()) if self.energy else 0.0) + self.n("s1_08") * self.many("storm", monster)

    def absorb(self, damage):
        """Each point of Competition takes a part of a hit."""
        most = self.fight.full["hp"] + self.fight.full["shield"]
        if self.plays and self.score >= 1 and damage > 0:
            used = min(int(self.score), math.ceil(damage / max(1.0, most * self.n("a1_10"))))
            self.score -= used
            if self.score < 1:
                self.playing = NEVER
            return max(0.0, damage - used * most * self.n("a1_10"))
        return damage

    def wounded(self, monster, share):
        before = self.energy
        self.gain(-self.LOST * share)
        self.heal(before - self.energy)  # OURS: a point is one health

    def second(self):
        if self.share() > self.n("b1_03") and not self.plays:
            self.amounts[self.EDGE] = max(self.n("b1_03") * self.full(), self.energy - self.FADES)

    def killed(self, monster, how):
        self.pinned.pop(monster, None)
