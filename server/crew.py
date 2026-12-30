"""Several players in the same mission (docs/crew.md).

A mission runs in the session of one player, the host. The others are its guests: they are in the same copy of the place (space_id), so they see each
other as in the open world (others.py), and they have the same things and enemies, with the same entity ids. Two rules do most of it:

- What a session tells its client about a shared thing goes to everybody who is there (told). It does not matter whose session says it.
- The state of the enemies (health, place, shields) is not copied: a guest has the very objects of the host (SHARED). So a hit is worked out in the
  session of who shoots, with his weapons and perks, and what is left of the enemy is the same for all.

Who forms a fireteam is not decided here. DRGATE_CREW=1 is for tests: whoever starts a strike takes everybody along who is in the same copy of the
place."""
import contextlib
import functools
import os
import time

import copies
import gate

HAVEN = 100101
SHARED = "monsters", "full", "places", "parts", "in_space"
OF_SHIELDS = "on", "shinkas", "elites"
OWN = b"Avatar", b"PlayerAvatar", b"SparrowVehicle"  # classes that others.py shows to everybody by itself
CALLS = "Audio.PlayAudioByBank",  # what the mission tells the player of the host, and is for all
PROPS = "Task_taskUIControlNodes",
WAIT = 60.0  # seconds that a mission waits for somebody who is still loading. Ours


