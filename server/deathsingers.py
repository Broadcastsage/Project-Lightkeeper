"""The sword of the Bridge and the Deathsingers in Crota's End. docs/crota.md

The Deathsingers in the harder form (200607), for a team or one player: the runes, the locks, the Chalice, the choir.

A Knight with a rune over his head leaves it when he dies. Who carries it sees the same rune at a lock, among others, and shoots it: the lock opens.
The first lock is that of the Chalice. Behind three others, in rooms, there are Wizards of the choir, whom only a sword hurts. After them Ir Yut can be hurt.

From the level script: the Knights, the runes, the locks with three runes each, the doors, the rooms and who is in them. From videos and the wiki
(issue 358): the order. In the live game all three Wizards have to die within ten seconds, by three players with three swords. Ours: one Wizard comes
after the other without a clock, one player at a time has a rune or the sword, a mark shows him the lock, and a wrong rune costs nothing."""
import math
import random
import re

import combat
import crota
import missions
import strikes

KNIGHT, SINGER = "CE_Hive_Knight_Cleaver_RuneKnight_Head", "CE_Hive_Wizard_Default_lv3_Elite"
CHAIN, SHOT, RUNE, DOOR = "HiveRuneChain", "HiveRuneDestructible", "HiveCollectRune", "FilterDoor"  # their Type in the level script
SMALL = ("符文锁链左1", "符文锁链左2", "符文锁链右1", "符文锁链右2")  # the chains around the Chalice; each of the others belongs to a room
BIG = re.compile(r"过滤门大\d$")  # and their doors
GUARD = "守卫圣杯合唱巫师"  # the Wizard beside the Chalice
ROOMS = 3  # how many of the seven rooms he has to open
AT, WIDE = 5.0, 16.0  # metres from a chain to its runes, and to its doors
EMPTY = "s3127"  # BaseModel: a model that one does not see. The level script names none, but without one the client does not show the rune
PICK = 84  # InteractData: the button of things that one picks up. The client has no number for the runes
CUT = 0.25  # of a Wizard's or shielded Knight's health: what a light blow of the sword costs it
LONGEST = 1800.0  # seconds, then it goes on without the choir: nobody is stuck
MARK = {"GuideUI_visible": 1, "GuideUI_style": 1, "GuideUI_offset": [0, 2.0, 0]}


def locks(things):
    """The gate of the Chalice and the seven rooms, as {"chains", "shots", "doors", "singer"} with keys of the level script."""
    def all_of(kind):
        return {key: tuple(missions.place(thing)) for key, thing in things.items() if thing["Type"] == kind}

    chains, shots, doors = all_of(CHAIN), all_of(SHOT), all_of(DOOR)
    singers = {key: tuple(missions.place(thing)) for key, thing in things.items() if thing.get("PrefabID") == SINGER and crota.name(thing) != GUARD}
    found = [[key for key in chains if crota.name(things[key]) in SMALL]] + [[key] for key in chains if crota.name(things[key]) not in SMALL]
    whose = {key: min(chains, key=lambda chain: math.dist(chains[chain], spot)) for key, spot in (shots | doors).items()}
    whose |= {key: found[0][0] for key in doors if BIG.match(crota.name(things[key]))}
    out = []
    for group in found:
        spot = chains[group[0]]
        out.append({"chains": group, "spot": spot,
                    "shots": [key for key in shots if whose[key] in group and math.dist(shots[key], chains[whose[key]]) < AT],
                    "doors": [key for key in doors if whose[key] in group and math.dist(doors[key], chains[whose[key]]) < (WIDE if len(group) == 1 else 2 * WIDE)],
                    "singer": None if len(group) > 1 else min(singers, key=lambda key: math.dist(singers[key], spot))})
    return out


WINDOW, CLOCK = 120.0, "irYutDamage"  # local seconds per opening, as for Issakis


def clear_clock(session):
    for player in session.crew.members():
        player.set_attr(player.avatar_id, ["Task_taskUIControlNodes", CLOCK], None)


def opening(acts):
    """The first opening lasts until half health or time runs out. The second is her last."""
    session, step = acts.session, acts.step
    boss, first = session.fight[0], bool(acts.wards)

    def close():
        if (session.acts is not acts or acts.step is not step or session.fight[:1] != [boss]
                or first != bool(acts.wards) or session.monsters.get(boss, 0) <= 0 or session.strikes.over):
            return
        if first:
            acts.guard()
        else:
            clear_clock(session)
            session.strikes.protect(session.enemies.find(boss), True)
            session.crew.wipe()
            session.strikes.lost()

    text = "Damage Ir Yut before the phantoms arrive." if first else "Defeat Ir Yut before time runs out."
    for player in session.crew.members():
        strikes.objective(player, CLOCK, "The Deathsingers", text, 0, 1, False, seconds=WINDOW)
    session.later(WINDOW, session.step, close)


