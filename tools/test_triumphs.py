"""The Triumphs (server/triumphs.py) without the game: python -I tools/test_triumphs.py [folder with the tables]"""
import collections
import json
import os
import sys
import types

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
from simfight import check, done, gate, session

import archive
import combat
import triumphs
import weaponry

if not triumphs.table():
    sys.exit("AchievementData is missing: run tools/gamedata.py again.")
ROW, WANT = triumphs.triumphs(), triumphs.handbook.wanted
PLAIN = next(n for n, row in ROW.items() if WANT(n).get("listenEvent") == "DeleteItem" and row.get("careerID"))
SEAL = next(s for s, row in triumphs.seals().items() if row.get("gildedBadge") in triumphs.seals() and "seasonID" not in row and "expired" not in row)
GILD = triumphs.seals()[SEAL]["gildedBadge"]


def player(**avatar):
    """Somebody whose client writes down what it is told (sent), and how its lists and maps look afterwards (seen)."""
    who = session()
    who.avatar.update(teamLevel=1, **avatar)
    who.sent, who.given = [], []
    who.entity_call = lambda name, *args, **kw: who.sent.append((name, *args))
    who.set_props = lambda eid, props: who.seen.update(props)

    def set_attr(eid, path, value, oper=None):
        if path[0].startswith("Achievement_"):
            who.seen[path[0]].pop(path[1], None)
            if value is not None:
                who.seen[path[0]][path[1]] = value
    who.set_attr = set_attr
    who.list_append = lambda eid, name, value: who.seen.setdefault(name, []).append(value)
    who.list_pop = lambda eid, name, index: who.seen[name].pop(index)
    who.rewards.give = lambda *rewards, **more: who.given.append((rewards, more))
    who.seen = who.triumphs.props()
    return who


def same(name, got, want):
    if got != want:
        print(f"  {name}: {got!r}, not {want!r}")
    check(name, got == want, True)


def written(who, act):
    """Everything that is written to the file during act(): what a server that stops then would find."""
    found, patched = [], gate.DB.save
    del gate.DB.save  # the real one (simfight has put it away)
    gate.DB.write = lambda: found.append(json.loads(json.dumps(who.avatar)))
    try:
        act()
    finally:
        gate.DB.save = patched
        del gate.DB.write
    return found


def paying(who):
    """A reward that saves in the middle, as team XP and others do."""
    def give(*rewards, **more):
        who.avatar["bag"] = who.avatar.get("bag", 0) + 1
        gate.DB.save()
    return give


def alike(who):
    """What the client has is what a new login would say."""
    before = {name: value for name, value in who.seen.items() if name.startswith("Achievement_")}
    same("client and server agree", before, who.triumphs.props())


# ---- the tables ----
same("every Triumph says what it waits for", [n for n in ROW if not WANT(n)], [])
same("every Triumph has a reward", [n for n, row in ROW.items() if not triumphs.rewards.entry("RewardDetail", row["finishReward"])], [])
same("so have the points", [p for p, reward in triumphs.steps().items() if not triumphs.rewards.entry("RewardDetail", reward)], [])

# ---- counting ----
me = player()
want = WANT(PLAIN)
item, goal = want["condition"]["itemID"], want["targetValue"]
same("nothing yet", me.seen["Achievement_listenAchiData"][PLAIN], 0)
me.season.happened("DeleteItem", goal - 1, itemID=item)
same("counted by the number", me.seen["Achievement_listenAchiData"][PLAIN], goal - 1)
me.season.happened("DeleteItem", 5, itemID=item + 1)
same("another item does not count", me.seen["Achievement_listenAchiData"][PLAIN], goal - 1)
me.triumphs.claim(PLAIN)
same("no reward yet", me.given, [])
me.season.happened("DeleteItem", 5, itemID=item)
same("finished", (PLAIN in me.seen["Achievement_finishAchiData"], PLAIN in me.seen["Achievement_listenAchiData"]), (True, False))
same("its reward waits", me.seen["Achievement_needReceiveRewardAchi"], [PLAIN])
same("its points", me.seen["Achievement_careerAchiNum"], ROW[PLAIN]["achiNum"])
alike(me)
me.cs_Achievement__ReceiveAchievementReward(b"", [PLAIN, PLAIN, 1])
me.cs_Achievement__ReceiveAchievementReward(b"", [PLAIN])
same("claimed once", me.given, [((ROW[PLAIN]["finishReward"],), {})])
same("nothing waits", me.seen["Achievement_needReceiveRewardAchi"], [])
me.season.happened("DeleteItem", 5, itemID=item)
same("finished once", me.seen["Achievement_needReceiveRewardAchi"], [])
alike(me)

