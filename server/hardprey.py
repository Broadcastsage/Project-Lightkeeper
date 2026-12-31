"""The hardest form of Morgran's Prey (docs/prey.md): up to twelve rounds. The points of all rounds are added up, and each round has a number that
they must have reached at its end. From the second to the sixth round the player chooses one of two mutators, and there are extra tasks.

Tables of the client: MutatorHardcoreConfData (the number and the seconds of each round, its two mutators, its tasks, and after which rounds there
is a chest) and MutatorChallengeConfData (the tasks). What ends the run, and what is in the chest, is ours."""
import math
import random
import time

import combat
import missions
import prey
import solo

NOTHING, DOING, FAILED, DONE = 0, 1, 2, 3  # UConst.MuHardcoreChallengeState
TOLD = 5.0  # seconds after which the client takes the task from the screen
STORM = {14, 16}  # Survive the Storm
PULSES, CALM, WARNING, MOVE, DAMAGE = 3, 6.0, 3.0, 4.0, 150.0  # local timing, metres and damage
STORM_NODE = "preyStorm"
DETRITUS, RITUAL, PRISON = 25, 26, {31, 33}
KEEPERS = ("Morgran_Wishseeker_Cabal_Gladiator_Cleaver_MiniBoss", "Morgran_Wishseeker_Cabal_Centurion_BFG_MiniBoss")
DEFEND, ESCAPE = {20, 22, 35, 37}, {21, 23}
DEFECTORS = {"Cabal": "Morgran_Cabal_Incendior_MagmaThrower_Defector", "Hive": "Morgran_Hive_Wizard_DarknessBlast_Defector",
             "Fallen": "Morgran_Fallen_Captain_Rifle_Defector"}
RUNNERS, INTERVAL, BREACH = 12, 2.0, 4  # local count, spacing in seconds and hits to break the barrier
FLAWLESS = {36, 38}  # Complete the stage without any deaths
SWARMS = {27, 28}  # Eliminate the Annihilator Swarms
SIZE, WAVES = 3, 2  # local group sizes
BOMBS = {13, 15, 30, 32}  # Defuse nine Wish-wrought Bombs
DEFUSE, NEAR = 9, 3.0  # the number in the task text; the interaction distance is ours
SPECIAL = {3: prey.SIGNATURE, 24: "standing", 29: prey.AIRBORNE, 34: prey.PRECISE, 39: prey.PRECISE}  # the kills that a task asks for.

# Those of its mutators that are one of the normal form, with numbers of their own
ALIKE = {3208: prey.MEDIC, 3007: prey.HELMET, 3106: prey.NUKE, 3213: prey.NUKE, 3272: prey.NUKE, 3206: prey.GROWTH, 3215: prey.REBUILT, 3291: prey.REBUILT,
         3217: prey.IMPACT, 3219: prey.GENES, 3220: prey.SAFEGUARD, 3223: prey.ENTANGLED, 3285: prey.ENTANGLED, 3224: prey.ARMOR,
         3259: prey.SWEET, 3280: prey.LYSIS}
DUEL, PHASE, OFFERING, HEAL, COATING, COMBUSTION, SHOCK, WOODEN, TINY, JOINT, PROTECTED, SHELL, TORRENT, AFFINITY, WARRIOR = (
    3210, 3211, 3225, 3226, 3239, 3247, 3249, 3274, 3276, 3278, 3283, 3287, 3297, 3299, 3305)
RULES = "Data.MutatorHardcoreConfData"  # the client only loads it in this form: Prepare has to ask for it
ENTRANCE, HEROIC = 30011, 3000202  # ActivityRuleData.entranceID of the hardest form; the activity whose row lies below it for the client
FUSION, SHOCKWAVE, APPLE, DUELIST, QUAKE = 3203, 3264, 3270, 3293, 3295
ANTI_HEAL, CONDUCTION, FRONT, THIEF = 3214, 3245, 3251, 3268
THIEVES = {"Cabal": "Morgran_Cabal_Psion_SniperRifle_Treasure", "Hive": "Morgran_Hive_Acolyte_SoulfireRifle_Treasure",
           "Vex": "Morgran_Vex_Hobgoblin_LineRifle_Treasure", "Fallen": "Morgran_Fallen_Vandal_Rifle_Treasure"}
HEALS = 0.5  # seconds between two parts of the healing of 3226: 2 % each time (table), and how often is ours
GREAT = "Head", "Boss", "MiniBoss"  # MonsterRank: overlords and stronger ones


def rows(name):
    """The rows of one of the two tables: tools/livetable.py saves the variables of a module, and Data is the one with the table."""
    return combat.table(name).get("Data", {})


def rules(gameplay):
    """The row of an activity in MutatorHardcoreConfData."""
    return rows("MutatorHardcoreConfData").get(str(prey.conf(gameplay).get("hardcoreConfID")), {})


def schedule(gameplay):
    """The optional, fixed sequence. Decline it if a round or modifier is missing."""
    row = rules(gameplay)
    fixed = row.get("challengeMutatorsSet") or {}
    if fixed and fixed.keys() == row.get("roundMutatorsSet", {}).keys() and all(
            str(number) in combat.table("MutatorsData") for number in fixed.values()):
        return fixed
    return {}


