"""Private Shadowshaper games with two simulated players. python -I tools/test_cardmatch.py"""
import os
import sys
import time
import types
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import cardmatch
import chat
import duels
import friends
import gate
import social


def player(number):
    s = simfight.session()
    s.avatar_id = str(number).encode()
    s.avatar["roleid"] = str(number)
    s.arrived = True
    s.proto.sessions = {number: s}
    s.last_seen = time.monotonic()
    s.conditions.unlocked = lambda *args: True
    s.conditions.locks.why = lambda *args: None
    s.season = Mock()
    s.handbook.check = Mock()
    s.entity_call = Mock()
    s.triumphs = Mock()
    return s


class Pair(unittest.TestCase):
    def setUp(self):
        if not duels.table("Data") or not duels.starting():
            self.skipTest("needs local Shadowshaper tables")
        self.sessions = {"1": player(1), "2": player(2)}
        self.a, self.b = [s.duels for s in self.sessions.values()]
        self.social = types.SimpleNamespace(sessions=self.sessions, online=lambda aid: True)
        self.channel = dict(members=dict.fromkeys(self.sessions), type=chat.WHISPER, messages=[])
        self.blocked = self.enterContext(patch.object(friends, "has_blocked", return_value=False))
        self.enterContext(patch.object(friends, "STORE", MagicMock()))
        self.enterContext(patch.object(gate, "DB", MagicMock()))

    def say(self, sender):
        talk = chat.Chat(self.social, sender)
        talk.push = Mock()
        talk.say("private", self.channel, {"message": "/duel", "messageType": 1})

    def start(self):
        self.say("1")
        self.assertIsNone(self.a.game)
        self.say("2")
        self.assertIsNotNone(self.a.game)
        self.assertIs(self.a.game, self.b.game)

    def queue(self, both):
        self.enterContext(patch.object(social, "sessions", self.sessions))
        self.enterContext(patch.object(social, "online", lambda aid: True))
        players = list(self.sessions.values())[:2 if both else 1]
        for s in players:
            s.set_map = Mock()
            s.strikes.match(duels.GAMEPLAY)
            self.assertIsNotNone(s.strikes.plan)
            next(s.strikes.plan)
        party = self.a.session.strikes.party
        self.assertEqual(len(party.members), len(players))
        party.since -= 30
        for _ in range(15):
            for s in players:
                if s.strikes.plan:
                    next(s.strikes.plan, None)
                s.strikes.ready = True
        for s in players:
            self.assertIsNone(s.strikes.party)
            self.assertIsNone(s.strikes.plan)

    def test_queue(self):
        self.queue(True)
        self.assertIsNotNone(self.a.game)
        self.assertIs(self.a.game, self.b.game)
        self.assertIsNone(self.a.match.bot)

    def test_block_before_confirmation(self):
        self.blocked.return_value = True
        self.queue(True)
        self.assertIsNone(self.a.game)
        self.assertIsNone(self.b.game)

    def test_queue_bot(self):
        self.queue(False)
        self.assertTrue(self.a.match.bot)
        self.assertIsNone(self.b.game)
        self.assertEqual(self.a.what, "table")

    def test_bot_route(self):
        s = self.a.session
        s.strikes.requested, s.strikes.selection = duels.GAMEPLAY, 1
        s.strikes.launch()
        d = self.a
        self.assertTrue(d.match.bot)
        for _ in range(160):
            if d.what == "over":
                break
            d.tick(d.latest + 0.1)
        self.assertEqual(d.what, "over")
        self.assertTrue(any(cards for player, cards in d.game.history if player == d.foe))
        self.assertEqual(d.saved.get("pvp"), 1)
        self.assertEqual(d.saved["won"], [])
        d.stand_up()
        self.assertIsNone(d.game)

    def test_invitation(self):
        self.say("1")
        self.a.expires = 0
        self.say("2")
        self.assertIsNone(self.b.game)
        self.blocked.return_value = True
        self.say("1")
        self.assertIsNone(self.a.game)
        self.blocked.return_value = False
        self.b.session.dungeon = 42
        self.say("1")
        self.assertIsNone(self.a.game)
        self.b.session.dungeon = None
        self.b.saved["decks"]["1"]["cardGroup"] = []
        self.say("1")
        self.assertIsNone(self.a.game)

    def test_full_game(self):
        decks = [d.saved["decks"]["1"]["cardGroup"][:] for d in (self.a, self.b)]
        self.start()
        game, played = self.a.game, set()
        for _ in range(80):
            if self.a.what == "over":
                break
            for d in (self.a, self.b):
                d.seen(d.index)
                d.tick(d.when + 0.1)
            self.assertEqual(self.a.index, self.b.index)
            if self.a.what == "wait":
                turn, other = sorted((self.a, self.b), key=lambda d: d.me != game.turn)
                other.enough()
                self.assertEqual(turn.what, "wait")
                move = game.think(turn.me, 1)
                if move:
                    before = turn.index
                    other.use(*move)
                    self.assertEqual(turn.index, before)
                    turn.use(*move)
                    self.assertGreater(turn.index, before)
                    played.add(turn.me)
                turn.enough()
        self.assertEqual(played, {"1", "2"})
        for d, deck in zip((self.a, self.b), decks):
            self.assertEqual(d.what, "over")
            self.assertEqual(d.saved["decks"]["1"]["cardGroup"], deck)
            self.assertEqual(d.saved["pvp"], 1)
            self.assertEqual(d.session.handbook.count(120157), 1)
            self.assertEqual(d.saved["won"], [])
            self.assertEqual(d.session.season.happened.call_count, 1)
        self.a.stand_up()
        self.assertIsNone(self.b.game)

    def test_timeout_surrender_and_departure(self):
        self.start()
        for _ in range(4):
            self.b.tick(self.b.latest + 1)
        self.assertEqual(self.a.what, "start")
        self.b.result(True)
        self.assertEqual(self.a.what, "over")
        self.a.again()
        self.start()
        self.a.leave()
        self.assertIsNone(self.b.game)
        self.start()
        self.b.session.proto.sessions.clear()
        self.a.tick(time.monotonic())
        for side in (self.a, self.b):
            self.assertIsNone(side.game)
            self.assertNotIn("pvp", side.saved)


if __name__ == "__main__":
    unittest.main()
