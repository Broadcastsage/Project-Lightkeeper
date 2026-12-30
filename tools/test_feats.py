"""Skills of artifacts, and talents, in simulated fights: python -I tools/test_feats.py

Needs your own runtime/tables, see simfight.py."""
import math
import re
import types
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: dis.py here is not the one of Python
import simfight  # noqa: E402
from simfight import check, clock, combat, done  # noqa: E402
import artifacts  # noqa: E402
import feats  # noqa: E402
import abilities  # noqa: E402
import relics  # noqa: E402
import talents  # noqa: E402

P = combat.table('SkillLiteParamData')


def session(skill=None, level=5):
    """A player who wears one artifact with this skill, or none."""
    s = simfight.session()
    if skill:
        kinds = combat.table('ArtifactModuleLaunchData')
        num = next((k for k, v in kinds.items() if v['skillID'] == skill))
        need = combat.table('ArtifactS4LevelUpData')['60'][str(level)]['value']
        s.avatar['artifacts'] = {'A': {'id': int(num), 'level': 60, 'enLevel': 0, 'enExp': 0, 'randAttr': {'101': need}, 'fixAttr': {}}}
        s.artifacts.places = lambda role: {'1': 'A'}
    s.combat.props()
    return s


def n(skill, name, lv=5):
    """A number of a skill at a level."""
    v = P[f'Artifact_Att_{skill}_{name}']
    return v.get(f'PVEVal_{lv}', v['PVEVal'])


M = b'M' * 16
prefabs = combat.table('BasePrefab/MonsterPrefab')
common = next((k for k, v in prefabs.items() if v.get('numericTier', 1) == 1))
elite = next((k for k, v in prefabs.items() if v.get('numericTier', 1) == 3))
bullets = combat.table('BulletData')
gun = next((k for k, v in combat.table('WeaponData').items() if combat.weapon(k)[1].get('maxHitDamageMonster',
    0) > 5 and combat.weapon(k)[1].get('hitRatio', 1) > 1))


def arm(s, away=10.0, prefab=common):
    e = types.SimpleNamespace(eid=M, prefab_id=prefab, pos=(away, 0.0, 0.0), walker=None, immune=False, bursts=False, parts=[], session=s)
    s.enemies.find = lambda eid: e if eid == M else None
    s.monsters[M] = s.full[M] = 1000000000.0
    s.places[M] = [away, 0.0, 0.0]
    s.weapons = {'W': {'weaponID': gun, 'level': 60, 'enhanceLevel': 0}}
    s.ammo = {'kinetic': ['W', gun, 10, 100]}
    s.slot = 'kinetic'
    return e


def dealt(s, grenade=False, away=10.0, do=None):
    """Damage that really reaches the enemy through Prologue.shoot."""
    arm(s, away)
    if do:
        do(s)
    before = s.monsters[M]
    s.shoot(M, {combat.KEY_HIT_POS: [away, 1.0, 0.0]}, grenade)
    return before - s.monsters[M]


def air(s):
    s.landed = False


def walk(s):
    s.landed = True
    s.feats.tick(clock[0])
    s.position = (1.0, 0.0, 0.0)
    s.feats.tick(clock[0])


def stand(s):
    s.landed = True
    s.feats.moved = -math.inf


def gun_ratio(name, skill, want, level=5, do=stand, grenade=False, away=10.0):
    a, b = (session(skill, level), session())
    check(name, dealt(a, grenade, away, do) / dealt(b, grenade, away, do), want, 1e-05)


# weapons, each level, and each condition the other way round
for lv in (1, 3, 5):
    gun_ratio(f'1562 standing lv{lv}', 1562, 1 + n(1562, 'ratio_1', lv), lv)
gun_ratio('1562 while moving: nothing', 1562, 1, do=walk)
gun_ratio('1562 in the air: nothing', 1562, 1, do=air)
gun_ratio('1567 moving', 1567, 1 + n(1567, 'ratio'), do=walk)
gun_ratio('1567 standing: nothing', 1567, 1)
gun_ratio('1559 airborne', 1559, 1 + n(1559, 'ratio'), do=air)
gun_ratio('1564 airborne gun', 1564, 1 + n(1564, 'ratio_2'), do=air)
gun_ratio('1565 is not for guns', 1565, 1, do=walk)
gun_ratio('1671 at 10 m', 1671, 1)
gun_ratio('1671 at 25 m', 1671, 1 + n(1671, 'ratio_1'), away=25.0)
gun_ratio('1671 at 35 m', 1671, 1 + n(1671, 'ratio_2'), away=35.0)
gun_ratio('1664 body', 1664, 1 + n(1664, 'ratio_2'))
s = session(1664)
arm(s)
stand(s)
check('1664 precise', s.feats.gun(True, False, 10), 1 - n(1664, 'ratio_1'))
check('1664 blast: nothing', s.feats.gun(False, True, 10), 1)
s = session(1943)
arm(s)
stand(s)
check('1943 blast', s.feats.gun(False, True, 10), 1 + n(1943, 'ratio_1'))
check('1943 bullet: nothing', s.feats.gun(False, False, 10), 1)


def lost(s):
    s.combat.life['hp'] = 0.45 * s.combat.full['hp']


gun_ratio('1618 at 45 % health', 1618, 1 + 5 * n(1618, 'ratio_2'), do=lambda s: (stand(s), lost(s)))
# abilities
for sk, do, want in ((1565, walk, 1 + n(1565, 'ratio')), (1565, stand, 1), (1567, walk, 1 + n(1567, 'ratio')), (1564, air, 1), (1671,
    stand, 1)):
    a, b = (session(sk), session())
    do(a)
    do(b)
    check(f'{sk} ability {do.__name__}', a.combat.skilled('activeSkill_1') / b.combat.skilled('activeSkill_1'), want)
# cast -> 10 s
s = session(1672)
arm(s)
stand(s)
check('1672 before', s.feats.gun(False, False, 10), 1)
s.feats.cast('activeSkill_3')
check('1672 melee: nothing', s.feats.gun(False, False, 10), 1)
s.feats.cast('activeSkill_1')
check('1672 after a cast', s.feats.gun(False, False, 10), 1 + n(1672, 'ratio'))
clock[0] += 9.9
check('1672 9.9 s', s.feats.gun(False, False, 10), 1 + n(1672, 'ratio'))
clock[0] += 0.2
check('1672 10.1 s', s.feats.gun(False, False, 10), 1)
# hits taken, through Combat.wound


def lost_to(s, do=stand, away=10.0):
    e = arm(s, away)
    do(s)
    s.reads = 0
    s.combat.hurt = -math.inf
    s.combat.life = dict(s.combat.full)
    s.combat.life['shield'] = 0.0
    hp = s.combat.life['hp']
    s.combat.wound(e, 100.0, 1)
    return hp - s.combat.life['hp']


for sk, do, want in ((1615, stand, 1 - n(1615, 'ratio')), (1615, walk, 1), (1617, air, 1 - n(1617, 'ratio')), (1677, walk, 1 - n(1677,
    'ratio')), (1562, stand, 1 - n(1562, 'ratio_2')), (1593, stand, 1 - n(1593, 'ratio_2'))):
    check(f'{sk} hit taken {do.__name__}', lost_to(session(sk), do) / lost_to(session(), do), want, 1e-05)
