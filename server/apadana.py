"""The bosses of the strike "Apadana" (dungeon 300701, level script `RSS6`). Nobody has recorded them. From the client are:
- Who is there (DungeonMonstersData): twelve Psions that the level script calls "keepers of the dream" and "mechanism", six around the captain
  of the guard and six on the way to the last boss, and six tentacles. The Arc and the Solar form of the boss are not in that list, so they are
  not here either, although the client has prefabs of them.
- The parts of the last fight (names in the level script): in part 1 the shadow of the boss, with "trash", war beasts and snipers; in part 2,
  another place, the keepers, three tentacles and two groups with shotguns, and an effect that locks the boss; in part 3 the boss himself.
Ours: that the keepers protect the captain two at a time, when the helpers of the shadow come, and who is in the groups without a list of their
own: they get those that the strike's list has left."""
import collections
import math
import re

import missions

CAPTAIN, SHADOW, BOSS = "萨'莫尔，“禁军”队长", "boss1", "boss2"
KEEPER, TENTACLE = "Strike6_Cabal_Psion_SniperRifle_Normal", "Strike6_Cabal_Ahamkara_Tentacle"
STAGE, CAPTAINS, SECOND, THIRD = "复活点05_仪式台", "复活点06_仪式台_c", "复活点14_boss二阶段", "复活点15_boss三阶段"  # return points
PAIRS = (3, 4), (2, 5), (1, 6)  # the keepers around the captain, from the nearest to the farthest
RIFLE = "Common_Cabal_Legionary_SlugRifle_Normal"
SHIELD, SHIELDS = "Common_Cabal_Phalanx_SlugRifle_Elite", "Common_Cabal_Phalanx_SlugRifle_Normal"
BEASTS, SNIPER = "Common_Cabal_WarBeast_Default_Normal", "Common_Cabal_Psion_SniperRifle_Normal"
CROWDS = {"草怪1": [RIFLE] * 5, "草怪2": [RIFLE] * 5, "战兽1": [BEASTS] * 3, "战兽2": [BEASTS] * 3, "狙击1": [SNIPER], "狙击2": [SNIPER],
          "狙击3": [SNIPER], "狙击4": [SNIPER], "霰弹1": [SHIELD, SHIELDS, SHIELD], "霰弹2": [SHIELD, SHIELDS, SHIELDS]}
DUNGEON = 300701
HELP = (0.8, ("草怪1", "草怪2")), (0.55, ("狙击1", "狙击2", "狙击3", "狙击4")), (0.3, ("战兽1", "战兽2"))  # of the shadow
NEAR = 26.0  # metres, as in missions.plan


def thinned(steps, later):
    """The steps without those whom the general plan has put here, too, although they belong to the last fights (later). Who stands where one of
    them will stand goes first, then they leave the largest groups."""
    room = collections.Counter(missions.listed(DUNGEON)) - collections.Counter(enemy[0] for enemy in later)
    taken = {(kind, spot) for kind, spot, *_ in later}
    steps = [{**step, "enemies": list(step["enemies"])} if "enemies" in step else step for step in steps]
    fights = [step["enemies"] for step in steps if "enemies" in step]
    for kind, number in collections.Counter(enemy[0] for group in fights for enemy in group).items():
        for _ in range(number - room[kind]):
            group, at = max(((group, at) for group in fights for at, enemy in enumerate(group) if enemy[0] == kind),
                            key=lambda one: ((kind, one[0][one[1]][1]) in taken, len(one[0]), one[1]))
            group.pop(at)
    return steps


def story(plan, things):
    """The course of the strike (missions.plan) with these fights."""
    parents = {key: (thing.get("Edit") or {}).get("parent") for key, thing in things.items()}
    names = {key: (thing.get("Edit") or {}).get("editName") or key for key, thing in things.items()}
    keys = {name: key for key, name in names.items() if missions.place(things[key])}
    last = {names[key]: key for key in things if re.fullmatch("[12]阶段", names.get(parents[key]) or "")}  # those of the last fights

    def spot(key):
        return tuple(missions.place(things[key]))

    def one(name):
        key = last.get(name) or keys[name]
        return things[key]["PrefabID"], spot(key), missions.turn(things, things[key])

    def crowd(name):
        return missions.stand(CROWDS[name], spot(last[name]), missions.turn(things, things[last[name]]))

    def back(name):
        return spot(keys[name]), math.radians(missions.turn(things, things[keys[name]]))

    def go(name, **more):
        """To a return point, from where he comes back from now on."""
        return {"go": missions.GO, "at": back(name)[0], "range": 9, "back": back(name), "floor": back(name)[0][1] - missions.FALL, **more}

    def fight(enemies, **more):
        return {"fight": missions.FIGHT, "enemies": enemies, **more}

    def index(name):
        """Where the plan comes to a return point."""
        return next(number for number, step in enumerate(plan) if "back" in step and step["back"][0] == back(name)[0])

    def first(name):
        return next(number for number, step in enumerate(plan) if "fight" in step and any(enemy[0] == one(name)[0] for enemy in step["enemies"]))

    captain = [{"go": missions.GO, "at": one(CAPTAIN)[1], "range": NEAR, "land": (back(STAGE)[0], back(STAGE)[1])},
               fight([one(CAPTAIN), one("触手左"), one("触手右")],
                     wards=[(share, [one(f"B1梦境维系者{number}") for number in pair], None) for share, pair in zip((1.0, 0.66, 0.33), PAIRS)])]
    shadow = [fight([one(SHADOW)], help=[(share, [enemy for name in group for enemy in crowd(name)]) for share, group in HELP])]
    way = [go(SECOND, take=back(SECOND))]
    for pair in ((4, 1), (5, 2), (6, 3)):  # as he meets them
        keepers = [one(f"B4梦境维系者{number}") for number in pair]
        way += [{"go": missions.GO, "at": keepers[0][1], "range": NEAR, "land": (keepers[0][1], 0.0)}, fight(keepers)]
    end = [go(THIRD), fight([one(f"触手{number}") for number in (1, 2, 3)], help=[(0.7, crowd("霰弹1")), (0.3, crowd("霰弹2"))],
                            stands=[one(BOSS)]), fight([one(BOSS)])]
    before, between = plan[:index(STAGE) + 1], plan[index(CAPTAINS):first(SHADOW)]
    later = [enemy for step in (*captain, *shadow, *way, *end) for enemy in (*step.get("enemies", ()), *(
        enemy for _, group, *_ in (*step.get("help", ()), *step.get("wards", ())) for enemy in group))]
    kept = thinned(before + between, later)
    course = kept[:len(before)] + captain + kept[len(before):] + shadow + way + end
    return [step for step in course if step.get("enemies", True)]
