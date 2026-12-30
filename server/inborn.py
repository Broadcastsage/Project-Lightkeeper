"""The passive skills of a character, as the client has to know them (docs/upgrades.md): his passive, traits, talents, the steps of Weapon Mastery,
the halo and Ascend.

The client has a skill for each of them. Its other skills ask whether the player has one (LogicArgFunc.HasSkill) and then do what its text says by
themselves: another ricochet, more threads, a wider explosion. For a passive skill that is the case when its record in SkillLite_skillData has a
number (cid); with that number its own part begins, too (SkillLiteComponent.EnablePassiveSkillContext). That needs the player to be there."""
import time

import abilities
import cn_tarik
import combat
import corruption
import kits
import osiris
import relics

APART = osiris.ROLE, cn_tarik.ROLE  # theirs are in their own modules
NUMBERS = 10900000  # their cids are from here on; those of corruption.py are below


def of(session, role):
    """Which ones he has."""
    saved = session.relics.saved(role)
    levels = {**dict.fromkeys(relics.AT_FIRST, 1), **{int(place): level for place, level in saved.get("reliquaryData", {}).get("levelData", {}).items()},
              **session.relics.levels.get(role, {})}
    skills = [int(skill) for place in (relics.PASSIVE, *relics.MASTERY, *relics.TRAITS, *relics.TALENTS, *relics.HALO) if levels.get(place, 0) > 0
              for skill in relics.abilities(role, place)]
    if saved.get("primeLevel", 0):
        skills += [int(skill) for skill in as_list(combat.table("ReliquaryData").get(role[1:], {}).get("passivePrimeSkill"))]
    return [skill for skill in dict.fromkeys(skills) if skill != corruption.PASSIVE and abilities.info(skill)]


def as_list(found):
    return found if isinstance(found, list) else [found] if found else []


class Inborn:
    """Those of the character that a session's player is."""
    def __init__(self, session):
        self.session, self.cids = session, {}  # skill -> its number, once it runs
        self.guid = None  # what the client calls the player: another one if he was made again

    @property
    def wanted(self):
        s = self.session
        return () if s.beginner or s.characters.role in APART or s.bulwark.data else of(s, s.characters.role)

    def loadout(self, made):
        """The skills that he gets with a weapon (prologue.skills): these, too, as they are now."""
        if made:
            for skill in self.wanted:
                made["SkillLite_skillData"].setdefault(skill, self.record(skill))
            self.energies(made["Slot_slotData"])
            if self.session.traits.kit.role == self.session.characters.role:
                self.session.traits.kit.arrange(made)

    def energies(self, slots):
        """The slots of his passive energies (kits.ENERGIES). How much there is, is said by kits.Kit.show."""
        role, kit = self.session.characters.role, self.session.traits.kit
        for skill, (kind, begins) in kits.ENERGIES.get(role, {}).items():
            if skill in self.wanted:
                full = float(abilities.number(abilities.info(skill).get("maxEnergy")))
                slots[kind] = {
                    "fireType": kind, "skillID": skill, "curEnergy": float(kit.amounts.get(skill, begins) if kit.role == role else begins),
                    "maxEnergy": full, "useEnergy": float(abilities.info(skill).get("useEnergy", 0)), "rateData": {"base": {"rate": 0.0, "endTime": -1.0}},
                    "refreshTime": time.time(), "disable": False, "forbid": False, "stopRecover": False}

    def record(self, skill):
        return {"skillID": skill, "enable": True, "button": 0, "servercid": 0, "cid": self.cids.get(skill, 0), "args": {}}

    def reset(self):
        """He is somebody else."""
        self.cids.clear()

    def tick(self):
        """Ten times a second."""
        s = self.session
        known = s.abilities.known.get("SkillLite_skillData")
        if known is None or s.avatar_id not in s.guids:
            return
        if s.guids[s.avatar_id] != self.guid:  # there they begin again
            self.guid = s.guids[s.avatar_id]
            self.cids.clear()
        wanted = self.wanted
        for skill in [skill for skill in self.cids if skill not in wanted]:  # he has taken a step back
            del self.cids[skill]
            if known.pop(skill, None):
                s.set_attr(s.avatar_id, ["SkillLite_skillData", skill], None)
        for skill in wanted:
            if skill not in self.cids:
                self.cids[skill] = NUMBERS + 2 * next(s.combat.numbers)
                new = skill not in known
                known[skill] = self.record(skill)
                path = () if new else ("cid",)
                s.set_attr(s.avatar_id, ["SkillLite_skillData", skill, *path], known[skill] if new else self.cids[skill])
