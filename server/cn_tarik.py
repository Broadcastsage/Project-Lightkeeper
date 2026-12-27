"""Tariq's solar passive, CN SkillInfo.445 / SkillUILinkData.87.

Transient state is per Feats instance. Never award a hit for an animation.
The damage dispatcher applies factor() once per owned attack.

Written by criersjs7030-ux for the Lightkeeper CN Character Lab (AGPL-3.0; see NOTICE.md),
https://github.com/criersjs7030-ux/Lightkeeper-CN-Character-Lab (mechanics/tarik, 09e4ea8).
"""
import math
import time

ROLE, PASSIVE, SLOT = 'h311', 445, 90
BLADES, VORTEX = 1159, 452
READY, BLAZING, BLAZING_SHOT = 1213, 649, 656
EPS = 1.e-7
ATTR = 'Attribute_attrSyncValueDict'
SLOTS = ('kinetic', 'energy')
# CN range measurements are documented in the accompanying README.
PISTOL, GRENADE = 7, 13
CONTACT_POINTS, GRENADE_POINTS = 1.5, 3.


def _n(f, key):
    return f.session.abilities.number('@311_' + key)


def _live(f):
    s = f.session
    return (s.characters.role == ROLE and f.usable and s.settled and not s.combat.dead and
            s.relics.levels.get(ROLE, {}).get(31, 0) > 0)


def _state(f):
    if f.passive.get('role') != ROLE:
        f.passive = {'role': ROLE}
    p = f.passive
    if 'solar' not in p:
        p.update(solar=0., solar_until=0., solar_ready=False, solar_enhanced=None,
                 solar_boost=0., solar_reload=0., solar_contacts=0)
    return p


def loadout(a, data):
    """A weapon swap must not grant a full passive or overwrite another meter."""
    skill = data.get('SkillLite_skillData', {}).get(PASSIVE)
    slot = data.get('Slot_slotData', {}).get(SLOT)
    if not skill or not slot or slot.get('skillID') != PASSIVE:
        return
    p = getattr(getattr(a.session, 'feats', None), 'passive', {})
    if p.get('role') != ROLE:
        p = {}
    slot.update(curEnergy=p.get('solar', 0.), refreshTime=time.time())
    slot['rateData']['base']['rate'] = 0.
    skill['cid'] = p.get('solar_cid', 0)


def _meter(f, p, value, *, clear=False):
    s = f.session
    a = s.abilities
    slot = a.known.get('Slot_slotData', {}).get(SLOT)
    skill = a.known.get('SkillLite_skillData', {}).get(PASSIVE)
    if not skill or not slot or slot.get('skillID') != PASSIVE:
        return
    me = s.avatar_id
    if me not in s.guids:
        return
    if not clear and not p.get('solar_cid'):
        p['solar_cid'] = 31100000 + 2 * next(s.combat.numbers)
    cid = 0 if clear else p['solar_cid']
    changed = skill.get('cid') != cid
    if changed:
        skill['cid'] = cid
        a.set('SkillLite_skillData', PASSIVE, 'cid', value=cid)
    if changed or slot['curEnergy'] != value:
        slot.update(curEnergy=float(value), refreshTime=time.time())
        for key in ('curEnergy', 'refreshTime'):
            a.set('Slot_slotData', SLOT, key, value=slot[key])
        s.entity_call('Slot.UpdateSlot', [SLOT], True, eid=me)


def _buff(f, p, kind, enabled):
    s = f.session
    me = s.avatar_id
    buffs = p.setdefault('solar_buffs', {})
    if enabled == (kind in buffs):
        return
    if not enabled:
        cid = buffs.pop(kind)
        if me in s.guids:
            for prop in ('BuffLite_syncBuffData', 'BuffLite_detailBuffData'):
                s.set_attr(me, [prop, cid], None)
        return
    if me not in s.guids:
        return
    cid = buffs[kind] = 31100000 + 2 * next(s.combat.numbers)
    start = time.time()
    deadline = {BLAZING: 'solar_until', BLAZING_SHOT: 'solar_blaze_until'}.get(kind)
    duration = max(0., p[deadline] - f.now()) if deadline else -1.
    end = start + duration if duration > 0 else -1.
    s.set_attr(me, ['BuffLite_syncBuffData', cid], dict(
        cid=cid, buffID=kind, buffLevel=1, stackNum=1, casterID=me.decode()))
    s.set_attr(me, ['BuffLite_detailBuffData', cid], dict(
        cid=cid, maxStackNum=1, casterCamp=2, startTime=start, endTime=end,
        duration=duration, effectInterval=0., cancelType=0, KeepMaxDuration=0,
        targetID=me.decode()))


