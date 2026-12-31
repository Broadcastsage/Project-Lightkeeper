"""Bots for the empty places of a team (docs/bots.md).

A bot is no session: he has no client, and can never be the host. He belongs to the mission (Crew.bots of the host) and stays when only the player of the
host goes. For the clients he is an entity of the class Avatar, as another player is (others.py); as a Robot he has no body.

He walks where the player he follows has walked, so he needs no knowledge of the place. How he follows, looks and is called is ours: what the live bots
did was in their server.

The search fills a team up with them (matches.Party.fill). DRGATE_BOTS=2: so many come into any strike, to look at them."""
import base64
import collections
import itertools
import math
import os
import random
import time
import types

import combat
import enemies
import gate
import races

SIZE = 3  # of a team, if nobody says anything else
GAP, APART = 2.5, 1.5  # metres between the player and the first bot, and from one bot to the next
STEP = 0.5  # metres that the player goes until his place is worth remembering
JUMP = 8.0  # metres between two of his places: that was no walking, he has been taken somewhere
LOST = 40.0  # metres of way that a bot may be behind. After that he is put next to the player
HURRY, SLOWEST, EAGER = 9.0, 1.5, 4.0  # metres per second: faster than a player, to catch up, and the last steps. How much faster he is for each metre
RUNS, STANDS, AIMS = "runs", "stands", "aims"
RAISED, AIMING, DOWN = 0.13, 0.25, 1.0  # seconds after his first shot when a player has his weapon up; after the last one until he lowers it, and until it is down (recorded)
LOWERS = 2.0  # seconds after which a bot takes his weapon down
PACE = 0.3  # seconds without a step after which he stands
SLOW, STILL = 4.0, 0.2  # metres per second: slower than the first is no run, and faster than the second no standing
STRETCH, SETTLED = 2.1, 0.5  # seconds of running that are kept: in a recording the steps begin anew after so many. How long he has to have done it before that
PAUSE = 0.5  # seconds without news from his client, after which a stretch begins anew
HEALTH = {"hp": 250.0, "shield": 500.0}  # as the bots of the races
CAMP = 2  # that of the players
RANGE = 45.0  # metres: whom he shoots at is not farther away
HITS, MISS = 0.4, 1.5  # the share of his shots that hit, and how many metres the others go past
SHOTS, REST = (5, 9), (0.8, 1.8)  # how many shots he fires one after the other, and the seconds until he fires again
WEAPONS = {"emptyhand": "aw00000", "kinetic": "aw01c02", "energy": "aw15c01"}
TRIGGER = 100001  # the skill of every weapon (WeaponData.weaponSkillLiteID): without it the client shows no shot of his
FIRE, FIRED = 316, 317  # states of who shoots
FACE = {"dataVersion": [1], "face": ["fh01"], "hairColor": [105], "faceColor": [10201], "hair": ["hch00"]}


def names(count, taken=()):
    """Bots who are free: [(name, character, body)]."""
    return [one[:3] for one in races.BOTS if one[0] not in taken][:count]


def ready(name):
    """What the window with READY shows of one. He is ready at once."""
    return {"uid": 0, "name": name, "teamLevel": 1, "camp": CAMP, "confirmState": 1, "chapterLevel": 1, "season_level": 1, "plaqueID": 0, "curTitle": 0,
            "curRankTitle": {}, "guildBrief": "", "psRank": 0, "troveRank": 0}


class Moves:
    """How the body of a bot moves: he has no client to say it (PositionInfo.sextra, docs/others.md), so he does what a player of the team has done. While
    somebody runs, his client says ten times a second how far he is in his steps: a single moment would freeze the bot, so a whole stretch is kept, and
    he does it again and again at its pace. Who stands still says it a few times and then nothing more: of that the last one is enough."""
    def __init__(self):
        self.known = {}  # {RUNS or STANDS: [(seconds from its beginning, body)]}
        self.spot, self.last = None, 0.0  # where that player was, and when
        self.doing, self.since, self.now = None, 0.0, []
        self.shot, self.first = -9.0, -9.0  # when he fired last, and the first of these shots

    def learn(self, spot, body, now, fired=-9.0):
        """The client of a player has said how his body moves. spot: where he is, or None if it is nothing for a bot, a jump for instance. The client
        does not say how fast he is. fired: when he shot last. The body says how far the weapon is up, so not every moment will do."""
        if fired != self.shot:
            self.first = fired if fired - self.shot > AIMING else self.first
            self.shot = fired
        fires = now - fired < DOWN
        known, seconds = self.spot, now - self.last
        self.spot, self.last = spot and tuple(spot), now
        if spot is None or known is None or seconds <= 0:
            self.doing = None
            return
        speed = math.dist(known, spot) / seconds
        doing = RUNS if speed >= SLOW else STANDS if speed <= STILL else None
        if doing != self.doing or doing == RUNS and seconds > PAUSE:
            self.doing, self.since, self.now = doing, now, []
        if doing == STANDS and fires:
            if now - self.first >= RAISED and now - fired < AIMING:
                self.known[AIMS] = [(0.0, body)]
            return
        begins = self.since + SETTLED
        if doing is None or now < begins:
            return
        if doing == STANDS:
            self.known[doing] = [(0.0, body)]
        elif doing not in self.known:
            if fires:  # that is a run with the weapon up
                self.doing = None
                return
            self.now.append((now - begins, body))
            if now >= begins + STRETCH:
                first = self.now[0][0]
                self.known[doing] = [(at - first, one) for at, one in self.now]

    def body(self, doing, seconds):
        """What it is after so many seconds, or nothing as long as nobody has shown it."""
        those = self.known.get(doing) or doing == AIMS and self.known.get(STANDS)
        if not those:
            return b""
        at = seconds % (those[-1][0] or 1.0)
        return next(one for when, one in reversed(those) if when <= at)


