"""The chat (server/chat.py) without the game: python -I tools/test_chat.py [folder with the tables]"""
import asyncio
import json
import os
import sys
import types

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
from simfight import done, gate
from simsocial import IGC, SAF, Player, character, same

import chat
import friends
import social


async def main():
    log, write = [], gate.LOGF
    gate.LOGF = lambda line: (log.append(line), write(line))
    for aid, name in ("1", "Ana"), ("2", "Bo"), ("3", "Cy"):
        character(aid, name)
    server = await asyncio.start_server(social.serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    a, b, c = [await Player(aid).enter(port) for aid in "123"]

    async def say(who, channel, text, **more):
        return await who.ask(IGC, chat.SAY, {"aid": who.aid, "channelId": channel, "message": text, "messageType": 1, "at_all": False, **more})

    async def info(who, channel, **more):
        return await who.ask(IGC, chat.INFO, {"aid": who.aid, "channelId": channel, "beforeTime": 0, "limit": 200, **more})

    async def texts(who, channel, **more):
        return [one["message"] for one in (await info(who, channel, **more))["messages"]]

    async def heard(who):
        return [(said["message"]["poster"], said["message"]["message"]) for command, said in await who.told() if command == chat.SAID]

    async def changes(who):
        return [(said["channelChangeType"], said.get("changeMembers", []), [*said["channelSummary"]["members"]]) for command, said in await who.told() if command == chat.CHANGED]

    async def unread(who):
        await who.told()
        same("no channels in the answer itself", {*await who.ask(IGC, chat.UNREAD, {"ts": 0})}, {"fetchId", "ts"})
        (command, said), = await who.told()
        same("the news", (command, said["isLast"]), (chat.NEWS, True))
        return [one["channelId"] for one in said["infos"]]

    # a whisper
    wish = {"targets": ["2"], "p2p": True, "channelName": "P2P", "extra": {}}
    made = (await a.ask(IGC, chat.ENSURE, wish))["channelInfo"]
    whisper = made["channelId"]
    same("its id begins as the client wants it", whisper[0], "P")
    same("the same for both", (await b.ask(IGC, chat.ENSURE, {**wish, "targets": ["1"]}))["channelInfo"]["channelId"], whisper)
    for targets in [], ["1"], ["99"], ["2", "3"]:
        same(f"no whisper with {targets}", await a.ask(IGC, chat.ENSURE, {**wish, "targets": targets}), friends.GONE)
    extra = '{"ex": "abc"}'
    sent = await say(a, whisper, "hello", extra=extra)
    progress = social.sessions["1"].triumphs
    same("only the sender gets progress", (progress.count(18005), social.sessions["2"].triumphs.count(18005)), (1, 0))
    (kind, new), *more = await b.told()
    same("he learns of the channel", (kind, new["channelChangeType"], new["channelSummary"]["type"], [*new["channelSummary"]["members"]], "originalChannelSummary" in new),
         (chat.CHANGED, chat.CREATED, 0, ["1", "2"], False))
    got = [said["message"] for _, said in more]
    same("it arrives", [(one["messageId"], one["message"], one["poster"], one["channelId"], one["extra"]) for one in got],
         [(sent["messageId"], "hello", "1", whisper, extra)])
    same("the sender gets it too, for his client", await heard(a), [("1", "hello")])
    same("nobody else does", await heard(c), [])
    same("in milliseconds", got[0]["ts"] > 1e12, True)
    same("unread", (await unread(b), await unread(a), await unread(c)), ([whisper], [], []))
    await b.ask(IGC, chat.READ, {"aid": "2", "channelId": whisper, "ts": got[0]["ts"]})
    same("read", await unread(b), [])
    for text in "one", "two", "three":
        await say(b, whisper, text)
    found = (await info(a, whisper))["messages"]
    same("history", [one["message"] for one in found], ["hello", "one", "two", "three"])
    same("no two at once", len({one["ts"] for one in found}), 4)
    same("before", await texts(a, whisper, beforeTime=found[2]["ts"]), ["hello", "one"])
    same("after", await texts(a, whisper, afterTime=found[2]["ts"]), ["three"])
    same("the last ones", await texts(a, whisper, limit=2), ["two", "three"])
    chat.table()[whisper]["messages"][0]["ts"] -= 7200000
    same("of the last hour", await texts(a, whisper, limitTime=3600000), ["one", "two", "three"])

    # somebody who is not in it
    for name in whisper, "Pgone", "", None:
        same(f"not his: {name}", [await say(c, name, "x"), await info(c, name), await c.ask(IGC, chat.READ, {"channelId": name, "ts": 1}),
                                  await c.ask(IGC, chat.LEAVE, {"channelId": name}),
                                  await c.ask(IGC, chat.ENSURE, {"channelId": name or "P", "targets": ["3"]})], [chat.NOT_IN] * 5)
    same("a message to nowhere goes nowhere", await say(a, "Pgone", "secret"), chat.NOT_IN)
    await a.ask(IGC, chat.ENSURE, {"channelId": whisper, "targets": ["3"]})
    same("nobody is added to a whisper", [*chat.table()[whisper]["members"]], ["1", "2"])
    await a.ask(IGC, chat.LEAVE, {"aid": "1", "channelId": whisper})
    same("a whisper cannot be left", [*chat.table()[whisper]["members"]], ["1", "2"])
    same("nothing has been heard", [[text for _, text in await heard(who)] for who in (b, c)], [["one", "two", "three"], []])
    await a.told()
    same("too long", await say(a, whisper, "x" * (chat.LONG + 1)), chat.NOT_IN)
    same("rejected messages do not count", progress.count(18005), 1)

    # a group
    group = (await a.ask(IGC, chat.ENSURE, {"targets": ["2"], "p2p": False, "channelName": "Raid", "extra": {"k": "v"}}))["channelInfo"]
    name = group["channelId"]
    same("a group", (name[0], group["channelName"], group["isOwner"], group["extra"]), ("U", "Raid", True, {"k": "v"}))
    same("he is told", [(said["channelChangeType"], said["channelSummary"]["channelId"], said["channelSummary"]["type"]) for _, said in await b.told()],
         [(chat.CREATED, name, 3)])
    same("lists", [[one["channelId"] for one in (await who.ask(IGC, chat.CHANNELS, {"cursor": 0, "limit": 20, "aid": who.aid, "type": 3,
                    "no_get_all_type": True}))["channelInfo"]] for who in (a, b, c)], [[name], [name], []])
    found = await a.ask(IGC, chat.CHANNELS, {"cursor": 0, "limit": 1, "aid": "1"})
    same("lists by kind", [len((await a.ask(IGC, chat.CHANNELS, wanted))["channelInfo"]) for wanted in ({"type": 0}, {"type": 3}, {}, {"type": 9})], [1, 1, 2, 0])
    same("lists in parts", (found["count"], len(found["channelInfo"]), found["nextCursor"]), (2, 1, 1))
    second = await a.ask(IGC, chat.CHANNELS, {"cursor": found["nextCursor"], "limit": 1})
    same("last page", ([row["channelId"] for row in second["channelInfo"]], second["nextCursor"]), ([name], -1))
    end = await a.ask(IGC, chat.CHANNELS, {"cursor": second["nextCursor"], "limit": 1})
    same("the end cursor stays at the end", end, {"channelInfo": [], "count": 2, "nextCursor": -1})
    await say(a, name, "before")
    joined = await c.ask(IGC, chat.ENSURE, {"channelId": name, "targets": ["3"]})  # with the id from an invitation
    same("he comes in", joined["channelInfo"]["uids"], ["1", "2", "3"])
    await say(c, name, "hi")
    same("all hear it", [(await heard(who))[-1] for who in (a, b, c)], [("3", "hi")] * 3)
    # only the owner changes it
    for command, more in (chat.KICK, {"targets": ["2"]}), (chat.OWNER, {"toAid": "3"}), (chat.RENAME, {"channelName": "x"}), (chat.DELETE, {}), (chat.META, {"channelInfo": {"extra": {}}}):
        same(f"not his to change: {command}", await c.ask(IGC, command, {"aid": "3", "channelId": name, **more}), chat.NOT_IN)
        same(f"nor a whisper: {command}", (await a.ask(IGC, command, {"aid": "1", "channelId": whisper, **more}), len(chat.table()[whisper]["members"])), ({}, 2))
    for who in a, b, c:
        await who.told()
    await a.ask(IGC, chat.RENAME, {"channelId": name, "channelName": "Strike"})
    same("a new name", [(await who.told())[0][1]["channelSummary"]["channelName"] for who in (a, b, c)], ["Strike"] * 3)
    same("more about it", (await a.ask(IGC, chat.META, {"channelId": name, "channelInfo": {"extra": {"z": 1}}}))["channelInfo"]["extra"], {"z": 1})
    await a.told(), await b.told(), await c.told()
    await a.ask(IGC, chat.KICK, {"aid": "1", "channelId": name, "targets": ["3", "1", "99"]})
    same("all are told, he too", [await changes(who) for who in (a, b, c)], [[(chat.KICKED, ["3"], ["1", "2"])]] * 3)
    same("he is out", await say(c, name, "x"), chat.NOT_IN)
    same("he cannot come back by himself", await c.ask(IGC, chat.ENSURE, {"channelId": name, "targets": ["3"]}), chat.NOT_IN)
    await b.ask(IGC, chat.ENSURE, {"channelId": name, "targets": ["3"]})
    same("nor does another one let him in", [*chat.table()[name]["members"]], ["1", "2"])
    await a.ask(IGC, chat.ENSURE, {"channelId": name, "targets": ["3"]})
    same("he is back", [await changes(who) for who in (a, b, c)], [[(chat.JOINED, ["3"], ["1", "2", "3"])]] * 3)
    same("no new owner from outside", await a.ask(IGC, chat.OWNER, {"channelId": name, "toAid": "99"}), chat.NOT_IN)
    await a.ask(IGC, chat.OWNER, {"channelId": name, "toAid": "2"})
    said = [said for command, said in await b.told() if command == chat.CHANGED][0]
    same("a new owner", (said["channelChangeType"], {*said}, chat.table()[name]["owner"]),
         (chat.NEW_OWNER, {"channelChangeType", "channelSummary", "originalChannelSummary"}, "2"))
    await b.ask(IGC, chat.OWNER, {"channelId": name, "toAid": "1"})
    for who in a, b, c:
        await who.told()
    await a.ask(IGC, chat.LEAVE, {"aid": "1", "channelId": name})
    same("they see that he has left", [await changes(who) for who in (b, a)],
         [[(chat.LEFT, ["1"], ["2", "3"]), (chat.NEW_OWNER, [], ["2", "3"])], [(chat.LEFT, ["1"], ["2", "3"])]])
    same("he has left", (await say(a, name, "x"), (await info(b, name))["channelInfo"]["ownerAid"]), (chat.NOT_IN, "2"))
    for who in b, c:
        await who.ask(IGC, chat.LEAVE, {"aid": who.aid, "channelId": name})
    same("an empty group is gone", name in chat.table(), False)

    # blocked
    for who in a, b, c:
        await who.told()
    await b.ask(SAF, friends.BLOCK, {"target": "1"})
    before_echo = progress.count(18005)
    same("he is not told that he is blocked", (await say(a, whisper, "are you there"))["done"], True)
    same("progress does not reveal a block", progress.count(18005), before_echo + 1)
    same("only he sees it", (await heard(a), await heard(b)), ([("1", "are you there")], []))
    same("nor later", "are you there" in await texts(b, whisper), False)
    group = (await a.ask(IGC, chat.ENSURE, {"targets": ["2", "3"], "p2p": False, "channelName": "x"}))["channelInfo"]
    same("nor in a new group", group["uids"], ["1", "3"])

    await a.ask(IGC, chat.LEAVE, {"aid": "1", "channelId": group["channelId"]})
    await c.ask(IGC, chat.LEAVE, {"aid": "3", "channelId": group["channelId"]})
    name = (await b.ask(IGC, chat.ENSURE, {"targets": ["3"], "p2p": False, "channelName": "y"}))["channelInfo"]["channelId"]
    await say(b, name, "old secret")
    same("the owner has blocked him", await a.ask(IGC, chat.ENSURE, {"channelId": name, "targets": ["1"]}), chat.NOT_IN)
    await b.ask(SAF, friends.UNBLOCK, {"target": "1"})
    came = await a.ask(IGC, chat.ENSURE, {"channelId": name, "targets": ["1"]})
    everything = [came, await info(a, name), await a.ask(IGC, chat.CHANNELS, {"cursor": 0, "limit": 9}), await unread(a)]
    same("nothing from before he came", "old secret" in str(everything), False)
    await say(b, name, "welcome")
    same("but what comes after", (await texts(a, name), await texts(c, name)), (["welcome"], ["old secret", "welcome"]))
    await b.ask(IGC, chat.KICK, {"channelId": name, "targets": ["3"]})
    await b.ask(SAF, friends.BLOCK, {"target": "3"})
    await c.told()
    await a.ask(IGC, chat.ENSURE, {"channelId": name, "targets": ["3"]})
    await say(b, name, "without him")
    same("blocked by the owner: nobody lets him in", ([*chat.table()[name]["members"]], await c.told()), (["2", "1"], []))
    await b.ask(SAF, friends.UNBLOCK, {"target": "3"})
    same("which is unread", name in await unread(a), True)

    # a clock that stands still
    real, chat.time = chat.time, types.SimpleNamespace(time=lambda: 2e9)
    name = (await a.ask(IGC, chat.ENSURE, {**wish, "targets": ["3"]}))["channelInfo"]["channelId"]
    await say(a, name, "first")
    same("the first message is unread", name in await unread(c), True)
    await c.ask(IGC, chat.READ, {"channelId": name, "ts": 9e12})
    await say(a, name, "second")
    same("read is only what was there", name in await unread(c), True)
    chat.time = real

    # a disk that does not take anything
    for who in a, b, c:
        await who.told()
    chat.KEPT, kept, before = 2, chat.KEPT, await texts(a, whisper)
    real, friends.os.replace = os.replace, lambda *paths: (_ for _ in ()).throw(OSError(28, "full"))
    sent_before = progress.count(18005)
    same("not said", await say(a, whisper, "lost"), social.BROKEN)
    same("failed write does not count", progress.count(18005), sent_before)
    same("no new group", await a.ask(IGC, chat.ENSURE, {"targets": ["2"], "p2p": False, "channelName": "z"}), social.BROKEN)
    same("nobody is told", (await a.told(), await b.told()), ([], []))
    os.replace, chat.KEPT = real, kept
    same("nothing is lost, the old ones neither", await texts(a, whisper), before)
    friends.STORE.path = None
    same("nor after a restart", await texts(a, whisper), before)

    # the log
    same("nothing that they wrote is in it", [word for word in ("hello", "old secret", "welcome", "are you there") if any(word in line for line in log)], [])

    # the world, and the place where one is
    await b.ask(SAF, friends.UNBLOCK, {"target": "1"})
    for who in a, b, c:
        await who.told()
    session = social.sessions
    same("what the client is told", {name: value for name, value in session["1"].chat_props().items() if name.startswith("Chat")}, {"Chat_officialChannels": {12: {"subUniChannelId": chat.EVERYWHERE}, 15: {"subUniChannelId": chat.MENTORS}}})
    here = chat.place(session["1"])
    session["3"].spaceno = 7
    progress.state()["counts"]["18005"] = 999
    await say(a, chat.EVERYWHERE, "hello world")
    same("world chat counts once for all recipients", progress.count(18005), 1000)
    same("chat Triumph ready to claim", 18005 in progress.state()["ready"], True)
    same("all hear it", [await heard(who) for who in (a, b, c)], [[("1", "hello world")]] * 3)
    counted = []
    session["1"].mentor.did = counted.append
    await say(a, chat.MENTORS, "hello mentors")
    same("the Mentor channel: all hear it, and it counts", ([await heard(who) for who in (a, b, c)], counted), ([[("1", "hello mentors")]] * 3, [chat.mentor.CHANNEL]))
    same("the world is another one", await texts(a, chat.EVERYWHERE), ["hello world"])
    await say(a, here, "hello haven")
    same("only who is there", [await heard(who) for who in (a, b, c)], [[("1", "hello haven")]] * 2 + [[]])
    same("nobody else", (await say(c, here, "x"), await info(c, here)), (chat.NOT_IN, chat.NOT_IN))
    found = await info(b, here, limitTime=3600000)
    same("what was said there", ([one["message"] for one in found["messages"]], found["channelInfo"]["uids"], found["summary"]["type"]),
         (["hello haven"], ["2", "1"], chat.SYSTEM))
    same("read", await a.ask(IGC, chat.READ, {"channelId": here, "ts": 1}), {"channelId": here})
    session["2"].spaceno = 7
    same("he has gone", await say(b, here, "x"), chat.NOT_IN)
    same("and is there", await texts(b, chat.place(session["2"])), [])
    session["1"].dungeon, session["1"].space_id = 5, "one"
    session["2"].dungeon, session["2"].space_id, session["2"].spaceno = 5, "two", session["1"].spaceno
    same("two missions", chat.place(session["1"]) != chat.place(session["2"]), True)
    await a.told()
    await b.ask(SAF, friends.BLOCK, {"target": "1"})
    await say(a, chat.EVERYWHERE, "again")
    same("not from whom he has blocked", ([await heard(who) for who in (a, b, c)], await texts(b, chat.EVERYWHERE)),
         ([[("1", "again")], [], [("1", "again")]], []))
    same("which world", await a.ask(IGC, chat.MY_WORLD, {"channelId": chat.EVERYWHERE}), {"channelId": chat.EVERYWHERE})
    same("they are not among his channels", [one["channelId"][0] for one in (await a.ask(IGC, chat.CHANNELS, {}))["channelInfo"] if one["channelId"][0] not in "PU"], [])
    same("nor saved", chat.EVERYWHERE in chat.table(), False)
    for name in chat.EVERYWHERE, here:
        await a.ask(IGC, chat.LEAVE, {"channelId": name})

    # Clan chat follows membership, even if a client keeps using the old channel id.
    await b.ask(SAF, friends.UNBLOCK, {"target": "1"})
    for who in a, b, c:
        await who.told()
    members = {"1": {"joined": 1}, "2": {"joined": 1}}
    gate.DB.data.setdefault("clans", {})["owls"] = {"id": "owls", "members": members}
    for aid in "123":
        session[aid].avatar["clan"] = {"id": "owls"}
    pack = session["1"].clan.channel()
    await say(a, pack, "hello pack")
    same("only current members", [await heard(who) for who in (a, b, c)], [[("1", "hello pack")]] * 2 + [[]])
    same("outsider with a stale id", (await say(c, pack, "x"), await info(c, pack)), (chat.NOT_IN, chat.NOT_IN))
    same("credit only for the sender", [session[i].avatar.get("packMessages", 0) for i in "123"], [1, 0, 0])
    members["3"] = {"joined": chat.time.time()}
    same("no earlier messages", await texts(c, pack), [])
    del members["2"]
    await say(a, pack, "welcome")
    same("new member sees later messages", await texts(c, pack), ["welcome"])
    same("former member loses access", (await heard(b), await info(b, pack)), ([], chat.NOT_IN))
    same("clan messages stay in memory", pack in chat.table(), False)
    for aid in "123":
        session[aid].avatar.pop("clan")
    gate.DB.data["clans"].pop("owls")
    await texts(a, chat.EVERYWHERE)
    same("empty channel removed", pack in chat.halls, False)

    # the fireteam
    await b.ask(SAF, friends.UNBLOCK, {"target": "1"})
    crew = types.SimpleNamespace(channel="Tteam")
    def strikes(team, since=0.0):
        return types.SimpleNamespace(fireteam=types.SimpleNamespace(team=team, since=since))
    session["1"].strikes, session["2"].strikes, session["3"].strikes = strikes(crew), strikes(crew), strikes(None)
    for who in a, b, c:
        await who.told()
    await say(a, "Tteam", "hello team")
    same("the fireteam hears it, wherever they are", [await heard(who) for who in (a, b, c)], [[("1", "hello team")]] * 2 + [[]])
    same("and nobody else gets in", (await say(c, "Tteam", "x"), await info(c, "Tteam")), (chat.NOT_IN, chat.NOT_IN))
    same("nor in the log", [line for line in log if "hello team" in line], [])
    chat.halls["Tteam"]["messages"][0]["ts"] -= 5000
    session["3"].strikes = strikes(crew, chat.time.time() - 1)
    same("nothing from before he came", (await texts(c, "Tteam"), await texts(b, "Tteam")), ([], ["hello team"]))
    await say(b, "Tteam", "welcome")
    same("but what comes after", (await texts(c, "Tteam"), (await info(c, "Tteam"))["channelInfo"]["latestChannelMessage"]["message"]), (["welcome"], "welcome"))
    session["2"].strikes = strikes(None)
    same("he has left", (await say(b, "Tteam", "x"), await info(b, "Tteam")), (chat.NOT_IN, chat.NOT_IN))
    await c.told()
    await say(a, "Tteam", "without him")
    same("and hears nothing more", ("without him" in str(await b.told()), "without him" in str(await c.told())), (False, True))
    session["1"].strikes = session["3"].strikes = strikes(None)
    await texts(a, chat.EVERYWHERE)
    same("the fireteam is gone, and so is what they wrote", ("Tteam" in chat.halls, "Tteam" in chat.table()), (False, False))
    await b.ask(SAF, friends.BLOCK, {"target": "1"})

    # after a restart
    friends.STORE.path = None
    same("still there", await texts(b, whisper), ["hello", "one", "two", "three"])

    # a whisper that only the client knows: the save is another one
    chat.table().pop(whisper)
    same("not for others", (await say(c, whisper, "x"), whisper in chat.table()), (chat.NOT_IN, False))
    for wrong in "P1_1", "P2_1", "P1_99", "P1", "P1_2_3", "U1_2":
        same(f"not a whisper of theirs: {wrong}", (await say(a, wrong, "x"), wrong in chat.table()), (chat.NOT_IN, False))
    same("b has blocked a", friends.has_blocked("2", "1"), True)
    same("it is made again", (await say(b, whisper, "one"))["done"], True)
    same("for both", (await texts(a, whisper), await texts(b, whisper)), (["one"], ["one"]))
    for text in "two", "three":
        await say(b, whisper, text)

    # the lock on the chat and the friends (ChildProtectComponent)
    me, seen = session["1"], {}
    me.set_props = lambda eid, props: seen.update(props)
    same("a new player: the client has not asked yet", me.open_props(),
         {"ChildProtect_openChat": False, "ChildProtect_initOpenChat": False, "ChildProtect_openFriend": False, "ChildProtect_initOpenFriend": False})
    me.cs_ChildProtect__ActiviteFunction(me.avatar_id, 1, True)
    same("the chat opens", seen, {"ChildProtect_openChat": True, "ChildProtect_initOpenChat": True})
    me.cs_ChildProtect__ActiviteFunction(me.avatar_id, 2, True)
    me.cs_ChildProtect__ActiviteFunction(me.avatar_id, 1, False)
    me.cs_ChildProtect__ActiviteFunction(me.avatar_id, 9, True)
    for wrong in ("false", None, 2, [1]):
        me.cs_ChildProtect__ActiviteFunction(me.avatar_id, 1, wrong)
        me.cs_ChildProtect__ActiviteFunction(me.avatar_id, wrong if wrong != 2 else "2", False)
    same("what he has chosen stays", me.open_props(),
         {"ChildProtect_openChat": False, "ChildProtect_initOpenChat": True, "ChildProtect_openFriend": True, "ChildProtect_initOpenFriend": True})

    before, me.avatar = me.open_props(), json.loads(json.dumps(me.avatar))  # as it is written to the file and read again
    same("also after a restart", me.open_props(), before)

    chat.KEPT = 3
    await say(b, whisper, "four")
    same("the oldest ones go", await texts(b, whisper), ["two", "three", "four"])

    def greetings():
        return [(session[aid].triumphs.count(18006), session[aid].handbook.count(120158)) for aid in "123"]

    await say(a, whisper, "/hi")
    await say(b, whisper, "/hi")
    same("blocked greetings do not count", greetings(), [(0, 0)] * 3)
    await b.ask(SAF, friends.UNBLOCK, {"target": "1"})
    await say(a, whisper, "/hi")
    await say(a, whisper, "/hi")
    same("a one-sided greeting is not an exchange", greetings(), [(0, 0)] * 3)
    session["1"].greeting = "2", 0
    await say(b, whisper, "/hi")
    same("an expired greeting does not count", greetings(), [(0, 0)] * 3)
    await say(a, whisper, "/hi")
    await say(a, whisper, "/hi")
    same("both get one greeting", greetings(), [(1, 1), (1, 1), (0, 0)])

    # The nearby-player prompt needs the original invitation and mutual visibility.
    first, second = session["1"], session["2"]
    prompts = []
    first.entity_call = second.entity_call = lambda *args, **kw: prompts.append((args, kw["eid"]))
    first.others.seen = lambda: [second]
    second.others.seen = lambda: []
    first.cs_BreakIce__ReqSayHi(None, 2, 0)
    same("the recipient cannot see him", prompts, [])
    second.others.seen = lambda: [first]
    second.cs_BreakIce__ReqReplySayHi(None, 1)
    first.cs_BreakIce__ReqSayHi(None, 2, -1)
    same("no request or unknown emote", prompts, [])
    first.cs_BreakIce__ReqSayHi(None, 2, 0)
    first.cs_BreakIce__ReqSayHi(None, 2, 0)
    same("one prompt", prompts, [(("BreakIce.NotifyOnSayHi", "Ana", 0), b"Bo")])
    second.cs_BreakIce__ReqReplySayHi(None, 1)
    second.cs_BreakIce__ReqReplySayHi(None, 1)
    same("one response", prompts[1:], [(("BreakIce.NotifySayHiDone", "Bo", False), b"Ana")])
    same("each gets one more greeting", greetings(), [(2, 2), (2, 2), (0, 0)])

    same("mail is still mail", (await a.ask(IGC, 323, {"before_time": 0, "limit": 50, "excludeStates": ["deleted"]}))["data"], [])
    for who in a, b, c:
        await who.leave()
    server.close()


asyncio.run(main())
done()
