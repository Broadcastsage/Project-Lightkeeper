"""Energies, stacks and what comes after a hit (server/kits.py), in simulated fights: python -I tools/test_kits.py

Needs your own runtime/tables, see simfight.py."""
import asyncio
import math
import os
import sys
import types

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: dis.py here is not the one of Python
import simfight  # noqa: E402
from simfight import check, clock, combat, done  # noqa: E402
import abilities  # noqa: E402
import kits  # noqa: E402
import relics  # noqa: E402
import traits  # noqa: E402

M, N, FAR = b"M" * 16, b"N" * 16, b"F" * 16  # 10 metres before him, 2 metres beside that one, and 60 metres away
PLACES = {M: (0.0, 0.0, 10.0), N: (2.0, 0.0, 10.0), FAR: (0.0, 0.0, 60.0)}
PREFABS = combat.table("BasePrefab/MonsterPrefab")
COMMON, ELITE, BOSS = (next(k for k, v in PREFABS.items() if v.get("numericTier", 1) == tier) for tier in (1, 2, 4))
ARMS = combat.table("WeaponData")
value = traits.number
asyncio.get_running_loop = lambda: types.SimpleNamespace(call_later=lambda *args: None, create_task=lambda one: one.close())  # who dies lies there


def gun(kind):
    return next(k for k in ARMS if kits.kind_of(k) == kind and max(combat.weapon(k)[1].get(name, 0) for name in ("maxHitDamageMonster",
                                                                                                             "maxExplosiveDamageMonster")) > 5)


def hero(role, talent=(), trait=(), mastery=0, halo=0, kind=kits.AUTO, prefab=COMMON, life=1e9):
    s = simfight.session(role)
    s.artifacts.places = lambda r: {}
    levels = {**{60 + n: 1 for n in talent}, **{50 + n: 1 for n in trait}, **{41 + n: 1 for n in range(mastery)}, **{one: 1 for one in [*relics.HALO][:halo]}}
    s.avatar["roles"] = {role: {"primeLevel": 0, "reliquaryData": {"levelData": {str(place): 1 for place in levels}}}}
    s.relics.levels = {role: {**{place: int(place in relics.AT_FIRST) for place in relics.FIELDS}, **levels}}
    s.combat.props()
    s.landed, s.reads, s.yaw = True, 0, 0.0
    s.combat.depth, s.arrived = -math.inf, True
    s.weapons = {"W": {"weaponID": gun(kind), "level": 60, "enhanceLevel": 0}}
    s.ammo, s.slot = {"kinetic": ["W", gun(kind), 10, 500]}, "kinetic"
    group = types.SimpleNamespace(members=[])
    for eid, spot in PLACES.items():
        group.members.append(types.SimpleNamespace(eid=eid, prefab_id=prefab, pos=spot, walker=None, immune=False, bursts=False, parts=[], session=s, led=False,
                                                   dazed=0.0, way=[], yaw=0.0))
        s.monsters[eid], s.full[eid], s.places[eid] = life, life, list(spot)
        s.guids[eid] = len(s.guids) + 1
    s.enemies.groups = [group]
    s.enemies.find = lambda eid: next((one for one in group.members if one.eid == eid), None)
    s.abilities.first(role, gun(kind))
    s.traits.reset()
    s.kit = s.traits.kit
    clock[0] += 100
    return s


def lost(s, monster, do):
    before = s.monsters[monster]
    do()
    return before - s.monsters[monster]


def cast(s, skill):
    s.abilities.cast(skill, 1)


def hit(s, skill, spell, monster=M):
    s.abilities.skills[5], s.abilities.spells[5] = skill, spell
    s.abilities.hit(5, monster, {combat.KEY_HIT_POS: list(PLACES[monster])})


def shoot(s, monster=M, weak=False):
    s.shoot(monster, {combat.KEY_HIT_POS: list(PLACES[monster])}, weak)
    clock[0] += 0.11


