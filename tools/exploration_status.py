"""Read-only exploration coverage report. Run with python -I tools/exploration_status.py [runtime]."""
import collections
import json
from pathlib import Path
import sys

TABLES = ("Ets2Data/DestTreasureBoxData", "Ets2Data/DestViewPointData", "Ets2Data/DestGamePlayData",
          "Ets2Data/DestInteractExplorationData")
PLACES = {1001: "Haven", 1002: "Jiangshi", 1003: "Red Sea Rift", 1004: "Ceres"}


PUZZLES = {5: "ShootingAreaEntity", 11: "ShootingAreaEntity", 16: "PuzzleSwitchGroup",
           **dict.fromkeys((12, 13, 19, 20), "DestinationUniversalGameplay")}
MARKERS = {"Ets2Data/DestTreasureBoxData": ("chests", "SceneTreasureBox"),
           "Ets2Data/DestGamePlayData": ("puzzles", None),
           "Ets2Data/DestViewPointData": ("photos", "DestinationViewPoint"),
           "Ets2Data/DestInteractExplorationData": ("quests", "InteractExplorationEntity")}


def level(root, name):
    """Keep only the entity types. Large level files need not stay in memory."""
    try:
        with (root / "levels" / (name + ".json")).open(encoding="utf-8") as source:
            entities = json.load(source)["Entities"]
        if not isinstance(entities, dict):
            return "invalid"
        return {key: row.get("Type") for key, row in entities.items() if isinstance(row, dict)}
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError, KeyError, TypeError):
        return "invalid"


def report(runtime):
    """Count distinct scripts per destination and check the marker keys used by the server."""
    root = Path(runtime)
    areas = collections.defaultdict(set)
    markers = collections.defaultdict(list)
    for table in TABLES:
        path = root / "tables" / (table + ".json")
        try:
            with path.open(encoding="utf-8") as source:
                rows = json.load(source)
            if not isinstance(rows, dict) or not all(isinstance(row, dict) for row in rows.values()):
                raise ValueError
        except FileNotFoundError:
            print(f"Exploration coverage incomplete: missing {table}")
            continue
        except (OSError, ValueError):
            print(f"Exploration coverage incomplete: unreadable {table}")
            continue
        for row in rows.values():
            name = row.get("etsName")
            if not row.get("explorationID") or not isinstance(name, str) or not name.strip():
                continue
            dest = row.get("destID")
            place = PLACES.get(dest, f"Destination {dest}")
            areas[place].add(name)
            if table in MARKERS:
                label, kind = MARKERS[table]
                if label == "puzzles":
                    # Unknown types still need a controller with the right key.
                    kind = PUZZLES.get(row.get("typeID"))
                raw = row.get("gamePlayKey" if label == "puzzles" else "onlyKey")
                key = raw.removeprefix(name + "_") if isinstance(raw, str) else None
                markers[place].append((label, name, key, kind))

    levels = {name: level(root, name) for name in set().union(*areas.values())}
    incomplete = {name for name, data in levels.items() if isinstance(data, str)}
    for place, names in sorted(areas.items()):
        counts = collections.Counter(levels[name] for name in names if isinstance(levels[name], str))
        print(f"{place}: {len(names) - sum(counts.values())}/{len(names)} exploration scripts readable, "
              f"{counts['missing']} missing, {counts['invalid']} invalid")
        total, found, mismatch = collections.Counter(), collections.Counter(), set()
        for label, name, key, kind in markers[place]:
            total[label] += 1
            entities = levels[name]
            if isinstance(entities, dict):
                if entities.get(key) and kind in (None, entities[key]):
                    found[label] += 1
                else:
                    mismatch.add(name)
        for label in sorted(total):
            print(f"  {label}: {found[label]}/{total[label]} markers matched")
        if mismatch:
            print(f"  Missing or wrong marker types in: {', '.join(sorted(mismatch))}")
            incomplete.update(mismatch)
    return sorted(incomplete)


if __name__ == "__main__":
    report(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "runtime")