s = session(1682)
s.weapons = {}
arm(s)
s.cs_Weapon__OnReloadEnd(b'', 'kinetic')
check('1682 after a reload', s.feats.guard, 1 - n(1682, 'ratio'))
clock[0] += 3.1
check('1682 later', s.feats.guard, 1)
# health and shield
b = session().combat.full
for sk, h, sh in ((1556, 1 - n(1556, 'ratio_1'), 1 + n(1556, 'ratio_2')), (1597, 1 + n(1597, 'ratio_2'), 1 - n(1597, 'ratio_1')), (1593,
    1 - n(1593, 'ratio_1'), 1)):
    f = session(sk).combat.full
    check(f'{sk} health', f['hp'] / b['hp'], h)
    check(f'{sk} shield', f['shield'] / b['shield'], sh)
# taken off again
s = session(1556)
s.artifacts.places = lambda role: {}
s.combat.grow()
check('1556 taken off', s.combat.full['hp'], b['hp'])
check('1556 shield is capped', s.combat.life['shield'] <= s.combat.full['shield'], 1)
# kills with an ability


def heal_after(sk, prefab, how, place='activeSkill_1'):
    s = session(sk)
    e = arm(s, prefab=prefab)
    s.abilities.place = lambda k: place
    s.combat.life['hp'] = 100.0
    s.feats.killed(e, how)
    return (s.combat.life['hp'] - 100) / s.combat.full['hp']


check('1573 common', heal_after(1573, common, 5), n(1573, 'ratio_1'))
check('1573 elite', heal_after(1573, elite, 5), n(1573, 'ratio_2'))
check('1573 with a gun', heal_after(1573, elite, gun), 0)
check('1573 a burn or perk', heal_after(1573, elite, None), 0)
# low health; levels of attributes go to 10
for sk, least, share in ((1390, 0.5, 'ratio_2'), (1537, 0.3, 'ratio_2')):
    s = session()
    s.feats.levels[sk] = 10
    full = s.combat.full['hp']
    s.combat.life['hp'] = (least + 0.01) * full
    s.feats.hurt()
    check(f'{sk} above', s.combat.life['hp'] / full, least + 0.01)
    s.combat.life['hp'] = low = (least - 0.1) * full
    s.feats.hurt()
    ticks = 0
    if sk == 1537:
        for _ in range(100):
            clock[0] += 0.1
            s.feats.tick(clock[0])
        check('1537 six parts', (s.combat.life['hp'] - low) / full, 6 * n(sk, share, 10))
    else:
        check('1390 heals', (s.combat.life['hp'] - low) / full, n(sk, share, 10))
    s.combat.life['hp'] = low
    s.feats.hurt()
    for _ in range(70):
        clock[0] += 0.1
        s.feats.tick(clock[0])
    check(f'{sk} not again so soon', s.combat.life['hp'], low)
    clock[0] += 41
    s.feats.hurt()
    for _ in range(70):
        clock[0] += 0.1
        s.feats.tick(clock[0])
    check(f'{sk} again later', s.combat.life['hp'] > low, 1)
s = session(1615)
s.bulwark.data = b'x'
stand(s)
check('Bulwark Ops: nothing', s.feats.guard, 1)
s = session()
stand(s)
check('no artifacts: gun', s.feats.gun(False, False, 40), 1)
check('no artifacts: guard', s.feats.guard, 1)
check('no artifacts: skill', s.feats.skill(), 1)
# a suit alone (two artifacts: level 1), and the higher level of both
s = session(1671)
artifacts.suits, old = (lambda worn: {1671: 1, 1562: 1}, artifacts.suits)
s.combat.grow()
check('suit and artifact: the higher', s.feats.levels[1671], 5)
check('suit alone', s.feats.levels[1562], 1)
artifacts.suits = old
# death ends what was running, and wound() calls hurt() itself
s = session(1672)
arm(s)
s.feats.cast('activeSkill_1')
s.feats.died()
stand(s)
check('death ends it', s.feats.gun(False, False, 10), 1)
s = session()
s.feats.levels[1390] = 10
e = arm(s, 20.0)
stand(s)
s.reads = 0
s.combat.hurt = -math.inf
s.combat.life = {'hp': 0.51 * s.combat.full['hp'], 'shield': 0.0}
hp = s.combat.life['hp']
s.combat.wound(e, 40.0, 1)
check('wound() sets 1390 off', 1390 in s.feats.again, 1)
# ---- those whose English texts say what sets them off ----


def has(sk, **life):
    s = session()
    s.feats.levels[sk] = 5
    arm(s)
    stand(s)
    s.combat.life = {**s.combat.full, **life}
    return s


def shot(s, slot='kinetic'):
    s.slot = slot
    return s.feats.gun(False, False, 10)


def beat(s, seconds):
    for _ in range(round(seconds * 10)):
        clock[0] += 0.1
        s.feats.tick(clock[0])


def share_of(s, do):
    before = s.combat.life['hp'] = 100.0
    do()
    return (s.combat.life['hp'] - before) / s.combat.full['hp']


# after an ability
for sk, places, last in ((1540, feats.ABILITIES, n(1540, 'duration')), (1563, feats.SIGNATURE, n(1563, 'duration')), (1575, feats.ABILITIES, 10),
                         (1584, ('superAbility',), n(1584, 'duration'))):
    for place in ('activeSkill_1', 'activeSkill_2', 'activeSkill_3', 'superAbility'):
        s = has(sk)
        s.feats.cast(place)
        want = 1 + n(sk, 'ratio') * (place in places)
        check(f'{sk} weapons after {place}', shot(s), want)
        check(f'{sk} abilities after {place}', s.feats.skill(), want if sk in feats.CAST_ALL else 1)
        clock[0] += last + 0.1
        check(f'{sk} over after {place}', shot(s), 1)
s = has(1563)
air(s)
s.feats.cast('activeSkill_1')
stand(s)
check('1563 cast in the air: nothing', shot(s), 1)
s = has(1571)
check('1571 heals', share_of(s, lambda: s.feats.cast('superAbility')), n(1571, 'ratio'))
check('1571 not at once again', share_of(s, lambda: s.feats.cast('activeSkill_1')), 0)
clock[0] += n(1571, 'cd') + 0.1
check('1571 later', share_of(s, lambda: s.feats.cast('activeSkill_1')), n(1571, 'ratio'))
for casts, stacks in ((1, 1), (3, 3), (5, 3)):
    s = has(1572)
    for _ in range(casts):
        s.feats.cast('activeSkill_1')
    check(f'1572 after {casts}', share_of(s, lambda: beat(s, 8)), stacks * int(n(1572, 'duration')) * n(1572, 'ratio'))
# after a reload
for slot in ('kinetic', 'energy'):
    s = has(1541)
    s.feats.reloaded(slot)
    check(f'1541 {slot} reloaded, primary', shot(s), 1 + n(1541, 'ratio') * (slot == 'kinetic'))
    check(f'1541 {slot} reloaded, power', shot(s, 'energy'), 1)
