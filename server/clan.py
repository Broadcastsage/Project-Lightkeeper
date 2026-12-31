"""Clans ("Packs"): the page CREATE makes one at once, without the five supporters that the live server wants, and others can join it.

The client's PlayerGuildComponent has what belongs to the player as properties (Guild_...). The clan itself is an entity of the class Guild, which
is in no place: it stays when the player travels. Every member's client has its own copy of it, with the same id.

A clan belongs to nobody's character: it is in the save under "clans", {id: clan}, next to "avatars". A character has avatar["clan"], which says in
which clan he is. Version 1 had the whole clan there: adopt() moves it. Its fields stay there as well, so that a server of version 1 still starts.
What the client shows is always made from the save, and sync() sends what is new in it: no change has to be told twice.
The Pack Hunt is in hunt.py, the Benediction in wish.py. The hangar, the shop, the wars and the clan's levels are not there."""
import base64
import copy
import hashlib
import random
import time

import gate
import hunt
import others
import wish

PRICE = {2000001: 30000}  # GuildCommonData.CLAN_CREATION_ITEM: Glimmer
LONGEST = {"name": 14, "brief": 4, "motto": 50, "notice": 200}  # characters; the first three as the page shows them, the last is ours
NEEDED = "name", "brief", "motto"
LEADER, MEMBER = 1, 99  # GuildCommonData.POST_LEADER_ID, POST_MEMBER_ID
HANGAR = 2  # ClanHangarLevelData: from this level on the client opens the Practice Range on the map
ROOM = 30  # members: ClanHangarLevelData.memberLimit of that level
BUFFS = range(1001, 1006)  # ClanBuffData: the client wants to know of each whether it is active. None is
TAGS = "language", "timeZone", "activity", "gatherTime"
SHOWN = 100  # clans in a list. Ours
EVERY = 2.0  # seconds: how often to look who has come or gone
# ClanSelfChallengeData, one that is done for this week: the page Challenges fails without any, and the other half of it without a season
CHALLENGES = {220103: {"id": 220103, "finishCount": 1, "dayFinishCount": 1, "waitGainCount": 0}}
NOBODY = {"Guild_" + name: value for name, value in
          {"id": "", "uid": 0, "name": "", "brief": "", "level": 0, "leaderId": "", "joinTime": 0.0, "post": 0, "isCreator": False,
           "clientSettingData": {}}.items()} | {"GuildChallenge_selfChallenges": {}}
FIRST = "id", "uid", "name", "notice", "brief", "motto", "tags", "created"  # what version 1 wants to find in avatar["clan"]


def clans():
    return gate.DB.data.setdefault("clans", {})


def texts(given):
    """Those of the player, without spaces around them. None if one is no text, is too long or is needed and empty."""
    if not all(isinstance(text, str) for text in given.values()):
        return None
    given = {name: text.strip() for name, text in given.items()}
    if any(len(text) > LONGEST[name] or name in NEEDED and not text for name, text in given.items()):
        return None
    return given


def tags(given):
    """What the clan is like (the lists of numbers under "Optional")."""
    given = given if isinstance(given, dict) else {}
    return {name: [one for one in given[name] if type(one) is int][:20] for name in TAGS if isinstance(given.get(name), (list, tuple))}


def away(roleid):
    """The id of a member who is not here: the client knows members by the id of their character, which is new at each login."""
    return base64.b64encode(hashlib.md5(f"member {roleid}".encode()).digest()[:12]).decode()


def leader(clan):
    return next((roleid for roleid, one in clan["members"].items() if one["post"] == LEADER), None)


def changes(old, new, path=()):
    """What turns one tree of properties into the other: (path, value), None for what is gone. Deepest first, so that the listeners of a
    field run; the order is that of the new one."""
    for key in [key for key in old if key not in new]:
        yield (*path, key), None
    for key, value in new.items():
        if key not in old:
            yield (*path, key), value
        elif isinstance(value, dict) and isinstance(old[key], dict):
            yield from changes(old[key], value, (*path, key))
        elif value != old[key]:
            yield (*path, key), value