def story(plan, things):
    """The fights without those who belong to the song, and the song before Ir Yut's fight."""
    plan = crota.ir_yut(plan)
    boss = next(at for at, step in enumerate(plan) if step.get("enemies") and step["enemies"][0][0] == crota.WIZARD)
    crew = {kind: [enemy for step in plan for enemy in step.get("enemies", ()) if enemy[0] == kind] for kind in (KNIGHT, crota.BEARER)}
    steps, skipped = [], False
    for step in plan[:boss]:
        if "enemies" in step:
            left = [enemy for enemy in step["enemies"] if enemy[0] not in crew]
            if not left:
                steps.pop()  # the way to them
                continue
            step = {**step, "enemies": left}
        steps.append(step)
    way = steps.pop()  # to Ir Yut
    steps.append({"hold": LONGEST, "text": missions.GO, "at": locks(things)[0]["spot"], "waves": [], "lines": (),
                  "unmarked": True, "song": crew})
    return [*steps, way, *plan[boss:]]


class Sword:
    """The Bridge and the Deathsingers. One Enlightened player at a time carries the relic."""

    def lay(self, spot):
        self.sword = self.session.create_in_space("InteractWeaponEntity", {
            **missions.ids(self.script, self.relic), "sunshinePrefabID": crota.RELIC, **MARK,
            **strikes.usable(crota.TAKE, 0, None, pickUpLiteTransformID=int(crota.FORM))}, spot)

    def take(self, who):
        if self.own or who not in self.cup.lit or self.cup.light and self.cup.who is who:
            return False
        self.holder = who
        self.own = strikes.arm(who, crota.FORM, self.sword, {"belongEtsName": self.script[self.relic]["script"],
                                                            "entityType": "InteractWeaponEntity", "entityKey": self.relic}, loaded=True)
        if self.own:
            self.session.set_props(self.sword, {"visible": False, "GuideUI_visible": 0})
        return bool(self.own)

    def strike(self, monster, hit, skill, who):
        """A blow with the sword."""
        if not self.own or self.holder is not who:
            return
        if self.holds(monster):  # without a hit: `struck` lets it through
            who.damage(monster, {}, CUT * crota.BLOWS[skill] * self.session.full[monster], how=skill)
        else:
            who.damage(monster, hit, crota.CUTS * crota.BLOWS[skill] * combat.growth(who.combat.level).get("baseHp", [100.0])[0], how=skill)

    def drop(self):
        """The sword and the light are gone."""
        eid, own, self.sword, self.own = self.sword, self.own, None, None
        if own:
            strikes.disarm(self.holder, crota.FORM, own)
        if eid in self.session.guids:
            self.session.remove_entity(eid)
        if own:
            self.cup.dim(self.holder)

    def win(self, who):
        """There is no clash here."""

    lose = win


class Crossing(Sword):
    """The Bridge. Bring the sword from the near bank to the Knight on the other side."""
    def __init__(self, session, cup, relic, far):
        self.session, self.script, self.relic, self.far = session, missions.script(session.dungeon), relic, far
        self.cup = crota.Chalice(session, cup)
        self.sword = self.own = None
        self.holder = session
        self.place(tuple(missions.place(self.script[cup])))

    def place(self, spot):
        self.spot = spot
        self.cup.lay(spot)
        x, y, z = spot
        self.lay((x - 1, y, z))

    def use(self, eid, who):
        if self.own and self.holder is who:
            return
        if eid == self.sword:
            if self.take(who) and "crossing" in self.session.acts.step:
                self.session.held()
        else:
            self.cup.use(eid, who)

    def holds(self, monster):
        enemy = self.session.enemies.find(monster)
        return enemy and enemy.prefab_id == crota.BEARER + "_WithShield"

    def gone(self, enemy):
        if enemy.prefab_id == crota.BEARER + "_WithShield":
            self.leave()

    def dead(self, who):
        if self.cup.who is who:
            self.cup.back()
        if self.own and self.holder is who:
            self.drop()
            self.lay(self.spot)
        elif who in self.cup.lit:
            self.cup.dim(who)

    def turned_back(self, who, back):
        """Until the sword reaches the checkpoint, check each player entering the far half of the bridge."""
        if (who.combat.dead or not who.arrived or self.own and self.holder is who
                or who in self.cup.lit or self.cup.light and self.cup.who is who):
            return False
        if math.dist(who.position, self.far) >= math.dist(who.position, back[0]):
            return False
        who.combat.fall(*back)
        return True

    def across(self):
        """An attempt after a death starts beside the new checkpoint."""
        if self.spot != self.far:
            self.cup.leave()
            self.spot = self.far
            if not self.own:
                self.drop()
                self.place(self.far)
            else:
                self.cup.lay(self.far)

    def leave(self):
        self.drop()
        self.cup.leave()