# with and without a shield
for sk, name in ((1526, 'ratio'), (1529, 'ratio')):
    check(f'{sk} with a shield', has(sk).feats.guard, 1)
    check(f'{sk} without', has(sk, shield=0.0).feats.guard, 1 - n(sk, name))
check('1601 with a shield', shot(has(1601)), 1)
check('1601 without', shot(has(1601, shield=0.0)), 1 + n(1601, 'ratio_1'))
check('1608 with a shield', shot(has(1608)), 1 + n(1608, 'ratio'))
check('1608 without', shot(has(1608, shield=0.0)), 1)
check('1608 not for abilities', has(1608).feats.skill(), 1)
# two weapons with the same element
weapons = combat.table('WeaponData')
arcs, solars = ([k for k, v in weapons.items() if v.get('elementType') == element] for element in (1, 2))
for pair, want in (((arcs[0], arcs[1]), 1 + n(1665, 'ratio')), ((arcs[0], solars[0]), 1)):
    s = has(1665)
    s.ammo = {slot: ['W', one, 10, 100] for slot, one in zip(('kinetic', 'energy'), pair)}
    check(f'1665 {pair}', shot(s), want)
# kills
for sk, how, doing in ((1548, air, stand), (1620, walk, stand)):
    s = has(sk)
    how(s)
    e = s.enemies.find(M)
    check(f'{sk}', share_of(s, lambda: s.feats.killed(e, gun)), n(sk, 'ratio'))
    doing(s)
    check(f'{sk} standing: nothing', share_of(s, lambda: s.feats.killed(e, gun)), 0)
for sk, one, other in ((1582, arcs[0], solars[0]), (1578, solars[0], arcs[0])):
    s = has(sk)
    e = s.enemies.find(M)
    check(f'{sk} another element', share_of(s, lambda: s.feats.killed(e, other)), 0)
    check(f'{sk}', share_of(s, lambda: s.feats.killed(e, one)), n(sk, 'ratio'))
    check(f'{sk} not at once again', share_of(s, lambda: s.feats.killed(e, one)), 0)
# hits taken
check('1622 near', has(1622).feats.through(15.0), 1 - n(1622, 'triggerCount'))
check('1622 far', has(1622).feats.through(15.1), 1)
s = has(1390, hp=100.0)
s.feats.hurt(15.0)
check('1390 near: nothing', s.combat.life['hp'], 100)
s.feats.hurt(15.1)
check('1390 far', s.combat.life['hp'] > 100, 1)
s = has(1663)
check('1663 far: nothing', share_of(s, lambda: (s.feats.hurt(20.0), beat(s, 8))), 0)
check('1663 near', share_of(s, lambda: (s.feats.hurt(5.0), beat(s, 8))), int(n(1663, 'duration')) * n(1663, 'ratio'))
check('1663 not at once again', share_of(s, lambda: (s.feats.hurt(5.0), beat(s, 6))), 0)
s = has(1604)
for _ in range(25):
    s.feats.hurt()
check('1604 at most 20', s.feats.guard, max(feats.LEAST, 1 - 20 * n(1604, 'ratio')))
beat(s, 5.5)
check('1604 one less a second', s.feats.armor, 15)
beat(s, 20)
check('1604 all gone', s.feats.guard, 1)
s = has(1621)
beat(s, 0.1)
check('1621 standing', share_of(s, lambda: beat(s, 5)), 5 * n(1621, 'ratio'), 1.01 * n(1621, 'ratio'))
air(s)
check('1621 in the air', share_of(s, lambda: beat(s, 5)), 0)
s = has(1572)
s.feats.cast('activeSkill_1')
s.feats.learn()
check('taken off: no more healing', len(s.feats.healing), 0)
# those that wait for hits
s = has(1576)
s.feats.cast('activeSkill_1')
check('1576 the first', s.feats.skill('activeSkill_1'), 1)
s.feats.cast('activeSkill_2')
check('1576 the next', s.feats.skill('activeSkill_2'), 1 + n(1576, 'ratio'))
check('1576 not the Super', s.feats.skill('superAbility'), 1)
s.feats.cast('activeSkill_1')
check('1576 not from one that had it', s.feats.skill('activeSkill_1'), 1)
clock[0] += 6.1
s.feats.cast('activeSkill_2')
check('1576 too late', s.feats.skill('activeSkill_2'), 1)
s = has(1583)
for want in (0, 1, 1):
    s.feats.cast('activeSkill_1')
    check('1583', s.feats.skill('activeSkill_1'), 1 + want * n(1583, 'ratio'))
clock[0] += n(1583, 'duration') + 0.1
s.feats.cast('activeSkill_1')
check('1583 too late', s.feats.skill('activeSkill_1'), 1)
s = has(1634)
for _ in range(15):
    s.feats.dealt(M, 1.0, False, gun, 30.0)
check('1634 at most 10', s.feats.guard, max(feats.LEAST, 1 - 10 * n(1634, 'ratio')))
clock[0] += 3.1
check('1634 over', s.feats.guard, 1)
s = has(1673)
s.feats.dealt(M, 1.0, False, gun, 20.0)
check('1673 far', s.feats.skill('activeSkill_1'), 1)
for _ in range(9):
    s.feats.dealt(M, 1.0, False, gun, 10.0)
check('1673 near', s.feats.skill('activeSkill_1'), 1 + round(n(1673, 'buffLayer')) * n(1673, 'ratio'))
s = has(1965)
s.feats.dealt(M, 1.0, False, gun, 10.0)
check('1965 a body shot', s.feats.through(5.0), 1)
s.feats.dealt(M, 1.0, True, gun, 10.0)
check('1965 near', s.feats.through(5.0), 1 - n(1965, 'ratio'))
check('1965 far', s.feats.through(16.0), 1)
s = has(1574)
s.abilities.place = lambda k: 'activeSkill_1' if k == 5 else 'superAbility'
full = s.combat.full['hp']
check('1574 signature', share_of(s, lambda: s.feats.dealt(M, 50.0, False, 5, 10.0)) * full, 50 * n(1574, 'ratio'))
check('1574 Super', share_of(s, lambda: s.feats.dealt(M, 50.0, False, 6, 10.0)), 0)
check('1574 weapon', share_of(s, lambda: s.feats.dealt(M, 50.0, False, gun, 10.0)), 0)
s = has(1637)
times = round(n(1637, 'triggerCount'))
check('1637 the first ones', share_of(s, lambda: [s.feats.dealt(M, 50.0, False, gun, 10.0) for _ in range(times)]), 0)
check('1637 then each', share_of(s, lambda: s.feats.dealt(M, 50.0, False, gun, 10.0)) * full, 50 * n(1637, 'ratio'))
check('1637 another enemy', share_of(s, lambda: s.feats.dealt(b'N' * 16, 50.0, False, gun, 10.0)), 0)
s = has(1662)
times = round(n(1662, 'triggerCount'))
for hits, want in ((times - 1, 1), (times, 1 + n(1662, 'ratio')), (0, 1)):
    s.slot = 'kinetic'
    for _ in range(hits):
        s.feats.dealt(M, 1.0, False, gun, 10.0)
    s.feats.reloaded('kinetic')
    check(f'1662 after {hits} hits', shot(s), want)
    check(f'1662 the other weapon after {hits}', shot(s, 'energy'), 1)
