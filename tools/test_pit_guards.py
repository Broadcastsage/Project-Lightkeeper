"""The Pit: run the guard phase without a client. Requires the prepared JSS2 level."""
import os
import sys
from types import SimpleNamespace

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from simfight import check, clock, done, session
import strikes

s = session()
run = s.strikes
run.gameplay, run.course = 300301, strikes.COURSES[300301]
run.level = strikes.level(run.course["script"])
s.arrived, run.step, run.since = True, -1, clock[0]
alive, links = {}, set()


def spawn(name, prefab, count):
    check("level placement", len(run.level.position(name)), 3)
    check("one guard", (prefab, count) == (strikes.GUARD, 1), True)
    alive[name] = SimpleNamespace(eid=name.encode(), prefab_id=prefab, immune=False)


def advance(seconds):
    clock[0] += seconds
    run.tick(clock[0])


# Keep the scheduler, protection updates and death conditions. Stand in for rendering and movement.
def link(name):
    check("link exists in the level", name in run.level.keys, True)
    links.add(name)


run.play = run.make = lambda *args: None
run.link = link
run.gone = lambda *names: links.difference_update(names)
s.enemies.alive = lambda names: [alive[name] for name in names if name in alive]
enemy = SimpleNamespace(eid=b"boss", prefab_id=strikes.BOSS, immune=False)
s.monsters[enemy.eid], s.full[enemy.eid] = 30, 100
run.come = lambda *args: alive.update(boss=enemy)
boss = run.boss = strikes.Boss(run, "boss", strikes.BOSS)
del alive["boss"]
run.come = spawn
run.smash = lambda: None
boss.does = lambda *args: 0.1
boss.plan = boss.fight()
for _ in range(20):
    advance(5)
    if any(event[1] == "guarded" for event in run.events):
        break
inner = tuple(f"内圈连线魔眼{i}" for i in range(1, 4))
check("boss protected before spawns", enemy.immune, True)
check("pending spawns keep the phase open", run.dead(inner), False)
advance(4.1)
check("three protected guards", sum(e.immune for e in alive.values()), 3)
advance(3)
check("six guards", len(alive), 6)
check("six links", len(links), 6)
for i in (2, 3, 1):
    del alive[f"外圈连线魔眼{i}"]
    advance(0.1)
    check("only the corresponding guard is vulnerable",
          [name for name in inner if name in alive and not alive[name].immune] == [inner[i - 1]], True)
    check("inner guard still holds the phase", run.dead(inner), False)
    check("boss still protected", enemy.immune, True)
    del alive[inner[i - 1]]
    advance(0.1)
check("all inner guards defeated", run.dead(inner), True)
check("no stale links", len(links), 0)
advance(0.6)
check("boss vulnerable after the last guard", enemy.immune, False)
done()