class Clan:
    """That of a session's player."""
    def __init__(self, session):
        self.session = session
        self.sent = self.own = None  # what his client knows about the clan, and about himself. None: it has no clan entity
        self.looked = 0.0

    def roleid(self):
        return str(self.session.avatar.get("roleid"))

    def state(self):
        """The clan that he is in."""
        mine = self.session.avatar.get("clan")
        return clans().get(mine["id"]) if mine else None

    def channel(self):
        clan = self.state()
        return "G" + clan["id"] if clan and self.roleid() in clan["members"] else ""

    def leads(self):
        return bool(clan := self.state()) and leader(clan) == self.roleid()

    def adopt(self):
        """At the login: a clan of version 1 moves to the others, and what does not fit together is put right."""
        avatar, me = self.session.avatar, self.roleid()
        mine, before = avatar.get("clan"), copy.deepcopy((avatar.get("clan"), clans()))
        if mine and not mine.get("shared"):
            clans().setdefault(mine["id"], {**{name: copy.deepcopy(mine[name]) for name in FIRST}, "members": {
                me: {"name": avatar.get("name", ""), "level": 1, "post": LEADER, "joined": mine["created"]}}})
            mine["shared"] = True
        if mine and me not in clans().get(mine["id"], {}).get("members", {}):
            avatar.pop("clan")
        for one in list(clans().values()):
            if me in one["members"] and one["id"] != (avatar.get("clan") or {}).get("id"):
                self.out(one, me)  # he has left it on a server of version 1
        if clan := self.state():
            clan["members"][me].update(name=avatar.get("name", ""), level=self.session.relics.team_level)
        if (avatar.get("clan"), clans()) != before:
            gate.DB.save()

    @staticmethod
    def out(clan, roleid):
        """One member less. The next one leads it: whoever is there for the longest. The last one takes the clan with him."""
        led = clan["members"].pop(roleid)["post"] == LEADER
        if part := gate.DB.avatars().get(roleid, {}).get("hunt"):
            hunt.part(part)
        clan.get("wishes", {}).pop(roleid, None)
        if not clan["members"]:
            clans().pop(clan["id"], None)
        elif led:
            min(clan["members"].values(), key=lambda one: one["joined"])["post"] = LEADER

    def playing(self, clan):
        """The members of a clan who are playing: {roleid: session}."""
        now = time.monotonic()
        return {one.clan.roleid(): one for one in list(getattr(self.session.proto, "sessions", {}).values())
                if not one.over and one.avatar_id and getattr(one, "avatar", None) and now - one.last_seen < others.SILENT
                and one.clan.roleid() in clan["members"]}

    def here(self):
        """Those of his own clan, with him: he may not have a character at the client yet."""
        clan = self.state()
        return {**self.playing(clan), self.roleid(): self.session} if clan else {}

    def props(self, me):
        """The player's. me: his id, which is new at each login."""
        self.adopt()
        self.sent = self.own = None
        return self.mine(me) if self.state() else {}

    def mine(self, me):
        clan, here = self.state(), self.here()
        if not clan:
            return {**NOBODY, "Chat_guildChannelId": ""}
        one, first = clan["members"][self.roleid()], leader(clan)
        own = {"id": clan["id"], "uid": clan["uid"], "name": clan["name"], "brief": clan["brief"], "level": 1, "joinTime": one["joined"],
               "leaderId": me if first == self.roleid() else here[first].avatar_id.decode() if first in here else away(first),
               "post": one["post"], "isCreator": one["post"] == LEADER,
               "clientSettingData": {int(key): value for key, value in self.session.avatar["clan"].get("seen", {}).items()}}
        return {**{"Guild_" + name: value for name, value in own.items()}, "GuildChallenge_selfChallenges": CHALLENGES,
                "Chat_guildChannelId": self.channel(), **self.session.hunt.props(), **self.session.wish.props()}

    def members(self, clan, here):
        """{the id of his character: member}."""
        found = {}
        for roleid, one in clan["members"].items():
            eid = here[roleid].avatar_id.decode() if roleid in here else away(roleid)
            found[eid] = {"id": eid, "uid": int(roleid), "aid": int(roleid), "name": one["name"], "level": one["level"], "post": one["post"],
                          "joinTime": one["joined"], "isOnline": roleid in here, "isCreator": one["post"] == LEADER}
        return found

    def about(self, clan, here):
        """What everybody can know about a clan."""
        first = leader(clan)
        return {"uid": clan["uid"], "name": clan["name"], "brief": clan["brief"], "motto": clan["motto"], "notice": clan["notice"],
                "tags": copy.deepcopy(clan["tags"]), "level": 1, "seasonLevel": 0, "leaderName": clan["members"][first]["name"],
                "leaderId": here[first].avatar_id.decode() if first in here else away(first), "guildCreateTime": clan["created"],
                "avatarCnt": len(clan["members"]), "hangarLevel": HANGAR, "defaultPassApply": 1, "tempGuild": False}

    def entity(self):
        clan, here = self.state(), self.here()
        about = self.about(clan, here)
        del about["tempGuild"]
        return {**about, "seasonID": gate.SEASON, "members": self.members(clan, here), "GuildHangar_hangarLevel": HANGAR,
                "GuildBuff_buffs": {buff: {"active": 0} for buff in BUFFS},
                "GuildBag_items": {item: {"id": item, "count": clan.get("bag", {}).get(str(item), 0)} for item in hunt.THINGS},
                **hunt.entity(clan), **wish.entity(clan)}

    def open(self):
        """The player is there: now his clan."""
        if self.state():
            self.sent, self.own = self.entity(), self.mine(self.session.avatar_id.decode())
            self.session.area_create("Guild", self.sent, self.state()["id"].encode(), player=False)
            self.tell_all()

    def sync(self):
        """His client gets what has changed since the last time."""
        session, clan = self.session, self.state()
        if clan and self.sent is None:
            self.sent = self.entity()
            session.area_create("Guild", self.sent, clan["id"].encode(), player=False)  # first: the client looks for it when the player's properties change
        elif clan:
            new = self.entity()
            for path, value in changes(self.sent, new):
                if len(path) > 1:
                    session.set_attr(clan["id"].encode(), list(path), value)
                else:
                    session.set_props(clan["id"].encode(), {path[0]: value})
            self.sent = new
        new = self.mine(session.avatar_id.decode())
        told = {name: value for name, value in new.items() if self.own is None or self.own.get(name) != value}
        for name, value in list(told.items()):  # the pages listen to what is appended to a list, not to a new list
            old = (self.own or {}).get(name)
            if isinstance(value, list) and isinstance(old, list) and value[:len(old)] == old:
                for one in told.pop(name)[len(old):]:
                    session.list_append(session.avatar_id, name, one)
        if told:
            session.set_props(session.avatar_id, told)
        self.own = new
        # Completion may happen on another member's tick, so check the owner's progress here.
        if clan and (120135 in session.handbook.told or 120136 in session.handbook.told and session.avatar.get("hunt", {}).get("finished")):
            session.handbook.check()
        if not clan:
            self.sent = self.own = None

    def tell_all(self):
        """Everybody of the clan who has it on his screen."""
        for one in self.here().values():
            if one.clan.sent is not None:
                one.clan.sync()

    def tick(self, now):
        """Members come and go, and the ways and work of the Pack Hunt take time."""
        if self.sent is None or not (clan := self.state()):  # before he has chosen a character, the session has no avatar
            return
        moved = hunt.advance(clan)
        if moved or now - self.looked > EVERY:
            self.looked = now
            self.session.hunt.look()
            self.session.hunt.left_behind()
            self.tell_all() if moved else self.sync()

    def create(self, name, notice, brief, motto, about):
        """Whether the player has a new clan. He pays only then."""
        given = texts({"name": name, "notice": notice, "brief": brief, "motto": motto})
        if self.state() or not given:
            return self.refuse("he has one already" if self.state() else "a text is missing or too long")
        with gate.DB.whole():
            if not self.session.rewards.spend(PRICE):
                return self.refuse("not enough Glimmer")
            clan = {"id": base64.b64encode(gate.object_id()).decode(), "uid": random.randrange(10 ** 7, 10 ** 8), **given,
                    "tags": tags(about), "created": time.time(), "members": {}}
            clans()[clan["id"]] = clan
            self.enter(clan, LEADER)
        self.session.log(f"clan: created {given['name']!r}")
        self.sync()
        return True

    def enter(self, clan, post):
        avatar, now = self.session.avatar, time.time()
        clan["members"][self.roleid()] = {"name": avatar.get("name", ""), "level": self.session.relics.team_level, "post": post, "joined": now}
        avatar["joinedClan"] = True
        avatar["clan"] = {**{name: copy.deepcopy(clan[name]) for name in FIRST}, "seen": {}, "shared": True}
        self.session.hunt.look()
        gate.DB.save()

    def join(self, which):
        """Every clan takes anybody (defaultPassApply) while there is room."""
        clan = clans().get(which) if isinstance(which, str) else None
        if self.state() or not clan or len(clan["members"]) >= ROOM:
            return self.refuse("he has one" if self.state() else "it is full" if clan else "there is no such clan")
        self.enter(clan, MEMBER)
        self.session.log(f"clan: joined {clan['name']!r}")
        self.sync()
        self.tell_all()
        return True

    def refuse(self, why):
        self.session.log(f"clan: no, {why}")
        return False

    def change(self, given):
        """The leader changes the motto, the announcement or what the clan is like."""
        clan = self.state()
        if not clan or not isinstance(given, dict) or not self.leads():
            return
        new = texts({name: given[name] for name in ("motto", "notice") if name in given})
        if new is None:
            return self.session.log("clan: not changed, a text is missing or too long")
        if "tags" in given:
            new["tags"] = tags(given["tags"])
        if new:
            clan.update(new)
            gate.DB.save()
            self.tell_all()

    def saw(self, given):
        """The client remembers which messages of the clan it has shown."""
        if not self.state() or not isinstance(given, dict):
            return
        for key, value in given.items():
            if type(key) is int and isinstance(value, (bool, int, float)):
                self.session.avatar["clan"].setdefault("seen", {})[str(key)] = value
                if self.own is not None:
                    self.own["Guild_clientSettingData"][key] = value
                self.session.set_attr(self.session.avatar_id, ["Guild_clientSettingData", key], value)
        gate.DB.save()

    def leave(self):
        """The Glimmer is not given back."""
        clan = self.state()
        if not clan:
            return
        rest = [one for roleid, one in self.here().items() if roleid != self.roleid()]
        self.session.hunt.stop()
        self.out(clan, self.roleid())
        self.session.avatar.pop("clan")
        gate.DB.save()
        self.session.log("clan: the player has left it")
        self.sync()
        for one in rest[:1]:
            one.clan.tell_all()

    def list(self, name=None):
        """The clans for the page JOIN: all, or those with this in their name, with the most members first."""
        wanted = name.strip().lower() if isinstance(name, str) else ""
        found = [clan for clan in clans().values() if name is None or wanted and wanted in clan["name"].lower()]
        found.sort(key=lambda clan: -len(clan["members"]))
        return [{"id": clan["id"], **self.about(clan, self.playing(clan))} for clan in found[:SHOWN]]

    def detail(self, which):
        """One clan with its members. Only the id if there is none: the client then says that it is gone."""
        clan = clans().get(which) if isinstance(which, str) else None
        if not clan:
            return {"id": which if isinstance(which, str) else ""}
        here = self.playing(clan)
        return {"id": clan["id"], **self.about(clan, here), "members": self.members(clan, here), "GuildHangar": {"hangarLevel": HANGAR},
                "GuildBuff": {"buffs": {buff: {"active": 0} for buff in BUFFS}}, "GuildHome": {"visitState": 0, "visitingCount": 0}, "flag": {}}


