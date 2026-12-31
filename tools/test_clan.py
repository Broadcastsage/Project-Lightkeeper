"""Clans, the Pack Hunt and the Benediction (server/clan.py, hunt.py, wish.py) with made-up players, without the game and its tables:
python -I tools/test_clan.py"""
import collections
import contextlib
import os
import sys
import time
import types
import unittest
from unittest.mock import patch

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))

import gate  # first: the others need it
import clan
import hunt
import rewards
import wish

NAMES = "Night Owls", "Welcome", "Owls", "We fly at night"
CRYSTAL = 432001


class Db:
    def __init__(self):
        self.data, self.saves = {"avatars": {}}, 0

    @contextlib.contextmanager
    def whole(self):
        yield

    def save(self):
        self.saves += 1

    def avatars(self):
        return self.data["avatars"]


class Purse:
    """What of server/rewards.py a clan needs."""
    rank = 1

    def __init__(self, avatar):
        self.avatar, self.given = avatar, collections.Counter()

    def spend(self, price):
        items = self.avatar["items"]
        if any(items.get(str(item), 0) < count for item, count in price.items()):
            return False
        for item, count in price.items():
            items[str(item)] -= count
        return True

    def pay(self, item, count):
        return self.spend({item: count})

    def give(self, *names, show=True, **more):
        self.given.update(names)
        for found in more.values():
            for (item, _), count in found.items():
                self.given[item] += count

    def add(self, cls, bag, item, count, most):
        self.avatar["items"][str(item)] = self.avatar["items"].get(str(item), 0) + count

    def tell(self):
        pass


