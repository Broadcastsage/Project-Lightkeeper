"""What is seen of a kit (kits.py): barriers, Illusions, clones, drones, spirits, flames. The client draws none of them by itself: it waits for the server
to create them, as it does with the enemies (docs/upgrades.md). There are four ways, all of them the client's own:
- a barrier is a SummonedShieldEntity with its row of SkillLite/SkillShieldInfo. It stops the bullets of enemies in the client and lets those of the
  player through; the client then says that the bullet has hit the barrier, and it shows its cracks by its health;
- an Illusion is an entity of the class that its row of BasePrefab/NPCLogicPrefab names;
- drones and Void Spirits are made by the client itself, from the property Summon_summoneds of their owner;
- where the client has nothing of the kind, an effect in the world is all there is to see.

The other players in the same place see them, too, but whoever comes later does not see what is there already."""
import copy
import math
import time

import gate

LOCAL = "Summon_summoneds"
# Barriers whose owner the client has to know. It looks for him in the Summon component, so in Summon_ownerID and not in ownerID. The dome of Jolder's Super
# (SkillShield1) says at its end that the Super (229) is over, but only to its owner: without him the client never lets her use it again.
OWNED = {1}
CLONE = 10141  # SkillLite/BuffInfo: the body of a Clone of Ning Fei
PIECE, OVERLAP = 2.0, 0.6  # OURS: seconds of an effect that lasts, and how long it is there together with the next piece
OURS = 2  # camp: that of a player. The client knows no 1, and in any other a barrier is red, as that of an enemy


class Sight:
    """One of them. until: when it goes away by itself."""
    def __init__(self, way, name, until, spot):
        self.way, self.name, self.until, self.spot = way, name, until, spot
        self.life = self.most = 0.0  # of a barrier
        self.caught = None  # what happens when somebody shoots at it: (enemy, damage, skill, whose bullet it was)
        self.end = None  # the effect with which it breaks
        self.look, self.again = None, math.inf  # of an effect: what it is, and when its next piece is due
        self.seen = []  # the sessions that have it
        self.summon = False  # whether it is a Summon of his. OURS: all that have a body of their own


class Shelter:
    """A barrier that a bullet has hit, in the place of the player (combat.hit)."""
    def __init__(self, session, owner, key):
        self.session, self.owner, self.key = session, owner, key

    def wound(self, enemy, damage, skill):
        self.owner.shot(self.key, enemy, damage, skill, self.session)


