"""All four parts of the raid Crota's End (server/crota.py): python -I tools/test_crota.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import crota  # noqa: E402
import deathsingers  # noqa: E402
import missions  # noqa: E402

if not all(missions.script(one) for one in (*crota.ABYSS, *crota.CROSSING, *crota.CROTA, 200603, 200607)):
    sys.exit("A level script of Crota’s End is not in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


def handoff():
    host, guest = simfight.session(), simfight.session()
    guest.avatar_id = b"G" * 16
    guest.arrived = True
    host.crew.guests = [guest]
    timers, changes = [], []
    host.later = lambda seconds, step, call: timers.append((seconds, call))
    host.set_props = lambda eid, props: changes.append(props["carryOwnerID"])
    host.leviathan.buff = guest.leviathan.buff = lambda *args: None
    cup = crota.Chalice(host, "cup")
    cup.eid = b"cup"
    cup.use(cup.eid, host)
    cup.use(cup.eid, guest)
    check("the Chalice must be full to pass it", cup.who is host and cup.light == 1, True)
    for _ in range(crota.FULL - 1):
        timers.pop()[1]()
    delay, expire = timers.pop()
    check("a teammate nearby has time to take it", delay, crota.PASS_TIME)
    guest.position = (5.0, 0.0, 0.0)
    cup.use(cup.eid, guest)
    cup.use(cup.eid, host)
    check("no handoff at range or to oneself", cup.who is host and not cup.lit, True)
    guest.position = host.position
    cup.use(cup.eid, guest)
    expire()
    check("only the giver is Enlightened", cup.lit == [host] and cup.who is guest and cup.light == 1, True)
    check("the client sees the new carrier", changes[-1] == guest.avatar_id.decode(), True)
    for _ in range(crota.FULL - 1):
        timers.pop()[1]()
    cup.use(cup.eid, host)
    check("an Enlightened player cannot take it back", cup.who is guest and cup.light == crota.FULL, True)
    timers.pop()[1]()
    check("the second player keeps the normal fallback", cup.lit == [host, guest] and not cup.light, True)


handoff()
for dungeon in crota.CROSSING:
    plan, level = missions.plan(dungeon), missions.script(dungeon)
    home, yaw = missions.begin(dungeon)
    at = next(n for n, step in enumerate(plan) if "zone" in step)
    held, over, after = plan[at:at + 3]
    plate, seconds = held["zone"]
    bridge, state = over["sets"][0]
    far = over["at"]
    check("start on the plate", home == tuple(missions.place(level[plate])) == held["at"], True)
    check("the plate must be held", level[plate]["Type"] == "HiveSlateOccupyPoint" and seconds == crota.STAND, True)
    check("bridge grows after the hold", level[bridge]["Type"] == "HiveGroupBridge" and state == crota.GROWING, True)
    check("checkpoint changes after crossing", over["back"][0] == home and after["back"][0] == far, True)
    pairs = [step for step in plan if "totems" in step]
    check("two pairs of totems", [len(step["totems"]) for step in pairs] == [2, 2], True)
    check("all four totems", {k for step in pairs for k in step["totems"]} == {k for k, t in level.items() if t["Type"] == crota.TOTEM}, True)
    check("the old spawn floor is gone", all(abs(step["floor"] - step["at"][1]) < 90 for step in plan if "go" in step), True)
    for bank, other, part in ((home, far, plan[:at]), (far, home, plan[at + 2:])):
        enemies = [enemy[1] for step in part for enemy in step.get("enemies", ())]
        check("only enemies on this bank", bool(enemies) and all(crota.math.dist(pos, bank) < crota.math.dist(pos, other) for pos in enemies), True)
    check("both banks have the whole roster", collections.Counter(e[0] for step in plan for e in step.get("enemies", ())) == missions.listed(dungeon), True)


    fetch = next(step for step in plan if "crossing" in step)
    knight = next(step for step in plan if any(kind == crota.BEARER + "_WithShield" for kind, *_ in step.get("enemies", ())))
    check("sword needed through the shielded Knight", all(step.get("blade") for step in plan[plan.index(fetch) + 1:plan.index(knight) + 1]), True)
    hero, friend = simfight.session(), simfight.session()
    hero.dungeon, hero.strikes.data = dungeon, b"data"
    made, timers, held, damage = [], [], [], []
    hero.create_in_space = lambda kind, props, spot, *args: made.append((kind, spot)) or str(len(made)).encode()
    hero.later = lambda seconds, step, call: timers.append(call)
    hero.held = lambda: held.append(True)
    hero.damage = lambda eid, hit, amount, **how: damage.append(amount)
    with patch.object(hero, "later"), patch.object(hero, "held") as finished, patch.object(hero.crew, "standing", return_value=[hero, friend]):
        hero.acts.begin(pairs[0])
        pair = hero.acts.totems
        with patch.object(hero.crew, "members", return_value=[hero, friend]), patch.object(crota.time, "monotonic", return_value=0) as clock:
            home_side, other_side = [spot for spot, _ in pair.left.values()]
            hero.position = friend.position = home_side
            pair.tick()
            clock.return_value = 15
            pair.tick()
            check("one side alone does not count for a team", len(pair.left), 2)
            friend.position = other_side
            pair.tick()
            clock.return_value = 25
            friend.position = home_side
            pair.tick()
            check("one departure resets both clocks", len(pair.since), 0)
        hero.position, friend.position = [spot for spot, seconds in pair.left.values()]
        with patch.object(crota.time, "monotonic", side_effect=[-10, -1]):
            pair.tick()
            hero.position = friend.position = home
            pair.tick()
            check("leaving resets the holds", len(pair.since), 0)
        hero.position, friend.position = [spot for spot, seconds in pair.left.values()]
        with patch.object(hero.crew, "members", return_value=[hero, friend]), patch.object(crota.time, "monotonic", side_effect=[0, 11, 12]):
            pair.tick()
            pair.tick()
            check("both players still holding", len(pair.left), 2)
            pair.tick()
            check("two players can finish together", finished.call_count, 1)
        hero.acts.begin(pairs[0])
        timed_out = hero.acts.totems
        hero.acts.begin({})
        timed_out.tick()
        check("no remaining markers after timeout", len(timed_out.left), 0)
        check("a late callback cannot skip the next step", finished.call_count, 1)
    hero.acts.begin(fetch)
    duel = hero.acts.duel
    shield = SimpleNamespace(prefab_id=crota.BEARER + "_WithShield")
    hero.enemies.find = lambda eid: shield if eid == b"guard" else None
    hero.full[b"guard"] = 100
    with patch.object(crota.strikes, "arm", return_value=1), patch.object(crota.strikes, "disarm"):
        for bank in (fetch["at"], far):
            check("the Chalice is on the right bank", made[-2] == (crota.CUP, bank), True)
            hero.acts.use(duel.sword)
            check("he needs light", not duel.own, True)
            hero.acts.use(duel.cup.eid)
            for _ in range(crota.FULL):
                timers.pop(0)()
            hero.acts.use(duel.sword)
            check("the player holds the sword", bool(duel.own), True)
            if bank != far:
                hero.mission, hero.step = dungeon, plan.index(over)
                friend.crew.host, friend.arrived = hero, True
                friend.position = far
                duel.use(duel.cup.eid, friend)
                check("a teammate may charge while the sword is held", duel.cup.light, 1)
                stale = timers.pop()
                hero.acts.begin(over)
                stale()
                check("the old step cannot add a stack", duel.cup.light, 1)
                with patch.object(friend, "bring_back"), patch.object(friend.combat, "fall") as fall, patch.object(friend.crew, "moved") as moved:
                    friend.gets_somewhere()
                    check("the Chalice crosses safely", moved.call_count, 1)
                    for _ in range(crota.FULL):
                        timers.pop(0)()
                    check("the charge continues on the new step", friend in duel.cup.lit, True)
                    friend.gets_somewhere()
                    check("Enlightened crosses safely", moved.call_count, 2)
                    duel.cup.dim(friend)
                    friend.gets_somewhere()
                    fall.assert_called_once_with(*over["back"])
                    check("an early crossing cannot advance", moved.call_count, 2)
                    friend.position = home
                    friend.gets_somewhere()
                    check("the near bank is safe", moved.call_count, 3)
                friend.crew.host = None
                hero.position, friend.position = home, far
                with patch.object(hero, "next_step") as advance:
                    hero.there()
                    check("a teammate cannot cross for the carrier", advance.call_count, 0)
                    hero.position, hero.arrived = far, True
                    check("the sword crosses safely", duel.turned_back(hero, over["back"]), False)
                    hero.combat.dead = True
                    hero.there()
                    check("a dead carrier cannot move the checkpoint", advance.call_count, 0)
                    hero.combat.dead = False
                    hero.there()
                    check("the live carrier reaches the far bank", advance.call_count, 1)
                with patch.object(hero, "later"):
                    hero.acts.begin(after)
                hero.acts.dead()
        check("one pickup to start, no skipped fight", held == [True], True)
        check("ordinary bullets cannot hurt the Knight", hero.acts.struck(b"guard", shield, {"hit": True}, 100), 0)
        duel.strike(b"guard", {}, 2101, friend)
        duel.strike(b"guard", {}, 2100, hero)
        duel.strike(b"guard", {}, 2101, hero)
        check("only the carrier deals light and heavy blows", damage == [25, 50], True)
        hero.acts.gone(b"guard")
        check("the sword goes with the Knight", not duel.own and not duel.cup.eid, True)
        hero.acts.begin({})
        check("no duel after the crossing", hero.acts.duel is None, True)

for dungeon in crota.ABYSS:
    plan = missions.plan(dungeon)
    who = collections.Counter(enemy[0] for step in plan for enemy in step.get("enemies", ()))
    check("everybody of the game's list, and nobody else", who == collections.Counter(missions.listed(dungeon)), True)
    lit = [step for step in plan if any(state == crota.LIT for _, state in step.get("sets", ()))]
    check("16 lanterns", len(lit), 16)
    check("each lights up once", len({key for step in lit for key, state in step["sets"] if state == crota.LIT}), 16)
    check("somebody waits at each", all(step["enemies"] for step in lit), True)
    first = next(step for step in plan if "take" in step)
    held, over = plan[plan.index(first) - 2:plan.index(first)]
    check("the plate, then the first bridge", held["zone"][1] == crota.STAND and over["sets"][0][1]["enterActiveTime"] == crota.NOW, True)
    check("the bridge begins at the plate, and the pad is behind it",
          crota.math.dist(held["at"], over["at"]) > 60 and crota.math.dist(held["at"], crota.missions.place(missions.script(dungeon)[over["sets"][0][0]])) < 30, True)
    check("all are dark when he comes down", len(first["sets"]), 16)
    check("he is brought down once", sum("take" in step for step in plan), 1)
    at, far = None, []
    for step in plan[plan.index(first):]:
        at = step.get("at", at)
        far += [crota.math.dist(at, enemy[1]) for enemy in step.get("enemies", ())]
    print(f"the farthest enemy is {max(far):.0f} m from the lantern")
    check("everybody is near", max(far) < 75, True)
    check("the bridge is there at the end", plan[-1]["sets"][0][1] == crota.BRIDGE and "enemies" not in plan[-1], True)
    door = next(key for key, thing in missions.script(dungeon).items() if thing["Type"] == "HiveDungeon1AnimationDoor")
    check("the last fight opens the exit", (door, {"Status_state": 1}) in plan[-2]["sets"] and (door, crota.OPENED) in plan[-1]["sets"], True)
    check("no more lantern at the exit", "lantern" not in plan[-1] and not plan[-1].get("darkness"), True)
    check("places that courses.py can use as keys", all(isinstance(enemy[1], tuple) for step in plan for enemy in step.get("enemies", ())), True)

    stops = [i for i, step in enumerate(plan) if "altar" in step]
    check("the five altars", [plan[i + 1].get("lantern") for i in stops] == list(range(1, 6)), True)
    fresh, other = simfight.session(), simfight.session()
    fresh.dungeon, fresh.strikes.data = dungeon, b"raid"
    timers, advances, counts, placed = [], [], [], []
    fresh.later = lambda seconds, step, call: timers.append(call)
    fresh.held = lambda: advances.append(True)
    clocks, wipes = [], []
    fresh.crew.wipe = lambda: wipes.append(True)
    fresh.reinforce = lambda enemies: None  # puzzle fallback when no guardian comes

    def show(eid, props):
        if eid == b"raid":
            if "afterActiveAltarNum" in props:
                counts.append(props["afterActiveAltarNum"])
            else:
                clocks.append(props["darknessWipeOutConfCountDown"])

    fresh.set_props = show
    fresh.create_in_space = lambda kind, props, spot, *more: placed.append((kind, spot)) or str(len(placed)).encode()
    groups = [len(plan[i]["runes"]) for i in stops]
    check("rune targets follow the hard level", groups == ([0, 3, 3, 4, 5] if dungeon == 200605 else [0] * 5), True)
    for count, i in enumerate(stops, 1):
        fresh.acts.begin(plan[i])
        cup = fresh.acts.altar
        check("Chalice at the altar", placed[-1] == (crota.CUP, plan[i]["at"]), True)
        fresh.acts.use(cup.eid, other)
        fresh.acts.use(cup.eid)
        check("the team has one carrier", cup.who is other and cup.light == 1, True)
        fresh.acts.dead(other)
        fresh.acts.use(cup.eid)
        timers.pop(0)()
        check("no extra light from a dead carrier", cup.who is fresh and cup.light == 1, True)
        for _ in range(crota.FULL):
            timers.pop(0)()
        if plan[i]["runes"]:
            good = [eid for eid, (_, right) in cup.shots.items() if right]
            wrong = next(eid for eid, (_, right) in cup.shots.items() if not right)
            check("two decoys", len(good), len(plan[i]["runes"]) - 2)
            fresh.acts.hit(wrong, None)
            with patch.object(fresh.crew, "standing", return_value=[fresh, other]):
                fresh.acts.hit(good[0], None, fresh)
                check("the reader needs the other player", len(cup.shots), len(good) + 2)
                for eid in good[:-1]:
                    fresh.acts.hit(eid, None, other)
                    check("used rune cannot count twice", fresh.acts.hit(eid, None, other), False)
                check("one more marked rune needed", cup.ready, False)
                if count != 5:
                    fresh.acts.hit(good[-1], None, other)
            if count == 5:
                fresh.acts.hit(good[-1], None, fresh)
            check("the last hit clears decoys", cup.ready and not cup.shots, True)
        check("he can bring the light to the lantern", cup.lit == [fresh] and len(advances) == count, True)
        fresh.acts.begin(plan[i + 1])
        fresh.acts.use(cup.eid, other)
        check("the altar waits for arrival", len(timers) == int(count > 1) and len(counts) == count - 1, True)
        fresh.acts.begin({})
        if timers:
            timers.pop()()
            check("arrival cancels the timer", clocks[-2:] == [60, 0] and not wipes, True)
        check("one point and no light left", counts == list(range(1, count + 1)) and not cup.lit and cup.eid is None, True)
    if dungeon == 200605:
        fresh.acts.begin(plan[stops[1]])
        cup = fresh.acts.altar
        marks = []
        with patch.object(fresh.crew, "standing", return_value=[fresh, other]), patch.object(
                other, "set_props", side_effect=lambda eid, props: marks.append((eid, other.crew.alone, props))):
            fresh.acts.use(cup.eid, other)
            for _ in range(crota.FULL):
                timers.pop(0)()
            target = next(eid for eid, (_, right) in cup.shots.items() if right)
            check("only the guest reader gets the clue", marks == [(target, True, {"GuideUI_visible": 1})], True)
            with patch.object(fresh, "set_props") as shared:
                fresh.acts.dead(other)
                shared.assert_any_call(target, {"GuideUI_visible": 1})
        fresh.acts.begin({})
        fresh.acts.begin(plan[stops[-1]])
        cup = fresh.acts.altar
        fresh.acts.use(cup.eid)
        for _ in range(crota.FULL):
            timers.pop(0)()
        late = next(iter(cup.shots))
        fresh.acts.begin(plan[stops[-1] + 1])
        check("no late rune after timeout", not cup.shots and not fresh.acts.hit(late, None), True)
        fresh.acts.begin({})
        timers.pop()()
        check("a partial altar earns nothing", len(counts), 5)
    fresh.acts.begin(plan[stops[0]])
    fresh.acts.use(fresh.acts.altar.eid)
    fresh.acts.begin(plan[stops[0] + 1])
    timers.pop()()
    fresh.acts.begin({})
    check("a timeout cannot light a later lamp", not timers and fresh.acts.lamps == 0 and len(counts) == 5, True)
    fresh.acts.begin(plan[stops[0]])
    fresh.acts.use(fresh.acts.altar.eid)
    fresh.acts.over()
    timers.pop()()
    check("leaving cancels a pending fill", fresh.acts.altar is None and not timers and len(advances) == 5, True)
    fresh.acts.begin(plan[stops[0]])
    cup = fresh.acts.altar
    fresh.acts.use(cup.eid)
    for _ in range(crota.FULL - 1):
        timers.pop()()
    fresh.acts.use(cup.eid, other)
    fresh.acts.begin(plan[stops[0] + 1])
    for call in timers:
        call()
    timers.clear()
    check("a handoff leaves the receiver carrying to the lamp", cup.who is other and cup.light == 1 and cup.lit == [fresh], True)
    fresh.acts.begin({})
    check("handoff lights one lamp and clears both buffs", len(advances) == 6 and counts[-1] == 1 and not cup.lit and not cup.light, True)
    timed = [step for step in plan if step.get("darkness")]
    check("fifteen crossings in darkness", len(timed), 15)
    other.dungeon, other.crew.host = dungeon, fresh
    fresh.acts.begin(timed[0])
    for player in (fresh, other):
        pace = player.handling.wanted(0)
        check("the whole team feels the darkness", pace.get("incSprintSpeed@add@Darkness@entity") == -0.2
              and pace.get("incFlexibleSpeed@add@Darkness@entity") == -0.2, True)
    fresh.acts.begin({})
    timers.pop()()
    check("arrival removes the penalty", all(not any("@Darkness@" in key for key in player.handling.wanted(0))
                                              for player in (fresh, other)), True)
    fresh.acts.begin(timed[0])
    timers.pop()()
    check("a missed lantern resets the clock after a wipe", len(wipes) == 1 and clocks[-2:] == [60, 60], True)
    fresh.acts.over()
    timers.pop()()
    check("leaving clears the speed penalty", not any("@Darkness@" in key for key in other.handling.wanted(0)), True)
    check("no darkness after leaving", len(wipes) == 1 and not timers and clocks[-1] == 0, True)

for dungeon in crota.CROTA:
    final = missions.plan(dungeon)
    who = collections.Counter(enemy[0] for step in final for enemy in step.get("enemies", ()))
    want = collections.Counter(missions.listed(dungeon))
    who += collections.Counter(enemy[0] for step in final for enemy in step.get("beyond", {}).get("crew", ()))
    check("Crota: everybody of the game's list but the four Thralls, which float at the end, and he a second time",
          who - want == collections.Counter([crota.BOSS]) and list((want - who).values()) == [4], True)
    first, last = [at for at, step in enumerate(final) if any(enemy[0] == crota.BOSS for enemy in step.get("enemies", ()))]
    soul = next(at for at, step in enumerate(final) if any(enemy[0] == crota.SOUL for enemy in step.get("enemies", ())))
    chest = next(crota.missions.place(thing) for thing in missions.script(dungeon).values() if thing["Type"] == "UniversalTreasureBox")
    put = [at for at, step in enumerate(final) if "take" in step]
    check("Crota, the Oversoul, the inner arena, Crota again at the end", first < soul < put[0] < last == len(final) - 1 and len(put) == 1, True)
    check("he comes back with the health he had", final[first]["until"] == final[last]["starts"], True)
    check("he is put beside the arena, where there is ground", crota.math.dist(final[put[0]]["take"][0], chest) < 45, True)
    check("the last fight is where the chest is", crota.math.dist(final[last]["enemies"][0][1], chest) < 10, True)

for dungeon in crota.CROTA:
    final, things = missions.plan(dungeon), missions.script(dungeon)
    fights = [step for step in final if "swords" in step]
    check("one fight with the shield: Crota outside", len(fights) == 1 and "until" in fights[0] and fights[0]["enemies"][0][0] == crota.BOSS, True)
    check("the sword is in the level script", things[fights[0]["swords"]]["PrefabID"] == crota.RELIC, True)
    crew = [enemy[0] for enemy in fights[0]["beyond"]["crew"]]
    check("behind the portal: four with guns, and the bearer", len(crew) == 5 and crew[-1] == crota.BEARER and crew.count(crota.BEARER) == 1, True)
    check("no Thrall there", any(crota.THRALL.search(kind) for kind in crew), False)
    check("four Thralls float around him at the end", len(final[-1]["eats"]) == 4 and all("Thrall" in serf[0] for serf in final[-1]["eats"]), True)
    check("and he has no shield there", "swords" in final[-1], False)

# The duel: his shield, the sword, and his shield again
session = simfight.session()
session.dungeon, calls, waits = 200604, [], []
cups, props_of = [], []
session.set_props = lambda eid, props: props_of.append((eid, props))


def create(kind, props, place):
    made = cups if kind == crota.CUP else calls
    made.append((props, tuple(place)))
    eid = f"{'cup' if made is cups else 'sword'}{len(made)}".encode()
    session.guids[eid] = 0
    return eid


session.create_in_space = create
session.remove_entity = lambda eid: session.guids.pop(eid, None)
session.later = lambda seconds, step, what: waits.append((seconds, what))
arms = []
crota.strikes.arm = lambda *args, **more: arms.append(True) or "kinetic"
crota.strikes.disarm = lambda *args: arms.append(False)
boss, bearer, soldier = b"crota", b"bearer", b"soldier"
foes = {eid: SimpleNamespace(eid=eid, prefab_id=kind, immune=False, walker=None, pos=(1.0, 2.0, 3.0), bursts=False, dazed=0.0, strike=[])
        for eid, kind in ((boss, crota.BOSS), (bearer, crota.BEARER), (soldier, "Common_Hive_Thrall_Default_Normal"))}
session.enemies.find = foes.get
session.enemies.stop = lambda enemy, alert=False: None
for eid in foes:
    session.full[eid] = session.monsters[eid] = 1e6
hurts = []
session.damage = lambda monster, hit, amount, **more: hurts.append((monster, amount))
lit = []
session.leviathan.buff = lambda eid, number, stacks=1: lit.append((eid, number, stacks))
screens = []
session.entity_call = lambda name, *args, eid=None: screens.append((name, eid))
session.strikes.data = b"raid"
acts, plan = session.acts, missions.plan(200604)
fight = next(step for step in plan if "swords" in step)
acts.duel = duel = crota.Duel(session, fight["swords"], fight["beyond"])
moved, come = [], []
session.teleport = lambda spot, yaw=0.0: moved.append(tuple(spot)) or setattr(session, "position", tuple(spot))


def reinforce(group):
    come.append(group)
    for number, (kind, spot, *_) in enumerate(group):
        eid = f"crew{len(come)}-{number}".encode()
        session.guids[eid], foes[eid] = 0, SimpleNamespace(eid=eid, prefab_id=kind, pos=spot, dazed=0.0, strike=[])
        session.full[eid] = session.monsters[eid] = 100.0
        session.helpers.append(eid)


session.reinforce = reinforce
states = {}
acts.set = lambda key, state, **more: states.__setitem__(key, state) or (acts.scene.pop(key, None) if state == crota.GONE else acts.scene.__setitem__(key, key))
duel.face(boss)
hit = {"hit": True}
check("no sword lies in the hall, but the chalice does", len(calls) == 0 and len(cups) == 1 and lit == [], True)
me, cup = session.avatar_id, duel.cup
duel.use(cup.eid, session)
duel.use(cup.eid, session)
check("he carries it, and it begins to glow", props_of[-1] == (cup.eid, {"carryOwnerID": me.decode()}) and lit == [(me, crota.GROWS, 1)], True)
old = waits[-1][1]
duel.dead(session)
old()
check("he dies: it is back, and the light is gone", cup.light == 0 and props_of[-1] == (cup.eid, {"carryOwnerID": ""}) and lit[-1] == (me, crota.LIGHT, 0), True)
duel.use(cup.eid, session)
for _ in range(crota.FULL):
    waits[-1][1]()
check("full: he is Enlightened, and it is back", lit[-1] == (me, crota.LIGHT, 1) and cup.light == 0 and (me, crota.ENGULFED, 1) in lit, True)
check("that takes a while", crota.FULL * crota.BEAT, 15.0)
check("he has the light", cup.lit == [session], True)
other = crota.Chalice(session, cup.key)
other.lit = [session]
other.leave()
check("who leaves without having used the light loses it", not other.lit and lit[-1] == (me, crota.LIGHT, 0), True)
told = len(lit)
other.leave()
check("that is said once", len(lit), told)


def look():
    """The next time that it is asked where he is."""
    next(what for _, what in reversed(waits) if getattr(what, "func", None) == duel.portal.tick)()


def fetch():
    """In, the Knight, his sword, and out through the right door."""
    cup.lit = [session]
    session.position = (0.0, 0.0, 0.0)
    look()
    session.position = duel.portal.spots[crota.OUTER]
    look()
    knight = next(foes[eid] for eid in duel.portal.there if foes[eid].prefab_id == crota.BEARER)
    duel.gone(knight)
    duel.use(duel.sword, session)
    session.position = duel.portal.spots[duel.portal.right]
    look()


portal, beyond = duel.portal, fight["beyond"]
outer = portal.keys[crota.OUTER]
cup.lit = []
look()
session.position = portal.spots[crota.OUTER]
look()
check("without the light the portal is shut", outer not in acts.scene and not portal.inside, True)
session.position = (0.0, 0.0, 0.0)
cup.lit = [session]
look()
check("with it, it is open", states[outer] == crota.OPENED and not portal.inside, True)
session.position = portal.spots[crota.OUTER]
look()
check("he goes in, and the others are there", portal.inside == [session] and moved[-1] == beyond["to"][0] and come == [beyond["crew"]] and len(portal.there) == 5, True)
check("no door yet", portal.right is None and not any(portal.keys[door] in acts.scene for door in portal.doors), True)
session.position = (0.0, beyond["to"][0][1] - 30, 0.0)
look()
check("who falls is back at the start", session.position == beyond["to"][0], True)
check("a shot does nothing", acts.struck(boss, foes[boss], hit, 100.0), 0.0)
check("others can be shot", acts.struck(soldier, foes[soldier], hit, 100.0), 100.0)
check("what kills him in any case still does", acts.struck(boss, foes[boss], {}, 100.0), 100.0)
duel.strike(boss, hit, 2101, session)
check("no blow without the sword", duel.left, crota.HOLDS)
session.position = (100.0, 2.0, 3.0)
knight = next(foes[eid] for eid in portal.there if foes[eid].prefab_id == crota.BEARER)
duel.gone(foes[portal.there[0]])
check("a soldier leaves no sword", duel.sword is None, True)
duel.gone(knight)
check("the bearer does, where he dies", len(calls) == 1 and calls[0][1] == tuple(knight.pos), True)
duel.use(b"something else", session)
check("he takes only the sword", arms == [], True)
duel.use(duel.sword, session)
duel.use(duel.sword, session)
check("and only once", arms == [True], True)
runes = [states[portal.keys[door]]["runeIndex"] for door in portal.doors]
check("three doors, each with its own rune, and one of them is marked",
      len(set(runes)) == 3 and set(runes) <= set(crota.RUNES) and sum(states[portal.keys[door]]["GuideUI_visible"] for door in portal.doors) == 1, True)
check("and the three bridges", sum(bool(crota.SPAN.match(label)) and portal.keys[label] in acts.scene for label in portal.keys), 3)
session.position = portal.spots[next(door for door in portal.doors if door != portal.right)]
look()
check("a wrong door leads back to the start", bool(portal.inside) and session.position == beyond["to"][0], True)
session.position, there = portal.spots[portal.right], list(portal.there)
look()
check("the right one into the hall, and nobody is left behind", not portal.inside and crota.math.dist(session.position, portal.spots[crota.OUTER]) < 6
      and not any(eid in session.guids or eid in session.helpers for eid in there), True)
check("he still has the sword", duel.own is not None and arms == [True], True)
session.position = (100.0, 2.0, 3.0)
duel.strike(soldier, hit, 2100, session)
check("it cuts a soldier", hurts[-1][0] == soldier and hurts[-1][1] > 0, True)
session.cs_CrotaQTESuccess(b"raid")
check("nothing is won without a clash", duel.kneels, 0.0)


def meet():
    """The next time that it is asked whether he is close."""
    next(what for _, what in reversed(waits) if getattr(what, "func", None) == duel.meet)()


meet()
duel.strike(boss, hit, 2100, session)
check("far away: no clash, and a blow does nothing", duel.clash == 0 and duel.left == crota.HOLDS and not any("SkillLite" in name for name, _ in screens), True)
session.position = (2.0, 2.0, 3.0)
meet()
meet()
check("close to him: one clash", [name for name, eid in screens if eid == me] == ["SkillLite.HandleTotalSkillLiteEventFromRPC"], True)
duel.strike(boss, hit, 2100, session)
check("a blow takes nothing before it is won", duel.left, crota.HOLDS)
session.cs_CrotaQTEFail(b"raid")
session.cs_CrotaQTESuccess(b"raid")
check("lost is lost", duel.kneels, 0.0)
meet()
check("and there is a pause", duel.clash, 0)
check("the pause begins when the client has closed the screen", duel.calm == duel.free + crota.PAUSE, True)
duel.calm = 0.0
meet()
over = next(what for seconds, what in reversed(waits) if seconds == crota.CLASH)
over()
check("a clash ends by itself, and that is lost", duel.clash == 0 and duel.calm > 0, True)
duel.calm = 0.0
meet()
over()
check("the end of an old clash does not touch a new one", duel.clash, 3)
foes[boss].strike = [1]
session.cs_CrotaQTESuccess(b"raid")
check("won: he kneels and does nothing", duel.kneels > 0 and foes[boss].dazed > duel.kneels and foes[boss].strike == [], True)
duel.strike(boss, hit, 2101, session)
check("a blow takes nothing from the shield, the won clash does", duel.left, crota.HOLDS)
meet()
check("no other clash while he kneels", duel.clash, 0)
spend = next(what for _, what in reversed(waits) if getattr(what, "func", None) == duel.spend)
spend()
check("he still kneels: the client shows the screen of the clash", duel.kneels > 0 and foes[boss].dazed > 0, True)
wake = next(what for _, what in reversed(waits) if getattr(what, "func", None) == duel.wake)
wake()
check("he gets up, and the next clash waits for the screen of this one", foes[boss].dazed == 0.0 and duel.kneels == 0.0 and duel.calm == duel.free, True)
check("a used up sword is gone, and half of the shield", duel.left == crota.HOLDS - 1 and duel.own is None and arms == [True, False], True)
check("for another one he needs the light again", duel.sword is None and not cup.lit and lit[-1] == (me, crota.LIGHT, 0), True)
fetch()
check("he has fetched another one", arms == [True, False, True] and len(calls) == 2, True)
spend()
check("the end of the first sword does not touch the second", duel.left == crota.HOLDS - 1 and duel.own is not None, True)
duel.dead(session)
check("he dies: his own weapon, and he has to begin again", arms == [True, False, True, False] and duel.own is None and duel.sword is None and not cup.lit, True)
check("the shield stays as it was", duel.left, crota.HOLDS - 1)
cup.lit = [session]
look()
session.position = portal.spots[crota.OUTER]
look()
duel.dead(session)
check("he dies inside: nobody is there any more, and he is not stuck", not portal.inside and portal.there == [], True)
for stage in ("knight", "loose", "held"):
    cup.lit = [session]
    session.position = portal.spots[crota.OUTER]
    look()
    check("a fresh window " + stage, portal.remaining, crota.RETURN_SECONDS)
    portal.deadline = crota.time.monotonic() + 4.5
    look()
    check("countdown " + stage, portal.remaining, 5)
    if stage != "knight":
        duel.gone(next(foes[eid] for eid in portal.there if foes[eid].prefab_id == crota.BEARER))
    if stage == "held":
        duel.use(duel.sword, session)
        check("armed before the timeout", bool(duel.own), True)
    portal.deadline = crota.time.monotonic()
    look()
    check("returned on timeout " + stage, not portal.inside and not portal.there and portal.deadline is None, True)
    check("no sword or shield credit " + stage, (duel.sword, duel.own, duel.left) == (None, None, crota.HOLDS - 1), True)
fetch()
session.position = (2.0, 2.0, 3.0)
duel.calm = 0.0
meet()
session.cs_CrotaQTESuccess(b"raid")
next(what for _, what in reversed(waits) if getattr(what, "func", None) == duel.spend)()
check("the shield is broken, the sword gone", duel.sword is None and duel.own is None and arms[-1] is False, True)
check("and the light with it", lit[-1] == (session.avatar_id, crota.LIGHT, 0), True)
check("a shot counts now", acts.struck(boss, foes[boss], hit, 100.0), 100.0)
check("it is back after a while, counted from when he can shoot", crota.OPEN < waits[-1][0] <= crota.OPEN + crota.FREE, True)
waits[-1][1]()
check("and nothing else hurts him again", acts.struck(boss, foes[boss], hit, 100.0), 0.0)
acts.over()
check("he leaves: nothing is left", acts.duel is None and duel.sword is None, True)
check("not even the light", lit[-1][2], 0)
check("and no portal", acts.scene == {}, True)

# Two of them: one at a time has the chalice and the sword, but each his own light
acts.duel = duel = crota.Duel(session, fight["swords"], fight["beyond"])
friend = simfight.session()
friend.avatar_id, friend.position = b"friend", (0.0, 0.0, 0.0)
friend.leviathan.buff = lambda eid, number, stacks=1: lit.append((eid, number, stacks))
friend.teleport = lambda spot, yaw=0.0: setattr(friend, "position", tuple(spot))
friend.entity_call = lambda name, *args, eid=None: screens.append((name, eid))
friend.damage = lambda monster, hit, amount, **more: hurts.append((friend, monster))
friend.crew.host = session
there = [session, friend]
session.crew.standing = session.crew.members = lambda: there
swords = []
crota.strikes.arm = lambda who, *args, **more: swords.append((who, True)) or "kinetic"
crota.strikes.disarm = lambda who, *args: swords.append((who, False))
session.monsters[boss] = 1e6
session.position = (0.0, 0.0, 0.0)
duel.face(boss)
cup, portal = duel.cup, duel.portal


def light(who):
    duel.use(cup.eid, who)
    for _ in range(crota.FULL):
        waits[-1][1]()


duel.use(cup.eid, friend)
duel.use(cup.eid, session)
check("the friend carries it, and nobody takes it from him", cup.who is friend and lit[-1] == (friend.avatar_id, crota.GROWS, 1), True)
late = waits[-1][1]
duel.dead(friend)  # crew.leave says the same
light(session)
state = cup.light, list(cup.lit), cup.turn, len(lit)
late()
check("the friend left with it: the next one can take it, and an old timer does nothing", cup.lit == [session] and state == (cup.light, cup.lit, cup.turn, len(lit)), True)
light(friend)
check("both are Enlightened", cup.lit == [session, friend], True)
duel.dead(friend)
check("the friend leaves with the light, before the sword: only his is gone", cup.lit == [session] and lit[-1] == (friend.avatar_id, crota.LIGHT, 0), True)
duel.use(cup.eid, friend)
check("and the chalice is there for the others", cup.light == 1 and cup.who is friend, True)
duel.dead(friend)
friend.position = portal.spots[crota.OUTER]
look()
check("without the light he does not get in", not portal.inside, True)
light(friend)
session.position = portal.spots[crota.OUTER]
before = len(come)
look()
check("both go in, side by side, and the enemies come once", portal.inside == there and len(come) == before + 1 and session.position != friend.position, True)
knight = next(foes[eid] for eid in portal.there if foes[eid].prefab_id == crota.BEARER)
duel.gone(knight)
cup.lit = [session]
duel.use(duel.sword, friend)
check("without the light he cannot take the sword", duel.own is None, True)
cup.lit, portal.inside = [*there], [session]
duel.use(duel.sword, friend)
check("nor from outside", duel.own is None, True)
portal.inside = [session, friend]
duel.use(duel.sword, friend)
duel.use(duel.sword, session)
check("one of them has the sword", swords == [(friend, True)] and duel.holder is friend, True)
friend.position = portal.spots[portal.right]
look()
check("he goes out, and the other one is still inside", portal.inside == [session] and portal.right is not None, True)
duel.strike(soldier, hit, 2100, session)
check("only he cuts with it", hurts[-1] != (session, soldier) and hurts[-1] != (friend, soldier), True)
duel.strike(soldier, hit, 2100, friend)
check("he does", hurts[-1] == (friend, soldier), True)
friend.position, duel.calm = (2.0, 2.0, 3.0), 0.0
meet()
check("the clash is on his screen", duel.clash > 0 and screens[-1] == ("SkillLite.HandleTotalSkillLiteEventFromRPC", friend.avatar_id), True)
session.cs_CrotaQTEFail(b"raid")
session.cs_CrotaQTESuccess(b"raid")
check("the other one cannot end it", duel.clash > 0 and duel.kneels == 0.0, True)
friend.cs_CrotaQTESuccess(b"raid")
check("he wins it", duel.kneels > 0, True)
next(what for _, what in reversed(waits) if getattr(what, "func", None) == duel.spend)()
check("the sword is used up, his light too, and the other one is out and keeps his", swords[-1] == (friend, False) and cup.lit == [session] and not portal.inside
      and crota.math.dist(session.position, portal.spots[crota.OUTER]) < 6, True)
session.position = portal.spots[crota.OUTER]
look()
duel.gone(next(foes[eid] for eid in portal.there if foes[eid].prefab_id == crota.BEARER))
duel.dead(friend)
check("a friend dies outside: the sword inside stays", duel.sword is not None and portal.inside == [session], True)
duel.dead(session)
check("the last one inside dies: it is gone, and they begin again", duel.sword is None and not portal.inside and portal.there == [], True)
cup.lit = [session, friend]
portal.enter(friend)
deadline = portal.deadline
portal.enter(session)
check("joining does not renew the timer", portal.deadline == deadline, True)
duel.gone(next(foes[eid] for eid in portal.there if foes[eid].prefab_id == crota.BEARER))
duel.use(duel.sword, friend)
friend.position = portal.spots[portal.right]
look()
portal.deadline = crota.time.monotonic()
look()
check("a sword already outside stays with its holder", not portal.inside and duel.holder is friend and bool(duel.own), True)
duel.drop()
third = simfight.session()
third.position, third.teleport = (0.0, 0.0, 0.0), lambda spot, yaw=0.0: setattr(third, "position", tuple(spot))
there.append(third)
for one in there:
    portal.enter(one)
portal.right = portal.doors[0]
for one in there:
    one.position = portal.spots[portal.right]
look()
check("three who go out at once arrive side by side", len({one.position for one in there}) == 3 and not portal.inside, True)
there.remove(third)
acts.over()
check("nothing is left", acts.duel is None and cup.lit == [] and acts.scene == {}, True)

# The end: he eats the Thralls that are left
session = simfight.session()
session.fight, serfs = [b"crota"], [b"one", b"two", b"three"]
session.full[b"crota"], session.monsters[b"crota"] = 1000.0, 400.0
session.monsters.update(dict.fromkeys(serfs, 10.0))
session.set_props = lambda eid, props: None
session.damage = lambda monster, hit, amount, **more: session.monsters.__setitem__(monster, 0)
again = []
session.later = lambda seconds, step, what: again.append(what)
session.monsters[b"one"] = 0.0
crota.meal(session, serfs)
check("one that lives is eaten, and heals him", session.monsters[b"two"] == 0 and session.monsters[b"three"] > 0 and session.monsters[b"crota"] == 450.0, True)
again.pop()()
again.pop()()
check("and then the next, until there is none", session.monsters[b"crota"] == 500.0 and again == [], True)
session.monsters[b"crota"] = 0.0
session.monsters[b"two"] = 10.0
crota.meal(session, serfs)
check("not when he is dead", session.monsters[b"two"], 10.0)

# The sword has the fire button. When it is gone, his own weapon has it again
fresh, sent = simfight.session(), {}
fresh.abilities.known = {"SkillLite_skillData": {}, "Slot_slotData": {0: {"skillID": 1003}}}
fresh.abilities.set = lambda *path, value: sent.__setitem__(path, value)
form = crota.combat.table("SkillLiteTransformData")["Data"][crota.FORM]
crota.strikes.skills(fresh, form, True)
check("with the sword the fire button is one of its blows", sent["Slot_slotData", 0]["skillID"] in form["ReplaceSkills"], True)
crota.strikes.skills(fresh, form, False)
check("without it, the fire button shoots", sent["Slot_slotData", 0] == {"skillID": 1003}, True)
check("and the other buttons of the sword are gone", sent["Slot_slotData", 70] is None, True)

# Ir Yut has both incarnations in the hard roster only.
for dungeon in (200603, 200607):
    plan = missions.plan(dungeon)
    fight = plan[-1]
    guards = fight.get("wards", [])
    who = collections.Counter(enemy[0] for step in plan for enemy in (*step.get("enemies", ()), *(
        enemy for _, group, *_ in (*step.get("help", ()), *step.get("wards", ())) for enemy in group), *(
        enemy for group in step.get("song", {}).values() for enemy in group)))
    check("Ir Yut: original roster", who == collections.Counter(missions.listed(dungeon)), True)
    check("no empty fights", all(step["enemies"] for step in plan if "enemies" in step), True)
    check("four reinforcement waves", len(fight["help"]), 4)
    check("only hard mode has two damage windows", "ir_yut" in fight, dungeon == 200607)
    check("only hard mode has a phantom phase", len(guards), int(dungeon == 200607))

_, pair, _ = guards[0]
check("missing phantom data keeps the original fight", crota.ir_yut([fight]) == [fight], True)
spots = {tuple(missions.place(thing)) for thing in missions.script(200607).values() if thing.get("PrefabID") == crota.PHANTOM}
check("the two original phantoms", len(pair) == 2 and {enemy[1] for enemy in pair if enemy[0] == crota.PHANTOM} == spots, True)
session = simfight.session()
boss = b"ir_yut"
enemies = {boss: SimpleNamespace(eid=boss, prefab_id=crota.WIZARD, immune=False)}
fresh, shown = simfight.session(), []  # the plate of the Abyss: its step begins, and standing there counts
fresh.dungeon, fresh.position = crota.ABYSS[0], (0.0, 0.0, 0.0)
fresh.later = lambda *what: None
fresh.create_in_space = lambda cls, props, spot, *more: b"plate"
fresh.start_node = lambda kind, quest, text, **more: shown.append((quest, text))
stand = next(step for step in missions.plan(crota.ABYSS[0]) if "zone" in step)
fresh.acts.begin(stand)
check("the step with the plate begins, with its words", shown[-1:] == [(fresh.quest, missions.GO)], True)
fresh.set_props = fresh.list_append = fresh.list_pop = lambda *what: None
fresh.position = tuple(fresh.acts.zone.spot)
check("he stands on the plate: not yet", fresh.acts.zone.tick(100.0), False)
check("he has stood there long enough", fresh.acts.zone.tick(100.0 + crota.STAND), True)

session.fight, session.full[boss], session.helpers = [boss], 100.0, [b"other"]
session.enemies.find = enemies.get


def spawn(group):
    for number, (kind, *_) in enumerate(group):
        eid = str(number).encode()
        enemies[eid] = SimpleNamespace(eid=eid, prefab_id=kind)
        session.helpers.append(eid)


session.reinforce = spawn
acts = session.acts
acts.step, acts.wards, acts.cries = fight, list(guards), []
timers, losses = [], []
session.later = lambda delay, step, callback: timers.append(callback) if delay == deathsingers.WINDOW else None
session.crew.wipe = lambda: losses.append("wipe")
session.strikes.lost = lambda: losses.append("failed")
deathsingers.opening(acts)
session.monsters[boss] = acts.hurt(boss, 0.0)
check("a lethal hit stops at half health", session.monsters[boss], 50.0)
check("only phantoms protect her", acts.guards == {b"0", b"1"} and enemies[boss].immune, True)
acts.gone(b"0")
check("one still protects her", enemies[boss].immune, True)
check("the second clock waits for both phantoms", len(timers), 1)
session.damage(boss, {}, 1000.0)
check("a hit while shielded does no damage", session.monsters[boss], 50.0)
acts.gone(b"1")
check("vulnerable despite other helpers", enemies[boss].immune, False)
check("no second shield", acts.hurt(boss, 0.0), 0.0)
check("second opening starts", len(timers), 2)
timers[0]()
check("the first timeout cannot end the second opening", not losses, True)
session.monsters[boss] = 0
timers[1]()
check("defeating her beats the clock", not losses, True)

session.monsters[boss], acts.wards, session.helpers = 81.0, list(guards), []
deathsingers.opening(acts)
timers[-1]()
check("first timeout brings phantoms at current health", enemies[boss].immune and session.monsters[boss] == 81.0, True)
acts.gone(b"1")
acts.gone(b"0")
timers[-1]()
check("second timeout wipes and ends the attempt", losses == ["wipe", "failed"], True)
simfight.done()
