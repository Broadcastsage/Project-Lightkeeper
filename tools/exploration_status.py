"""Read-only exploration coverage report. Run with python -I tools/exploration_status.py [runtime]."""
import collections
import json
from pathlib import Path
import sys

TABLES = ("Ets2Data/DestTreasureBoxData", "Ets2Data/DestViewPointData", "Ets2Data/DestGamePlayData",
          "Ets2Data/DestInteractExplorationData")
PLACES = {1001: "Haven", 1002: "Jiangshi", 1003: "Red Sea Rift", 1004: "Ceres"}


def report(runtime):
    """Count each level once per destination. Return the missing names for the preparation hint."""
    root = Path(runtime)
    areas = collections.defaultdict(set)
    missing = set()
    for table in TABLES:
        path = root / "tables" / (table + ".json")
        if not path.is_file():
            print(f"Exploration coverage incomplete: missing {table}")
            continue
        with path.open(encoding="utf-8") as source:
            rows = json.load(source)
        for row in rows.values():
            name = row.get("etsName")
            if row.get("explorationID") and isinstance(name, str) and name.strip():
                dest = row.get("destID")
                areas[PLACES.get(dest, f"Destination {dest}")].add(name)
    for place, names in sorted(areas.items()):
        lost = {name for name in names if not (root / "levels" / (name + ".json")).is_file()}
        missing.update(lost)
        print(f"{place}: {len(names) - len(lost)}/{len(names)} exploration scripts present, {len(lost)} missing")
    return sorted(missing)


if __name__ == "__main__":
    report(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "runtime")
