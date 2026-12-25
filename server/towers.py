"""What the towers of Bulwark Ops do to the enemies, and what these do against it (bulwark.py, docs/bulwark.md).

The client shows how a tower turns and shoots, but what comes of it was known to the live server alone. Its numbers are in the texts of the client:
those of the towers (TowerInternalData.desc), of their effects (TowerRichTextLinkData), of the chips (TowerShopData) and of the enemies
(TowerDefMonsterHintData). Where a text has no number, it is ours, and it stands at OURS."""
import math
import random

import combat

HIT, BLAST, SPEED = 1, 2, 3  # what a level of a tower adds (TowerInternalData.level2): the ids of TowerAttrData
ARC, SOLAR, VOID = 1, 2, 3  # elementType
# From the texts
STACK, STACKS, SCORCHES, SCORCH = 50.0, 10, 6.0, 0.25  # Scorch: damage a second for each stack, how many, how long; and how often it comes (202)
BURNT, BITE, WIDE, SLOW, BURNS = 75.0, 2.0, 6.0, 0.2, 6.0  # Scorched Earth: damage, every so many seconds, metres, slower by, seconds
EARTH = {2: 0.25, 3: 0.25, 4: 0.5}  # how often a grenade of a tower of 201 with so many stars leaves it behind
FINAL = {2: 0.1, 3: 0.1, 4: 0.16}  # how much stronger the towers around one of 203 with so many stars are
GRENADES, BULLETS, AURA = 201, 202, 203  # the groups of towers that everybody has
AROUND = 30.0  # metres: an aura (TowerAuraData.auraRange)
MORE = {"tdn070": 0.2}  # chips for one group of towers: the aura of 203
# OURS. A tower in fog does not shoot. Who is shielded takes half. Who warps is safe for a second, and then not for three. A Servitor keeps those
# around it safe. Gladiators grow by 3 % of their health in a second, up to twice. Wizards get back 5 % in a second, for three seconds after a hit.
# Minotaurs jump 6 metres ahead, once in five seconds. The shield of a Knight is half as much as its health, and without it, it is half as fast
FOG, SHIELDED, SAFE, UNSAFE, KEEPS = 8.0, 0.5, 1.0, 3.0, 10.0
GROWS, GROWN, HEALS, HEALING, JUMP, JUMPS, ARMOR, TIRED = 0.03, 2.0, 0.05, 3.0, 6.0, 5.0, 0.5, 0.5


def table(name):
    return combat.table(name)


def chip(perk):
    """The numbers of a chip (GameplayModifierData)."""
    return table("GameplayModifierData").get(perk, {}).get("params") or {}


