"""Several players in the same mission (docs/crew.md).

A mission runs in the session of one player, the host. The others are its guests: they are in the same copy of the place (space_id), so they see each
other as in the open world (others.py), and they have the same things and enemies, with the same entity ids. Two rules do most of it:

- What a session tells its client about a shared thing goes to everybody who is there (told). It does not matter whose session says it.
- The state of the enemies (health, place, shields) is not copied: a guest has the very objects of the host (SHARED). So a hit is worked out in the
  session of who shoots, with his weapons and perks, and what is left of the enemy is the same for all.

Who plays together is not decided here (matches.py).

If the player of the host is gone, the mission goes on: his session stays without him, as an empty host (abandon)."""
import asyncio
import contextlib
import copy
import functools
import math
import time
import traceback

import bots
import gate
import others
import social

HAVEN = 100101
SHARED = "monsters", "full", "places", "parts", "in_space"
OF_SHIELDS = "on", "shinkas", "elites"
OWN = b"Avatar", b"PlayerAvatar", b"SparrowVehicle"  # classes that others.py shows to everybody by itself
APART = 1.2  # metres between two players when all are taken somewhere
CALLS = "Audio.PlayAudioByBank", "Task.StartEtsTaskNode", "Task.EndEtsTaskNode", "SetMonsterHpUI", "ScreenNotify"  # what the mission tells the player of the host, and is for all
PROPS = "Task_taskUIControlNodes", "Movie_curMovie"
KNOWN = 1.5  # seconds until the client knows a boss, before his health can be on the screen
KEPT = 300.0  # so long a place is held (held), and a PvP match goes on without any player, for one who may come back: a match takes about that long, and starting the game again 80 seconds (ours)
WAIT = 60.0  # seconds that a mission waits for somebody who is still loading. Ours
LOADS = 60.0  # seconds without a word from a host who is still loading until he counts as gone; else others.SILENT. Ours
LINE = 6.0  # seconds for a line that only the player of the host would have heard. Ours
FLOWS = "WorkFlow_workflowData"  # what something does at a moment: nothing for somebody who comes later, as in camps.py
FILM = 240.0  # seconds until a film is over that nobody says anything about, as in steps.py


class Journal:
    """How a mission is now, for somebody who comes when it has begun: what everybody has been told about what is there, without what is not true
    any more. The calls to a thing (entity_method) are not in it: they are for a moment."""
    def __init__(self):
        self.made, self.said, self.spots = {}, {}, {}  # by guid: how it came, [(path, whether it is a step, PropItem)] since then, where it is
        self.nodes, self.calls = {}, {}  # the objective on the screen: {node: [(path, value, oper)]}, {node: arguments of StartEtsTaskNode}
        self.music, self.bars = None, {}  # bars: {whose health the client shows, by entity id: arguments of SetMonsterHpUI}

    def props(self, guid, body):
        said = self.said.setdefault(guid, [])
        for item in gate.pb_parse(body).get(3, []):
            parts = gate.pb_parse(item)
            path = *parts.get(6, []), parts.get(2, [b""])[0]
            if FLOWS.encode() in path[0]:
                continue
            step = parts.get(1, [0])[0] not in range(gate.PROP_INT, gate.PROP_AMAP + 1)
            if not step:  # a new value: the one before does not matter, unless a step (one more, one less) has come after it
                since = max((n for n, (other, stepped, _) in enumerate(said) if stepped and other[0] == path[0]), default=-1)
                said[since + 1:] = [one for one in said[since + 1:] if one[0] != path]
            said.append((path, step, item))

    def gone(self, guid):
        for what in self.made, self.said, self.spots:
            what.pop(guid, None)

    def called(self, name, args):
        if name == "Task.StartEtsTaskNode":
            self.calls[args[0]] = args
        elif name == "Task.EndEtsTaskNode":
            self.calls.pop(args[0], None)
        elif name == "Audio.PlayAudioByBank":
            self.music = args
        elif name == "SetMonsterHpUI":
            self.bars[tuple(args[3])] = args

    def node(self, path, value, oper):
        if len(path) == 2 and value is None:
            self.nodes.pop(path[1], None)
        elif len(path) == 2:
            self.nodes[path[1]] = [(path, value, oper)]
        elif len(path) > 2 and path[1] in self.nodes:
            self.nodes[path[1]] = [one for one in self.nodes[path[1]] if one[0] != path or oper or one[2]] + [(path, value, oper)]

    def tell(self, guest):
        """All of it, as what this guest has missed (Crew.later)."""
        for guid, body in self.made.items():
            guest.crew.later(guest.send, "area_create_entity", body)
            if said := self.said.get(guid):
                guest.crew.later(guest.send, "update_aoi_props", gate.pb_field(1, guid) + b"".join(gate.pb_field(3, item) for _, _, item in said))
            if guid in self.spots:
                guest.crew.later(guest.send, "update_aoi_info", gate.pb_field(1, self.spots[guid]))
        for name, args in [*([("Audio.PlayAudioByBank", self.music)] if self.music else []), *(("Task.StartEtsTaskNode", args) for args in self.calls.values())]:
            guest.crew.later(functools.partial(guest.entity_call, name, *args, eid=guest.avatar_id))
        for args in self.bars.values():
            guest.crew.later(guest.crew.bar, args)
        for changes in self.nodes.values():
            for path, value, oper in changes:
                guest.crew.later(guest.set_attr, guest.avatar_id, path, value, oper)


