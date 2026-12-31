"""Messages between players: whispers, groups, the world and the place where one is (part igc of the second service, docs/social.md).

As with the friends: what the questions and answers hold was read from the client's scripts (InGameChatClient, ChatComponent), their numbers from
the running game (InGameChatDataCmd; a push is the number there + 1). What the live server sent for a change of a channel is from a contributor's notes.

Saved with the friends: "channels": {id: {"type", "name", "owner", "extra", "made", "members": {aid: {"joined", "read"}}, "messages": […],
"out": [aid, who was sent away]}}.
Times are in milliseconds.

The world, the places, clans and fireteams have no list of members: who is there is in them. Their ids are properties that the game server sends (Handlers), and
their messages are not saved."""
import json
import secrets
import time

import friends
import gate
import mentor

ENSURE, CHANNELS, SAY, READ, INFO, KICK, UNREAD, LEAVE, RENAME, MY_WORLD, OWNER, DELETE, META = 49, 53, 55, 57, 61, 115, 139, 143, 159, 215, 289, 291, 317
COMMANDS = {ENSURE, CHANNELS, SAY, READ, INFO, KICK, UNREAD, LEAVE, RENAME, MY_WORLD, OWNER, DELETE, META}
SAID, NEWS, CHANGED = 132, 142, 146  # what we say without being asked: a message, the channels with new ones, a channel
LEFT, RENAMED, KICKED, NEW_META, JOINED, CREATED, DELETED, NEW_OWNER = 0, 1, 2, 3, 4, 6, 9, 11  # kinds of CHANGED (ChannelChangeType)
WHISPER, SYSTEM, GROUP = 0, 2, 3  # ChannelSummary.type. That 3 is a group is in ChatComponent, the others are from the notes
LETTERS = {WHISPER: "P", GROUP: "U"}  # that an id begins with: ChatComponent goes by it
NOT_IN = 40032  # no such channel, or not his. The client goes on with the id that it has
KEPT, MANY, LONG = 200, 100, 16000  # messages of a channel, players of a group, characters of a message with its extra; ours


WORLD, PLACE, TUTOR = 12, 4, 15  # UConst.ChatChannelType: RELAXATION_OFFICIAL_CHAT, SIMPLE_CHAT, TUTOR_OFFICIAL_CHAT (the Mentor channel)
TEAM = "team"  # TEAM_CHAT is 3 there, but so is GROUP above. The client never gets this one
PACK = "pack"  # ChatChannelType 2, separate from ChannelSummary.type
HALLS = WORLD, PLACE, TUTOR, TEAM, PACK
EVERYWHERE = "Wworld"  # W: ChatComponent marks what one has said oneself as read, but not in the channels of the world
MENTORS = "Wmentor"
OFFICIAL = {EVERYWHERE: WORLD, MENTORS: TUTOR}  # the channels that are the same for all
OPENS = {1: "Chat", 2: "Friend"}  # ChildProtectFunction
halls = {}  # id of the world or a place: its channel, as in the table


GREETING_SECONDS = 60.0  # ours


def pair(social, sender, target):
    """Two online players who can greet each other."""
    one, two = social.sessions.get(sender), social.sessions.get(target)
    if (not one or not two or one is two or not social.online(sender) or not social.online(target)
            or friends.has_blocked(sender, target) or friends.has_blocked(target, sender)):
        return
    return one, two


def greet(social, sender, target):
    """Two players exchange /hi in a whisper. Only their latest invitation is live."""
    if not (players := pair(social, sender, target)):
        return
    one, two = players
    now = time.monotonic()
    whom, until = getattr(two, "greeting", (None, 0))
    if whom != sender or now >= until:
        one.greeting = target, now + GREETING_SECONDS
        return
    greeted(one, two)


def greeted(one, two):
    for player in (one, two):
        player.greeting = player.say_hi = None, 0
        player.triumphs.happened("SayHiDone")
        if 120158 in player.handbook.told:
            player.handbook.check()