def opened(week):
    """For hotfix.rows: the hardest form was an event, nine times until June 2026. OURS: one of the nine is open each week, all year. Its row
    without the dates (schIDList, eventID), and with those things of the Heroic form that the client asks a single player for."""
    table = combat.table("ActivityRuleData")
    ours = sorted(int(one) for one, rule in table.items() if rule.get("entranceID") == ENTRANCE and rules(one) and prey.dungeon(one))
    if not ours:
        return {}
    one = ours[week % len(ours)]
    row = {name: value for name, value in table[str(one)].items() if name not in ("schIDList", "eventID") and "TOKEN" not in name}
    return {"ActivityRuleData": [(HEROIC, one, row)]}


def great(enemy):
    return prey.tier(enemy.prefab_id)[1] in GREAT


def swarm_at(dungeon, area, race):
    """Each arena has a Gladiator or Knight spawn for each of the three opposing factions."""
    level = missions.script(dungeon)
    for item in level.values():
        if item["Type"] != "BatchSpawn":
            continue
        name = item["Edit"].get("editName", "")
        for kind, prefab in (("角斗士", "Morgran_Cabal_Gladiator_Cleaver_Destroyer"), ("骑士", "Morgran_Hive_Knight_Cleaver_Destroyer")):
            if name == f"毁灭者-{kind}-{race.lower()}阵营-{area.title()}" and prefab in combat.table("BasePrefab/MonsterPrefab"):
                return prefab, missions.place(item), missions.turn(level, item)


def sites_near(area, arrival):
    """Nine separate spots on the arena's walking paths, starting near the checkpoint. Local placements."""
    points = {tuple(p) for lane in prey.lanes(area) for p in lane}
    sites = []
    for spot in sorted(points, key=lambda p: (math.dist(arrival, p), p)):
        if all(math.dist(spot, other) >= 2 * NEAR for other in sites):
            sites.append(spot)
            if len(sites) == DEFUSE:
                return sites
    return []


def route(area, arrival):
    """Use a long patrol lane from the area's wave script, ending close to the team's checkpoint."""
    paths = []
    for thing in prey.script(prey.WAVES + area).values():
        if thing["Type"] == "MonsterAIPath":
            points = [node["Property"]["node"] for node in thing["Property"].get("nodeList") or []]
            if points and math.dist(points[0], points[-1]) >= 35:
                paths.extend((points, points[::-1]))
    return min(paths, key=lambda path: math.dist(path[-1], arrival), default=None)


class Crystals:
    """Shoot the marked crystals, then reach the exit for a prison challenge. Local rules."""
    def __init__(self, task, sites):
        import fights
        self.task, self.session, self.live = task, task.session, set()
        self.exit = sites[-1] if task.task in PRISON else None
        for x, y, z in sites[:3]:
            props = {**fights.CRYSTAL, "charid": "s4389", "camp": 3, "maxhp": 1.0, "hp": 1.0,
                     "GuideUI_visible": 1, "GuideUI_style": 1, "GuideUI_offset": [0, 1.5, 0], "createTime": time.time()}
            self.live.add(self.session.create_in_space("Destructible", props, (x, y + 1, z)))
        self.report()

    def report(self):
        import prologue
        self.session.end_node()
        if not self.live:
            self.session.start_node(prologue.NODE_TARGET_POS, "Escape the Prison", "Reach the exit", **prologue.target(self.exit, NEAR))
        else:
            title = "Break the prison locks" if self.exit else "Destroy Wish Detritus"
            self.session.start_node(prologue.NODE_KILL_MONSTER, title, f"Shoot the crystals ({self.task.count}/3)",
                                    killType=2, num=len(self.live), prefabIDs=[])

    def hit(self, eid):
        if eid not in self.live:
            return False
        if time.monotonic() >= self.task.ends:
            self.task.over(FAILED)
            return True
        self.live.remove(eid)
        self.session.set_props(eid, {"hp": 0.0, "Status_state": 3})
        self.session.remove_entity(eid)
        self.task.count += 1
        self.task.prey.tell(challengeCurValue=self.task.count)
        if not self.live and not self.exit:
            self.task.bonus()
        else:
            self.report()
        return True

    def tick(self):
        if not self.live and self.exit and any(one.position and math.dist(one.position, self.exit) <= NEAR for one in self.session.crew.standing()):
            self.task.prey.tell(challengeCurValue=self.task.need)
            self.task.bonus()

    def clear(self):
        for eid in self.live:
            self.session.remove_entity(eid)
        self.session.end_node()


class Runners:
    """The team intercepts enemies on the way to a barrier or an escape point."""
    def __init__(self, task, path, now, limit):
        self.task, self.path, self.limit = task, path, limit
        self.live, self.sent, self.next = {}, 0, now
        self.title = "Protect the barrier" if task.task in DEFEND else "Stop the escape"
        self.report()

    def report(self):
        import prologue
        game, count = self.task, self.task.count
        text = f"Barrier strength: {self.limit - count}/{self.limit}" if game.task in DEFEND else f"Escaped: {count}/{self.limit}"
        game.session.end_node()
        game.session.start_node(prologue.NODE_TARGET_POS, self.title, text, **prologue.target(self.path[-1], 2))

    def tick(self, now):
        import enemies
        game, path = self.task, self.path
        session = game.session
        if self.sent < RUNNERS and now >= self.next:
            prefab = DEFECTORS[game.prey.race]
            yaw = math.degrees(enemies.direction(path[0], path[1]))
            group = game.prey.come(prefab, tuple(path[0]), yaw)
            if not group:
                game.over(FAILED)
                return
            for enemy in group:
                enemy.led = True
                self.live[enemy.eid] = enemy
                session.enemies.walk(enemy, path[1:], enemies.RUN)
            self.sent += 1
            self.next = now + INTERVAL
        for eid, enemy in list(self.live.items()):
            if session.monsters.get(eid, 0) <= 0:
                del self.live[eid]
            elif math.dist(enemy.pos, path[-1]) < 2:
                del self.live[eid]
                session.enemies.vanish(enemy)
                game.count += 1
                game.prey.tell(challengeCurValue=game.count)
                if game.count > self.limit or (game.task in DEFEND and game.count == self.limit):
                    game.over(FAILED)
                    return
                self.report()
            elif not enemy.way:
                session.enemies.walk(enemy, [path[-1]], enemies.RUN)
        if self.sent == RUNNERS and not self.live:
            game.bonus()

    def clear(self):
        session = self.task.session
        for eid, enemy in self.live.items():
            if session.monsters.get(eid, 0) > 0:
                session.enemies.vanish(enemy)
        session.end_node()


