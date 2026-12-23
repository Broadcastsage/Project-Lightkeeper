"""What a character can do besides shooting: the two abilities, the melee attack and the Super.

The client has all of it and shows it by itself. It wants to know from the server which skills there are and how much
energy they have, and it reports what they hit; what a hit costs and how long a Super lasts is the server's business.
Tables (runtime/tables, tools/tables.py; the last one with tools/livetable.py):
- ReliquaryData: the skills of a character (activeSkill_1 and _2, superAbility). The first of a list is the one on the
  button, the others take its place now and then;
- SkillLite/SkillInfo: the button of a skill (FireType) and its recharge time (cd: seconds, or the name of a number);
- SkillLiteParamData: the numbers of the skills;
- SkillLiteTransformData: the Supers that last a while: how long, and the attack that the fire button has in them."""
import functools
import time

import combat
import prologue

KEY_ID, KEY_SPELL = 1, 11  # USkillLiteContextKey.LogicContextKeyCode
SUPER_ENERGY, SUPER_SHOOT = 10, 60  # UConst.FireTypeEnum.TRANSFORM_POWER and SUPER_POWER_SHOOT: what the buttons of the Super
# and of the shots are while a Super lasts
EXIT_AFTER = 3.0  # seconds the client has to come out of a Super; it finishes a blow first
# The effects (spells) that hurt whom they hit, and how much. The others fly, look for a target or push. The client's copy
# of the spells does not say it.
HURTS = {1194: "@common_melee_01",  # the fist
         1284: "@308_a1_04", 1143: "@308_a2_03", 1245: "@308_s1_04"}  # Wolf: strike, explosion of the Flames, blow of the Super
BURNS = {1143: ("@308_a2_05", "@308_a2_04")}  # these set him on fire: what it costs in a second, and how long it lasts
FIRE = 1002  # SkillLite/BuffInfo: how that looks
GROWS = {1245: ("@308_s1_06", "@308_s1_07", "@308_s1_05")}  # one blow after the other costs him more: by how much, at most, and
# within how many seconds
AGAIN = {1284: 1743}  # the skill is ready again at once if this kills
SUPER_GUARD = 0.5  # what hits the player in a Super costs him only that much; ours, the game just says "high damage resistance"


@functools.lru_cache(None)
def number(name):
    """A number of a skill: "@308_a1_01" is one in SkillLiteParamData (that of skill level 1)."""
    if isinstance(name, str) and name.startswith("@"):
        return combat.table("SkillLiteParamData").get(name[1:], {}).get("PVEVal", 0.0)
    return name or 0.0


def info(skill):
    return combat.table("SkillLite/SkillInfo").get(str(skill), {})


@functools.lru_cache(None)
def form(skill):
    """What this skill makes of the player, if it is a Super that lasts."""
    return next((t for t in combat.table("SkillLiteTransformData").get("Data", {}).values()
                 if t.get("skillID") == skill and t.get("TransformType") == 1 and t.get("keepEnergy")), None)


@functools.lru_cache(None)
def of(reliquary):
    """The skills of a character, one for each button, apart from those that everybody has."""
    character = combat.table("ReliquaryData").get(str(reliquary), {})
    buttons = {}
    for skill in (*character.get("activeSkill_1", []), *character.get("activeSkill_2", []), character.get("superAbility")):
        if skill and info(skill):
            buttons.setdefault(info(skill)["FireType"], int(skill))
    return list(buttons.values())


