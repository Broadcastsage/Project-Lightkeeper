"""The Fallen Walker, the boss of the first mission: its legs and its core (docs/prologue.md, "The Walker").

It is two entities for the client, the body and the big gun (MonsterMultiEntityData), and has weak spots that change: a leg loses its
armour and breaks, the Walker goes down, and its core is open until it stands up again. The names of the spots, their models and what a hit
on the core costs are those of the tables. How much a leg takes and how long the Walker is down was known to the live server alone: that is
ours. It stays where it is, and turns to the player like any enemy."""
import asyncio
import math
import random
import time

import combat
import enemies
import prologue

# What the soldiers call when it goes down (DialogData, prologue.VOICE): the first time, and later
FIRST, AGAIN = ("84", "85"), (("88_1", "88"), ("88_1", "86"))
AIM = "Attack the Fallen Walker's core in its head."  # the objective from the first time on
PREFAB, GUN = "M1_Fallen_Walker_Multi_Parent_Base", "M1_Fallen_Walker_Multi_Child_Canon"
LEG, CORE = "FallenWalkerLeg", "FallenWalkerNeck"  # MonsterWeakSpotData: the group of the legs; the core
SHUT, OPEN, BROKEN = 0, 1, 2  # UConst.MonsterWeakSpotState
LEG_HEALTH = 0.08  # of the health of the Walker
DOWN, UP, DOWN_TIME = 209, 210, 9.0  # StateCmdType: into and out of the state Stun, in which it stands still; for how many seconds
BY_SHIP, ARRIVES = 7, 6.0  # UConst.BornInfo.BORN_PERFORMANCE: a skiff brings it and lets it fall; seconds (protectedTime of the level script)
SETTLES = 3.0  # seconds from there until its first attack; ours
BAR, NO_BAR = 2, 3  # UConst.MonsterHpUIEnum: its health at the top of the screen, or nowhere
FRONT, ABOVE = 4.0, 5.0  # metres from its middle to its core when it is down, and up from there to the hint, which would hide it; estimated
LIES = 8.5  # seconds until its body is gone (delayDestroyTime of BaseModel, and a little)
GLOW, HEAD = "e31005", "b_head"  # BaseModel: the red core of a Walker; the bone at which one sees it best


class Walker:
    """What only this enemy has (Enemy.walker)."""
    def __init__(self, session, enemy, health):
        self.session, self.enemy, spots = session, enemy, combat.weak_spots(PREFAB)
        self.spots = {name: spot["initialState"] for name, spot in spots.items()}  # name -> its state
        self.legs = {name: LEG_HEALTH * health for name, spot in spots.items() if spot.get("group") == LEG}  # those that are left
        self.until, self.falls = 0.0, 0  # it is down until then; how often it has been

    def show_bar(self, mode):
        """Where the client shows its health: (mode, MonsterHpUIGlobalTypeEnum.BOSS, one line, whose)."""
        self.session.entity_call("SetMonsterHpUI", mode, 0, [1], [self.enemy.eid.decode()], eid=self.session.avatar_id)

    @property
    def closed(self):
        """The weak spots that are none now: a hit there is like any other."""
        return {name for name, state in self.spots.items() if state != OPEN}

    def show(self, name, state):
        self.spots[name] = state
        self.session.set_attr(self.enemy.eid, ["WeakSpot_weakSpotData", name, "state"], state)
        if name == CORE and state == OPEN:
            self.session.entity_call("SFX.PlayEffectOnHitBoneByServer", self.enemy.eid.decode(), GLOW, "", [0.0, 0.0, 0.0], -1, HEAD, eid=self.enemy.eid)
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
        self.session.entity_call("State.HandleFromRPC", DOWN, {}, eid=self.enemy.eid)
        if CORE in self.spots and self.spots[CORE] != OPEN:
            self.show(CORE, OPEN)
        if not self.falls:
            self.session.show_fight(AIM)
            x, y, z = self.enemy.pos
            yaw = enemies.direction(self.enemy.pos, self.session.position)
            self.session.show_tip(prologue.CORE, (x + FRONT * math.sin(yaw), y + ABOVE, z + FRONT * math.cos(yaw)))
        self.session.hush()  # that is more important than what they are saying
        self.session.lines = []
        for line in AGAIN[self.falls % 2] if self.falls else FIRST:
            self.session.say(prologue.VOICE + line)
        self.falls += 1
        asyncio.get_running_loop().call_later(DOWN_TIME, self.rise)

    def rise(self):
        """It stands up. Without any legs the core stays open."""
        if self.session.monsters.get(self.enemy.eid, 0) <= 0:
            return
        self.session.entity_call("State.HandleFromRPC", UP, {}, eid=self.enemy.eid)
        if self.legs and CORE in self.spots:
            self.show(CORE, SHUT)
        self.enemy.shoots = time.monotonic() + 2.0

    def dies(self):
        """It must not be in the state Stun any more: that would keep it standing there."""
        if time.monotonic() < self.until:
            self.session.entity_call("State.HandleFromRPC", UP, {}, eid=self.enemy.eid)

    def busy(self, now):
        """It is down, and neither turns nor shoots. Asked between its attacks."""
        return now < self.until
