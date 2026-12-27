"""Friends (server/friends.py) without the game: python -I tools/test_friends.py [folder with the tables]
Several players are connected to the social service over loopback, each with questions as the client's scripts write them."""
import asyncio
import base64
import json
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
from simfight import check, done, gate, session

import friends
import social

SAF, USERS = social.MODULES["saf"], social.MODULES["svc-user"]


def same(name, got, want):
    if got != want:
        print(f"  {name}: {got!r}, not {want!r}")
    check(name, got == want, True)


class Player:
    """The client's side of a connection."""
    def __init__(self, aid):
        self.aid, self.pushes, self.heads = aid, [], []

    async def enter(self, port):
        self.reader, self.writer = await asyncio.open_connection("127.0.0.1", port)
        await self.reader.readexactly(12)
        self.writer.write(bytes([10, 0, 0, 0, 0, 0, 0, 0, 0, 0]))
        same("the login says who he is", (await self.ask(USERS, 1, {}))["client_info"]["aid"], self.aid)
        return self

    async def read(self):
        size, part, command = social.HEAD.unpack(await asyncio.wait_for(self.reader.readexactly(social.HEAD.size), 5))
        return part, json.loads(await self.reader.readexactly(size - social.HEAD.size))

    async def ask(self, part, command, payload, aid=None, number=1):
        """The answer, or the number of the error. What is pushed before it is kept."""
        self.writer.write(social.frame(part, number, {"header": {"rpcid": "7", "aid": aid or self.aid}, "body": {
            "cmd": command, "payload": base64.b64encode(json.dumps(payload).encode()).decode()}}))
        while True:
            _, found = await self.read()
            said = json.loads(base64.b64decode(found["body"]["payload"]))
            if found["header"]["rpcid"] == "7":
                same("the answer belongs to the question", found["body"]["cmd"], command + 1)
                return found["header"]["errorcode"] or said
            self.heads.append(found["header"])
            self.pushes.append((found["body"]["cmd"], said))

    async def told(self):
        """What he has been told since the last time."""
        await self.ask(USERS, social.NOW, {})  # everything before the answer has come by then
        found, self.pushes = self.pushes, []
        return found

    async def saf(self, command, **payload):
        return await self.ask(SAF, command, payload)

    async def friends(self):
        found = await self.saf(friends.LIST, cursor=0, limit=100)
        same("total", found["total"], len(found["friends"]))
        return [one["aid"] for one in found["friends"]]

    async def ended(self):
        try:
            await self.read()
            return False
        except (asyncio.IncompleteReadError, ConnectionError):
            return True

    async def leave(self):
        self.writer.close()
        await asyncio.sleep(0.05)


