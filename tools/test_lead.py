"""Who the player has to be in a mission, and the shotguns, their reload and what they do, and how a Walker falls: python -I tools/test_lead.py [TABLES]"""
import os
import sys
import types
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import combat  # noqa: E402
import gate  # noqa: E402
import prologue  # noqa: E402
import quests  # noqa: E402
import walker  # noqa: E402


def check(name, got, want):
    simfight.check(name, float(got), float(want))


gate.DB.save = lambda: None
s = simfight.session("h303")
s.log = lambda text: None
s.characters.equips = {"h303": {}, "h308": {}, "h202": {}}


def take(role):
    s.characters.role = s.avatar["role"] = role


s.characters.take = take
lead = lambda dungeon: s.quests.lead(dungeon) or ""  # noqa: E731
check("the campaign is played as Wolf", all(lead(d) == "h308" for d in (601901, 602001, 601801, 601601, 602901)), True)
check("one of Kabr's missions as Kabr", lead(603001) == "h202", True)
check("a strike as anybody", lead(300205) == "", True)
s.characters.lend(lead(601801))
check("Wolf goes into the mission", s.characters.role == "h308" and s.avatar["lent"] == "h303", True)
s.dungeon = 601801
s.cs_Role__SwitchRole(b"", "h303")
check("and nobody else can take his place there", s.characters.role == "h308", True)
s.characters.lend(lead(601601))
check("he is still there in the second half", s.characters.role == "h308" and s.avatar["lent"] == "h303", True)
s.characters.lend(None)
check("afterwards the player is who he was", s.characters.role == "h303" and "lent" not in s.avatar, True)
s.characters.lend("h104")
check("not somebody he does not have", s.characters.role == "h303" and "lent" not in s.avatar, True)
s.characters.lend("h308")
s.dungeon = None
s.cs_Role__SwitchRole(b"", "h202")
s.characters.lend(None)
check("who he chooses himself, he stays", s.characters.role == "h202", True)

SHOTGUN = "aw09c01"  # Jaren's
size, reserve = combat.magazine(SHOTGUN)
s = simfight.session("h303")
s.weapons, s.slot = {"W": {"weaponID": SHOTGUN}}, "energy"
s.ammo = {"energy": ["W", SHOTGUN, 0, reserve]}
done, shown = [], []
s.feats.reloaded = done.append
s.show_ammo = lambda slot, reloaded=False: shown.append((s.ammo[slot][2], reloaded))
s.cs_Weapon__OnSingleReloadEnd(b"")
check("one cartridge", s.ammo["energy"][2:] == [1, reserve - 1], True)
check("the number must not be negative, or the client leaves it out", shown == [(1, False)], True)
check("that is not a whole reload yet", len(done), 0)
for _ in range(size - 1):
    s.cs_Weapon__OnSingleReloadEnd(b"")
check("the magazine is full", s.ammo["energy"][2:] == [size, reserve - size], True)
check("now he has reloaded", len(done), 1)
s.ammo["energy"][2:] = 2, 1
s.cs_Weapon__OnSingleReloadEnd(b"")
s.cs_Weapon__OnSingleReloadEnd(b"")
check("no more than there are", s.ammo["energy"][2:] == [3, 0], True)

# A shot that hits two enemies, as the client says it: the first pellet of each with a normal
event = {1: 3, 18: {"A": [[[0, 0, 5], [0, 0, 1], "b10", 0, "", 0], [[0, 0, 5], "b10", 0, "", 0], [[0, 1, 5], "Head", 0, "", 0]],
                    "B": [[[1, 0, 5], [0, 0, 1], "b10", 0, "", 0]]}}
hits = list(prologue.hits_in(event))
check("one for each part of an enemy", [(h[prologue.KEY_TARGET_ID], h[combat.KEY_HIT_PART], h[combat.PELLETS]) for h in hits]
      == [("A", "b10", 2), ("A", "Head", 1), ("B", "b10", 1)], True)
mine, prefab = {"weaponID": SHOTGUN}, "Common_Fallen_Dreg_Pistol_Normal"
two, one = (s.combat.strength(mine, False, prefab, h)[0] for h in (hits[0], hits[2]))
check("each does the damage of the bullet", one > 0 and abs(two / one - 2) < 0.1, True)

# A Walker that loses a leg: its model falls by itself, the big gun gets the state Stun
class Loop:
    def call_later(self, after, call, *args):
        later.append((after, call, args))


later, props, calls = [], [], []
walker.asyncio = types.SimpleNamespace(get_running_loop=Loop)
for prefab_id, falls in ((walker.PREFAB, True), ("Trove_Fallen_Walker_Default_Boss_Parent", False)):
    later.clear(), props.clear(), calls.clear()
    enemy = types.SimpleNamespace(eid=b"W", prefab_id=prefab_id, pos=[0.0, 0.0, 0.0], yaw=0.0, parts=[types.SimpleNamespace(eid=b"G")], shoots=0, blows=[])
    s.monsters[b"W"] = s.full[b"W"] = 1000.0
    s.guids[b"W"] = s.guids[b"G"] = 1
    s.set_props = lambda eid, new: props.append((eid, *new.values()))
    s.set_attr = s.more_ammo = lambda *a, **k: None
    s.entity_call = lambda name, *a, eid=None, **k: calls.append((name, a[0], eid))
    s.combat.interrupt = s.rewards.lay = lambda *a, **k: None
    one = walker.Walker(s, enemy)
    one.tell = lambda yaw: None
    one.breaks(next(iter(one.legs)))
    stunned = {eid for name, command, eid in calls if name == "State.HandleFromRPC" and command == walker.DOWN}
    check(f"{prefab_id} falls", props == [(b"W", "down", 1)] * falls and stunned == ({b"G"} if falls else {b"G", b"W"}), True)
    if falls:
        next(call for after, call, args in later if after == walker.FALLING)(one.until)
        one.until = 0.0
        one.rise()
        next(call for after, call, args in later if after == walker.RISING)()
        check("it lies there, stands up and is as before", props[1:] == [(b"W", "down", 2), (b"W", "down", 3), (b"W", "default", 2)], True)
simfight.done()
