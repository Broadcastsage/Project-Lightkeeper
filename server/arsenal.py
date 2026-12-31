"""Arsenal Unleashed. Level stations lend weapons to individual players, never to their saved inventory."""
from dataclasses import dataclass
import math
import time

import gate
import medley
import missions
import strikes

# BaseModel charid -> SkillLiteTransformData. The PvP cannon itself is a normal kinetic weapon.
FORMS = {"s5314": "10038", "s5316": "10037", "s5317": "10039"}
REACH = 4.0  # metres, including a little tolerance for movement


@dataclass
class Station:
    key: str
    form: str
    spot: tuple
    delay: float
    ready: float
    eid: bytes | None = None


class Arsenal(medley.Rules):
    cannon = "pvp1000"

    def __init__(self, match):
        super().__init__()
        self.match = match
        self.stations = []
        self.original = {}
        self.held = {}
        self.empty = {}  # player -> when to put down an empty pickup

    def begin(self):
        now = self.match.begins
        script = missions.script(self.match.place)
        for thing in script.values():
            if thing["Type"] != "PVPWeaponStation":
                continue
            props = thing["Property"]
            key = props["defaultWeaponEntityKey"]
            weapon = script[key]
            delay = props["chargeSpeed"]
            self.stations.append(Station(key, FORMS[weapon["Property"]["charid"]], missions.place(weapon), delay, now + delay))
        for one in self.match.everybody():
            if one in self.match.squad.here:  # they keep to the cannon and leave the stations to the players. Ours
                one.wield(self.cannon)
            else:
                self.joined(one)

    def joined(self, one):
        """The cannon, also for somebody who comes later."""
        # Replace only the session's loadout. The saved role and its weapons are not touched.
        uid = f"arsenal_{one.avatar_id.decode()}"
        self.original[one] = one.equipped, one.ammo, one.slot, uid
        one.others.pvp.arsenal = self
        one.equipped, one.ammo, one.slot = {"kinetic": (uid, self.cannon)}, {}, "kinetic"
        one.set_attr(one.avatar_id, ["Backpack_weaponData", uid], gate.weapon_record(uid, self.cannon, int(time.time())), gate.PROP_AMAP)
        one.set_attr(one.avatar_id, ["Equip_showWeaponItems", "kinetic"], {"weaponID": self.cannon, "dyeColor": 0}, gate.PROP_AMAP)
        one.set_attr(one.avatar_id, ["Equip_weaponUid", "kinetic"], uid)
        one.set_attr(one.avatar_id, ["Equip_weaponUid", "energy"], "")
        one.arm()
        one.draw(one.slot)
        one.abilities.hold(self.cannon)  # else the fire button has the skill of the weapon before, and does nothing

    def tick(self, now):
        host = self.match.session
        for station in self.stations:
            if station.eid is None and now >= station.ready:
                script = missions.script(self.match.place)
                key = station.key
                station.eid = host.create_in_space("InteractWeaponEntity", {
                    **missions.ids(script, key), "charid": script[key]["Property"]["charid"], "GuideUI_visible": 1,
                    **strikes.usable(1014, 0, None, pickUpLiteTransformID=int(station.form))}, station.spot)
        for one in list(self.held):
            # Like Courses.fired, allow the last shot to reach its target before switching back.
            if strikes.HAND not in one.ammo or one.slot != strikes.HAND:
                self.drop(one)
            elif one.ammo[strikes.HAND][2] <= 0:
                if now >= self.empty.setdefault(one, now + 1.0):
                    self.drop(one)
            else:
                self.empty.pop(one, None)

    def take(self, one, eid):
        station = next((s for s in self.stations if s.eid == eid and eid), None)
        if not station or one in self.held or self.match.over or one not in self.match.here():
            return False
        if one.combat.dead or not one.arrived or strikes.HAND in one.ammo:
            return False
        if not one.position or math.dist(one.position, station.spot) > REACH:
            return False
        thing = missions.script(self.match.place)[station.key]
        old = strikes.arm(one, station.form, eid, {"belongEtsName": thing["script"], "entityType": thing["Type"],
                                                  "entityKey": station.key}, loaded=True)
        if old is None:
            return False
        self.held[one] = eid, station.form, old
        station.eid, station.ready = None, time.monotonic() + station.delay
        self.match.session.set_props(eid, {"Interact_num": 0, "GuideUI_visible": 0, "visible": False})  # else it still floats there
        return True

    def drop(self, one):
        self.empty.pop(one, None)
        if one in self.held:
            eid, form, old = self.held.pop(one)
            temporary = one.ammo.get(strikes.HAND)
            strikes.disarm(one, form, old)
            if temporary:
                one.set_attr(one.avatar_id, ["Equip_weaponUid", strikes.HAND], "")
                one.set_attr(one.avatar_id, ["Equip_showWeaponItems", strikes.HAND], None)
                one.set_attr(one.avatar_id, ["Backpack_weaponData", temporary[0]], None)
            self.match.session.remove_entity(eid)

    def died(self, one):
        self.drop(one)

    def left(self, those):
        for one in list(self.original):
            if one not in those:
                self.clear(one)

    def clear(self, one):
        if one not in self.original:
            return
        self.drop(one)
        one.others.pvp.arsenal = None
        one.equipped, one.ammo, one.slot, uid = self.original.pop(one)
        for slot in ("kinetic", "energy"):
            original = one.equipped.get(slot) or one.ammo.get(slot)
            one.set_attr(one.avatar_id, ["Equip_weaponUid", slot], original[0] if original else "")
        one.set_attr(one.avatar_id, ["Backpack_weaponData", uid], None)
        if one.slot in one.ammo:
            one.draw(one.slot)
            one.abilities.hold(one.ammo[one.slot][1])
