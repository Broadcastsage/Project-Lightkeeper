"""Local Shadowshaper matches by mutual invitation in a private conversation. See docs/duels.md."""
import math
import random
import time

import cards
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
    decks = {}
    for side in (a, b):
        group = side.cards_of(side.saved["decks"].get(str(side.saved["using"]), {}))
        if len(group) != cards.DECK or len(side.valid(group)) != cards.DECK:
            return
        decks[side.me] = list(group)
    Match(a, b, decks)


class Match:
    """One shared table and one turn clock. Both clients acknowledge the same effects."""
    def __init__(self, a, b, decks):
        self.sides = a, b
        players = random.sample(list(decks), 2)
        self.game = cards.Table(duels.table("Data"), players, decks)
        uid = gate.base64.b64encode(gate.object_id()).decode()
        for side in self.sides:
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
            self.stage("wait", duels.TURN)
        elif side.what == "wait":
            self.end()

    def end(self):
        active = next(s for s in self.sides if s.me == self.game.turn)
        active.call("OnRoundFightingChanged")
        self.game.end(active.me)
        active.show()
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
