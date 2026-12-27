"""Messages between players: whispers and groups (part igc of the second service, docs/social.md).

As with the friends: what the questions and answers hold was read from the client's scripts (InGameChatClient, ChatComponent), their numbers come
from a contributor's notes, and nothing was tried in the game yet.

Saved with the friends: "channels": {id: {"type", "name", "owner", "extra", "made", "members": {aid: {"joined", "read"}}, "messages": […]}}.
Times are in milliseconds."""
import json
import secrets
import time

import friends

ENSURE, CHANNELS, SAY, READ, INFO, UNREAD, LEAVE = 49, 53, 55, 57, 61, 139, 143
COMMANDS = {ENSURE, CHANNELS, SAY, READ, INFO, UNREAD, LEAVE}
SAID, NEWS, CHANGED = 132, 142, 146  # what we say without being asked: a message, the channels with new ones, a channel
NEW = 1  # kind of CHANGED; the only one in the notes. The client knows others (somebody has left, a new name), whose numbers we do not have
WHISPER, GROUP = 2, 3  # ChannelSummary.type. That 3 is a group is in ChatComponent
LETTERS = {WHISPER: "P", GROUP: "U"}  # that an id begins with: ChatComponent goes by it
NOT_IN = 40032  # an error after which the client forgets a whisper and asks for a new one
KEPT, MANY, LONG = 200, 100, 16000  # messages of a channel, players of a group, characters of a message with its extra; ours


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


class Chat:
    """That of one player. `social` is the module: it knows who is connected."""
    def __init__(self, social, aid):
        self.social, self.aid = social, aid

    def push(self, aid, command, payload):
        self.social.push(aid, self.social.MODULES["igc"], command, payload)

    def mine(self, name):
        channel = table().get(str(name or ""))
        if not channel or self.aid not in channel["members"]:
            raise friends.Refused(NOT_IN)
        return channel

    def row(self, name, channel):
        """A channel as this player sees it (Channel)."""
        me = channel["members"][self.aid]
        final = (seen(channel, self.aid) or [None])[-1]
        return {"channelId": name, "uids": list(channel["members"]), "channelName": channel["name"], "extra": channel["extra"],
                "ownerAid": channel["owner"], "isOwner": channel["owner"] == self.aid, "joinTs": me["joined"], "lastReadTs": me["read"],
                "ts": final["ts"] if final else channel["made"], **({"latestChannelMessage": final} if final else {})}

    def summary(self, name, channel, aid):
        """A channel as a player sees it (ChannelSummary)."""
        final = (seen(channel, aid) or [{}])[-1]
        return {"channelId": name, "type": channel["type"], "ownerAid": channel["owner"], "channelName": channel["name"], "extra": channel["extra"],
                "members": {aid: {"joinTs": one["joined"]} for aid, one in channel["members"].items()}, "total": len(channel["members"]),
                "lastMessageId": final.get("messageId", ""), "lastMessageTs": final.get("ts", 0), "lastMessage": final, "validTime": channel["made"]}

    def answer(self, command, wish):
        wish = wish if isinstance(wish, dict) else {}
        if command == ENSURE:
            return {"channelInfo": self.row(*self.ensure(wish))}
        if command == CHANNELS:
            kind = friends.number(wish.get("type"))
            rows = [self.row(name, one) for name, one in table().items() if self.aid in one["members"] and kind in (0, one["type"])]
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
        if command == INFO:
            before, after, span = (friends.number(wish.get(key)) for key in ("beforeTime", "afterTime", "limitTime"))
            after = max(after, now() - span if span else 0)
            found = [one for one in seen(channel, self.aid) if one["ts"] > after and (not before or one["ts"] < before)]
            return {"channelInfo": self.row(name, channel), "messages": found[-(friends.number(wish.get("limit")) or KEPT):],
                    "summary": self.summary(name, channel, self.aid)}
        if command == READ:
            with friends.STORE.change("channels"):
                me = table()[name]["members"][self.aid]
                me["read"] = max(me["read"], min(friends.number(wish.get("ts")), last(channel)))
            return {"channelId": name}
        if command == LEAVE and channel["type"] == GROUP:
            with friends.STORE.change("channels"):
                del channel["members"][self.aid]
                if not channel["members"]:
                    del table()[name]
                elif channel["owner"] == self.aid:
                    channel["owner"] = next(iter(channel["members"]))  # who has been there longest
        return {}

    def ensure(self, wish):
        """A new channel, the whisper that is there already, or more players for a group: (id, channel)."""
        others = dict.fromkeys(str(aid) for aid in wish.get("targets") or () if str(aid) != self.aid)
        if not all(self.social.exists(aid) for aid in others):
            raise friends.Refused(friends.GONE)
        about = wish.get("channelInfo") if isinstance(wish.get("channelInfo"), dict) else {}
        name = str(wish.get("channelId") or about.get("channelId") or "")
        if name:  # who knows the id of a group may come in, unless its owner has blocked him: the invitations of the client are messages with it
            channel = table().get(name)
            if not channel or self.aid not in channel["members"] and (channel["type"] != GROUP or friends.has_blocked(channel["owner"], self.aid)):
                raise friends.Refused(NOT_IN)
            if channel["type"] != GROUP or others and self.aid not in channel["members"]:
                others = {}
            return name, self.enter(name, channel, [self.aid, *others])
        if wish.get("p2p"):
            if len(others) != 1:
                raise friends.Refused(friends.GONE)
            name = LETTERS[WHISPER] + "_".join(sorted([self.aid, *others]))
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

    def enter(self, name, channel, who):
        """Whoever has blocked this player, or is blocked by him, does not get into a group with him this way."""
        if channel["type"] == GROUP:
            who = [aid for aid in who if not friends.has_blocked(aid, self.aid) and not friends.has_blocked(self.aid, aid)]
        fresh = [aid for aid in who if aid not in channel["members"]]
        if len(channel["members"]) + len(fresh) > MANY:
            raise friends.Refused(friends.FULL)
        if fresh:
            with friends.STORE.change("channels"):
                table()[name] = channel
                for aid in fresh:
                    channel["members"][aid] = {"joined": now(channel), "read": last(channel)}
        if channel["type"] == GROUP:
            for aid in fresh:
                if aid != self.aid:
                    self.push(aid, CHANGED, {"aid": aid, "channelChangeType": NEW, "channelSummary": self.summary(name, channel, aid), "changeMembers": fresh})
        return channel

    def say(self, name, channel, wish):
        extra = wish.get("extra", "")
        if len(str(wish.get("message") or "")) + len(json.dumps(extra)) > LONG:
            raise friends.Refused(NOT_IN)
        one = {"messageId": secrets.token_hex(12), "message": str(wish.get("message") or ""), "poster": self.aid, "ts": now(channel),
               "channelId": name, "messageType": friends.number(wish.get("messageType")), "at_all": bool(wish.get("at_all")),
               "at_aids": [str(aid) for aid in wish.get("at_aids") or ()][:MANY], "extra": extra}
        everybody = list(channel["members"])
        if channel["type"] == WHISPER and any(friends.has_blocked(aid, self.aid) for aid in everybody):
            everybody = [self.aid]  # it goes nowhere, and he is not told why
        else:
            with friends.STORE.change("channels"):
                channel["messages"].append(one)
                del channel["messages"][:-KEPT]
        for aid in everybody:  # he gets his own as well: the client waits for it
            self.push(aid, SAID, {"message": one})
        return one["messageId"]
