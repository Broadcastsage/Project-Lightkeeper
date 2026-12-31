"""The enemies of the open world, the same ones for everybody in the same copy of a place (docs/others.md, "The same enemies").

Each group of enemies that belongs to the place (enemies.level_groups) has one owner: the session of the player who came near it first. It thinks for
the group, as it always has for a player who is alone. Who comes near later makes none of his own, but is a guest of that group: he gets it as it is at
that moment, with the same entity ids. From then on it is as in a mission with several players (crew.py), only for one group and not for a whole place:

- What a session tells its client about such an enemy goes to all who have it (told).
- Health is kept equal (props), the shield is the same object for all, and the owner says where they stand.
- When the owner goes away or his connection is lost, the group goes on with one of the guests (hand_over).

Everything else stays each player's own: the enemies of his quests, chests, characters and what the dead leave behind. Who plays offline, or in a
mission, or in another copy, has no part in it (copies.players)."""
import contextlib
import itertools
import math
import time

import combat
import copies
import gate

ENEMIES = "Monster", "CompositeMonster"
SILENT = 15.0  # seconds without a word from a client: nobody goes for that player any more (as in others.py)
FLOWS = "WorkFlow_workflowData"  # what an enemy does at a moment: nothing for somebody who comes later


def of(enemy):
    """The group of the place that an enemy belongs to. None: it is only for this player, or for his mission."""
    return getattr(enemy, "group", None)


def lands(what):
    """Whether this part of a blow is a grenade that comes down (Combat.land)."""
    return getattr(what, "__func__", None) is combat.Combat.land


def people(group):
    """The sessions of those who have a group, its owner first."""
    return [group.owner, *group.guests] if group is not None and group.owner else []


FIGHTS = itertools.count(1)