class Clans(unittest.TestCase):
    def setUp(self):
        self.db, self.proto, self.now = Db(), types.SimpleNamespace(sessions={}), time.time()
        self.week = 3000
        for one in (patch.object(gate, "DB", self.db), patch.object(rewards, "today", lambda: 21000), patch.object(hunt, "week", lambda: self.week),
                    patch.object(wish.shops, "period", lambda kind: self.week), patch.object(wish, "crystals", lambda: {CRYSTAL: "h101"}),
                    patch.object(rewards, "roll", lambda name, rank: collections.Counter({(1, None): 10})),
                    patch.object(rewards, "items", lambda: {CRYSTAL: ("cls", "bag", 999)}), patch.object(hunt.time, "time", lambda: self.now)):
            one.start()
            self.addCleanup(one.stop)

    def player(self, roleid):
        avatar = {"roleid": roleid, "name": f"P{roleid}", "items": {"2000001": 50000, "2200001": 1000, str(CRYSTAL): 2}, "roles": {"h101": {}}}
        self.db.avatars()[str(roleid)] = avatar
        who = types.SimpleNamespace(avatar=avatar, proto=self.proto, over=False, avatar_id=f"id{roleid}".encode(), last_seen=time.monotonic(), known={},
                                    calls=[], log=lambda *a: None, relics=types.SimpleNamespace(team_level=10), rewards=Purse(avatar))
        who.entity_call = lambda name, *args, eid=None: who.calls.append((name, *args))
        who.set_props = lambda eid, props: who.known.setdefault(eid, {}).update(props)
        who.list_append = lambda eid, name, value: None

        def set_attr(eid, path, value, oper=0):
            at = who.known[eid]
            for key in path[:-1]:
                at = at[key]
            if value is None:
                at.pop(path[-1], None)
            else:
                at[path[-1]] = value
        who.set_attr = set_attr
        who.area_create = lambda cls, props, eid, player=True: who.known.__setitem__(eid, dict(props))
        who.handbook = types.SimpleNamespace(told={}, check=lambda: None)
        who.clan, who.hunt, who.wish = clan.Clan(who), hunt.Hunt(who), wish.Wish(who)
        self.proto.sessions[roleid] = who
        return who

    def two(self):
        first, second = self.player(1), self.player(2)
        self.assertTrue(first.clan.create(*NAMES, None))
        self.assertTrue(second.clan.join(first.clan.state()["id"]))
        return first, second

    def test_create(self):
        one = self.player(1)
        self.assertFalse(one.clan.create("", *NAMES[1:], None))
        self.assertFalse(one.clan.create("x" * 15, *NAMES[1:], None))
        self.assertEqual(one.avatar["items"]["2000001"], 50000)  # nothing is paid for nothing
        self.assertTrue(one.clan.create(*NAMES, {"language": [1], "else": [2]}))
        self.assertEqual(one.avatar["items"]["2000001"], 20000)
        self.assertEqual(one.clan.state()["tags"], {"language": [1]})
        self.assertFalse(one.clan.create(*NAMES, None))  # one is enough
        self.assertEqual(one.avatar["items"]["2000001"], 20000)

    def test_poor(self):
        one = self.player(1)
        one.avatar["items"]["2000001"] = 100
        self.assertFalse(one.clan.create(*NAMES, None))
        self.assertFalse(self.db.data.get("clans"))

    def test_members(self):
        first, second = self.two()
        state = first.clan.state()
        self.assertEqual(sorted(state["members"]), ["1", "2"])
        known = first.known[state["id"].encode()]
        self.assertEqual({one["name"] for one in known["members"].values()}, {"P1", "P2"})  # his client has heard of the new one
        self.assertEqual(known["avatarCnt"], 2)
        self.assertEqual(first.known[first.avatar_id]["Chat_guildChannelId"], second.clan.channel())
        first.clan.leave()  # the other one leads it now
        self.assertEqual(first.known[first.avatar_id]["Chat_guildChannelId"], "")
        self.assertTrue(second.clan.leads())
        self.assertIsNone(first.clan.state())
        second.clan.leave()
        self.assertEqual(clan.clans(), {})

    def test_full(self):
        first = self.two()[0]
        state = first.clan.state()
        for number in range(100, 100 + clan.ROOM - 2):
            state["members"][str(number)] = {"name": "x", "level": 1, "post": clan.MEMBER, "joined": self.now}
        self.assertFalse(self.player(3).clan.join(state["id"]))
        self.assertFalse(self.player(4).clan.join("nothing"))

    def test_only_the_leader_changes_it(self):
        first, second = self.two()
        second.clan.change({"motto": "Mine"})
        self.assertEqual(first.clan.state()["motto"], NAMES[3])
        first.clan.change({"motto": "Ours"})
        self.assertEqual(first.clan.state()["motto"], "Ours")

    def test_buy(self):
        """From the page of the hunt and from the shop. He never pays for nothing."""
        one = self.player(1)
        self.assertFalse(one.hunt.sold(139 + 1, 1))  # somebody else's
        self.assertTrue(one.hunt.sold(hunt.PRODUCT, 1))
        self.assertEqual(one.avatar["items"]["2200001"], 1000)  # without a clan
        one.clan.create(*NAMES, None)
        mine = one.hunt.mine()
        mine["action"] = hunt.MOST - 2
        self.assertTrue(one.hunt.sold(hunt.PRODUCT, 3))  # more than there is room for
        self.assertEqual((mine["action"], one.avatar["items"]["2200001"]), (hunt.MOST - 2, 1000))
        self.assertTrue(one.hunt.sold(hunt.PRODUCT, 2))
        self.assertEqual((mine["action"], one.avatar["items"]["2200001"]), (hunt.MOST, 800))
        self.assertEqual(one.calls[-1], ("ShopCenter.BuyResult", hunt.PRODUCT, 2, True, 0))

    def test_shop_handler(self):
        """The call of the shop reaches both: the weekly gift, and the action points."""
        got = []
        who = types.SimpleNamespace(hunt=self.player(1).hunt, shops=types.SimpleNamespace(gift=lambda *what: got.append(what)))
        gate.GateSession.cs_ShopCenter__OnBuy(who, None, hunt.PRODUCT, 1)
        self.assertEqual(got, [])
        gate.GateSession.cs_ShopCenter__OnBuy(who, None, 5, 1)
        self.assertEqual(got, [(5, 1)])

    def test_handbook(self):
        one, other = self.two()
        checked = []
        one.handbook.told = {120135: 0, 120136: 0}
        one.handbook.check = lambda: checked.append(True)
        one.clan.sync()
        self.assertEqual(len(checked), 1)
        self.assertTrue(one.avatar["joinedClan"] and other.avatar["joinedClan"])
        del one.handbook.told[120135]
        one.hunt.explore("1&0")
        one.clan.sync()
        self.assertEqual(len(checked), 1)
        self.now += 60
        hunt.advance(other.clan.state())
        one.clan.sync()
        self.assertEqual(len(checked), 2)
        self.assertFalse(other.hunt.mine()["finished"])
        self.week += 1
        self.assertTrue(one.hunt.mine()["finished"])

    def test_explore(self):
        one = self.player(1)
        one.clan.create(*NAMES, None)
        state, mine = one.clan.state(), one.hunt.mine()
        points = mine["action"]
        one.hunt.explore("5&0")  # nothing is open next to it
        self.assertIsNone(mine["way"])
        one.hunt.explore("1&0")
        self.assertEqual((mine["way"]["cell"], mine["action"]), ("1&0", points - 1))
        one.hunt.explore("0&1")  # one way at a time
        self.assertEqual(mine["way"]["cell"], "1&0")
        self.now += 60
        self.assertTrue(hunt.advance(state))
        self.assertIn("1&0", state["hunt"]["explored"])
        self.assertIsNone(mine["way"])
        self.assertTrue(one.hunt.take())
        self.assertEqual(one.rewards.given[1], 10)
        self.assertFalse(one.hunt.take())  # once
        self.assertEqual(one.rewards.given[1], 10)

    def test_new_week(self):
        one = self.player(1)
        one.clan.create(*NAMES, None)
        one.hunt.mine()["action"] = 0
        self.week += 1
        one.hunt.look()
        self.assertEqual(one.hunt.mine()["action"], hunt.A_WEEK)
        self.assertEqual(list(one.clan.state()["hunt"]["explored"]), [hunt.START])
        one.hunt.mine()["action"] = 0
        one.hunt.look()
        self.assertEqual(one.hunt.mine()["action"], 0)  # once a week

    def test_map(self):
        cells = hunt.areas()
        self.assertEqual(len(cells), 721)
        found = hunt.new_map(7)
        self.assertEqual(found, hunt.new_map(7))  # the same for every clan
        self.assertNotIn(hunt.START, found)
        for ring, gates in ((6, 6), (11, 12)):
            kinds = collections.Counter(hunt.POINTS[found[cell]].kind for cell in cells if hunt.ring(*hunt.place(cell)) == ring)
            self.assertEqual(kinds, {hunt.MOUNTAIN: ring * 6 - gates, hunt.GATE: gates})

    def test_reachable(self):
        for week in range(20):
            board = {"points": hunt.new_map(week), "explored": {hunt.START: None}, "used": {}}
            visit = [hunt.START]
            while visit:
                for cell in hunt.around(visit.pop()):
                    if hunt.state_of(board, cell) == hunt.OPEN:
                        board["explored"][cell] = {}
                        if not hunt.passed(board, cell):
                            board["used"][cell] = {}
                        visit.append(cell)
            self.assertEqual(len(board["explored"]), 721)
            self.assertEqual(len(board["used"]), 23)

    def test_gate(self):
        one, two = self.two()
        clan = one.clan.state()
        board = hunt.look(clan)
        self.assertIsNone(one.hunt.target(6020101))
        cell = next(c for c, n in board["points"].items() if n == 601 and hunt.ring(*hunt.place(c)) == 6)
        beyond = next(c for c in hunt.around(cell) if hunt.ring(*hunt.place(c)) == 7)
        board["explored"][cell] = {"who": 1, "time": self.now}
        self.assertIsNone(one.hunt.target(6020102))
        target = one.hunt.target(6020101)
        self.assertEqual(target, two.hunt.target(6020101))
        self.assertEqual(hunt.state_of(board, beyond), hunt.CLOSED)
        self.assertFalse(hunt.entity(clan)["GuildTreasure_points"][hunt.areas()[cell]]["passed"])
        one.hunt.victory(target)
        two.hunt.victory(target)
        self.assertIsNone(two.hunt.target(6020101))
        self.assertEqual(hunt.state_of(board, beyond), hunt.OPEN)
        self.assertEqual(hunt.done(board)[hunt.FIGHTING], 1)
        self.assertEqual(clan["bag"][str(hunt.ORE)], 100)
        self.assertEqual(one.rewards.given["Guild_Treasure_Reward_07"], 1)
        self.assertFalse(two.rewards.given)
        self.assertEqual(one.hunt.mine()["action"], hunt.A_WEEK)

    def test_boss(self):
        one, two = self.two()
        clan = one.clan.state()
        board = hunt.look(clan)
        for gameplay, point in hunt.FIGHTS.items():
            if point < 700:
                continue
            cell = next(c for c, n in board["points"].items() if n == point)
            board["explored"][cell] = {"who": 1, "time": self.now}
            one.hunt.victory(one.hunt.target(gameplay))
        self.assertEqual(hunt.done(board)[hunt.SLAYING], 5)
        self.assertEqual(clan["bag"][str(hunt.POLYMER)], 500)
        two.hunt.goal(hunt.SLAYING)
        two.hunt.goal(hunt.SLAYING)
        self.assertEqual(two.rewards.given["Guild_Treasure_Target_08"], 1)

    def test_old_wall(self):
        one, two = self.two()
        clan = one.clan.state()
        board = hunt.look(clan)
        board["points"] = {"1&0": 501, **{c: 101 for c in hunt.areas() if hunt.ring(*hunt.place(c)) == 6}}
        board["explored"]["1&0"] = {"who": 1, "time": self.now}
        board["used"]["1&0"] = {"times": {"1": 2}, "time": {"1": self.now}}
        hunt.look(clan)
        self.assertEqual(hunt.left(clan, "1&0"), 3)
        self.assertEqual(hunt.state_of(board, "1&0"), hunt.EXPLORED)
        gate_cell = next(c for c, n in board["points"].items() if n == 601)
        board["explored"][gate_cell] = {"who": 1, "time": self.now}
        target = one.hunt.target(6020101)
        self.week += 1
        one.hunt.victory(target)
        self.assertFalse(one.rewards.given)

    def test_benediction(self):
        first, second = self.two()
        self.assertEqual(first.wish.ask(5), wish.NOT_HIS)
        self.assertEqual(first.wish.ask(CRYSTAL), wish.OK)
        self.assertEqual(first.wish.ask(CRYSTAL), wish.ALREADY_ASKED)
        self.assertEqual(first.wish.give(1, CRYSTAL), wish.HIMSELF)
        self.assertEqual(second.wish.give(1, CRYSTAL), wish.OK)
        self.assertEqual((first.avatar["items"][str(CRYSTAL)], second.avatar["items"][str(CRYSTAL)]), (3, 1))
        self.assertEqual(second.wish.give(1, CRYSTAL), wish.NO_WISH)  # once
        self.assertEqual(second.rewards.given[2500011], 360)


class Saves(unittest.TestCase):
    def test_soon(self):
        """What may wait is saved together, and is not lost when something else is saved before."""
        db = gate.GateDb(os.devnull + "/none")
        with patch.object(os, "replace"), patch("builtins.open"):
            db.soon()
            due = db.due
            db.soon()
            self.assertEqual(db.due, due)
            db.save()
        self.assertIsNone(db.due)

    def test_long_message(self):
        """A message that the client's window cannot hold goes in pieces, and nothing of it is lost."""
        pieces = []
        who = types.SimpleNamespace(send_piece=pieces.append)
        for size in (0, 1, gate.MSS * gate.PIECES, gate.MSS * gate.PIECES + 1, 300_000):
            pieces.clear()
            text = os.urandom(size)
            gate.GateSession.send_message(who, text)
            self.assertEqual(b"".join(pieces), text)
            self.assertTrue(pieces and all(len(one) <= gate.MSS * gate.PIECES for one in pieces))


if __name__ == "__main__":
    unittest.main()
