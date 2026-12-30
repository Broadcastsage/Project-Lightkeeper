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
        # Keep the panel upright, one metre between targets. The lower row stays at the level marker.
        places = {}
        for r in range(rows):
            for c in range(cols):
                across = c - (cols - 1) / 2
                places[r, c] = [x + math.cos(yaw) * across, y + rows - 1 - r, z - math.sin(yaw) * across]
        on = frozenset((int(r), int(c)) for r, c in props.get("initState", []))
        if on and on < places.keys():
            found[box["treasureID"]] = box, places, on
    return found


class Panel:
    def __init__(self, session, box, places, on):
        self.session, self.box, self.places, self.on = session, box, places, set(on)
        self.balls = {}
        for cell in places:
            self.show(cell)

    def show(self, cell):
        import training
        size = 0.7 if cell in self.on else 0.35
        eid = self.session.create_in_space("TrackBall", {
            **training.TARGET, "createTime": time.time(), "rotation": [0.0, 0.0, 0.0],
            "scale": size, "shapeArgs": [size / 2] * 3}, self.places[cell])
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
            if not solved:
                self.show(pos)
        if solved:
            exploration.show_chest(self.session, self.box)
