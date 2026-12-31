"""List solo starting points from this installation. Run python -I tools/activities.py [--all]."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
import gate
import duels
import fishing
import publicevents
import frontlines
import strikes
import nine
import hardprey

NAMES = {1: "Strikes", 2: "Order", 3: "Chaos", 4: "The Expanse", 5: "Operations", 6: "Raids",
         7: "Morgran's Prey", 8: "Strikes", 9: "Legacy", **dict.fromkeys(strikes.missions.ARENAS, "Arena practice"),
         17: "Campaign", 18: "Strike practice", 20: "Shifting Gates", 22: "Sparrow races",
         26: "Guild Campaign practice", 27: "Legendary Campaign", 29: "Side missions", 30: "Character missions", 32: "Guild Treasure", 34: "Hard activities", 35: "Hard activities",
         37: "Bulwark", 38: "Crota", 39: "Halloween towers", 40: "Snowball practice", 42: "Operation Cordon", 44: "Iron Games practice", 45: "Weekly Ordeal",
         46: "Operations", 47: "Iron qualifier practice", 48: "Iron final practice", 49: "Daily Ordeal", 50: "Rifts", 999: "Leviathan"}


def routes(session, all_modes=False):
    """Include solo playlists. Omit internal test maps and activities with their own entry points."""
    if strikes.missions.read(strikes.training.scripts()) and not strikes.rules(strikes.training.SPACE):
        yield strikes.training.SPACE, "Training Ground", "Weapon range"
    for number, (space, turn) in frontlines.openings():
        if not strikes.rules(number) or strikes.rules(number).get("gameplayType") == 36:
            route = "Blooming" if turn == frontlines.FESTIVAL else f"route {turn + 1}"
            yield number, "Front Lines", f"area {space}, {route}"
    for dungeon, script in strikes.missions.PRACTICE.items():
        if not strikes.rules(dungeon) and strikes.missions.practice(dungeon):
            yield dungeon, "Character practice", script
    for dungeon, row in sorted(strikes.bootcamp.lessons().items()):
        if not strikes.rules(dungeon):
            yield dungeon, "Character trial" if row.get("trial") else "Handbook lesson", row.get("roleID") or ""
    for key, row in sorted(gate.game_table("ActivityRuleData").items()):
        kind, number = row.get("gameplayType"), int(key)
        if kind in NAMES and (row.get("gamePlayList") or row.get("gamePlayListRotate")):
            choices = session.strikes.solo_choices(number)
            if choices:
                detail = f"today {choices[0]}" if row.get("gamePlayListRotate") else f"{len(choices)} courses"
                yield number, NAMES[kind] + " playlist", detail
            continue
        if number == duels.GAMEPLAY and kind == 28:
            people = duels.opponents()
            choices = [f"{number}/{key} (Lv {level})" for key, (_, level, _) in sorted(people.items(), key=lambda p: p[1][1])]
            if row.get("enableAI") and len(duels.starting()) == duels.cards.DECK:
                choices.insert(0, f"{number}/1 (AI)")
            if choices:
                yield number, "Shadowshaper Duels", " ".join(choices)
            continue
        if number == fishing.ACTIVITY and kind == 33:
            if ponds := fishing.landings():
                yield number, "Fishing", " ".join(f"{number}/{pond}" for pond in sorted(ponds))
            continue
        if kind == publicevents.TYPE:
            if event := publicevents.destination(number):
                yield number, "Public event", event["eventID"]
            continue
        if kind == strikes.cordon.TYPE:
            levels = strikes.cordon.stages(number)
            if levels and session.strikes.known(number):
                detail = " ".join(f"{number}/{level}" for level in levels)
                yield number, NAMES[kind], detail + (" or higher" if levels[-1] > strikes.cordon.STAGES else "")
            continue
        if number == 7000102 and kind == 20 and session.strikes.known(number):
            yield number, "Shifting Gates tutorial", "Campus to Ice Field"
            continue
        if kind == 22 and session.race.known(number):
            yield number, NAMES[kind], " ".join(f"{number}/{track}" for track in session.race.tracks(number))
            continue
        if kind in strikes.missions.EVENTS:
            for place in strikes.event_maps(number):
                start = place if kind in strikes.missions.STAGE_EVENTS else number
                if start == number or not strikes.rules(start):
                    yield start, NAMES[kind], str(place)
            continue
        if kind == nine.EXPANSE and key not in nine.expanse() and session.nine.known(number):
            yield number, NAMES[kind], "Earlier tower"
            continue
        featured = kind in (*strikes.missions.SOLO_ROUTES, *strikes.missions.KINDS, 39) or 3500201 <= number <= 3500204 or number in strikes.bulwark.PRACTICE
        if kind not in NAMES or not (all_modes or featured):
            continue
        if kind in strikes.missions.KINDS:
            if dungeon := strikes.solo_mission(number):
                yield number, NAMES[kind], str(dungeon)
        elif session.nine.known(number):
            yield number, NAMES[kind], ""
        elif session.strikes.known(number):
            dungeon = strikes.course(number)
            names = strikes.missions.names(dungeon)
            detail = names[0] if names else str(dungeon)
            if kind == 7 and hardprey.schedule(number):
                detail = f"{detail}   {number}/1 fixed challenge"
            yield number, strikes.bulwark.PRACTICE.get(number, NAMES[kind]), detail


if __name__ == "__main__":
    # Use the same throwaway session as the server tests, without touching the player's save.
    sys.path.append(str(Path(__file__).resolve().parent))
    all_modes = "--all" in sys.argv
    sys.argv = sys.argv[:1]
    import simfight
    rows = sorted(routes(simfight.session(), all_modes), key=lambda row: (row[1], row[0]))
    for number, name, place in rows:
        print(f"{number:9}   {name:22} {place}")
    print(f"\n{len(rows)} solo starting points with local data. Gameplay may still be incomplete.")
