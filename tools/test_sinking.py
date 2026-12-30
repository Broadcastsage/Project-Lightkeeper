"""The rocks in the Red Sea that sink under the player, and the launch pads of the open world (missions.sinking, missions.ways): python -I tools/test_sinking.py [TABLES]"""
import json
import os
import sys
import tempfile
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import gate  # noqa: E402
import missions  # noqa: E402


def check(name, got, want):
    simfight.check(name, float(got == want), 1.0)


def rock(name, spot, kind="FloatingPlatformEntity"):
    return {"Type": kind, "Edit": {"editName": name}, "Property": {"position": spot, "fallTime": 3.0, "shakeCharID": "", "translation": spot}}


def pad(spot):
    return {"Type": "ParabolaLauncherPad", "Edit": {}, "Property": {"position": spot, "startPos": spot, "endPos": [30.0, 9.0, 0.0], "effectLevel": 3}}


levels = os.path.join(os.path.dirname(gate.TABLES), "levels")
missions.LEVELS = tempfile.mkdtemp()
for name, things in {
        "Mission": {"a": rock("M11浮力平台_02_A", [1.0, 2.0, 3.0]), "b": rock("M11浮力平台_07_B", [4.0, 5.0, 6.0])},
        "Place": {"c": rock("M11浮力平台_02_A", [1.0, 2.0, 3.0]), "d": rock("another", [7.0, 8.0, 9.0]),
                  "e": rock("M11浮力平台_02_B", [7.0, 8.0, 9.0], "SpaceRadar"), "pad": pad([0.0, 0.0, 0.0]), "same": pad([0.2, 0.0, 0.0])}}.items():
    with open(os.path.join(missions.LEVELS, name + ".json"), "w", encoding="utf-8") as f:
        json.dump({"Entities": things}, f)
missions.sinking.cache_clear()
found = missions.sinking(("Mission", "Place", "no such script"))
check("each spot once, and nothing else", [*found], ["a", "b"])
check("their models", [thing["Property"]["charid"] for thing in found.values()], ["s5176", "s5177"])

session, made = simfight.session(), []
session.create_in_space = lambda cls, props, position, eid=None: made.append((cls, props, position)) or b"new"
session.mission, session.spaceno, table = None, 1, combat.table
combat.table = lambda name: {"1": {"serverSpaceEvents": ["Place"]}} if name == "SpaceData" else table(name)
session.furnish()
combat.table = table
check("one in the open world", [(cls, props["charid"], position) for cls, props, position in made if cls == missions.SINKING], [("FloatingPlatformEntity", "s5176", [1.0, 2.0, 3.0])])
check("one launch pad for a spot", [(props["endPos"], props["Status_state"], "effectLevel" in props) for cls, props, _ in made if cls == "ParabolaLauncherPad"],
      [([30.0, 9.0, 0.0], 2, False)])
check("what the client has to know", [name in made[0][1] for name in ("fallTime", "belongEtsName", "translation")], [True, True, False])
missions.LEVELS = levels
missions.sinking.cache_clear()
if os.path.exists(os.path.join(levels, "LvCtrl_RSR_BB3.json")):
    check("the two of the broken bridge", len(missions.sinking(tuple(gate.level_scripts(100303)))), 2)
# Exercise the general planner too: it uses the script names to find launch pads.
if missions.script(300301):
    check("a mission planned from its level script", bool(missions.plan(300301)), True)
simfight.done()