def place(session):
    """The channel of where a player is: a place of the open world is the same one for all in the same copy of it (copies.py), a mission is his own,
    and so is every place for somebody who plays offline."""
    if getattr(session, "dungeon", None) or getattr(session, "offline", False):
        return f"S{getattr(session, 'spaceno', 0)}_{session.space_id}"
    copy = getattr(session, "copy", 1)
    return f"S{getattr(session, 'spaceno', 0)}" + (f"_{copy}" if copy > 1 else "")


def team(session):
    """His fireteam (fireteams.py), or None. Each has a channel as long as there is one."""
    return getattr(getattr(getattr(session, "strikes", None), "fireteam", None), "team", None)


def rooms(session):
    """The channels without a list of members that he is in now."""
    his = team(session)
    pack = session.clan.channel()
    return (*OFFICIAL, place(session), *([his.channel] if his else []), *([pack] if pack else []))


def table():
    return friends.STORE.get("channels")


def last(channel):
    return channel["messages"][-1]["ts"] if channel["messages"] else 0


def now(channel=None):
    """No two messages of a channel at the same time: the client asks for the next ones by the time of the last."""
    return max(int(time.time() * 1000), last(channel) + 1 if channel else 0)


def seen(channel, aid):
    """The messages that a player may see: in a group, those since he came."""
    return [one for one in channel["messages"] if channel["type"] == WHISPER or one["ts"] >= channel["members"][aid]["joined"]]

def key(session, name):
    """Where a channel is in halls: somebody who plays offline has a world chat of his own."""
    return f"{name}/{session.avatar['roleid']}" if (name in OFFICIAL or name.startswith("G")) and getattr(session, "offline", False) else name


