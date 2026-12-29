"""The kits (kits.py) of both Kabrs, Jolder, Xuan Wei, Maru, Finnala and Cassian."""
import math

import gifts
import weaponry
from kits import (AUTO, BLADE, GRENADES, LIGHT_GRENADES, LINEAR, NEVER, ONE, PASS, RIFT, SCOUT, SIGNATURES, SMG, SUPER, TWO, Kit, kind_of, kit)


class Walls(Kit):
    """Somebody with barriers of his own."""
    def begin(self):
        self.walls = []  # [where, until when, Drifting Energy, when a shot takes some again], the oldest first

    def wall(self, metres, seconds, most=1, energy=0):
        """A new one takes the place of the oldest."""
        self.walls = [*self.walls, [self.before(metres), self.now + seconds, energy, NEVER]][-most:]

    def through(self):
        """The barriers that a shot of his goes through. OURS: those near him."""
        return [wall for wall in self.walls if math.dist(wall[0], self.session.position) <= PASS]

    def touching(self, reach=RIFT):
        """The enemies at one of them."""
        return {monster for wall in self.walls for monster in self.near(wall[0], reach)}

    def tick(self, now):
        self.walls = [wall for wall in self.walls if wall[1] > now]
        super().tick(now)

    def recover(self):
        """Recovery: his health and shield begin to come back at once."""
        if self.cooled("recovery", 1.0):
            self.fight.hurt = min(self.fight.hurt, self.now - 60.0)


@kit("h202")
class Kabr(Walls):
    BARRIER, SHIELD, BEAM, CHAIN = 1774, 1779, 1788, 1805
    BLINDS = {1103: "a2_04", 1135: "s1_04", 1405: "s1_04"}

    def cast(self, skill, place):
        if skill == self.BARRIER:
            self.wall(2.0, self.n("p3_01" if self.trait(3) else "a1_03"))
            self.every(self.n("a1_05"), self.n("p3_01" if self.trait(3) else "a1_03"), self.touch)
            if self.talent(6):  # the flash, and once more when it is over
                self.flash()
                self.later(self.n("p3_01" if self.trait(3) else "a1_03"), self.flash)

    def flash(self):
        near = self.near(self.session.position, self.n("t3_01"))
        for monster in self.near(self.session.position, self.n("t3_03")):
            self.blind(monster, self.n("t3_02" if monster in near else "t3_04"))

    def blind(self, monster, seconds):
        self.stack("blind", seconds, who=monster)
        self.hold(monster, seconds)
        self.recover()

    def touch(self):
        for monster in self.touching():
            self.strike(monster, self.leveled("a1_04"), self.BARRIER, self.BARRIER)
            if self.trait(1):
                self.blind(monster, self.n("p1_01"))

    def landed(self, monster, skill, spell, base):
        if spell in self.BLINDS:
            self.blind(monster, self.n(self.BLINDS[spell]))
        if self.place(skill) == SUPER and self.trait(2) and base and self.spot(monster) and self.cooled("zone", 0.1):
            center = tuple(self.spot(monster))

            def zone():
                for one in self.blast(center, self.n("p2_05"), self.leveled("p2_03"), self.BEAM, self.BEAM):
                    self.blind(one, self.n("p2_04"))
            self.every(self.n("p2_02"), self.n("p2_01"), zone)

    def struck(self, monster, weapon, weak, amount, pellets):
        if self.step and self.through() and self.cooled("chain", self.steps("g1_07", "g1_03", "g1_04", "g1_04", "g1_05")):
            for one in [monster, *self.near(self.spot(monster), 10.0, (monster,), int(self.n("g1_02")) - 1)]:
                more = self.n("g1_06") * (self.step >= 4 and self.many("blind", one) > 0)
                self.deal(one, amount * (self.n("g1_01") + more), self.CHAIN)


