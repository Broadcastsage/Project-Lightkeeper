"""The runes, the locks and the choir before Ir Yut (server/deathsingers.py), without the game."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402  (it loads the server's modules in the right order)
import crota  # noqa: E402
import deathsingers  # noqa: E402
import missions  # noqa: E402


def check(name, got, want):
    simfight.check(name, float(got), float(want))


things = missions.script(200607)
if not things:
    print("the level script is missing: nothing to test")
    sys.exit(0)
plan = missions.plan(200607)
gate, *rooms = deathsingers.locks(things)
check("the lock of the Chalice has four chains and its seven doors", (len(gate["chains"]), len(gate["doors"])) == (4, 7), True)
check("there are seven rooms", len(rooms), 7)
check("each has three runes, a door and a Wizard of its own", all(len(room["shots"]) == 3 and room["doors"] for room in rooms) and
      len({room["singer"] for room in rooms}) == 7, True)
songs = [step for step in plan if "song" in step]
check("the song is there once, before Ir Yut", len(songs) == 1 and plan.index(songs[0]) < next(
    at for at, step in enumerate(plan) if step.get("enemies") and step["enemies"][0][0] == crota.WIZARD), True)
crew = songs[0]["song"]
check("seven Knights with runes and the bearers come for it, not in a fight", len(crew[deathsingers.KNIGHT]) == 7 and crew[crota.BEARER] and not any(
    enemy[0] in crew for step in plan for enemy in step.get("enemies", ())), True)
check("Ir Yut still has her two phantoms", any("wards" in step for step in plan), True)
check("the normal form has no song", any("song" in step for step in missions.plan(200603)), False)

fresh, shown = simfight.session(), []  # the step itself begins, as in the game
fresh.dungeon, fresh.position = 200607, (0.0, 0.0, 0.0)
fresh.create_in_space = lambda cls, props, spot, *more: f"{cls} {spot}".encode()
fresh.start_node = lambda kind, quest, text, **more: shown.append(text)
fresh.later = lambda *what: None
fresh.acts.begin(songs[0])
check("the step with the choir begins, with its words", shown[-1:] == [missions.GO], True)
check("and the song with it", type(fresh.acts.duel).__name__ == "Song", True)

session = simfight.session()
session.dungeon, waits, made, props_of, calls = 200607, [], [], {}, []


def create(kind, props, place):
    eid = f"{kind}{len(made)}".encode()
    made.append((kind, eid, props, tuple(place)))
    session.guids[eid] = 0
    return eid


session.create_in_space = create
session.remove_entity = lambda eid: session.guids.pop(eid, None)
session.set_props = lambda eid, props: props_of.setdefault(eid, {}).update(props)
session.later = lambda seconds, step, what: waits.append((seconds, what))
session.entity_call = lambda name, *args, eid=None: calls.append((name, eid))
session.leviathan.buff = lambda eid, number, stacks=1: None
arms, foes, ended = [], {}, []
crota.strikes.arm = lambda *args, **more: arms.append(True) or "kinetic"
crota.strikes.disarm = lambda *args: arms.append(False)
session.enemies.find = foes.get
session.held = lambda: ended.append(True)


def reinforce(group):
    for kind, spot, *_ in group:
        eid = f"enemy{len(foes)}".encode()
        foes[eid] = SimpleNamespace(eid=eid, prefab_id=kind, pos=spot)
        session.guids[eid], session.full[eid], session.monsters[eid] = 0, 100.0, 100.0
        session.helpers.append(eid)


def damage(monster, hit, amount, **more):
    session.monsters[monster] -= song.session.acts.struck(monster, foes[monster], hit, amount)
    if session.monsters[monster] <= 0:
        die(monster)


def die(monster):
    song.gone(foes[monster])


def there(kind):
    return [eid for eid, foe in foes.items() if foe.prefab_id == kind][-1]


session.reinforce, session.damage = reinforce, damage
friend = SimpleNamespace(avatar_id=b"friend", leviathan=session.leviathan, combat=session.combat, damage=damage)  # a second player of the team
acts = session.acts
acts.duel = song = deathsingers.Song(session, crew)
shut = [key for lock in (gate, *rooms) for key in lock["doors"]]
check("all doors are shut", all(key in acts.scene for key in shut), True)


def rune():
    """The Knight dies, he takes the rune and shoots the right one."""
    die(there(deathsingers.KNIGHT))
    eid = song.rune
    song.use(eid, session)
    return eid


eid = rune()
check("he carries the rune, and the lock shows three with his among them", props_of[eid]["carryOwnerID"] == session.avatar_id.decode() and
      len(song.shots) == 3 and list(song.shots.values()).count(song.index) == 1, True)
check("each rune at the lock has a model: else the client does not show it", all(
    props["charid"] == deathsingers.EMPTY for kind, _, props, _ in made if kind == deathsingers.SHOT), True)
wrong = next(thing for thing, index in song.shots.items() if index != song.index)
check("a wrong one does nothing but a sound", acts.hit(wrong, None) and calls[-1] == ("RuneHitFailure", wrong) and len(song.rooms) == 4, True)
session.combat.dead = False
song.dead(friend)
check("another one dies: he keeps the rune", song.holding and len(song.shots) == 3, True)
song.dead(session)
check("he dies: the rune lies there again, and the lock is dark", song.rune is not None and not song.holding and not song.shots, True)
song.use(song.rune, session)
acts.hit(next(thing for thing, index in song.shots.items() if index == song.index), None)
check("the gate is open, and the Chalice there", not any(key in acts.scene for key in (*gate["doors"], *gate["chains"])) and song.cup.eid is not None, True)
check("the rooms are still shut", all(key in acts.scene for room in rooms for key in room["doors"]), True)
for turn in range(deathsingers.ROOMS):
    rune()
    acts.hit(next(thing for thing, index in song.shots.items() if index == song.index), None)
    singer = song.singer
    check("the room is open: a Wizard, whom a shot does not hurt", foes[singer].prefab_id == deathsingers.SINGER and
          acts.struck(singer, foes[singer], {"hit": True}, 50.0) == 0.0, True)
    die(there(crota.BEARER))
    song.use(song.sword, session)
    check("without the light he cannot take the sword", song.own is None, True)
    song.cup.lit = [session]
    song.use(song.sword, session)
    if turn == 1:
        song.dead(session)
        check("he dies with the sword: another bearer comes, the Wizard is still there", song.sword is None and song.singer == singer, True)
        die(there(crota.BEARER))
        song.cup.lit = [session]
        song.use(song.sword, session)
    if turn == 2:
        song.cup.lit.append(friend)
        song.use(song.sword, friend)
        song.strike(singer, {"hit": True}, 2101, friend)
        check("only one of them has the sword, and only his blows count", song.holder is session and session.monsters[singer] == 100.0, True)
        song.dead(friend)
        check("another one dies: the sword stays where it is", song.own is not None and song.cup.lit == [session], True)
    song.strike(singer, {"hit": True}, 2101, session)
    check("a heavy blow takes half of its health", session.monsters[singer], 50.0)
    song.strike(singer, {"hit": True}, 2100, session)
    song.strike(singer, {"hit": True}, 2100, session)
    check("it is dead, and the sword used up", song.singer is None and song.own is None and song.sword is None and not song.cup.lit, True)
check("not over before the third", len(ended), 0)
waits[-1][1]()
check("after the third Wizard it goes on", len(ended), 1)
simfight.done()
