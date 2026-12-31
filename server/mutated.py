"""Mutated Shield (Activities > Season, docs/mutated.md): operations in which the leaders and the boss have a shield that only a Light ability can
break. Which one the player has says the Light Ability Card that he has equipped, and what he has to do for it: defeat ten Cabal with a machine gun.

Tables of the client: MutatedShieldGameplayData (which shield, how much of it, and what else its owner does), MutatedShieldTagData (the kinds
of shields), MutatedShieldSkillItemData (the cards: skill, task, and what a hit takes) and TargetListenData (the tasks). No recording has it."""
import functools
import json
import math
import re
import time

import combat
import solo
import strikes

TASK = "lightcard"  # the objective of a card
# What is ours, because no table says it
OWNERS = {"MiniBoss", "Boss"}  # MonsterPrefab.rank of who has such a shield. Where nobody has one of these it is the leaders (Head)
WRONG = 0.1  # what a Light ability of another kind takes: nobody else is there who could have the right one
PATIENCE = 60.0  # seconds with the owner of a shield until the Light ability is there without the task: maybe nobody is left to defeat
REACH, AGAIN = 8.0, 0.5  # metres and seconds: whom the ability reaches when it says nothing about a hit, and how often it hits the same enemy
RAGE = 1.5  # how much harder the enemies near him hit. The table says 5, which would be death
AEGIS, HEAL, RAMPAGE, CAGE = "msAegis01", "msHeal01", "msOverload01", "msCage01"
WEAPON, ABILITY = 1, 2  # TargetListenData.condition.damageType


def layers(gameplay):
    return combat.table("MutatedShieldGameplayData").get(str(gameplay), {}).get("mutatedShieldParams") or []


def params(gameplay):
    """The shield of an activity: {"shieldType", "shieldValue", "perkID"}"""
    rows = layers(gameplay)
    return rows[0] if rows and strikes.rules(gameplay).get("enableMutatedShield") else {}


def card(item):
    return combat.table("MutatedShieldSkillItemData").get(str(item), {})


def tag(skill):
    """The kind of shield that a Light ability breaks."""
    return combat.table("SkillLite/SkillInfo").get(str(skill), {}).get("mutatedShieldTag", 0)


def fits(skill, kind):
    """The harder kinds (4 to 6) need the ability of an easy one first. The hit of one player does both, which is ours."""
    return tag(skill) in (kind, combat.table("MutatedShieldTagData").get(str(kind), {}).get("baseShieldTag"))


def rank(prefab_id):
    return combat.table("BasePrefab/MonsterPrefab").get(prefab_id, {}).get("Property", {}).get("rank")


@functools.lru_cache(None)
def owners(dungeon):
    """Which ranks have such a shield in a place, by who is there (DungeonMonstersData)."""
    here = {rank(prefab) for prefab in re.findall(r"\w+", json.dumps(combat.table("DungeonMonstersData").get(str(dungeon), {})))}
    return OWNERS if OWNERS & here else {"Head"}