class Camps:
    """The part of one session in it."""
    def __init__(self, session):
        self.session = session
        self.visits = {}  # number of a group in this place -> the group, which somebody else owns
        self.shared = {}  # guid -> (entity id, group), of the enemies that others have, too
        self.notes = {}  # entity id -> (class, its properties now, what has changed inside of them): for those who come later
        self.alone = False

    # ---- what an enemy is like now ----
    def made(self, eid, cls, props):
        if cls in ENEMIES and (not self.session.dungeon or self.session.trove.shared):
            self.notes[eid] = cls, dict(props), {}

    def props(self, eid, props):
        """Properties of an enemy have changed."""
        if note := self.notes.get(eid):
            note[1].update(props)
            for path in [path for path in note[2] if path[0] in props]:
                del note[2][path]
            if "hp" in props:
                for one in self.others(self.session.guids.get(eid)):
                    one.monsters[eid] = props["hp"]
                group = of(self.session.enemies.find(eid)) if props["hp"] <= 0 else None
                if group and self.dead(group):  # from now on, not from when the bodies are gone: somebody could come before that
                    group.back = time.monotonic() + group.rest
                    group.owner.camps.died(group)

    def attr(self, eid, path, value, oper):
        if (note := self.notes.get(eid)) and path[0] != FLOWS:
            note[2].pop(tuple(path), None)
            if value is not None:
                note[2][tuple(path)] = value, oper

    # ---- who hears what ----
    @contextlib.contextmanager
    def only(self):
        """What is said in here is for this client alone."""
        before, self.alone = self.alone, True
        try:
            yield
        finally:
            self.alone = before

    def others(self, guid):
        """Those who have this enemy, too."""
        _, group = self.shared.get(guid, (None, None))
        return [one for one in people(group) if one is not self.session and guid in one.camps.shared]

    def told(self, method, body, quiet=False):
        if self.alone or not self.shared:
            return
        if method == "update_aoi_info":
            parts = {}
            for info in gate.pb_parse(body).get(1, []):
                for one in self.others(gate.pb_parse(info)[1][0]):
                    parts.setdefault(one, []).append(gate.pb_field(1, info))
            for one, infos in parts.items():
                one.send(method, b"".join(infos), quiet)
        elif method in ("entity_method", "update_aoi_props"):
            for one in self.others(gate.pb_parse(body)[2 if method == "entity_method" else 1][0]):
                one.send(method, body, quiet)
        elif method == "update_aoi_guid":
            guid = gate.pb_parse(body).get(5, [None])[0]
            for one in self.others(guid):
                one.camps.drop(self.shared[guid][0])
                one.send(method, gate.pb_field(1, one.guids[one.avatar_id]) + gate.pb_field(5, guid), quiet)

    # ---- coming ----
    def visit(self, mine):
        """The player is near a group that is not there for him. If somebody else in this copy has it, he joins. mine: his own one, which stays
        empty as long as that lasts."""
        session = self.session
        if mine.key is None or session.dungeon:
            return False
        for one in copies.players(session, session.spaceno).get(copies.number(session), ()):
            if not one.dungeon:  # also somebody who is on his way to another spot of this place: his groups are there
                for group in one.enemies.groups:
                    if group.key == mine.key and group.owner is one and any(one.monsters.get(e.eid, 0) > 0 for e in group.members):
                        self.join(group)
                        return True
        return False

    def join(self, group):
        group.guests.append(self.session)
        self.visits[group.key] = group
        self.grown(group)
        self.session.log(f"camps: group {group.key} of {group.owner.avatar.get('name')}")
        self.session.enemies.report()

    # ---- the enemies of a fight that several players have together (frontlines.py) ----
    def share(self, group, kind):
        """A group that has just come (enemies.come) can be there for others, too. Who has it is decided by follow. kind: what it belongs to."""
        group.key, group.owner = f"{kind} {next(FIGHTS)}", self.session
        for enemy in group.members:
            for one in (enemy, *enemy.parts):
                one.group = group

    def follow(self, groups, kind):
        """The player has these groups, and no others of this kind. The other kinds, which can be in the same area, look after their own."""
        for key in [key for key, group in self.visits.items() if isinstance(key, str) and key.startswith(f"{kind} ") and group not in groups]:
            self.quit(key)
        for group in groups:
            if group.owner is not self.session and group.key not in self.visits and any(group.owner.monsters.get(e.eid, 0) > 0 for e in group.members):
                self.join(group)

    @staticmethod
    def over(group):
        """A group that does not come back is gone."""
        for one in group.guests:
            one.camps.visits.pop(group.key, None)
        for one in people(group):
            one.camps.shared = {guid: said for guid, said in one.camps.shared.items() if said[1] is not group}
        group.guests.clear()

    def grown(self, group):
        """Everybody gets those of a group that he does not have yet."""
        owner = group.owner
        if not group.guests:
            return
        alive = [e for e in group.members if owner.monsters.get(e.eid, 0) > 0]
        for enemy in alive:
            for one in (enemy, *enemy.parts):
                guid = owner.guids[one.eid]
                owner.camps.shared[guid] = one.eid, group
        for guest in group.guests:
            for enemy in alive:
                if enemy.eid not in guest.guids:
                    guest.camps.take(group, enemy)

    def take(self, group, enemy):
        """This client gets an enemy as it is now."""
        session, owner = self.session, group.owner
        for one in (enemy, *enemy.parts):
            eid, guid = one.eid, owner.guids[one.eid]
            cls, props, _ = self.notes[eid] = owner.camps.notes[eid]  # the same object: whoever changes something, it stays right
            session.guids[eid], self.shared[guid] = guid, (eid, group)
            if eid in owner.parts:
                session.parts[eid] = owner.parts[eid]
            session.in_space[eid] = session.space_entity(cls, {**props, "rotation": [0.0, math.degrees(enemy.yaw), 0.0]}, enemy.pos, eid, guid)
            session.send("area_create_entity", session.in_space[eid])
            for number in [rest[0] for _, what, *rest in one.strike if lands(what)]:  # a grenade that is in the air already can hit him, too
                if number in owner.combat.bullets:
                    session.combat.bullets[number] = owner.combat.bullets[number]
        session.monsters[enemy.eid], session.full[enemy.eid] = owner.monsters[enemy.eid], owner.full[enemy.eid]
        session.places[enemy.eid] = enemy.pos
        for name in ("on", "shinkas"):
            if enemy.eid in (theirs := getattr(owner.shields, name)):
                getattr(session.shields, name)[enemy.eid] = theirs[enemy.eid]
        with self.only():
            for one in (enemy, *enemy.parts):
                for path, (value, oper) in list(self.notes[one.eid][2].items()):
                    session.set_attr(one.eid, list(path), value, oper)

    def guest(self, eid):
        """Whether somebody else thinks for this enemy."""
        return any(e.eid == eid for group in self.visits.values() for enemy in group.members for e in (enemy, *enemy.parts))

    def again(self, eid):
        """The client has lost an enemy that is there. It gets it as it is now, not as it was at first."""
        enemy = self.session.enemies.find(eid)
        if not enemy or eid not in self.notes or eid not in self.session.places:
            return False
        cls, props, changed = self.notes[eid]
        self.session.in_space[eid] = self.session.space_entity(
            cls, {**props, "rotation": [0.0, math.degrees(enemy.yaw), 0.0]}, enemy.pos, eid, self.session.guids[eid])
        self.session.send("area_create_entity", self.session.in_space[eid])
        with self.only():
            for path, (value, oper) in list(changed.items()):
                self.session.set_attr(eid, list(path), value, oper)
        return True

    # ---- while he is there ----
    def stay(self, group, away, far):
        """Once in each tick of a guest."""
        if away > far:
            self.quit(group.key)
            return
        self.look(group)

    def look(self, group):
        for enemy in group.members:
            if enemy.eid in self.session.places:
                self.session.places[enemy.eid] = enemy.pos

    def harder(self, enemy):
        """An enemy has the level of the player who came first. It hits everybody as one of his own level would. That is ours."""
        if of(enemy) is None or enemy.level == self.session.combat.level:
            return 1.0
        prefab, scene = combat.table("BasePrefab/MonsterPrefab").get(enemy.prefab_id, {}), self.session.combat.scene
        return combat.strength(prefab, scene, self.session.combat.level) / max(0.01, combat.strength(prefab, scene, enemy.level))

    def stronger(self, enemy):
        """And everybody takes as big a share of its health as he would from one of his own level."""
        if of(enemy) is None or enemy.level == self.session.combat.level:
            return 1.0
        full = self.session.full.get(enemy.eid) or 1.0
        return full / max(1.0, combat.health(enemy.prefab_id, self.session.combat.scene, self.session.combat.level))

    def killed(self, enemy):
        """This player has killed it. Who has hurt it as well gets something, too: loot of his own, and it counts for him."""
        for one in enemy.by - {self.session}:
            if one in people(enemy.group) and one.arrived:
                one.log(f"camps: helped with {enemy.prefab_id}")
                one.rewards.leave(enemy.prefab_id, enemy.pos)
                one.season.happened("KillMonster")

    def bury(self, enemy, group):
        """The dead one goes, for all who still have it, even if the one who killed it is not here any more."""
        for one in people(group) or [self.session]:
            if enemy.eid in one.guids:
                one.remove_entity(enemy.eid)

    # ---- going ----
    def drop(self, eid):
        """This session does not have an enemy any more. The client knows already, or somebody else tells it."""
        session = self.session
        self.gone(eid, session.guids.pop(eid, None))
        for name in ("in_space", "monsters", "full", "places", "parts"):
            getattr(session, name).pop(eid, None)
        session.shields.remove(eid)

    def gone(self, eid, guid):
        self.notes.pop(eid, None)
        self.shared.pop(guid, None)

    def without(self, group, say):
        """The player loses sight of a group that goes on without him, and its shots cannot hit him any more."""
        shots = self.session.combat.bullets
        for number in [number for number, shot in shots.items() if shot[0] and of(shot[0]) is group]:
            del shots[number]
        for enemy in group.members:
            if enemy.eid not in self.session.guids:
                continue
            if say:
                with self.only():
                    self.session.remove_entity(enemy.eid)
            else:
                for one in (*enemy.parts, enemy):
                    self.drop(one.eid)

    def quit(self, key, say=True):
        """A guest goes."""
        group = self.visits.pop(key)
        group.guests.remove(self.session)
        self.without(group, say)
        group.owner.enemies.forget(self.session)
        if not group.guests:
            group.owner.camps.shared = {guid: one for guid, one in group.owner.camps.shared.items() if one[1] is not group}
        if say:
            self.session.enemies.report()

    def hand_over(self, group, say=True):
        """The owner goes: the nearest guest is the owner now."""
        old, enemies = self.session, self.session.enemies
        there = enemies.here(group) or group.guests
        heir = min(there, key=lambda one: math.dist(one.position or group.points[0], group.points[0]))
        old.log(f"camps: group {group.key} goes to {heir.avatar.get('name')}")
        group.guests.remove(heir)
        del heir.camps.visits[group.key]
        theirs = heir.enemies.groups
        if group.once:
            theirs.append(group)
            enemies.groups.remove(group)
        else:  # each of them has a place for it, which is empty while somebody else thinks for the group
            theirs[next(i for i, one in enumerate(theirs) if one.key == group.key)] = group
            enemies.groups[enemies.groups.index(group)] = mine = group.empty()
            mine.owner = old
        group.owner = heir
        for enemy in group.members:
            if enemy.walker:
                enemy.walker.session = heir
            enemy.wait = min(enemy.wait, time.monotonic() + 2)
            for one in (enemy, *enemy.parts):
                one.eyes.pop(None, None)
                if heir in one.eyes:
                    one.eyes[None] = one.eyes.pop(heir)
                lost = one.whom is None
                if lost or one.whom is heir:
                    one.whom = None
                # its calls are those of the old owner. It breaks off its blow, but a grenade in the air still lands
                thrown = [(when, heir.combat.land, *rest) for when, what, *rest in one.strike if lands(what)]
                if one.strike and one.eid in heir.guids:
                    heir.combat.interrupt(one)
                one.strike[:] = thrown
                old.combat.aims.pop(one.eid, None)
                if lost and group.alert and one.eid in heir.guids:
                    heir.set_props(one.eid, {"targetID": heir.avatar_id.decode()})
        self.without(group, say)
        if not group.guests:
            heir.camps.shared = {guid: one for guid, one in heir.camps.shared.items() if one[1] is not group}
        for one in (heir, *([old] if say else [])):
            one.enemies.report()

    def part(self):
        """The player leaves the place, or the game. To be called while he is still in it."""
        for key in list(self.visits):
            self.quit(key, say=False)
        for group in list(self.session.enemies.groups):
            if group.owner is self.session:
                if group.guests:
                    self.hand_over(group, say=False)
        self.shared, self.notes = {}, {}

    # ---- when they come back ----
    @staticmethod
    def dead(group):
        return bool(group.members) and not any(group.owner.monsters.get(e.eid, 0) > 0 for e in group.members)

    def board(self):
        """When each group that was killed comes back, in this copy of the place: {number of the group: when}."""
        known = self.session.proto.__dict__.setdefault("camps", {})
        return known.setdefault((self.session.spaceno, copies.number(self.session)), {})

    def arrive(self):
        """Who is alone in a place finds everything there, as always."""
        if not self.session.offline and not copies.players(self.session, self.session.spaceno).get(copies.number(self.session)):
            self.board().clear()

    def died(self, group):
        if group.key is not None and not group.once and not self.session.offline:
            self.board()[group.key] = group.back

    def due(self, group):
        """When a group can be there again."""
        return group.back if group.key is None or self.session.offline else max(group.back, self.board().get(group.key, 0.0))