class Chat:
    """That of one player. `social` is the module: it knows who is connected."""
    def __init__(self, social, aid):
        self.social, self.aid = social, aid

    def push(self, aid, command, payload):
        self.social.push(aid, self.social.MODULES["igc"], command, payload)

    def hall(self, name):
        """The world, the Mentor channel, where he is now, his clan or his fireteam. Who is in it is looked up each time: people come and go."""
        sessions = self.social.sessions
        if self.aid not in sessions or name not in rooms(sessions[self.aid]):
            return None
        his = team(sessions[self.aid])
        mine = key(sessions[self.aid], name)
        kind = TEAM if his and name == his.channel else PACK if name.startswith("G") else OFFICIAL.get(name, PLACE)
        channel = halls.setdefault(mine, {"type": kind, "name": "", "owner": "", "extra": {}, "made": now(),
                                          "members": {}, "messages": []})
        here = [aid for aid, one in sessions.items() if aid in self.social.connections and mine in [key(one, there) for there in rooms(one)]]
        channel["members"] = {aid: channel["members"].get(aid) or {"joined": now(channel), "read": last(channel)} for aid in {self.aid: 0, **dict.fromkeys(here)}}
        for other in [one for one in halls if one != mine and one not in {*OFFICIAL, *(key(who, there) for who in sessions.values() for there in rooms(who))}]:
            del halls[other]  # nobody is there any more
        return channel

    def seen(self, channel):
        if channel["type"] in HALLS:  # also from before he came (but not in a fireteam), and not from whom he has blocked
            since = self.social.sessions[self.aid].strikes.fireteam.since * 1000 - 1 if channel["type"] == TEAM else 0
            if channel["type"] == PACK:
                pack = self.social.sessions[self.aid].clan
                joined = pack.state()["members"][pack.roleid()]["joined"]
                return [one for one in channel["messages"] if channel["posted"][one["messageId"]] >= joined
                        and not friends.has_blocked(self.aid, one["poster"])]
            return [one for one in channel["messages"] if one["ts"] >= since and not friends.has_blocked(self.aid, one["poster"])]
        return seen(channel, self.aid)

    def mine(self, name):
        channel = self.hall(str(name or "")) or table().get(str(name or "")) or self.lost(str(name or ""))
        if not channel or self.aid not in channel["members"]:
            raise friends.Refused(NOT_IN)
        return channel

    def lost(self, name):
        """A whisper that we do not know (any more). The client keeps its id with the messages, and would never get out of that."""
        pair = name.removeprefix(LETTERS[WHISPER]).split("_")
        if len(pair) == 2 and self.aid in pair and (other := pair[pair[0] == self.aid]) != self.aid and name == self.whisper(other) and self.social.exists(other):
            return self.ensure({"p2p": True, "targets": [other]})[1]

    def whisper(self, other):
        return LETTERS[WHISPER] + "_".join(sorted([self.aid, other]))

    def row(self, name, channel):
        """A channel as this player sees it (Channel)."""
        me = channel["members"][self.aid]
        final = (self.seen(channel) or [None])[-1]
        return {"channelId": name, "uids": list(channel["members"]), "channelName": channel["name"], "extra": channel["extra"],
                "ownerAid": channel["owner"], "isOwner": channel["owner"] == self.aid, "joinTs": me["joined"], "lastReadTs": me["read"],
                "ts": final["ts"] if final else channel["made"], **({"latestChannelMessage": final} if final else {})}

    def summary(self, name, channel, aid):
        """A channel as a player sees it (ChannelSummary)."""
        final = ((self.seen(channel) if aid == self.aid else seen(channel, aid) if aid else ()) or [{}])[-1]
        return {"channelId": name, "type": SYSTEM if channel["type"] in HALLS else channel["type"], "ownerAid": channel["owner"], "channelName": channel["name"], "extra": channel["extra"],
                "members": {aid: {"joinTs": one["joined"]} for aid, one in channel["members"].items()}, "total": len(channel["members"]),
                "lastMessageId": final.get("messageId", ""), "lastMessageTs": final.get("ts", 0), "lastMessage": final, "validTime": channel["made"]}

    def answer(self, command, wish):
        wish = wish if isinstance(wish, dict) else {}
        if command == ENSURE:
            return {"channelInfo": self.row(*self.ensure(wish))}
        if command == CHANNELS:
            kind = wish.get("type")  # 0 is a whisper, none is all of them
            rows = [self.row(name, one) for name, one in table().items() if self.aid in one["members"] and (kind is None or kind == one["type"])]
            if friends.number(wish.get("cursor")) < 0:
                return {"channelInfo": [], "count": len(rows), "nextCursor": -1}
            some, end = friends.part(rows, wish), friends.number(wish.get("cursor")) + (friends.number(wish.get("limit")) or len(rows))
            return {"channelInfo": some, "count": len(rows), "nextCursor": end if end < len(rows) else -1}
        if command == UNREAD:
            asked = secrets.token_hex(8)
            rows = [self.row(name, one) for name, one in table().items() if self.aid in one["members"] and any(
                said["poster"] != self.aid and said["ts"] > one["members"][self.aid]["read"] for said in seen(one, self.aid))]
            self.push(self.aid, NEWS, {"fetchId": asked, "infos": rows, "isLast": True})
            return {"fetchId": asked, "ts": now()}
        name = str(wish.get("channelId") or "")
        channel = self.mine(name)
        if command == SAY:
            return {"done": True, "messageId": self.say(name, channel, wish)}
        if command == MY_WORLD:
            return {"channelId": name}
        if command == INFO:
            before, after, span = (friends.number(wish.get(key)) for key in ("beforeTime", "afterTime", "limitTime"))
            after = max(after, now() - span if span else 0)
            found = [one for one in self.seen(channel) if one["ts"] > after and (not before or one["ts"] < before)]
            return {"channelInfo": self.row(name, channel), "messages": found[-(friends.number(wish.get("limit")) or KEPT):],
                    "summary": self.summary(name, channel, self.aid)}
        if command == READ and channel["type"] in HALLS:
            return {"channelId": name}
        if command == READ:
            with friends.STORE.change("channels"):
                me = table()[name]["members"][self.aid]
                me["read"] = max(me["read"], min(friends.number(wish.get("ts")), last(channel)))
            return {"channelId": name}
        if channel["type"] == GROUP:
            self.manage(command, name, channel, wish)
            if command == META:
                return {"channelInfo": self.row(name, channel)}
        return {}

    def manage(self, command, name, channel, wish):
        """What changes a group. All but leaving is for its owner."""
        if command != LEAVE and channel["owner"] != self.aid:
            raise friends.Refused(NOT_IN)
        before, everybody, owner, gone = self.summary(name, channel, self.aid), list(channel["members"]), channel["owner"], []
        about = wish.get("channelInfo") if isinstance(wish.get("channelInfo"), dict) else {}
        with friends.STORE.change("channels"):
            if command == LEAVE:
                gone = [self.aid]
            elif command == KICK:
                gone = [aid for aid in map(str, wish.get("targets") or ()) if aid in channel["members"] and aid != self.aid]
                channel["out"] = [*channel.get("out", ()), *gone][-MANY:]
            elif command == DELETE:
                gone = everybody
            elif command == OWNER:
                if str(wish.get("toAid")) not in channel["members"]:
                    raise friends.Refused(NOT_IN)
                channel["owner"] = str(wish["toAid"])
            elif command == RENAME:
                channel["name"] = friends.text(wish.get("channelName"))
            elif command == META and len(json.dumps(about.get("extra"))) <= LONG:
                channel["extra"] = about.get("extra") or {}
            for aid in gone:
                channel["members"].pop(aid, None)
            if not channel["members"]:
                table().pop(name)
            elif channel["owner"] in gone:
                channel["owner"] = next(iter(channel["members"]))  # who has been there longest
        kind = {LEAVE: LEFT, KICK: KICKED, DELETE: DELETED, RENAME: RENAMED, META: NEW_META}.get(command)
        if kind is not None and (gone or command in (RENAME, META)):
            self.changed(kind, everybody, name, channel, before, gone)
        if channel["members"] and channel["owner"] != owner:
            self.changed(NEW_OWNER, list(channel["members"]), name, channel, before)

    def changed(self, kind, who, name, channel, before=None, members=()):
        """Everybody gets the channel as it is now, without the last message if he cannot see it."""
        for aid in who:
            now_there = self.summary(name, channel, aid if aid in channel["members"] else None)
            self.push(aid, CHANGED, {"channelChangeType": kind, "channelSummary": now_there,
                                     **({} if kind == NEW_OWNER else {"aid": self.aid, "changeMembers": list(members)}),
                                     **({"originalChannelSummary": {**before, "lastMessage": {}, "lastMessageId": ""}} if before else {})})

    def ensure(self, wish):
        """A new channel, the whisper that is there already, or more players for a group: (id, channel)."""
        others = dict.fromkeys(str(aid) for aid in wish.get("targets") or () if str(aid) != self.aid)
        if not all(self.social.exists(aid) for aid in others):
            raise friends.Refused(friends.GONE)
        about = wish.get("channelInfo") if isinstance(wish.get("channelInfo"), dict) else {}
        name = str(wish.get("channelId") or about.get("channelId") or "")
        if name:  # who knows the id of a group may come in, unless its owner has blocked him: the invitations of the client are messages with it
            channel = table().get(name)
            if not channel or self.aid not in channel["members"] and (channel["type"] != GROUP or self.unwanted(channel, self.aid)):
                raise friends.Refused(NOT_IN)
            if channel["type"] != GROUP or others and self.aid not in channel["members"]:
                others = {}
            return name, self.enter(name, channel, [self.aid, *others])
        if wish.get("p2p"):
            if len(others) != 1:
                raise friends.Refused(friends.GONE)
            name = self.whisper(*others)
            if name in table():
                return name, table()[name]
        else:
            name = LETTERS[GROUP] + secrets.token_hex(12)
        extra = wish.get("extra") if len(json.dumps(wish.get("extra"))) <= LONG else None
        channel = {"type": WHISPER if wish.get("p2p") else GROUP, "name": friends.text(wish.get("channelName")), "owner": self.aid,
                   "extra": extra or {}, "made": now(), "members": {}, "messages": []}
        if len(others) >= MANY:
            raise friends.Refused(friends.FULL)
        return name, self.enter(name, channel, [self.aid, *others])

    def unwanted(self, channel, aid):
        """Whoever the owner has blocked, and whoever he has sent away, until the owner himself asks him in again."""
        return friends.has_blocked(channel["owner"], aid) or aid in channel.get("out", ()) and self.aid != channel["owner"]

    def enter(self, name, channel, who):
        """Whoever has blocked this player, or is blocked by him, does not get into a group with him this way."""
        if channel["type"] == GROUP:
            who = [aid for aid in who if not friends.has_blocked(aid, self.aid) and not friends.has_blocked(self.aid, aid)
                   and (aid in channel["members"] or not self.unwanted(channel, aid))]
        fresh = [aid for aid in who if aid not in channel["members"]]
        if len(channel["members"]) + len(fresh) > MANY:
            raise friends.Refused(friends.FULL)
        before = self.summary(name, channel, None) if channel["members"] else None
        if fresh:
            with friends.STORE.change("channels"):
                table()[name] = channel
                for aid in fresh:
                    if aid in channel.get("out", ()):
                        channel["out"].remove(aid)
                    channel["members"][aid] = {"joined": now(channel), "read": last(channel)}
            self.changed(JOINED if before else CREATED, list(channel["members"]), name, channel, before, fresh)
        return channel

    def say(self, name, channel, wish):
        extra = wish.get("extra", "")
        if len(str(wish.get("message") or "")) + len(json.dumps(extra)) > LONG:
            raise friends.Refused(NOT_IN)
        one = {"messageId": secrets.token_hex(12), "message": str(wish.get("message") or ""), "poster": self.aid, "ts": now(channel),
               "channelId": name, "messageType": friends.number(wish.get("messageType")), "at_all": bool(wish.get("at_all")),
               "at_aids": [str(aid) for aid in wish.get("at_aids") or ()][:MANY], "extra": extra}
        everybody = list(channel["members"])
        if channel["type"] in HALLS:
            if channel["type"] == PACK:
                # The wire timestamps can run ahead in a burst. Compare actual send time with membership instead.
                posted = channel.setdefault("posted", {})
                posted[one["messageId"]] = time.time()
                for old in channel["messages"][:max(0, len(channel["messages"]) + 1 - KEPT)]:
                    posted.pop(old["messageId"], None)
            channel["messages"].append(one)
            del channel["messages"][:-KEPT]
            everybody = [aid for aid in everybody if not friends.has_blocked(aid, self.aid)]
            if channel["type"] == TUTOR:
                self.social.sessions[self.aid].mentor.did(mentor.CHANNEL)
        elif channel["type"] == WHISPER and any(friends.has_blocked(aid, self.aid) for aid in everybody):
            everybody = [self.aid]  # it goes nowhere, and he is not told why
        else:
            with friends.STORE.change("channels"):
                channel["messages"].append(one)
                del channel["messages"][:-KEPT]
        for aid in everybody:  # he gets his own as well: the client waits for it
            self.push(aid, SAID, {"message": one})
        # TargetListenData 18005 counts sends, including a sender-only echo so a block stays private.
        if sender := self.social.sessions.get(self.aid):
            with gate.DB.whole():
                sender.triumphs.happened("ChatClientSendMsg")
                if channel["type"] == WHISPER and len(everybody) == 2:
                    target = next(aid for aid in everybody if aid != self.aid)
                    if one["message"].strip() == "/duel":
                        import cardmatch
                        cardmatch.invite(self.social, self.aid, target)
                    elif one["message"].strip() == "/hi":
                        greet(self.social, self.aid, target)
                if channel["type"] == PACK and one["message"].strip():
                    sender.avatar["packMessages"] = sender.avatar.get("packMessages", 0) + 1
                    if 120137 in sender.handbook.told:
                        sender.handbook.check()
                gate.DB.save()
        return one["messageId"]