class Bot:
    """Has what the server asks of a player who is seen by others, and what a match needs of him."""
    over, arrived, settled, landed = False, True, True, True

    def __init__(self, name, role, body, position, yaw):
        self.avatar_id = base64.b64encode(gate.object_id())
        self.avatar = {"name": name, "roleid": self.avatar_id.decode()}
        self.position, self.yaw = tuple(position), yaw
        self.combat = types.SimpleNamespace(dead=False, life=dict(HEALTH), full=dict(HEALTH), ghost=None)
        self.sparrow = types.SimpleNamespace(eid=None, ridden=None, seen=None, spot=None)
        self.strikes = types.SimpleNamespace(deaths=0)  # which death of his it is (revive.py)
        self.way, self.speed = collections.deque(), 0.0
        self.waits = True  # he has not walked since he was put somewhere
        self.whom, self.shots, self.again = None, 0, 0.0  # the enemy he shoots at, how many shots are left of these, and when he can fire again
        self.stepped, self.fired, self.bullet, self.flies = -9.0, -9.0, 1, False  # when he took his last step and fired; the number of his last shot, and whether it is still to end
        self.others = types.SimpleNamespace(body=b"", public={
            **HEALTH, "maxhp": HEALTH["hp"], "maxshield": HEALTH["shield"], "name": name, "uid": 0, "charid": body, "camp": CAMP, "level": 1,
            "Role_roleID": role, "Reliquary_nowReliquaryID": int(role[1:]), "Weapon_usingSlot": "kinetic",
            "Equip_showWeaponItems": {slot: {"weaponID": weapon, "dyeColor": 0} for slot, weapon in WEAPONS.items()},
            "Equip_weaponUid": {slot: f"{weapon}_{slot}" for slot, weapon in WEAPONS.items()},
            "Dress_dressData": {"vehicle": 0, "teleportEffect": 0, "ghost": 6110002, "helmet": 0, "roleDress": 0, "reliquary": 0},
            "Head_faceID": "fh01", "Head_faceCreateData": FACE,
            "SkillLite_skillData": {TRIGGER: {"skillID": TRIGGER, "enable": True, "button": 0, "servercid": 0, "cid": 0, "args": {}}}})

    def behind(self):
        """How much of the way he still has to go, in metres."""
        return sum(math.dist(a, b) for a, b in itertools.pairwise((self.position, *self.way)))

    def walk(self, gap, seconds):
        """On along the way of the player, until only the gap is left."""
        left = self.behind() - gap
        room = max(0.0, min(left, min(HURRY, max(SLOWEST, left * EAGER)) * seconds))
        self.speed = room / seconds if seconds > 0 else 0.0
        while room > 0 and self.way:
            self.waits = False
            to = self.way[0]
            away = math.dist(self.position, to)
            if math.dist(self.position[::2], to[::2]) > 0.01:
                self.yaw = math.atan2(to[0] - self.position[0], to[2] - self.position[2])
            if away <= room:
                self.position = self.way.popleft()
                room -= away
            else:
                self.position, room = tuple(a + (b - a) * room / away for a, b in zip(self.position, to)), 0.0

    def put(self, position, yaw):
        self.position, self.yaw, self.speed = tuple(position), yaw, 0.0
        self.way.clear()
        self.waits = True


