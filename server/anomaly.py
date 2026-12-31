"""The Prime Anomalies of Shifting Gates (docs/shifting_gates.md; in the client "TroveBoss"). In the second part of a match two gates open in two of
the sectors. They lead to a boss, high above. He leaves a Data Nucleus. Whoever picks it up has to stay alive for 30 seconds, and then it counts."""
import math
import random
import re
import time

import gate
import missions
import rewards
import surprises
import trials

BOSSES = {  # sector -> {name in the level script: (enemy, picture)}
    "A": {"队长": ("Trove_Fallen_Captain_Blade_Boss", "icon_boss_captain"),
          "蜘蛛": ("Trove_Fallen_Walker_Default_Boss_Parent", "icon_boss_walker"),
          "九头蛇": ("Trove_S2_Vex_Hydra_TorchHammer_Boss", "icon_boss_hydra")},
    "B": {"欧哥": ("Trove_Hive_Ogre_EyeBlast_Boss", "icon_boss_ogre"), "死灵": ("Trove_Hive_Shrieker_Boss", "icon_boss_shrieker"),
          "女妖": ("Trove_Vex_Harpy_Boss", "icon_boss_harpy")},
    "C": {"魔眼": ("Trove_Fallen_BigMom_Boss", "icon_boss_servitor"), "女巫": ("Trove_Hive_Wizard_DarknessBlast_Boss", "icon_boss_wizard"),
          "米诺陶": ("Trove_S2_Vex_Minotaur_LineRifle_Boss", "icon_boss_minotaur")}}
BEGIN, WARNING = 210.0, 30.0  # seconds of the match when all of them come, and how long before the client says so (its message). The second part
# of a match begins with that (TROVE_STAGE_DISPLAY_TIME)
OPEN, STAYS = 165.0, 180.0  # seconds: the client's clock, and until one that nobody fights is gone (from a recording, as BEGIN)
SOON = {"B": "ts01166"}  # MessageData: "A Prime Anomaly will appear in the Ice Field in 30s". There is none for the other sectors
HERE = "ts01167"  # "A Prime Anomaly has appeared. Let the hunt begin!"
UNKNOWN, COMES, ALIVE, FIGHT, DEAD = 0, 1, 2, 3, 5  # UConst.TroveBossState
GONE = -1  # nobody has beaten him; the client is not told
ACTIVE, INTO = 2, 3.0  # Status_state of a gate; metres
NUCLEUS, CARRIES, TRANSLATION = 9200008, 2454, 30.0  # ItemData; BuffInfo "TrovePredator"; seconds from picking it up on (from a recording)
LEAVES, WORTH = 120, 50  # Data that a beaten boss leaves (from a recording), and that of a nucleus in the tutorial (ours)
ARENA = 32  # metres around the boss; ours
TEAMS = 6  # players that fight him in the live game, two fireteams of three (its message ts01217). He has a sixth of his health for each


def floor(session, at, spots):
    """The floor around the boss. spots: where the player comes in, on the same one."""
    known = [at, *spots]
    for east in range(-ARENA, ARENA + 1):
        for north in range(-ARENA, ARENA + 1):
            x, z = round(at[0] + east), round(at[2] + north)
            session.enemies.ground.heights[x, z] = min(known, key=lambda one: math.dist((x, z), one[::2]))[1]


def enemy(session, prefab, at, yaw, spots, props=None):
    """The boss comes."""
    floor(session, at, spots)
    boss = session.enemies.come("anomaly", [prefab], at, yaw, None, props or {}).members[0]
    health = session.monsters[boss.eid] / TEAMS
    session.monsters[boss.eid] = session.full[boss.eid] = health
    session.set_props(boss.eid, {"maxhp": health, "hp": health, "finalValue": {"maxHP": health}})
    return boss