check('1674 precise, standing', has(1674).feats.gun(True, False, 10), 1 + n(1674, 'ratio'))
check('1674 body', has(1674).feats.gun(False, False, 10), 1)
s = has(1674)
walk(s)
check('1674 precise, moving', s.feats.gun(True, False, 10), 1)
check('1675 a small hit', has(1675).feats.cushion(n(1675, 'ratio_1')), 1)
check('1675 a big one', has(1675).feats.cushion(n(1675, 'ratio_1') + 0.01), 1 - n(1675, 'ratio_3'))
s = has(1520)
check('1520 healthy: hits', s.feats.guard, 1 - n(1520, 'ratio_1'))
check('1520 healthy: healing', s.feats.healing_received, -n(1520, 'ratio_3'))
s.combat.life['hp'] = 0.9 * n(1520, 'ratio_2') * s.combat.full['hp']
check('1520 hurt: hits', s.feats.guard, 1)
check('1520 hurt: healing', s.feats.healing_received, 0)
s = has(1595)
check('1595', share_of(s, lambda: s.combat.heal(10.0)) * full, 10 * (1 + n(1595, 'ratio_1')))
# the same through a real shot
s = has(1637)
s.feats.row = M, 99
s.position = (0.0, 0.0, 0.0)
s.combat.life['hp'] = 100.0
s.shoot(M, {combat.KEY_HIT_POS: [10.0, 1.0, 0.0]}, False)
check('1637 through shoot()', s.combat.life['hp'] > 100, 1)
# every number that the code asks for is in the table
src = open(os.path.join(simfight.SERVER, 'feats.py'), encoding='utf8').read()
used = set(re.findall('number\\((\\d{4}), "(\\w+)"', src)) | {(str(k), v[1]) for d in (feats.STRONGER, feats.GUNS, feats.SKILLS,
    feats.WEAKER) for k, v in d.items()} | {(str(k), v) for d in (feats.HEALTH_NUMBER, feats.SHIELD_NUMBER) for k, v in d.items()}
used |= {(str(k), 'ratio') for d in (feats.CAST, feats.KILLS, feats.ELEMENTS) for k in d} | {(str(k), v) for k, v in feats.BROKEN.items()}
used |= {(str(k), 'duration') for k, (_, last) in feats.CAST.items() if not last} | {(str(k), 'cd') for k in feats.ELEMENTS}
used |= {('1571', 'cd'), ('1572', 'duration'), ('1663', 'duration'), ('1541', 'ratio'), ('1541', 'duration'), ('1682', 'duration'), ('1682', 'ratio')}
used |= {(str(k), x) for k in (1390, 1537) for x in ('ratio_1', 'ratio_2', 'cd')}
check('numbers missing in the table', sum((f'Artifact_Att_{a}_{b}' not in P for a, b in used)), 0)
# Codex's review: into Bulwark Ops and out again, by its own begin() and leave(), and Combat.tick
for sk in (1556, 1597, 1593):
    for share in (1.0, 0.4):
        s = session(sk)
        plain = session().combat.full
        own = dict(s.combat.full)
        sent = []
        s.set_props = lambda eid, p: sent.append(p)
        s.arrived = True
        s.combat.depth = -math.inf
        s.reads = 0
        s.combat.life = {k: share * v for k, v in own.items()}
        s.combat.hurt = clock[0]
        s.bulwark.begin(b'D' * 16)
        s.combat.tick(clock[0])
        check(f'{sk} at {share}: in, health', s.combat.full['hp'], plain['hp'])
        check(f'{sk} at {share}: in, shield', s.combat.full['shield'], plain['shield'])
        check(f'{sk} at {share}: in, same share', s.combat.life['hp'] / s.combat.full['hp'], share, 0.001)
        check(f'{sk} at {share}: the client knows', sent[0]['finalValue']['maxHP'], plain['hp'])
        count = len(sent)
        s.combat.tick(clock[0])
        check(f'{sk} at {share}: only once', sum(('finalValue' in p for p in sent)), 1)
        s.bulwark.leave()
        s.combat.tick(clock[0])
        check(f'{sk} at {share}: out, health', s.combat.full['hp'], own['hp'])
        check(f'{sk} at {share}: out, shield', s.combat.full['shield'], own['shield'])
        check(f'{sk} at {share}: out, same share', s.combat.life['shield'] / s.combat.full['shield'], share, 0.001)
size = combat.magazine(gun)[0]
for name, left, reserve, want in (('full magazine', size, 100, 1), ('no reserve', 0, 0, 1), ('real reload', 0, 100, 1 - n(1682, 'ratio'))):
    s = session(1682)
    arm(s)
    s.weapons = {}
    s.ammo['kinetic'] = ['W', gun, left, reserve]
    s.cs_Weapon__OnReloadEnd(b'', 'kinetic')
    check('1682 ' + name, s.feats.guard, want)
# ---- talents ----


def hero(role, *unlocked):
    s = session()
    s.characters.role = role
    s.artifacts.places = lambda r: {}
    s.avatar['roles'] = {role: {'reliquaryData': {'levelData': {str(60 + t): 1 for t in unlocked}}}}
    s.relics.levels = {role: {**{p: int(p in relics.AT_FIRST) for p in relics.FIELDS}, **{60 + t: 1 for t in unlocked}}}
    s.combat.grow()
    return s


val = lambda k: P[k]['PVEVal'] if isinstance(k, str) else k
places = (talents.ONE, talents.TWO, talents.SUPER)
for role, rows in talents.STRONGER.items():
    for t, where, name in rows:
        a, b, other = (hero(role, t), hero(role), hero(role, *[x for x in range(1, 7) if x != t]))
        for pl in places:
            check(f'{role} talent {t} on {pl}', a.combat.skilled(pl) / b.combat.skilled(pl), 1 + val(name) if pl == where else 1)
        check(f'{role} without talent {t}', other.talents.stronger(where),
            1 + sum((val(n2) for t2, w2, n2 in rows if w2 == where and t2 != t)))


def rates(s):
    s.abilities.first(s.characters.role, gun)
    return {v['skillID']: v['rateData']['base']['rate'] / abilities.info(v['skillID'])['maxEnergy']
            for v in s.abilities.known['Slot_slotData'].values() if v['maxEnergy']}  # for one use: some can be saved up


for role, rows in talents.SOONER.items():
    for t, where, name in rows:
        a, b = (rates(hero(role, t)), rates(hero(role)))
        sk = int(relics.abilities(role, {talents.ONE: 21, talents.TWO: 22, talents.SUPER: 1}[where])[0])
        check(f'{role} talent {t}: seconds (were {1 / b[sk]:.0f})', 1 / a[sk], val(name))
        check(f'{role} talent {t}: is sooner', 1 / a[sk] < 1 / b[sk], 1)
        check(f'{role} talent {t}: others the same', sum((a[k] != b[k] for k in b)), 1)