def wait(s, seconds):
    end = clock[0] + seconds
    while clock[0] < end - 1e-6:
        clock[0] += 0.05
        s.traits.tick(clock[0])


# ---- everybody with everything: no error, and nothing that does not end ----
WEAPONS = {"h102": (14, 15), "h103": (7, 9), "h104": (3, 10), "h105": (8, 5), "h108": (2, 16), "h109": (11, 20), "h115": (14, 15), "h202": (2, 16),
           "h204": (6, 12), "h205": (4, 9), "h206": (14, 13), "h207": (1, 12), "h210": (3, 20), "h211": (3, 5), "h301": (1, 12), "h303": (8, 9),
           "h305": (6, 20), "h308": (1, 13), "h309": (11, 5), "h310": (3, 10), "h312": (8, 10)}
SPELLS = {"h102": {42: (924, 928), 41: (48,), 43: (960,)}, "h103": {219: (871, 2065), 218: (170,), 220: ()}, "h104": {1814: (1218,), 1813: (), 1815: (), 1816: ()},
          "h105": {1652: (1028,), 205: ()}, "h108": {2029: (1434,), 2212: (), 2374: (1652,)}, "h109": {2620: (1788,), 2621: (375,), 2622: ()},
          "h115": {1414: (754, 950), 1415: (944,), 1416: (804,)}, "h202": {1774: (), 1779: (1103,), 1788: (1135, 1405)}, "h204": {1811: (1173,), 228: (214,), 229: ()},
          "h205": {2525: (1756,), 2522: (1712,), 2540: (1730,)}, "h206": {1632: (947, 952), 1638: (), 1640: ()}, "h207": {2133: (), 2147: (1572,), 2151: ()},
          "h210": {1146: (675,), 1147: (665,), 1148: (664,)}, "h211": {1387: (), 227: (748, 905), 1389: (1135, 1090)}, "h301": {979: (596,), 950: (), 951: (), 952: ()},
          "h303": {1896: (1474, 436), 1895: (1148,), 385: ()}, "h305": {1635: (940,), 1627: (), 1728: (426,)}, "h308": {1792: (1143,), 1743: (1284,), 1781: (1245,)},
          "h309": {1055: (622,), 1060: (), 2805: (125, 1972), 233: ()}, "h310": {737: (), 217: (), 481: (428, 463)}, "h312": {837: (), 855: (478, 476), 857: ()}}
for role, skills in SPELLS.items():
    check(f"{role}: a kit of its own", type(hero(role).kit) is not kits.Kit, 1)
    for prefab, life in ((COMMON, 1e9), (BOSS, 1e9), (ELITE, 3000.0)):
        for kind in WEAPONS[role]:
            s = hero(role, range(1, 7), (1, 2, 3), 5, 3, kind, prefab, life)
            for turn in range(3):
                for skill, spells in skills.items():
                    cast(s, skill)
                    for spell in spells or (-1,):
                        for monster in (M, N):
                            hit(s, skill, spell, monster)
                    for weak in (False, True, False):
                        shoot(s, weak=weak)
                        shoot(s, N, weak)
                    s.traits.hurt(M, 0.1)
                    s.traits.absorb(100.0)
                    s.traits.reloaded("kinetic")
                    wait(s, 1.5)
            for monster in (M, N):
                if s.monsters[monster] > 0:
                    s.kit.deal(monster, 1e12, next(iter(skills)))
            wait(s, 100)
            check(f"{role}: nothing is left to happen", len(s.kit.fields), 0)
            guard = s.traits.guard
            check(f"{role}: guard {guard}", 0 < guard <= 1, 1)
            check(f"{role}: numbers", all(math.isfinite(one) for one in [*s.monsters.values(), *s.combat.life.values()]), 1)
            check(f"{role}: energy", all(0 <= one <= s.kit.full(skill) for skill, one in s.kit.amounts.items()), 1)

