"""What the stories of the missions share (prologue.py, unsheathed.py)."""
import math


def some(number, prefab, place, yaw):
    """A group: side by side, 1.5 m apart."""
    x, y, z = place
    across = [(i - (number - 1) / 2) * 1.5 for i in range(number)]
    return [(prefab, (x + a * math.cos(math.radians(yaw)), y, z - a * math.sin(math.radians(yaw))), yaw) for a in across]
