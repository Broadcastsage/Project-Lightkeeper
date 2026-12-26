"""The elemental shields of the enemies (docs/shields.md): in many activities elites have a shield of an element. The same element breaks it fast, and
then it bursts and hurts its owner; everything else does half. It is all from a recording of The Pit but for what is marked as ours.

Tables of the client: ActivityRuleData (challengeInfoNew: which elements an activity has), GameChallengeInfoData (what these names stand for) and
DamageHPShieldData (what a hit costs, by CombatUtils.CalcDamageRateForHPShield, which the live server shared with the client)."""
import random
import re
import time

import combat
import cordon
import gifts
import strikes

RANKS = {"Elite": 0.4, "Head": 0.182}  # MonsterPrefab.rank of who has a shield, and which share of the health it is
NAMES = {"arc": 1, "solar": 2, "void": 3}  # UConst.ElementType, for shieldType
TAGS = "Principal", "Vice"  # the first of the two elements of an activity, and the second one
WAVE = 3.0  # seconds: who comes together has the same element. That it is so is from the recording; which one the groups have is ours
WEAPON, SPELL = {False: 1, True: 2}, {False: 5, True: 6}  # DamageHPShieldData: a weapon or a skill of a player, without and with an element
SAME, OTHER = (5, 7), (6, 8)  # where the row has the rates of the health and of the shield
PLAIN = [1.0] * 11  # without that table
BURST = 0.67  # MONSTER_ELMENTAL_SHIELD_BREAK_DAMAGE_PERCENT: so much of the whole shield is what it costs him
QUIET, FILLS, EMPTY = 6.0, 3.0, 3.0  # seconds without a hit until it grows, until it is full, and how much later a broken one is back at once
STEP = 0.2  # seconds between two steps
KEY_ELEMENT, KEY_SHIELD, KEY_ON_SHIELD, KEY_BURST = 87, 89, 90, 91  # USkillLiteContextKey, for the numbers that the client shows
KEY_CAUGHT = "caught"  # between us and Session.damage: what the shield has taken


class Shield:
    def __init__(self, element, full):
        self.element, self.full, self.now, self.hit = element, full, full, 0.0


class Shields:
    """Those of the enemies of a session."""
    def __init__(self, session):
        self.session = session
        self.on, self.next = {}, 0.0  # enemy -> its Shield; when they grow again
        self.last, self.which = -WAVE, 0  # when an enemy with a shield came last, and which of the two elements it has

    def elements(self):
        """Those of the activity that he plays, the first and the second: [2] or [3, 2]"""
        play = self.session.strikes.gameplay
        if not play or strikes.course(play) != self.session.dungeon:
            return []
        names = cordon.perks(play) if self.session.strikes.cordon else strikes.rules(play).get("challengeInfoNew") or ()
        known = combat.table("GameChallengeInfoData")
        affixes = [affix for name in names for affix in known.get(name, {}).get("monsterAffixId", ()) if affix.endswith("Shield")]
        return [NAMES[word] for word in re.findall("arc|solar|void", affixes[0].lower())] if affixes else []

    def props(self, prefab_id, health):
        """What an enemy has that comes now, if it has a shield."""
        prefab = combat.table("BasePrefab/MonsterPrefab").get(prefab_id, {})
        share = RANKS.get(prefab.get("Property", {}).get("rank"))
        if not (share and prefab.get("shieldModifierAvaliable") and prefab.get("shieldEffects") and (found := self.elements())):
            return {}
        now = time.monotonic()
        if now > self.last + WAVE:
            self.which = random.randrange(2)
        self.last = now
        full = share * health
        return {"shieldType": found[self.which % len(found)], "shieldTag": TAGS[self.which % len(found)], "shield": full, "maxshield": full,
                "finalValue": {"maxHP": health, "maxShield": full}}

    def add(self, eid, props):
        """The enemy is there."""
        if "maxshield" in props:
            self.on[eid] = Shield(props["shieldType"], props["maxshield"])

    def remove(self, eid):
        self.on.pop(eid, None)

    def catch(self, eid, amount, how):
        """A hit of the player costs the shield something first: what is left for the health, and what the client shows about it (or nothing).
        how: the id of the weapon, or the number of the skill."""
        shield = self.on.get(eid)
        if not shield:
            return amount, {}
        element = gifts.element(self.session, how if isinstance(how, str) else None) or 0
        rates = combat.table("DamageHPShieldData").get(str((WEAPON if isinstance(how, str) else SPELL)[element > 0]), {}).get("rate") or PLAIN
        health, rate = (rates[at] for at in (SAME if element == shield.element else OTHER))
        shield.hit = time.monotonic()
        caught = min(shield.now, amount * rate)
        shown = {KEY_ELEMENT: element, KEY_SHIELD: shield.element, **({KEY_ON_SHIELD: True} if caught else {})}
        left = (amount - caught / rate) * health
        if caught:
            shield.now -= caught
            self.session.set_props(eid, {"shield": shield.now})
            if shield.now <= 0:
                self.session.entity_call("Behavior.RpcNotifyShieldExplode", element == shield.element, 1.0, self.session.avatar_id.decode(), eid=eid)
                if element == shield.element:
                    shown[KEY_BURST] = BURST * shield.full
        return left, {**shown, KEY_CAUGHT: caught}

    def tick(self, now):
        """Shields grow again."""
        if now < self.next:
            return
        self.next = now + STEP
        for eid, shield in self.on.items():
            quiet = now - shield.hit - QUIET
            if shield.now < shield.full and quiet > (0.0 if shield.now else EMPTY):
                shield.now = min(shield.full, shield.now + shield.full * STEP / FILLS) if shield.now else shield.full
                self.session.set_props(eid, {"shield": shield.now})