class Fight:
    """The fight with one of them, the same for all players of the match who go there (rivals.Match.fights). Its enemies are shared as those of the
    sectors are (camps.py): one player has them, the others are his guests. If he goes, somebody else has them."""
    def __init__(self, first, spots):
        self.keeper, self.here = first, []  # here: the Anomaly of each player who is there. keeper: who has all of it while nobody is
        self.name, self.over = first.name, False
        self.at = tuple(missions.place(first.thing))
        script, session = missions.script(first.trove.map), first.session
        self.boss = enemy(session, first.prefab, self.at, math.radians(missions.turn(script, first.thing)), spots, missions.ids(script, first.key))
        self.group = next(group for group in session.enemies.groups if self.boss in group.members)
        if first.trove.shared:
            session.camps.share(self.group, "anomaly")
        self.part, self.shares = session.monsters[self.boss.eid], {session}  # for each player; who has made him stronger
        self.trial = trials.KINDS[self.name](self) if self.name in trials.KINDS else None  # what is special about him

    @property
    def host(self):
        return self.here[0] if self.here else self.keeper

    @property
    def session(self):
        return self.host.session

    @property
    def trove(self):
        return self.host.trove

    @property
    def sessions(self):
        """Who sees it."""
        return [one.session for one in self.here or [self.keeper]]

    @property
    def groups(self):
        return [self.group, *(self.trial.groups if self.trial else [])]

    def join(self, one, spots):
        session, before = one.session, self.sessions
        floor(session, self.at, spots)
        self.here.append(one)
        self.share(one)
        if session not in self.shares and len(self.shares) < TEAMS and session.monsters.get(self.boss.eid, 0) > 0:
            self.shares.add(session)
            for other in self.sessions:
                if self.boss.eid in other.monsters:
                    other.monsters[self.boss.eid] += self.part
                    other.full[self.boss.eid] += self.part
            full = session.full[self.boss.eid]
            session.set_props(self.boss.eid, {"maxhp": full, "hp": session.monsters[self.boss.eid], "finalValue": {"maxHP": full}})
        if self.trial:
            self.trial.join(session)
            for other in before:
                if other not in self.sessions:  # he was the last one here
                    self.trial.leaves(other)

    def leave(self, one):
        self.here.remove(one)
        self.keeper = one
        if self.here:
            if self.trial:
                self.trial.leaves(one.session)
            self.share(one)

    def share(self, one):
        """Which of the enemies a player has."""
        if one.trove.shared:
            one.session.camps.follow(self.groups if one in self.here else [], "anomaly")
            for group in self.groups:
                if self.here and group.guests and group.owner not in self.sessions:
                    group.owner.camps.hand_over(group)

    def tick(self, one):
        """Once in each tick of somebody who is here."""
        for other in [other for other in self.here if other.trove.match is not one.trove.match or other.session.over]:  # he has left the match
            self.here.remove(other)
            if self.trial:
                self.trial.copies.pop(other.session, None)
        self.share(one)
        if one is self.host and self.trial and not self.over:
            self.trial.tick(time.monotonic())

    def end(self):
        """The fight is over."""
        if self.trial:
            sessions = self.sessions
            self.trial.finish()
            for session in sessions:
                session.trove.surprises.tidy()
        self.trial = None

    def remove(self):
        self.end()
        owner = self.group.owner or self.session
        if self.group in owner.enemies.groups:
            owner.trove.remove(self.group)