class Bots:
    """Those of one mission. In the crew of its host."""
    def __init__(self, session):
        self.session, self.here, self.size = session, [], SIZE
        self.leader, self.last, self.then = None, None, None  # whom they follow, his last place, and when that was
        self.asked, self.wanted = False, 0  # whether those who were to come have come, and how many the search has found
        self.moves = Moves()  # kept from one mission to the next

    def fill(self, count, size=SIZE):
        """So many bots come, but not more than there are empty places."""
        self.size = size
        for name, role, body in names(max(0, min(count, self.empty())), {bot.avatar["name"] for bot in self.here}):
            self.here.append(Bot(name, role, body, *self.beside(len(self.here) + 1)))
            self.session.log(f"bots: {name} comes along")

    def empty(self):
        return self.size - len(self.session.crew.members()) - len(self.here)

    def leave(self):
        """The mission is over, or the host is on his way to another one."""
        self.here, self.leader, self.last, self.then, self.asked, self.wanted = [], None, None, None, False, 0

    def beside(self, number):
        import crew  # it needs this module
        one = self.leader or self.session
        return crew.beside(one.position, one.yaw, len(self.session.crew.members()) + number - 1), one.yaw

    def tick(self, now):
        import matches  # it has this module
        me = self.session
        if me.crew.host or not getattr(me, "dungeon", None):  # it has none at all until he is in his first place
            return
        if not self.asked and me.arrived and me.settled and me.strikes.gameplay:
            self.asked = True
            self.fill(int(os.environ.get("DRGATE_BOTS") or self.wanted), matches.size(me.strikes.gameplay))
        while self.here and self.empty() < 0:  # a player has come: a bot makes room for him
            self.session.log(f"bots: {self.here.pop().avatar['name']} makes room")
        if self.here:
            self.follow(now)
            self.fight(now)

    def follow(self, now):
        """They go after the first one of the team who is on his feet."""
        there = [one for one in self.session.crew.members() if one.arrived and one.settled and one.position]
        leader = next((one for one in there if not one.combat.dead), None)
        seconds, self.then = min(1.0, now - self.then) if self.then is not None else 0.0, now
        if not leader:
            for bot in self.here:
                bot.speed = 0.0
        else:
            spot = tuple(leader.position)
            if leader is not self.leader or self.last is None or math.dist(self.last, spot) > JUMP:
                self.leader, self.last = leader, spot
                self.gather()
            elif leader.landed and math.dist(self.last, spot) >= STEP:
                falls = self.last[1] - spot[1] > math.dist(self.last[::2], spot[::2])  # steeper than one walks, and there is no ground yet
                self.last = spot
                for bot in self.here:
                    if not falls:
                        bot.way.append(spot)
                    elif bot.way:
                        bot.way[-1] = spot
            for number, bot in enumerate(self.here):
                if bot.behind() > LOST:
                    bot.put(*self.beside(number + 1))
                bot.walk(GAP + APART * number, seconds)
                if bot.waits and leader.landed:  # the player was still in the air when the bot was put beside him, and the client leaves a bot there
                    bot.position = bot.position[0], leader.position[1], bot.position[2]
        for number, bot in enumerate(self.here):  # not in step with each other
            if bot.speed > STILL:
                bot.stepped = now
            doing = RUNS if now - bot.stepped < PACE else AIMS if bot.shots or now - bot.fired < LOWERS else STANDS
            bot.others.body = self.moves.body(doing, now + number * STRETCH / 3)
        for one in there:
            for bot in self.here:
                if one.others.shown.get(bot.avatar_id) is bot:
                    one.others.place(bot, bot.speed)

    # ---- shooting ----
    def target(self, bot):
        """The nearest enemy who fights and sees somebody of the team. Who is seen by a player next to the bot can most likely be seen by the bot, too:
        whether there is a wall in between the server does not know."""
        me = self.session
        those = [one for group in me.enemies.near() if group.alert for one in group.members if self.open(one)]
        return min((one for one in those if math.dist(one.pos, bot.position) < RANGE), key=lambda one: math.dist(one.pos, bot.position), default=None)

    def open(self, enemy):
        """Whether somebody else than a player can hurt it now."""
        me, shinka = self.session, self.session.shields.shinkas.get(enemy.eid)
        return (me.monsters.get(enemy.eid, 0) > 0 and any(flags & enemies.IN_SIGHT for flags in enemy.eyes.values()) and not enemy.immune and not enemy.arrival
                and not (shinka and shinka.now > 0) and not me.guarded(enemy.eid) and not me.mutated.holds(enemy.eid))

    def fight(self, now):
        for bot in self.here:
            if bot.flies:
                self.lands(bot)
            if bot.combat.dead or now < bot.again:
                continue
            enemy = bot.whom = self.target(bot)
            if not enemy:
                bot.shots = 0
                continue
            if not bot.shots:
                bot.shots = random.randint(*SHOTS)
            if bot.speed < STILL:
                bot.yaw = math.atan2(enemy.pos[0] - bot.position[0], enemy.pos[2] - bot.position[2])
            bot.shots -= 1
            bot.fired = now
            bot.again = now + (combat.weapon(WEAPONS["kinetic"])[0]["intervalTime"] - 0.05 if bot.shots else random.uniform(*REST))
            hits = random.random() < HITS
            self.shows(bot, enemy.pos if hits else [at + random.uniform(-MISS, MISS) for at in enemy.pos])
            if hits:
                self.hit(bot, enemy, self.strength(bot, enemy))

    def tells(self, bot, name, *args):
        for one in self.session.crew.members():
            if one.others.shown.get(bot.avatar_id) is bot and one.arrived and one.settled:
                one.entity_call(name, *args, eid=bot.avatar_id)

    def shows(self, bot, spot):
        """What the client of a player says of a shot, recorded on 2026-12-30: the flash, the sound and the bullet. The numbers are those of
        USkillLiteContextKey: 1 the number of the shot, and the next one is that of the bullet; 33 where it goes."""
        me, bot.bullet, bot.flies = bot.avatar_id.decode(), bot.bullet + 2, True
        shot = bot.bullet
        self.tells(bot, "State.HandleFromRPC", FIRE, {"fireType": 0, "skillID": TRIGGER, "prepareTime": 0.0})
        self.tells(bot, "SkillLite.HandleTotalSkillLiteEventFromRPC", [[me, 1, {1: shot}], [5, {57: 1, 1: shot}]])
        self.tells(bot, "SkillLite.HandleTotalSkillLiteEventFromRPC", [[me, 5, {210: 2, 247: 1, 57: 3, 1: shot}], [
            2, {14: 1003, 3: shot, 1: shot + 1, 207: {33: [spot[0], spot[1] + 1.0, spot[2]]}}]])

    def lands(self, bot):
        """The end of that shot, a moment later."""
        me, shot, bot.flies = bot.avatar_id.decode(), bot.bullet, False
        for events in [[me, 5, {57: 4, 1: shot}]], [[me, 5, {57: 5, 1: shot}]]:
            self.tells(bot, "SkillLite.HandleTotalSkillLiteEventFromRPC", events)
        self.tells(bot, "State.HandleFromRPC", FIRED, {})
        self.tells(bot, "SkillLite.HandleTotalSkillLiteEventFromRPC", [[me, 15, {1: shot + 1}]])

    def strength(self, bot, enemy):
        """What one shot of his costs: as much as with a rifle of the level that the weapon of the player has whom he follows."""
        one = self.leader or self.session
        uid, *_ = one.ammo.get(one.slot) or (None,)
        gun, bullet = {**one.weapons.get(uid, {}), "weaponID": WEAPONS["kinetic"]}, combat.weapon(WEAPONS["kinetic"])[1]
        near, far, away = bullet.get("hitRange", 0.0), bullet.get("maxDecayRange", 0.0), math.dist(bot.position, enemy.pos)
        least = bullet.get("minDamageRatio", 1.0)
        fades = max(least, 1 - (away - near) * (1 - least) / (far - near)) if near < far and away > near else 1.0
        return bullet.get("maxHitDamageMonster", 25.0) * combat.better(gun) * fades

    def hit(self, bot, enemy, amount):
        """Of Prologue.damage only what is of the whole mission. What is of the one who shoots, his perks, bounties and ammunition, a bot does not have, and
        the players get no more of it than of the kill of a real teammate."""
        me, eid = self.session, enemy.eid
        hp, spot = me.monsters[eid], {combat.KEY_HIT_POS: [enemy.pos[0], enemy.pos[1] + 1.0, enemy.pos[2]]}
        if enemy.walker:
            amount = enemy.walker.hit(None, amount)
        amount = me.acts.struck(eid, enemy, spot, amount, bot)
        amount = me.shields.wear(eid, amount)
        hp = me.monsters[eid] = me.acts.hurt(eid, max(0.0, hp - me.leviathan.spare(eid, hp, amount)))
        me.set_props(eid, {"hp": hp})
        me.half_dead(eid, hp)
        if hp <= 0:
            self.session.log(f"bots: {bot.avatar['name']} has killed {enemy.prefab_id}")
            me.enemy_dies(eid, enemy, bot.avatar_id)

    def gather(self):
        """All of them next to the player: at the beginning, and when he has been taken somewhere."""
        for number, bot in enumerate(self.here, 1):
            bot.put(*self.beside(number))