# ---- charges ----
for role, rows in kits.CHARGES.items():
    for skill, (base, which, then) in rows.items():
        many = {(): max(1, int(kits.number(base)))}
        if which:
            many[(which,)] = int(kits.number(then))
        for has, want in many.items():
            s = hero(role, [n for n in has if n > 0], [-n for n in has if n < 0])
            slot = s.abilities.known["Slot_slotData"].get(abilities.info(skill)["FireType"])
            if slot and slot["skillID"] == skill:
                check(f"{role} {skill} {has}: charges", slot["maxEnergy"] / abilities.info(skill)["maxEnergy"], want)

# ---- numbers of each ----


def near(name, got, want):
    check(name, got / want, 1, 1e-3)


s = hero("h102", mastery=1)
cast(s, 42)
hit(s, 42, 924)
check("102: a stack for a blast", s.kit.many("rebirth"), 1)
near("102: Neutron Rebirth", lost(s, N, lambda: shoot(s)), s.kit.leveled("b1_07") * s.kit.power(N))
check("102: it is used up", s.kit.many("rebirth"), 0)
check("102: then nothing", lost(s, N, lambda: shoot(s)), 0)

s = hero("h103", trait=(1,), kind=kits.SHOTGUN)
s.kit.spirit(PLACES[M])
check("103: a spirit waits", len(s.kit.lying), 1)
s.position = PLACES[M]
wait(s, 0.1)
check("103: picked up", s.kit.energy, 1)
s.position = (0.0, 0.0, 0.0)
cast(s, 219)
near("103: and sent out", lost(s, M, lambda: wait(s, 2)), s.kit.leveled("a1_05") * s.kit.power(M, 219))

s = hero("h104", kind=kits.SCOUT)
cast(s, 1814)
for _ in range(3):
    shoot(s)
check("104: Dusk Flare", s.kit.amounts[1980], 3 * value("104_b1_01"))
check("104: the other one", s.kit.amounts[2851], 3 * value("104_b1_01") * value("104_a2_01"), 1e-3)

s = hero("h105", mastery=1, kind=kits.HAND_CANNON)
s.kit.calm = 100.0
s.traits.reloaded("kinetic")
shoot(s)
near("105: a Mini Missile", lost(s, M, lambda: wait(s, 1)), s.kit.leveled("g1_01") * s.kit.power(M))

s = hero("h108", mastery=1)
hit(s, 2029, 1434)
first = lost(s, M, lambda: shoot(s))
for _ in range(int(value("108_g1_07")) - 2):
    shoot(s)
near("108: an Accident", lost(s, M, lambda: shoot(s)) - first, s.kit.leveled("g1_05") * s.kit.power(M))

s = hero("h109", mastery=1)
hit(s, 2621, 375)
check("109: Passive Energy", s.kit.points, 1)
wait(s, 0.1)
check("109: becomes an Overshield and a Weave", s.kit.many("weave"), 1)
near("109: Ionic Cascade", lost(s, N, lambda: shoot(s)), s.kit.leveled("g1_02") * s.kit.power(N))

s = hero("h115", mastery=1, kind=kits.ROCKETS)
hit(s, 1415, 944)
before = s.kit.energy
shoot(s)
check("115: Annihilating Light", s.kit.energy - before >= value("115_b1_02"), 1)
near("115: a Volatile Blast", lost(s, N, lambda: s.kit.deal(M, 1e12, 1400)), s.kit.leveled("g1_03") * s.kit.power(N))

s = hero("h202", mastery=1)
check("202: no barrier", lost(s, N, lambda: shoot(s)), 0)
cast(s, 1774)
check("202: through the barrier, to others, too", lost(s, N, lambda: shoot(s)) > 0, 1)

s = hero("h204", mastery=1, kind=kits.SMG)
s.traits.hurt(M, 0.1)
check("204: Rage", s.kit.energy > 0, 1)
check("204: Retribution", s.kit.shot(M, gun(kits.SMG), False), value("204_g1_03"))
cast(s, 1811)
check("204: Rage is used", s.kit.energy, 0)

