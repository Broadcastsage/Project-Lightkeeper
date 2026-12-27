"""Tariq's blazing rounds. See SkillInfo.446, 886–889 and SkillUILinkData.89.

The weapon dispatcher owns shot deduplication and supplies one real impact
point, including terrain. The energy amounts are measured separately from
the projectile's own direct damage. A howl on death is a different source.

Written by criersjs7030-ux for the Lightkeeper CN Character Lab (AGPL-3.0; see NOTICE.md),
https://github.com/criersjs7030-ux/Lightkeeper-CN-Character-Lab (mechanics/tarik, 09e4ea8).
"""
import math

import combat
import cn_tarik as solar


MASTERY = (446, 886, 887, 888, 889)
RADIUS = 6.
HOWL_INTERVAL = 1.
WEAPONS = {7: 'g1_01', 13: 'g1_02'}
# Like the other mastery progressions, each upgrade replaces the prior tier.
BONUS = {2: 'g2_01', 3: 'g3_01', 4: 'g3_01', 5: 'g5_01'}


def active(f):
    return (f.passive.get('solar_blaze_until', 0.) > f.now() and
            solar._live(f) and f.session.traits.mastery > 0)


def activate(f):
    """The returning blades granted a barrier. Refresh duration, not the ICD."""
    if solar._live(f) and f.session.traits.mastery:
        _set_until(f, f.now() + solar._n(f, 'g1_03'))


def _set_until(f, deadline):
    p = solar._state(f)
    if p.get('solar_blaze_until') != deadline:
        solar._buff(f, p, solar.BLAZING_SHOT, False)
        p['solar_blaze_until'] = deadline
        solar._buff(f, p, solar.BLAZING_SHOT, True)


def tick(f, now):
    p = f.passive
    if 'solar_blaze_until' in p and (p['solar_blaze_until'] <= now or not f.session.traits.mastery):
        solar._buff(f, p, solar.BLAZING_SHOT, False)
        p.pop('solar_blaze_until', None)
    if p.get('solar_howl_ready', 0.) <= now:
        p.pop('solar_howl_ready', None)


def on_impact(f, pos, shot, slot, gun_type, *, fired_active=None):
    """One explosion per shot. A shot in flight retains its state at firing."""
    if (not solar._live(f) or shot is None or slot not in solar.SLOTS or
            gun_type not in WEAPONS or not solar._point(pos)):
        return
    s, now = f.session, f.now()
    rank = s.traits.mastery
    if not rank or not (active(f) if fired_active is None else fired_active):
        return
    p = solar._state(f)
    raw = solar._n(f, WEAPONS[gun_type])
    if rank in BONUS:
        raw *= 1. + solar._n(f, BONUS[rank])
    # Snapshot marks, so a nested death cannot prime this same round.
    targets = _targets(f, pos, RADIUS)
    marked = {}
    if rank >= 4 and now + solar.EPS >= p.get('solar_howl_ready', 0.):
        for target in targets:
            expiry = f.death_marks.get(target, (0., 0))[0]
            if expiry > now:
                marked[target] = (tuple(s.places[target]), expiry)
    trigger = None
    for target in targets:
        if not _pulse(f, MASTERY[rank - 1], target, raw):
            continue
        solar.gain(f, solar.CONTACT_POINTS)
        if trigger is None and target in marked:
            trigger = marked[target]  # closest marked victim actually damaged
    if trigger is None:
        return
    p['solar_howl_ready'] = now + HOWL_INTERVAL
    if s.traits.talent(solar.ROLE, 1) and active(f):
        _set_until(f, min(now + solar._n(f, 'g1_03'), p['solar_blaze_until'] + 1.))
    center, expiry = trigger
    howl(f, center, expiry, now, mastery=True)


def _targets(f, center, radius):
    s = f.session
    found = []
    for target, hp in tuple(s.monsters.items()):
        pos = s.places.get(target)
        if hp <= 0 or not pos or target in s.parts:
            continue
        distance = math.dist(center, pos)
        if distance > radius:
            continue
        enemy = s.enemies.find(target)
        if enemy is None or enemy.immune or s.guarded(target):
            continue
        found.append((distance, target))
    return [t for _, t in sorted(found)]


def _pulse(f, skill, target, amount):
    """Return True only when the normal damage path committed a positive hit."""
    s = f.session
    xyz = s.places.get(target)
    if not xyz or s.monsters.get(target, 0.) <= 0 or amount <= 0:
        return False
    value = amount * s.combat.skilled(s.abilities.place(skill)) * s.traits.skill(target, skill, None)
    ctx = dict(secondary=True)
    x, y, z = xyz
    s.damage(target, {combat.KEY_HIT_POS: [x, y + 1., z]}, value, how=skill, tariq=ctx)
    return ctx.get('damage', 0.) > 0.


def killed(f, target):
    """Drain the queue iteratively. Death chains do not grant mastery energy."""
    s, now = f.session, f.now()
    expiry, _ = f.death_marks.pop(target, (0., 0))
    f.howl_chain.pop(target, None)
    if expiry <= now or not solar._live(f) or target not in s.places:
        return
    f.pop_queue.append((tuple(s.places[target]), expiry))
    if f.popping:
        return
    f.popping = True
    try:
        while f.pop_queue:
            center, deadline = f.pop_queue.pop(0)
            howl(f, center, deadline, now)
    finally:
        f.popping = False


def howl(f, pos, expiry, now, *, mastery=False):
    """SkillUILinkData.86. Only mastery hits can award solar energy here.

    Mark before delivery so that lethal hits propagate. A blocked mastery hit
    must not leave a mark or increase the streak for the next successful hit.
    Nested death explosions always take the normal, non-mastery path.
    """
    s, role = f.session, 'h311'
    for target in _targets(f, pos, _n(f,'311_a1_10')):
        damage = _n(f,'311_a1_09')
        if s.traits.talent(role, 5):
            damage *= 1 + _n(f, '311_t5_02')
        prior_chain = f.howl_chain.get(target)
        if s.traits.talent(role, 2):
            last, count = prior_chain or (-math.inf,0)
            count = count if now - last < _n(f,'311_t2_01') else 0
            damage *= 1 + min(2., count * _n(f,'311_t2_02'))
            f.howl_chain[target] = (now, count + 1)
        # The inherited mark has the original expiry, never a new full duration.
        prior_mark = f.death_marks.get(target)
        f.death_marks[target] = (max(prior_mark[0] if prior_mark else 0., expiry),1)
        landed = _pulse(f, solar.BLADES, target, damage)
        if mastery:
            if landed:
                solar.gain(f, solar.CONTACT_POINTS)
            else:
                for records, previous in ((f.death_marks, prior_mark), (f.howl_chain, prior_chain)):
                    if previous is None:
                        records.pop(target, None)
                    else:
                        records[target] = previous


def _n(f, name):
    return f.session.abilities.number("@" + name)