class Anomaly:
    """One of a match, as a player knows it. trove: his match (trove.Trove); begins: when it comes (time.time())."""
    said = None  # what his client knows: the state, and which fireteams are there

    def __init__(self, trove, sector, begins):
        self.trove, self.session, self.sector, self.begins = trove, trove.session, sector, begins
        self.name = trove.draw("boss " + sector).choice([*BOSSES[sector]])
        self.prefab, self.picture = BOSSES[sector][self.name]
        self.things = trove.things
        self.key, self.thing = next(entry for entry in self.things.values() if entry[1].get("PrefabID") == self.prefab)
        self.state, self.there, self.inside = UNKNOWN, [], False
        self.doors, self.exits = {}, {}  # spot -> where it leads

    @property
    def fight(self):
        """None if nobody has been there. It is lost with the player who had it, if nobody else is there."""
        fight = self.trove.match.fights.get(self.sector)
        if fight and not fight.here and (fight.keeper.trove.match is not self.trove.match or fight.keeper.session.over):
            fight = self.trove.match.fights.pop(self.sector) and None
        return fight

    @property
    def boss(self):
        return self.fight.boss if self.fight else None

    @property
    def trial(self):
        return self.fight.trial if self.fight else None

    def tell(self, state, until=0.0):
        """The client's list and map. until: a clock."""
        self.state, camps = state, sorted({one.trove.camp for one in self.fight.here}) if self.fight else []
        self.said = state, camps
        self.session.set_attr(self.trove.data, ["bossStatus", self.key], {
            "bossID": self.key, "bossIcon": self.picture, "bossState": state, "countdownTime": until,
            "camps": camps}, gate.PROP_AMAP)

    def say(self, message):
        self.session.entity_call("ShowTipsByMessageID", message, eid=self.session.avatar_id)

    def gates(self, pattern):
        """{spot: where they lead}, of the gates of this boss whose names fit."""
        found = {}
        for name, (_, thing) in self.things.items():
            if thing["Type"] == "TroveBossPortal" and re.fullmatch(pattern, name or ""):
                self.there.append(self.trove.make(name, Status_state=ACTIVE, charid=thing["Property"]["charid"]))
                to = [spot for key, spot in self.trove.points.items() if key in thing["Property"]["teleportPoints"]]
                found[tuple(missions.place(thing))] = to
        return found

    def appear(self):
        self.doors = self.gates(self.name + r"传送门\d")
        for name, (_, thing) in self.things.items():
            if thing["Type"] == "TroveBossArea" and math.dist(missions.place(thing), missions.place(self.thing)) < 40.0:
                self.there.append(self.trove.make(name))
        self.tell(ALIVE, self.begins + OPEN)
        self.say(HERE)

    def enter(self, spots):
        session, at, spot = self.session, tuple(missions.place(self.thing)), random.choice(spots)
        if not self.fight:
            self.trove.match.fights[self.sector] = Fight(self, spots)
        self.fight.join(self, spots)
        self.inside = True
        session.back = spot, math.atan2(at[0] - spot[0], at[2] - spot[2])
        session.teleport(*session.back)
        self.tell(FIGHT, self.begins + OPEN)

    def killed(self, enemy):
        """Whether it was this one."""
        fight = self.fight
        if not fight or fight.over:
            return False
        if fight.trial:
            fight.trial.killed(enemy)
        if enemy is not fight.boss:
            return False
        fight.over = True
        fight.end()
        self.trove.lay(NUCLEUS, enemy.pos)
        self.session.rewards.lay(rewards.HEAVY_AMMO, enemy.pos)
        self.trove.drop(LEAVES * (2 if self.trove.double else 1), enemy.pos)
        self.look()
        return True

    def look(self):
        """What has happened there, also what others have done."""
        fight = self.fight
        if not fight:
            return
        if fight.over and self.state in (ALIVE, FIGHT):
            self.tell(DEAD)
        if fight.over and self.inside and not self.exits:
            self.exits = self.gates("传出-" + self.name + r"传送门\d")
        state = (FIGHT if fight.here else ALIVE) if self.state in (ALIVE, FIGHT) else self.state
        if self.state in (ALIVE, FIGHT, DEAD) and self.said != (state, sorted({one.trove.camp for one in fight.here})):
            self.tell(state, 0.0 if state == DEAD else self.begins + OPEN)

    def tick(self):
        now, trove = time.time(), self.trove
        if self.state == UNKNOWN and now >= self.begins - WARNING:
            self.tell(COMES, self.begins)
            if self.sector in SOON:
                self.say(SOON[self.sector])
        elif self.state == COMES and now >= self.begins:
            self.appear()
        elif self.inside and trove.near(missions.place(self.thing), 90.0):
            if self.fight:
                self.fight.tick(self)
            self.leave(self.exits)
        elif self.inside:  # he has come back to life in the sector
            self.out()
        elif self.state in (ALIVE, FIGHT) and now >= self.begins + STAYS and not (self.fight and self.fight.here):
            self.remove()
            self.state = GONE
        elif self.state in (ALIVE, FIGHT) and trove.sector == self.sector:
            for spot, spots in self.doors.items():
                if trove.near(spot, INTO):
                    self.enter(spots)
                    break
        self.look()

    def out(self):
        """He is not there any more."""
        self.inside = False
        if self.fight and self in self.fight.here:
            self.fight.leave(self)

    def leave(self, ways):
        for spot, spots in ways.items():
            if self.trove.near(spot, INTO):
                self.out()
                self.session.teleport(random.choice(spots), self.session.yaw)
                break

    def remove(self):
        if self.fight:
            self.trove.match.fights.pop(self.sector).remove()
        for eid in self.there:
            self.session.remove_entity(eid)
        self.there = []
        if self.state not in (UNKNOWN, GONE):
            self.session.set_attr(self.trove.data, ["bossStatus", self.key], None)


