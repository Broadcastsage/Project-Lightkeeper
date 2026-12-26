"""The Fallen Walker, the boss of the first mission: its legs, its core, and where it goes (docs/prologue.md, "The Walker").

It is two entities for the client, the body and the big gun (MonsterMultiEntityData), and has weak spots that change: a leg loses its
armour and breaks, the Walker goes down, and its core is open until it stands up again. The names of the spots, their models and what a hit
on the core costs are those of the tables. How much a leg takes, how long the Walker is down and where it walks was known to the live
server alone: that is ours."""
import asyncio
import math
import random
import time

import combat
import enemies

PREFAB, GUN = "M1_Fallen_Walker_Multi_Parent_Base", "M1_Fallen_Walker_Multi_Child_Canon"
LEG, CORE = "FallenWalkerLeg", "FallenWalkerNeck"  # MonsterWeakSpotData: the group of the legs; the core
SHUT, OPEN, BROKEN = 0, 1, 2  # UConst.MonsterWeakSpotState
LEG_HEALTH = 0.08  # of the health of the Walker
CROUCH, DOWN_TIME = "MS_Walker_Default_02", 8.3  # the only skill in which the body sinks to the ground and gets up again; its seconds
GLOW, HEAD = "me20756", "b_head"  # BaseModel: the light of its weak spot in this mission; the bone that the core is on
# The square, at the posts of the level script. Between two walks it stands and fights for so many seconds
PLACES = [(-550.8, 102.6, 742.2), (-543.6, 102.7, 747.1), (-546.0, 102.6, 735.5), (-553.3, 102.3, 733.0)]
STANDS = 12.0, 20.0
FAR = 7.0  # metres: a place that is worth a walk
PIVOT = math.radians(5)  # it turns by so much every tenth of a second
SETTLE = 1.5  # seconds after a walk until it fights: the client sees it arrive a little later


class Walker:
    """What only this enemy has (Enemy.walker)."""
    def __init__(self, session, enemy, health):
        self.session, self.enemy, spots = session, enemy, combat.weak_spots(PREFAB)
        self.spots = {name: spot["initialState"] for name, spot in spots.items()}  # name -> its state
        self.legs = {name: LEG_HEALTH * health for name, spot in spots.items() if spot.get("group") == LEG}  # those that are left
        self.until = 0.0  # it is down until then
        self.walks = time.monotonic() + random.uniform(*STANDS)
        self.goal, self.settles = None, 0.0  # where it goes next, and until when it is still arriving

    @property
    def closed(self):
        """The weak spots that are none now: a hit there is like any other."""
        return {name for name, state in self.spots.items() if state != OPEN}

    def show(self, name, state):
        self.spots[name] = state
        self.session.set_attr(self.enemy.eid, ["WeakSpot_weakSpotData", name, "state"], state)
        if name == CORE and state == OPEN:
            self.session.entity_call("SFX.PlayEffectOnHitBoneByServer", self.enemy.eid.decode(), GLOW, "", None, -1, HEAD, eid=self.enemy.eid)
        elif name == CORE:
            self.session.entity_call("SFX.ClearEffectByServer", GLOW, True, eid=self.enemy.eid)

    def hit(self, spot, amount):
        """The player has hit it there ("": no weak spot, None: a blow that does not say where). Returns what that costs."""
        if spot == CORE and self.spots.get(CORE) == OPEN:
            amount *= 1 + combat.weak_spots(PREFAB)[CORE].get("hitRatio", 0.0)
        leg = spot if spot is not None else random.choice([*self.legs, None])
        if leg in self.legs:
            self.legs[leg] -= amount
            if self.legs[leg] <= 0:
                self.breaks(leg)
        return amount

    def breaks(self, leg):
        """A leg is gone: the Walker goes down. The player finds bullets for the core."""
        del self.legs[leg]
        self.show(leg, BROKEN)
        for kind in (1, 3):
            self.session.more_ammo(kind)
        now = time.monotonic()
        if now < self.until:
            return
        self.until = now + DOWN_TIME
        self.session.combat.interrupt(self.enemy)
        if self.enemy.way:
            self.session.enemies.stop(self.enemy, True)
        self.session.combat.pose(self.enemy, CROUCH, DOWN_TIME, now)
        if CORE in self.spots and self.spots[CORE] != OPEN:
            self.show(CORE, OPEN)
        asyncio.get_running_loop().call_later(DOWN_TIME, self.rise)

    def rise(self):
        """It stands up. Without any legs the core stays open."""
        if self.session.monsters.get(self.enemy.eid, 0) <= 0:
            return
        if self.legs and CORE in self.spots:
            self.show(CORE, SHUT)
        self.enemy.shoots = time.monotonic() + 2.0

    def busy(self, now):
        """It is down, or on its way to another place in the square. Asked between its attacks."""
        if now < self.until:
            return True
        if self.enemy.way or now < self.settles:
            self.settles = max(self.settles, now + SETTLE) if self.enemy.way else self.settles
            return True
        if now > self.walks:
            if not self.goal:
                self.goal = list(random.choice([place for place in PLACES if math.dist(place, self.enemy.pos) > FAR]))
            if self.faces(self.goal):
                self.walks = now + random.uniform(*STANDS)
                self.session.enemies.walk(self.enemy, [self.goal], enemies.WALK)
                self.goal = None
            return True
        return False

    def faces(self, place):
        """The legs turn towards a place, a little each time: it only walks straight ahead."""
        side = (enemies.direction(self.enemy.pos, place) - self.enemy.yaw + math.pi) % math.tau - math.pi
        self.enemy.yaw += math.copysign(min(abs(side), PIVOT), side)
        self.session.set_props(self.enemy.eid, {"yawAngle": self.enemy.yaw})
        return abs(side) <= PIVOT
