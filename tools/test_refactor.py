"""ARTIFACT REFACTOR (server/artifacts.py), without the game: python -I tools/test_refactor.py [folder with the tables]"""
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
import simfight
from simfight import done, session

import combat

GLIMMER, SMALL, DUST, MATERIAL, RARE = 2000001, 4610101, 4610103, 4610201, 4610202


def check(name, got, want):
    simfight.check(name if got == want else f"{name}: {got}, not {want}", got == want, True)


def step(least, most, exp, high, item, number):
    return {"curLow": least, "curHigh": most, "exp": exp, "randLow": 1.0, "randHigh": high, "randStd": 2.0, **({"additionalMaterials": [item, number]} if item else {})}


STEPS = {"100": {"0": step(0, 60, 2000, 5.0, MATERIAL, 8), "60": step(60, 90, 7500, 3.0, RARE, 9)}, "85": {"0": step(0, 30, 500, 5.0, None, 0)}}


def player(level=100, base=47, added=0, **items):
    table = combat.gate.game_table
    combat.gate.game_table = lambda name: STEPS if name == "ArtifactS4RandomGuaranteeData" else table(name)  # a user's folder may be from before it
    made = session()
    made.log = made.rewards.put = lambda *args, **kwargs: None
    made.avatar["items"] = {str(GLIMMER): 10 ** 6, str(SMALL): 500, str(DUST): 500, str(MATERIAL): 5000, str(RARE): 5000}
    made.avatar["artifacts"] = {"A": {"id": 110048, "level": level, "exp": 0, "enLevel": 0, "enExp": 0, "suitID": 0, "lockFlag": False, "gotTime": 0,
                                      "randAttr": {str(a): base + added for a in (103, 104, 105, 109)}, "fixAttr": {str(a): base for a in (103, 104, 105, 109)}}}
    return made


def added(s):
    artifact = s.avatar["artifacts"]["A"]
    return [number - {str(k): v for k, v in artifact["fixAttr"].items()}[str(attr)] for attr, number in artifact["randAttr"].items()]


def left(s):
    return [s.avatar["items"].get(str(item), 0) for item in (GLIMMER, DUST, MATERIAL, RARE)]


s = player()
s.artifacts.refactor("A", [], {SMALL: 0, DUST: 1, MATERIAL: 8})
check("each attribute gets 1 to 5 points", all(1 <= number <= 5 for number in added(s)), True)
check("what it costs", left(s), [10 ** 6 - 1000, 499, 4992, 5000])
check("what it was found with stays", {*s.avatar["artifacts"]["A"]["fixAttr"].values()}, {47})

s = player()
s.artifacts.refactor("A", [], {SMALL: 1, MATERIAL: 8})
check("too little dust: nothing happens", (added(s), left(s)), ([0] * 4, [10 ** 6, 500, 5000, 5000]))
s.avatar["items"][str(MATERIAL)] = 7
s.artifacts.refactor("A", [], {DUST: 1, MATERIAL: 8})
check("a material is missing: nothing happens", (added(s), left(s)), ([0] * 4, [10 ** 6, 500, 7, 5000]))
s.artifacts.refactor("nobody", [], {DUST: 1})

s = player()
s.artifacts.refactor("A", [103], {DUST: 1})
check("a locked attribute stays", (added(s)[0], min(added(s)[1:]) > 0), (0, True))

s = player(level=85)
s.artifacts.refactor("A", [], {SMALL: 50})
check("a step without a material", (min(added(s)) > 0, left(s)[2:]), (True, [5000, 5000]))

s, tries = player(), 0
while min(added(s)) < 90 and tries < 200:
    average = sum(added(s)) // 4
    s.artifacts.refactor("A", [], {DUST: 1} if average < 60 else {DUST: 4})
    tries += 1
check("it ends at 90, no more and no less", added(s), [90] * 4)
before = left(s)
s.artifacts.refactor("A", [], {DUST: 4})
check("at the end nothing is paid", left(s), before)
done()