# unlocked while he plays: the next time he takes a weapon the client gets the new rate, once
s = hero('h308')
s.abilities.first('h308', gun)
sent = []
s.set_attr = lambda eid, path, value, *r: sent.append(path)
s.abilities.hold(gun)
check('nothing new: nothing sent', len(sent), 0)
s.avatar['roles']['h308']['reliquaryData']['levelData']['64'] = 1
s.abilities.hold(gun)
check('unlocked: one button sent', len(sent), 1)
s.abilities.hold(gun)
check('and only once', len(sent), 1)
# Wolf's fire, through Abilities.hit
for un, want in (((), val("308_a2_04")), ((3,), val("308_a2_04")), ((5,), val("308_t3_01"))):
    s = hero('h308', *un)
    arm(s)
    s.abilities.spells[7], s.abilities.skills[7] = (1143, 1792)
    s.abilities.hit(7, M, {combat.KEY_HIT_POS: [1.0, 1.0, 0.0]})
    check(f'Wolf burns {un}', s.abilities.fires[M][0] - clock[0], want)
# damage that reaches the enemy: Wolf's strike with and without


def strike(s):
    arm(s)
    s.abilities.spells[8], s.abilities.skills[8] = (1284, 1743)
    b0 = s.monsters[M]
    s.abilities.hit(8, M, {combat.KEY_HIT_POS: [1.0, 1.0, 0.0]})
    return b0 - s.monsters[M]


check('Wolf strike, dealt', strike(hero('h308', 3)) / strike(hero('h308')), 1.5, 1e-06)


# ---- the Overshield ----
def wear(skill, over=0.0):
    module = any(v['skillID'] == skill for v in combat.table('ArtifactModuleLaunchData').values())
    s = session(skill if module else None)
    if skill and not module:  # one that comes with an attribute
        s.feats.levels = {skill: 5}
    s.sent = {}
    s.set_props = lambda eid, props: s.sent.update(props)
    s.later = lambda seconds, step, what: s.waits.append(what)
    s.waits = []
    s.reads = 0.0
    if over:
        s.overshield.share(over, 5.0)
    return s


def whole(s):
    return sum(s.combat.full.values())


def wound(s, damage):
    clock[0] += 5  # not too soon after the last hit
    s.combat.wound(arm(s), damage, None)


s = wear(None, 0.1)
check('shown', s.sent['temporaryShield'], 0.1 * whole(s))
before = dict(s.combat.life)
s.combat.dead = False
s.overshield.catch(0.04 * whole(s))
check('it catches a hit', s.sent['temporaryShield'], 0.06 * whole(s), 1e-3)
check('and the shield keeps what it has', s.combat.life['shield'], before['shield'])
check('what is too much gets through', s.overshield.catch(0.1 * whole(s)), 0.04 * whole(s), 1e-3)
check('then it is gone', s.overshield.now, 0)
s.overshield.share(0.1, 5.0)
s.overshield.tick(clock[0] + 4.9)
check('it stays for its time', s.overshield.now, 0.1 * whole(s))
s.overshield.tick(clock[0] + 5.1)
check('and ends', s.sent['temporaryShield'], 0)
s.overshield.share(5.0, 5.0)
check('never more than this', s.overshield.now, s.combat.full['shield'])
s.combat.died() if hasattr(s.combat, 'died') else s.overshield.clear()
check('gone with him', s.overshield.now, 0)
for skill in (1942, 2409):
    s = wear(skill)
    check(f'{skill}: a bigger one', s.overshield.most, s.combat.full['shield'] * (1 + n(skill, 'ratio_1')))
for skill, name in ((1547, 'ratio_2'), (1550, 'ratio')):
    check(f'{skill}: stronger with it', wear(skill, 0.1).feats.always(), n(skill, name))
    check(f'{skill}: not without', wear(skill).feats.always(), 0)
check('1552: as strong as it is big', wear(1552, 0.05).feats.always(), n(1552, 'ratio_1') * 0.05)
check('1552: up to its most', wear(1552, 0.5).feats.always(), n(1552, 'ratio_2'))
check('1942: abilities', wear(1942, 0.1).feats.skill() - wear(1942).feats.skill(), n(1942, 'ratio_2'))
check('1547: hits hurt less', wear(1547, 0.1).feats.through(), 1 - n(1547, 'ratio_1'))
s = wear(1963, 0.1)
check('1963: hits hurt less', s.feats.through(), 1 - n(1963, 'ratio'))
clock[0] += 1.0
s.overshield.share(0.01, 5.0)
check('1963: another one makes it longer', s.feats.until[1963] - clock[0], 3.0)
s = wear(2408)
stand(s)
s.overshield.share(0.1, 5.0)
check('2408: on the ground nothing', s.feats.through(), 1)
air(s)
s.overshield.share(0.1, 5.0)
check('2408: in the air', s.feats.through(), 1 - n(2408, 'ratio'))
s = wear(1553, 0.1)
s.feats.covered = True
s.feats.hurt()
s.feats.hurt()
check('1553: two hits', s.feats.always(), 2 * n(1553, 'ratio'))
s.feats.covered = False
s.feats.hurt()
check('1553: not without it', s.feats.always(), 2 * n(1553, 'ratio'))
s = wear(1546)
s.feats.broken()
check('1546: when the shield breaks', s.overshield.now, min(n(1546, 'ratio') * whole(s), s.combat.full['shield']))
s.overshield.clear()
s.feats.broken()
check('1546: not again at once', s.overshield.now, 0)
s = wear(1530)
s.combat.life['shield'] = 0.0
s.feats.broken()
s.waits.pop()()
check('1530: some of it comes back', s.combat.life['shield'], n(1530, 'ratio') * s.combat.full['shield'])
s = wear(1614)
s.feats.tick(clock[0])
check('1614: by itself', s.overshield.now, n(1614, 'ratio') * whole(s))
s = wear(1596, 0.1)
s.combat.life['hp'] = 0.5 * s.combat.full['hp']
s.feats.tick(clock[0])
check('1596: heals with it', s.combat.life['hp'] / s.combat.full['hp'], 0.5 + n(1596, 'ratio_1'), 1e-4)
s = wear(1667)
enemy = arm(s)
s.feats.dealt(M, 10.0, True, gun, 10.0)
s.feats.killed(enemy, gun)
check('1667: a precise last shot', s.overshield.now, min(n(1667, 'ratio'), s.combat.full['shield']))
s = wear(1667)
enemy = arm(s)
s.feats.dealt(M, 10.0, False, gun, 10.0)
s.feats.killed(enemy, gun)
check('1667: any other one', s.overshield.now, 0)
s = wear(1966)
s.combat.life['hp'] = 0.5 * s.combat.full['hp']
s.feats.dealt(M, 100.0, True, gun, 25.0)
check('1966: too far away', s.combat.life['hp'], 0.5 * s.combat.full['hp'])
s.feats.dealt(M, 100.0, True, gun, 10.0)
check('1966: from nearby', s.combat.life['hp'] - 0.5 * s.combat.full['hp'], 100.0 * n(1966, 'ratio'), 1e-4)
s = wear(1631)
s.feats.cast('activeSkill_1')
s.feats.tick(clock[0])
check('1631: it costs him', s.combat.life['hp'] / s.combat.full['hp'], 1 - n(1631, 'ratio_1'), 1e-4)
check('1631: and makes him stronger', s.feats.always(), n(1631, 'ratio_2'))
for _ in range(8):
    clock[0] += 2.0
    s.feats.tick(clock[0])
