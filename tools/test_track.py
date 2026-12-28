"""The Servitor of the operation on the tracks (server/track.py): python -I tools/test_track.py [TABLES]
It needs runtime/levels, too."""
import collections
import os
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import missions  # noqa: E402
import track  # noqa: E402

DUNGEON = 210401
if not missions.script(DUNGEON):
    sys.exit("No level script Primary1_Prison_Track2 in runtime/levels: tools/gamedata.py makes it.")


def check(name, got, want):
    simfight.check(name, float(got), float(want))


def everybody(step):
    return [*step.get("enemies", ()), *(enemy for _, group, *_ in step.get("help", ()) for enemy in group)]


plan = missions.plan(DUNGEON)
fights = [step for step in plan if "fight" in step]
who = collections.Counter(enemy[0] for step in fights for enemy in everybody(step))
wrong = {kind: (who[kind], number) for kind, number in {**dict.fromkeys(who, 0), **missions.listed(DUNGEON)}.items() if who[kind] != number}
print("not as in the game's list:", wrong)
check("everybody of the game's list, but the Servitor that only plays a part", wrong == {track.BOSS: (3, 4)}, True)
places = [(kind, tuple(place)) for step in fights if step["enemies"][0][0] == track.BOSS for kind, place, *_ in everybody(step)]
check("nobody twice in one place in the fights with it", len(places), len(set(places)))
one, two, three = (step for step in fights if step["enemies"][0][0] == track.BOSS)
check("it is the first of each of its fights: only of the first are shares asked", sum(enemy[0] == track.BOSS for step in fights for enemy in everybody(step)), 3)
check("it begins with all its health", "starts" in one, False)
check("and flees", one["until"], two["starts"])
check("twice", two["until"], three["starts"])
check("but not a third time", "until" in three, False)
check("the last fight is with it", plan[-1] is three, True)
check("the first wave is there with it", len(three["enemies"]), 13)
check("three more come", [len(group) for _, group in three["help"]] == [8, 5, 3], True)
shares = [three["starts"], *(share for share, _ in three["help"])]
check("with less and less health", all(a > b for a, b in zip(shares, shares[1:])), True)
# the way: a platform carries him, and he reaches every step
ways = [step for step in plan if "go" in step]
rides = {track.name(missions.script(DUNGEON)[key]): how for key, how in missions.platforms(DUNGEON).items()}
stops = {spot for car in track.CARS for spot in rides[car][1]}
check("every way leads to a stop of his platform", all(any(track.math.dist(step["at"], spot) < 3 for spot in stops) for step in ways), True)
check("and he comes back there", all(step["back"][0] == step["at"] for step in ways[1:]), True)
check("no way leads far up", max(step["at"][1] for step in ways) < 20, True)
check("his platform goes on to the parts 3 and 4", rides[track.CARS[1]][1][-2:] == [track.THIRD, track.FOURTH], True)
theirs = {name: how for name, how in rides.items() if track.THEIRS.match(name)}
check("those of the enemies stand still", {how for how, _ in theirs.values()} == {missions.STAY}, True)
for part, start, end in (("2", plan.index(one) - 10, plan.index(one)), ("3", plan.index(one) + 2, plan.index(two))):
    ends = [spots[0] for name, (_, spots) in theirs.items() if name.startswith(f"移动平台{part}-")]
    groups = [enemy for step in plan[start:end] for enemy in step["enemies"]]
    away = [min(track.math.hypot(place[0] - x, place[2] - z) for x, _, z in ends) for _, place, *_ in groups]
    check(f"the enemies of part {part} are where their platforms end", len(groups) > 30 and max(away) < 13, True)
    car = ways[int(part)]["at"]
    check(f"he is near enough to shoot in part {part}", max(track.math.dist(car, enemy[1]) for enemy in groups) < 55, True)
# in a session: a great blow does not kill it before the third fight
session = simfight.session()
boss = b"boss000000000000"
session.fight, session.full[boss], session.monsters[boss] = [boss], 100.0, 100.0
acts = session.acts
session.enemies.find = lambda eid: eid
session.strikes.protect = lambda enemy, on: None
session.later = lambda *_: None
for step, left in ((one, 66), (two, 33), (three, 0)):
    acts.step, acts.wards, acts.cries = step, [], []
    check(f"a great blow leaves it {left}", acts.hurt(boss, 0.0), left)
simfight.done()
