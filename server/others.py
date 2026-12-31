"""The other players: whoever is in the same place is an entity of the class Avatar for this client.

Once a second (tick) we compare who is there with who is shown. So coming, going, travelling and a lost connection are one case. In between, what
changes about a player goes on to those who see him: where he is, and the properties in PUBLIC. Nothing else about him leaves the server.

DRGATE_GHOST=1: somebody who does not exist walks in front of the player, to look at this with one client. DRGATE_GHOST=ride: on a Sparrow."""
import base64
import copy
import math
import os
import time
import types

import bots
import chat
import gate
import pvp
import revive

# What others may know. Role_roleData and Backpack_weaponData, with all that he owns, are not among it
PUBLIC = ("name", "uid", "charid", "bodyType", "level", "pronoun", "voice", "hp", "maxhp", "shield", "maxshield", "camp", "Role_roleID", "Role_lastFormalRoleId",
          "Reliquary_nowReliquaryID", "Head_faceID", "Head_faceCreateData", "Dress_dressData", "Equip_weaponUid",
          "Equip_showWeaponItems", "Weapon_usingSlot", "SkillLite_skillData")
SILENT = 15  # seconds without a word: he is gone. The client says something every few seconds; ours
EVERY = 1.0  # seconds
LONG = 4000  # characters of what a client says about one thing it does; more than that goes to nobody. Ours
IDLE = {"activeStateKeys": ["LowerIdle", "UpperIdle"], "activeStateParams": {}, "suspendStateKeys": [], "suspendStateParams": {}}

ALONE = "Loading", "Teleport", 329, 241, 61, 33  # states and commands of the arrival: nobody else has anything to do with it
REBORN = 53  # he is alive again (UConst.StateCmdType)
SEAT = 97, 98  # getting on a Sparrow and off it: for others, the client does that by itself when driverID changes (VehicleBase._OnSteerVehicle)
# What the others get of his skills (LogicFlowCmd): a skill, an effect, a hit, a trigger, news of a skill, a cancel, an end. Nothing else, least of
# all CMD_SKILL_EVENT (24), which can be meant for another entity than the one who sends it
CASTS = 1, 2, 3, 4, 5, 10, 11