check('1631: not for ever', s.combat.life['hp'] / s.combat.full['hp'], 1 - 5 * n(1631, 'ratio_1'), 1e-4)
s = wear(1631)
s.combat.life['hp'] = 0.25 * s.combat.full['hp']
s.feats.cast('superAbility')
s.feats.tick(clock[0])
check('1631: not when he has little left', s.combat.life['hp'] / s.combat.full['hp'], 0.25)
s = wear(None, 0.1)
over, shield = s.overshield.now, s.combat.life['shield']
wound(s, 1.0)
check('a real hit takes it first', float(s.overshield.now < over or not s.overshield.parts), 1)
check('and not the shield', s.combat.life['shield'], shield)
# ---- movement abilities ----
for skill in (1561, 2410):
    s = wear(skill)
    air(s)
    s.feats.cast('activeSkill_2')
    check(f'{skill}: not after another ability', s.feats.always(), 0)
    s.feats.cast('activeSkill_2', True)
    check(f'{skill}: after a movement ability', s.feats.always(), n(skill, 'ratio'))
    clock[0] += n(skill, 'duration') + 0.1
    check(f'{skill}: for a while', s.feats.always(), 0)
s = wear(2410)
stand(s)
s.feats.cast('activeSkill_2', True)
check('2410: only in the air', s.feats.always(), 0)
s = wear(1554)
s.feats.cast('activeSkill_2', True)
check('1554: hits hurt less', s.feats.through(), 1 - n(1554, 'ratio'))
s = wear(1619)
s.combat.life['hp'] = 0.5 * s.combat.full['hp']
s.feats.cast('activeSkill_2', True)
check('1619: heals', s.combat.life['hp'] / s.combat.full['hp'], 0.5 + n(1619, 'ratio'), 1e-4)
s = wear(1566)
s.feats.cast('activeSkill_2', True)
check('1566: not this one', s.feats.skill('activeSkill_2'), 1)
s.feats.cast('activeSkill_1')
check('1566: the next one', s.feats.skill('activeSkill_1'), 1 + n(1566, 'ratio'))
s.feats.cast('activeSkill_1')
check('1566: and only that', s.feats.skill('activeSkill_1'), 1)
s = hero('h103')
got = []
s.feats.cast = lambda place, moves=False: got.append((place, moves))
s.abilities.cast(218, 5)
s.abilities.cast(219, 6)
check('the skill says whether it moves him', float(got == [('activeSkill_2', True), ('activeSkill_1', False)]), 1)
# ---- what makes hits hurt less, and what follows from it ----
s = wear(1610)
for skill in feats.RESIST[:2]:
    s.feats.begin(skill, clock[0] + 3)
check('1610: one stack for each new one', s.feats.always(), 2 * n(1610, 'ratio'))
s.feats.begin(1554, clock[0] + 3)
check('1610: not when it only goes on', s.feats.always(), 2 * n(1610, 'ratio'))
clock[0] += n(1610, 'duration') + 0.1
check('1610: for a while', s.feats.always(), 0)
s = wear(1600)
s.feats.begin(1554, clock[0] + 3)
s.feats.armor = 7
check('1600: for each kind of them', s.feats.always(), 2 * n(1600, 'ratio_1'))
s = wear(1609)
s.feats.begin(1682, clock[0] + 3)
check('1609: armored', s.feats.armor, n(1609, 'buffLayer'))
s.feats.begin(1554, clock[0] + 3)
check('1609: no more than all', s.feats.armor, feats.ARMORED)
check('1609: hits hurt less', s.feats.through(), max(feats.LEAST, 1 - feats.ARMORED * n(1609, 'ratio')))
s = wear(1592)
check('1592: with a shield', s.feats.sooner, 1 - n(1592, 'ratio'))
s.combat.life['shield'] = 0.0
check('1592: without', s.feats.sooner, 1)
s = wear(1964)
s.overshield.share(0.01, 5.0)
before = s.overshield.now
s.feats.dealt(M, 100.0, False, gun, 5.0)
check('1964: only a blast', s.overshield.now, before)
s.feats.dealt(M, 100.0, False, gun, 5.0, True)
check('1964: a blast', s.overshield.now - before, 100.0 * n(1964, 'ratio'))
s = wear(1964)
s.feats.dealt(M, 100.0, False, gun, 5.0, True)
check('1964: only with an Overshield', s.overshield.now, 0)
s = wear(1544)
s.combat.life['hp'] = s.combat.full['hp'] - 10
check('what was too much', s.combat.heal(30.0), 20.0)
s.combat.life['hp'] = s.combat.full['hp'] - 10
s.feats.mend(30.0)
check('1544: becomes an Overshield', s.overshield.now, 20.0 * n(1544, 'ratio'))
s = wear(2264)
s.combat.hurt = clock[0]
s.feats.tick(clock[0])
check('2264: not yet', s.feats.through(), 1)
clock[0] += combat.HEALTH_AFTER + 0.1
for _ in range(2):
    s.feats.tick(clock[0])
    clock[0] += n(2264, 'cd') + 0.1
check('2264: two stacks', s.feats.wards, 2)
check('2264: the next hit hurts less', s.feats.through(), max(feats.LEAST, 1 - n(2264, 'ratio')))
s.feats.hurt()
check('2264: a hit costs one', s.feats.wards, 1)
# ---- an ability that heals ----
s = wear(1568)
s.combat.life['hp'] = 0.5 * s.combat.full['hp']
s.feats.mend(1.0)
check('1568: for each fifth that he has lost', s.overshield.now, 2 * n(1568, 'ratio_2') * sum(s.combat.full.values()))
s = wear(1569)
s.feats.mend(1.0)
check('1569: not if nothing was missing', s.feats.always(), 0)
s.combat.life['hp'] = s.combat.full['hp'] - 10
s.feats.mend(5.0)
check('1569: nor if something still is', s.feats.always(), 0)
s.feats.mend(20.0)
check('1569: healed to the full', s.feats.always(), n(1569, 'ratio'))
clock[0] += feats.MENDED + 0.1
check('1569: for a while', s.feats.always(), 0)
s = wear(1560)
s.combat.life['hp'] = s.combat.full['hp'] - 10
s.feats.mend(20.0)
s.combat.life['hp'], s.combat.hurt = 1.0, math.inf
for _ in range(100):
    clock[0] += 0.1
    s.feats.tick(clock[0])
