"""The Shinkas that no level script has (server/shields.py). python -I tools/test_shinkas.py [TABLES]"""
import collections
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
from simfight import check, done, session
import combat
import shields

places = [dungeon for dungeon in combat.table("DungeonMonstersData") if shields.missing(dungeon)]
print(len(places), "places")
check("there are some", bool(places), True)
for dungeon in places:
    has, player = combat.table("DungeonMonstersData")[dungeon]["monsters"], session()
    player.dungeon = int(dungeon)
    wanted = {name: number for name, number in has.items() if shields.SHINKA.fullmatch(name)}
    elites = {name: number for name, number in has.items() if shields.ELITE.fullmatch(name)}
    come = [player.shields.comes(name) for name, number in elites.items() for _ in range(number)]
    got = collections.Counter(name for name in come if "_Shinka_" in name)
    races = {shields.ELITE.fullmatch(name)[1] for name in elites}
    print(dungeon, sum(got.values()), "of", sum(wanted.values()), "for", len(come), "elites")
    check(f"{dungeon}: never more than the table has", all(number <= wanted.get(name, 0) for name, number in got.items()), True)
    for race, (line, every) in shields.missing(dungeon).items():
        crowd = sum(number for name, number in elites.items() if shields.ELITE.fullmatch(name)[1] == race)
        mine = sum(number for name, number in got.items() if shields.SHINKA.fullmatch(name)[1] == race)
        check(f"{dungeon}: all of them, if there are enough elites", mine, min(len(line), crowd // every))
        check(f"{dungeon}: the marks of a fight know them", {*line} <= {*player.shields.kinds({f"Common_{race}_Any_Elite"})}, True)
        first = come.index(next(name for name in come if "_Shinka_" in name)) if mine else 1
        check(f"{dungeon}: the first enemy is not one", first > 0, True)
    for name in has:
        if not shields.ELITE.fullmatch(name):
            check(f"{dungeon}: {name} stays", player.shields.comes(name) == name, True)
    player.enemies.leave()
    check(f"{dungeon}: it starts again", sum(player.shields.elites.values()), 0)
for dungeon in "200201", "602402":  # their level scripts have some
    check(f"{dungeon} has its own", shields.missing(dungeon) == {}, True)
player = session()
check("no place, no Shinkas", player.shields.comes("Common_Vex_Goblin_SlapRifle_Elite") == "Common_Vex_Goblin_SlapRifle_Elite", True)
done()