class Mutated:
    """The Light ability of a session's player, and the shields of his enemies."""
    def __init__(self, session):
        self.session = session
        self.on, self.hits = {}, {}  # enemy -> [what is left of the shield, all of it]; when it was hit last
        self.second = {}  # enemy -> current tag after the first shield breaks
        self.kept = set()  # enemies that nothing hurts for a moment (msAegis01)
        self.count, self.ready, self.since, self.next, self.turn = 0, False, 0.0, 0.0, 0
        self.cage, self.again = None, 0.0  # lock, trapped player, shield owner, expiry; next possible cast
        self.told = False  # whether the task is on the screen

    @property
    def here(self):
        play = self.session.strikes.gameplay
        return params(play) if play and strikes.course(play) == self.session.dungeon else {}

    # ---- cards ----
    @property
    def item(self):
        """The card that he has equipped."""
        item = self.session.avatar.get("lightCard", 0)
        return item if self.session.avatar.get("items", {}).get(str(item)) else 0

    def login(self):
        """The properties for the login."""
        return {"SkillCard_skillCardItemID": self.item}

    def equip(self, item):
        if item and not (card(item) and self.session.avatar.get("items", {}).get(str(item))):
            return
        self.session.avatar["lightCard"] = item
        self.session.set_props(self.session.avatar_id, {"SkillCard_skillCardItemID": item})

    def begin(self):
        """He is in the activity. Without a card he gets the best one that he has."""
        self.count, self.ready, self.since = 0, False, 0.0
        if kind := self.here.get("shieldType"):
            own = [int(item) for item, number in self.session.avatar.get("items", {}).items() if number and card(item)]
            if own and not self.item:
                self.equip(max(own, key=lambda item: (fits(card(item)["skillID"], kind), card(item)["value"])))
            if self.item:
                self.tell(combat.table("ItemData").get(str(self.item), {}))

    def tell(self, item):
        """The task of the card on the left of the screen: the text of the item. None: not any more."""
        if self.told:
            self.session.set_attr(self.session.avatar_id, ["Task_taskUIControlNodes", TASK], None)
        self.told = bool(item)
        if item:
            strikes.objective(self.session, TASK, item["name"], item["desc"], self.count, self.needed)

    @property
    def needed(self):
        return combat.table("TargetListenData").get(str(card(self.item).get("targetID")), {}).get("targetValue", 1)

    def killed(self, enemy, how):
        """An enemy is dead: maybe that was the task. how: see Session.damage."""
        # A broken shield stays in on until despawn. Leave it there for aura cleanup.
        if enemy.eid in self.on:
            drop = self.here.get("dropID")
            if isinstance(drop, (str, int)) and drop:
                self.session.rewards.owner_drop(drop, enemy.pos)
        if self.ready or not self.item or not self.here:
            return
        wants = combat.table("TargetListenData").get(str(card(self.item).get("targetID")), {}).get("condition", {})
        prefab, gun = combat.table("BasePrefab/MonsterPrefab").get(enemy.prefab_id, {}), isinstance(how, str)
        weapon = combat.table("WeaponData").get(how, {}) if gun else {}
        own = combat.table("RoleData").get(self.session.characters.role, {}).get("elementType")
        if (wants.get("damageType") == (WEAPON if gun else ABILITY) and wants.get("weaponType") in (None, weapon.get("gunType"))
                and wants.get("elementType") in (None, own) and wants.get("prototype") in (None, prefab.get("prototype"))
                and wants.get("monsterType") in (None, prefab.get("Property", {}).get("race"))):
            self.count += 1
            if self.count >= self.needed:
                self.wake()
            elif self.told:
                strikes.progress(self.session, TASK, self.count, self.needed)

    def wake(self):
        """The Light ability is there, on a button of its own."""
        self.ready = True
        self.tell(None)
        strikes.skills(self.session, {"skillID": card(self.item)["skillID"], "ReplaceSkills": []}, True)

    def leave(self):
        self.release()
        self.again = 0.0
        if self.ready:
            strikes.skills(self.session, {"skillID": card(self.item)["skillID"], "ReplaceSkills": []}, False)
        self.tell(None)
        self.on.clear()
        self.second.clear()
        self.hits.clear()
        self.kept.clear()
        self.count, self.ready = 0, False

    def remove(self, eid):
        if self.cage and self.cage[2] == eid:
            self.release()
        self.on.pop(eid, None)
        self.second.pop(eid, None)
        self.hits.pop(eid, None)
        self.kept.discard(eid)

    def won(self):
        """The card is used up ("Consumable"); that this happens at the end is ours."""
        self.release()
        if self.here and self.item:
            self.session.rewards.pay(self.item, 1)
            self.equip(self.item)

    # ---- shields ----
    def props(self, prefab_id):
        """What an enemy has that comes now."""
        here = self.here
        if not here or rank(prefab_id) not in owners(self.session.dungeon):
            return {}
        full = float(here["shieldValue"])
        return {"mutatedShieldType": here["shieldType"], "shield": full, "maxshield": full}

    def add(self, eid, props):
        if props.get("mutatedShieldType"):
            self.on[eid] = [props["shield"], props["shield"]]
            if not self.since:
                self.since = time.monotonic()
                self.session.quests.say(combat.table("MutatedShieldTagData").get(str(props["mutatedShieldType"]), {}).get("dialog"))

    def holds(self, eid):
        """Whether nothing but a Light ability hurts this enemy."""
        return eid in self.on and self.on[eid][0] > 0

    def next_shield(self, eid):
        """Only an explicit second layer. Perks and loot belong to the owner throughout."""
        if eid in self.second or not self.here:
            return False
        rows = layers(self.session.strikes.gameplay)
        if len(rows) < 2 or not isinstance(rows[1], dict):
            return False
        kind, full = rows[1].get("shieldType"), rows[1].get("shieldValue")
        if type(kind) is not int or kind not in range(1, 7) or type(full) not in (int, float) or not 0 < full < math.inf:
            return False
        self.second[eid] = kind
        self.on[eid] = [full, full]
        self.session.set_props(eid, {"mutatedShieldType": kind, "shield": full, "maxshield": full})
        return True

    def strike(self, eid, skill):
        """A Light ability has hit an enemy."""
        now = time.monotonic()
        if not self.holds(eid) or now < self.hits.get(eid, 0.0) + AGAIN:
            return
        self.hits[eid] = now
        kind, shield = self.second.get(eid, self.here.get("shieldType")), self.on[eid]
        shield[0] = max(0.0, shield[0] - card(self.item).get("value", 0) / solo.share(self.session) * (1.0 if fits(skill, kind) else WRONG))
        if not shield[0] and self.next_shield(eid):
            return
        if not shield[0] and self.cage and self.cage[2] == eid:
            self.release()
        self.session.set_props(eid, {"shield": shield[0]})
        self.session.log(f"mutated shield: {shield[0]:.0f} of {shield[1]:.0f} left")

    def cast(self, skill):
        """He uses his Light ability. Whoever is near is hit, whatever the client says about it later."""
        if tag(skill):
            for eid, place in list(self.session.places.items()):
                if self.holds(eid) and math.dist(place, self.session.position) < REACH:
                    self.strike(eid, skill)

    def rage(self, enemy):
        """How much harder an enemy hits."""
        places = self.session.places
        near = self.on and self.here.get("perkID") == RAMPAGE and any(
            self.holds(eid) and math.dist(places[eid], enemy.pos) < self.number("range") for eid in self.on if eid in places)
        return RAGE if near else 1.0

    def number(self, name):
        return combat.table("GameplayModifierData").get(self.here.get("perkID"), {}).get("params", {}).get(name, 0.0)

    def pace(self, one, value):
        import handling
        for pace in handling.PACES:
            one.set_attr(one.avatar_id, [handling.ATTR, f"{pace}@add@Cage@entity"], value)

    def release(self):
        if self.cage:
            lock, one, _, _ = self.cage
            self.cage = None
            self.pace(one, None)
            if lock in self.session.guids:
                self.session.remove_entity(lock)

    def hit(self, eid):
        """The prisoner or a teammate shot the marked lock."""
        if not self.cage or self.cage[0] != eid:
            return False
        self.release()
        return True

    def prison(self, now, owners):
        """A breakable lock in front of the nearest player. See docs/mutated.md."""
        if self.cage:
            _, one, owner, end = self.cage
            if now >= end or owner not in owners or one not in self.session.crew.standing():
                self.release()
                self.again = now + self.number("cd")
            return
        if not owners:
            self.again = 0.0
            return
        if not self.again:
            self.again = now + self.number("cd")
        if now < self.again:
            return
        targets = [(math.dist(one.position, self.session.places[eid]), one, eid) for one in self.session.crew.standing()
                   if one.position and one.landed for eid in owners]
        if not targets:
            return
        distance, one, owner = min(targets, key=lambda target: target[0])
        if distance > 25:
            return
        import fights
        x, y, z = one.position
        spot = (x + 3 * math.sin(one.yaw), y + 1, z + 3 * math.cos(one.yaw))
        props = {**fights.CRYSTAL, "charid": "s4389", "camp": 3, "maxhp": 1.0, "hp": 1.0, "createTime": time.time(),
                 "GuideUI_visible": 1, "GuideUI_style": 1, "GuideUI_offset": [0, 1.5, 0]}
        lock = self.session.create_in_space("Destructible", props, spot)
        self.cage = lock, one, owner, now + self.number("duration")
        self.again = now + self.number("cd")
        self.pace(one, -0.85)

    def tick(self, now):
        """What the owners of a shield do now and then."""
        if now < self.next or not self.on or not self.here:
            return
        self.next = now + 1.0
        if not self.ready and self.item and self.since and now > self.since + PATIENCE:
            self.wake()
        owners = [eid for eid in self.on if self.holds(eid) and eid in self.session.places and self.session.monsters.get(eid, 0) > 0]
        if self.here.get("perkID") == CAGE:
            self.prison(now, owners)
        if not owners:
            for enemy in filter(None, map(self.session.enemies.find, self.kept)):
                self.session.strikes.protect(enemy, False)
            self.kept.clear()
            return
        perk, every = self.here.get("perkID"), max(1.0, self.number("cd"))
        turn, before, self.turn = int(now // every), self.turn, int(now // every)
        if turn == before or perk not in (AEGIS, HEAL):
            return
        for enemy in self.session.enemies.alive():
            if enemy.eid not in self.kept and not any(math.dist(self.session.places[eid], enemy.pos) < self.number("range") for eid in owners):
                continue
            if perk == HEAL:
                full = self.session.full[enemy.eid]
                self.session.monsters[enemy.eid] = min(full, self.session.monsters[enemy.eid] + self.number("ratio") * full)
                self.session.set_props(enemy.eid, {"hp": self.session.monsters[enemy.eid]})
            elif enemy.eid not in self.on and (enemy.eid in self.kept or not turn % 2):
                self.session.strikes.protect(enemy, not turn % 2)
                self.kept.discard(enemy.eid) if turn % 2 else self.kept.add(enemy.eid)


class Handlers:
    """What the client asks for."""
    def cs_SkillCard__EquipSkillCard(self, eid, item, *rest):
        self.mutated.equip(int(item))

    def cs_SkillCard__UnequipSkillCard(self, eid, *rest):
        self.mutated.equip(0)