MISSILES, VOLLEY, CONTAMINATION = 3202, 3301, 3266


class Gravity:
    """Mark one grounded player's position, then pull nearby players back once."""
    def __init__(self, session, now):
        self.session, self.marker = session, None
        self.next = now + 15  # MutatorGravityGenerator.refreshTime

    def tick(self, now):
        if now < self.next:
            return
        players = [one for one in self.session.crew.standing() if one.position and one.arrived and one.landed]
        if self.marker is None:
            if not players:
                return
            self.spot = tuple(random.choice(players).position)
            props = {"charid": "s4850", "Interact_enable": 0, "GuideUI_visible": 1, "GuideUI_style": 1}
            self.marker = self.session.create_in_space("InteractEntity", props, self.spot)
            self.next = now + 1.5
        else:
            self.clear()
            self.next = now + 13.5
            for one in players:
                if 0.5 < math.dist(one.position, self.spot) <= 6 and self.session.enemies.ground.knows(one.position, self.spot):
                    one.teleport(self.spot, one.yaw)

    def clear(self):
        if self.marker is not None:
            self.session.remove_entity(self.marker)
            self.marker = None


class Missiles:
    """Mark where each salvo will land. It can be dodged by leaving the target area."""
    def __init__(self, game, modifier):
        self.game, self.modifier, self.numbers = game, modifier, prey.params(modifier)
        self.salvos = {}

    def fire(self, enemy, killed):
        player = self.game.by
        if player.position is None or player.combat.dead:
            return
        rank = prey.tier(enemy.prefab_id)[1]
        if self.modifier == VOLLEY:
            if not killed or rank not in ("Normal", "Elite"):
                return
            count = self.numbers["Elite"]  # the description includes base combatants too
        elif rank == "Normal":
            return
        elif killed:
            count = self.numbers["Elite" if rank == "Elite" else "Normal"]
        elif math.dist(player.position, enemy.pos) > 10:
            count = 1
        else:
            return
        spot = tuple(player.position)
        props = {"charid": "s4850", "Interact_enable": 0, "GuideUI_visible": 1, "GuideUI_style": 1}
        eid = self.game.session.create_in_space("InteractEntity", props, spot)
        self.salvos[eid] = spot, time.monotonic() + 1.5, count

    def tick(self, now):
        session = self.game.session
        for eid, (spot, when, count) in list(self.salvos.items()):
            if now < when:
                continue
            for one in session.crew.standing():
                if one.position and math.dist(spot, one.position) <= 2:
                    one.combat.wound(None, one.combat.full["hp"] * self.numbers["damageRatio"], None)
            if count > 1:
                self.salvos[eid] = spot, now + 0.4, count - 1
            else:
                session.remove_entity(eid)
                del self.salvos[eid]

    def clear(self):
        for eid in self.salvos:
            self.game.session.remove_entity(eid)
        self.salvos.clear()


class Contamination:
    """Temporary patches left by the crystals of defeated enemies."""
    def __init__(self, session):
        self.session, self.patches, self.pulse = session, {}, 0.0

    def shed(self, enemy, now):
        if random.random() >= 0.25:
            return
        rank = prey.tier(enemy.prefab_id)[1]
        count = prey.params(CONTAMINATION).get("Head" if rank == "MiniBoss" else rank, 1)
        x, y, z = enemy.pos
        for i in range(1, count + 1):
            spot = x + 3 * i * math.sin(enemy.yaw), y, z + 3 * i * math.cos(enemy.yaw)
            eid = self.session.create_in_space("InteractEntity", {"charid": "s4389", "Interact_enable": 0}, spot)
            self.patches[eid] = spot, now + 5

    def tick(self, now):
        for eid, (_, end) in list(self.patches.items()):
            if now >= end:
                self.session.remove_entity(eid)
                del self.patches[eid]
        if self.patches and now >= self.pulse:
            self.pulse = now + 1
            for one in self.session.crew.standing():
                if one.position and any(math.dist(one.position, spot) <= 2 for spot, _ in self.patches.values()):
                    one.combat.wound(None, 0.1 * one.combat.full["hp"], None)

    def clear(self):
        for eid in self.patches:
            self.session.remove_entity(eid)
        self.patches.clear()