class Others:
    def __init__(self, session):
        self.session, self.public, self.shown, self.next = session, {}, {}, 0.0  # shown: entity id: session of the player
        self.ghost = None
        self.body = b""  # how his body moves now, from his client (PositionInfo.sextra)
        self.revive, self.pvp = revive.Revive(session), pvp.Pvp(session)
        self.rides = {}  # entity id of a player: (that of his Sparrow, what this client knows of it)

    def login(self, props):
        self.public = {name: copy.deepcopy(props[name]) for name in PUBLIC if name in props}
        # The client shows a player only when he has his weapon. For others, it takes it from these two (EquipComponent.GetEquipDataByUID)
        self.public["Equip_showWeaponItems"] = {**{slot: self.weapon(uid) for slot, uid in props.get("Equip_weaponUid", {}).items() if self.weapon(uid)},
                                                **self.public.get("Equip_showWeaponItems", {})}

    def weapon(self, uid):
        """What others see of a weapon."""
        found = getattr(self.session, "weapons", {}).get(uid) or {}
        characters = getattr(self.session, "characters", None)
        if not found and characters and uid == f"{self.session.avatar['roleid']}{characters.role}relic":
            found = characters.relic()[1]  # that of his abilities is not in his bag. Without it, the others see no blow with it
        return {"weaponID": found["weaponID"], "dyeColor": found.get("dyeColor", 0)} if found.get("weaponID") else None

    def reset(self):
        """The client drops everything of a place by itself when it leaves it."""
        for eid in self.shown:
            self.session.guids.pop(eid, None)
        for sparrow, _ in self.rides.values():
            self.session.guids.pop(sparrow, None)
        self.shown, self.rides = {}, {}
        self.body = b""
        self.pvp.leave()  # a match ends with the place

    def there(self, now):
        """The players in the same place: {entity id: session}."""
        me, found = self.session, {}
        for one in list(getattr(me.proto, "sessions", {}).values()):
            if self.together(one, now):
                found[one.avatar_id] = one
        found.update({bot.avatar_id: bot for bot in me.crew.lead.crew.bots.here})
        if me.trove.match:
            found.update({bot.avatar_id: bot for bot in me.trove.match.squad.seen(me)})
        if me.trove.lesson:
            found.update(me.trove.lesson.rivals)
        if os.environ.get("DRGATE_GHOST"):
            self.ghost = self.ghost or ghost(me)
            found[self.ghost.avatar_id] = self.ghost
        return found

    def tick(self, now):
        me = self.session
        self.revive.tick(now)
        self.pvp.tick(now)
        me.crew.bots.tick(now)
        if not (me.avatar_id and me.settled):
            return
        if self.ghost and self.ghost.avatar_id in self.shown:
            self.ghost.walk(now)
            self.place(self.ghost, 1.5)
            if self.ghost.sparrow.eid:
                me.entity_call("SyncLocationFromServer", {"forwardSpeed": 1.5, "sideSpeed": 0.0}, eid=self.ghost.sparrow.eid)
        if now < self.next:
            return
        self.next = now + EVERY
        there = self.there(now)
        for eid in [eid for eid, one in self.shown.items() if there.get(eid) is not one]:
            self.hide(eid)
        for eid in [eid for eid in there if eid not in self.shown]:
            self.show(eid, there[eid])
        for one in list(self.shown.values()):
            self.sparrow(one)

    def show(self, eid, one):
        self.shown[eid] = one
        self.session.create_in_space("Avatar", copy.deepcopy(one.others.public), one.position, eid)
        self.place(one, 0.0)
        self.sparrow(one)

    def hide(self, eid):
        self.shown.pop(eid, None)
        self.no_sparrow(eid)
        self.session.remove_entity(eid)

    def again(self, eid):
        """The client has lost him, or his Sparrow: once more, but as he is and where he is now."""
        owner = next((who for who, (sparrow, _) in self.rides.items() if sparrow == eid), None)
        one = self.shown.get(owner or eid)
        if not one:
            return False
        here = one is self.ghost or getattr(one, "bot", False) or self.together(one)
        if owner and here:
            self.no_sparrow(owner)
            self.sparrow(one)
        else:
            self.hide(owner or eid)
            if here:
                self.show(eid, one)
        return True

    def place(self, one, speed):
        """Where he is. While he rides, that is where his Sparrow is: the client has him sit on it."""
        import enemies  # it needs gate, which has this module
        sparrow, known = self.rides.get(one.avatar_id, (None, {}))
        eid = sparrow if known.get("driverID") else one.avatar_id
        info = enemies.position_info(self.session.guids[eid], one.position, one.yaw, speed)
        if eid == one.avatar_id and one.others.body:
            info += gate.pb_field(8, one.others.body)
        self.session.call("update_aoi_info", gate.pb_field(1, info), quiet=True)

    def sparrow(self, one):
        """The Sparrow of a player who is shown: it comes, changes and goes as his own does."""
        eid, props = one.sparrow.eid, one.sparrow.seen
        has, known = self.rides.get(one.avatar_id, (None, {}))
        if has and has != eid:
            self.no_sparrow(one.avatar_id)
            has = None
        if not eid or not props:  # that of a race has no props: there is nobody else
            return
        if not has:
            spot, yaw = (one.position, one.yaw) if one.sparrow.ridden else one.sparrow.spot
            self.session.create_in_space("SparrowVehicle", {**props, "rotation": [0.0, math.degrees(yaw), 0.0]}, spot, eid)
        elif changed := {name: value for name, value in props.items() if known.get(name) != value}:
            self.session.set_props(eid, changed)
        self.rides[one.avatar_id] = eid, dict(props)

    def no_sparrow(self, who):
        eid, _ = self.rides.pop(who, (None, None))
        if eid:
            self.session.remove_entity(eid)

    def shows(self):
        """Those in the same place whose client has this player now, also while he is on his way to another spot in it."""
        me = self.session
        return [one for one in list(getattr(me.proto, "sessions", {}).values())
                if one is not me and not one.over and one.others.shown.get(me.avatar_id) is me and chat.place(one) == chat.place(me)]

    def watching(self):
        """Those who see this player. Between two ticks one of them may have left already."""
        return [one for one in self.shows() if self.together(one)]

    def seen(self):
        """The players that he sees."""
        return [one for one in self.shown.values() if one is not self.ghost and self.together(one)]

    def together(self, one, now=None):
        """Whether another player is here: still connected, on his feet, and in the same place."""
        me, now = self.session, time.monotonic() if now is None else now
        return bool(one is not me and not one.over and one in getattr(me.proto, "sessions", {}).values() and now - one.last_seen < SILENT and one.avatar_id and one.others.public
                    and one.arrived and me.arrived and one.avatar.get("roleid") != me.avatar.get("roleid") and chat.place(one) == chat.place(me))

    def rode(self):
        """Something about the Sparrow of this player has changed."""
        for one in self.watching():
            one.others.sparrow(self.session)

    def leans(self, eid, how):
        """How his Sparrow leans and steers (VehicleSyncComponent.SyncToServerImpl)."""
        if eid == self.session.sparrow.eid and isinstance(how, dict) and len(repr(how)) <= LONG:
            for one in self.watching():
                if one.others.rides.get(self.session.avatar_id, (None,))[0] == eid:
                    one.entity_call("SyncLocationFromServer", how, eid=eid)

    def casts(self, events):
        """What his skills do (SkillLiteComponent.rpcCache): [[owner, command, data], [command, data]...]; one without an owner has that of the one
        before. The others get his own ones, with the same call. His Sparrow and the enemies are not his skills."""
        me, owner, his = self.session.avatar_id.decode(), None, []
        for event in events if isinstance(events, (list, tuple)) else ():
            if not isinstance(event, (list, tuple)) or len(event) not in (2, 3):
                continue
            *who, command, data = event
            owner = who[0] if who else owner
            if owner == me and type(command) is int and command in CASTS and isinstance(data, dict):
                his.append([me, command, data])
        if his and self.session.settled and len(repr(his)) <= LONG:
            for one in self.watching():
                one.entity_call("SkillLite.HandleTotalSkillLiteEventFromRPC", his, eid=self.session.avatar_id)

    def moved(self, speed, body=b""):
        """Where he is now, and how his body moves: his client is the master of its animations, and those of the others follow (SetGraphSyncMaster,
        SetGraphSyncSlave). For them, a command such as an emote does not move the body."""
        if body and len(body) <= LONG:
            self.body = body
            fit = self.session.landed and not self.session.combat.dead
            now = time.monotonic()
            self.session.crew.lead.crew.bots.moves.learn(self.session.position if fit else None, body, now, self.session.fired)
        for one in self.watching():
            one.others.place(self.session, speed)

    def does(self, call, what, *rest):
        """A jump, a sprint, a shot: the client says what its player does (EntityState), and has a call for each to say it of somebody else."""
        if not isinstance(what, (int, str)) or not all(isinstance(more, (dict, type(None))) for more in rest) or len(repr((what, rest))) > LONG:
            return
        if what in (revive.HOLDS, revive.LETS_GO):
            self.revive.hand(what)
        if what == REBORN:  # he is on his way to where he comes back, so he is not `together` with anybody. Who missed it would go on seeing a dead one
            to = self.shows()
        else:
            to = self.watching() if self.session.settled and what not in ALONE and what not in SEAT else ()
        for one in to:
            one.entity_call(call, what, *rest, eid=self.session.avatar_id)

    def changed(self, props):
        """The server has changed properties of this player."""
        props = {name: copy.deepcopy(value) for name, value in props.items() if name in PUBLIC}
        self.public.update(props)
        for one in self.shows() if props else ():  # also on his way: his health is full before he is there
            one.set_props(self.session.avatar_id, props)

    def changed_at(self, path, value, oper):
        """The same for one field inside of a property."""
        if path[0] not in PUBLIC or oper not in (None, gate.PROP_AMAP):  # the others are for lists, which none of them has
            return
        if path[0] == "Equip_weaponUid" and len(path) == 2 and self.weapon(value):  # first what it is
            self.changed_at(["Equip_showWeaponItems", path[1]], self.weapon(value), gate.PROP_AMAP)
        if len(path) == 1:
            self.public[path[0]] = copy.deepcopy(value)
        else:
            at = self.public.setdefault(path[0], {})
            for name in path[1:-1]:
                at = at.setdefault(name, {})
            if value is None:
                at.pop(path[-1], None)
            else:
                at[path[-1]] = copy.deepcopy(value)
        for one in self.shows():
            one.set_attr(self.session.avatar_id, path, value, oper)


