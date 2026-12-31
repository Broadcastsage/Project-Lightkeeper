"""The characters that the player can be: Wolf, Ikora and the others (CHARACTERS in the menu).

On the live server he got them one by one, from the draws (draws.py). Here everybody has all of them.
Tables: RoleData (what a character looks like, the weapons he begins with), ReliquaryData (his skills, see abilities.py)."""
import functools
import time

import abilities
import combat
import gate
import rewards

WOLF = "h308"  # the only initRole of RoleData. What he looks like is up to the player


@functools.lru_cache(None)
def everybody():
    """The characters of the game: role -> RoleData. (The others are for a trial or a mission, or were never finished.)"""
    return {role: data for role, data in combat.table("RoleData").items() if role[0] == "h" and data.get("isFormal")} or {WOLF: {}}


def relic(role):
    """What this character takes into his hands for an ability, such as Wolf's sword."""
    return combat.table("ReliquaryData").get(role[1:], {}).get("weaponID")


def pack(value):
    """A property for the database. That is JSON, where the keys of a map are texts: one that is a number becomes "7", and a
    text that looks like a number "'7"."""
    if isinstance(value, dict):
        return {("'" + key if key.lstrip("-").isdigit() or key[:1] == "'" else key) if isinstance(key, str) else str(key): pack(more)
                for key, more in value.items()}
    return [pack(more) for more in value] if isinstance(value, (list, tuple)) else value


def unpack(value):
    if isinstance(value, dict):
        return {key[1:] if key[:1] == "'" else int(key) if key.lstrip("-").isdigit() else key: unpack(more) for key, more in value.items()}
    return [unpack(more) for more in value] if isinstance(value, list) else value