s = hero("h205", mastery=1)
hit(s, 2522, 1712)
near("205: Aftermath", lost(s, N, lambda: shoot(s)), s.kit.leveled("b1_03") * s.kit.power(N))

s = hero("h206", mastery=1, kind=kits.GRENADES)
s.kit.amounts[1643] = 100.0
near("206: split shells", lost(s, N, lambda: shoot(s)), 3 * s.kit.leveled("g1_01") * s.kit.power(N))
cast(s, 1638)
check("206: Engulf takes it all", s.traits.absorb(500.0), 0)

s = hero("h207", mastery=1)
cast(s, 2133)
shoot(s)
near("207: Scorched", lost(s, M, lambda: wait(s, value("207_b1_02"))), s.kit.each * s.kit.power(M) * s.kit.burning[M][0])

s = hero("h210", mastery=1, kind=kits.SCOUT)
s.kit.gain(100)
shoot(s)
check("210: a Sacred Flame", len(s.kit.flames), 1)

s = hero("h210", trait=(1,))
s.kit.flame((0.0, 0.0, 2.0))
cast(s, 1146)
wait(s, 6.1)
known = s.abilities.known["SkillLite_skillData"]
check("210: another wall for a flame", known[1161]["button"], abilities.info(1146)["buttonEnum"])
cast(s, 1161)
check("210: it takes the flame", len(s.kit.flames), 0)
check("210: and stands", len(s.kit.walls), 1)
check("210: only one", known[1161]["button"], 0)

s = hero("h206", (2,), kind=kits.GRENADES)
s.abilities.recharge(1638, 0.0)
shoot(s)
kind = abilities.info(1638)["FireType"]
check("206: hits recharge Engulf", s.abilities.charged[kind][0], 100 * value("206_t3_02"))

s = hero("h115", (3,), (2,))
s.traits.converge("115_p2_01")
one = hero("h115", (), (2,))
one.traits.converge("115_p2_01")
check("115: a stronger Overshield", s.overshield.now / one.overshield.now, 1 + value("115_t3_01"), 0.01)

s = hero("h211", mastery=1, kind=kits.SCOUT)
plain = lost(s, M, lambda: shoot(s))
cast(s, 1387)
near("211: through the barrier", lost(s, M, lambda: shoot(s)), plain * (1 + value("211_g1_01")))

s = hero("h301")
s.kit.gain(10)
near("301: Night Energy", lost(s, M, lambda: s.kit.night_blade(M, 951)), 10 * value("301_b1_01") * s.kit.power(M, 951))
check("301: used up", s.kit.energy, 0)

s = hero("h303", mastery=1, kind=kits.HAND_CANNON)
check("303: it begins full", s.kit.energy, s.kit.full())
plain = lost(s, M, lambda: shoot(s))
cast(s, 1895)
near("303: Welling Light", lost(s, M, lambda: shoot(s)), plain * (1 + value("303_g1_03")))

s = hero("h305")
cast(s, 1627)
check("305: a Clone", len(s.kit.clones), 1)
check("305: protects him", s.kit.guard >= 0, 1)
check("305: attacks", lost(s, M, lambda: wait(s, 1.3)) + lost(s, N, lambda: wait(s, 1.3)) > 0, 1)

s = hero("h308")
wait(s, 3.05)  # four times, the first at once
check("308: Lupine Nature", s.kit.energy, 4 * value("308_b1_06"))
s.kit.gain(200)
cast(s, 1743)
check("308: the strike is stronger", s.kit.ability(M, 1743, 1284), 1 + value("308_b1_02"))