def _reload(f, p, rate):
    """A +100% speed effect halves elapsed time. Leave other source keys intact."""
    s = f.session
    prev = p.get('solar_slots', ())
    # SkillEvent5713 uses the same source and both weapon slots, even if
    # the other weapon is not held. Never stack a second server-only source.
    slots = SLOTS if rate else ()
    if prev == slots and p.get('solar_reload', 0.) == rate:
        return
    if s.avatar_id not in s.guids:
        p['solar_slots'] = ()
        return
    for slot in dict.fromkeys((*prev, *slots)):
        value = 1. / (1. + rate) - 1. if slot in slots else None
        s.set_attr(s.avatar_id, [ATTR, 'reloadTime@multi@buff649@' + slot], value)
    p.update(solar_slots=slots, solar_reload=rate)


def reset(f):
    f.death_marks, f.howl_chain, f.volley = {}, {}, None
    f.pop_queue, f.popping = [], False
    p = getattr(f, 'passive', None)
    if not p or p.get('role') != ROLE or 'solar' not in p:
        return
    _reload(f, p, 0.)
    for kind in tuple(p.get('solar_buffs', ())):
        _buff(f, p, kind, False)
    _meter(f, p, 0., clear=True)
    for key in list(p):
        if isinstance(key, str) and key.startswith('solar'):
            del p[key]


def _sync(f, p, now):
    active = p['solar_until'] > now
    p['solar_boost'] = (_n(f, 't4_01' if f.session.traits.talent(ROLE, 4) else 'b1_03')
                        if active else 0.)
    _meter(f, p, p['solar'])
    _buff(f, p, READY, p['solar_ready'])
    _buff(f, p, BLAZING, active)
    _reload(f, p, _n(f, 'b1_05') if active else 0.)


def gain(f, amount):
    """Apply a measured energy increment. The 100 in useEnergy is a cost."""
    if not _live(f) or not math.isfinite(amount) or amount <= 0.:
        return
    p = _state(f)
    cap = _n(f, 'b1_01')
    if not cap or p['solar_ready']:
        return
    p['solar'] = min(cap, amount + p['solar'])
    if p['solar'] >= cap - EPS:
        p.update(solar=cap, solar_ready=True)
        for skill in (BLADES, VORTEX):
            f.session.abilities.refund(skill, 1.)
    _sync(f, p, f.now())


def contact_energy(f, ctx):
    """One callback per damaged victim. Never multiply by ctx['many'] again."""
    if ctx.get('gun'):
        projectile = f.passive.get('solar_projectiles', {}).get(ctx.get('shot'))
        kind = projectile['kind'] if projectile else _gun_type(f.session)
        return {PISTOL: CONTACT_POINTS, GRENADE: GRENADE_POINTS}.get(kind, 0.)
    return CONTACT_POINTS if ctx.get('skill_id') in (BLADES, VORTEX) else 0.


def _gun_type(s):
    import combat
    held = s.ammo.get(s.slot)
    return combat.table('WeaponData').get(held[1], {}).get('gunType') if held else None


