"""The soldiers of Haven at the square of the first mission (docs/prologue.md, "The militia"). They aim at the Fallen and shoot in bursts.
Nobody can hurt them, and their bullets cost nothing: the fight is the player's."""
import math
import random

import combat
import enemies

# The level script: NpcPrefab -> its post
POSTS = {"n2224": (-532.3, 101.0, 713.6), "n2225": (-524.9, 101.2, 720.9), "n2226": (-521.2, 103.5, 726.0),
         "n2227": (-525.1, 101.2, 717.2), "n2228": (-529.1, 101.2, 715.5)}
GUNMAN = "Common_NPC_Guerrilla_RedSea"  # MonsterPrefab: it has the skill that all the militia shoot with, and their rifle
REST = (0.8, 2.5)  # seconds between two bursts; ours


class Soldier:
    def __init__(self, eid, position):
        self.eid, self.pos, self.target = eid, position, None
        self.shoots, self.shot, self.shots = 0.0, 0, 0  # when the next shot is, and which one of a burst


class Militia:
    def __init__(self, session):
        self.session, self.soldiers = session, []

    def forget(self):
        """The player travels. The client drops them by itself."""
        self.soldiers = []

    def come(self):
        if self.soldiers:
            return
        rifle = combat.table("BasePrefab/NpcPrefab")[next(iter(POSTS))]["weaponIDList"][0]
        for name, place in POSTS.items():
            self.soldiers.append(Soldier(self.session.create_person(name, place, free=True, Weapon_weapons={
                rifle: {"weaponID": rifle, "isShow": True, "attachBone": "", "exoticResonance": {}}}), place))

    def tick(self, now):
        """Ten times a second."""
        there = [e for e in self.session.enemies.alive() if not e.arrival] if self.soldiers else []
        fight = self.session.combat
        gun = there and combat.gun(GUNMAN, fight.scene, fight.level)
        for soldier in self.soldiers:
            enemy = min(there, key=lambda e: math.dist(e.pos, soldier.pos), default=None)
            if enemy and enemy.eid != soldier.target:
                self.session.set_props(soldier.eid, {"faceType": enemies.FACE_ENTITY, "targetID": enemy.eid.decode()})
                soldier.shoots = now + random.uniform(*REST)
            soldier.target = enemy and enemy.eid
            if enemy and gun and now > soldier.shoots:
                self.shoot(soldier, gun, now)

    def shoot(self, soldier, gun, now):
        if soldier.shot >= soldier.shots:
            soldier.shot, soldier.shots = 0, random.randint(*gun.burst)
        soldier.shot += 1
        soldier.shoots = now + (gun.interval[0] if soldier.shot < soldier.shots else random.uniform(*REST))
        self.session.combat.show_shot(soldier, gun, soldier.target.decode())