@kit("h204")
class Jolder(Kit):
    """Rage and Retribution."""
    SLAM, THROW, BUBBLE, RAGE, RETRIBUTION = 1811, 228, 229, 226, 2895
    HIT = 4.0  # OURS: Rage for each hit; the text only says that it is 6 from somebody whom she has taunted

    def begin(self):
        self.starlight, self.thrown = 0, 0  # its stacks; the number of the throw
        self.bubble = [None, NEVER, 0.0]  # where the Barrier of Starlight is, until when, what it still catches
        self.hits = 0
        self.strength = True  # whether the next throw can get Starlight's Strength
        self.attacked = NEVER

    @property
    def most(self):
        return int(self.steps("g1_02", "g1_06", "g1_07", "g1_07", "g1_08") + self.n("t3_12") * self.talent(4))

    @property
    def inside(self):
        return self.bubble[1] > self.now and math.dist(self.bubble[0], self.session.position) <= 4.5

    def cast(self, skill, place):
        if skill == self.SLAM:
            share, seconds = self.share(), self.n("a2_04")
            each = (self.leveled("p1_02") + self.leveled("p1_03") * share) * (1 + self.n("t5_11") * self.talent(3))
            self.amounts[self.RAGE] = 0.0

            def mend():
                spare = self.heal(each)
                if self.session.overshield.now:
                    self.session.overshield.add(spare, self.n("a1_09"))
            self.every(1.0, seconds, mend)
            if self.trait(1):
                for one in (self.THROW, self.SLAM):
                    self.skills.refund(one, self.n("p1_04") * share)
            if self.talent(1) and share > self.n("t3_01"):  # Indomitable
                self.stack("indomitable", self.n("t3_02"))
                if self.step:
                    self.stack("retribution", self.n("g1_01"), self.most, more=self.most)
                slots = [slot for slot, held in self.session.ammo.items() if kind_of(held[1]) == SMG and slot == self.session.slot]
                self.refill(slots=slots) if slots else None
        elif skill == self.THROW:
            self.starlight, self.thrown = 0, self.casts[skill]
            self.later(self.n("a1_05"), lambda number=self.thrown: self.back(number))
        elif place == SUPER:
            self.bubble = [tuple(self.session.position), self.now + self.n("s1_03"), self.leveled("s1_02")]

    def back(self, number):
        """The shield is with her again. OURS: that she always recalls it."""
        if number != self.thrown:
            return
        if self.starlight:
            self.session.overshield.add(self.starlight * self.leveled("a1_06"), self.n("a1_09"))
            self.gain(self.starlight * self.n("a1_07") * 100)
            if self.talent(2):
                self.skills.refund(self.THROW, self.n("t5_02"))
            if self.talent(6) and self.starlight >= self.n("a1_03") and self.strength:
                self.skills.refund(self.THROW, 1.0)
                self.strength = False
            else:
                self.strength = True
        self.starlight = 0

    def ability(self, monster, skill, spell):
        return 1 + self.starlight * self.n("a1_04") if skill == self.THROW else 1.0

    def landed(self, monster, skill, spell, base):
        if skill == self.THROW and base:
            tier = self.tier(monster)
            self.starlight += int(self.n("a1_12" if tier < weaponry.ELITE else "a1_13" if tier == weaponry.ELITE else "a1_14"))
            self.hold(monster, 1.0)
        elif skill == self.SLAM:
            self.stack("suppressed", self.n("p1_01"), who=monster)

    def struck(self, monster, weapon, weak, amount, pellets):
        if self.many("retribution"):
            self.hits += (0.5 if self.many("indomitable") else 1.0) / (self.n("g1_04") if kind_of(weapon) == BLADE else self.n("g1_05"))
            if self.hits >= 1:
                self.hits -= 1
                self.take("retribution")
        if self.inside and kind_of(weapon) == SMG:
            self.refill()

    def shot(self, monster, weapon, weak):
        return self.many("retribution") * self.n("g1_03") if self.step else 0.0

    def always(self, monster):
        return self.n("s1_07") if self.inside or self.many("lit") else 0.0

    def attack(self, monster):
        """An enemy attacks her or her barrier."""
        self.attacked = self.now
        taunted = self.many("suppressed", monster)
        self.gain(self.n("a2_05") if taunted else self.HIT)
        if self.step:
            self.stack("retribution", self.n("g1_01"), self.most, more=int(self.n("g1_09")) if taunted and self.step >= 4 else 1)

    def absorb(self, damage):
        if self.inside and self.bubble[2] > 0:
            caught = min(damage, self.bubble[2])
            self.bubble[2] -= caught
            if self.bubble[2] <= 0:
                self.bubble[1] = self.now
            return damage - caught
        return damage

    def wounded(self, monster, share):
        self.attack(monster)

    def second(self):
        if self.inside and self.now - self.attacked >= 2.0:
            self.session.overshield.add(self.leveled("s1_04"), self.n("s1_05"))
        if not self.fighting:
            self.gain(-10.0)  # OURS: how fast it fades

    def tick(self, now):
        if self.many("indomitable") and self.many("retribution"):  # its time stands still
            self.prolong("retribution", 0.1, most=self.n("g1_01"))
        if self.inside:
            self.stack("lit", self.n("s1_05"))
        super().tick(now)


