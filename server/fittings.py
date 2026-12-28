"""What the parts of a weapon and its perks always do (docs/upgrades.md): barrels, sights, magazines, grips, and the nodes of a catalyst.

Each of them has perkProperty (PerkItemData), its entries name a row of ParamReviseData (PerkProData.customParam): so much more of an attribute, or
other numbers of the gun or its bullet. The client applies these itself for a weapon that it only shows. For one in the player's hands it needs
Perk_perkAttr, {"slot|perk|where from": {"applyType": both}}, and leaves out the attributes that are the server's (_filterKey in AttributeData).
Those come with the other changes in handling.py, and the ones for damage count here."""
import functools

import combat
import gate
import perks

ATTR, BOTH = "Perk_perkAttr", {"applyType": 3}  # 1 only the properties of the player, 2 only those of the slot
SOURCE = "PerkList"
CHANGES = "ChangeProperty", "ChangeSlotProperty"
HOW = {"ValueAdd": "add", "ValueMultiply": "multi"}  # ParamReviseData.funcName -> as Attribute_attrSyncValueDict has it
SERVERS = "SERVER_CLIENT"
# The attributes of the server that the client needs: range, reload, blast radius, warhead speed, draw time of bows, the four of swords, reach, rate
HANDS = {"addonHitRange", "addonReloadTime", "advExplosionRange", "advWarheadSpeed", "prepareTime", "advChargeEfficiency", "advDefenseResistance",
         "advDefenseLasts", "advSwingSpeed", "advSwordHitRange", "incFireSpeed"}
ALWAYS = {"incAllDamageWeaponAttachment"}
BLAST = {"weaponExplosiveIncDamage", "incDamageWeaponExplodeAttachment"} | ALWAYS
DIRECT = {"weaponHitIncDamage", "incDamageWeaponAttachment"} | ALWAYS
ELEMENTS = {  # WeaponData.elementType
    "weaponArcIncDamage": 1, "weaponSolarIncDamage": 2, "weaponVoidIncDamage": 3}


@functools.lru_cache(maxsize=None)
def rows(perk):
    """Those of ParamReviseData that belong to it."""
    known = combat.table("PerkProData")
    entries = [known.get(str(entry), {}) for entry in combat.table("PerkItemData").get(perk, {}).get("perkProperty") or ()]
    found = [combat.table("ParamReviseData").get(str(entry.get("customParam"))) for entry in entries if (entry.get("funcName") or "").strip() in CHANGES]
    return [row for row in found if row]


@functools.lru_cache(maxsize=None)
def attributes(perk):
    """[(attribute, "add" or "multi", how much)]: those of the server"""
    found = []
    for row in rows(perk):
        for change in row.get("AttrsModify") or ():
            attribute = combat.table("AttributeData").get(str(change.get("attrID")), {})
            if attribute.get("_filterKey") == SERVERS and row.get("funcName") in HOW:
                found.append((attribute["var"], HOW[row["funcName"]], change.get("modify", 0.0)))
    return found


class Fittings:
    """Those of the weapons that a session's player has with him."""
    def __init__(self, session):
        self.session = session
        self.sent = set()

    def reset(self):
        """The client makes the player anew, without them."""
        self.sent = set()

    def of(self, uid):
        """The parts, perks and nodes of a weapon that always do something."""
        weapon = self.session.weapons.get(uid) if self.session.perks.usable else None
        if not weapon:
            return []
        return [name for name in dict.fromkeys([*perks.names(weapon), *self.session.catalysts.perks(weapon["weaponID"])]) if rows(name)]

    def hands(self):
        """{as in Attribute_attrSyncValueDict: how much}"""
        return {f"{what}@{how}@Part{name}@{slot}": value for slot, ammo in list(self.session.ammo.items()) for name in self.of(ammo[0])
                for what, how, value in attributes(name) if what in HANDS and value}

    def tick(self):
        wanted, me = {f"{slot}|{name}|{SOURCE}" for slot, ammo in list(self.session.ammo.items()) for name in self.of(ammo[0])}, self.session.avatar_id
        for key in sorted(self.sent - wanted):
            self.session.set_attr(me, [ATTR, key], None)
        for key in sorted(wanted - self.sent):
            self.session.set_attr(me, [ATTR, key], dict(BOTH), gate.PROP_AMAP)
        self.sent = wanted

    def extra(self, uid, blast, element):
        """How much more a hit hurts."""
        counts = (BLAST if blast else DIRECT) | {what for what, of in ELEMENTS.items() if of == element}
        return sum(value for name in self.of(uid) for what, how, value in attributes(name) if what in counts and how == "add")
