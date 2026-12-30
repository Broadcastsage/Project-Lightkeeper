"""Weapons that the player borrows, and his own fire button afterwards (strikes.skills), without the game."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402  (it loads the server's modules in the right order)
import combat  # noqa: E402
import courses  # noqa: E402
import strikes  # noqa: E402

SHOOT = 0  # UConst.FireTypeEnum
OWN = {"skillID": 1003}
forms = combat.table("SkillLiteTransformData").get("Data", {})
if not forms:
    print("the tables are missing: nothing to test")
    sys.exit(0)
for name, number, fires in (("rocket launcher", courses.ARMS["Vandal_Cannon"][0], True), ("laser prism", courses.ARMS["Strike3_Vex_Minotaur"][0], True),
                            ("Crota's sword", "10040", True), ("orb", strikes.CARRY, False)):
    session, sent = simfight.session(), {}
    session.abilities.known = {"SkillLite_skillData": {}, "Slot_slotData": {SHOOT: OWN}}
    session.abilities.set = lambda *path, value: sent.__setitem__(path, value)
    strikes.skills(session, forms[number], True)
    fire = sent.get(("Slot_slotData", SHOOT))
    simfight.check(f"{name}: whether it has the fire button", float(fire is not None), float(fires))
    others = [path for path in sent if path != ("Slot_slotData", SHOOT)]
    strikes.skills(session, forms[number], False)
    simfight.check(f"{name}: the fire button is that of his own weapon afterwards", float(sent.get(("Slot_slotData", SHOOT), OWN) == OWN), 1.0)
    simfight.check(f"{name}: nothing else of it is left", float(all(sent[path] is None for path in others)), 1.0)
simfight.done()