button = lambda s, skill: s.abilities.known["SkillLite_skillData"][skill]["button"]  # noqa: E731
for trait, flames in ((), 1792), ((1,), 1053):
    s = hero("h308", trait=trait)
    s.kit.nature(500)
    check("308: the enhanced strike is on the button", (button(s, 1743), button(s, 1052)) == (0, 9), 1)
    check(f"308: and the flames with the trait {trait}", button(s, flames), 10)
    s.abilities.hold(gun(kits.GRENADES))
    check("308: also after another weapon", button(s, 1052), 9)
    cast(s, 1052)
    check("308: used", (s.kit.energy, button(s, 1743), button(s, 1052), button(s, 1792)) == (0, 9, 0, 10), 1)
    check("308: it costs a use of the strike", s.abilities.energy(50), 0)
    check("308: and hits harder", s.kit.ability(M, 1052, 1283), 1 + value("308_b1_02"))

s = hero("h301")
cast(s, 950)
check("301: a second use", (button(s, 950), button(s, 951)) == (0, 9), 1)
cast(s, 951)
check("301: only one", (button(s, 950), button(s, 951)) == (9, 0), 1)
cast(s, 950)
wait(s, value("301_a1_02") + 0.1)
check("301: not after it", button(s, 950), 9)

s = hero("h309")
cast(s, 1055)
check("309: a drone", s.kit.drone(1055), 1)
check("309: more damage", s.kit.always(M), value("309_a1_08"))
check("309: it shoots", lost(s, M, lambda: wait(s, 1.1)) > 0, 1)

s = hero("h310")
hit(s, 737, -1)
check("310: Shadow's Curse", s.kit.always(M), value("310_a1_10"))
shoot(s)
check("310: Shadow Energy", s.kit.energy > 0, 1)

s = hero("h312", mastery=1, kind=kits.HAND_CANNON)
cast(s, 855)
hit(s, 855, 478)
check("312: pinned", s.kit.pinned[M][1], value("312_g1_01"))
shoot(s)
check("312: Electrostatic Energy", s.kit.pinned[M][1], value("312_g1_01") - value("312_g1_02"))
cast(s, 837)
check("312: points", s.kit.score, value("312_a1_05"))
check("312: they take a hit", s.traits.absorb(1.0), 0)


# ---- what is seen, what others get of it, how fast he is (server/scenery.py, Traits.favor and hands) ----
def seen(*args, **kwargs):
    """Somebody whose client draws what the server says: sent is what it has got."""
    s = hero(*args, **kwargs)
    s.guids[s.avatar_id], s.space_id, s.sent = 1, 1, []

    def make(cls, props, spot, old=None):
        s.made = getattr(s, "made", 0) + 1
        name = b"E%015d" % s.made
        s.guids[name] = s.made + 1
        s.in_space[name] = 1
        s.sent.append((cls, props))
        return name
    s.create_in_space = make
    s.remove_entity = lambda name: (s.guids.pop(name, None), s.in_space.pop(name, None))
    s.entity_call = lambda name, *args, **kwargs: s.sent.append((name, args))
    s.set_props = lambda name, props: s.sent.append((name, props))
    s.call = lambda *args, **kwargs: None
    return s


def told(s, skill, spot, way=(0.0, 0.0, 1.0)):
    s.traits.told({64: [1, "", skill], 205: {0: 17, 13: {"pos": list(spot), "direction": list(way)}}})


def together(one, other):
    one.others.seen, other.others.seen = lambda: [other], lambda: [one]


def shot_at(s, key, damage=100.0):
    s.traits.scenery.shot(key, s.enemies.find(M), damage, "MS", s)