check('1560: four times, every two seconds', (s.combat.life['hp'] - 1) / s.combat.full['hp'], 4 * n(1560, 'ratio'), 1e-4)
s = wear(1570)
check('1570: not without healing', s.feats.always(), 0)
s.feats.healing = [[clock[0] + 1, clock[0] + 3, 0.0, 1570, 1.0]]
check('1570: while it goes on', s.feats.always(), n(1570, 'ratio'))
# ---- what the client does for him ----
s = wear(1594)
s.ammo = {'kinetic': ['U', 'w', 5, 5]}
check('1594: not with full health', len(s.feats.hands(clock[0])), 0)
s.combat.life['hp'] = 0.45 * s.combat.full['hp']
check('1594: faster feet, for two quarters', s.feats.hands(clock[0])['incBaseSpeed@add@Artifact@entity'], 2 * n(1594, 'ratio_3'), 1e-3)
check('1594: faster hands', s.feats.hands(clock[0])['reloadTime@multi@Artifact@kinetic'], 1 / (1 + 2 * n(1594, 'ratio_2')) - 1, 1e-3)
s = wear(1538)
for _ in range(200):  # one in five
    s.feats.hurt()
check('1538: after a hit', s.feats.hands(clock[0])['incBaseSpeed@add@Artifact@entity'], n(1538, 'ratio_2'), 1e-3)
clock[0] += n(1538, 'duration') + 0.1
check('1538: for a while', len(s.feats.hands(clock[0])), 0)
s = wear(1601)
check('1601: not with a shield', len(s.feats.hands(clock[0])), 0)
s.combat.life['shield'] = 0.0
check('1601: faster without one', s.feats.hands(clock[0])['incBaseSpeed@add@Artifact@entity'], n(1601, 'ratio_2'), 1e-3)
s = wear(1943)
s.feats.dealt(b'm', 10.0, False, 'w', 10.0)
check('1943: not after a bullet', len(s.feats.hands(clock[0])), 0)
s.feats.dealt(b'm', 10.0, False, 'w', 10.0, True)
check('1943: faster after an explosion', s.feats.hands(clock[0])['incBaseSpeed@add@Artifact@entity'], n(1943, 'ratio_2'), 1e-3)
clock[0] += n(1943, 'duration') + 0.1
check('1943: for a while', len(s.feats.hands(clock[0])), 0)
s = wear(1661)
s.ammo, s.slot = {'kinetic': ['U', 'w', 9, 9], 'energy': ['V', 'w', 9, 9]}, 'kinetic'
for number in range(5):
    check(f'1661: not after {number}', len(s.feats.hands(clock[0])), 0)
    s.feats.dealt(b'x', 1.0, False, 'w', 20.0)
check('1661: after five', s.feats.hands(clock[0]) == {'incFireSpeed@add@Artifact@kinetic': n(1661, 'ratio')}, True)
s.feats.reloaded('kinetic')
check('1661: until he reloads', len(s.feats.hands(clock[0])), 0)
s = wear(1605)
s.feats.tick(clock[0])
s.combat.life['hp'] = 0.2 * s.combat.full['hp']
s.feats.tick(clock[0])
check('1605: not while he is in danger', s.feats.always(), 0)
s.combat.life['hp'] = 0.5 * s.combat.full['hp']
s.feats.tick(clock[0])
check('1605: but afterwards', s.feats.always(), n(1605, 'ratio'))
clock[0] += n(1605, 'duration') + 0.1
check('1605: for a while', s.feats.always(), 0)
s = wear(2266)
check('2266: without a barrier', s.feats.always(), 0)
s.traits.wall(5.0)
check('2266: with one', s.feats.always(), n(2266, 'ratio'))
clock[0] += 5.1
check('2266: it is gone', s.feats.always(), 0)
s = wear(1613)
s.traits.wall(5.0)
check('1613: near his barrier', s.feats.through(), 1 - n(1613, 'ratio'))
s.position = (11.0, 0.0, 0.0)
check('1613: away from it', s.feats.through(), 1)
s = wear(1602)
s.combat.life['shield'] = 0.0
check('1602: without a shield', s.feats.always(), 0)
s.combat.life['shield'] = 0.5 * s.combat.full['hp']
check('1602: more with one', s.feats.always(), 0.5 * n(1602, 'ratio_1'))
s.combat.life['shield'] = 9 * s.combat.full['hp']
check('1602: but not without end', s.feats.always(), n(1602, 'ratio_2'))
for skill in 1555, 1558:
    s, less = wear(skill), 1 - n(skill, 'ratio')
    check(f'{skill}: the first hit', s.feats.braced(1, 5.0), 1)
    check(f'{skill}: one without an element', s.feats.braced(0, 5.0), 1)
    check(f'{skill}: the next one of an element', s.feats.braced(2, 5.0), less)
    check(f'{skill}: only one', s.feats.braced(2, 5.0), 1)
    clock[0] += n(skill, 'duration')
    check(f'{skill}: not again so soon', s.feats.braced(2, 5.0), 1)
    clock[0] += n(skill, 'cd')
    s.feats.braced(1, 5.0)
    clock[0] += n(skill, 'duration') + 0.1
    check(f'{skill}: too late', s.feats.braced(1, 5.0), 1)
s = wear(1555)
s.feats.braced(0, 5.0)
check('1555: a hit without an element does not begin it', s.feats.braced(1, 5.0), 1)
s = wear(1558)
s.feats.braced(0, 5.0)
check('1558: from far away it does not count', s.feats.braced(1, 20.0), 1)
check('1558: from near it does', s.feats.braced(1, 5.0), 1 - n(1558, 'ratio'))
roles = {role: next(k for k in combat.table('WeaponData') if feats.weaponry.role({'weaponID': k}) == role) for role in (1, 2)}
s = wear(1683)
s.combat.life['hp'] = low = 0.1 * s.combat.full['hp']
e = arm(s)
s.feats.killed(e, roles[2])
check('1683: one kill', s.combat.life['hp'], low)
s.feats.killed(e, roles[2])
check('1683: two with one shot', s.combat.life['hp'], low + n(1683, 'ratio') * s.combat.full['hp'])
s.feats.killed(e, roles[2])
check('1683: a third one heals no more', s.combat.life['hp'], low + n(1683, 'ratio') * s.combat.full['hp'])
clock[0] += 1
s.combat.life['hp'] = low
s.feats.killed(e, roles[2])
clock[0] += 1
s.feats.killed(e, roles[2])
check('1683: one after the other', s.combat.life['hp'], low)
clock[0] += 1
s.feats.killed(e, roles[1])
s.feats.killed(e, roles[1])
check('1683: another kind of weapon', s.combat.life['hp'], low)
s = wear(1577)
chance, feats.random.random = feats.random.random, lambda: n(1577, 'ratio') - 0.001
s.combat.hurt, s.combat.mending = 1.0, True
s.combat.wound(arm(s), 1.0, 0)
check('1577: the health goes on coming back', s.combat.hurt, 1.0)
s.combat.mending = False
s.combat.wound(arm(s), 1.0, 0)
check('1577: only if it was coming back', s.combat.hurt, clock[0])
s.combat.hurt, s.combat.mending, feats.random.random = 1.0, True, lambda: n(1577, 'ratio')
s.combat.wound(arm(s), 1.0, 0)
check('1577: it is a chance', s.combat.hurt, clock[0])
feats.random.random = chance
s = has(1623)
arm(s, 19.0)
s.abilities.burn(M, 1.0, 5.0, None)
check('1623 near one that burns', share_of(s, lambda: beat(s, 3)), 3 * n(1623, 'ratio'), 1.01 * n(1623, 'ratio'))
s.places[M] = [21.0, 0.0, 0.0]
check('1623 too far away', share_of(s, lambda: beat(s, 1)), 0)
s.places[M] = [1.0, 0.0, 0.0]
beat(s, 2)
check('1623 when the fire is out', share_of(s, lambda: beat(s, 3)), 0)
s = wear(1959)
beat(s, 4)
check('1959: not without healing', s.feats.healing_received, 0)
s.feats.healing = [[clock[0], clock[0] + 100, 0.0, 1959, 1.0]]
beat(s, 1)
check('1959: the first stack', s.feats.healing_received, n(1959, 'ratio'))
beat(s, 30)
check('1959: no more than its most', s.feats.healing_received, n(1959, 'buffLayer') * n(1959, 'ratio'))
s.feats.healing = []
beat(s, n(1959, 'duration_2') + 1)
check('1959: it ends', s.feats.healing_received, 0)
s = wear(2265)
base = s.feats.skill()
arm(s)
lasts, most = n(2265, 'duration_1'), n(2265, 'duration_2')
s.feats.afflict(M, 1.0)
check('2265 after a debuff', s.feats.skill() - base, n(2265, 'ratio'))
clock[0] += 1
s.feats.afflict(M, 1.0)
clock[0] += 2 * lasts - 1.5
check('2265: a second one makes it longer', s.feats.skill() - base, n(2265, 'ratio'))
clock[0] += 1
check('2265: it ends', s.feats.skill() - base, 0)
for _ in range(20):
    s.feats.afflict(M, 1.0)
