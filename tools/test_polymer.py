"""Run with python -I tools/test_polymer.py [tables]. What the towers of Bulwark Ops drop (docs/bulwark.md), without a client."""
import asyncio
import os
import random
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: dis.py here is not the one of Python
from simfight import check, clock, done, session  # noqa: E402

import bulwark  # noqa: E402
import towers  # noqa: E402


class Enemy:
    immune, way = False, None

    def __init__(self, eid, pos):
        self.eid, self.pos = eid, list(pos)


def game(*chips):
    """A stage with an enemy in front of the towers."""
    s = session()
    s.set_attr = s.set_props = s.entity_call = lambda *args, **kwargs: None
    b = s.bulwark
    b.data, b.gameplay, b.now, b.fight.chips = b"D", 3500101, clock[0], [*chips]
    b.paths = {1: (b"W", [[0.0, 0.0, 0.0], [40.0, 0.0, 0.0]])}
    return s, b


def foe(s, b, eid=b"E", health=1e6, full=1e6, rank="Normal", pos=(5.0, 0.0, 0.0)):
    enemy = Enemy(eid, pos)
    s.monsters[eid], s.full[eid] = health, full
    b.walking[enemy] = towers.Foe(enemy, {"rank": rank, "goldWeight": 1.0}, None)
    return enemy


def tower(b, group, star):
    number = bulwark.table("TowerExternalData")[str(group)]["refIDs"][star - 1]
    one = b.towers[str(group).encode()] = towers.Tower(str(group).encode(), b"C", number, (0.0, 0.0, 0.0))
    return one


def lying(s):
    return sum(item == bulwark.POLYMER for item in s.rewards.ground.values())


def shoot(b, one, enemy, times=1):
    for _ in range(times):
        one.targets = [enemy]
        b.fight.shoot(one, b.now)


async def main():
    # Picking it up is gold, once
    s, b = game()
    b.drop((0.0, 0.0, 0.0), 1)
    uid, before = next(iter(s.rewards.ground)), b.gold
    s.cs_SpaceDrop__PickSceneDrops(s.avatar_id, [uid])
    s.cs_SpaceDrop__PickSceneDrops(s.avatar_id, [uid])
    check("one Polymer", b.gold - before, 20)
    check("it is gone", lying(s), 0)
    b.drop((0.0, 0.0, 0.0), 100)
    check("not more than 40", lying(s), 40)
    b.data = None
    s.cs_SpaceDrop__PickSceneDrops(s.avatar_id, [*s.rewards.ground][:1])
    check("no gold when the stage is over", b.gold - before, 20)

    # Magnetized Clay A20: every third shot slows
    for star, chips, share, shots, want in ((1, (), 1.0, 3, 0), (2, (), 1.0, 2, 0), (2, (), 1.0, 3, 2), (2, ("tdn061",), 1.0, 3, 4),
                                            (2, (), 0.4, 3, 2), (4, (), 0.4, 2, 4), (4, (), 0.6, 2, 0)):
        s, b = game(*chips)
        shoot(b, tower(b, 102, star), foe(s, b, health=1e6 * share), shots)
        check(f"Magnetized Clay {star} {chips} {share} {shots}", lying(s), want)
    s, b = game()
    shoot(b, tower(b, 102, 2), foe(s, b, rank="Boss"), 3)
    check("a boss does not feel Slow", lying(s), 0)

    # Muqam M25: golden bullets
    for star, chips, chance, health, want in ((1, (), 0.0, 1e6, 0), (2, (), 0.0, 1e6, 4), (2, (), 0.5, 1e6, 0), (2, ("tdn069",), 0.0, 1e6, 8),
                                              (2, (), 0.0, 1.0, 4), (4, (), 0.0, 1e6, 4)):
        s, b = game(*chips)
        random.random, kept = (lambda: chance), random.random
        try:
            shoot(b, tower(b, 202, star), foe(s, b, health=health))
        finally:
            random.random = kept
        check(f"Muqam {star} {chips} {chance} {health}", lying(s), want)
    for later, want in ((1.0, 3), (5.0, 0)):
        s, b = game()
        enemy = foe(s, b)
        b.walking[enemy].golden = b.now + towers.GOLDEN
        b.now += later
        b.killed(enemy)
        check(f"dead {later} s after a golden bullet", lying(s), want)

    # Coyote G01
    s, b = game()
    one = tower(b, 302, 2)
    for seconds, want in ((0.0, 0), (29.0, 0), (31.0, 1), (32.0, 1), (62.0, 2)):
        b.now = clock[0] + seconds
        b.fight.tick(b.now)
        check(f"Coyote after {seconds} s", lying(s), want)
    check("in its reach", bulwark.math.dist(b.spot(one), one.place) < one.reach, True)
    for star, want in ((3, 0), (4, 1)):
        s, b = game()
        shoot(b, tower(b, 302, star), foe(s, b))
        check(f"Coyote {star}, Gravitational Field", lying(s), want)


    # An enemy that sees the player goes on to the base
    s, b = game()
    s.remove_entity = lambda eid: None
    s.space_id, s.position, s.arrived = "S", (0.0, 0.0, 0.0), True
    b.coming = [(b.now, bulwark.kind(3500101, {"rank": "Normal", "raceIndex": 1}), None, None, 1)]
    b.spawn(b.now)
    enemy = next(iter(b.walking))
    enemy.sees, enemy.sure, health = 0xFF, 0.0, b.health
    for _ in range(30):
        clock[0] += 0.1
        s.enemies.tick()
        b.arrive()
    check("it still walks", len(b.walking), 1)
    check("and has come closer", enemy.pos[0] > 10.0, True)


asyncio.run(main())
done()