@kit("h205")
class Xuan(Kit):
    """Aftermath and Mighty Instinct."""
    TETHER, FIST, SUPERS, AFTERMATH, INSTINCT = 2525, 2522, 2540, 2979, 2568

    def begin(self):
        self.instincts = []  # [until when, what he has dealt since it began], one after the other

    def after(self, monster, stacks, amount=0.0):
        """An Aftermath Explosion."""
        found = self.near(self.spot(monster), self.n("b1_06"))
        more = 1 + min(self.n("p3_02"), len(found) * self.n("p3_01")) * (self.step >= 4)
        for one in found:
            self.strike(one, self.leveled(("b1_03", "b1_04", "b1_05")[min(3, stacks) - 1]) * more, self.AFTERMATH)

    def cast(self, skill, place):
        if self.trait(1) and (place in SIGNATURES or place == SUPER) and len(self.instincts) < self.n("p2_03"):
            begins = max([self.now, *[one[0] for one in self.instincts]])
            self.instincts.append([begins + self.n("p2_01"), 0.0])
        if skill == self.FIST and self.talent(6):
            self.stack("momentum", 60.0)

    def landed(self, monster, skill, spell, base):
        if self.place(skill) and self.cooled(("mark", monster, skill), 0.3):
            fixed = skill == self.TETHER and self.tier(monster) > weaponry.ELITE
            self.stack("aftermath", self.n("b1_01"), int(self.n("b1_02")), monster, int(self.n("a2_06")) if fixed else 1)
            if fixed:
                for n in range(int(self.n("a2_06"))):
                    self.later(0.2 * n, lambda: self.strike(monster, self.leveled("a2_05"), skill, skill))
        if skill == self.TETHER:
            for one in [monster, *(self.near(self.spot(monster), self.n("a2_03"), (monster,), int(self.n("a2_04"))) if self.trait(2) else [])]:
                self.hold(one, self.n("a2_02"))

    def struck(self, monster, weapon, weak, amount, pellets):
        if self.take("momentum"):
            self.blast(self.spot(monster), self.n("t6_02"), self.leveled("a1_02"), self.FIST, self.FIST)
        if self.step and (stacks := self.many("aftermath", monster)) and self.cooled("aftermath", self.n("g1_05")):
            self.take("aftermath", monster)
            self.deal(monster, amount * self.steps("g1_01", "g1_02", "g1_03", "g1_03", "g1_04"), self.AFTERMATH)
            self.after(monster, stacks)

    def killed(self, monster, how):
        if stacks := self.take("aftermath", monster, 9):
            if self.trait(3):
                self.skills.refund(self.TETHER, self.n("p3_03") / max(1.0, self.n("a2_99")))
            if self.talent(2) and isinstance(how, int) and self.place(how) == SUPER:
                self.heal(self.leveled("t2_02"))
            self.after(monster, stacks)

    def dealt(self, monster, amount, how):
        if self.instincts:
            self.instincts[0][1] += amount

    @property
    def guard(self):
        return self.n("p2_02") * bool(self.instincts)

    def tick(self, now):
        while self.instincts and self.instincts[0][0] <= now:
            self.heal(self.instincts.pop(0)[1] * self.n("p1_01"))
        super().tick(now)