# ---- in a row, and parts that are worth more ----
streak, again = next((n, {worth: part for part, worth in triumphs.parts(n).items()}) for n in ROW
                     if triumphs.parts(n) and WANT(n)["targetValue"] == 7 and "pvpResult" in str([WANT(p) for p in triumphs.parts(n)]))
win, defeat = (WANT(again[worth])["condition"] for worth in (1, min(again)))
me = player()
for _ in range(6):
    me.triumphs.happened("GamePlaySucceed", **win)
same("six wins", me.triumphs.count(streak), 6)
me.triumphs.happened("GamePlaySucceed", **defeat)
same("a defeat", (me.triumphs.count(streak), me.seen["Achievement_listenAchiData"][streak]), (0, 0))
for _ in range(7):
    me.triumphs.happened("GamePlaySucceed", **win)
same("seven wins", str(streak) in me.triumphs.state()["done"], True)
heavy = next(n for n in ROW if max(triumphs.parts(n).values(), default=0) > 1)
part, worth = max(triumphs.parts(heavy).items(), key=lambda one: one[1])
me.triumphs.state()["counts"][str(part)] = 2
same("a part that is worth more", me.triumphs.count(heavy), 2 * worth)

# ---- an old save: finished with the login, without messages ----
level = max(WANT(n)["targetValue"] for n in ROW if WANT(n).get("listenEvent") == "TeamLevelChange")
old = session()
old.avatar["teamLevel"] = level
for name in ("entity_call", "set_props", "set_attr", "list_append", "list_pop"):
    setattr(old, name, lambda *args, **kw: check("no message before the login is over", 1, 0))
props = old.triumphs.props()
levels = [n for n in ROW if WANT(n).get("listenEvent") == "TeamLevelChange"]
same("the team levels", {*levels} <= {*props["Achievement_finishAchiData"]}, True)

# ---- Seals ----
me = player()
parts, gild = triumphs.parts_of(SEAL), triumphs.parts_of(GILD)
same("gilding comes later", {*gild} & {*me.seen["Achievement_listenAchiData"]}, set())
for number in parts:
    if "subTargets" in WANT(number):
        for part in WANT(number)["subTargets"]:
            me.triumphs.state()["counts"][str(part)] = 10 ** 9
    me.triumphs.state()["counts"][str(number)] = 10 ** 9
    me.triumphs.state()["seen"][str(number)] = [*range(100)]
me.triumphs.check()
same("all parts are finished", {*parts} <= {*me.seen["Achievement_finishAchiData"]}, True)
me.triumphs.claim(*parts[:-1])
same("no Seal yet", me.triumphs.state()["seals"], [])
me.triumphs.claim(parts[-1])
same("the Seal", [call for call in me.sent if call[0].startswith("Achievement")], [("Achievement.BitsetAutoSyncFunc", "finishBadgeData", SEAL, True)])
same("its title", me.given[-1][1], {"Achievement": {(triumphs.seals()[SEAL]["titleItem"], None): 1}})
same("now he can gild it", {*gild} <= {*me.seen["Achievement_listenAchiData"], *me.seen["Achievement_finishAchiData"]}, True)
alike(me)
me.sent.clear()
me.cs_Achievement__GetSeasonBadgeFinishNum(b"", SEAL)
same("how many have it", me.sent, [("Achievement.GetSeasonBadgeFinishNumCB", SEAL, 1, 1)])
me.triumphs.bits = False
me.sent.clear()
me.triumphs.arrive()
me.triumphs.arrive()
same("told again after a login, once", len(me.sent), 1)
same("on the name card", me.triumphs.points(), me.seen["Achievement_careerAchiNum"])
over = [n for n, row in ROW.items() if triumphs.seals().get(row.get("badgeID"), {}).get("seasonID", gate.SEASON) != gate.SEASON]
same("Seals of other seasons are closed", {*over} & {*me.triumphs.open()}, set())