class Handlers(revive.Handlers):
    """What the player does, for GateSession. State.Handle is in sparrow.py."""
    def cs_State__EnterState(self, eid, state, *rest):
        self.others.does("State.EnterStateFromRPC", state, *rest or ({},))

    def cs_State__LeaveState(self, eid, state, *rest):
        self.others.does("State.LeaveStateFromRPC", state)

    def cs_State__SuspendState(self, eid, state, *rest):
        self.others.does("State.SuspendStateFromRPC", state)

    def cs_State__ResumeState(self, eid, state, *rest):
        self.others.does("State.ResumeStateFromRPC", state)

    def cs_State__HandleByList(self, eid, commands, *rest):
        for command in commands if isinstance(commands, (list, tuple)) else ():
            self.others.does("State.HandleFromRPC", command)


def ghost(me):
    """Somebody who looks like the player and walks to and fro in front of where he stands now."""
    x, y, z = me.position
    ahead, aside = (math.sin(me.yaw), math.cos(me.yaw)), (math.cos(me.yaw), -math.sin(me.yaw))
    one = types.SimpleNamespace(avatar_id=base64.b64encode(gate.object_id()), position=(x, y, z), yaw=0.0,
                                others=types.SimpleNamespace(body=b"", public={**me.others.public, "name": "Test Guardian", "uid": 1}),
                                sparrow=types.SimpleNamespace(eid=None, ridden=None, seen=None))
    if os.environ.get("DRGATE_GHOST") == "ride":
        one.sparrow.eid = one.sparrow.ridden = base64.b64encode(gate.object_id())
        one.sparrow.seen = {"charid": me.sparrow.model(), "ownerID": one.avatar_id.decode(), "driverID": one.avatar_id.decode(), "passengerID": "",
                            "isFirstBorn": False, "createTime": time.time(), "hp": 1500, "maxhp": 1500, "finalValue": {"maxHP": 1500}}

    def walk(now):
        way = now * 1.5 % 10  # metres: five there, five back
        side = (way if way < 5 else 10 - way) - 2.5
        one.position = x + 2 * ahead[0] + side * aside[0], y, z + 2 * ahead[1] + side * aside[1]
        one.yaw = me_yaw + (math.pi / 2 if way < 5 else -math.pi / 2)
    me_yaw = me.yaw
    walk(0.0)
    one.walk = walk
    return one
