"""Players who fight each other (docs/pvp.md).

For the client, friend or enemy is only a number: `camp` (UConst.CampRelation.MAP). So the server gives those who fight each other different ones, and
the client lets them aim at each other and reports a hit on a player like one on an enemy (prologue, CMD_HIT). What it costs is worked out here, in the
session of the one who shoots, and taken from the other one in his own.

A match is fair: DungeonNumericalData 5 (Iron Bar, Clash and the others) has weaponDamageRatio, hpRatio and shieldRatio 0, so the level of the
player and of his weapons, his artifacts and his gems count for nothing."""
import math
import time
import types

import combat
import lasting
import prologue

NORMAL = 2  # camp of a player everywhere else
HEAVY, ENDLESS = 3, 1000  # WeaponData.ammoType; the client shows a reserve of more than 999 as endless (CombatWeaponMUI._UpdateBulletNum)
HEAD = "head"  # in the name of the bone that was hit


def bare():
    """Health and shield of everybody in a match: those of the first level."""
    level = combat.table("RoleTeamLevelData").get("1", {})
    return float(level.get("baseHp", 250)), float(level.get("baseShield", 500))


def costs(weapon, hit, away, explosion=False):
    """What a hit of this weapon costs a player, and whether it was a precise one. The numbers against players are others than those against
    enemies (maxHitDamage, maxHitDamageMonster)."""
    _, bullet = combat.weapon(weapon)
    if explosion:
        return bullet.get("maxExplosiveDamage") or 0.0, False
    amount = (bullet.get("maxHitDamage") or 0.0) * hit.get(combat.PELLETS, 1)
    near, far = bullet.get("hitRange") or 0.0, bullet.get("maxDecayRange") or 0.0
    if near < far and away > near:  # CombatUtils._CalcWeaponHitDistanceRatio
        least = bullet.get("minDamageRatio", 1.0)
        amount *= max(least, 1 - (away - near) * (1 - least) / (far - near))
    weak = HEAD in str(hit.get(combat.KEY_HIT_PART, "")).lower()
    return amount * (bullet.get("hitRatio", 1.0) if weak else 1.0), weak


def sword(weapon):
    """What a light blow costs a player."""
    return combat.weapon(weapon)[1].get("maxHitDamage") or 0.0 if weapon else 0.0