class Handlers:
    """For GateSession: the client learns from the game server which channels there are."""
    def nearby_player(self, uid):
        import social
        players = pair(social, str(self.avatar["roleid"]), str(uid))
        if players and players[0] is self:
            other = players[1]
            if other in self.others.seen() and self in other.others.seen():
                return other

    def cs_BreakIce__ReqSayHi(self, eid, uid, emote=0, *rest):
        import rewards
        import wardrobe
        if type(emote) is not int or emote and rewards.items().get(emote, [None])[0] != wardrobe.EMOTES["Emote"][1]:
            return
        if other := self.nearby_player(uid):
            whom, until = getattr(self, "say_hi", (None, 0))
            if whom == other.avatar_id and time.monotonic() < until:
                return
            self.say_hi = other.avatar_id, time.monotonic() + GREETING_SECONDS
            other.entity_call("BreakIce.NotifyOnSayHi", self.avatar_id.decode(), emote, eid=other.avatar_id)

    def cs_BreakIce__ReqReplySayHi(self, eid, uid, *rest):
        if other := self.nearby_player(uid):
            whom, until = getattr(other, "say_hi", (None, 0))
            if whom != self.avatar_id or time.monotonic() >= until:
                return
            greeted(self, other)
            other.entity_call("BreakIce.NotifySayHiDone", self.avatar_id.decode(), False, eid=other.avatar_id)
            gate.DB.save()

    def chat_props(self):
        return {"Chat_officialChannels": {kind: {"subUniChannelId": name} for name, kind in OFFICIAL.items()}, **self.open_props()}

    def open_props(self):
        """Whether the chat and the friends are open, and whether the client has asked for that before (ChildProtectComponent)."""
        chosen = self.avatar.get("open", {})
        return {f"ChildProtect_{when}{what}": value for what in OPENS.values()
                for when, value in (("open", chosen.get(what, False)), ("initOpen", what in chosen))}

    def cs_ChildProtect__ActiviteFunction(self, eid, function=0, on=True, *rest):
        """The chat or the friends, on or off. The client asks for both by itself, once, unless the account is that of a child."""
        what = OPENS.get(function) if isinstance(function, int) else None
        if what and on in (0, 1):
            self.avatar.setdefault("open", {})[what] = bool(on)
            gate.DB.save()
            self.set_props(self.avatar_id, {f"ChildProtect_initOpen{what}": True, f"ChildProtect_open{what}": bool(on)})

    def chat_place(self):
        """He is somewhere else: the client then asks for what was said there."""
        self.set_attr(self.avatar_id, ["Chat_sceneChannelId"], place(self))

    def cs_Chat__ReTryJoinRelaxationOfficialChannel(self, eid, *rest):
        self.set_map(self.avatar_id, "Chat_officialChannels", self.chat_props()["Chat_officialChannels"])

    def cs_Chat__ReqOfficialChannelMemberUIds(self, eid, channel=0, *rest):
        import social  # it has this module
        me = str(self.avatar["roleid"])  # who plays offline is alone there
        self.entity_call("Chat.RespOfficialChannelMemberUIds", channel, [int(aid) for aid in social.sessions if aid == me or not self.offline and social.online(aid)]
                         if channel in OFFICIAL.values() else [], eid=eid)