class Barrier:
    """A marked enemy carries a spherical barrier. Projectiles cannot cross its surface."""
    NODE = "preyBarrier"

    def __init__(self, session, enemy, radius):
        import strikes
        self.session, self.enemy, self.radius = session, enemy, radius
        session.set_props(enemy.eid, {"GuideUI_visible": 1, "GuideUI_style": 1, "GuideUI_offset": [0, 2.0, 0]})
        strikes.objective(session, self.NODE, "Barrier", f"Get within {radius:g} m of the marked enemy", 0, 1, False)

    def blocks(self, start, end):
        if start is None or end is None or self.session.monsters.get(self.enemy.eid, 0) <= 0:
            return False
        center = self.enemy.pos
        inside = [math.dist(point, center) <= self.radius for point in (start, end)]
        if any(inside):
            return not all(inside)
        # Both outside. The segment can still pass through the sphere.
        delta = [b - a for a, b in zip(start, end)]
        size = sum(d * d for d in delta)
        if not size:
            return False
        t = sum((c - a) * d for a, c, d in zip(start, center, delta)) / size
        return 0 < t < 1 and math.dist(center, [a + d * t for a, d in zip(start, delta)]) < self.radius

    def clear(self):
        self.session.set_attr(self.session.avatar_id, ["Task_taskUIControlNodes", self.NODE], None)


class Thief:
    """One fleeing enemy on a patrol path. Local timing and scoring, see docs/prey.md."""
    def __init__(self, game, path, now):
        self.game, self.path = game, path
        self.next = now + random.uniform(3, 12)
        self.enemy, self.sent, self.last = None, False, None
        self.mines = {}
        self.numbers = prey.params(THIEF)

    def tick(self, now):
        import enemies
        session = self.game.session
        if not self.sent and now >= self.next:
            self.sent = True
            yaw = math.degrees(enemies.direction(self.path[0], self.path[1]))
            group = self.game.come(THIEVES[self.game.race], tuple(self.path[0]), yaw)
            if group:
                self.enemy = group[0]
                self.enemy.led = True
                session.enemies.walk(self.enemy, self.path[1:], enemies.RUN)
        enemy = self.enemy
        if enemy:
            if session.monsters.get(enemy.eid, 0) <= 0:
                self.enemy = None
            elif math.dist(enemy.pos, self.path[-1]) < 2:
                self.enemy = None
                session.enemies.vanish(enemy)
            else:
                if not enemy.way:
                    session.enemies.walk(enemy, [self.path[-1]], enemies.RUN)
                if now >= self.next and len(self.mines) < self.numbers["limit"]:
                    spot = tuple(enemy.pos)
                    if self.last is None or math.dist(spot, self.last) >= 3:
                        self.last = spot
                        prey.drop_mine(session, self.mines, spot, now)
                    self.next = now + self.numbers["interval"]
        for one in prey.triggered(session, self.mines, now):
            one.combat.wound(None, one.combat.full["hp"] * self.numbers["damageRatio"], None)

    def clear(self):
        for eid in self.mines:
            self.game.session.remove_entity(eid)
        self.mines.clear()