async def main():
    for aid, name in ("1", "Ana"), ("2", "Bo"), ("3", "Cy"), ("4", "Anabel"):
        who = session()
        who.avatar.update(roleid=aid, name=name)
        who.avatar_id = name.encode()
        gate.DB.data["avatars"][aid] = who.avatar
        if aid != "4":  # she has a character here and has never come
            social.sessions[aid] = who
    server = await asyncio.start_server(social.serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    a, b, c = [await Player(aid).enter(port) for aid in "123"]

    same("nobody yet", await a.friends(), [])
    found = await a.ask(USERS, 15, {"name": "ana", "cursor": 0, "limit": 20})
    same("search", [(one["aid"], one["is_online"]) for one in found["users"]], [("1", True), ("4", False)])
    found = await a.ask(USERS, 15, {"name": "a", "cursor": 0, "limit": 1})
    same("search, in parts", ([one["aid"] for one in found["users"]], found["cursor"]), (["1"], 1))
    same("a search for nothing", (await a.ask(USERS, 15, {"name": " ", "cursor": 0, "limit": 20}))["users"], [])

    # an invitation
    for nobody in "1", "99", "":
        same("nobody to invite", await a.saf(friends.SEND, target=nobody), friends.GONE)
    one = (await a.saf(friends.SEND, target="2", intimate_relationship=0, extra={"name": "Ana"}))["invitation"]
    same("whom it is from", (one["fromAid"], one["toAid"], one["status"]), ("1", "2", friends.PENDING))
    got = await b.told()
    same("he is told", [(command, said["invitation"]["id"]) for command, said in got], [(command, one["id"]) for command in friends.INVITED])
    same("the first push", (b.heads[0]["rpcid"], b.heads[0]["metaData"]), ("P1", {"first-push-packet": "1"}))
    same("the second push", (b.heads[1]["rpcid"], b.heads[1]["metaData"]), ("P2", {}))
    same("only one at a time", (await a.saf(friends.SEND, target="2"))["invitation"]["id"], one["id"])
    same("he is told once", await b.told(), [])
    lists = [(await who.saf(friends.INVITATIONS, cursor=0, limit=50, received=got))["invitations"] for who, got in ((a, False), (a, True), (b, True))]
    same("lists of invitations", [len(rows) for rows in lists], [1, 0, 1])

    # only he can answer it
    for who in a, c:
        same("not his to accept", await who.saf(friends.ACCEPT, invitation=one), friends.GONE)
        same("not his to decline", await who.saf(friends.REJECT, invitation=one, reason=0), friends.GONE)
    same("no invitation", await b.saf(friends.ACCEPT), friends.GONE)
    same("still nobody", await a.friends(), [])
    # what he sends back is not believed: neither who it is from nor to whom
    done_ = await b.saf(friends.ACCEPT, invitation={**one, "fromAid": "3", "toAid": "1"})
    same("accepted", (done_["invitation"]["status"], done_["invitation"]["fromAid"]), (friends.ACCEPTED, "1"))
    same("friends", [await who.friends() for who in (a, b, c)], [["2"], ["1"], []])
    same("both are told", [[(cmd, said["user"]["aid"]) for cmd, said in await who.told()] for who in (a, b)],
         [[(friends.ADDED, "2")], [(friends.ADDED, "1")]])
    same("only once", await b.saf(friends.ACCEPT, invitation=one), friends.GONE)
    same("he is one already", await a.saf(friends.SEND, target="2"), friends.GONE)

    # notes and groups
    group = (await a.saf(friends.NEW_GROUP, name="Raid"))["group"]["id"]
    await a.saf(friends.RENAME, groupId=group, name="Strike")
    await a.saf(friends.NOTE, target="2", note="from work")
    await a.saf(friends.SET_GROUP, target="2", groupId=group)
    him = (await a.saf(friends.LIST, cursor=0, limit=100))["friends"][0]
    same("note and group", (him["note"], him["group_id"], him["name"]), ("from work", group, "Bo"))
    same("the note stays when the client asks again", (await a.ask(social.BASE, 0, {"aids": ["2"]}, number=social.USERS))["data"][0]["note"], "from work")
    same("he does not see it", (await b.saf(friends.LIST, cursor=0, limit=100))["friends"][0]["note"], "")
    same("groups", (await a.saf(friends.GROUPS))["groups"], [{"id": group, "name": "Strike"}])
    await a.saf(friends.DROP_GROUP, groupId=group)
    same("without the group", (await a.saf(friends.LIST, cursor=0, limit=100))["friends"][0]["group_id"], "")

    # coming and going
    await b.leave()
    same("he is gone", [(cmd, said["user"]["aid"], said["user"]["is_online"]) for cmd, said in await a.told()], [(friends.CHANGED, "2", False)])
    same("gone in the list", (await a.saf(friends.LIST, cursor=0, limit=100))["friends"][0]["is_online"], False)
    same("others are not told", await c.told(), [])
    del social.sessions["2"]  # as after a restart of the server
    friends.STORE.path = None
    card = social.card("2", "name,onlineState,teamLevel")
    same("his card is still there", card, {"name": "Bo", "onlineState": 0, "teamLevel": 60})
    same("they are still friends", await a.friends(), ["2"])
    who = session()
    who.avatar, who.avatar_id = gate.DB.data["avatars"]["2"], b"Bo"
    social.sessions["2"] = who
    spare = await Player("2").enter(port)
    b = await Player("2").enter(port)
    same("he is back", [(cmd, said["user"]["is_online"]) for cmd, said in await a.told()], [(friends.CHANGED, True)])
    again = await Player("2").enter(port)
    for name in "2", None:  # the old connection is over, whether it says a name or not
        old = b if name else spare
        old.writer.write(social.frame(SAF, 1, {"header": {"rpcid": "7", **({"aid": name} if name else {})}, "body": {"cmd": friends.LIST}}))
        same("the old connection is over", await old.ended(), True)
    await b.leave()  # and its end is not that of the new one
    same("he never went", (await a.told(), social.card("2", "onlineState")), ([], {"onlineState": 1}))
    b = again

    # the end of it
    await a.saf(friends.DELETE, target="2")
    same("no friends", [await a.friends(), await b.friends()], [[], []])
    same("both know", [[(cmd, said["user"]["aid"]) for cmd, said in await who.told()] for who in (a, b)],
         [[(friends.DELETED, "2")], [(friends.DELETED, "1")]])

    # declined
    one = (await c.saf(friends.SEND, target="1"))["invitation"]
    same("declined", (await a.saf(friends.REJECT, invitation=one, reason=0))["invitation"]["status"], friends.REJECTED)
    same("nothing left", ((await a.saf(friends.INVITATIONS, received=True))["invitations"], await a.friends()), ([], []))

    # blocked
    one = (await c.saf(friends.SEND, target="1"))["invitation"]
    await a.told()
    await a.saf(friends.BLOCK, target="3")
    same("blocked players", [row["aid"] for row in (await a.saf(friends.BLOCKED, cursor=0, limit=100))["blacklist"]], ["3"])
    same("his invitation is gone", await a.saf(friends.ACCEPT, invitation=one), friends.GONE)
    same("he is not told that he is blocked", (await c.saf(friends.SEND, target="1"))["invitation"]["status"], friends.PENDING)
    same("and nothing arrives", (await a.told(), (await a.saf(friends.INVITATIONS, received=True))["invitations"]), ([], []))
    await a.saf(friends.UNBLOCK, target="3")
    one = (await c.saf(friends.SEND, target="1"))["invitation"]
    await a.saf(friends.ACCEPT, invitation=one)
    same("no longer blocked", await a.friends(), ["3"])
    await a.saf(friends.BLOCK, target="3")
    same("blocking ends it", [await a.friends(), await c.friends()], [[], []])

    # old ones, and too many
    one = (await a.saf(friends.SEND, target="2"))["invitation"]
    friends.STORE.get("invitations")[one["id"]]["ts"] -= friends.DAYS * 86400 + 1
    same("too old", await b.saf(friends.ACCEPT, invitation=one), friends.GONE)
    friends.MOST["Friends"] = 0
    same("too many friends", await a.saf(friends.SEND, target="2"), friends.FULL)
    friends.MOST["Friends"] = 200

    found = await a.saf(friends.CONFIG, keys=["RuntimeConfig.Limit.Friends", "other"])
    same("settings", found, {"configs": {"RuntimeConfig.Limit.Friends": {"v": {"limit": 200}}}})
    same("status", await a.saf(friends.STATUS, status={"status": "busy"}), {"status": {"status": "busy"}})
    same("a question that we do not know", await a.saf(999), {})

    # somebody else's name
    c.writer.write(social.frame(SAF, 1, {"header": {"rpcid": "7", "aid": "1"}, "body": {"cmd": friends.LIST}}))
    same("a connection stays with one player", await c.ended(), True)

    # a disk that does not take anything
    await a.saf(friends.ACCEPT, invitation=(await b.saf(friends.SEND, target="1"))["invitation"])
    await a.told()
    real, friends.os.replace = os.replace, lambda *paths: (_ for _ in ()).throw(OSError(28, "full"))
    await b.leave()
    same("he can leave", ([said["user"]["is_online"] for _, said in await a.told()], "2" in social.connections), ([False], False))
    b = await Player("2").enter(port)
    same("and come", ([said["user"]["is_online"] for _, said in await a.told()], "2" in social.connections), ([True], True))
    os.replace = real

    # before he is on the game server
    who = social.sessions.pop("3")
    early = await Player("3").enter(port)
    same("not there yet", "3" in social.connections, False)
    social.sessions["3"] = who
    await early.told()
    same("there", "3" in social.connections, True)
    await early.leave()

    # each save has its own
    first, folder = gate.DB.path, os.path.dirname(gate.DB.path)
    names = {"A.json": ["2"], "B.json": [], "social.json": []}
    for name, wanted in names.items():
        gate.DB.path = os.path.join(folder, name)
        same(f"nobody in {name} yet", await a.friends(), [])
        if wanted:
            await a.saf(friends.ACCEPT, invitation=(await b.saf(friends.SEND, target="1"))["invitation"])
        else:
            friends.STORE.save()
    for name, wanted in names.items():
        gate.DB.path = os.path.join(folder, name)
        same(f"friends in {name}", await a.friends(), wanted)
    same("nothing among the saves", [name for name in os.listdir(folder) if name in names], [])
    gate.DB.path = first

    # a file that cannot be read is kept
    with open(friends.path(), "w", encoding="utf-8") as f:
        f.write("{")
    friends.STORE.path = None
    same("a broken file", await a.friends(), [])
    same("it is still there", open(friends.path() + ".broken", encoding="utf-8").read(), "{")
    for who in a, b:
        await who.leave()
    server.close()


asyncio.run(main())
done()