# ---- points ----
me = player()
first = min(triumphs.steps())
with_points = [n for n, row in ROW.items() if row.get("achiNum")]
for number in with_points:
    if me.triumphs.points() < first:
        me.triumphs.state()["counts"][str(number)] = 10 ** 9
        me.triumphs.check()
same("the first reward for points waits", me.seen["Achievement_needReceiveRewardAchiNum"], [first])
alike(me)
me.given.clear()
me.cs_Achievement__ReceiveAchiNumReward(b"", first + 1)
me.cs_Achievement__ReceiveAchiNumReward(b"", first)
me.cs_Achievement__ReceiveAchiNumReward(b"", first)
same("paid once", me.given, [((triumphs.steps()[first],), {})])
alike(me)

# ---- following ----
me.cs_Achievement__TrackAchievement(b"", PLAIN, True)
me.cs_Achievement__TrackAchievement(b"", PLAIN, True)
same("followed", me.seen["Achievement_trackingAchis"], [PLAIN])
me.cs_Achievement__TrackAchievement(b"", PLAIN, False)
me.cs_Achievement__TrackAchievement(b"", PLAIN, False)
same("not any more", me.seen["Achievement_trackingAchis"], [])


# ---- what the rest of the server says ----
def moved(who, act):
    """The targets that something counts for."""
    before = dict(who.triumphs.state()["counts"])
    act()
    return {int(n) for n, count in who.triumphs.state()["counts"].items() if count != before.get(n)}


me = player()
box = next(n for n in ROW if (WANT(n).get("condition") or {}).get("source") == "Butterfly" and WANT(n)["condition"].get("spaceNo") == 100101)
butterfly = next(name for name, rows in combat.table("RewardDetail").items()
                 if any(isinstance(row, dict) and row.get("source") == "Butterfly" for row in rows.values()))
me.spaceno = 100101
same("a butterfly in Haven", box in moved(me, lambda: me.triumphs.rewarded(butterfly)), True)
me.spaceno = 100201
same("a butterfly elsewhere", box in moved(me, lambda: me.triumphs.rewarded(butterfly)), False)
# ---- when giving fails, nothing is ticked off ----
def fails(*rewards, **more):
    raise OSError


def tried(work):
    try:
        work()
    except OSError:
        return True


other = player()
other.triumphs.happened("DeleteItem", WANT(PLAIN)["targetValue"], itemID=WANT(PLAIN)["condition"]["itemID"])
other.triumphs.check()
other.rewards.give = fails
same("the reward fails", (tried(lambda: other.triumphs.claim(PLAIN)), other.triumphs.state()["ready"]), (True, [PLAIN]))
for number in ROW:
    other.triumphs.state()["done"].setdefault(str(number), 1)
point = other.triumphs.points_ready()[0]
same("that of the points", (tried(lambda: other.triumphs.claim_points(point)), other.triumphs.state()["paid"]), (True, []))
same("no target waits twice", [event for event, waiting in triumphs.listening().items() if len(waiting) != len({*waiting})], [])

del me.rewards.give
weapon = next(int(n) for n, row in combat.table("ItemData").items() if triumphs.rewards.items().get(int(n), [None])[0] == "weaponKinetic")
heard = []
me.triumphs.received = lambda *what: heard.append(what)
me.avatar["acquired"] = [weapon]
me.rewards.archived.clear()
me.rewards.arrive()
same("an old weapon is not received again at the login", heard, [])
del me.triumphs.received
kept = triumphs.rewards
me.rewards.bags = {name: {} for name in (*kept.BAGS.values(), *(bag for _, _, bag, _ in kept.RECORDS.values()), "bagCrystal")}  # as from the login on
for _ in range(50):  # what is in it is drawn: now and then something for another bag
    me.rewards.give(butterfly)
same("give tells", bool(moved(me, lambda: me.rewards.give(butterfly))), True)

prefabs = combat.table("BasePrefab/MonsterPrefab")
fallen = next(name for name, row in prefabs.items() if row.get("Property", {}).get("race") == "Fallen")
hunt = {n for n in ROW if WANT(n).get("condition") == {"destID": 1002, "monsterType": "Fallen"}}
same("a Fallen in Jiangshi", hunt and hunt <= moved(me, lambda: me.triumphs.killed(types.SimpleNamespace(prefab_id=fallen), False)), True)
me.spaceno = 100301
same("a Fallen in the Red Sea Rift", hunt & moved(me, lambda: me.triumphs.killed(types.SimpleNamespace(prefab_id=fallen), False)), set())
same("ranks have the names of the table", {"Shinka"} <= {row.get("Property", {}).get("rank") for row in prefabs.values()}, True)

