"""What the parts of a weapon always do (server/fittings.py): python -I tools/test_fittings.py

Needs your own runtime/tables, see simfight.py."""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: dis.py here is not the one of Python
import simfight  # noqa: E402
from simfight import check, combat, done  # noqa: E402
import fittings  # noqa: E402
import handling  # noqa: E402
import perks  # noqa: E402

TABLES = {
    "PerkItemData": {"barrel": {"perkProperty": ["one", "two"]}, "sight": {"perkProperty": ["three"]}, "bow": {"perkProperty": ["four"]},
                     "passive": {"perkProperty": ["five"]}, "none": {}, "shells": {"perkProperty": ["six"]}, "arc": {"perkProperty": ["seven"]},
                     "best": {"perkProperty": ["one"]}, "bestet1": {"perkProperty": ["one", "one"]}, "every": {"perkProperty": ["eight"]}},
    "PerkProData": {"one": {"funcName": "ChangeProperty ", "customParam": "range"}, "two": {"funcName": "ChangeProperty", "customParam": "own"},
                    "three": {"funcName": "ChangeProperty", "customParam": "zoom"}, "four": {"funcName": "ChangeSlotProperty", "customParam": 20},
                    "five": {"funcName": "WeaponPassive", "customParam": "range"}, "six": {"funcName": "ChangeProperty", "customParam": "blast"},
                    "seven": {"funcName": "ChangeProperty", "customParam": "arc"}, "eight": {"funcName": "ChangeSlotProperty", "customParam": "every"}},
    "ParamReviseData": {"range": {"funcName": "ValueAdd", "AttrsModify": [{"attrID": 1, "modify": 10.0}, {"attrID": 4, "modify": 0.1}]},
                        "own": {"funcName": "ValueAdd", "AttrsModify": [{"attrID": 2, "modify": 5.0}]},
                        "zoom": {"funcName": "ValueAdd", "Weapon": {"aimFactor": 3.0}},
                        "20": {"funcName": "ValueAdd", "AttrsModify": [{"attrID": 3, "modify": -0.3}]},
                        "blast": {"funcName": "ValueAdd", "AttrsModify": [{"attrID": 5, "modify": 0.2}]},
                        "arc": {"funcName": "ValueAdd", "AttrsModify": [{"attrID": 6, "modify": 0.05}]},
                        "every": {"funcName": "ValueAdd", "AttrsModify": [{"attrID": 7, "modify": 0.5}]}},
    "AttributeData": {str(number): {"var": var, "_filterKey": side} for number, (var, side) in enumerate([
        ("addonHitRange", "SERVER_CLIENT"), ("stabilityCoe", "CLIENT_ONLY"), ("prepareTime", "SERVER_CLIENT"), ("weaponHitIncDamage", "SERVER_CLIENT"),
        ("weaponExplosiveIncDamage", "SERVER_CLIENT"), ("weaponArcIncDamage", "SERVER_CLIENT"), ("incAllDamageWeaponAttachment", "SERVER_CLIENT")], 1)},
}
real = combat.table


def armed(*names, enhanced=False):
    s = simfight.session()
    s.weapons = {"U": {"uid": "U", "weaponID": "gun", "perkList": list(names), "perkLevel": [int(enhanced)] * len(names)}, "V": {"uid": "V", "weaponID": "gun"}}
    s.ammo = {"kinetic": ["U", "gun", 5, 5], "energy": ["V", "gun", 5, 5]}
    s.client = {fittings.ATTR: {}, handling.ATTR: {}}

    def set_attr(eid, path, value, oper=None):
        s.client[path[0]].pop(path[1]) if value is None else s.client[path[0]].update({path[1]: value})
    s.set_attr = set_attr
    s.handling.tick()
    return s


combat.table = lambda name: TABLES[name] if name in TABLES else real(name)
s = armed("barrel", "sight", "none", "passive")
check("what the client does itself", s.client[fittings.ATTR] == {f"kinetic|{name}|PerkList": {"applyType": 3} for name in ("barrel", "sight")}, True)
check("what the server does", s.client[handling.ATTR] == {"addonHitRange@add@Partbarrel@kinetic": 10.0}, True)
check("harder hits", s.fittings.extra("U", False, 2), 0.1)
check("not of explosions", s.fittings.extra("U", True, 2), 0)
check("not of the other weapon", s.fittings.extra("V", False, 2), 0)
s.weapons["U"]["perkList"] = ["bow"]
s.handling.tick()
check("another part", list(s.client[fittings.ATTR]) == ["kinetic|bow|PerkList"], True)
check("and what it does", s.client[handling.ATTR] == {"prepareTime@add@Partbow@kinetic": -0.3}, True)
s.client = {fittings.ATTR: {}, handling.ATTR: {}}
s.handling.tick()
check("only changes are sent", len(s.client[fittings.ATTR]), 0)
s.handling.reset()
s.handling.tick()
check("all of it for a new player", len(s.client[fittings.ATTR]) + len(s.client[handling.ATTR]), 2)
s.slot, s.ammo = "kinetic", {}
s.handling.tick()
check("without weapons", len(s.client[fittings.ATTR]) + len(s.client[handling.ATTR]), 0)
s = armed("shells", "arc", "every")
check("explosions", s.fittings.extra("U", True, 1), 0.75)
check("hits with Arc", s.fittings.extra("U", False, 1), 0.55)
check("hits with Void", s.fittings.extra("U", False, 3), 0.5)
check("enhanced", armed("best", enhanced=True).fittings.extra("U", False, 1), 0.2)

# those of the game
combat.table = real
fittings.rows.cache_clear()
fittings.attributes.cache_clear()
if combat.table("PerkProData"):
    parts = [perk for perk in combat.table("PerkItemData") if fittings.rows(perk)]
    check("there are many", len(parts) > 300, True)
    twice = [perk for perk in parts if perks.SUFFIX.sub("", perk) in handling.TURNS]
    check("none that handling.py has as well", len(twice), 0)
    check("numbers", all(isinstance(value, float) for perk in parts for _, _, value in fittings.attributes(perk)), True)
done()