@kit("h206")
class Maru(Kit):
    """Resonance."""
    ENGULF, CANNON, VOLLEY, RESONANCE, SPLIT = 1638, 1632, 1640, 1643, 1644
    HIT, LOST, HOLDS = 6.0, 60.0, 5.0  # OURS: Resonance for a hit with an ability; what a hit costs that takes everything; seconds that she holds the barrier

    def begin(self):
        self.engulfs = NEVER  # until when the barrier is there

    def cast(self, skill, place):
        if skill == self.ENGULF:
            self.engulfs = NEVER if self.engulfs > self.now else self.now + self.HOLDS
            if self.engulfs > self.now:
                self.every(0.5, self.HOLDS, self.touch)

    def touch(self):
        if self.engulfs > self.now:
            for monster in self.near(self.before(1.5), RIFT):
                self.strike(monster, self.leveled("a1_05"), self.ENGULF, self.ENGULF)

    def ability(self, monster, skill, spell):
        if self.place(skill) == SUPER:
            return 1 + self.share() * self.n("t4_01" if self.talent(4) else "s1_04")
        return 1 + self.share() * self.n("a2_04") if skill == self.CANNON else 1.0

    def landed(self, monster, skill, spell, base):
        if self.place(skill) and base:
            self.gain(self.HIT)
            if skill == self.CANNON:
                self.hold(monster, self.n("a2_08"))

    def struck(self, monster, weapon, weak, amount, pellets):
        if self.talent(2) and self.cooled("engulf", 0.1):
            self.skills.refund(self.ENGULF, self.n("t3_01" if kind_of(weapon) == LIGHT_GRENADES else "t3_02"))
        if self.step and self.share() >= 0.5 and self.cooled("split", 0.1):
            more = 1 + self.steps("", "g1_02", "g1_03", "g1_03", "g1_04")
            for one in self.near(self.spot(monster), self.n("g1_08")):
                row = self.many("row", one) if self.step >= 4 else 0
                self.strike(one, 3 * self.leveled("g1_01") * (more + min(self.n("g1_06"), row * self.n("g1_05"))), self.SPLIT)
                self.stack("row", self.n("g1_07"), 9, one)

    def absorb(self, damage):
        if self.engulfs <= self.now:
            return damage
        better = 1 + self.n("t6_01") * self.share() * self.talent(6)
        self.session.overshield.add(damage * self.n("a1_02") * better, self.n("a1_03") + (self.n("a1_04") - self.n("a1_03")) * self.share())
        self.gain(self.HIT)
        if self.trait(1):  # OURS: a hit as hard as her whole health fills it
            self.skills.refund(self.CANNON, self.n("p1_01") * better * damage / max(1.0, sum(self.fight.full.values())))
        return 0.0

    def wounded(self, monster, share):
        self.gain(-(self.LOST * share + 2.0) * (0.5 + self.share()))