class Pvp:
    """The part of one player in it."""
    def __init__(self, session):
        self.session = session
        self.stays = False  # who falls cannot come back by himself (elimination.py)
        self.arsenal = None  # temporary equipment, returned before leaving the space
        self.camp = None  # his side in a match, or None: he fights no players
        self.killed = None  # what a match wants to hear: killed(victim, killer, weapon, weak, skill)
        self.birth = None  # and where it has him come back: birth(victim)
        self.hurts = None  # what a match counts for the assists: hurts(victim, who has hit him)
        self.over = False  # the match has not begun, or the result is on the screen: nobody is hurt
        self.ails, self.touch = lasting.Ailments(session), lasting.Touch(session)  # what goes on hurting him, and his barriers
        self.fair, self.aims = True, False  # aims: what an effect costs a player is asked for just now

    def enter(self, camp, killed=None, birth=None, hurts=None, fair=True):
        """fair: all are as strong as each other. In Shifting Gates they are not, because they fight enemies as well."""
        self.camp, self.killed, self.birth, self.hurts, self.over, self.fair = camp, killed, birth, hurts, False, fair
        self.tell(camp)

    def leave(self):
        if self.arsenal:
            self.arsenal.clear(self.session)
        self.stays = False
        self.ails.clear()
        if self.camp is not None:
            self.camp, self.killed, self.birth, self.hurts, self.over = None, None, None, None, False
            self.tell(NORMAL)

    def tick(self, now):
        """Ten times a second."""
        self.ails.tick(now)
        if self.camp is not None and not self.over:
            self.touch.tick(now)

    @property
    def equal(self):
        """Whether the numbers for a match between players count for him, and not his own."""
        return self.camp is not None and self.fair or self.aims

    def endless(self, weapon):
        """In a match the reserve of the primary weapons lasts forever."""
        if self.arsenal and weapon != self.arsenal.cannon:
            return False
        return self.equal and combat.table("WeaponData").get(weapon, {}).get("ammoType", 1) != HEAVY

    def filled(self, weapon, loaded, reserve):
        """What he has of it in a new life: in a match one magazine for a heavy weapon and nothing in reserve, as in the live game (docs/pvp.md)."""
        return (loaded, reserve) if not self.equal else (loaded, ENDLESS if self.endless(weapon) else 0)

    def tell(self, camp):
        me = self.session
        me.combat.life = {}  # full again: he has other numbers now
        me.set_props(me.avatar_id, {"camp": camp, **me.combat.grow()})

    def rival(self, eid):
        """The session of the player with this entity id, if the two fight each other."""
        me, who = self.session, self.session.others.shown.get(eid)
        if who and me.trove.lesson and me.trove.lesson.rivals.get(eid) is who:
            return who
        if not who or who is me or who is me.others.ghost or self.camp is None or who.others.pvp.camp in (None, self.camp):
            return None
        return who if who.space_id == me.space_id else None

    def hit(self, eid, hit, explosion, spell):
        """A shot has hit something, or an effect of an ability (spell: its number). Returns whether that was a player: then it is nobody else's business, whatever it did to him."""
        me = self.session
        if eid not in me.others.shown:
            return False
        who = self.rival(eid)
        if not who or me.combat.dead or not me.arrived or not who.arrived:
            return True
        if spell is not None:
            self.aims = True
            try:
                amount, skill = me.abilities.against(spell, eid)
            finally:
                self.aims = False
            if amount > 0:
                self.deal(who, amount, False, me.ammo.get(me.slot, (None, ""))[1] if skill is None else "", hit, skill)
                if skill is not None and not who.combat.dead:
                    lasting.struck(me, who, me.abilities.spells.get(spell), skill)
        elif me.slot in me.ammo:
            weapon = me.ammo[me.slot][1]
            # From where the server has them, not from where the shooter says he has hit
            amount, weak = costs(weapon, hit, math.dist(me.position, who.position), explosion)
            if amount > 0:
                self.deal(who, amount, weak, weapon, hit)
        return True

    def wears(self, who, amount, skill):
        """Something of his that lasts costs another one so much. It hurts wherever he is."""
        x, y, z = who.position
        self.deal(who, amount, False, "", {combat.KEY_HIT_POS: [x, y + combat.CHEST, z]}, skill, lasts=True)

    def deal(self, who, amount, weak, weapon, hit, skill=None, lasts=False):
        me, before = self.session, sum(who.combat.life.values())
        if not who.others.pvp.hurt(me, amount * me.trove.force, weapon, weak, skill, lasts):
            return
        me.entity_call("Behavior.ShowDamageHintList", [[who.avatar_id.decode(), {
            combat.KEY_HIT_POS: hit.get(combat.KEY_HIT_POS), prologue.KEY_HIT_WEAK: weak, prologue.KEY_HIT_RATIO: 1.0, prologue.KEY_SOURCE_TYPE: 1, prologue.KEY_ELEMENT_TYPE: 0,
            prologue.KEY_IS_KILLED: who.combat.dead}, before - sum(who.combat.life.values())]], eid=me.avatar_id)

    def hurt(self, by, amount, weapon, weak, skill=None, lasts=False):
        """Another player has hit him. The shield catches it first, as with enemies. Returns whether it did anything. lasts: it is not a hit but
        goes on by itself, so the client does not shake the screen and point to where it came from. Ours"""
        me, fight, now = self.session, self.session.combat, time.monotonic()
        if self.over or fight.dead or not fight.life or now < max(fight.hurt, me.reads):
            return False
        fight.hurt = now
        if self.hurts:
            self.hurts(me, by)
        if not self.fair:  # it takes as big a share of him as in a fair match. Ours
            amount *= sum(fight.full.values()) / sum(bare())
        amount = me.overshield.catch(amount * me.abilities.guard * combat.SHIELD_RATE) / combat.SHIELD_RATE
        caught = min(fight.life["shield"], amount * combat.SHIELD_RATE)
        lost = (amount - caught / combat.SHIELD_RATE) * combat.HEALTH_RATE
        rest = max(0.0, fight.life["hp"] - lost)
        killer = types.SimpleNamespace(eid=by.avatar_id, pos=by.position, prefab_id=None)
        if rest and not lasts:  # first this: the client compares it with what he has left
            fight.feel(killer, caught + lost or 1.0)
        fight.show(shield=fight.life["shield"] - caught, hp=rest)
        if not rest:
            fight.die((killer, None), self.birth(me) if self.birth else me.back or (me.position, me.yaw))
            if self.killed:
                if by is not me and not getattr(by, "bot", False):
                    by.handbook.diaries.happened("KillAvatar", 1, {})
                self.killed(me, by, weapon, weak, skill)
        return True