class Tower:
    def __init__(self, eid, creator, number, place):
        self.eid, self.creator, self.number, self.place, self.level = eid, creator, number, place, 1
        self.data = table("TowerInternalData")[str(number)]
        self.bullet = table("TowerBulletData").get(str(self.data["bulletID"]), {})
        self.group, self.star, self.element = self.data["groupID"], self.data["star"], self.bullet.get("elementType")
        self.targets, self.began, self.shot = [], 0.0, 0  # whom it aims at, since when, and how many shots it has fired since
        self.dealt, self.before = 0.0, 0.0  # all damage that it has done, and what it was when this round began
        self.reach, self.pace = self.data["targetRange"], 1.0  # with what the chips add

    def more(self, attribute):
        return self.data.get(f"level{self.level}", {}).get(str(attribute), 0)

    @property
    def damage(self):
        """Of the shot, and of its explosion (_GetBaseDamageAttr and _GetExplodeDamageAttr of the client)."""
        hit, blast = self.bullet.get("expBulletHitDmgWeight", 0.0), self.bullet.get("expBulletExplosionDmgWeight", 0.0)
        whole = self.data["baseDamage"]
        return (whole * hit / (hit + blast) if blast else whole) + self.more(HIT), whole * blast / (hit + blast) + self.more(BLAST) if blast else 0.0

    def when(self, shot):
        """Seconds until its next shot: some one after the other, and a pause (TDUtil.GetShootAllProcessTime)."""
        cool, most = self.data["fireAnimTime"] + self.data["fireInterval"], self.data["fireMaxNum"]
        return (shot // most * (most * cool + self.data["burstFireInterval"]) + shot % most * cool) / self.pace

    @property
    def worth(self):
        """What it has cost so far."""
        return sum(self.data["uplevelCnt"][str(level)] for level in range(1, self.level + 1))


class Foe:
    """An enemy on its way. data: that of TowerDefMonsterConfigData."""
    def __init__(self, enemy, data, affix):
        self.enemy, self.data, self.affix, self.can = enemy, data, affix, data.get("monsterAbility") or ()
        self.stacks, self.burns, self.bite, self.by = 0, 0.0, 0.0, None  # its Scorch, until when, when it hurts next, and from which tower
        self.hurt, self.safe, self.jumped = -math.inf, 0.0, 0.0  # when it was hit last; until when nothing hurts it; when it has jumped last
        self.first, self.second = 0.0, 0.0  # its health at the beginning; when `live` is next


class Fight:
    """The part of a run that is about the fight. bulwark: a bulwark.Bulwark."""
    def __init__(self, bulwark):
        self.bulwark, self.session = bulwark, bulwark.session
        self.chips = []  # the perks that he has
        self.fields = []  # Scorched Earth: [until, next, place, tower]

    def has(self, perk, name="ratio"):
        return chip(perk).get(name, 0.0) if perk in self.chips else 0.0

    # ---- the towers ----
    def adjust(self, one):
        """What the chips make of a tower. The client needs to know its range and its pace."""
        more, faster = one.data["targetRange"] * self.has("tdn044"), self.has("tdn045")
        one.reach, one.pace = one.data["targetRange"] + more, 1.0 + faster
        return {name: value for name, value in {"targetRangeInc": more, "fireSpeedPct": faster}.items() if value}

    def auras(self, one):
        """The towers of 203 that a tower is near to."""
        return [other for other in self.bulwark.towers.values() if other.group == AURA and math.dist(other.place, one.place) <= AROUND]

    def blind(self, one):
        """Whether a tower stands in the fog around an enemy."""
        return any(foe.affix == "fog" and math.dist(foe.enemy.pos, one.place) < FOG for foe in self.bulwark.walking.values()) and not self.auras(one)

    def force(self, one, element):
        """How much stronger everything is that a tower does with this element."""
        auras = self.auras(one)
        final = max((FINAL.get(other.star, 0.0) for other in auras), default=0.0) + (MORE["tdn070"] if auras and "tdn070" in self.chips else 0.0)
        return (1.0 + self.has({ARC: "tdn047", SOLAR: "tdn046", VOID: "tdn048"}.get(element))) * (1.0 + final)

    def hit(self, one, enemy, hit, blast):
        """A shot of a tower hits an enemy, or its explosion."""
        self.hurt(one, enemy, (hit * (1.0 + self.has("tdn041")) + blast * (1.0 + self.has("tdn042"))) * self.force(one, one.element))
        if hit and one.group == BULLETS and random.random() < SCORCH:
            self.scorch(one, enemy)

    def landed(self, one, place, now):
        """A grenade has gone off."""
        if one.group == GRENADES and random.random() < EARTH.get(one.star, 0.0):
            self.fields.append([now + BURNS, now, place, one])

    def hurt(self, one, enemy, damage):
        """Damage from a tower, which counts for it."""
        before = self.session.monsters.get(enemy.eid, 0)
        if damage and before > 0:
            self.session.damage(enemy.eid, {}, damage)
            one.dealt += before - max(0.0, self.session.monsters.get(enemy.eid, 0))

    def scorch(self, one, enemy):
        if (foe := self.bulwark.walking.get(enemy)) and not enemy.immune:
            now = self.bulwark.now
            if foe.stacks == 0:
                foe.bite = now + 1.0
            foe.stacks, foe.burns, foe.by = min(foe.stacks + 1, int(self.has("tdn053", "addLevel")) or STACKS), now + SCORCHES, one

    # ---- the enemies ----
    def come(self, enemy, foe, times):
        foe.first = self.session.full[enemy.eid] * times
        if times > 1.0:
            self.health(enemy, foe.first, foe.first)
        if "breaker" in foe.can:
            self.health(enemy, foe.first * (1.0 + ARMOR), foe.first * (1.0 + ARMOR))

    def tick(self, now):
        walking, effect = self.bulwark.walking, 1.0 + self.has("tdn043")
        self.fields = [field for field in self.fields if now < field[0]]
        for field in self.fields:
            _, due, place, one = field
            if now >= due:
                field[1] = due + BITE
                for enemy in [enemy for enemy in walking if math.dist(enemy.pos, place) < WIDE]:
                    self.hurt(one, enemy, BURNT * (1.0 + self.has("tdn055")) * effect * self.force(one, SOLAR))
        for enemy, foe in list(walking.items()):
            if foe.stacks and now >= foe.bite:
                foe.bite += 1.0
                self.hurt(foe.by, enemy, STACK * foe.stacks * (1.0 + self.has("tdn052")) * effect * self.force(foe.by, SOLAR))
            if now >= foe.burns:
                foe.stacks = 0
        servitors = [enemy for enemy, foe in walking.items() if "protect" in foe.can]
        for enemy, foe in walking.items():
            enemy.immune = now < foe.safe or any(other is not enemy and math.dist(other.pos, enemy.pos) < KEEPS for other in servitors)
            if now >= foe.second:
                foe.second = now + 1.0
                self.live(enemy, foe, now)
            if enemy.way:
                enemy.speed = self.speed(enemy, foe)

    def speed(self, enemy, foe):
        speed = foe.data["moveSpeed"]
        if "breaker" in foe.can and self.session.monsters[enemy.eid] < foe.first:  # its shield is gone
            speed *= TIRED
        if "unstoppable" not in foe.can and any(math.dist(enemy.pos, place) < WIDE for _, _, place, _ in self.fields):
            speed *= 1.0 - SLOW * (1.0 + self.has("tdn054"))
        return speed

    def live(self, enemy, foe, now):
        """What an enemy does once in a second."""
        health, full = self.session.monsters[enemy.eid], self.session.full[enemy.eid]
        if "grow" in foe.can and full < GROWN * foe.first:
            self.health(enemy, health + GROWS * foe.first, full + GROWS * foe.first)
        elif "recovery" in foe.can and now < foe.hurt + HEALING and health < full:
            self.health(enemy, min(full, health + HEALS * full), full)

    def health(self, enemy, health, full):
        self.session.monsters[enemy.eid], self.session.full[enemy.eid] = health, full
        self.session.set_props(enemy.eid, {"hp": health, "maxhp": full, "finalValue": {"maxHP": full}})

    def jump(self, enemy):
        """It is suddenly some metres further on its way."""
        left, place = JUMP, enemy.pos
        while left > 0 and enemy.way:
            away = math.dist(place, enemy.way[0])
            if away > left or len(enemy.way) == 1:  # not into the base
                place = [a + (b - a) * min(1.0, left / max(away, 0.01)) * (0.9 if len(enemy.way) == 1 else 1.0) for a, b in zip(place, enemy.way[0])]
                break
            left, place = left - away, list(enemy.way.pop(0))
        self.session.enemies.put(enemy, place)

    def taken(self, enemy, amount):
        """An enemy is hit, by a tower or by the player: what is left of it."""
        if not (foe := self.bulwark.walking.get(enemy)):
            return amount
        now = self.bulwark.now
        foe.hurt = now
        if foe.affix == "warp" and now >= foe.safe + UNSAFE:
            foe.safe = now + SAFE
        if "blink" in foe.can and now >= foe.jumped + JUMPS and enemy.way:
            foe.jumped = now
            self.jump(enemy)
        return amount * SHIELDED if foe.affix == "shield" else amount
