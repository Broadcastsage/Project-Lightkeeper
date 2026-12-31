"""The conversions of an exotic artifact (server/artifacts.py), without the game: python -I tools/test_conversion.py [folder with the tables]"""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight
from simfight import done, session

import combat

DICE, SET_DICE, POINT_DICE, MORE_POINTS = 4610302, 4610303, 4610304, 4610305
POOL = {202, 204, 205, 206, 207, 208, 209, 210, 211}  # ArtifactAttrPoolLaunchData, 2
SUITS = {"3": {str(suit): {"suitID": suit, "weight": 25, "skillID": suit} for suit in (1137, 1138)}}
SIZE = {"100": {"level": 100, "low": 40, "mid": 44.0, "std": 6.0, "high": 60, "refinedMax": 90}}


def check(name, got, want):
    simfight.check(name if got == want else f"{name}: {got}, not {want}", got == want, True)


def player(quality=6, base=50):
    table = combat.gate.game_table
    own = {"ArtifactS5SuitData": SUITS, "ArtifactAttrIntervalRandomData": SIZE, "ArtifactAttrPoolLaunchData": {"2": {str(a): {"attributeID": a, "weight": 15} for a in POOL}},
           "ArtifactModuleLaunchData": {"310018": {"id": 310018, "itemID": 7310018, "quality": quality, "slotID": 3, "attrPoolID": 2, "templateID": 31001, "skillID": 1674}}}
    combat.gate.game_table = lambda name: own[name] if name in own else table(name)
    combat.table.cache_clear() if hasattr(combat.table, "cache_clear") else None
    made = session()
    made.log = made.rewards.put = lambda *args, **kwargs: None
    made.sent = {}
    made.set_attr = lambda eid, path, value, oper=None: made.sent.update({tuple(path): value})
    made.avatar["items"] = {str(item): 50 for item in (DICE, SET_DICE, POINT_DICE, MORE_POINTS)}
    made.avatar["artifacts"] = {"A": {"id": 310018, "level": 100, "exp": 0, "enLevel": 5, "enExp": 0, "suitID": 1137, "lockFlag": False, "gotTime": 0,
                                      "randAttr": {"202": base + 90, "208": base + 80, "207": base + 70, "210": base + 60}, "fixAttr": {str(a): base for a in (202, 208, 207, 210)}}}
    return made


def line(s, which="randAttr"):
    return {int(attr): number for attr, number in s.avatar["artifacts"]["A"][which].items()}


def left(s, item=DICE):
    return s.avatar["items"].get(str(item), 0)


s = player()
before = line(s)
s.artifacts.convert_attribute("A", 210)
old, new = s.sent[("Artifact_attrRandChangeResult", "A")]
check("a die shows another attribute, none that it has", (old, new in POOL - {*before}, left(s)), (210, True, 49))
check("nothing changes before he decides", line(s), before)
s.artifacts.convert_attribute("A", 202)
check("while one waits he gets the same one, for nothing", (s.sent[("Artifact_attrRandChangeResult", "A")], left(s)), ([old, new], 49))
check("it is there again after a new login", s.artifacts.login()["Artifact_attrRandChangeResult"], {"A": [old, new]})
s.artifacts.settle("attrRandChangeResult", "A", 0)
check("he does not want it", (line(s), left(s), s.sent[("Artifact_attrRandChangeResult", "A")]), (before, 49, None))
s.artifacts.settle("attrRandChangeResult", "A", 1)
check("he cannot take it later", line(s), before)
seen = [new]
for _ in range(4):
    s.artifacts.convert_attribute("A", 210)
    seen.append(s.sent[("Artifact_attrRandChangeResult", "A")][1])
    s.artifacts.settle("attrRandChangeResult", "A", 0)
check("five tries show the five others", ({*seen}, left(s)), (POOL - {*before}, 45))
s.artifacts.convert_attribute("A", 210)
new = s.sent[("Artifact_attrRandChangeResult", "A")][1]
s.artifacts.settle("attrRandChangeResult", "A", 1)
check("then all over again, and he keeps this one, with the points", (line(s), line(s, "fixAttr")[new], left(s)),
      ({**{a: n for a, n in before.items() if a != 210}, new: before[210]}, 50, 44))

for name, attr, change in (("an attribute that it does not have", 105, {}), ("no dice", 208, {str(DICE): 0})):
    s.avatar["items"].update(change)
    had = left(s)
    s.sent.clear()
    s.artifacts.convert_attribute("A", attr)
    check(f"{name}: nothing happens", (s.sent, left(s)), ({}, had))
s.artifacts.convert_attribute("nobody", 208)
s = player(quality=5)
s.artifacts.convert_attribute("A", 210)
check("only exotic ones", (s.sent, left(s)), ({}, 50))

s = player()
s.artifacts.offers["A"] = [202, 204]
s.artifacts.convert_attribute("A", 210)
check("a transfer waits: nothing happens", (s.sent, left(s)), ({}, 50))

s = player()
s.artifacts.convert_attribute("A", 210)
new = s.sent[("Artifact_attrRandChangeResult", "A")][1]
s.avatar["artifacts"]["B"] = {**s.avatar["artifacts"]["A"], "randAttr": {"202": 50, "208": 50, "207": 50, str(new): 50}}
s.artifacts.other_attribute("A", "B")
check("a conversion waits: no transfer, and the other artifact stays", (dict(s.artifacts.offers), "B" in s.avatar["artifacts"]), ({}, True))
s.artifacts.offers["A"] = [202, new]
s.artifacts.settle("attrRandChangeResult", "A", 1)
s.artifacts.decide("A", 1)
check("the same attribute from both: it does not lose one", (len(line(s)), 202 in line(s), new in line(s)), (4, True, True))

s = player()
s.artifacts.convert_attribute("A", 210)
s.artifacts.convert_set("A")
s.artifacts.offers["A"] = [202, 204]
s.avatar["artifacts"].pop("A")
s.artifacts.settle("suitRandResult", "A", 1)
told = s.artifacts.login()
check("of an artifact that is gone nothing waits", [told[name] for name in ("Artifact_attrRandChangeResult", "Artifact_attrRandChangeDedup", "Artifact_attrRandResult")],
      [{}, {}, {}])
s.artifacts.offers["A"] = [202, 204]
s.artifacts.decide("A", 1)

s = player()
s.artifacts.convert_points("A", 210)
attr, was, new = s.sent[("Artifact_attrValueRandResult", "A")]
check("the points are drawn again", (attr, was, 40 <= new <= 60, left(s, POINT_DICE)), (210, 50, True, 49))
s.artifacts.settle("attrValueRandResult", "A", 1)
check("those of refactoring stay on top", (line(s)[210], line(s, "fixAttr")[210]), (new + 60, new))
s = player(base=59)
s.artifacts.convert_points("A", 210, more=True)
check("they do go up", (s.sent[("Artifact_attrValueRandResult", "A")], left(s, MORE_POINTS)), ([210, 59, 60], 49))
s = player(base=60)
s.artifacts.convert_points("A", 210)
check("not at the maximum", (s.sent, left(s, POINT_DICE)), ({}, 50))

s = player()
s.artifacts.convert_set("A")
check("another set", (s.sent[("Artifact_suitRandResult", "A")], left(s, SET_DICE)), ([1137, 1138], 49))
s.artifacts.settle("suitRandResult", "A", 1)
check("and he keeps it", s.avatar["artifacts"]["A"]["suitID"], 1138)
done()
