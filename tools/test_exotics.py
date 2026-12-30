"""What exotic weapons do by themselves, their catalysts and talents, in simulated fights: python -I tools/test_exotics.py

Needs your own runtime/tables, see simfight.py."""
import os
import random
import sys
import types

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: dis.py here is not the one of Python
import simfight  # noqa: E402
from simfight import check, clock, combat, done  # noqa: E402

M, N, FAR = b"M" * 16, b"N" * 16, b"F" * 16
common = next(k for k, v in combat.table("BasePrefab/MonsterPrefab").items() if v.get("numericTier", 1) == 1 and v.get("DifficultyTemplate"))
dice = random.random


def fight(weapon, *names, nodes=None, talent=0):
    """With this weapon in his hands: these perks, {group: last node} of its catalyst, and the tier of its third slot. Two enemies near, one far."""
    clock[0] += 1000
    random.random = lambda: 0.999
    s = simfight.session()
    s.combat.props()
    s.weapons = {"U": {"weaponID": weapon, "perkList": list(names), "level": 1}, "V": {"weaponID": "aw03a04", "perkList": [], "level": 1}}
    s.avatar["catalysts"] = {weapon: nodes or {}}
    if talent:
        s.resonance.state["slots"][weapon] = {"3": {"isUnlocked": True, "starLevel": talent, "fixedAffix": {"affixId": 0, "value": 0}, "randomAffixList": []}}
    size, rest = combat.magazine(weapon)
    s.slot, s.ammo = "kinetic", {"kinetic": ["U", weapon, size, rest or 100], "energy": ["V", "aw03a04", 1, 500]}
    s.perks.reset()
    s.foes = {}
    for monster, x in ((M, 5.0), (N, 8.0), (FAR, 60.0)):
        s.foes[monster] = types.SimpleNamespace(prefab_id=common, pos=[x, 0.0, 0.0], walker=None, eid=monster, immune=False)
        s.monsters[monster] = s.full[monster] = 1e6
        s.places[monster] = s.foes[monster].pos
    s.enemies.find = s.foes.get
    s.dealt = []
    s.combat.strength = lambda mine, explosion, prefab, hit, share=1.0, closed=(): (100.0 * share, bool(hit.get("weak")))
    s.damage = lambda monster, hit, amount, weak=False, how=None, **more: s.dealt.append((monster, amount, how))
    return s


def shot(s, weak=False, monster=M, dt=0.2):
    """What one shot does, for 1 without anything."""
    clock[0] += dt
    s.perks.fire("kinetic")
    s.ammo["kinetic"][2] = max(0, s.ammo["kinetic"][2] - 1)
    s.dealt = []
    s.abilities.hit(None, monster, {})
    s.shoot(monster, {"weak": weak, combat.KEY_HIT_POS: [5.0, 0.0, 0.0]}, False)
    return s.dealt[0][1] / 100


def kill(s, weak=False, monster=N, how="weapon"):
    s.perks.killed(monster, s.foes[monster], weak, s.ammo["kinetic"][1] if how == "weapon" else how)


def reload(s):
    size = combat.magazine(s.ammo["kinetic"][1])[0]
    s.perks.reloaded("kinetic")
    s.ammo["kinetic"][2] = size


def node(weapon, *wanted):
    """The state of a catalyst that has these nodes unlocked, whatever comes with them."""
    s = simfight.session()
    groups = [str(group) for group in combat.table("WeaponCatalystNodeData")]
    for group in groups:
        for last in range(1, 9):
            s.avatar["catalysts"] = {weapon: {group: last}}
            if set(wanted) <= {*s.catalysts.perks(weapon)}:
                return {group: last}
    found = {}
    for one in wanted:
        found.update(node(weapon, one) if len(wanted) > 1 else {})
    assert found, wanted
    return found


# Concerto: each kill 20 % more, four times, until he dies; with it a kill fills the magazine
s = fight("aw07s01")
check("Concerto: nothing yet", shot(s), 1.0)
kill(s)
check("Concerto: the first kill fills nothing", s.ammo["kinetic"][2], combat.magazine("aw07s01")[0] - 1)
check("Concerto: one kill", shot(s), 1.2)
kill(s)
check("Concerto: with Vivid the magazine is full again", s.ammo["kinetic"][2], combat.magazine("aw07s01")[0])
for _ in range(4):
    kill(s)
check("Concerto: at most four", shot(s), 1.8)
clock[0] += 60
check("Concerto: it lasts", shot(s), 1.8)
s.perks.died()
check("Concerto: until he dies", shot(s), 1.0)
kill(s, how=1)
check("Concerto: not by an ability", shot(s), 1.0)
s = fight("aw07s01", nodes=node("aw07s01", "ctaw07s01"))
kill(s)
check("Concerto: the catalyst", shot(s), 1.25)
s = fight("aw07s01", talent=3)
for _ in range(20):
    shot(s)
