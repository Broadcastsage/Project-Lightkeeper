"""Something that lies there in a public event, and that a player can take and use as a weapon for a while: the charge of The Eyesore (servitor.py), the
sword in the event of the Hive (hive.py). The players share it: whoever is first takes it away from the others."""
import math
import time

import combat
import strikes

REACH = 5.0  # metres
UNDER, HANGS = 3.0, 2.0  # metres from it on the map, and in height: whoever stands there makes it come down to him


class Lying:
    """Each client has a thing of its own for it."""
    def __init__(self, spot, until):
        self.spot, self.until, self.things = spot, until, {}  # things: PublicEvents -> entity


class Carried:
    """The part of an event with such things, for all who take part (publicevents.Event). one: the PublicEvents of a player."""
    SCRIPT = LOOKS = FORM = PICK_UP = None  # level script; prefab of the thing (SunshinePrefabData); SkillLiteTransformData; InteractData
    LIES, HOLDS = 45.0, 30.0  # seconds that it stays there, and that somebody can hold it

    def __init__(self, front):
        self.front = front
        self.lying, self.held = [], {}  # held: PublicEvents -> (entity, slot of his own weapon, until when)

    # ---- enemies ----
    def bring(self, one, prefabs, spot):
        """These come. Returns their group."""
        group = one.session.enemies.come(None, prefabs, spot, 0.0, None, {})
        one.session.camps.share(group, one.field)
        self.front.crowds.append(group)
        return group

    @staticmethod
    def health(group):
        """(how much it has, how much of that is all). Some time after its death it is not in the group any more."""
        if not group.members:
            return 0, 1.0
        enemy, owner = group.members[0], group.owner
        return owner.monsters.get(enemy.eid, 0), max(1.0, owner.full.get(enemy.eid) or 1.0)

    @staticmethod
    def protect(group, on):
        """The client writes IMMUNE at its hits."""
        for enemy in group.members:
            enemy.immune = on
            group.owner.set_props(enemy.eid, {"protectedParts": dict.fromkeys(("all", "body", *combat.weak_spots(enemy.prefab_id)), int(on))})

    @staticmethod
    def one_of(groups, eid):
        """The group to which this belongs, or None."""
        return next((group for group in groups if group and any(eid in (enemy.eid, *(part.eid for part in enemy.parts)) for enemy in group.members)), None)

    # ---- the things ----
    def drop(self, spot, now):
        self.lying.append(Lying(tuple(spot), now + self.LIES))

    def used(self, one, eid):
        """He takes one. Says whether it was one of them."""
        thing = next((thing for thing in self.lying if thing.things.get(one) == eid and eid), None)
        if not thing:
            return False
        session = one.session
        if (one in self.held or session.combat.dead or strikes.HAND in session.ammo or not one.takes_part()
                or math.dist(session.position, thing.spot) > REACH):
            return True
        own = strikes.arm(session, self.FORM, eid, {"belongEtsName": self.SCRIPT, "entityType": "InteractWeaponEntity", "entityKey": ""}, loaded=True)
        if own is None:
            return True
        self.held[one] = eid, own, time.monotonic() + self.HOLDS
        self.taken(one)
        session.set_props(eid, {"Interact_num": 0, "GuideUI_visible": 0, "visible": False})
        thing.things.pop(one)
        self.away(thing)
        return True

    def taken(self, one):
        """He has one now."""

    def away(self, thing):
        for one, eid in thing.things.items():
            one.session.remove_entity(eid)
        self.lying.remove(thing)

    def settle(self, one):
        """An enemy that runs down from an edge can die where the server has him in the air: his way there is only a guess. Then the thing hangs there,
        and nobody can reach it. It comes down to the first player who stands under it."""
        x, y, z = one.session.position
        for thing in self.lying:
            if one.session.landed and math.dist((x, z), (thing.spot[0], thing.spot[2])) < UNDER and abs(thing.spot[1] - y) > HANGS:
                thing.spot = thing.spot[0], y, thing.spot[2]
                for other, eid in thing.things.items():
                    other.session.remove_entity(eid)
                thing.things.clear()

    def rot(self, now):
        """Nobody has taken them."""
        for thing in [thing for thing in self.lying if now > thing.until]:
            self.away(thing)

    def put_down(self, one):
        """His own weapon again."""
        if one not in self.held:
            return
        session, (eid, own, _) = one.session, self.held.pop(one)
        weapon = session.ammo.get(strikes.HAND)
        strikes.disarm(session, self.FORM, own)
        if weapon:
            for path, value in ((["Equip_weaponUid", strikes.HAND], ""), (["Equip_showWeaponItems", strikes.HAND], None), (["Backpack_weaponData", weapon[0]], None)):
                session.set_attr(session.avatar_id, path, value)
        session.remove_entity(eid)

    def tired(self, one, now):
        """Whether he cannot hold it any more."""
        return one.session.combat.dead or strikes.HAND not in one.session.ammo or now > self.held[one][2]

    def show(self, one, now):
        """What one player has of them on his screen, and in his hands."""
        self.settle(one)
        for thing in self.lying:
            if one not in thing.things:
                x, y, z = thing.spot
                thing.things[one] = one.session.create_in_space("InteractWeaponEntity", {
                    "sunshinePrefabID": self.LOOKS, "belongEtsName": self.SCRIPT, "createTime": time.time(), "GuideUI_visible": 1,
                    **strikes.usable(self.PICK_UP, 0, None, pickUpLiteTransformID=int(self.FORM))}, (x, y + 0.5, z))
        if one in self.held and self.tired(one, now):
            self.put_down(one)

    def leave(self, one):
        """He does not take part any more."""
        self.put_down(one)
        for thing in self.lying:
            if eid := thing.things.pop(one, None):
                one.session.remove_entity(eid)

    # ---- what the client tells of his skills ----
    def cast(self, one, skill, number):
        """A skill of a player begins."""

    def flies(self, one, source, number):
        """Something of a player flies. source: the number of the skill or of the bullet that has made it."""