class Abilities:
    """Those of a session's player."""
    def __init__(self, session):
        self.session = session
        self.spells = {}  # the number of an effect -> its spell
        self.fires = {}  # enemy -> until when he burns, when it hurts next, and how much
        self.blows = {}  # enemy -> how many in a row he has got, and when the last one
        self.form, self.until, self.leaving = None, 0.0, False  # the Super he is in, and when it ends

    def set(self, *path, value):
        self.session.set_attr(self.session.avatar_id, list(path), value)

    def spell(self, data):
        """An effect of the player begins."""
        if KEY_SPELL in data and KEY_ID in data:
            self.spells[data[KEY_ID]] = data[KEY_SPELL]
            self.spells.pop(data[KEY_ID] - 1000, None)  # long gone

    def hit(self, effect, enemy, hit):
        """An enemy was hit. False if it was by no effect of an ability, but by a shot."""
        spell, now = self.spells.get(effect), time.monotonic()
        cost = number(HURTS.get(spell)) or prologue.FIST_DAMAGE
        if spell in GROWS:
            more, most, seconds = map(number, GROWS[spell])
            row, last = self.blows.get(enemy, (0, 0.0))
            row = row + 1 if now - last < seconds else 0
            self.blows[enemy] = row, now
            cost *= 1 + min(row * more, most)
        if spell in HURTS:
            self.session.damage(enemy, hit, cost)
        if spell in AGAIN and self.session.monsters.get(enemy, 0) <= 0:
            self.charge(info(AGAIN[spell]), info(AGAIN[spell])["maxEnergy"])
        if spell in BURNS:
            self.burn(enemy, *map(number, BURNS[spell]))
        return spell is not None

    def burn(self, enemy, cost, seconds):
        now = time.time()
        self.fires[enemy] = [time.monotonic() + seconds, time.monotonic() + 1, cost]
        self.session.set_attr(enemy, ["BuffLite_syncBuffData", FIRE], {
            "cid": FIRE, "buffID": FIRE, "buffLevel": 1, "stackNum": 1, "casterID": self.session.avatar_id.decode()})
        self.session.set_attr(enemy, ["BuffLite_detailBuffData", FIRE], {
            "cid": FIRE, "maxStackNum": 1, "startTime": now, "endTime": now + seconds, "duration": seconds, "effectInterval": 1.0,
            "targetID": enemy.decode()})

    def charge(self, conf, energy):
        """The energy of a skill. From here on the client counts by itself (see prologue.skills)."""
        self.set("Slot_slotData", conf["FireType"], "curEnergy", value=float(energy))
        self.set("Slot_slotData", conf["FireType"], "refreshTime", value=time.time())
        self.session.entity_call("Slot.UpdateSlot", [conf["FireType"]], True, eid=self.session.avatar_id)

    def cast(self, skill):
        """The player uses a skill."""
        conf = info(skill)
        if conf.get("useEnergy"):
            self.charge(conf, conf["maxEnergy"] - conf["useEnergy"])
        if form(skill) and not self.form:
            self.enter(form(skill))

    @property
    def guard(self):
        """How much of a hit gets through to the player."""
        return SUPER_GUARD if self.form else 1.0

    def enter(self, new):
        """The Super begins. A button shows the last skill it was given, so the fire button now has its attack."""
        self.form, self.until = new, time.monotonic() + new["keepEnergy"]
        full = float(new["maxEnergy"])
        self.set("Slot_slotData", SUPER_ENERGY, value={
            "fireType": SUPER_ENERGY, "skillID": 0, "curEnergy": full, "maxEnergy": full, "useEnergy": 0.0,
            "rateData": {"base": {"rate": -full / new["keepEnergy"], "endTime": -1.0}}, "refreshTime": time.time(),
            "disable": False, "forbid": False, "stopRecover": False})
        attacks = prologue.skills(new["ReplaceSkills"])
        for skill in new["ReplaceSkills"]:
            self.set("SkillLite_skillData", skill, value=attacks["SkillLite_skillData"][skill])
            self.set("Slot_slotData", info(skill)["FireType"], value=attacks["Slot_slotData"][info(skill)["FireType"]])
        self.session.set_props(self.session.avatar_id, {"SuperAbility_transformID": new["TransformID"]})

    def tick(self, now):
        """Ten times a second."""
        for enemy, (until, again, cost) in list(self.fires.items()):
            if self.session.monsters.get(enemy, 0) <= 0:  # the client puts out the fires of the dead
                del self.fires[enemy]
            elif now >= again:
                self.fires[enemy][1] += 1
                x, y, z = self.session.places[enemy]
                self.session.damage(enemy, {prologue.KEY_HIT_POS: [x, y + 1.0, z]}, cost)
                if again >= until and self.fires.pop(enemy):
                    self.session.set_attr(enemy, ["BuffLite_syncBuffData", FIRE], None)
                    self.session.set_attr(enemy, ["BuffLite_detailBuffData", FIRE], None)
        if self.form and now > self.until + EXIT_AFTER:
            self.leave()
        elif self.form and now > self.until and not self.leaving:
            self.leaving = True
            self.session.set_props(self.session.avatar_id, {"SuperAbility_preExiting": True})

    def leave(self):
        """The Super is over: the client has said so, or did not answer."""
        if self.form:
            old, self.form, self.leaving = self.form, None, False
            self.blows.clear()
            self.session.entity_call("SuperAbility.ExitTransformServer", old["TransformID"], eid=self.session.avatar_id)
            self.session.set_props(self.session.avatar_id, {"SuperAbility_preExiting": False, "SuperAbility_transformID": 0})
            for skill in old["ReplaceSkills"]:
                self.set("SkillLite_skillData", skill, value=None)
                self.set("Slot_slotData", info(skill)["FireType"], value=None)
            self.set("Slot_slotData", SUPER_ENERGY, value=None)