@kit("h207")
class Finnala(Walls):
    """Scorched, Firesprites and Ember."""
    WALL, SLASH, SPIN, SPRITE, SCORCHED = 2133, 2147, 2151, 2130, 286

    def begin(self):
        super().begin()
        self.sprites = []  # [where, until when]
        self.burning = {}  # enemy -> [stacks, until when, when it hurts again]
        self.ember = []  # [until when each stack is there, when it heals again]

    @property
    def each(self):
        return self.leveled("b1_01") * (self.steps("", "g2_01", "g3_01", "g3_01", "g5_01") or 1.0)

    def scorch(self, monster, stacks=1, shot=False):
        most = int(self.n("t4_04" if self.talent(4) else "b1_04"))
        had = self.burning.get(monster, [0, 0.0, self.now + self.n("b1_02")])
        now = self.burning[monster] = [min(most, had[0] + stacks), self.now + self.n("b1_03"), had[2]]
        if self.trait(2):
            self.hold(monster, 1.0)  # OURS: Suppression for all the time would be too much
        if shot and self.talent(6) and now[0] >= most and self.cooled("pyre", 0.7):
            rest = self.ends(monster)
            self.blast(self.spot(monster), 4.0, rest * self.n("t6_05"), self.SCORCHED)

    def ends(self, monster):
        """What it would still have cost comes at once."""
        stacks, until, again = self.burning.pop(monster, (0, 0.0, 0.0))
        rest = stacks * self.each * max(0, math.floor((until - again) / self.n("b1_02")) + 1) if stacks else 0.0
        self.strike(monster, rest, self.SCORCHED)
        return rest

    def cast(self, skill, place):
        if skill == self.WALL:
            self.wall(0.0, self.n("a1_02"))
        if place == SUPER:
            self.stack("spin", 20.0)

    def landed(self, monster, skill, spell, base):
        if self.place(skill) == SUPER and base:
            self.scorch(monster, int(self.n("s1_07")))
        elif skill == self.SLASH and base:
            if monster in self.burning and self.talent(1) and self.stack(("feast", self.casts[skill]), 10.0, 9) <= self.n("t5_03"):
                self.heal(self.leveled("t5_01"))
                self.sprite(monster, int(self.n("t5_02")))
            if monster in self.burning:
                self.ends(monster)
            if self.talent(2):
                self.scorch(monster, int(self.n("t2_02")))

    def struck(self, monster, weapon, weak, amount, pellets):
        if not self.walls or not self.step:
            return
        self.scorch(monster, int(self.n("b1_09")), True)
        kind = kind_of(weapon)
        if self.step >= 4 and (kind == AUTO and self.cooled("auto", self.n("p2_02")) or kind == BLADE):
            center = self.spot(monster) if kind == AUTO else self.session.position
            for one in self.blast(center, self.n("p2_04" if kind == AUTO else "p2_06"), self.leveled("p2_01"), self.SCORCHED):
                if self.session.monsters.get(one, 0) > 0:
                    self.scorch(one, int(self.n("p2_05")), True)

    def sprite(self, monster, count=1):
        if spot := self.spot(monster):
            self.sprites = [*self.sprites, *[[tuple(spot), self.now + 15.0]] * count][-12:]

    def killed(self, monster, how):
        if self.burning.pop(monster, None):
            self.sprite(monster, int(self.n("g1_02")))

    @property
    def guard(self):
        behind = any(math.dist(wall[0], self.session.position) <= self.n("a1_04") for wall in self.walls)
        return self.n("p3_01") * len(self.ember) * self.trait(3) + self.n("a1_03") * behind

    def tick(self, now):
        for monster, one in list(self.burning.items()):
            while one[2] <= min(now, one[1]) and monster in self.burning:
                one[2] += self.n("b1_02")
                self.strike(monster, one[0] * self.each, self.SCORCHED)
            if now >= one[1] and self.burning.get(monster) is one:
                del self.burning[monster]
        for monster in self.touching(self.n("a1_04") + 0.5) if self.walls else ():
            if self.cooled(("wall", monster), 2.0):
                self.scorch(monster, 2)
        here = [one for one in self.sprites if math.dist(one[0], self.session.position) <= PASS]
        self.sprites = [one for one in self.sprites if one not in here and one[1] > now]
        for _ in here:
            seconds = self.n("t5_06" if self.talent(5) else "b1_07")
            self.ember = [now + seconds] * min(int(self.n("b1_08")), len(self.ember) + 1)
        self.ember = [until for until in self.ember if until > now]
        if self.ember and self.cooled("ember", self.n("b1_06")):
            self.heal(len(self.ember) * self.leveled("b1_05"))
        super().tick(now)


