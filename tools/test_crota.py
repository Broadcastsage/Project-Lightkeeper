"""Three parts of the raid Crota's End (server/crota.py): python -I tools/test_crota.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
from types import SimpleNamespace

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import crota  # noqa: E402
import missions  # noqa: E402

if not all(missions.script(one) for one in (*crota.ABYSS, *crota.CROTA, 200603, 200607)):
    sys.exit("A level script of the Abyss, Ir Yut or Crota is not in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


for dungeon in crota.ABYSS:
    plan = missions.plan(dungeon)
    who = collections.Counter(enemy[0] for step in plan for enemy in step.get("enemies", ()))
    check("everybody of the game's list, and nobody else", who == collections.Counter(missions.listed(dungeon)), True)
    lit = [step for step in plan if any(state == crota.LIT for _, state in step.get("sets", ()))]
    check("16 lanterns", len(lit), 16)
    check("each lights up once", len({key for step in lit for key, _ in step["sets"]}), 16)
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
    check("places that courses.py can use as keys", all(isinstance(enemy[1], tuple) for step in plan for enemy in step.get("enemies", ())), True)

for dungeon in crota.CROTA:
    final = missions.plan(dungeon)
    who = collections.Counter(enemy[0] for step in final for enemy in step.get("enemies", ()))
    want = collections.Counter(missions.listed(dungeon))
    check("Crota: everybody of the game's list, and he a second time", who - want == collections.Counter([crota.BOSS]) and not want - who, True)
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
    with_swords = [step for step in final if "swords" in step]
    bearer = next(step for step in final if any(enemy[0] == crota.BEARER for enemy in step.get("enemies", ())))
    check("swords: Crota outside, the bearer, Crota inside", [final.index(step) for step in with_swords]
          == [first_ for first_, step in enumerate(final) if "until" in step] + [len(final) - 2, len(final) - 1] and final[-2] is bearer, True)
    check("six swords outside, one inside", [len(step["swords"]) for step in with_swords] == [6, 1, 1], True)
    check("each is in the level script", all(things[key]["PrefabID"] == crota.RELIC for step in with_swords for key in step["swords"]), True)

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
keys = [step["swords"] for step in plan if "swords" in step]
acts.duel = duel = crota.Duel(session, keys[0])
duel.face(boss)
hit = {"hit": True}
check("one sword lies at the first place", len(calls) == 1 and calls[0][1] == tuple(missions.place(missions.script(200604)[keys[0][0]])), True)
check("and the chalice, but no light yet", len(cups) == 1 and lit == [], True)
me, cup = session.avatar_id, duel.cup
duel.use(cup.eid)
duel.use(cup.eid)
check("he carries it, and it begins to glow", props_of[-1] == (cup.eid, {"carryOwnerID": me.decode()}) and lit == [(me, crota.GROWS, 1)], True)
old = waits[-1][1]
duel.dead()
old()
check("he dies: it is back, and the light is gone", cup.light == 0 and props_of[-1] == (cup.eid, {"carryOwnerID": ""}) and lit[-1] == (me, crota.LIGHT, 0), True)
duel.use(cup.eid)
for _ in range(crota.FULL):
    waits[-1][1]()
check("full: he is Enlightened, and it is back", lit[-1] == (me, crota.LIGHT, 1) and cup.light == 0 and (me, crota.ENGULFED, 1) in lit, True)
check("that takes a while", crota.FULL * crota.BEAT, 15.0)
check("the chalice does not count as a sword", len(calls), 1)
check("a shot does nothing", acts.struck(boss, foes[boss], hit, 100.0), 0.0)
check("others can be shot", acts.struck(soldier, foes[soldier], hit, 100.0), 100.0)
check("what kills him in any case still does", acts.struck(boss, foes[boss], {}, 100.0), 100.0)
duel.strike(boss, hit, 2101)
check("no blow without the sword", duel.left, crota.HOLDS)
session.position = (100.0, 2.0, 3.0)
duel.use(b"something else")
check("he takes only the sword", arms == [], True)
duel.use(duel.sword)
duel.use(duel.sword)
check("and only once", arms == [True], True)
duel.strike(soldier, hit, 2100)
check("it cuts a soldier", hurts[-1][0] == soldier and hurts[-1][1] > 0, True)
session.cs_CrotaQTESuccess(b"raid")
check("nothing is won without a clash", duel.kneels, 0.0)


def meet():
    """The next time that it is asked whether he is close."""
    next(what for _, what in reversed(waits) if getattr(what, "func", None) == duel.meet)()


meet()
duel.strike(boss, hit, 2100)
check("far away: no clash, and a blow does nothing", duel.clash == 0 and duel.left == crota.HOLDS and screens == [], True)
session.position = (2.0, 2.0, 3.0)
meet()
meet()
check("close to him: one clash", screens == [("ShowCrotaQTEUI", b"raid")], True)
duel.strike(boss, hit, 2100)
check("a blow takes nothing before it is won", duel.left, crota.HOLDS)
session.cs_CrotaQTEFail(b"raid")
session.cs_CrotaQTESuccess(b"raid")
check("lost is lost", duel.kneels, 0.0)
meet()
check("and there is a pause", duel.clash, 0)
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
check("won: he kneels and does nothing", duel.kneels > 0 and foes[boss].dazed == duel.kneels and foes[boss].strike == [], True)
duel.strike(boss, hit, 2101)
check("now the sword cuts the shield", duel.left, crota.HOLDS - 0.5)
duel.kneels = 0.001
meet()
check("he gets up, and he still has the sword", foes[boss].dazed == 0.0 and duel.kneels == 0.0 and duel.own is not None, True)
duel.calm = 0.0
meet()
session.cs_CrotaQTESuccess(b"raid")
duel.strike(boss, hit, 2101)
check("a used up sword is gone, and half of the shield", duel.left == crota.HOLDS - 1 and duel.own is None and arms == [True, False], True)
check("another one lies there, but he needs the light again", len(calls) == 2 and lit[-1] == (me, crota.LIGHT, 0), True)
old = duel.sword
duel.use(old)
duel.dead()
check("he dies: his own weapon, and the next sword", arms == [True, False, True, False] and len(calls) == 3 and duel.own is None, True)
check("the shield stays as it was", duel.left, crota.HOLDS - 1)
duel.use(duel.sword)
duel.calm = 0.0
meet()
session.cs_CrotaQTESuccess(b"raid")
for _ in range(9):
    duel.strike(boss, hit, 2100)
check("the shield is broken, the sword gone", duel.sword is None and duel.own is None and arms[-1] is False, True)
check("and the light with it", lit[-1] == (session.avatar_id, crota.LIGHT, 0), True)
check("a shot counts now", acts.struck(boss, foes[boss], hit, 100.0), 100.0)
check("it is back after a while", waits[-1][0], crota.OPEN)
waits[-1][1]()
check("with another sword", acts.struck(boss, foes[boss], hit, 100.0) == 0.0 and len(calls) == 4, True)
session.monsters[boss] = 0.0
duel.drop()
duel.rise()
check("not for a dead one", duel.sword is None, True)
acts.duel = duel = crota.Duel(session, keys[1])
duel.gone(foes[soldier])
check("a soldier leaves no sword", duel.sword is None, True)
duel.gone(foes[bearer])
check("the bearer does, where he dies", calls[-1][1] == foes[bearer].pos, True)
check("no chalice inside: the light comes with the sword", duel.cup is None and lit[-1] == (me, crota.LIGHT, 1), True)
session.monsters[boss], before = 1e6, len(calls)
duel.face(boss)
check("that one is for Crota", len(calls), before)
acts.over()
check("he leaves: nothing is left", acts.duel is None and duel.sword is None, True)
check("not even the light", lit[-1][2], 0)

# Ir Yut has both incarnations in the hard roster only.
for dungeon in (200603, 200607):
    plan = missions.plan(dungeon)
    fight = plan[-1]
    guards = fight.get("wards", [])
    who = collections.Counter(enemy[0] for step in plan for enemy in (*step.get("enemies", ()), *(
        enemy for _, group, *_ in (*step.get("help", ()), *step.get("wards", ())) for enemy in group)))
    check("Ir Yut: original roster", who == collections.Counter(missions.listed(dungeon)), True)
    check("no empty fights", all(step["enemies"] for step in plan if "enemies" in step), True)
    check("four reinforcement waves", len(fight["help"]), 4)
    check("only hard mode has a phantom phase", len(guards), int(dungeon == 200607))

_, pair, _ = guards[0]
check("missing phantom data keeps the original fight", crota.ir_yut([fight]) == [fight], True)
spots = {tuple(missions.place(thing)) for thing in missions.script(200607).values() if thing.get("PrefabID") == crota.PHANTOM}
check("the two original phantoms", len(pair) == 2 and {enemy[1] for enemy in pair if enemy[0] == crota.PHANTOM} == spots, True)
session = simfight.session()
boss = b"ir_yut"
enemies = {boss: SimpleNamespace(eid=boss, prefab_id=crota.WIZARD, immune=False)}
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
session.monsters[boss] = acts.hurt(boss, 0.0)
check("a lethal hit stops at half health", session.monsters[boss], 50.0)
check("only phantoms protect her", acts.guards == {b"0", b"1"} and enemies[boss].immune, True)
acts.gone(b"0")
check("one still protects her", enemies[boss].immune, True)
session.damage(boss, {}, 1000.0)
check("a hit while shielded does no damage", session.monsters[boss], 50.0)
acts.gone(b"1")
check("vulnerable despite other helpers", enemies[boss].immune, False)
check("no second shield", acts.hurt(boss, 0.0), 0.0)
simfight.done()
