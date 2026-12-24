"""The Sparrow (docs/sparrow.md): the player calls it, rides it, and gets off again.

The client drives it by itself: how fast it is, how it steers and what it looks like (SparrowVehicle, table VehicleParams). It asks the
server to put it there and to say who sits on it. What it can take and whom it runs over is the server's business; the client leaves
those columns of the table out (VehicleBase.InitVehicleParams)."""
import math
import time

import combat

FIRST = {"vehicleHP": 1500, "maxIdleTime": 10.0, "damage": 100.0, "harmMulti": 20.0, "harmRange": 2.0}  # those of v1020, without the table
GETS_OFF, SPEEDS_UP, SLOWS_DOWN = 98, 107, 108  # UConst.StateCmdType: EXIT_DRIVER_MODE, ENTER_ and EXIT_DRIVER_SPEED_MODE
FAST, AGAIN = 5.0, 1.0  # so fast it hurts whom it runs over (metres a second), and nobody twice within so many seconds: ours


def aside(point, start, end):
    """How far a point is from the way between two others."""
    way = [b - a for a, b in zip(start, end)]
    along = sum((p - a) * w for p, a, w in zip(point, start, way)) / sum(w * w for w in way)
    return math.dist(point, [a + w * min(1.0, max(0.0, along)) for a, w in zip(start, way)])


class Sparrow:
    """That of a session's player."""
    def __init__(self, session):
        self.session = session
        self.numbers, self.hp, self.until = FIRST, 0.0, 0.0  # until: when it goes if nobody sits on it
        self.leave()

    def leave(self):
        """The player travels: the client drops everything of the old place by itself."""
        self.eid = self.ridden = None  # ridden: the same entity id while he sits on it
        self.fast, self.at, self.hits = False, None, {}  # at: where he was, and when; hits: enemy -> when he was run over

    def call(self, data):
        """He calls it. As soon as it is there, the client gets on by itself (isFirstBorn)."""
        session, me = self.session, self.session.avatar_id.decode()
        self.send_away()
        self.numbers = {**FIRST, **combat.table("VehicleParams").get(data["charid"], {})}
        self.hp = self.numbers["vehicleHP"]
        self.eid = session.create_in_space("SparrowVehicle", {
            "charid": data["charid"], "ownerID": me, "driverID": "", "passengerID": "", "isFirstBorn": True, "createTime": time.time(),
            "hp": self.hp, "maxhp": self.hp, "finalValue": {"maxHP": self.hp},
            "rotation": [0.0, math.degrees(data["summonDir"]), 0.0]}, data["summonPos"])
        self.stay()
        session.set_props(session.avatar_id, {"Vehicle_summonVehicleID": self.eid.decode()})

    def stay(self):
        """It waits for him."""
        self.until = time.monotonic() + self.numbers["maxIdleTime"]

    def ride(self, eid):
        if eid.encode() == self.eid and not self.ridden:
            self.ridden, self.at = self.eid, None
            self.session.set_props(self.eid, {"driverID": self.session.avatar_id.decode()})
            self.session.set_props(self.session.avatar_id, {"Vehicle_steerVehicleID": eid})

    def get_off(self):
        """The client asks for it, and waits: for the player himself it does nothing when driverID changes (VehicleBase._OnSteerVehicle)."""
        if self.ridden:
            session, me = self.session, self.session.avatar_id
            self.ridden = None
            self.stay()
            session.set_props(self.eid, {"driverID": "", "isFirstBorn": False})
            session.set_props(me, {"Vehicle_steerVehicleID": ""})
            for command in (SLOWS_DOWN, GETS_OFF) if self.fast else (GETS_OFF,):
                session.entity_call("State.Handle", command, {"vehicleID": self.eid.decode()}, eid=me)

    def wound(self, enemy, damage, skill):
        """A bullet or a blow of an enemy has hit it, not him."""
        if self.eid:
            self.hp = max(0.0, self.hp - damage)
            self.session.set_props(self.eid, {"hp": self.hp})
            if not self.hp:  # the client throws him off
                self.send_away()

    def send_away(self):
        """It is not needed any more."""
        if self.eid:
            self.get_off()
            self.session.remove_entity(self.eid)
            self.session.set_props(self.session.avatar_id, {"Vehicle_summonVehicleID": ""})
            self.leave()

    def run_over(self, now):
        """The enemies in his way."""
        here, (before, then) = self.session.position, self.at or (None, 0.0)
        if here == before:
            return
        self.at = here, now
        if before and math.dist(here, before) > FAST * (now - then):
            for enemy in self.session.enemies.alive():
                if now > self.hits.get(enemy.eid, 0.0) + AGAIN and aside(enemy.pos, before, here) < self.numbers["harmRange"]:
                    self.hits[enemy.eid] = now
                    self.session.damage(enemy.eid, {}, self.numbers["damage"] * self.numbers["harmMulti"])

    def tick(self, now):
        """Ten times a second."""
        if self.ridden:
            self.run_over(now)
        elif self.eid and now >= self.until:
            self.send_away()


class Handlers:
    """The client's calls about the Sparrow, for GateSession."""
    def cs_Vehicle__Summon(self, eid, data, *rest):
        self.sparrow.call(data)

    def cs_Vehicle__Steer(self, eid, vehicle, *rest):
        self.sparrow.ride(vehicle)

    def cs_Vehicle__UnSteer(self, eid, vehicle="", *rest):
        self.sparrow.get_off()

    def cs_Vehicle__UnSummon(self, eid, *rest):
        self.sparrow.send_away()

    def cs_Vehicle__ProlongLife(self, eid, *rest):
        """He is about to get on again."""
        self.sparrow.stay()

    def cs_State__Handle(self, eid, command=0, *rest):
        """What the player does now."""
        if command in (SPEEDS_UP, SLOWS_DOWN):
            self.sparrow.fast = command == SPEEDS_UP

    def cs_SyncByClient(self, eid, *rest):
        """How it leans and steers, for the other players."""