@kit("h210")
class Cassian(Walls):
    """Sacred Flames, Judgment and Silver Bullets."""
    WALL, PURIFY, VERDICT, FLAME, SILVER = 1146, 1147, 1148, 1131, 1132
    AGAIN, LASTS = 1161, 6.0  # another Solar Wall for a Sacred Flame
    NEAR, FULL = 10.0, 15
    HAMMER = 664

    def begin(self):
        super().begin()
        self.flames = []  # [where, until when, whether Solar Purify has touched it]
        self.judged = {}  # enemy -> [stages, until when]
        self.bullets = 3.0
        self.touched = set()

    @property
    def bright(self):
        """Whether he is near one."""
        return any(math.dist(one[0], self.session.position) <= self.NEAR for one in self.flames)

    def flame(self, spot):
        most = int(self.n("n1_01")) if self.talent(1) else 3
        self.flames = [*self.flames, [tuple(spot), self.now + 10.0, False]][-most:]

    def stages(self, monster):
        count, until = self.judged.get(monster, (0, NEVER))
        return count if until > self.now else 0

    def judge(self, monster, more=1):
        self.judged[monster] = [min(self.FULL, self.stages(monster) + more), self.now + self.n("a1_03")]

    def burst(self, spot, amount, skip=(), radius=4.0):
        """A Flame Burst: 10% of the weapon and a number of its own."""
        found = self.near(spot, radius, skip)
        for monster in found:
            more = 1 + self.n("n2_01") * self.stages(monster) * self.talent(2)
            self.deal(monster, (amount * self.n("g1_03") + self.leveled("g1_05") * self.power(monster)) * more, self.SILVER)
        return found

    def cast(self, skill, place):
        if skill == self.WALL:
            self.wall(4.0, self.LASTS)
            self.touched = set()
            self.later(self.LASTS, self.over)
        elif skill == self.AGAIN:
            self.withdraw(self.WALL)
            if self.flames:
                self.flames.remove(min(self.flames, key=lambda one: math.dist(one[0], self.session.position)))
            self.wall(0.0, self.LASTS / 2)
            self.touched = set()
        elif skill == self.PURIFY:
            if math.isfinite(self.now):
                self.purify()

    def over(self):
        """The first trait: the Solar Wall has ended."""
        if self.trait(1) and self.bright and not self.skills.form:
            self.offer(self.WALL, self.AGAIN, 3.0)

    def purify(self):
        """Each flame that it touches releases another one."""
        here, reached = [tuple(self.session.position)], []
        while here:
            center = here.pop()
            for one in self.flames:
                if not one[2] and math.dist(one[0], center) <= 5.0:
                    one[2] = True
                    here.append(one[0])
                    reached.append(one[0])
        for center in reached:
            if math.dist(center, self.session.position) <= 5.0:
                self.heal(self.leveled("a2_02"))
            if self.trait(3):
                for monster in self.burst(center, 0.0):
                    self.judge(monster, max(1, self.stages(monster)) if self.talent(6) else 1)

    def landed(self, monster, skill, spell, base):
        if spell == self.HAMMER:
            if self.spot(monster) and self.cooled("hammer", 0.1):
                self.flame(self.spot(monster))
                if self.talent(5):
                    self.burst(self.spot(monster), 0.0)
        elif skill in (self.WALL, self.AGAIN):
            self.judge(monster)

    def struck(self, monster, weapon, weak, amount, pellets):
        if self.energy >= self.full() and self.spot(monster):
            self.amounts[self.FLAME] = 0.0
            self.flame(self.spot(monster))
        if self.through() and monster not in self.touched:
            self.touched.add(monster)
            self.judge(monster)
        if self.step and self.bullets >= 1 and self.cooled("silver", 1.5):
            self.bullets -= 1
            more = 1 + self.steps("", "g1_06", "g1_07", "g1_07", "g1_09")
            self.deal(monster, (amount * self.n("g1_03") + self.leveled("g1_04") * self.power(monster)) * more, self.SILVER)
            for one in [monster, *self.burst(self.spot(monster), amount * more, (monster,))]:
                if self.step >= 4:
                    self.judge(one, 2 if self.talent(4) else 1)

    def killed(self, monster, how):
        self.judged.pop(monster, None)

    def shot(self, monster, weapon, weak):
        solar = self.step and gifts.element(self.session, weapon) == gifts.element(self.session)
        return self.n("g1_08") * self.stages(monster) if solar else 0.0

    def always(self, monster):
        return (self.n("n3_01") if self.talent(3) else 0.02) * self.stages(monster) + self.n("a1_05") * bool(self.through()) * (not self.deep)

    @property
    def guard(self):
        return self.n("n1_02" if self.talent(1) else "p1_03") * self.bright

    def second(self):
        marked = sum(self.stages(monster) > 0 for monster in list(self.judged))
        self.gain(self.full() / self.n("p1_04" if self.fighting else "p1_05") * (1 + 0.1 * marked))  # OURS: how much Judgment helps
        most = self.n("n4_01") if self.talent(4) else 3.0
        self.bullets = min(most, self.bullets + (0.5 if self.bright else 0.25))  # OURS: one in four seconds, or in two near a flame
        near = sum(math.dist(one[0], self.session.position) <= self.NEAR for one in self.flames)
        self.heal(self.leveled("p1_06") * near)
        if self.trait(2) and self.skills.form and near:
            self.skills.prolong(10.0 / 120.0)
        for one in list(self.flames):
            for monster in self.near(one[0], RIFT):
                self.judge(monster)
            if self.trait(2) and self.skills.form:
                self.blast(one[0], 4.0, 100.0, self.FLAME)
        for wall in self.walls:
            for monster in self.near(wall[0], 5.0):
                if monster not in self.touched:
                    self.touched.add(monster)
                    self.judge(monster)
        for monster in list(self.judged):
            if stages := self.stages(monster):
                self.strike(monster, self.leveled("a1_02") * stages * (1 + self.n("n3_02") * self.talent(3)), self.WALL)
            else:
                self.judged.pop(monster, None)

    def tick(self, now):
        self.flames = [one for one in self.flames if one[1] > now]
        if self.bright:
            self.traits.start("ascend", 0.3)
        super().tick(now)


