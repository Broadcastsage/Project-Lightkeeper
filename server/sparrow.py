"""The Sparrow (docs/sparrow.md): the player calls it, rides it, and gets off again.

The client drives it by itself: how fast it is, how it steers and what it looks like (SparrowVehicle, table VehicleParams). It asks the
server to put it there and to say who sits on it. What it can take and whom it runs over is the server's business; the client leaves
those columns of the table out (VehicleBase.InitVehicleParams)."""
import math
import time

import combat
import gate

FIRST = {"vehicleHP": 1500, "maxIdleTime": 10.0, "damage": 100.0, "harmMulti": 20.0, "harmRange": 2.0}  # those of v1020, without the table
GETS_OFF, SPEEDS_UP, SLOWS_DOWN = 98, 107, 108  # UConst.StateCmdType: EXIT_DRIVER_MODE, ENTER_ and EXIT_DRIVER_SPEED_MODE
MINE = 6000001  # ItemData: the one that every player has
PLAIN = "v1001"  # what an item looks like that DressData does not know (EquipUtils.GetVehicleCharIDByItemID)
DRESSES = {"helmet": 0, "roleDress": 0, "ghost": 6110001, "teleportEffect": 0, "reliquary": 0}  # what else a new player wears, as recorded
BESIDE, LENT = 2.5, 4.0  # metres in front of him, and seconds until he gets another one: ours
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
        self.items = {}  # character -> the item (ItemData) that he rides
        self.numbers, self.hp, self.until = FIRST, 0.0, 0.0  # until: when it goes if nobody sits on it
        self.leave()

    def leave(self):
        """The player travels: the client drops everything of the old place by itself."""
        self.eid = self.ridden = None  # ridden: the same entity id while he sits on it
        self.again = 0.0  # when he gets another one, in a mission that he rides through
        self.seen, self.spot = None, None  # seen: its properties, for the other players (others.py); spot: where it stands without him, and its direction
        self.fast, self.at, self.hits = False, None, {}  # at: where he was, and when; hits: enemy -> when he was run over
        self.runs = False  # it is running over somebody right now

    # ---- which one it is ----
    def props(self, props):
        """For the login: fills in Role_roleData, and gives the other properties."""
        saved = self.session.avatar.get("sparrows", {})
        for role, data in props["Role_roleData"].items():
            data["dresses"] = dict(data.get("dresses") or {})  # those of a character that comes from the live game
            self.items[role] = data["dresses"]["vehicle"] = saved.get(role) or data["dresses"].get("vehicle") or MINE
        props["Dress_vehicleBag"].setdefault(MINE, int(time.time()))
        return {"Dress_dressData": {**DRESSES, **props.get("Dress_dressData", {}), "vehicle": self.item()}}

    def item(self):
        """That of the character who the player is now."""
        return self.items.get(self.session.characters.role, MINE)

    def model(self, item=None):
        return combat.table("DressData").get(str(item or self.item()), {}).get("vehicleID", PLAIN)

    def choose(self, item, *roles):
        """These characters ride another one from now on (Wardrobe.put_on)."""
        session, me = self.session, self.session.avatar_id
        for each in roles:
            self.items[each] = session.avatar.setdefault("sparrows", {})[each] = item
            session.set_attr(me, ["Role_roleData", each, "dresses", "vehicle"], item)
        gate.DB.save()
        self.show()

    def show(self):
        """The player is somebody else, or rides something else."""
        self.session.set_attr(self.session.avatar_id, ["Dress_dressData", "vehicle"], self.item())

    # ---- in the open world ----
    def allowed(self):
        """Whether one may call it here, as in the client (UIUtils.CheckDungeonCanCallVehicle). Without the tables we do not know."""
        place = combat.table("SpaceData").get(str(self.session.spaceno))
        dungeon = combat.table("DungeonData").get(str(self.session.dungeon), {}) if self.session.dungeon else {}
        if dungeon.get("clientCanVehicle"):  # where its map has an area for that, such as the way to The Pit: the client knows it (VehiclePermitFlag)
            return True
        return dungeon.get("vehicle") != 1 and (place is None or bool(place.get("enableCallVehicle")))

    def call(self, data):
        """He calls it. As soon as it is there, the client gets on by itself (isFirstBorn)."""
        session, me = self.session, self.session.avatar_id.decode()
        self.send_away()
        self.numbers = {**FIRST, **combat.table("VehicleParams").get(data["charid"], {})}
        self.hp = self.numbers["vehicleHP"]
        props = {"charid": data["charid"], "ownerID": me, "driverID": "", "passengerID": "", "isFirstBorn": True, "createTime": time.time(),
                 "hp": self.hp, "maxhp": self.hp, "finalValue": {"maxHP": self.hp}}
        self.eid = session.create_in_space("SparrowVehicle", {**props, "rotation": [0.0, math.degrees(data["summonDir"]), 0.0]}, data["summonPos"])
        self.seen, self.spot = {**props, "isFirstBorn": False}, (tuple(data["summonPos"]), data["summonDir"])
        self.stay()
        session.others.rode()
        session.set_props(session.avatar_id, {"Vehicle_summonVehicleID": self.eid.decode()})

    def lend(self):
        """He gets one, in a mission that he rides through but where he cannot call it (Prologue.rides). It stands in front of him."""
        (x, y, z), yaw = self.session.position, self.session.yaw
        self.call({"charid": self.model(), "summonPos": [x + BESIDE * math.sin(yaw), y + 0.5, z + BESIDE * math.cos(yaw)], "summonDir": yaw})

    def race(self, eid):
        """He sits on this one, in a race: it runs over whom it meets, and he cannot get off."""
        self.eid = self.ridden = eid
        self.numbers = {**FIRST, **combat.table("VehicleParams").get(self.model(), {})}
        self.hp = self.numbers["vehicleHP"]

    def change(self, props):
        """For him and for those who see it."""
        self.session.set_props(self.eid, props)
        if self.seen:  # that of a race is only his
            self.seen = {**self.seen, **props}
            self.session.others.rode()

    def stay(self):
        """It waits for him."""
        self.until = time.monotonic() + self.numbers["maxIdleTime"]

    def ride(self, eid):
        if eid.encode() == self.eid and not self.ridden:
            self.ridden, self.at = self.eid, None
            self.change({"driverID": self.session.avatar_id.decode()})
            self.session.set_props(self.session.avatar_id, {"Vehicle_steerVehicleID": eid})

    def get_off(self):
        """The client asks for it, and waits: for the player himself it does nothing when driverID changes (VehicleBase._OnSteerVehicle)."""
        if self.ridden and not self.session.race.data:
            session, me = self.session, self.session.avatar_id
            self.ridden, self.spot = None, (session.position, session.yaw)
            self.stay()
            self.change({"driverID": "", "isFirstBorn": False})
            session.set_props(me, {"Vehicle_steerVehicleID": ""})
            for command in (SLOWS_DOWN, GETS_OFF) if self.fast else (GETS_OFF,):
                session.entity_call("State.Handle", command, {"vehicleID": self.eid.decode()}, eid=me)

    def wound(self, enemy, damage, skill):
        """A bullet or a blow of an enemy has hit it, not him. In a race that costs nothing (ours)."""
        if self.eid and not self.session.race.data:
            self.hp = max(0.0, self.hp - damage)
            self.change({"hp": self.hp})
            if not self.hp:  # the client throws him off
                self.send_away()

    def send_away(self):
        """It is not needed any more."""
        if self.eid:
            self.get_off()
            self.session.remove_entity(self.eid)
            self.session.set_props(self.session.avatar_id, {"Vehicle_summonVehicleID": ""})
            self.leave()
            self.session.others.rode()
            self.again = time.monotonic() + LENT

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
                    self.runs = True
                    self.session.damage(enemy.eid, {}, self.numbers["damage"] * self.numbers["harmMulti"])
                    self.runs = False

    def tick(self, now):
        """Ten times a second."""
        if self.ridden:
            self.run_over(now)
        elif self.eid and now >= self.until:
            self.send_away()
        elif not self.eid and now >= self.again and self.session.rides and self.session.settled and not self.session.combat.dead:
            self.lend()


class Handlers:
    """The client's calls about the Sparrow, for GateSession."""
    def cs_Vehicle__PutOnRoleVehicle(self, eid, item, role, everybody=False, *rest):
        self.wardrobe.put_on("vehicle", int(item), role, bool(everybody))
        self.race.chosen()

    def cs_Vehicle__Summon(self, eid, data, *rest):
        if self.sparrow.allowed():
            self.sparrow.call(data)
        else:
            self.log(f"sparrow: not in {self.spaceno}, dungeon {self.dungeon}")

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
        self.others.does("State.HandleFromRPC", command, *rest)
        self.filming(command)
        if command in (SPEEDS_UP, SLOWS_DOWN):
            self.sparrow.fast = command == SPEEDS_UP

    def cs_SyncByClient(self, eid, how=None, *rest):
        """How it leans and steers, for the other players."""
        self.others.leans(eid, how)