class Scenery:
    def __init__(self, session):
        self.session = session
        self.all = {}  # key -> Sight
        self.states = {}  # (who, state) -> [its number, until when]
        self.number = 0

    # ---- who sees it ----
    @property
    def there(self):
        s = self.session
        return getattr(s, "avatar_id", None) in s.guids and s.arrived and hasattr(s, "space_id")

    def everybody(self):
        return [self.session, *self.session.others.watching()] if self.there else []

    def name(self, what):
        self.number += 1
        return f"{what}_{self.session.avatar_id.decode()}_{self.number}"

    @property
    def summons(self):
        """How many of his own are on the field."""
        return sum(one.summon for one in self.all.values())

    def summoned(self, key, make):
        new = key not in self.all  # one that only moves or gets stronger does not come again
        one = make()
        one.summon = True
        if new:
            self.session.feats.summoned()
        return one

    # ---- the four ways ----
    def put(self, key, way, name, spot, seconds):
        self.gone(key)
        one = self.all[key] = Sight(way, name, time.monotonic() + seconds, tuple(float(value) for value in spot))
        one.seen = self.everybody()
        return one

    def effect(self, key, look, spot, seconds, size=1.0, end=None, yaw=0.0):
        """A picture in the world. look: a row of BaseModel."""
        one = self.put(key, "effect", self.name("kit"), spot, seconds)
        one.end, one.look = end, (look, yaw, size)
        self.play(one, time.monotonic())
        return one

    def play(self, one, now):
        """The next piece of an effect. The client ends one only when its time is over: ClearEffectByServer and ClearEffectInWorldByServer look for it at the
        body of the player, where those of the world are not. So a long one is made of pieces, and what is gone gets no other one."""
        (look, yaw, size), left = one.look, one.until - now
        last = left <= PIECE + OVERLAP
        one.again = math.inf if last else now + PIECE
        one.seen = self.everybody()
        for who in one.seen:
            who.entity_call("SFX.PlayEffectInWorldByServer", one.name, look, list(one.spot), [0.0, math.degrees(yaw), 0.0],
                            float(left if last else PIECE + OVERLAP), [float(size)] * 3, eid=self.session.avatar_id)

    def flash(self, look, spot, seconds=2.0, size=1.0):
        """One that nobody has to remember."""
        for who in self.everybody():
            who.entity_call("SFX.PlayEffectInWorldByServer", self.name("kit"), look, [float(value) for value in spot], [0.0, 0.0, 0.0], float(seconds),
                            [float(size)] * 3, eid=self.session.avatar_id)

    def entity(self, key, cls, props, spot, seconds, yaw=0.0):
        me, now = self.session.avatar_id.decode(), time.time()
        one = self.put(key, "entity", None, spot, seconds)
        props = {"level": 1, "ownerID": me, "directOwnerID": me, "ownerKind": 1, "camp": OURS, "startTime": now, "duration": float(seconds),
                 "overTime": now + seconds, "keepTime": float(seconds), "rotation": [0.0, math.degrees(yaw), 0.0], **props}
        for who in one.seen:
            one.name = who.create_in_space(cls, copy.deepcopy(props), list(one.spot), one.name)
        return one

    def barrier(self, key, shield, spot, seconds, life, caught, yaw=0.0, end=None):
        """shield: a row of SkillShieldInfo. life: what it catches; infinite if nothing but its time ends it."""
        full, props = float(life) if math.isfinite(life) else 9999.0, {}
        if shield in OWNED:
            me, now = self.session.avatar_id.decode(), time.time()
            props = {"Summon_ownerID": me, "Summon_directOwnerID": me, "Summon_ownerKind": 1, "Summon_startTime": now, "Summon_duration": float(seconds),
                     "Summon_overTime": now + seconds, "Summon_keepTime": float(seconds)}
        one = self.entity(key, "SummonedShieldEntity", {"skillShieldID": shield, "hp": full, "maxhp": full, **props}, spot, seconds, yaw)
        one.life, one.most, one.caught, one.end = life, life, caught, end
        return one

    def summon(self, key, prefab, spot, seconds, level=1, yaw=0.0):
        """prefab: a row of NPCLogicPrefab."""
        row = gate.game_table("BasePrefab/NPCLogicPrefab").get(prefab)
        if not row:
            return self.summoned(key, lambda: self.put(key, "nothing", None, spot, seconds))
        return self.summoned(key, lambda: self.entity(key, row["Type"], {
            "prefabID": prefab, "charid": row["Property"]["charid"], "scale": row["Property"]["scale"], "name": "", "level": level, "hp": 1000.0,
            "maxhp": 1000.0, "finalValue": {"maxHP": 1000.0}}, spot, seconds, yaw))

    def local(self, key, prefab, spot, seconds, level=1, yaw=0.0):
        """The same for those that the client makes by itself."""
        row, now, me = gate.game_table("BasePrefab/NPCLogicPrefab").get(prefab), time.time(), self.session.avatar_id
        if not row:
            return self.summoned(key, lambda: self.put(key, "nothing", None, spot, seconds))
        one = self.summoned(key, lambda: self.put(key, "local", self.name("kit"), spot, seconds))
        for who in one.seen:
            who.set_attr(me, [LOCAL, one.name], {
                "uid": one.name, "prefabID": prefab, "ownerID": me.decode(), "charID": row["Property"]["charid"], "pos": list(one.spot), "direction": float(yaw),
                "camp": OURS, "level": level, "startTime": now, "overTime": now + seconds, "keepTime": float(seconds), "hp": 200.0, "maxhp": 200.0,
                "customArgs": {}})
        return one

    def clone(self, key, spot, seconds, yaw=0.0):
        """Somebody who looks as he does, made of Arc."""
        import enemies  # it needs gate
        one = self.summoned(key, lambda: self.put(key, "entity", None, spot, seconds))
        cid = 11900000 + 2 * next(self.session.combat.numbers)
        for who in one.seen:
            one.name = who.create_in_space("Avatar", {**copy.deepcopy(self.session.others.public), "name": "", "uid": 1}, list(one.spot), one.name)
            who.call("update_aoi_info", gate.pb_field(1, enemies.position_info(who.guids[one.name], list(one.spot), yaw, 0.0)), quiet=True)
            self.mark(who, one.name, cid, CLONE, -1.0, 1, 1)
        return one

    # ---- states ----
    def mark(self, session, who, cid, state, seconds, count, most):
        now = time.time()
        session.set_attr(who, ["BuffLite_syncBuffData", cid], {
            "cid": cid, "buffID": state, "buffLevel": 1, "stackNum": count, "casterID": self.session.avatar_id.decode()})
        session.set_attr(who, ["BuffLite_detailBuffData", cid], {
            "cid": cid, "maxStackNum": most, "casterCamp": 2, "startTime": now, "endTime": now + seconds if seconds > 0 else -1.0, "duration": float(seconds),
            "effectInterval": 0.0, "cancelType": 0, "KeepMaxDuration": 0, "targetID": who.decode()})

    def state(self, state, seconds, count=1, most=1, who=None):
        """One of the client's states (SkillLite/BuffInfo), on the player or on an enemy: its icon and how it looks. It does nothing."""
        who = who or self.session.avatar_id
        if not self.there or who not in self.session.guids:
            return
        self.stateless(state, who)
        cid = 11900000 + 2 * next(self.session.combat.numbers)
        self.states[who, state] = [cid, time.monotonic() + seconds]
        self.mark(self.session, who, cid, state, seconds, count, most)

    def stateless(self, state, who=None):
        who = who or self.session.avatar_id
        cid, _ = self.states.pop((who, state), (None, 0.0))
        if cid is not None and who in self.session.guids:
            for name in ("BuffLite_syncBuffData", "BuffLite_detailBuffData"):  # in this order: the client looks at the second when the first goes
                self.session.set_attr(who, [name, cid], None)

    # ---- what happens to it ----
    def shot(self, key, enemy, damage, skill, session):
        """A bullet has hit a barrier. session: whose client says so."""
        one = self.all.get(key)
        if not one:
            return
        damage *= session.combat.harder(enemy)
        one.life -= damage
        self.tell(one)
        one.caught(enemy, damage, skill, session)
        if one.life <= 0 and self.all.get(key) is one:
            self.gone(key, True)

    def mend(self, key, share):
        """A barrier gets back a share of its health."""
        one = self.all.get(key)
        if one and one.most and math.isfinite(one.most):
            one.life = min(one.most, one.life + share * one.most)
            self.tell(one)

    def wear(self, key, life):
        """It has so much left, for another reason than a bullet."""
        self.all[key].life = life
        self.tell(self.all[key])
        if life <= 0:
            self.gone(key, True)

    def tell(self, one):
        """The client shows how much a barrier still has."""
        if one.life > 0 and math.isfinite(one.life):
            for who in one.seen:
                if one.name in who.in_space:
                    who.set_props(one.name, {"hp": float(one.life)})

    def gone(self, key, broken=False):
        one = self.all.pop(key, None)
        if not one or not one.name:
            return
        me = self.session.avatar_id
        for who in one.seen:
            if one.way == "entity":
                if one.name in who.in_space:
                    who.remove_entity(one.name)
                else:  # that client is in another place by now
                    who.guids.pop(one.name, None)
            elif me in who.guids and one.way == "local":
                who.set_attr(me, [LOCAL, one.name], None)
        if broken and one.end:
            self.flash(one.end, one.spot)

    def only(self, kind, keys):
        """Of those whose key is (kind, …) only these stay."""
        for key in [key for key in self.all if isinstance(key, tuple) and key[0] == kind and key not in keys]:
            self.gone(key)

    def clear(self):
        """He is somewhere else, or somebody else, or dead. What was in a place that he has left is gone with it."""
        for key in list(self.all):
            self.gone(key)
        for who, state in list(self.states):
            self.stateless(state, who)
        self.states = {}

    def tick(self, now):
        for key in [key for key, one in self.all.items() if one.until <= now]:
            self.gone(key)
        for one in list(self.all.values()):
            if one.way == "effect" and one.again <= now:
                self.play(one, now)
        for who, state in [key for key, one in self.states.items() if one[1] <= now]:
            self.stateless(state, who)


def shelter(session, reached):
    """The barrier, his own or of another player, whose id is among those that a bullet has reached."""
    for owner in [session, *session.others.seen()]:
        for key, one in owner.traits.scenery.all.items():
            if one.caught and one.name in reached:
                return Shelter(session, owner.traits.scenery, key)
    return None