def hit(f, ctx, damage):
    if (not _live(f) or not math.isfinite(damage) or damage <= 0 or ctx.get('secondary') or ctx.get('summon')
            or ctx.get('range_kind') in ('dot', 'proc') or ctx.get('target') is None):
        return
    # Discard unowned, periodic and derived damage reusing an ability's id.
    # A confirmed 874 is its own projectile explosion, unlike the 395 carrier.
    if not ctx.get('gun') and (ctx.get('skill_id'), ctx.get('spell')) not in (
            (BLADES, 661), (BLADES, 662), (VORTEX, 401), (VORTEX, 874)):
        return
    p = _state(f)
    if ctx.get('gun'):
        # A projectile can report both its impact and a splash against one
        # victim. Other victims still count. Never deduplicate the blades
        # this way: their outbound and return contacts are both legitimate.
        shot = ctx.get('shot')
        if shot is None:
            return
        volleys = p.setdefault('solar_volleys', {})
        projectile = p.get('solar_projectiles', {}).get(shot)
        key = (projectile['slot'] if projectile else f.session.slot, shot)
        targets = volleys.setdefault(key, set())
        if ctx['target'] in targets:
            return
        targets.add(ctx['target'])
        if len(volleys) > 64:
            del volleys[next(iter(volleys))]
    amount = contact_energy(f, ctx)
    if amount:
        p['solar_contacts'] += 1
        gain(f, amount)
    if ctx.get('skill_id') == BLADES:
        duration = _n(f, 't5_01' if f.session.traits.talent(ROLE, 5) else 'a1_08')
        f.death_marks[ctx['target']] = (f.now() + duration, 1)


def cast(f, skill, place):
    if skill not in (BLADES, VORTEX) or not _live(f):
        return
    p, now = _state(f), f.now()
    if p['solar_ready']:
        # This is an activation, not a new 10-second extension on every cast.
        if p['solar_until'] > now:
            _buff(f, p, BLAZING, False)
        p.update(solar_ready=False, solar=0., solar_until=now + _n(f, 'b1_02'))
    p['solar_enhanced'] = skill if p['solar_until'] > now else None
    if skill == BLADES:
        # Each cast has one shield return, even if six blade ends arrive.
        p['solar_return'] = set()
    if skill == VORTEX:
        p.pop('solar_splits', None)
        if p['solar_enhanced'] and _range(f.session):
            p['solar_splits'] = dict(children={}, native={}, settled=set(), unmatched=set(),
                                      cap=int(_n(f, 'a2_09')), expires=now + _n(f, 'b1_02'))
            p['solar_split_hits'] = 0
    _sync(f, p, now)


def factor(f, ctx):
    p = f.passive
    if p.get('role') != ROLE or p.get('solar_until', 0.) <= f.now() or not _live(f):
        return 1.
    return 1. + p['solar_boost']


def tick(f, now):
    if not _live(f):
        reset(f)
        return
    p = _state(f)
    if p['solar_until'] <= now:
        p.update(solar_enhanced=None, solar_until=0.)
    _sync(f, p, now)
    if 'solar_splits' in p:
        _finish_splits(f, p, now)
    import cn_tarik_mastery
    cn_tarik_mastery.tick(f, now)


def _range(s):
    return s.spaceno == 9982 and bool(s.training.scene)


def _point(pos):
    if (isinstance(pos, (list, tuple)) and len(pos) == 3 and
            all(type(n) in (int, float) and math.isfinite(n) for n in pos)):
        return tuple(pos)


def note_impact(s, position, bullet, weapon):
    """Pistol ground contacts precede the effect. Grenades report in flight.

    A proxy report alone must never create an attack. Pair it with a real
    projectile of the same weapon and consume it at most once.
    """
    import combat
    f, pos = s.feats, _point(position)
    ammo = s.ammo.get(s.slot)
    if not pos or not ammo or ammo[1] != weapon or not _live(f):
        return
    row = combat.table('WeaponData').get(weapon, {})
    if row.get('bulletID') != bullet or row.get('gunType') not in (PISTOL, GRENADE):
        return
    p = _state(f)
    p['solar_ground'] = (f.now(), s.slot, weapon, bullet, pos)


def _ground(f, item):
    point = f.passive.get('solar_ground')
    if point and point[1:4] == (item['slot'], item['weapon'], item['bullet']):
        del f.passive['solar_ground']
        if 0. <= f.now() - point[0] <= .2:
            return point[4]