class Song(Sword):
    """For the team of a session. It is in the place of crota.Duel (courses.Acts.duel), and answers the same questions."""
    def __init__(self, session, crew):
        self.session, self.script = session, missions.script(session.dungeon)
        self.cup = crota.Chalice(session, next(key for key, thing in self.script.items() if thing["Type"] == crota.CUP))
        gate, *rooms = locks(self.script)
        self.rooms = [gate, *random.sample(rooms, ROOMS)]  # in this order
        self.knights, self.bearers = random.sample(crew[KNIGHT], len(crew[KNIGHT])), list(crew[crota.BEARER])
        self.relic = next(key for key, thing in self.script.items() if thing.get("PrefabID") == crota.RELIC)
        self.index, self.rune, self.key, self.holding = 0, None, None, False  # which rune it is, the thing, its key, whether he carries it
        self.shots = {}  # what he can shoot at the lock: entity -> the rune it shows
        self.singer = None  # the Wizard of the room that is open
        self.sword = self.own = None  # as in crota.Duel
        self.carrier = self.holder = session  # the sessions of those who have the rune and the sword, or had them last
        for lock in [gate, *rooms]:
            for key in (*lock["chains"], *lock["doors"]):
                session.acts.set(key, crota.OPENED if key in lock["doors"] else None)
        self.call()

    # ---- the rune ----
    def bring(self, enemy):
        """Somebody comes. Returns who."""
        before = set(self.session.helpers)
        self.session.reinforce([enemy])
        return next((one for one in self.session.helpers if one not in before), None)

    def call(self):
        """The next Knight with a rune."""
        self.index = random.choice(crota.RUNES)
        knight = self.knights.pop(0)
        self.knights.append(knight)
        self.bring(knight)

    def lay_rune(self, spot):
        near = {key: missions.place(thing) for key, thing in self.script.items() if thing["Type"] == RUNE}
        self.key = min(near, key=lambda key: math.dist(near[key], spot))
        self.rune, self.holding = self.session.create_in_space(RUNE, {
            **missions.ids(self.script, self.key), "runeIndex": self.index, "carryOwnerID": "", **MARK,
            **strikes.usable(PICK, 0, None)}, near[self.key]), False

    def reveal(self):
        """He carries it: the lock shows its runes, and a mark."""
        lock = self.rooms[0]
        places = random.sample(lock["shots"], min(3, len(lock["shots"])))
        others = random.sample([rune for rune in crota.RUNES if rune != self.index], len(places) - 1)
        for key, rune in zip(places, [self.index, *others]):
            eid = self.session.acts.set(key, {"charid": EMPTY, "runeIndex": rune, "Status_state": 2, "maxhp": 1.0, "hp": 1.0, "camp": 3,
                                              "GuideUI_visible": int(rune == self.index)})
            self.shots[eid] = rune

    def hide(self):
        for key in self.rooms[0]["shots"]:
            self.session.acts.set(key, crota.GONE)
        self.shots = {}

    def shot(self, thing):
        """He has hit something. Returns whether it is such a rune."""
        if thing not in self.shots:
            return False
        if self.shots[thing] != self.index:
            self.session.entity_call("RuneHitFailure", eid=thing)
            return True
        self.hide()
        self.spend()
        lock = self.rooms.pop(0)
        for key in (*lock["chains"], *lock["doors"]):
            self.session.acts.set(key, crota.GONE)
        if lock["singer"]:
            thing = self.script[lock["singer"]]
            self.singer = self.bring((SINGER, tuple(missions.place(thing)), missions.turn(self.script, thing)))
            self.arm()
        else:
            self.cup.lay()
            self.call()
        return True

    def spend(self):
        """The rune is used up."""
        if self.rune in self.session.guids:
            self.session.remove_entity(self.rune)
        self.rune, self.holding = None, False

    # ---- the sword ----
    def arm(self):
        """Somebody with a sword comes, as long as there is a Wizard for it."""
        if self.singer and not self.sword:
            bearer = self.bearers.pop(0)
            self.bearers.append(bearer)
            self.bring(bearer)

    def gone(self, enemy):
        """An enemy is dead."""
        if enemy.prefab_id == KNIGHT and not self.rune and not self.singer and self.rooms:
            self.lay_rune(tuple(enemy.pos))
        elif enemy.prefab_id == crota.BEARER and self.singer and not self.sword:
            self.lay(tuple(enemy.pos))
        elif enemy.eid == self.singer:
            self.singer = None
            self.drop()
            if len(self.rooms) > 0:
                self.call()
            else:
                self.session.later(1.5, self.session.step, self.session.held)

    def use(self, eid, who):
        """One of them takes the rune, the Chalice or the sword."""
        session = self.session
        if self.own and self.holder is who:
            return
        if eid == self.rune and not self.holding:
            self.holding, self.carrier = True, who
            session.set_props(eid, {"carryOwnerID": who.avatar_id.decode(), "GuideUI_visible": 0})
            self.reveal()
        elif eid == self.sword:
            if self.take(who) and self.singer:
                session.set_props(self.singer, {"GuideUI_visible": 1})
        else:
            self.cup.use(eid, who)

    def holds(self, monster):
        """Whether only a sword hurts it."""
        return monster == self.singer

    def dead(self, who):
        """One of them has died, or has left. What he had in his hands they have to get once more; what is open stays open."""
        if self.cup.who is who:
            self.cup.back()
        self.cup.dim(who)
        if self.own and self.holder is who:
            self.drop()
            self.arm()
        if self.holding and self.carrier is who:
            self.hide()
            spot = missions.place(self.script[self.key])
            self.spend()
            self.lay_rune(spot)

    def leave(self):
        self.drop()
        self.spend()
        self.cup.leave()