for talent, more in (((), 0), ((3,), value("202_t3_11"))):
    s = seen("h202", talent)
    cast(s, 1774)
    told(s, 1774, (1.0, 0.0, 5.0))
    wall = s.traits.scenery.all[("wall", 1)]
    check(f"202: health of the barrier, talent {talent}", wall.life, s.kit.leveled("a1_02") * (1 + more), 1e-3)
    check("202: it is where the client says", wall.spot == (1.0, 0.0, 5.0), 1)
    check("202: a row of the client", sum(name == "SummonedShieldEntity" and props["skillShieldID"] == 48 and props["camp"] == 2 for name, props in
                                          (one for one in s.sent if isinstance(one[1], dict))), 1)
    before = wall.life
    shot_at(s, ("wall", 1))
    check("202: a bullet costs it", before - wall.life, 100 * s.combat.harder(s.enemies.find(M)), 1e-3)
    shot_at(s, ("wall", 1), 1e9)
    check("202: broken", (len(s.kit.walls), len(s.traits.scenery.all), len(s.in_space)) == (0, 0, 0), 1)
s = seen("h202")
cast(s, 1774)
wait(s, 3.0)
check("202: the client says nothing", ("wall", 1) in s.traits.scenery.all, 1)
wait(s, value("202_a1_03"))
check("202: its time is over", len(s.traits.scenery.all), 0)
for wrong in ({}, {64: 5, 205: 5}, {64: [1, "", 1774], 205: {13: {"pos": "x"}}}, {64: [1, "", 1774], 205: {13: {"pos": [1.0, 2.0]}}},
              {64: [1, "", 1774], 205: {13: {"pos": [1e9, 0.0, 0.0]}}}, {64: [1, "", 1774], 205: {13: {"pos": [math.nan, 0.0, 0.0]}}}):
    s = seen("h202")
    cast(s, 1774)
    s.traits.told(wrong)
    check("202: nonsense about its place", len(s.kit.waits), 1)

for talent, more in (((), 0), ((5,), value("109_t5_01"))):
    s = seen("h109", talent)
    cast(s, 2620)
    told(s, 2620, (0.0, 0.0, 10.0))
    check(f"109: health of the cage, talent {talent}", s.traits.scenery.all["cage"].life, s.kit.leveled("a1_04") * (1 + more), 1e-3)
    shot_at(s, "cage", 1e9)
    check("109: the cage is broken", s.kit.cage is None, 1)
s = seen("h109", trait=(2,))
cast(s, 2622)
told(s, 2622, (0.0, 0.0, 1.0))
before = s.kit.energy
shot_at(s, "gate", 1.0)
check("109: a hit at the gate", s.kit.energy - before, s.kit.POINT)

# the Well: Dawn and Dusk
s = seen("h104", trait=(2,))
cast(s, 1814)
cast(s, 1816)
wait(s, 0.1)
told(s, 1816, (0.0, 0.0, 0.0))
check("104: Dusk", s.kit.always(M), value("104_s1_03"))
check("104: the other blessing is offered", s.kit.WELL in s.kit.offered, 1)
cast(s, 1877)
check("104: Dawn", (s.traits.dusk is False, s.kit.always(M)) == (True, 0.0), 1)
wait(s, value("104_p2_01") + 0.2)
cast(s, 1877)
check("104: Dusk again", s.kit.always(M), value("104_s1_03"))
wait(s, value("104_s1_02"))
check("104: no more of it after the Well", s.kit.WELL in s.kit.offered, 0)
s = seen("h104")
cast(s, 1816)
check("104: not without the trait", s.kit.WELL in s.kit.offered, 0)

s = seen("h104", trait=(2,))
s.traits.scenery.effect("x", "e", (0.0, 0.0, 0.0), 5.0)
played = lambda: [args[4] for name, args in s.sent if name == "SFX.PlayEffectInWorldByServer"]
wait(s, 6.0)
check("an effect of 5 seconds: pieces", len(played()), 3)
check("an effect of 5 seconds: the last one", 0.5 < played()[-1] <= 1.0, 1)
s.sent.clear()
s.traits.scenery.effect("x", "e", (0.0, 0.0, 0.0), 50.0)
s.traits.scenery.gone("x")
wait(s, 6.0)
check("an effect that is gone: no more of it", len(played()), 1)

