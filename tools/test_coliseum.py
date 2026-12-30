"""The last fight of the strike "Coliseum" (server/coliseum.py): python -I tools/test_coliseum.py [TABLES]
It needs runtime/levels, too."""
import os
import sys
import types
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import coliseum  # noqa: E402
import missions  # noqa: E402
import walker  # noqa: E402

DUNGEON, BEAST, TAMER = 998501, "Strike5_Cabal_WarBeast_Default_Boss", "Strike5_Cabal_Centurion_Bolter_Boss"
if not missions.script(DUNGEON):
    sys.exit("No level script Strike5 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


def arena():
    """Somebody in the arena. Enemies are only their names and their health."""
    session = simfight.session()
    session.dungeon, session.said, session.timers, session.made, session.spots = DUNGEON, [], [], {}, []
    story = missions.plan(DUNGEON)
    session.step = len(story) - 1

    def enter(group):
        found = []
        for prefab, *_ in group:
            eid = f"{len(session.made):016d}".encode()
            session.made[eid] = types.SimpleNamespace(eid=eid, prefab_id=prefab, dazed=0.0, walker=None, strike=["a blow"])
            session.monsters[eid] = session.full[eid] = 100.0
            found.append(eid)
        return found
    session.enter, session.say = enter, session.said.append
    session.later = lambda wait, step, what: session.timers.append((wait, what))
    session.create_in_space = lambda kind, *rest: session.guids.setdefault(f"thing{len(session.guids):011d}".encode(), 1) and list(session.guids)[-1]
    session.set_attr = lambda eid, path, value=None, *rest: session.spots.append((path[1], value)) if path[0] == "WeakSpot_weakSpotData" else None
    session.enemies.find, session.enemies.stop = session.made.get, lambda *args: None
    session.fight, session.helpers = enter(story[-1]["enemies"]), []
    session.acts.bar = lambda boss: None
    session.acts.step = story[-1]
    for key, state in story[-2]["sets"]:
        session.acts.set(key, state)
    session.acts.arena = coliseum.Arena(session, session.acts)
    return session, session.acts.arena


def hit(session, eid, amount, part=None):
    enemy = session.made[eid]
    amount = session.acts.struck(eid, enemy, {coliseum.combat.KEY_HIT_PART: part}, amount)
    session.monsters[eid] = session.acts.hurt(eid, max(0.0, session.monsters[eid] - amount))
    if session.monsters[eid] <= 0:
        session.acts.gone(eid)


def kinds(session, word):
    return sum(word in session.made[eid].prefab_id and session.monsters[eid] > 0 for eid in session.helpers)


def clear(session, left=0):
    for eid in [eid for eid in session.helpers if session.monsters[eid] > 0][left:]:
        hit(session, eid, 1000.0)


plan = missions.plan(DUNGEON)
check("the bosses are only in the last fight", sum(boss in str(step) for step in plan for boss in (BEAST, TAMER)), 1)
check("nobody of the terraces has to be shot before", sum("Legionary" in str(step) and step["enemies"][0][1][0] > 1100 for step in plan if "fight" in step), 0)
session, fight = arena()
beast = fight.beast
check("the beast begins alone", len(session.fight), 1)
check("nine on the terraces", len(session.helpers), 9)
hit(session, beast, 49.0)
check("still alone", len(session.fight), 1)
hit(session, beast, 1.0)
check("the tamer joins", len(session.fight), 2)
check("which is said", session.said.count(coliseum.JOINS), 1)
check("no more people while there are enough", len(session.helpers), 9)
clear(session, coliseum.FEW)
check("the second phase", len(session.helpers), 18)
clear(session)
hit(session, beast, 30.0)
check("not yet", len(session.helpers), 18)
hit(session, fight.tamer, 50.0)
check("beasts in the third phase", kinds(session, "WarBeast"), 10)
clear(session, coliseum.FEW)
check("then the terraces", len(session.helpers), 18 + 10 + 8)
clear(session)
check("and those who take their place", len(session.helpers), 18 + 10 + 8 + 6)
clear(session)
check("then nobody", len(session.helpers), 42)
hit(session, beast, 1000.0)
check("the beast falls", session.said.count(coliseum.BEAST_FALLS), 1)
check("that is not the end", session.said.count(coliseum.ENDS), 0)
hit(session, fight.tamer, 1000.0)
check("the tamer falls", session.said.count(coliseum.TAMER_FALLS) + session.said.count(coliseum.ENDS), 2)
# killed with one blow: the tamer comes all the same, and the fight goes on
session, fight = arena()
hit(session, fight.beast, 1000.0)
check("the tamer comes when the beast is dead at once", session.monsters.get(fight.tamer, 0) > 0, True)
# The cage and the traps share the same scene.
session, fight = arena()
cage = session.acts.scene[fight.names[coliseum.CAGE]]
before = len(session.timers)
session.cs_ReqEntityEnterClientRadar(cage, fight.beast)
check("the cage is not a trap", fight.held, False)
check("no trap timers for the cage", len(session.timers), before)
for name, key in fight.names.items():
    if coliseum.TRAP.match(name):
        other, arena_fight = arena()
        check("trap type in the level", arena_fight.things[key]["Type"] == "CabalTrap", True)
        other.cs_ReqEntityEnterClientRadar(other.acts.scene[key], arena_fight.beast)
        check("each arena trap catches the beast", arena_fight.held, True)

# traps
session, fight = arena()
beast, traps = fight.beast, [eid for key, eid in session.acts.scene.items() if key != fight.names[coliseum.CAGE]]
leg = "Strike5Boss_WeakSpot_Leg_LB"
check("three traps", len(traps), 3)
check("the usual one is not", all(name.startswith("Strike5Boss") for name in session.acts.closed(beast)), True)
check("the legs are shut", leg in session.acts.closed(beast), True)
hit(session, beast, 10.0, leg)
check("a hit there is like any other", session.monsters[beast], 90)
session.cs_ReqEntityEnterClientRadar(traps[0], session.helpers[0].decode())
check("nobody else is caught", fight.held, False)
session.timers.clear()
session.cs_ReqEntityEnterClientRadar(traps[0], beast.decode())
check("the beast is", fight.held and session.made[beast].dazed > 0, True)
check("and does not strike any more", len(session.made[beast].strike), 0)
check("which is said", session.said.count(coliseum.TRAPPED), 1)
check("five weak spots", session.spots.count((leg, walker.OPEN)) + len(session.spots), 6)
check("open", len(session.acts.closed(beast)), 0)
session.cs_ReqEntityEnterClientRadar(traps[1], beast.decode())
check("one trap at a time", session.said.count(coliseum.TRAPPED), 1)
hit(session, beast, 10.0, leg)
check("twice as much", session.monsters[beast], 70)
hit(session, beast, 5.0, leg)
check("the leg breaks", leg in session.acts.closed(beast), True)
hit(session, beast, 5.0, leg)
check("and is none any more", session.monsters[beast], 55)
wait, free = session.timers[0]
free()
check("free again", fight.held or session.made[beast].dazed, 0)
check("all shut", len(session.acts.closed(beast)), 5)
session.cs_ReqEntityEnterClientRadar(traps[0], beast.decode())
check("a closed trap holds nobody", fight.held, False)
session.timers[1][1]()
session.cs_ReqEntityEnterClientRadar(traps[0], beast.decode())
check("later it does", fight.held, True)
session.monsters[beast] = 0.0
session.timers[-2][1]()
check("a dead beast does not wake up", fight.held, False)
simfight.done()
