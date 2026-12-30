"""The guns on the deck of the train (GPChargeCannonEntity, server/train.py) and the ship that one shoots down with them. docs/train.md.

The client turns the gun, fires and says when a shell has hit the ship (OnHitGP2SpaceShip), but only if that is there and open. The server gives
the player the seat, counts the hits and sends the ship away. How many hits it takes is ours, as well as that no shells have to be carried."""
import time

import missions
import strikes

FORM = "10047"  # SkillLiteTransformData: he sits at the gun, the fire button is skill 2590
USE = 1014  # InteractData, what the button says: that of the Scorch Cannon, ours
THERE = 256 + 2  # Status_state: SHOW and ACTIVE (UConst.SceneEntityStatus). Each section of four bits is a state of its own
OPEN, PLACE = 80, 1 << 44  # Openning; PLACE_HOLDER_2 to 5 are the places A to D of the ship. At D it is beside the third gun
AWAY = 1.0  # seconds: hits that are closer together are one. Ours


class Gun:
    def __init__(self, session, acts, gun, ship, hits):
        self.session, self.acts, self.key, self.ship, self.hits = session, acts, gun, ship, hits
        self.own, self.last = None, 0.0
        self.holder = session  # who sits at it: any of the players (crew.py)
        self.eid = acts.set(gun, THERE, **strikes.usable(USE, 0, None), GuideUI_visible=1)
        acts.set(ship, 5 * PLACE + OPEN + THERE)

    def use(self, eid, who=None):
        if eid == self.eid and not self.own:
            self.holder = who = who or self.session
            self.own = strikes.arm(who, FORM, eid, {"belongEtsName": missions.script(self.session.dungeon)[self.key]["script"],
                                                             "entityType": "GPChargeCannonEntity", "entityKey": self.key}, loaded=True)
            if self.own:
                who.ammo[strikes.HAND][2:] = [1, 0]  # without a bullet the skill cannot be used; firing does not take it
                who.show_ammo(strikes.HAND)

    def hit(self, eid, who=None):
        """Says whether that was the last one."""
        now = time.monotonic()
        if eid != self.eid or not self.own or self.holder is not (who or self.session) or self.hits <= 0 or now - self.last < AWAY:
            return False
        self.hits, self.last = self.hits - 1, now
        return self.hits == 0

    def rise(self):
        """His hands are empty again, and he can take the seat once more."""
        if self.own:
            strikes.disarm(self.holder, FORM, self.own)
            self.own = None
            if self.eid in self.session.guids:
                self.session.set_props(self.eid, {"Interact_carryOwnerID": ""})

    def over(self):
        self.rise()
        if self.eid in self.session.guids:
            self.acts.set(self.key, THERE)
            self.session.set_props(self.eid, {"Interact_cfgs": [], "GuideUI_visible": 0})
            self.acts.set(self.ship, 2 * PLACE + THERE)  # it flies off, closed