class Hunt:
    """The anomalies of a match, and the nucleus that the player carries."""
    def __init__(self, trove):
        self.trove, self.session = trove, trove.session
        self.all, self.until, self.count = [], None, 0  # until: when the nucleus counts (time.monotonic()); how many he has

    def begin(self):
        """The match has begun."""
        start = self.trove.ends - self.trove.PLAY
        sectors = ["B", *self.trove.draw("sectors").sample("AC", 2 if self.trove.event == surprises.HUNTING else 1)]
        self.all = [Anomaly(self.trove, sector, start + BEGIN) for sector in sectors]

    def finish(self):
        for one in self.all:
            one.remove()
        for group in [group for group in self.session.enemies.groups if group.name == "anomaly"]:
            self.trove.remove(group)
        self.all = []
        self.carry(False)

    @property
    def inside(self):
        """Whether he is with one of them."""
        return any(one.inside for one in self.all)

    def tick(self, now):
        for one in self.all:
            one.tick()
        if self.until is not None and now >= self.until:
            self.carry(False)
            self.count += 1
            me = self.session.avatar_id
            self.session.entity_call("Trove.OnBlueprintSuccess", me.decode(), self.trove.area, eid=me)
            if self.trove.lesson:
                self.trove.drop(WORTH, self.session.position)
            self.trove.match.nuclei[self.trove.camp] += 1
            self.trove.match.tell()

    def killed(self, enemy):
        return any([one.killed(enemy) for one in self.all])

    def hit(self, eid):
        """Whether the player has hit a thing of the fight with a boss."""
        return any([one.trial.hit(eid, self.session) for one in self.all if one.trial])

    def touched(self, eid):
        """He has touched the ray of a trap."""
        for one in self.all:
            if isinstance(one.trial, trials.Captain):
                one.trial.touched(eid, self.session)

    def pick(self):
        """He has picked up a nucleus."""
        if self.trove.data and self.until is None:
            self.carry(True)
            self.session.research.nucleus()
            if not self.trove.lesson and self.session.strikes.gameplay in (7000101, 7000103) and not self.session.avatar.get("nucleusPicked"):
                self.session.avatar["nucleusPicked"] = True
                gate.DB.save()
                if self.session.handbook.level():
                    self.session.handbook.check()

    def fallen(self):
        """He has died, and leaves it there."""
        if self.until is not None:
            self.carry(False)
            self.trove.lay(NUCLEUS, self.session.position)

    def carry(self, has, seconds=TRANSLATION):
        if has == (self.until is not None):
            return
        self.until = time.monotonic() + seconds if has else None
        me, now = self.session.avatar_id, time.time()
        for name, value in (("syncBuffData", {"cid": CARRIES, "buffID": CARRIES, "buffLevel": 1, "stackNum": 1, "casterID": me.decode()}),
                            ("detailBuffData", {"cid": CARRIES, "maxStackNum": 1, "startTime": now, "endTime": now + seconds,
                                                "duration": seconds, "effectInterval": 1.0, "targetID": me.decode()})):
            self.session.set_attr(me, ["BuffLite_" + name, CARRIES], value if has else None)