# allies
s, ally = seen("h104", trait=(2,)), seen("h301")
together(s, ally)
plain = lost(ally, M, lambda: shoot(ally))
cast(s, 1814)
cast(s, 1816)
told(s, 1816, (0.0, 0.0, 0.0))
wait(s, 1.1)
check("104: an ally in the Well", lost(ally, M, lambda: shoot(ally)) / plain, 1 + value("104_s1_03"), 1e-5)
clock[0] += 5
check("104: and out of it", lost(ally, M, lambda: shoot(ally)) / plain, 1, 1e-5)
ally.position = (0.0, 0.0, 50.0)
wait(s, 1.1)
check("104: not far away", ally.traits.favored("harm"), 0)
ally.traits.favor("x", 2.0, pace=0.2, reloads=0.25)
hands = ally.traits.hands()
check("favor: pace", hands["incBaseSpeed@add@Kit@entity"], 0.2)
check("favor: reload", hands["reloadTime@multi@Kit@kinetic"], 1 / 1.25 - 1)
clock[0] += 2.1
check("favor: over", len(ally.traits.hands()), 0)

s = seen("h204", (4,), kind=kits.BLADE)
s.kit.stack("lit", 5.0)
check("204: swings faster", s.traits.hands()["SwingSpeedUpRatio@add@Kit@kinetic"], value("204_t4_01"))

# The client ends her Super with its dome, and finds her only by the Summon component of the dome. Other barriers do without.
for role, skill, row, owned in ("h204", 229, 1, True), ("h202", 1774, 48, False):
    s = seen(role)
    cast(s, skill)
    told(s, skill, (1.0, 0.0, 5.0))
    wait(s, 2.0)
    props = [one[1] for one in s.sent if one[0] == "SummonedShieldEntity"]
    check(f"{role[1:]}: one barrier", [one["skillShieldID"] for one in props] == [row], 1)
    check(f"{role[1:]}: its owner", props[0].get("Summon_ownerID") == (s.avatar_id.decode() if owned else None), 1)
wait(s, 30.0)

# Supers whose attacks cost less
XUAN = next(skill for skill in abilities.of("h205") if abilities.form(skill))
for role, skill, attack, talent in ("h305", 1728, 1745, 5), ("h205", XUAN, abilities.form(XUAN)["ReplaceSkills"][0], 4):
    s, other = seen(role, (talent,)), seen(role)
    for one in s, other:
        cast(one, skill)
        one.start = one.abilities.until
        clock[0] += 0.5
        cast(one, attack)
        clock[0] += 0.5
        cast(one, attack)
    check(f"{role}: the Super lasts longer", s.abilities.until - s.start > 0, 1)
    check(f"{role}: not without the talent", other.abilities.until - other.start, 0)
s, other = hero("h305", (5,)), hero("h305")
for one in s, other:
    one.abilities.skills[4] = 1745
    one.abilities.spell({abilities.KEY_SPELL: 1104, abilities.KEY_ID: 5, abilities.KEY_PARENT: 4})
first = [lost(one, M, lambda: hit(one, 1745, 1104)) for one in (s, other)]
clock[0] += 0.33
second = [lost(one, M, lambda: hit(one, 1745, 1104)) for one in (s, other)]
check("305: the final strike", first[0] / first[1], 1 + value("305_t5_02"), 1e-5)
check("305: the others", second[0] / second[1], 1, 1e-5)
s = seen("h305")
cast(s, 1627)
check("305: his Clone is seen", sum(name == "Avatar" for name, _ in s.sent), 1)
s.position = (0.0, 0.0, 80.0)
check("305: not far from it", s.kit.pace, 0.0)
s.position = s.kit.clones[0][0]
check("305: faster beside it", s.traits.hands()["incBaseSpeed@add@Kit@entity"], value("305_a1_09"))
wait(s, value("305_a1_04") + 0.1)
check("305: and gone", len(s.traits.scenery.all), 0)
done()
