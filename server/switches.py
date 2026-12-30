"""The switch panels on Cabal containers in the Red Sea Rift (docs/exploration.md)."""
import functools
import math
import time


@functools.lru_cache(None)
def panels():
    import exploration
    import missions
    found = {}
    for box, things, control, _ in exploration.puzzles((16,)):
        props = control["Property"]
        if control["Type"] != "PuzzleSwitchGroup" or props.get("changeWholeLine") or props.get("blockCoords"):
            continue
        rows, cols = props.get("rows"), props.get("cols")
        pos = missions.place(control)
        if not pos or not rows or not cols:
            continue
        x, y, z = pos
        yaw = math.radians(missions.turn(things, control))
        # Keep the panel upright, 1.3 metres between targets. The lower row stays at the level marker.
        places = {}
        for r in range(rows):
            for c in range(cols):
                across = 1.3 * (c - (cols - 1) / 2)
                places[r, c] = [x + math.cos(yaw) * across, y + 1.3 * (rows - 1 - r), z - math.sin(yaw) * across]
        on = frozenset((int(r), int(c)) for r, c in props.get("initState", []))
        if on and on < places.keys():
            found[box["treasureID"]] = box, places, on
    return found


class Panel:
    def __init__(self, session, box, places, on):
        self.session, self.box, self.places, self.on = session, box, places, set(on)
        self.balls, self.lights = {}, {}
        for cell in places:
            self.show(cell)

    def show(self, cell):
        import training
        import exploration
        if cell in self.on:
            # The same luminous symbol as in the Rift alignment puzzles.
            self.lights[cell] = exploration.symbol(self.session, {
                "effectID": "e32166", "effectScale": [2.0] * 3, "effectRotation": [0.0] * 3, "effectPos": self.places[cell]})
        turn = [0.0, 0.0 if cell in self.on else 90.0, 0.0]
        eid = self.session.create_in_space("TrackBall", {
            **training.TARGET, "createTime": time.time(), "rotation": turn, "MovingEnt_curRot": turn,
            "shapeArgs": [0.5] * 3}, self.places[cell])
        self.balls[cell] = eid
        self.session.area_switches[eid] = self, cell

    def hit(self, cell):
        import exploration
        r, c = cell
        changed = {(a, b) for a, b in self.places if abs(r - a) + abs(c - b) <= 1}
        self.on ^= changed
        solved = self.on == self.places.keys()
        for pos in self.places if solved else changed:
            eid = self.balls.pop(pos)
            del self.session.area_switches[eid]
            self.session.remove_entity(eid)
            if pos in self.lights:
                self.session.remove_entity(self.lights.pop(pos))
            if not solved:
                self.show(pos)
        if solved:
            exploration.show_chest(self.session, self.box)