class Hard:
    """What is different in this run. prey: the Prey of the session."""
    def __init__(self, game):
        self.prey, self.session, self.rules = game, game.session, rules(game.gameplay)
        self.fixed = schedule(game.gameplay) if self.session.strikes.fixed_prey else {}
        self.total, self.passed = 0, 0
        self.crystals = self.runners = None
        self.swarm, self.targets = None, set()
        self.storm = None
        self.bombs = {}  # live bomb -> position, shared by the team
        self.task, self.count, self.ends = None, 0, math.inf
        self.calm()

    def calm(self):
        self.hits, self.whole = {}, {}  # enemy -> hits (3239, 3247, 3287), when its shields are whole again (3239)
        self.phases, self.healed = {}, {}  # enemy -> since when nothing hurts it (3211), when it has healed itself (3226)
        self.fruit = {}  # enemy -> when it can grow another fruit, infinity while marked
        self.torrents = {}  # last blast per displaced enemy
        self.quakes = {}  # last knockback per source
        self.waiting, self.fused = {}, {}  # first living wave enemy per rank and damage factors for completed pairs
        self.grown = {}  # enemy -> how often it has grown (3206), and its health before
        self.gravity = self.barrier = self.thief = self.contamination = self.missiles = None
        self.fronts = {}  # enemy -> interval since spawn, layers left on its frontal shield
        self.duels = {}  # enemy -> the session of the player whom it has chosen (3210, 3293)
        self.duelists = {}  # last time we credited extra energy, once per player

    def seconds(self, number):
        return float(self.rules["roundDurationSet"].get(str(number), 60.0))

    def goal(self, number):
        """The points at the end of a round, of all rounds together."""
        return solo.points(self.session, self.rules["highDifficultyMaxScore"][number - 1])

    # ---- the course ----
    def game(self):
        game, session = self.prey, self.session
        place, area, rounds = session.dungeon, None, len(self.rules["highDifficultyMaxScore"])
        # each has a record of his own; the window can only show one, that of the host
        game.tell(lastRoundMaxScore=session.avatar.get("hardest", {}).get(str(game.gameplay), 0))
        for game.round in range(1, rounds + 1):
            before, area = area, random.choice([one for one in prey.AREAS if one != area])
            game.offer = list(self.rules["roundMutatorsSet"].get(str(game.round), ()))
            if choice := self.fixed.get(str(game.round)):
                game.offer = []
                game.tell(curRound=game.round, curScore=game.before, maxScore=game.goal)
                yield from game.chose(choice)
            elif game.offer:
                yield from game.choose()
            self.calm()
            yield from game.play(area, False, prey.way_in(place, area, before))
            self.total = game.score
            for one in session.crew.members():
                best = one.avatar.setdefault("hardest", {})
                best[str(game.gameplay)] = max(self.total, best.get(str(game.gameplay), 0))
            if self.total < game.most:
                break
            self.passed = game.round
        session.log(f"prey: the hardest form: {self.passed} rounds, {self.total} points")
        while session.combat.dead:
            yield 0.5
        if self.passed < min(self.rules["rewardRound"]):
            session.strikes.lost()
            return
        game.together(*prey.start(place))
        yield 3.0
        session.strikes.won()

    # ---- the extra task ----
    def begin(self, now, area=None):
        """Use the scheduled task when supported, otherwise the common kill task."""
        if self.has(3222):
            self.gravity = Gravity(self.session, now)
        for modifier in (MISSILES, VOLLEY):
            if self.has(modifier):
                self.missiles = Missiles(self.prey, modifier)
                break
        if self.has(CONTAMINATION):
            self.contamination = Contamination(self.session)
        shield = next((n for n in (3289, 3218) if self.has(n)), None)
        if area and shield:
            groups = prey.groups(area, barriers=True)
            choices = [group for (race, _), places in groups.items() if race == self.prey.race
                       for waves in places.values() for wave in waves for group in wave if group[0]]
            if choices:
                members = [enemy for args in missions.stand(*random.choice(choices)) for enemy in self.prey.come(*args)]
                if members:
                    self.barrier = Barrier(self.session, members[0], prey.params(shield)["range"])
        if area and self.has(THIEF) and THIEVES.get(self.prey.race) in combat.table("BasePrefab/MonsterPrefab"):
            if lane := route(area, self.session.back[0]):
                self.thief = Thief(self.prey, lane[::-1], now)
        scheduled = self.rules.get("challengesSet", {}).get(str(self.prey.round))
        table = rows("MutatorChallengeConfData")
        if str(scheduled) not in table:
            scheduled = None
        if scheduled == RITUAL and not all(kind in combat.table("BasePrefab/MonsterPrefab") for kind in KEEPERS):
            scheduled = None
        sites = sites_near(area, self.session.back[0]) if scheduled in BOMBS | PRISON | {DETRITUS, RITUAL} else []
        self.swarm = swarm_at(self.session.dungeon, area, self.prey.race) if scheduled in SWARMS else None
        path = None
        if scheduled in DEFEND or scheduled in ESCAPE:
            if DEFECTORS.get(self.prey.race) in combat.table("BasePrefab/MonsterPrefab"):
                path = route(area, self.session.back[0])
        self.task = scheduled if path or sites or self.swarm or scheduled in STORM or scheduled in FLAWLESS else next(
            (one for one in self.rules["highDifficultyChallenges"] if one in SPECIAL), None)
        self.count, self.ends = 0, math.inf
        data = table.get(str(self.task))
        if not data:
            return
        self.worth, self.limit = data["challengeScore"], data["challengeLimitTime"]
        if self.task in PRISON or self.task == DETRITUS:
            self.need = 4 if self.task in PRISON else 3
            self.crystals = Crystals(self, sites)
            self.show(now)
        elif self.task == RITUAL:
            self.need = len(KEEPERS)
            self.show(now)
            for kind, spot in zip(KEEPERS, sites[-2:]):
                self.targets.update(enemy.eid for enemy in self.prey.come(kind, spot, 0.0))
            if len(self.targets) != self.need:
                self.over(FAILED)
        elif path:
            self.need = BREACH if scheduled in DEFEND else data["challengeArgs"]["value"]
            self.runners = Runners(self, path, now, self.need)
            self.show(now)
        elif self.task in FLAWLESS:
            self.need = 1
            self.deaths = [(member, member.strikes.deaths) for member in self.session.crew.members()]
            self.show(now)
        elif self.swarm:
            self.need = SIZE * WAVES
            self.show(now)
            self.reinforce()
        elif self.task in STORM:
            self.storm, self.pulse, self.need = [], now + CALM, PULSES
            self.show(now)
        elif sites:
            import strikes
            self.need = DEFUSE
            for spot in sites:
                props = {"charid": "s4850", "GuideUI_visible": 1, "GuideUI_style": 1, "GuideUI_offset": [0, 1.5, 0],
                         **strikes.usable(84, 0, None)}
                self.bombs[self.session.create_in_space("InteractEntity", props, spot)] = spot
            self.show(now)
        else:
            self.need = data["challengeArgs"]["value"]
            start = now + data["challengeStartTime"]
            self.prey.soon.append((start, self.show, start))

    def reinforce(self):
        """Only these enemies count. Revivals and ordinary enemies with the same prefab do not."""
        prefab, spot, yaw = self.swarm
        for kind, place, angle in missions.stand([prefab] * SIZE, spot, yaw):
            self.targets.update(enemy.eid for enemy in self.prey.come(kind, place, angle))
        if len(self.targets) != SIZE:
            self.over(FAILED)

    def defuse(self, eid, who):
        """One nearby player defuses a bomb for the team. Give the bonus only on the last one."""
        if eid not in self.bombs:
            return False
        if time.monotonic() >= self.ends:
            self.over(FAILED)
        elif not who.combat.dead and who.position and math.dist(who.position, self.bombs[eid]) <= NEAR:
            del self.bombs[eid]
            self.session.remove_entity(eid)
            self.count += 1
            self.prey.tell(challengeCurValue=self.count)
            if not self.bombs:
                self.bonus()
        return True

    def bonus(self):
        self.over(DONE)
        self.prey.score += self.worth
        self.prey.tell(curScore=self.prey.score)

    def clear_warning(self):
        self.session.set_attr(self.session.avatar_id, ["Task_taskUIControlNodes", STORM_NODE], None)
        self.storm.clear()

    def weather(self, now):
        """A storm targets the team's positions. Move away before each impact. A wipe fails the bonus."""
        import strikes
        players = self.session.crew.standing()
        if not players:
            self.over(FAILED)
        elif now >= self.pulse and not self.storm:
            self.storm = [tuple(one.position) for one in players if one.position]
            if self.storm:
                self.pulse = now + WARNING
                warning = f"Move {MOVE:g} m away within {WARNING:g} seconds"
                strikes.objective(self.session, STORM_NODE, f"Storm {self.count + 1}/{PULSES}", warning, 0, 1, False)
        elif now >= self.pulse:
            for one in players:
                if one.position and any(math.dist(spot, one.position) < MOVE for spot in self.storm):
                    one.combat.wound(None, DAMAGE, None)
            self.clear_warning()
            if not self.session.crew.standing():
                self.over(FAILED)
                return
            self.count += 1
            self.prey.tell(challengeCurValue=self.count)
            if self.count >= self.need:
                self.bonus()
            self.pulse = now + CALM

    def show(self, now):
        self.ends = now + self.limit
        self.prey.tell(roundChallenge=self.task, challengeTargetValue=self.need, challengeCurValue=0, challengeState=DOING, challengeEndTime=prey.MISSED)
        self.prey.tell(challengeStartTime=time.time())

    def over(self, state):
        """The task is done, or its time is up."""
        self.ends = math.inf
        if self.storm:
            self.clear_warning()
        if self.crystals:
            self.crystals.clear()
            self.crystals = None
        if self.runners:
            self.runners.clear()
            self.runners = None
        self.storm = self.swarm = None
        self.targets.clear()
        for eid in self.bombs:
            self.session.remove_entity(eid)
        self.bombs.clear()
        self.prey.tell(challengeState=state)
        self.prey.tell(challengeEndTime=time.time())  # the client takes it away after 5 seconds
        self.prey.tell(challengeStartTime=prey.MISSED)

    def stop(self):
        """The round is over."""
        if self.gravity:
            self.gravity.clear()
            self.gravity = None
        if self.missiles:
            self.missiles.clear()
            self.missiles = None
        if self.contamination:
            self.contamination.clear()
            self.contamination = None
        if self.barrier:
            self.barrier.clear()
            self.barrier = None
        if self.thief:
            self.thief.clear()
            self.thief = None
        if self.ends < math.inf:
            if self.task in FLAWLESS and self.prey.score >= self.prey.most and self.unbroken():
                self.prey.tell(challengeCurValue=1)
                self.bonus()
            else:
                self.over(FAILED)

    def unbroken(self):
        return all(not one.combat.dead and one.strikes.deaths == before for one, before in self.deaths)

    def killed(self, weak, how):
        if self.ends == math.inf or self.task not in SPECIAL:
            return 0
        kind = SPECIAL[self.task]
        counts = self.prey.by.feats.state == "standing" if kind == "standing" else self.prey.specially(weak, how, kind)
        if counts:
            self.count += 1
            self.prey.tell(challengeCurValue=self.count)
            if self.count >= self.need:
                self.over(DONE)
                return self.worth
        return 0

    # ---- the mutators ----
    def has(self, mutator):
        return self.prey.running and mutator in self.prey.chosen

    def tick(self, now):
        if self.has(APPLE):
            self.ripen(now)
        if self.duelists:
            self.recharge(now)
        if self.gravity:
            self.gravity.tick(now)
        if self.missiles:
            self.missiles.tick(now)
        if self.contamination:
            self.contamination.tick(now)
        if self.barrier and self.session.monsters.get(self.barrier.enemy.eid, 0) <= 0:
            self.barrier.clear()
            self.barrier = None
        if self.thief:
            self.thief.tick(now)
        if now >= self.ends:
            self.over(FAILED)
        elif self.ends < math.inf and self.task in FLAWLESS and not self.unbroken():
            self.over(FAILED)
        elif self.crystals:
            self.crystals.tick()
        elif self.runners:
            self.runners.tick(now)
        elif self.swarm and not self.targets:
            self.reinforce()
        elif self.storm is not None:
            self.weather(now)
        growth = self.prey.numbers(prey.GROWTH) if self.prey.has(prey.GROWTH) else None
        for enemy in self.session.enemies.alive() if growth or self.has(HEAL) else ():
            hp, most = self.session.monsters[enemy.eid], self.session.full[enemy.eid]
            if growth:
                times = min(3, int((now - self.prey.born.get(enemy.eid, now)) / growth["interval"]))
                had, first = self.grown.get(enemy.eid, (0, most))
                if times > had:  # so much more health than at first
                    ratio = f"{'boss' if great(enemy) else 'other'}hpRatio{times}"
                    self.grown[enemy.eid], new = (times, first), first * (1 + growth[ratio])
                    self.session.full[enemy.eid], self.session.monsters[enemy.eid] = new, hp + new - most
                    self.session.set_props(enemy.eid, {"maxhp": new, "finalValue": {"maxHP": new}, "hp": hp + new - most})
            if self.has(HEAL) and not self.prey.base(enemy) and hp < most / 2:
                numbers = prey.params(HEAL)
                if now >= self.healed.get(enemy.eid, -math.inf) + numbers["cd"]:
                    self.healed[enemy.eid] = now
                    for part in range(int(numbers["duration"] / HEALS)):
                        self.prey.soon.append((now + HEALS * part, self.prey.mend, enemy.eid, numbers["ratio"]))

    def fuse(self, prefab):
        """Replace a second wave spawn with a boost to the first living enemy of its rank."""
        rank = prey.tier(prefab)[1]
        if rank != "Elite" and rank not in GREAT:
            return False
        eid = self.waiting.pop(rank, None)
        hp = self.session.monsters.get(eid, 0)
        if hp <= 0:
            return False
        numbers = prey.params(FUSION)
        prefix = "boss" if rank in GREAT else "other"
        most = self.session.full[eid]
        new = most * (1 + numbers[prefix + "hpRatio"])
        self.session.full[eid], self.session.monsters[eid] = new, hp + new - most
        self.session.set_props(eid, {"maxhp": new, "finalValue": {"maxHP": new}, "hp": hp + new - most})
        self.fused[eid] = 1 + numbers[prefix + "DamageRatio"]
        return True

    def ripen(self, now):
        """Mark a precision target above each overlord or boss eight seconds after spawn or the last hit."""
        interval = prey.params(APPLE)["cd"]
        for enemy in self.session.enemies.alive():
            eid = enemy.eid
            if great(enemy) and now >= self.fruit.get(eid, self.prey.born.get(eid, now) + interval):
                self.fruit[eid] = math.inf
                self.session.set_props(eid, {"GuideUI_visible": 1, "GuideUI_style": 1, "GuideUI_offset": [0, 2.5, 0]})

    def recharge(self, now):
        """Credit elapsed recharge in short steps without changing anyone's underlying slot rates."""
        standing = self.session.crew.standing()
        for eid, one in list(self.duels.items()):
            if one not in standing or self.session.monsters.get(eid, 0) <= 0:
                del self.duels[eid]
        for one, since in list(self.duelists.items()):
            if one not in self.duels.values():
                del self.duelists[one]
                continue
            if now - since < 0.5:
                continue
            self.duelists[one] = now
            skills = one.abilities
            for kind, slot in skills.known.get("Slot_slotData", {}).items():
                if kind not in skills.charged or skills.place(slot["skillID"]) not in ("activeSkill_1", "activeSkill_2"):
                    continue
                elapsed = now - max(since, skills.charged[kind][1])
                bonus = elapsed * slot["rateData"]["base"]["rate"] * prey.params(DUELIST)["energyRatio"]
                energy = skills.energy(kind)
                if bonus > 0 and energy < slot["maxEnergy"]:
                    skills.charge({"FireType": kind}, min(slot["maxEnergy"], energy + bonus))

    def guarded(self, enemy, now):
        """One layer per hit from the forward half of the enemy. Restore the layers every cd from spawn."""
        at = self.prey.by.position
        if at is None:
            return False
        x, _, z = enemy.pos
        if (at[0] - x) * math.sin(enemy.yaw) + (at[2] - z) * math.cos(enemy.yaw) <= 1e-6:
            return False
        eid, numbers = enemy.eid, prey.params(FRONT)
        period = int((now - self.prey.born.get(eid, 0.0)) // numbers["cd"])
        last, left = self.fronts.get(eid, (None, 0))
        if period != last:
            left = numbers["hpCnt"]
        if not left:
            return False
        self.fronts[eid] = period, left - 1
        return True

    def taken(self, monster, enemy, amount, weak, gun):
        """What is left of a hit of the player's."""
        now, kind = time.monotonic(), prey.tier(enemy.prefab_id)[1]
        hits, big, base = self.hits.get(monster, 0), kind in GREAT, kind == "Normal"
        if amount > 0 and (big or kind == "Elite") and self.has(FRONT) and self.guarded(enemy, now):
            return 0.0
        if not base and self.has(PHASE):  # after a hit nothing hurts it for 2 seconds, and then everything hurts it much more for one
            numbers = prey.params(PHASE)
            since = now - self.phases.get(monster, -math.inf)
            if since < numbers["duration"]:
                return 0.0
            if since < numbers["duration"] + 1:
                amount *= 1 + numbers["ratio"]
            else:
                self.phases[monster] = now
        duelist = kind == "Head" and self.has(DUELIST)
        if duelist or (not base and self.has(DUEL)):
            if self.duels.get(monster) not in self.session.crew.standing():  # OURS: first attacker until that player falls
                self.duels[monster] = self.prey.by
                if duelist:
                    self.duelists.setdefault(self.prey.by, now)
            numbers = prey.params(DUELIST if duelist else DUEL)
            amount *= 1 + numbers["incDamageRatio" if self.duels[monster] is self.prey.by else "decDamageRatio"]
        if not base and self.has(COATING):
            numbers = prey.params(COATING)
            if hits >= numbers["level"] and now >= self.whole.get(monster, math.inf):
                hits = self.hits[monster] = 0
            amount *= 1 - numbers["ratio"] * max(0, numbers["level"] - hits)
            if hits + 1 == numbers["level"]:
                self.whole[monster] = now + numbers["cd"]
        if amount > 0 and self.fruit.get(monster) == math.inf:
            numbers = prey.params(APPLE)
            if gun and weak:
                self.fruit[monster] = now + numbers["cd"]
                if self.barrier and self.barrier.enemy is enemy:
                    self.session.set_props(monster, {"GuideUI_offset": [0, 2.0, 0]})
                else:
                    self.session.set_props(monster, {"GuideUI_visible": 0})
                amount *= numbers["boomRatio"]
            else:
                amount *= 1 - numbers["decRatio"]
        if self.has(SHOCK):
            amount *= 1 + prey.params(SHOCK)["ratioWeapon" if gun else "ratioSkill"]
        if big and self.has(CONDUCTION):
            amount *= 1 - prey.params(CONDUCTION)["ratio0"]
        if big and self.has(JOINT):
            numbers = prey.params(JOINT)
            alone = gun and not weak and not self.prey.near(monster, numbers["range"])
            amount *= 1.4 if alone else 1 - numbers["ratio0"]  # 40 %: the text. The table has 0.6, less the 20 % that it takes less
        if not big and self.has(SHELL):
            numbers = prey.params(SHELL)
            amount *= 1 - numbers["ratio"] * min(hits, numbers["maxLevel"])
        if big and self.has(COMBUSTION):
            amount *= 1 - prey.params(COMBUSTION)["ratio"]
        if not big and self.has(TORRENT):
            amount *= 1 - prey.params(TORRENT)["ratio"]
        if big and self.has(AFFINITY):
            numbers = prey.params(AFFINITY)
            amount *= 1 + numbers["incRatio"] if any(
                one.feats.ailing.get(monster, -math.inf) > now for one in self.session.crew.members()) else 1 - numbers["ratio"]
        if self.has(PROTECTED):
            numbers = prey.params(PROTECTED)
            if any(other and great(other) for other in map(self.session.enemies.find, self.prey.near(monster, numbers["effectRange"]))):
                amount *= 1 + numbers["damageRatio"]
        self.hits[monster] = hits + 1
        return amount

    def displaced(self, enemy):
        """Toppling Torrent hits everyone in eight metres, once per cooldown even for a multi-step pull."""
        if not self.has(TORRENT):
            return
        now, numbers = time.monotonic(), prey.params(TORRENT)
        if now < self.torrents.get(enemy.eid, -math.inf) + numbers["cd"] or self.session.monsters.get(enemy.eid, 0) <= 0:
            return
        self.torrents[enemy.eid] = now
        ratio, spot = numbers["damageRatio"], tuple(enemy.pos)
        for one in self.session.crew.standing():
            if one.position and math.dist(spot, one.position) <= 8:
                one.combat.wound(None, one.combat.full["hp"] * ratio, None)
        gifts = self.session.nine.gifts
        for eid in gifts.near(spot, 8):
            gifts.hurt(eid, self.session.full[eid] * ratio)

    def knockback(self, enemy):
        """Push nearby free combatants up to three metres along known ground."""
        now, source = time.monotonic(), enemy.eid
        quake = self.has(QUAKE) and great(enemy)
        if not quake and not self.has(SHOCKWAVE):
            return
        cooldown = prey.params(QUAKE)["cd"] if quake else 8.0
        if now < self.quakes.get(source, -math.inf) + cooldown or (not quake and random.random() >= 0.2):
            return
        self.quakes[source] = now
        foes = self.session.enemies
        for eid in self.prey.near(source, 8.0):
            other = foes.find(eid)
            if not other or other.led or other.walker or other.hosted:
                continue
            x, y, z = other.pos
            dx, dz = x - enemy.pos[0], z - enemy.pos[2]
            distance = math.hypot(dx, dz)
            if not distance:
                continue
            for metres in (3, 2, 1):
                a, b = x + metres * dx / distance, z + metres * dz / distance
                to = [a, foes.ground.heights.get((round(a), round(b)), y), b]
                if foes.ground.knows(other.pos, to):
                    if other.way:
                        foes.stop(other, True)
                    foes.put(other, to)
                    break

    def struck(self, monster, enemy, amount):
        if enemy and amount > 0 and (self.has(QUAKE) or self.has(SHOCKWAVE)):
            self.knockback(enemy)
        if self.missiles and enemy and amount > 0 and self.session.monsters.get(monster, 0) > 0:
            self.missiles.fire(enemy, False)
        numbers = prey.params(COMBUSTION) if self.has(COMBUSTION) and enemy and great(enemy) else None
        if numbers and self.hits.get(monster, 0) % numbers["cntTimes"] == 0:  # it hurts everybody there
            harm = numbers["damageRatio"] * self.session.full[monster]
            self.session.nine.gifts.blast(self.session.places[monster], numbers["range"], harm, monster)
            self.prey.boom(enemy, numbers["range"], prey.BOOMS[prey.NUKE][2])

    def harder(self, who):
        """How much more the enemies hurt this player."""
        more, still = 1.0, who.feats.state == "standing"
        if self.has(CONDUCTION) and who.position is not None:
            numbers = prey.params(CONDUCTION)
            near = self.session.nine.gifts.near(who.position, numbers["range"])
            if any(enemy and great(enemy) for enemy in map(self.session.enemies.find, near)):
                more *= 1 - numbers["ratio"]
        for mutator in WOODEN, WARRIOR:
            if self.has(mutator):
                more *= 1 + prey.params(mutator)["stillRatio" if still else "moveRatio"]
        return more

    def died(self, enemy):
        self.fruit.pop(enemy.eid, None)
        if self.missiles:
            self.missiles.fire(enemy, True)
        if self.contamination:
            self.contamination.shed(enemy, time.monotonic())
        if enemy.eid in self.targets and time.monotonic() >= self.ends:
            self.over(FAILED)
        elif enemy.eid in self.targets:
            self.targets.remove(enemy.eid)
            self.count += 1
            self.prey.tell(challengeCurValue=self.count)
            if self.count == self.need:
                self.bonus()
        if self.has(OFFERING) and self.prey.base(enemy):
            numbers = prey.params(OFFERING)
            for other in self.prey.near(enemy.eid, numbers["range"]):
                found = self.session.enemies.find(other)
                if found and prey.tier(found.prefab_id)[1] in numbers["healRank"]:
                    for second in range(1, int(numbers["duration"]) + 1):
                        self.prey.soon.append((time.monotonic() + second, self.prey.mend, other, numbers["ratio"]))