clock[0] += most + 0.1
check('2265: no longer than its most', s.feats.skill() - base, 0)
# ---- what abilities, Summons and explosions bring ----
for skill, does in (1687, 'summoned'), (2419, 'refilled'):
    s = wear(skill)
    base = s.feats.skill()
    getattr(s.feats, does)()
    check(f'{skill}: more damage', s.feats.skill() - base, n(skill, 'ratio'))
    clock[0] += n(skill, 'duration') + 0.1
    check(f'{skill}: it ends', s.feats.skill() - base, 0)
s = wear(2419)
arm(s)
s.traits.kit.refill()
check('2419: an ability with a full magazine', s.feats.until.get(2419, 0) > clock[0], s.ammo['kinetic'][2] > 10)
s = wear(1936)
base = s.feats.skill()
arm(s, away=25.0)
s.feats.blinded(M)
check('1936: too far away', s.feats.skill() - base, 0)
arm(s, away=15.0)
s.feats.blinded(M)
check('1936: within 20 m', s.feats.skill() - base, n(1936, 'ratio'))
s = wear(1962)
base = s.feats.gun(False, False, 25.0, M)
s.feats.confine(M)
check('1962: more than 20 m', s.feats.gun(False, False, 25.0, M) - base, n(1962, 'ratio'))
check('1962: more than 30 m', s.feats.gun(False, False, 35.0, M) - base, n(1962, 'ratio_2'))
check('1962: near', s.feats.gun(False, False, 10.0, M) - base, 0)
check('1962: somebody else', s.feats.gun(False, False, 25.0, b'X' * 16) - base, 0)
clock[0] += n(1962, 'duration') + 0.1
check('1962: it ends', s.feats.gun(False, False, 25.0, M) - base, 0)
s = wear(1679)
s.traits.usable  # he is this character from now on
s.combat.life['hp'] = low = 0.1 * s.combat.full['hp']
s.traits.kit.scenery.summon('it', 'no such one', (1.0, 0.0, 0.0), 5.0)
check('1679: heals when one takes the field', s.combat.life['hp'], low + n(1679, 'ratio') * s.combat.full['hp'])
s.traits.kit.scenery.summon('it', 'no such one', (2.0, 0.0, 0.0), 5.0)
check('1679: not when it only moves', s.combat.life['hp'], low + n(1679, 'ratio') * s.combat.full['hp'])
s = wear(1676)
s.traits.usable  # he is this character from now on
for count in range(1, 6):
    s.traits.kit.scenery.summon(count, 'no such one', (1.0, 0.0, 0.0), 5.0)
    check(f'1676: {count}', s.feats.guard, 1 - min(3, count) * n(1676, 'ratio'))
s.traits.kit.scenery.clear()
check('1676: they are gone', s.feats.guard, 1)
s = wear(1690)
check('1690', s.feats.minion(M), 1 + n(1690, 'ratio'))
s = wear(1691)
check('1691: not before', s.feats.minion(M), 1)
s.feats.cast('activeSkill_1')
check('1691: after a signature ability', s.feats.minion(M), 1 + n(1691, 'ratio'))
clock[0] += n(1691, 'duration') + 0.1
check('1691: it ends', s.feats.minion(M), 1)
s = wear(1692)
s.feats.row = M, 1
check('1692: the one that he shoots at', s.feats.minion(M), 1 + n(1692, 'ratio'))
check('1692: somebody else', s.feats.minion(b'X' * 16), 1)
s = wear(1687)
plain = s.feats.skill()
s.feats.summoned()
check('1687: not for the Summons', s.feats.skill() * s.feats.minion(M), plain)
s = wear(1685)
arm(s)
base = s.feats.gun(False, True, 10.0, M)
s.perks.shot, s.perks.same = True, [M, 1]
check('1685: a direct hit', s.feats.gun(False, True, 10.0, M) - base, n(1685, 'ratio_1'))
check('1685: not for those beside', s.feats.gun(False, True, 10.0, b'X' * 16) - base, 0)
check('1685: only the explosion', s.feats.gun(False, False, 10.0, M) - base, 0)
s = wear(1684)
arm(s)
s.ammo['kinetic'][1] = roles[2]
base = s.feats.gun(False, True, 10.0, M)
s.perks.before = 2
check('1684: after a shot at two', s.feats.gun(False, True, 10.0, M) - base, n(1684, 'ratio_1'))
s.ammo['kinetic'][1] = roles[1]
check('1684: another kind of weapon', s.feats.gun(False, True, 10.0, M) - base, 0)
s = wear(1934)
base = s.feats.skill()
s.traits.favor('a', 9.0, pace=0.2)
check('1934: only faster', s.feats.skill() - base, 0)
s.traits.favor('b', 9.0, guard=0.2)
check('1934: both', s.feats.skill() - base, n(1934, 'ratio'))
s = wear(1957)
s.feats.healing = [[clock[0], clock[0] + 100, 0.0, 1957, 1.0]]
check('1957: only healing', s.feats.through(20.0), 1)
s.traits.favor('a', 9.0, harm=0.2)
check('1957: both, from far away', s.feats.through(20.0), 1 - n(1957, 'ratio'))
check('1957: from near', s.feats.through(10.0), 1)
done()
