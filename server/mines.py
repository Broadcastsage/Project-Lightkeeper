"""Mines with a laser (TripMine) of a strike: whoever walks into the beam, or shoots at the mine, sets it off. The level script has their places and
directions. How far each beam gets, their model and how far the explosion reaches are from a recording (docs/strikes.md)."""
import asyncio
import math
import time

import combat
import missions

MODEL, BLAST = "s4381", 7.0  # BaseModel; metres
PROPS = {"camp": 3, "delayExplodeTime": 0.3, "explodeRange": BLAST}
WIDE, BODY = 0.6, (0.3, 1.0, 1.6)  # metres: so near the beam, at his shins, his chest or his head; ours
SHARE = 0.6  # of his health and shield, if he stands next to it, and half of it at the edge; ours
STEP, GONE = 0.1, 1.0  # seconds: how often he is looked for, and until a mine that has gone off is no more


def end(thing, things, key, length):
    """Where the beam of a mine ends."""
    down, turn, _ = map(math.radians, missions.ids(things, key)["rotation"])
    way = math.sin(turn) * math.cos(down), -math.sin(down), math.cos(turn) * math.cos(down)
    return tuple(a + length * b for a, b in zip(missions.place(thing), way))


def beside(spot, start, to):
    """How far a place is from a beam."""
    along = [b - a for a, b in zip(start, to)]
    share = sum((p - a) * v for p, a, v in zip(spot, start, along)) / (sum(v * v for v in along) or 1.0)
    return math.dist(spot, [a + v * max(0.0, min(1.0, share)) for a, v in zip(start, along)])


class Mines:
    """Those of a mission. They are there until he leaves it. mines: [(key of the level script, how long the beam is)]."""
    def __init__(self, session, acts, mines):
        self.session, self.acts, self.beams = session, acts, {}  # entity -> (its place, where the beam ends)
        things, health = missions.script(session.dungeon), combat.health("Common_Fallen_Dreg_Pistol_Normal", session.combat.scene, session.combat.level)
        for key, length in mines:
            thing = things[key]
            known = {name: value for name, value in thing["Property"].items() if name in ("shapeArgs", "shapeOffset", "useTripRay", "canBeExplode")}
            to = end(thing, things, key, length)
            eid = session.create_in_space("TripMine", {**known, **missions.ids(things, key), **PROPS, "charid": MODEL, "createTime": time.time(),
                                                       "hp": health, "maxhp": health, "infaredEndpoint": list(to)}, missions.place(thing))
            self.beams[eid] = missions.place(thing), to
        self.tick()

    def tick(self):
        session = self.session
        if session.acts is not self.acts or not self.beams or time.monotonic() - session.last_seen > 60:
            return
        if session.position and session.arrived and not session.combat.dead and not session.watching:
            x, y, z = session.position
            for eid, beam in list(self.beams.items()):
                if any(beside((x, y + up, z), *beam) < WIDE for up in BODY):
                    self.explode(eid)
        asyncio.get_running_loop().call_later(STEP, self.tick)

    def explode(self, eid):
        """It goes off, and hurts him if he is near. Returns whether there was such a mine."""
        if eid not in self.beams:
            return False
        session, (spot, _) = self.session, self.beams.pop(eid)
        session.set_props(eid, {"hp": 0.0, "Status_state": 3})
        asyncio.get_running_loop().call_later(GONE, lambda: eid in session.guids and session.remove_entity(eid))
        away = math.dist((session.position[0], session.position[1] + BODY[1], session.position[2]), spot)
        if away < BLAST:
            full = session.combat.full
            whole = full["shield"] / combat.SHIELD_RATE + full["hp"] / combat.HEALTH_RATE
            session.combat.wound(None, SHARE * (1 - away / BLAST / 2) * whole, None)
        return True