class Characters:
    """Those of a session's player."""
    def __init__(self, session):
        self.session = session
        self.role = WOLF  # who he is now
        self.equips = {}  # role -> {slot: uid of the weapon}

    def looks(self):
        """The properties that say who the player is."""
        avatar, data = self.session.avatar, everybody().get(self.role, {})
        prefab = avatar.get("prefabID") if self.role == WOLF else data.get("charid")
        return {"Role_roleID": self.role, "Role_lastFormalRoleId": self.role, "Reliquary_nowReliquaryID": int(self.role[1:]),
                "charid": prefab or gate.DEFAULT_PREFAB,  # without one (no role screen yet) the player's Audio component fails
                "bodyType": avatar.get("bodyType", 0) if self.role == WOLF else data.get("bodyType", 0)}

    def props(self, roleid, role, alone=False):
        """For the login: who plays, and all of them with their weapons. alone: only that one."""
        self.role, avatar = role, self.session.avatar
        # Wolf's face, as the player has made it on the role screen: one sees it in Haven. The client needs both, or none
        face = {"Head_faceID": avatar["faceId"], "Head_faceCreateData": avatar["faceCreateData"]} if avatar.get("faceCreateData") else {}
        # kept, roles: of a character that comes from the live game (tools/character.py)
        props = {**face, **({} if alone else unpack(avatar.get("kept", {}))), **self.looks(), "Backpack_weaponData": {}, "Role_roleData": {}}
        for each in [role] if alone else {role: None, **everybody()}:
            gear = gate.loadout(roleid, int(each[1:]))
            gear["Role_roleData"][each].update({"proficiency": 0, "proficiencyLevel": 1, **unpack(avatar.get("roles", {}).get(each, {}))})
            for name in ("Backpack_weaponData", "Role_roleData"):
                props[name].update(gear[name])
        return props

    def ready(self, props):
        """The login goes on: which weapon is whose is settled now (Rewards.props), so he can take those of his character."""
        self.equips = {role: data["equips"] for role, data in props["Role_roleData"].items()}
        weapons = self.wear()
        props["Equip_weaponUid"] = dict(self.equips[self.role])
        props.update(self.session.abilities.first(self.role, next(iter(weapons.values()), None)))
        if relic(self.role):
            uid, record = self.relic()
            props["Backpack_weaponData"] = {**props["Backpack_weaponData"], uid: record}  # but not in his bag
            props["Equip_weaponUid"]["superability"] = uid

    def practise(self, more):
        """More proficiency for who he is now: what an activity costs, when he gets its reward (rewards.py), and a little for a bounty."""
        if not more:
            return
        data = self.session.relics.saved(self.role)
        data["proficiency"] = data.get("proficiency", 0) + more
        steps = combat.table("RoleProficiencyData").values()
        data["proficiencyLevel"] = max(1, sum(step["activeScore"] <= data["proficiency"] for step in steps))
        gate.DB.save()
        for name in ("proficiency", "proficiencyLevel"):
            self.session.set_attr(self.session.avatar_id, ["Role_roleData", self.role, name], data[name])

        if self.session.handbook.diaries.check() and 120140 in self.session.handbook.told:
            self.session.handbook.check()

    def wear(self):
        """The weapons of the character are the player's now: slot -> weapon."""
        session = self.session
        session.equipped = {slot: (uid, session.weapons[uid]["weaponID"]) for slot, uid in self.equips[self.role].items() if uid in session.weapons}
        return {slot: weapon for slot, (_, weapon) in session.equipped.items()}

    def relic(self):
        uid = f"{self.session.avatar['roleid']}{self.role}relic"
        return uid, gate.weapon_record(uid, relic(self.role), int(time.time()))

    def take(self, role):
        """The player is somebody else from now on."""
        session, me = self.session, self.session.avatar_id
        if role == self.role or role not in self.equips:
            return
        session.abilities.leave()
        session.set_props(me, {"Role_preSwitchRoleID": role})
        self.role = session.avatar["role"] = role
        gate.DB.save()
        weapons = self.wear()
        for slot, uid in self.equips[role].items():
            session.set_attr(me, ["Equip_weaponUid", slot], uid)
        if relic(role):
            uid, record = self.relic()
            session.set_attr(me, ["Backpack_weaponData", uid], record)
            session.set_attr(me, ["Equip_weaponUid", "superability"], uid)
        session.abilities.become(role, next(iter(weapons.values()), None))
        session.combat.recover(role)
        session.relics.become(role)
        session.artifacts.become()
        session.sparrow.show()
        session.wardrobe.show()
        session.set_props(me, self.looks())
        # The portrait on the main screen is that of the player's place in his fireteam (TeamBtnInCombatMainUIProxy)
        session.set_attr(me, ["Team_teamData", "teamMemberDict", me.decode(), "roleID"], role)
        session.entity_call("Reliquary.ReliquarySwitchFinish", int(role[1:]), eid=me)
        session.set_props(me, {"Role_preSwitchRoleID": ""})
        if session.ammo:  # not in Haven
            session.ammo.clear()
            session.arm()
            session.draw(next(iter(session.equipped)))

    def lend(self, role):
        """A mission is played as this character (quests.lead), or everybody may go on as who he likes (None): then he is again who he was
        before the mission. That is saved, for a player who leaves the game in it."""
        avatar = self.session.avatar
        if role is None:
            if before := avatar.pop("lent", None):
                self.take(before)
        elif role in self.equips and role != self.role:
            avatar.setdefault("lent", self.role)
            self.take(role)

    def equip(self, role, slot, uid):
        """A weapon for one of them. If another one carries it, he gets the old one for it."""
        session, me, old = self.session, self.session.avatar_id, self.equips[role].get(slot)
        for other, mine in ((role, uid), *((r, old) for r, worn in self.equips.items() if r != role and worn.get(slot) == uid)):
            self.equips[other][slot] = session.avatar.setdefault("equips", {}).setdefault(other, {})[slot] = mine
            session.set_attr(me, ["Role_roleData", other, "equips", slot], mine)
            if other == self.role:
                session.set_attr(me, ["Equip_weaponUid", slot], mine)
                session.take(slot, mine)
            session.entity_call("Role.SwitchRoleEquip", other, slot, uid if mine == old else old, mine, eid=me)
        session.relics.measure(role)
        gate.DB.save()
        item = rewards.item_of("weapons", session.weapons[uid])
        session.quests.event("ChangeEquip", itemID=item)
        if old != uid:
            session.handbook.diaries.happened("ChangeEquip", 1, dict(roleID=role, itemQuality=rewards.entry("ItemData", item).get("quality")))
        session.handbook.check()
