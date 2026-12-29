"""What perks do to a weapon in his hands (server/handling.py): python -I tools/test_handling.py

Needs your own runtime/tables, see simfight.py."""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: dis.py here is not the one of Python
import simfight  # noqa: E402
from simfight import check, clock, combat, done  # noqa: E402
import handling  # noqa: E402
import perks  # noqa: E402

GUN = "aw01a01" if "aw01a01" in combat.table("WeaponData") else next(iter(combat.table("WeaponData")))


def armed(*names, enhanced=False):
    """Somebody with these perks on the weapon in his hands, and what his client has been told."""
    clock[0] += 1000
    s = simfight.session()
    s.combat.props()
    s.combat.life = dict(s.combat.full)
    s.weapons = {"U": {"weaponID": GUN, "perkList": list(names), "perkLevel": [int(enhanced)] * len(names), "level": 1},
                 "V": {"weaponID": GUN, "perkList": [], "level": 1}}
    size = combat.magazine(GUN)[0]
    s.slot, s.ammo = "kinetic", {"kinetic": ["U", GUN, size, 100], "energy": ["V", GUN, size, 100]}
    s.perks.reset()
    s.client = {}

    def set_attr(eid, path, value, oper=None):
        if path[0] == handling.ATTR:
            check("never the same twice", s.client.get(path[1]) == value, False)
            s.client.pop(path[1]) if value is None else s.client.update({path[1]: value})
    s.set_attr = set_attr
    s.handling.tick()
    return s


def value(s, what, how="add", slot="kinetic"):
    s.handling.tick()
    return sum(number for key, number in s.client.items() if (parts := key.split("@"))[0] == what and parts[1] == how and parts[3] == slot)


s = armed()
check("without perks", len(s.client), 0)
s = armed("102", "104")
check("aiming", value(s, "aimTime", "multi"), -0.5)
check("drawing", value(s, "switchInTime", "multi"), -0.3)
check("putting away", value(s, "switchOutTime", "multi"), -0.3)
check("only this weapon", value(s, "aimTime", "multi", "energy"), 0)
check("enhanced", value(armed("102", enhanced=True), "aimTime", "multi"), -0.65)
check("slower", value(armed("396"), "addonReloadTime"), -20)

s = armed("164", "186")
s.perks.happened(perks.KILL, "U")
check("164: a kill", value(s, "addonReloadTime"), 15)
check("186: a kill", value(s, "addonHitRange"), 6)
for _ in range(9):
    s.perks.happened(perks.KILL, "U")
check("164: five at most", value(s, "addonReloadTime"), 75)
clock[0] += perks.SHORT + 0.1
check("164: for a while", value(s, "addonReloadTime"), 0)
check("nothing is left", len(s.client), 0)

s = armed("136")
check("136: healthy", value(s, "reloadTime", "multi"), 0)
s.combat.life["hp"] = 0.4 * s.combat.full["hp"]
check("136: hurt", value(s, "reloadTime", "multi"), -0.5)
for low, high, enhanced in (0.35, 0.45, False), (0.45, 0.55, True):  # the enhanced one has its numbers in another order
    s = armed("132", enhanced=enhanced)
    s.combat.life["hp"] = high * s.combat.full["hp"]
    check("132: above", value(s, "addonOperationalCoe"), 0)
    s.combat.life["hp"] = low * s.combat.full["hp"]
    check("132: below", value(s, "addonOperationalCoe"), 30 if enhanced else 20)
    s.perks.hurt(0.1)  # reloads it, and must not fail

s = armed("203")
for _ in range(14):
    s.perks.fought(clock[0])
    clock[0] += 1
check("203: after 12 seconds of a fight", value(s, "addonReloadTime"), 15)
check("203: handling", value(s, "addonOperationalCoe"), 15)
clock[0] += perks.FIGHT
check("203: the fight is over", value(s, "addonReloadTime"), 0)

s = armed("149", "101")
s.perks.happened(perks.KILL, "U")
s.perks.happened(perks.KILL, "U")
check("149: with Rampage", value(s, "incFireSpeed"), 0.2)
s = armed("149")
s.perks.happened(perks.KILL, "U")
check("149: without", value(s, "incFireSpeed"), 0)

s = armed("207")
s.perks.loads["U"]["kills"] = 1
s.perks.reloaded("kinetic")
check("207: reloaded after a kill", value(s, "advPrecision"), 25)
check("207: aims faster", value(s, "aimTime", "multi"), -0.5)
clock[0] += 5.1
check("207: for a while", value(s, "advPrecision"), 0)

s = armed("185")
check("185: not reloaded yet", value(s, "aimTime", "multi"), 0)
s.perks.reloaded("kinetic")
check("185: the first bullet", value(s, "aimTime", "multi"), 0.5)
s.perks.loads["U"]["shots"] = 1
check("185: the others", value(s, "aimTime", "multi"), 0)

s = armed("619")
check("619: the first half", value(s, "addonHitRange") - value(s, "addonReloadTime"), 25)
s.ammo["kinetic"][2] = 1
check("619: the second half", value(s, "addonReloadTime") - value(s, "addonHitRange"), 25)
check("619: always faster", value(s, "incFireSpeed"), 0.25)

s = armed("e213")
s.perks.happened(perks.KILL, "U")
check("e213: a kill", value(s, "incFireSpeed"), 0.15)
s.perks.reloaded("kinetic")
check("e213: until he reloads", value(s, "incFireSpeed"), 0)

# ---- every number is in the tables, and every enhanced form has all that its plain one has ----
items = combat.table("PerkItemData")
for perk, (_, turns) in handling.TURNS.items():
    for name in (perk, f"{perk}et1"):
        if name in items:
            for _, number, _ in turns:
                check(f"{name}: {number}", number in perks.numbers(name), True)
for name in items:
    if name.endswith("et1") and name[:-3] in {*handling.TURNS, *perks.GROWS, "132", "163", "609"}:
        check(f"{name} has all", not perks.numbers(name[:-3]).keys() - perks.numbers(name).keys(), True)
attributes = {"reloadTime", "aimTime", "switchInTime", "switchOutTime", "addonReloadTime", "addonOperationalCoe", "stabilityCoe", "advPrecision",
              "addonHitRange", "advWarheadSpeed", "incFireSpeed"}  # var in the client's AttributeData
check("known attributes", {what for _, turns in handling.TURNS.values() for what, _, _ in turns} == attributes, True)
# ---- how fast he goes: the client does not read incBaseSpeed, whoever it comes from ----
paced = handling.Handling.paced({"incBaseSpeed@add@Kit@entity": 0.1, "incBaseSpeed@add@Artifact@entity": 0.05, "x@add@y@kinetic": 1.0})
check("pace", paced == {"x@add@y@kinetic": 1.0, **{f"{one}@add@Pace@entity": 0.15 for one in handling.PACES}}, True)
check("pace: at most", max(handling.Handling.paced({"incBaseSpeed@add@Kit@entity": 0.9}).values()), 0.4)
check("pace: none", handling.Handling.paced({}) == {}, True)
done()