class Crew:
    """The part of one session in it."""
    def __init__(self, session):
        self.session = session
        self.host, self.guests = None, []  # the session of the host, if this is a guest; the sessions of the guests, if it is the host
        self.things = {}  # of the host: {guid: entity id} of what all have
        self.waiting = []  # of a guest who is still on his way: what he has missed
        self.alone, self.since = False, 0.0

    # ---- who is in it ----
    @property
    def lead(self):
        return self.host or self.session

    def members(self):
        """Everybody, the host first."""
        host = self.lead
        return [host, *host.crew.guests]

    def others(self):
        return [one for one in self.members() if one is not self.session]

    def gather(self):
        """Those who come along when this player starts a mission."""
        me = self.session
        if me.dungeon:  # once more
            guests, self.guests = self.guests, []
            return guests
        if os.environ.get("DRGATE_CREW") != "1" or getattr(me, "spaceno", None) is None:
            return []
        return [one for one in copies.players(me, me.spaceno).get(copies.number(me), []) if one.arrived and not one.crew.guests]

    def take(self, guests, position, yaw, ex_data):
        """The host is on his way into a mission: the guests follow him, into the same copy of it."""
        host = self.session
        self.guests, self.things, self.since = list(guests), {}, time.monotonic()
        for guest in guests:
            guest.enter_space(host.spaceno, position, yaw, ex_data, space_id=host.space_id)
            guest.crew.join(host)

    def join(self, host):
        guest, self.host, self.waiting = self.session, host, []
        for name in SHARED:
            setattr(guest, name, getattr(host, name))
        for name in OF_SHIELDS:
            setattr(guest.shields, name, getattr(host.shields, name))
        guest.enemies, guest.combat.bullets = host.enemies, host.combat.bullets
        guest.mission = None  # the story is the host's
        guest.log(f"crew: with {host.avatar.get('name')} in {host.dungeon}")

    def leave(self):
        """This player goes somewhere else. Without the host the mission is over for all. To be called before anything of the place is thrown away:
        a guest must not do that to what belongs to the host."""
        host, guests = self.host, self.guests
        for one, node in ([(self, host.strikes.node)] if host else [(guest.crew, self.session.strikes.node) for guest in guests]):
            if node and one.waiting is None:  # the objective goes from the screen
                one.session.set_attr(one.session.avatar_id, ["Task_taskUIControlNodes", node], None)
        self.host, self.guests, self.waiting = None, [], []
        if host:
            guest, fresh = self.session, type(self.session.enemies)(self.session)
            host.crew.guests = [one for one in host.crew.guests if one is not guest]
            for name in SHARED:
                setattr(guest, name, {})
            for name in OF_SHIELDS:
                setattr(guest.shields, name, type(getattr(guest.shields, name))())
            guest.enemies, guest.combat.bullets = fresh, {}
            for eid in host.crew.things.values():
                guest.guids.pop(eid, None)
        self.things = {}
        for guest in guests:
            guest.log("crew: the host has left")
            guest.crew.home()

    def home(self):
        guest = self.session
        guest.entity_call("Dungeon.LeaveDungeon", guest.dungeon, eid=guest.avatar_id)
        guest.set_props(guest.avatar_id, {"Dungeon_dgNo": 0})
        guest.enter_space(HAVEN, gate.SPAWN, 0.0)

    def go(self, position, yaw=0.0):
        """Everybody to one spot, at the beginning of the mission."""
        for one in (self.session, *self.here()):
            one.teleport(position, yaw)

    def ready(self):
        """Whether the mission can begin: everybody is there, or it has waited long enough."""
        return all(one.arrived for one in self.guests) or time.monotonic() > self.since + WAIT

    def arrived(self):
        """A guest stands in the mission: he gets what he has missed, and the loading screen closes."""
        guest, missed, self.waiting = self.session, self.waiting, None
        for what, *args in missed or ():
            what(*args)
        guest.entity_call("Match.MatchLoaded", eid=guest.avatar_id)

    # ---- what all see ----
    @contextlib.contextmanager
    def only(self):
        """What is said in here is an answer to this client alone."""
        before, self.alone = self.alone, True
        try:
            yield
        finally:
            self.alone = before

    def told(self, method, body, quiet=False):
        """This session has told its client something. If it is about a thing that all have, the others hear it, too."""
        if self.alone or not (self.host or self.guests):
            return
        things = self.lead.crew.things
        if method == "area_create_entity":
            said = gate.pb_parse(body)
            if said[1][0] in OWN:
                return
            eid, guid = said[2][0], said[3][0]
            things[guid] = eid
            for one in self.others():
                one.guids[eid] = guid
        elif method in ("entity_method", "update_aoi_props"):
            said = gate.pb_parse(body)
            if said[2 if method == "entity_method" else 1][0] not in things:
                return
        elif method == "update_aoi_info":
            body = b"".join(gate.pb_field(1, one) for one in gate.pb_parse(body).get(1, []) if gate.pb_parse(one)[1][0] in things)
            if not body:
                return
        elif method == "update_aoi_guid":
            guid = gate.pb_parse(body).get(5, [None])[0]
            if guid not in things:
                return
            eid = things.pop(guid)
            for one in self.others():
                one.guids.pop(eid, None)
                one.crew.hear(method, gate.pb_field(1, one.guids[one.avatar_id]) + gate.pb_field(5, guid), quiet)
            return
        else:
            return
        for one in self.others():
            one.crew.hear(method, body, quiet)

    def hear(self, method, body, quiet):
        self.later(self.session.send, method, body, quiet)

    def later(self, what, *args):
        """Now, or as soon as this guest is there. Nothing may be left out: the client reports an error when a part of something changes that it has
        never got."""
        if self.waiting is not None and self.host:
            self.waiting.append((what, *args))
        else:
            what(*args)

    def called(self, name, args, eid):
        """The mission has told the player of the host something that is for all."""
        if self.guests and name in CALLS and eid == self.session.avatar_id:
            for guest in self.guests:
                guest.crew.later(functools.partial(guest.entity_call, name, *args, eid=guest.avatar_id))

    def set(self, path, value, oper):
        if self.guests and path[0] in PROPS:
            for guest in self.guests:
                guest.crew.later(guest.set_attr, guest.avatar_id, path, value, oper)

    def here(self):
        """The guests who are there."""
        return [one for one in self.guests if one.arrived and one.position]

    def standing(self):
        """Of all: who can be attacked."""
        return [one for one in (self.session, *self.here()) if not one.combat.dead]