def beside(position, yaw, number):
    """Where the player with this number stands, the host (0) in the middle: on his right, on his left, and so on. In the first part of the
    Leviathan two who arrived in one spot fell through the floor; beside each other they do not. DungeonData.bornPos has a fifth number, 3, which may be how far apart they stood; the distance is ours."""
    if not number:
        return position
    x, y, z = position
    away = APART * ((number + 1) // 2) * (1 if number % 2 else -1)
    return x + away * math.cos(yaw), y, z - away * math.sin(yaw)


def role(session):
    """Whose session it is, also after another login."""
    return str(session.avatar.get("roleid"))


class Crew:
    """The part of one session in it."""
    def __init__(self, session):
        self.session = session
        self.host, self.guests = None, []  # the session of the host, if this is a guest; the sessions of the guests, if it is the host
        self.things = {}  # of the host: {guid: entity id} of what all have
        self.journal = Journal()  # of the host: for somebody who comes later
        self.waiting = []  # of a guest who is still on his way: what he has missed
        self.alone, self.since = False, 0.0
        self.step = None  # of a guest: the step of the mission that he has heard of
        self.empty = False  # of the host: his player is gone, and the mission goes on for the guests
        self.seats = {}  # of the host: whose place is kept if he loses the connection, {role id: his session}. Who leaves by the door has none (Strikes.exit)
        self.film = None  # of a guest: the film that his client has finished with
        self.bots = bots.Bots(session)  # of the host: they take the empty places
        self.waits = None, 0.0  # of an empty host: the film or the line that is on, and since when
        self.door = False  # of the host: he leaves, and the others go on. With the next tick (step_out)

    # ---- who is in it ----
    @property
    def lead(self):
        return self.host or self.session

    def members(self):
        """Everybody, the host first."""
        host = self.lead
        return [*([] if host.crew.empty else [host]), *host.crew.guests]

    def others(self):
        return [one for one in self.members() if one is not self.session]

    def again(self):
        """Those who come along when the host starts the same once more."""
        guests = self.guests
        for one in guests:  # out of the old one before the new one begins. Else enter_space would take them out of the new one, as it is the same host
            one.crew.leave()
        self.guests = []
        return guests

    def take(self, guests, position, yaw, ex_data):
        """The host is on his way into a mission: the guests follow him, into the same copy of it."""
        host = self.session
        self.guests, self.things, self.journal, self.since = list(guests), {}, Journal(), time.monotonic()
        for number, guest in enumerate(guests, 1):
            guest.enter_space(host.spaceno, beside(position, yaw, number), yaw, ex_data, space_id=host.space_id)
            guest.crew.join(host)
        self.sit()

    def late(self, guest, gameplay_data):
        """The mission has begun, and somebody comes into it: beside the first one who is there, with all as it is now."""
        host = self.session
        one = next((one for one in self.members() if one.position and not one.combat.dead), None)
        spot, yaw = (one.position, one.yaw) if one else host.back or (host.position, host.yaw)  # if all are down: where they come back
        guest.enter_space(host.spaceno, beside(spot, yaw, len(self.members())), yaw, gameplay_data, space_id=host.space_id)
        guest.crew.join(host)
        self.guests.append(guest)
        self.sit()
        guest.guids.update({eid: guid for guid, eid in self.things.items()})
        self.journal.tell(guest)

    def sit(self):
        for one in self.members():
            self.seats[role(one)] = one

    def held(self):
        """Those who have lost the connection and are not back yet: for a while nobody else gets their place."""
        now, there = time.monotonic(), self.members()
        return [one for one in self.seats.values() if one not in there and now - one.last_seen < KEPT]

    def bar(self, args):
        """The health of a boss who was there before this guest. The client must know him first (courses.Acts.bar)."""
        me = self.session
        asyncio.get_running_loop().call_later(KNOWN, lambda: all(eid.encode() in me.guids for eid in args[3]) and me.entity_call("SetMonsterHpUI", *args, eid=me.avatar_id))

    def join(self, host):
        guest, self.host, self.waiting = self.session, host, []
        for name in SHARED:
            setattr(guest, name, getattr(host, name))
        for name in OF_SHIELDS:
            setattr(guest.shields, name, getattr(host.shields, name))
        guest.enemies, guest.combat.bullets, guest.prey = host.enemies, host.combat.bullets, host.prey
        guest.mission = None  # the story is the host's
        guest.log(f"crew: with {host.avatar.get('name')} in {host.dungeon}")

    def leave(self):
        """This player goes somewhere else. Without the host the mission is over for all. To be called before anything of the place is thrown away:
        a guest must not do that to what belongs to the host."""
        if heir := self.session.strikes.ironbar.heir():
            self.pass_on(heir)
        host, guests = self.host, self.guests
        for one in [self.session] if host else [guest for guest in guests if guest.crew.host is self.session]:  # what he carries stays there
            acts = (host or self.session).acts
            one.strikes.put_back()
            acts.dead(one)
            if host:
                acts.revived(one)
                one.leviathan.goes()
        if host and self.waiting is None:  # the objective goes from the screen. If the host leaves, each guest does this on his way home
            me = self.session
            if host.strikes.node:
                me.set_attr(me.avatar_id, ["Task_taskUIControlNodes", host.strikes.node], None)
            if host.node:
                me.entity_call("Task.EndEtsTaskNode", host.node, True, eid=me.avatar_id)
        self.host, self.guests, self.waiting, self.seats = None, [], [], {}
        self.bots.leave()
        if host:
            guest, fresh = self.session, type(self.session.enemies)(self.session)
            host.crew.guests = [one for one in host.crew.guests if one is not guest]
            host.enemies.forget(guest)
            for name in SHARED:
                setattr(guest, name, {})
            for name in OF_SHIELDS:
                setattr(guest.shields, name, type(getattr(guest.shields, name))())
            guest.enemies, guest.combat.bullets, guest.prey = fresh, {}, type(guest.prey)(guest)
            for eid in host.crew.things.values():
                guest.guids.pop(eid, None)
        self.things, self.journal = {}, Journal()
        for guest in guests:
            guest.log("crew: the host has left")
            guest.crew.home()

    def pass_on(self, heir):
        """The host leaves a PvP match, and it goes on: from now on it runs in the session of this guest. What all have stays the same for the clients.
        A match has no enemies and no story, so there is not more to it than this; a strike has much more, so there it is over for all."""
        me, new = self.session, heir.crew
        me.log(f"crew: {heir.avatar.get('name')} takes over the match")
        rest = [one for one in self.guests if one is not heir]
        new.host, new.guests, new.waiting, new.empty, new.waits = None, rest, [], False, (None, 0.0)
        new.things, new.journal, new.since, new.seats = self.things, self.journal, self.since, self.seats
        heir.enemies, heir.prey = type(me.enemies)(heir), type(me.prey)(heir)
        self.bots.pass_on(new.bots)
        me.strikes.pass_on(heir.strikes)
        for one in rest:
            waiting = one.crew.waiting  # who is still loading keeps what he has missed
            one.crew.join(heir)
            one.crew.waiting = waiting
            one.strikes.lead = heir.strikes
        for name in SHARED:  # they belong to the others now
            setattr(me, name, {})
        for name in OF_SHIELDS:
            setattr(me.shields, name, type(getattr(me.shields, name))())
        me.combat.bullets = {}
        for eid in self.things.values():
            me.guids.pop(eid, None)
        self.guests, self.things, self.journal, self.seats = [], {}, Journal(), {}

    def home(self):
        """The host has left: this guest goes to Haven, as with Strikes.exit."""
        self.session.strikes.exit()

    def go(self, position, yaw=0.0):
        """Everybody to one spot, at the beginning of the mission."""
        for number, one in enumerate((self.session, *self.here())):
            one.teleport(beside(position, yaw, number), yaw)

    def ready(self):
        """Whether the mission can begin: everybody is there, or it has waited long enough."""
        return all(one.arrived for one in self.guests) or time.monotonic() > self.since + WAIT

    def arrived(self):
        """A guest stands in the mission: he gets what he has missed, and the loading screen closes. Not before the host is there (called): what
        comes at that moment, the film at the start, the client shows only when the screen closes after it."""
        guest, missed, self.waiting = self.session, self.waiting, None
        for what, *args in missed or ():
            what(*args)
        if self.host.arrived:
            guest.entity_call("Match.MatchLoaded", eid=guest.avatar_id)

    def moved(self):
        """A guest is in another place now. For the mission it is as good as if the host were there; when he falls, or finds no way, that is his own."""
        guest, host = self.session, self.host
        step = host.story[host.step] if 0 <= host.step < len(host.story) else {}
        guest.platforms.all = host.platforms.all
        if not host.strikes.game:  # those set it for each
            guest.back = host.back
        if self.step != host.step:
            self.step, guest.way = host.step, (math.inf, 0.0, 0.0)
        if guest.combat.dead or host.watching or not step:
            return
        if guest.position[1] < host.floor and host.back and time.monotonic() > guest.fell + 2:
            guest.fell = time.monotonic()
            guest.log("crew: fell, back to the last checkpoint")
            if guest.strikes.legendary:
                guest.combat.fall(*host.back)
            else:
                guest.teleport(*host.back)
        elif "go" in step and host.arrived:
            if math.dist(guest.position, step["at"]) >= step.get("range", 4):
                guest.search_way(step)
            elif not host.taking and host.acts.brings(step, guest):
                host.there()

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
        if self.alone or not (self.host or self.guests or getattr(self.session, "dungeon", None)):  # it has none at all until he is in his first place
            return
        things, journal = self.lead.crew.things, self.lead.crew.journal
        if method == "area_create_entity":
            said = gate.pb_parse(body)
            if said[1][0] in OWN:
                return
            eid, guid = said[2][0], said[3][0]
            things[guid] = eid
            journal.gone(guid)
            journal.made[guid] = body
            for one in self.others():
                one.guids[eid] = guid
        elif method in ("entity_method", "update_aoi_props"):
            said = gate.pb_parse(body)
            if said[2 if method == "entity_method" else 1][0] not in things:
                return
            if method == "update_aoi_props":
                journal.props(said[1][0], body)
        elif method == "update_aoi_info":
            spots = {gate.pb_parse(one)[1][0]: one for one in gate.pb_parse(body).get(1, [])}
            spots = {guid: one for guid, one in spots.items() if guid in things}
            journal.spots.update(spots)
            body = b"".join(gate.pb_field(1, one) for one in spots.values())
            if not body:
                return
        elif method == "update_aoi_guid":
            guid = gate.pb_parse(body).get(5, [None])[0]
            if guid not in things:
                return
            eid = things.pop(guid)
            journal.gone(guid)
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
        if not self.host and eid == self.session.avatar_id:
            self.journal.called(name, args)
        if self.guests and name in CALLS and eid == self.session.avatar_id:
            for guest in self.guests:
                guest.crew.later(functools.partial(guest.entity_call, name, *args, eid=guest.avatar_id))
        elif name == "Match.MatchLoaded" and eid == self.session.avatar_id:  # those who were there before him have waited for this (arrived)
            for guest in self.guests:
                if guest.arrived and guest.crew.waiting is None:
                    guest.entity_call(name, eid=guest.avatar_id)

    def set(self, path, value, oper):
        self.session.strikes.fireteam.changed(path, value, oper)
        if not self.host and path[0] == "Task_taskUIControlNodes":
            self.journal.node(path, value, oper)
        if self.guests and path[0] in PROPS:
            for guest in self.guests:
                if path == ["Movie_curMovie", "movieID"] and value:
                    guest.crew.film = None
                guest.crew.later(guest.set_attr, guest.avatar_id, path, value, oper)

    def here(self):
        """The guests who are there."""
        return [one for one in self.guests if one.arrived and one.position]

    def standing(self):
        """Of all: who can be attacked."""
        return [one for one in (self.session, *self.here()) if not one.combat.dead]

    def wipe(self):
        """A raid mistake sends the standing team back to the current checkpoint."""
        if self.session.back:
            for player in self.standing():
                player.combat.fall(*self.session.back)

    # ---- without the player of the host ----
    def silent(self, now):
        """The player of the host has lost the connection, or closed the game. Who is loading says nothing for longer."""
        me = self.session
        return bool((self.guests or me.strikes.ironbar.kept) and me.dungeon and not self.empty
                    and now - me.last_seen > (others.SILENT if me.arrived and me.settled else LOADS))

    def abandon(self):
        """The player of the host is gone. The mission is in his session, with everything that belongs to it, so that stays, with nobody in it:
        nothing is sent to him, and he counts as dead and not as one of them. Where the guests are, he is (carry_on). What it still earns goes
        into a copy of his save that nobody keeps."""
        me = self.session
        me.log("crew: the player of the host is gone, the mission goes on without him")
        for what in (me.strikes.put_back, lambda: me.acts.dead(me), me.leviathan.goes, me.platforms.get_off):
            try:
                what()
            except Exception as e:  # what he leaves behind must not keep the others from going on
                me.log(f"crew: error {type(e).__name__}: {e}\n{traceback.format_exc()}")
        # Silent from now on, also if he has logged in again. Not longer than that: a fireteam keeps his place for a while
        self.empty, me.last_seen = True, min(me.last_seen, time.monotonic() - others.SILENT)
        me.snd_buf = {}  # not clear(): step_out still needs what is in it
        me.combat.dead = True
        gate.set_aside(str(me.avatar.get("roleid")), me.avatar)
        for group in me.enemies.groups:
            for enemy in group.members:
                if enemy.wait == math.inf and not enemy.waits:  # it waited for a word of his client
                    me.enemies.ready(enemy.eid)

    def goes_on(self):
        """Whether the mission can go on when the host leaves by the door. A PvP match does it in its own way (pass_on), and in Shifting Gates each
        has his own course."""
        me = self.session
        return bool(self.guests and me.dungeon and me.strikes.gameplay and not self.empty and me.arrived and me.settled
                    and not me.avatar.get("lent") and me.strikes.game not in (me.strikes.ironbar, me.trove))

    def step_out(self):
        """The host leaves by the door. The mission stays in his session as if he had lost the connection (abandon), and he gets a new one, as if he had
        logged in again, only that his client does not notice: it keeps its connection and its player. For it he is a guest who leaves. Only between
        two messages of his client (GateProtocol.ticker), because the new session goes on reading where the old one has stopped."""
        me, self.door = self.session, False
        if not self.goes_on():
            return me.strikes.exit()
        for part in me.perks, me.feats, me.abilities.osiris, me.abilities.corruption, me.traits:  # what the client shows of them goes
            part.reset()
        unread, dead, life = me.snd_buf, me.combat.dead, dict(me.combat.life)
        self.abandon()
        new = type(me)(me.proto, me.addr, me.prefix)
        for name in gate.LINK:
            setattr(new, name, getattr(me, name))
        new.snd_buf, new.guids = unread, dict(me.guids)
        keys = me.proto.sessions
        key = next(key for key, one in keys.items() if one is me)
        keys[key], keys[key, "mission", id(me)] = new, me
        new.mute = True
        new.avatar_login(int(me.avatar["roleid"]), me.avatar_id)
        new.mute = False
        for aid in [aid for aid, one in social.sessions.items() if one is me]:
            social.sessions[aid] = new
        me.strikes.fireteam.move(new)
        for name in "spaceno", "space_id", "copy", "dungeon", "position", "yaw", "scripts", "people", "free", "landed", "arrived", "settled":
            setattr(new, name, getattr(me, name))
        new.rewards.ground, me.rewards.ground = me.rewards.ground, {}
        new.combat.dead, new.combat.life, new.strikes.fresh = dead, life, False
        new.abilities.known = copy.deepcopy(me.abilities.known)  # what his client has of them, and not what it would have after a login
        new.crew.join(me)
        new.crew.waiting = None
        new.strikes.join(me.strikes)
        new.strikes.exit()

    @property
    def finished(self):
        """Of an empty host: nobody is left, or the mission is over. A PvP match waits (KEPT) for who has lost the connection."""
        return self.empty and not self.guests and not (self.session.strikes.ironbar.kept and time.monotonic() - self.session.last_seen < KEPT)

    def speaker(self):
        """The guest whose client says what else that of the host does: where the enemies are, and that somebody is where the mission wants him.
        The first who is alive and has loaded; if there is none, the first who is there at all."""
        now = time.monotonic()
        there = [one for one in self.here() if now - one.last_seen < others.SILENT]
        return min(there, key=lambda one: (one.combat.dead, not one.settled), default=None)

    @property
    def down(self):
        """Whether the one whom the mission waits for is dead. If its host is gone (abandon) that is a guest, or it would wait for ever."""
        one = self.speaker() if self.empty else self.session
        return one is None or bool(one.combat.dead)

    @property
    def speaks(self):
        """Whether the mission listens to this client about the enemies: that of the host, or of one guest if he is gone (`speaker`)."""
        return not self.host or self.host.crew.empty and self.host.crew.speaker() is self.session

    def carry_on(self):
        """An empty host, ten times a second: he follows a guest (`speaker`), and does what his client would have done."""
        me, guest = self.session, self.speaker()
        me.combat.dead = True
        if guest is None:
            return
        if not me.arrived:
            me.cs_Space__OnTeleportDone(me.avatar_id)
        if not me.settled:
            me.cs_Space__OnTeleportDoneSec(me.avatar_id)
        if me.position != guest.position:
            me.position, me.yaw, me.landed = guest.position, guest.yaw, guest.landed
            me.gets_somewhere()
        step = me.story[me.step] if 0 <= me.step < len(me.story) else {}
        film, now = step.get("movie") or me.strikes.film, time.monotonic()
        if (film or me.spoken) != self.waits[0]:
            self.waits = film or me.spoken, now
        elif film and (any(one.crew.film == film for one in self.guests) or now > self.waits[1] + FILM):
            me.cs_Movie__PlayMontageOver(me.avatar_id, film)
        elif not film and me.spoken and now > self.waits[1] + LINE:
            me.said(me.spoken)

