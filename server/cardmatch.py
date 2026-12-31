"""Local Shadowshaper matches by private invitation or matchmaking. See docs/duels.md."""
import math
import random
import time

import bots
import cards
import combat
import duels
import fireteams
import friends
import gate
import strikes

EXPIRES = 60.0  # seconds to reply
PVP = 1  # TargetListenData 120157


def available(session):
    busy = session.strikes.plan and session.strikes.until != math.inf
    if (not session.arrived or session.dungeon or busy or session.strikes.gameplay
            or session.duels.game or fireteams.gone(session)):
        return False
    rule = strikes.rules(duels.GAMEPLAY)
    return (rule.get("teamNum") == 2 and session.conditions.unlocked(rule["conditionID"])
            and not session.conditions.locks.why(duels.GAMEPLAY))


def invite(social, sender, target):
    """Both must send /duel to each other within a minute. Only the most recent invitation counts."""
    one, two = social.sessions.get(sender), social.sessions.get(target)
    if (not one or not two or one is two or not social.online(sender) or not social.online(target)
            or friends.has_blocked(sender, target) or friends.has_blocked(target, sender)
            or not available(one) or not available(two)):
        return
    a, b = one.duels, two.duels
    now = time.monotonic()
    if b.invited != a.me or now >= b.expires:
        a.invited, a.expires = b.me, now + EXPIRES
        return
    a.invited = b.invited = None
    begin(a, b)


def confirm(party):
    """End the search for both players together. Nobody changes maps."""
    party.off = True
    sessions = [one.session for one in party.members]
    for one in party.members:
        one.plan = one.party = None
        one.state(0, strikes.IDLE, **strikes.SEARCH)
    if (party.gone or len(sessions) not in (1, 2) or not all(one.ready for one in party.members)
            or not all(available(s) for s in sessions)):
        return
    if len(sessions) == 2:
        a, b = (str(s.avatar["roleid"]) for s in sessions)
        if friends.has_blocked(a, b) or friends.has_blocked(b, a):
            return
    begin(*(s.duels for s in sessions))


def deck(side):
    group = side.cards_of(side.saved["decks"].get(str(side.saved["using"]), {}))
    if len(group) == cards.DECK and len(side.valid(group)) == cards.DECK:
        return list(group)


def begin(a, b=None):
    """A confirmed pair or a single player with the queue's AI opponent."""
    decks = {}
    for side in ((a, b) if b else (a,)):
        decks[side.me] = deck(side)
        if not decks[side.me]:
            return False
    if not b:
        if not strikes.rules(duels.GAMEPLAY).get("enableAI") or len(duels.starting()) != cards.DECK:
            return False
        decks[gate.base64.b64encode(gate.object_id()).decode()] = list(duels.starting())
    Match(a, b, decks)
    return True


class Match:
    """One shared table and one turn clock. Both clients acknowledge the same effects."""
    def __init__(self, a, b, decks):
        self.sides = (a, b) if b else (a,)
        self.bot = None
        if not b:
            name, role, _ = bots.names(1)[0]
            self.bot = {"name": name, "icon": duels.EMBLEM + "_s", "cardImg": duels.EMBLEM + "_l", "level": 1,
                        "portrait": combat.table("RoleData").get(role, {}).get("roleCardPortrait", ""), "npcMapID": "",
                        "prefabID": "", "roleID": role, "deckInfo": {"deckCover": 0, "deckBack": 0, "deckFace": {}}}
        players = random.sample(list(decks), 2)
        self.game = cards.Table(duels.table("Data"), players, decks)
        uid = gate.base64.b64encode(gate.object_id()).decode()
        for side in self.sides:
            side.invited = None
            side.match, side.game, side.id, side.first = self, self.game, uid, players[0]
            side.foe = self.game.other(side.me)
            side.index = side.shown = 0
            side.lesson, side.guide = False, 0
            side.session.strikes.state(duels.GAMEPLAY, strikes.STARTING)
        self.stage("table", duels.SETTING)

    def stage(self, what, delay=0, patience=None):
        for side in self.sides:
            side.go_to(what, delay, patience)

    def tick(self, side, now):
        for other in self.sides:
            if fireteams.gone(other.session):
                self.close()
                return
        if side is not self.sides[0] or now < side.when or side.what == "over":
            return
        if side.what != "wait" and now < side.latest and any(s.shown < s.index for s in self.sides):
            return
        game = self.game
        if side.what == "table":
            for player in self.sides:
                player.session.strikes.state(duels.GAMEPLAY, strikes.PLAYING)
                player.sit_down()
            side.show()
            self.stage("start", patience=duels.PATIENCE["opening"])
        elif side.what == "start":
            game.start(side.first if game.turn is None else game.other(game.turn))
            side.show()
            self.stage("fight", patience=duels.PATIENCE["start"])
        elif side.what == "fight":
            game.fight(game.turn)
            side.show()
            if self.bot and game.turn == side.foe:
                self.stage("play", patience=duels.PATIENCE["fight"])
            else:
                self.stage("wait", duels.TURN)
        elif side.what == "play":
            move = game.think(game.turn, 2)
            if move:
                game.play(game.turn, *move)
                side.show()
                self.stage("play", duels.PAUSE, duels.PATIENCE["fight"])
            else:
                self.end()
        elif side.what == "wait":
            self.end()

    def end(self):
        for side in self.sides:
            if side.me == self.game.turn:
                side.call("OnRoundFightingChanged")
        self.game.end(self.game.turn)
        self.sides[0].show()
        if self.game.over:
            self.result()
        else:
            self.stage("start", patience=duels.PATIENCE["end"])

    def result(self, surrender=""):
        if self.sides[0].what == "over":
            return
        self.stage("over")
        data = {}
        for side in self.sides:
            mine, his = self.game.score(side.me), self.game.score(side.foe)
            won = duels.WIN if mine > his else duels.LOSE if mine < his else duels.DRAW
            if surrender:
                won = duels.LOSE if surrender == side.me else duels.WIN
            look = side.player()
            data[side.me] = {key: look[key] for key in ("name", "level", "icon", "portrait", "cardImg")}
            data[side.me].update(result=won, score=mine, opponentID=side.foe, uid=int(side.session.avatar["roleid"]))
        if self.bot:
            side = self.sides[0]
            result = {duels.WIN: duels.LOSE, duels.LOSE: duels.WIN}.get(data[side.me]["result"], duels.DRAW)
            data[side.foe] = dict(self.bot, uid=0, score=self.game.score(side.foe), result=result, opponentID=side.me)
        for side in self.sides:
            side.call("OnResult", dict(gameID=side.id, gameType=PVP, firstPlayerID=side.first,
                                       surrenderPlayerID=surrender, playerData=data))
            side.session.strikes.state(duels.GAMEPLAY, duels.ENDED)
            if not surrender:
                side.saved["pvp"] = side.saved.get("pvp", 0) + 1
                side.finished(PVP, data[side.me]["result"])
        gate.DB.save()

    def close(self):
        for side in self.sides:
            side.match = None
            side.stand_up()