quick = next(n for n in ROW if {*(WANT(n).get("condition") or {})} == {"gamePlayType", "gamePlayDifficulty", "totalTime"})
c = WANT(quick)["condition"]
play = next(int(n) for n, row in combat.table("ActivityRuleData").items()
            if (row.get("gameplayType"), row.get("difficulty")) == (c["gamePlayType"], c["gamePlayDifficulty"]))
same("too slow", quick in moved(me, lambda: me.season.won(play, c["totalTime"] + 1)), False)
same("fast enough", quick in moved(me, lambda: me.season.won(play, c["totalTime"])), True)
calm = {n for n in ROW if "selfDeadNum" in (WANT(n).get("condition") or {}) or "allDeadNum" in (WANT(n).get("condition") or {})}
same("nobody said whether he died", calm & moved(me, lambda: me.season.won(play, 1.0)), set())

# ---- the fireteam at victory ----
def win(leader, play, deaths=0):
    leader.season.won(play, 30, allDeadNum=deaths)


strike = next(int(n) for n, row in combat.table("ActivityRuleData").items() if row.get("gameplayType") == 1)
operation = next(int(n) for n, row in combat.table("ActivityRuleData").items()
                 if row.get("gameplayType") == 5 and row.get("difficulty") == 3)
host, guest, third = player(), player(), player()
host.crew.guests = [guest, third]
guest.crew.host = third.crew.host = host
guest.characters.role, third.characters.role = "h108", "h105"
win(host, strike)
same("three players without deaths", host.triumphs.so_far(11704), 1)
same("only one teammate with the same element", host.triumphs.so_far(160226), 0)
third.characters.role = "h104"
win(guest, strike, deaths=1)
same("a guest counts the other two", guest.triumphs.so_far(160226), 1)
same("one death in the group", guest.triumphs.so_far(11704), 0)
win(host, operation)
same("three is too few", host.triumphs.so_far(10706), 0)
host.crew.guests.extend(session() for _ in range(3))
win(host, operation)
same("six players without deaths", host.triumphs.so_far(10706), 1)
host.crew.guests.clear()
win(host, strike)
same("solo again", host.triumphs.so_far(11704), 1)

# ---- ways to die ----
def dies(act, **more):
    """The Triumphs that wait for a death and hear of this one."""
    who = player()
    who.arrived, who.spaceno, who.dungeon = True, more.pop("spaceno", 100101), None
    for name, value in more.items():
        setattr(who.sparrow, name, value)
    who.sparrow.get_off = who.remove_entity = lambda *args: None
    return {n for n in moved(who, lambda: act(who)) if WANT(n)["listenEvent"] == "DieEvent"}


def by(**want):
    return {n for n in ROW if WANT(n).get("listenEvent") == "DieEvent" and WANT(n)["condition"] == want}


def drowns(who):
    who.combat.fall((0.0, 0.0, 0.0), 0.0)
    who.combat.fall((0.0, 0.0, 0.0), 0.0)  # he is dead already


back = (0.0, 0.0, 0.0), 0.0
foe = types.SimpleNamespace(eid=b"E" * 16, prefab_id=fallen)
same("a fall in Haven", dies(drowns), by(spaceId=100101, deadLandmine=1))
same("a fall somewhere else", dies(drowns, spaceno=100201), set())
same("on a Sparrow", dies(drowns, spaceno=100201, eid=b"V" * 16, ridden=b"V" * 16), by(isRidingVehicle=1, deadLandmine=1))
same("time is up in a tower: no fall", dies(lambda who: who.combat.die(None, back)), set())
skills = {combat.element(name[:-5]): name[:-5] for name in os.listdir(os.path.join(gate.TABLES, "SunshineData", "MonsterSkillData"))}
for number in 1, 2, 3:
    same(f"element {number}", dies(lambda who: who.combat.die((foe, skills[number]), back)), by(elementType=number))
same("a blast without a name", dies(lambda who: who.combat.die((foe, None), back)), set())

