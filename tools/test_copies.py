"""Copies of a place (server/copies.py) without the game: python -I tools/test_copies.py. Needs your own runtime/tables, see simfight.py."""
import os
import sys
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight  # noqa: E402
import chat  # noqa: E402
import copies  # noqa: E402
import drserver  # noqa: E402
import friends  # noqa: E402
import gate  # noqa: E402
import others  # noqa: E402
import social  # noqa: E402

HAVEN, JIANGSHI, RED_SEA, SPOT = 100101, 100201, 100301, (1.0, 2.0, 3.0)


class Copies(unittest.TestCase):
    def setUp(self):
        self.proto = types.SimpleNamespace(transport=types.SimpleNamespace(sendto=lambda *args: None), sessions={})
        self.addCleanup(patch.stopall)
        chat.halls.clear()

    def full(self, most):
        patch.dict(os.environ, DRGATE_PLACE_SIZE=str(most)).start()

    def player(self, aid, place=HAVEN, **more):
        """Somebody who has just come into a place."""
        one = simfight.session()
        one.proto, one.spaceno, one.avatar["roleid"], one.avatar["name"], one.avatar_id = self.proto, None, aid, "P" + aid, aid.encode() * 16
        one.guids[one.avatar_id] = int(aid)
        one.others.public = {"name": "P" + aid}
        self.proto.sessions[aid] = one
        self.go(one, place, **more)
        return one

    def go(self, one, place, ex_data=None, **more):
        one.enter_space(place, SPOT, 0.0, ex_data, **more)
        self.arrive(one)

    @staticmethod
    def arrive(one):
        one.arrived = one.settled = True

    def look(self):
        for one in self.proto.sessions.values():
            one.others.next = 0.0
            one.others.tick(others.time.monotonic())

    def seen(self, one):
        return {other.avatar["roleid"] for other in one.others.seen()}

    def test_sizes_of_the_live_game(self):
        self.assertEqual([copies.size(place) for place in (HAVEN, JIANGSHI, RED_SEA)], [60, 16, 16])

    def test_alone(self):
        """Always in the first one, with the same chat channel as before, whatever he does."""
        one = self.player("1")
        ids = set()
        for place, more in ((HAVEN, None), (JIANGSHI, None), (HAVEN, None), (HAVEN, {"dungeon": 601301}), (HAVEN, None)):
            self.go(one, place, more)
            ids.add(one.space_id)
            self.assertEqual((one.copy, chat.place(one)), (1, f"S{place}" + (f"_{one.space_id}" if more else "")))
        self.assertEqual(len(ids), 5)  # the client gets a new id each time, as before

    def test_two_havens(self):
        self.full(2)
        a, b, c = (self.player(aid) for aid in "123")
        self.assertEqual([one.copy for one in (a, b, c)], [1, 1, 2])
        self.look()
        self.assertEqual([self.seen(one) for one in (a, b, c)], [{"2"}, {"1"}, set()])
        d = self.player("4")
        self.look()
        self.assertEqual((d.copy, self.seen(c), self.seen(d)), (2, {"4"}, {"3"}))

    def test_after_a_change_the_old_one_is_silent(self):
        self.full(2)
        a, b, c = (self.player(aid) for aid in "123")
        self.look()
        self.proto.sessions.pop("1")
        self.go(b, HAVEN, copy=2)
        told = []
        b.entity_call = c.entity_call = lambda method, *args, **more: told.append(method)
        self.assertEqual((a.others.watching(), b.others.watching(), self.seen(a)), ([], [], set()))
        self.look()
        self.assertEqual((self.seen(b), self.seen(c)), ({"3"}, {"2"}))

    def test_somebody_who_still_loads_has_his_seat(self):
        self.full(1)
        a = self.player("1")
        a.arrived = a.settled = False
        self.assertEqual(self.player("2").copy, 2)

    def test_who_is_gone_has_none(self):
        self.full(1)
        for how in ({"over": True}, {"dungeon": 601301}):
            with self.subTest(how):
                self.proto.sessions.clear()
                vars(self.player("1")).update(how)
                self.assertEqual(self.player("2").copy, 1)

    def test_who_is_silent_can_come_back(self):
        """His connection was gone for a moment. The others do not see him then, but nobody has got his seat."""
        self.full(1)
        a = self.player("1")
        a.last_seen = others.time.monotonic() - others.SILENT - 1
        b = self.player("2")
        a.last_seen = others.time.monotonic()
        self.look()
        self.assertEqual((a.copy, b.copy, self.seen(a), self.seen(b)), (1, 2, set(), set()))
        self.assertNotEqual(chat.place(a), chat.place(b))
        self.proto.sessions.pop("1")  # the server has closed it
        self.assertEqual(self.player("3").copy, 1)

    def test_he_comes_back_on_another_connection(self):
        """His own old one does not take his seat."""
        self.full(1)
        old = self.player("1")
        self.proto.sessions["old"] = old
        self.assertEqual(self.player("1").copy, 1)

    def test_he_stays_with_the_others(self):
        """Somebody who travels inside of a place keeps his copy, also when another one has more players."""
        self.full(3)
        a, b, c, d, e = (self.player(aid) for aid in "12345")
        self.assertEqual([one.copy for one in (a, b, c, d, e)], [1, 1, 1, 2, 2])
        self.go(d, HAVEN)
        self.assertEqual(d.copy, 2)
        self.go(a, JIANGSHI)
        self.go(d, HAVEN)
        self.assertEqual(d.copy, 2)
        self.go(a, HAVEN)  # and he comes back to where the most are: two and two, so the first one
        self.assertEqual(a.copy, 1)

    def test_to_a_friend(self):
        self.full(2)
        a, b, c = (self.player(aid) for aid in "123")
        self.go(b, JIANGSHI)
        self.assertTrue(copies.join(b, c))
        self.assertEqual((b.spaceno, b.copy, b.position), (HAVEN, 2, SPOT))
        self.arrive(b)
        before = a.space_id
        self.assertFalse(copies.join(a, c))  # full
        self.assertEqual((a.copy, a.space_id), (1, before))
        self.go(c, HAVEN, {"dungeon": 601301})
        self.assertFalse(copies.join(a, c))  # in a mission
        c.dungeon, c.arrived = None, False
        self.assertFalse(copies.join(a, c))  # on his way
        self.assertFalse(copies.join(a, a))

    def test_chat(self):
        """Local messages and what was said before stay in the copy, the world and whispers do not."""
        self.full(1)
        a, b = self.player("1"), self.player("2")
        service = types.SimpleNamespace(sessions={"1": a, "2": b}, connections={"1": 1, "2": 1}, exists=lambda aid: aid in ("1", "2"))
        first, second = chat.Chat(service, "1"), chat.Chat(service, "2")
        self.assertEqual((chat.place(a), chat.place(b)), (f"S{HAVEN}", f"S{HAVEN}_2"))
        first.hall(chat.place(a))["messages"].append({"poster": "1", "ts": 1})
        self.assertEqual(len(second.hall(chat.place(b))["messages"]), 0)
        self.assertIsNone(second.hall(chat.place(a)))
        self.assertEqual(set(second.hall(chat.EVERYWHERE)["members"]), {"1", "2"})
        self.assertEqual(first.whisper("2"), second.whisper("1"))
        with patch.object(friends, "has_blocked", return_value=False):
            self.go(b, HAVEN, copy=1)
            self.assertEqual(len(second.seen(second.hall(chat.place(b)))), 1)

    def test_offline(self):
        """Who has chosen Offline meets nobody, takes nobody's seat, and is not online for his friends."""
        a, b, c = (self.player(aid) for aid in "123")
        for one in (b, c):
            one.offline = True
            self.go(one, HAVEN)
        self.look()
        self.assertEqual([self.seen(one) for one in (a, b, c)], [set(), set(), set()])
        self.assertEqual(([one.copy for one in (a, b, c)], copies.players(a, HAVEN), copies.players(b, HAVEN)), ([1, 1, 1], {}, {}))
        self.assertFalse(copies.join(a, b) or copies.join(b, a))
        everybody = {"1": a, "2": b, "3": c}
        with patch.dict(social.sessions, everybody, clear=True), patch.dict(social.connections, dict.fromkeys(everybody, 1), clear=True):
            self.assertEqual([social.user(aid)["is_online"] for aid in "123"], [True, False, False])
            chats = [chat.Chat(social, aid) for aid in "123"]
            for one in chats:
                one.hall(chat.EVERYWHERE)["messages"].append({"poster": one.aid, "ts": 1})
            for one in chats:
                hall = one.hall(chat.EVERYWHERE)
                self.assertEqual((set(hall["members"]), [said["poster"] for said in hall["messages"]]), ({one.aid}, [one.aid]))
                self.assertEqual(set(one.hall(chat.place(everybody[one.aid]))["members"]), {one.aid})
            for aid, one in everybody.items():
                for channel in chat.OFFICIAL.values():
                    with patch.object(one, "entity_call") as told:
                        one.cs_Chat__ReqOfficialChannelMemberUIds(one.avatar_id, channel)
                    self.assertEqual(told.call_args.args, ("Chat.RespOfficialChannelMemberUIds", channel, [int(aid)]))

    def test_the_list_of_servers(self):
        """The two choices, with the address by which a session knows that it is offline."""
        lines = [line.split(" ") for line in drserver.SERVER_LIST.decode().split("\n")]
        self.assertEqual([(len(line), line[3], line[4]) for line in lines], [(9, "Online", "6005"), (9, "Offline", "6006")])
        found = []
        for line in lines:
            ip, port = line[6].split(":")[:2]
            found.append(gate.GateSession(self.proto, None, bytes(map(int, ip.split("."))) + int(port).to_bytes(2, "big")).offline)
        self.assertEqual(found, [False, True])


if __name__ == "__main__":
    unittest.main()