def _shot(s, cid, bullet):
    import combat, cn_tarik_mastery
    ammo = s.ammo.get(s.slot)
    if not ammo or s.slot not in SLOTS:
        return
    row = combat.table('WeaponData').get(ammo[1], {})
    kind = row.get('gunType')
    if kind not in (PISTOL, GRENADE) or row.get('bulletID') != bullet:
        return
    f = s.feats
    p = _state(f)
    projectiles = p.setdefault('solar_projectiles', {})
    if cid in projectiles:
        return
    item = projectiles[cid] = dict(slot=s.slot, kind=kind, weapon=ammo[1], bullet=bullet,
                                   done=False, active=cn_tarik_mastery.active(f))
    item['pos'] = _ground(f, item)
    if len(projectiles) > 64:
        del projectiles[next(iter(projectiles))]


def impact(s, cid, data, *, end=False):
    """After the direct hits have committed, dispatch a single mastery blast."""
    f = s.feats
    item = f.passive.get('solar_projectiles', {}).get(cid)
    if not item or item['done'] or not _live(f):
        return
    pos = item['pos']
    if not pos and item['kind'] == GRENADE:
        # On the CN launcher the physical projectile already exists when
        # its impact is reported, just ahead of the blast or end packet.
        pos = _ground(f, item)
    if data:
        pos = _point(data.get(7)) or _point(data.get(27)) or pos
        if data.get(71) == 1 or item['kind'] == PISTOL:
            # A splash victim is not the centre of the grenade.
            pos = next((q for h in data.get(16, ()) if isinstance(h, dict)
                        and (q := _point(h.get(27)))), pos)
    if not (pos or end):
        return
    item['done'] = True
    if pos and item['active']:
        import cn_tarik_mastery
        cn_tarik_mastery.on_impact(f, pos, cid, item['slot'], item['kind'], fired_active=True)


def standalone_impact(s, hit, grenade):
    """Direct server shots have no effect record or terrain packet."""
    import cn_tarik_mastery
    f = s.feats
    cid = f.volley
    if (grenade or cid is None or cid in f.passive.get('solar_projectiles', {})
            or not cn_tarik_mastery.active(f)):
        return
    pos = _point(hit.get(27))
    if not pos:
        return
    seen = f.passive.setdefault('solar_standalone', {})
    key = (s.slot, cid)
    if key in seen:
        return
    seen[key] = True
    if len(seen) > 64:
        del seen[next(iter(seen))]
    cn_tarik_mastery.on_impact(f, pos, cid, s.slot, _gun_type(s))


def event(s, command, data):
    """Player-owned 395 sends a capsule contact and an end point, no 874.

    The CN end packet (11, field 7) accounts for impacts with scenery.
    Never project a rocket to an invented location if that packet is missing.
    """
    if command not in (2, 11, 15) or not isinstance(data, dict) or not _live(s.feats):
        return
    f, a = s.feats, s.abilities
    cid = data.get(1)
    if type(cid) is not int:
        return
    if command == 2 and 14 in data and cid not in a.spells:
        _shot(s, cid, data[14])
        return
    if command == 15:
        # Even terrain-only shots close with CMD 15 (no CMD_HIT).
        impact(s, cid, None, end=True)
        return
    if a.skills.get(cid) == BLADES and a.spells.get(cid) in (661, 662):
        pending = f.passive.get('solar_return')
        if pending is not None:
            if command == 2:
                pending.add(cid)
            elif cid in pending and _point(data.get(7)):
                import cn_tarik_mastery
                f.passive.pop('solar_return')
                cn_tarik_mastery.activate(f)
        return
    batch = f.passive.get('solar_splits')
    if not batch or not _range(s) or f.now() >= batch['expires']:
        return
    children = batch['children']
    if a.skills.get(cid) != VORTEX:
        return
    if command == 2:
        parent, spell = data.get(3), a.spells.get(cid)
        if spell == 874 and len(batch['native']) < batch['cap']:
            if parent in children:
                batch['native'][cid] = parent
            elif a.spells.get(parent) in (402, 414):
                batch['native'][cid] = None
            return
        if (spell != 395 or cid in children or len(children) >= batch['cap'] or
                a.spells.get(parent) not in (402, 414)):
            return
        origin, direction = _point(data.get(106)), _point(data.get(107))
        if not origin or not direction or not math.isclose(math.hypot(*direction), 1., abs_tol=.005):
            return
        children[cid] = dict(origin=origin, direction=direction, contacts={})
    elif cid in children and 'end' not in children[cid]:
        child, end = children[cid], _point(data.get(7))
        if not end:
            return
        delta = tuple(x-y for x, y in zip(end, child['origin']))
        if (math.hypot(delta[0], delta[2]) > _n(f, 'a2_10') + .05 or
                sum(x*y for x, y in zip(delta, child['direction'])) < -.05):
            return
        # Let a native explosion in this or the next RPC take precedence.
        child.update(end=end, due=f.now() + .05)