# ---- The Expanse ----
row = next(iter(combat.table("DCRoleTowerData").values()))["gameplayList"]
same("levels", [triumphs.nine.height(row[0], 1), triumphs.nine.height(row[7], 10), triumphs.nine.height(1503101, 3)], [1, 80, 0])
levels = lambda **more: {n for n in ROW if (WANT(n).get("condition") or {}) == more}
me = player()
same("level 40 without a death", levels(abyssLevel=40) | levels(abyssLevel=40, selfDeadNum=0) <= moved(me, lambda: me.triumphs.climbed(40, 0, 900.0)), True)
me = player()
same("level 40 with one", levels(abyssLevel=40, selfDeadNum=0) & moved(me, lambda: me.triumphs.climbed(40, 1, 900.0)), set())
old = player(nine={"expanse": {str(row[4]): [3, 200.0]}})  # level 43, from before there were Triumphs for it
same("from an old save", [old.triumphs.count(n) for want in (40, 50) for n in sorted(levels(abyssLevel=want))[:1]], [1, 0])
same("but not that he did not die", {old.triumphs.count(n) for n in levels(abyssLevel=40, selfDeadNum=0)}, {0})

# ---- the Legendary Campaign, football, a Sparrow, weapons ----
event = lambda name, **more: {n for n in ROW if WANT(n).get("listenEvent") == name and all(
    (WANT(n).get("condition") or {}).get(key) == value for key, value in more.items())}
for seconds, reached in (400, True), (500, True), (700, False):
    me = player()
    me.strikes.gameplay, me.strikes.data, me.strikes.found = 1503101, b"D" * 16, "none"
    hit = moved(me, lambda: me.strikes.legend_won(seconds)) & event("LMTargetAchived")
    same(f"a mission in {seconds} s", bool(hit), reached)

me = player()
same("run over", event("KillMonster", vehicleHit=1) & moved(me, lambda: me.triumphs.killed(foe, False)), set())
me.sparrow.runs = True
same("run over by him", 18504 in moved(me, lambda: me.triumphs.killed(foe, False)), True)

GUNS = combat.table("WeaponData")
series = WANT(16032)["condition"]["gunSery"]
one, two = [name for name, gun in GUNS.items() if gun.get("gunFactorySery") == series][:2]
me = player()
for _ in range(triumphs.MANY - 1):
    me.triumphs.killed(foe, False, one)
same("999 kills with a weapon", me.triumphs.count(16032), 0)
me.triumphs.killed(foe, False, two)
me.triumphs.killed(foe, False, 12)  # an ability
same("not with this one", me.triumphs.count(16032), 0)
me.triumphs.killed(foe, False, one)
me.triumphs.killed(foe, False, one)
same("1,000: one weapon, and only once", me.triumphs.count(16032), 1)

for exotic in True, False:
    gun = next(name for name in GUNS if triumphs.rewards.item_of("weapons", {"weaponID": name}) and weaponry.quality({"weaponID": name}) == "65"[not exotic])
    mods = [next(int(n) for n, row in combat.table("WeaponModuleData").items() if (row.get("quality"), row.get("slot")) == (6, slot)) for slot in (1, 2, 3)]
    me = player(mods={str(n): {"id": n, "refining": 10, "usingWeapon": []} for n in mods},
                catalysts={gun: {number: len(nodes) for number, nodes in combat.table("WeaponCatalystNodeData").items()}} if exotic else {})
    weapon = {"weaponID": gun, "enhanceLevel": 5, "level": combat.table("SeasonData")[str(gate.SEASON)]["equipLevelMax"],
              "moduleDict": {} if exotic else {slot: str(n) for slot, n in zip((1, 2, 3), mods)}}
    same(f"finished, exotic {exotic}", me.weaponry.finished(weapon), True)
    same("not all stars", me.weaponry.finished({**weapon, "enhanceLevel": 4}), False)
    same("a lower level", me.weaponry.finished({**weapon, "level": weapon["level"] - 1}), False)
    me.weaponry.look(weapon)
    me.weaponry.look(weapon)
    same("a Triumph waits for it, once for each weapon", me.triumphs.count(16030), int(not exotic))
    if exotic:
        me.avatar["catalysts"][gun]["4"] -= 1
    else:
        me.avatar["mods"][str(mods[0])]["refining"] = 9
    same("something is missing", me.weaponry.finished(weapon), False)

# ---- football ----
import football  # noqa: E402