check("Concerto: the talent, 20 bullets, and 10 % more for each", shot(s), 1.3)
s = fight("aw07s01", talent=1)
for _ in range(38):
    shot(s)
check("Concerto: 40 at the first tier", shot(s), 1.0)
check("Concerto: 3 % there", shot(s), 1.23)

# SUROS Regime: the second half of the magazine
s = fight("aw01s02")
size = combat.magazine("aw01s02")[0]
check("SUROS: first half", shot(s), 1.0)
s.ammo["kinetic"][2] = size // 2 + 1
check("SUROS: the last of the first half", shot(s), 1.0)
check("SUROS: second half", shot(s), 1.5)
s.combat.hurt = clock[0]
kill(s)
check("SUROS: health only now and then", s.combat.hurt, clock[0])
random.random = lambda: 0.0
kill(s)
check("SUROS: and then it does", s.combat.hurt < clock[0], True)
reload(s)
check("SUROS: without the node a reload ends it", shot(s), 1.0)

# Until Its Eternal Death: Judgment
s = fight("aw08s05")
check("Judgment: the first hit", shot(s, True), 1.0)
check("Judgment: one", shot(s), 1.2)
check("Judgment: not for others", shot(s, monster=N), 1.0)
for _ in range(7):
    shot(s, True)
check("Judgment: at most five", shot(s), 2.0)
clock[0] += 8
check("Judgment: gone after 8 seconds", shot(s), 1.0)
s = fight("aw08s05", nodes=node("aw08s05", "ctaw08s05"))
for _ in range(5):
    shot(s, True)
kill(s, monster=M)
check("Judgment: spreads, three at most", s.exotics.stacks(N), 3)
check("Judgment: only near", s.exotics.stacks(FAR), 0)

# Manifesto: it burns, every quarter of a second for five seconds
s = fight("aw07s02")
shot(s)
s.dealt = []
base = combat.weapon("aw07s02")[1]["maxHitDamageMonster"] * combat.better(s.weapons["U"])
for _ in range(70):
    clock[0] += 0.1
    s.exotics.tick(clock[0])
check("Manifesto: twenty times half", sum(amount for _, amount, _ in s.dealt), base * 10, 1e-3)
check("Manifesto: over", len(s.exotics.fires), 0)
s = fight("aw07s02", nodes=node("aw07s02", "ctaw07s02"))
shot(s)
kill(s, monster=M)
check("Manifesto: the fire goes over to who is near", sorted(s.exotics.fires) == [N], True)
s = fight("aw07s02", talent=3)
s.ammo["kinetic"][2] = 0
s.perks.reloaded("kinetic")
check("Manifesto: the talent makes it faster", s.exotics.hands()["incFireSpeed@add@Exotic@kinetic"], 0.3)

# Crimson: the last of three
s = fight("aw08s02", nodes=node("aw08s02", "ctaw08s02"))
check("Crimson: each third one", [round(shot(s), 3) for _ in range(6)] == [1, 1, 1.3, 1, 1, 1.3], True)
s = fight("aw08s02", nodes=node("aw08s02", "ctaw08s02"), talent=3)
for _ in range(9):
    shot(s, True)
check("Crimson: the talent, for the first two", [round(shot(s), 3) for _ in range(3)] == [1.3, 1.3, 1.3], True)

# Izanagi's Burden, Jötunn, Monte Carlo
s = fight("aw10s02", "e218")
shot(s, True)
kill(s, True)
check("Izanagi: a bullet", s.ammo["kinetic"][2], combat.magazine("aw10s02")[0])
check("Izanagi: precise ones hurt twice as much", shot(s, True), 2.0)
check("Izanagi: others do not", shot(s), 1.0)
s = fight("aw04s02", "e219")
kill(s)
reload(s)
check("Jötunn: a third after one kill", shot(s), 1.15)
check("Jötunn: the other weapon is loaded", s.ammo["energy"][2], combat.magazine("aw03a04")[0])
s = fight("aw10s04", nodes=node("aw10s04", "ctaw10s04_01"))
kill(s, True)
check("Cloudstrike: precise ones after a bolt", shot(s, True), 1.3)
clock[0] += 5
check("Cloudstrike: for five seconds", shot(s, True), 1.0)

# Sweet Business: longer and longer
s = fight("aw01s01", nodes=node("aw01s01", "ctaw01s01_02"))
found = [round(shot(s, dt=0.1), 3) for _ in range(45)]
check("Sweet Business: at once", found[0], 1.0)
check("Sweet Business: two seconds", found[25], 1.25)
check("Sweet Business: four seconds", found[-1], 1.5)
check("Sweet Business: a pause", shot(s, dt=1.0), 1.0)
random.random = dice
done()