class Handlers:
    """The client's calls, for GateSession."""
    def cs_Guild__ReqGuildList(self, eid, *rest):
        self.entity_call("Guild.RespGuildList", self.clan.list(), eid=eid)

    def cs_Guild__ReqGuildPrepareList(self, eid, *rest):
        self.entity_call("Guild.RespGuildPrepareList", [], eid=eid)

    def cs_Guild__ReqUDSGuildRecommendData(self, eid, *rest):
        self.entity_call("Guild.RespUDSGuildRecommendData", [], eid=eid)

    def cs_Guild__ReqFindGuild(self, eid, name="", *rest):
        self.entity_call("Guild.RespFindGuild", self.clan.list(name), eid=eid)

    def cs_Guild__ReqFindGuildPrepare(self, eid, *rest):
        self.entity_call("Guild.RespFindGuildPrepare", [], eid=eid)

    def cs_Guild__ReqOtherGuildInfo(self, eid, which="", *rest):
        self.entity_call("Guild.RespOtherGuildInfo", self.clan.detail(which), eid=eid)

    def cs_Guild__ApplyJoin(self, eid, which="", *rest):
        self.clan.join(which)

    def cs_Guild__CreatePrepareGuild(self, eid, name="", notice="", brief="", motto="", about=None, *rest):
        self.clan.create(name, notice, brief, motto, about)

    def cs_Guild__ReqSetGuildInfo(self, eid, given=None, *rest):
        self.clan.change(given)

    def cs_Guild__ReqUpdateClientSettingData(self, eid, given=None, *rest):
        self.clan.saw(given)

    def cs_Guild__ReqLeaveGuild(self, eid, *rest):
        self.clan.leave()