GOALS = {b"R": {"teamId": football.RED}, b"B": {"teamId": football.BLUE}}


def match(who, side, conceded):
    """A match: he joins at this goal, or does not, and the last ball goes into that one."""
    game = object.__new__(football.Match)
    game.football, game.session, game.manager, game.goals, game.side = who.football, who, b"M", GOALS, None
    game.score, game.rules = {}, {"winScore": 1, "sucBuffID": 0}
    game.later = game.say = game.status = game.football.cheer = lambda *args, **more: None
    if side:
        game.join(side)
    game.scored(conceded)


me = player()
for side, conceded, wins in (b"R", b"B", 1), (b"R", b"R", 1), (None, b"B", 1), (b"B", b"R", 2):
    match(me, side, conceded)
    same(f"at the goal {side}, the ball is in {conceded}", me.triumphs.count(18516), wins)
same("a match is no tour", me.triumphs.count(18514), 0)

# ---- six different fishing rods, including those from earlier saves ----
angler = player(fishing={"rods": {"1": {"id": 2800002, "durability": 1, "uid": 1}}, "rod": 1, "last": 1})
same("saved rod", angler.triumphs.count(11306), 1)
angler.fishing.wear()
angler.fishing.add_rod(2800105)
same("worn rod counts, starter does not", angler.triumphs.count(11306), 1)
for item in range(2800003, 2800008):
    angler.fishing.add_rod(item)
    angler.fishing.add_rod(item)
    same("one mark per kind", angler.triumphs.count(11306), item - 2800001)
angler = player(fishing=json.loads(json.dumps(angler.fishing.saved)))
same("the old rod survives reload", angler.triumphs.count(11306), 6)
angler.rewards.spend = lambda cost: True
angler.fishing.learn_ability(8)
same("the previous skill is needed", angler.triumphs.count(11307), 0)
angler.fishing.saved["abilities"].append(7)
angler.rewards.spend = lambda cost: False
angler.fishing.learn_ability(8)
same("the skill needs points", angler.triumphs.count(11307), 0)
angler.rewards.spend = lambda cost: True
angler.fishing.learn_ability(8)
angler.empty_map = lambda *args: None
angler.fishing.forget_abilities()
same("reset keeps skill credit", angler.triumphs.count(11307), 1)

# ---- Bulwark Ops: progress survives even when the associated Seal is closed ----
me = player()
me.archive.tell = lambda *args: None
tower = types.SimpleNamespace(eid=b"tower", level=3, data={"uplevelCnt": {"4": 20}})
me.bulwark.on = lambda creator: tower
me.bulwark.gameplay = 3500114
me.bulwark.gold = 20
me.bulwark.upgrade(None)
same("practice does not count", me.triumphs.count(12905), 0)
tower.level = 3
me.bulwark.gameplay = 3500110
me.bulwark.upgrade(None)
same("an unaffordable upgrade gives nothing", me.triumphs.count(12905), 0)
me.bulwark.gold = 20
me.bulwark.upgrade(None)
same("level four", me.triumphs.count(12905), 1)
me.archive.round(3500110, 14)
same("before wave fifteen", me.triumphs.count(13003), 0)
for place, marks in ((3500110, 1), (3500110, 1), (3500204, 2)):
    me.archive.round(place, 15)
    same("the two different wave targets", me.triumphs.count(13003), marks)
me.archive.learn(archive.EACH * 3)
same("levels alone cannot replace the collection", me.triumphs.count(13004), 1)
for group in archive.published():
    me.archive.add(group, 1)
same("level and all published towers", me.triumphs.count(13004), 2)

# ---- what the server can count today: written down in docs/triumphs.md ----
events = collections.Counter(WANT(n).get("listenEvent") for n in ROW)
print(len(ROW), "Triumphs,", len(triumphs.seals()), "Seals,", len(events), "events")

# ---- the server may stop at any moment ----
other.seen = other.triumphs.props()
for what, claim, had in ((PLAIN, other.triumphs.claim, lambda one: PLAIN not in one["ready"]),
                         (point, other.triumphs.claim_points, lambda one: point in one["paid"])):
    other.avatar["bag"], other.rewards.give = 0, paying(other)
    saves = written(other, lambda: claim(what))
    same("the reward and that he has had it", [(one["bag"], had(one["triumphs"])) for one in saves], [(1, True)])
done()