def contact(a, effect, target, hit):
    """Record 395 touches. Return True only to consume a non-damaging carrier
    or a duplicate explosion. Let native 874 use its normal damage path.
    """
    spell = a.spells.get(effect)
    if spell not in (395, 874) or a.skills.get(effect) != VORTEX:
        return False
    s, f = a.session, a.session.feats
    if not _range(s) or not _live(f):
        return False
    batch = f.passive.get('solar_splits')
    if not batch or f.now() >= batch['expires']:
        return False
    children = batch['children']
    if spell == 395:
        child = children.get(effect)
        if child and hit and 'end' not in child:
            enemy = s.enemies.find(target)
            if enemy and not enemy.immune and not s.guarded(target) and s.monsters.get(target, 0.) > 0:
                child['contacts'][target] = enemy
        return True
    if not children:
        return False
    parent = batch['native'].get(effect)
    settled = batch['settled']
    if parent is None:
        # If the client associates 874 with the root instead of the child,
        # prefer native hits for this victim and suppress any pending fallback.
        if any((cid, target) in settled for cid in children):
            return True
        batch['unmatched'].add(target)
    key = (parent if parent is not None else effect, target)
    if key in settled or sum(victim == target for _, victim in settled) >= batch['cap']:
        return True
    settled.add(key)
    return False


def _finish_splits(f, p, now):
    s, batch = f.session, p['solar_splits']
    if not _range(s) or now >= batch['expires']:
        p.pop('solar_splits', None)
        return
    for cid, child in batch['children'].items():
        if now + EPS < child.get('due', math.inf):
            continue
        child.pop('due')
        for target, enemy in child['contacts'].items():
            pos = _point(s.places.get(target))
            if (target in batch['unmatched'] or (cid, target) in batch['settled'] or
                    enemy is not s.enemies.find(target) or
                    s.monsters.get(target, 0.) <= 0 or enemy.immune or s.guarded(target) or
                    not pos or math.dist(pos, child['end']) > _n(f, 'a2_11') + EPS):
                continue
            batch['settled'].add((cid, target))
            _explode(f, target, pos)


def _explode(f, target, pos):
    """Only the range fallback uses this path. A real 874 wins if present."""
    import combat
    s = f.session
    raw = _n(f, 'a2_12')
    amount = raw * s.combat.skilled(s.abilities.place(VORTEX)) * s.traits.skill(target, VORTEX, 874)
    ctx = dict(skill_id=VORTEX, spell=874)
    s.damage(target, {combat.KEY_HIT_POS: [pos[0], pos[1] + 1., pos[2]]},
             amount, how=VORTEX, tariq=ctx)
    if ctx.get('damage', 0.) > 0:
        f.passive['solar_split_hits'] += 1
        s.traits.landed(target, VORTEX, raw)


def dealt(f, target, ctx, damage):
    """Called after mitigation but before a possible death consumes the mark."""
    if damage > 0 and math.isfinite(damage):
        ctx.update(target=target, damage=damage)
        if not ctx.get('secondary'):
            hit(f, ctx, damage)


def killed(f, target):
    if target in f.death_marks:
        import cn_tarik_mastery
        cn_tarik_mastery.killed(f, target)