@kit("h211")
class Resolute(Walls):
    """The second Kabr: his shots go through his barriers."""
    BARRIER, BEAM, DEFENDER, LIGHT = 1387, 227, 1389, 1373
    ENDS, SHOT = {748, 905}, 1090

    def cast(self, skill, place):
        if skill == self.BARRIER:
            if self.trait(1):
                for wall in self.walls:
                    wall[1] += self.n("p1_01") * self.n("a1_03")
            self.wall(2.0, self.n("a1_03"), int(self.n("a1_07")), (2 if self.talent(6) else 1) * (self.step >= 4))
        elif place == SUPER:  # they come back to him
            for wall in self.walls:
                self.skills.refund(self.BARRIER, max(0.0, wall[1] - self.now) / self.n("a1_03"))
            self.walls = []

    def blind(self, monster, seconds, abilities=True):
        self.stack("blind", max(seconds, self.left("blind", monster)), who=monster)
        self.hold(monster, seconds)
        if abilities:
            self.recover()
            self.skills.refund(self.BARRIER, 0.02 * seconds)  # OURS: how much energy a second of it gives

    def ability(self, monster, skill, spell):
        return 1 + self.n("a2_06") * bool(self.through()) if skill == self.BEAM else 1.0

    def landed(self, monster, skill, spell, base):
        if spell in self.ENDS:
            more = self.n("a2_05") * (1 + self.n("a2_06") * bool(self.through()))
            self.blind(monster, more)
            if self.trait(2) and self.stack("spread", 3.0, 999, monster, more) >= self.n("p2_01"):
                self.take("spread", monster, 999)
                self.strike(monster, self.leveled("p2_02"), skill, skill)
                if self.talent(2) and self.cooled("spreads", self.n("t2_02")):
                    self.skills.refund(self.BEAM, self.n("t2_01"))
        elif spell == self.SHOT:
            self.blind(monster, self.n("s1_04"))
            if base and self.cooled("chain", 0.2):
                for one in self.near(self.spot(monster), 10.0, (monster,), int(self.n("s1_07"))):
                    self.strike(one, self.leveled("s1_02") * self.n("s1_06"), skill, skill)
                    self.blind(one, self.n("s1_08"))

    def struck(self, monster, weapon, weak, amount, pellets):
        kind = kind_of(weapon)
        if not self.step or kind not in (SCOUT, LINEAR) or not self.through():
            return
        names = ("g1_01", "g1_02", "g1_03", "g1_03", "g1_04") if kind == SCOUT else ("g1_05", "g1_06", "g1_07", "g1_07", "g1_08")
        more = amount * self.steps(*names)
        if self.cooled("light", 1.0):
            self.deal(monster, more, self.LIGHT)
        for wall in self.through():
            if wall[2] and self.now >= wall[3]:  # Drifting Energy
                wall[2], wall[3] = wall[2] - 1, self.now + self.n("t6_05")
                for one in self.near(self.spot(monster), 10.0, most=int(self.n("g1_10"))):
                    self.deal(one, more * self.n("g1_09" if kind == SCOUT else "g1_12"), self.LIGHT)
                    self.blind(one, self.n("g1_11"))
                    if self.talent(1):
                        self.stack("engraved", min(self.n("t1_03"), self.left("engraved", one) + self.n("t1_01")), who=one)

    def always(self, monster):
        return self.n("t1_02") * self.many("engraved", monster)

    def tick(self, now):
        if self.walls and self.cooled("touch", self.n("a1_05")):
            for monster in self.touching():
                self.strike(monster, self.leveled("a1_04"), self.BARRIER, self.BARRIER)
                self.blind(monster, 1.0, False)
        super().tick(now)
