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
import rewards

# What the soldiers call when it goes down (DialogData, prologue.VOICE): the first time, and later
FIRST, AGAIN = ("84", "85"), (("88_1", "88"), ("88_1", "86"))
AIM = "Attack the Fallen Walker's core in its head."  # the objective from the first time on
PREFAB, GUN = "M1_Fallen_Walker_Multi_Parent_Base", "M1_Fallen_Walker_Multi_Child_Canon"
LEG, CORE = "FallenWalkerLeg", "FallenWalkerNeck"  # MonsterWeakSpotData: the group of the legs; the core
SHUT, OPEN, BROKEN = 0, 1, 2  # UConst.MonsterWeakSpotState
LEG_HEALTH = 0.08  # of the health of the Walker
DOWN, UP, DOWN_TIME = 209, 210, 11.0  # StateCmdType: into and out of the state Stun, in which it stands still; for how many seconds
OPENS, PULSE, WAKES = 2.3, "MS_Walker_Default_07", 2.5  # seconds until its core is open; the blow with which it comes back, and when
BRICKS = [(-549.3, 103.0, 726.4), (-557.2, 102.5, 732.7), (-543.6, 102.7, 747.1), (-537.1, 102.7, 739.6)]  # where ammunition falls from it: the posts around it
BY_SHIP, ARRIVES = 7, 6.0  # UConst.BornInfo.BORN_PERFORMANCE: a skiff brings it and lets it fall; seconds (protectedTime of the level script)
LOADS = 10.0  # seconds that the client has for the models. It leaves out as much of the skiff as they take, all of it after 4.5 s; ours
HOLDS, GIVES_UP = 4.5, 15.0  # seconds from when the client has its models until it keeps the direction we send (3.2 was too short, 4.4 enough); limit
ASIDE, TWISTS = math.radians(-60), 10  # it falls to the left of the player, so that its core shows, in so many tenths of a second; estimated
AGAIN_DOWN = 0.4  # seconds until it hears that it is down a second time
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
        self.nudge = 0.001  # radians: see twist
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
        """A leg is gone: the Walker goes down. There are bullets around it then."""
        del self.legs[leg]
        self.show(leg, BROKEN)
        self.session.more_ammo(1)
        for place in BRICKS:
            self.session.rewards.lay(rewards.HEAVY_AMMO, place)
        now = time.monotonic()
        if now < self.until:
            return
        self.until = now + DOWN_TIME
        self.session.combat.interrupt(self.enemy)
        self.state(DOWN)
        asyncio.get_running_loop().call_later(AGAIN_DOWN, self.stay)
        yaw = enemies.direction(self.enemy.pos, self.session.position) + ASIDE
        self.twist((yaw - self.enemy.yaw + math.pi) % math.tau - math.pi, TWISTS)
        asyncio.get_running_loop().call_later(OPENS, self.open)
        if not self.falls:
            self.session.show_fight(AIM)
            x, y, z = self.enemy.pos
            self.session.show_tip(prologue.CORE, (x + FRONT * math.sin(yaw), y + ABOVE, z + FRONT * math.cos(yaw)))
        self.session.hush()  # that is more important than what they are saying
        self.session.lines = []
        for line in AGAIN[self.falls % 2] if self.falls else FIRST:
            self.session.say(prologue.VOICE + line)
        self.falls += 1
        asyncio.get_running_loop().call_later(DOWN_TIME, self.rise)

    def state(self, command):
        """The big gun lies still, too: it does not follow the player meanwhile."""
        for one in (self.enemy, *self.enemy.parts):
            self.session.entity_call("State.HandleFromRPC", command, {}, eid=one.eid)

    def stay(self):
        """Down once more: when it breaks off a blow for it, the client leaves the state at once and would not turn it."""
        if self.session.monsters.get(self.enemy.eid, 0) > 0 and self.busy(time.monotonic()):
            self.state(DOWN)

    def twist(self, angle, steps):
        """It turns by this angle while it falls. Said again until it stands up: the client forgets it while it breaks off a blow."""
        if self.session.monsters.get(self.enemy.eid, 0) <= 0 or time.monotonic() > self.until - 1:
            return
        if steps:
            self.enemy.yaw += angle / steps
            angle, steps = angle - angle / steps, steps - 1
        # In the state Stun it does not hear yawAngle. The other value: the client passes over one that it has already
        self.nudge = -self.nudge
        self.session.entity_call("ServerDirctionModify", self.enemy.yaw + self.nudge, eid=self.enemy.eid)
        asyncio.get_running_loop().call_later(0.1 if steps else 0.3, self.twist, angle, steps)

    def open(self):
        """The core is open, some time after the leg has gone."""
        if self.session.monsters.get(self.enemy.eid, 0) > 0 and CORE in self.spots and self.spots[CORE] != OPEN:
            self.show(CORE, OPEN)

    def rise(self):
        """It stands up. Without any legs the core stays open."""
        if self.session.monsters.get(self.enemy.eid, 0) <= 0:
            return
        self.state(UP)
        if self.legs and CORE in self.spots:
            self.show(CORE, SHUT)
        self.enemy.shoots = time.monotonic() + WAKES
        asyncio.get_running_loop().call_later(WAKES, self.pulse)

    def pulse(self):
        """The first thing it does again is a blast of electricity."""
        if self.session.monsters.get(self.enemy.eid, 0) > 0 and not self.busy(time.monotonic()) and PULSE in self.enemy.blows:
            self.session.combat.strike(self.enemy, PULSE, time.monotonic())

    def dies(self):
        """It must not be in the state Stun any more: that would keep it standing there."""
        if time.monotonic() < self.until:
            self.state(UP)

    def busy(self, now):
        """It is down, and neither turns nor shoots. Asked between its attacks."""
        return now < self.until
