"""What players of 0.1.0 have reported, in simulated fights: python -I tools/test_reports.py [TABLES]

Enemies of a mission that stand still, a goal that the player has walked past, hits that nobody shows, a Servitor that guards the others, the
first ability of Jaren, and what is changed in the client. Needs your own runtime/tables, see simfight.py."""
import marshal
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: dis.py here is not the one of Python
import simfight  # noqa: E402
from simfight import check, clock  # noqa: E402
import abilities  # noqa: E402
import artifacts  # noqa: E402
import bootcamp  # noqa: E402
import combat  # noqa: E402
import enemies  # noqa: E402
import exploration  # noqa: E402
import hotfix  # noqa: E402
import prologue  # noqa: E402
import towers  # noqa: E402
import unsheathed  # noqa: E402

STORY = [{"go": "", "at": (0, 0, 0)}, {"go": "", "at": (50, 0, 0)}, {"go": "", "at": (100, 0, 0), "picks": "x"}, {"go": "", "at": (150, 0, 0)}]
MISSION = 1


def session(role="h104"):
    """Somebody who plays, what the client was told [(method, arguments)] and what was set [(entity, path, value)]."""
    s, told, put = simfight.session(role), [], []
    s.entity_call = lambda method, *args, **more: told.append((method, args))
    s.set_attr = lambda eid, path, value: put.append((eid, path, value))
    s.create_in_space = lambda *args, **more: os.urandom(8).hex().encode()
    s.combat.props()
    s.arrived = True
    return s, told, put


# ---- a goal that he has walked past ----
prologue.MISSIONS[MISSION] = STORY
s, told, put = session()
s.mission, s.step = MISSION, 0
for x, want in ((0, True), (20, False), (50, True), (100, False), (150, False)):  # from 100 on something waits for him
    s.position = (float(x), 0.0, 0.0)
    check(f"at {x} m he has reached this goal or one after it", s.further(), want)
s.step, s.position = 3, (50.0, 0.0, 0.0)
check("a goal that is behind him does not count", s.further(), False)
del prologue.MISSIONS[MISSION]

# ---- the music ----
for mission, story in prologue.MISSIONS.items():
    check(f"{mission} has music", mission in prologue.MUSIC and any("music" in step for step in story), True)
check("each mission has its own", len({*prologue.MUSIC.values()}), len(prologue.MISSIONS))

# ---- the enemies of a fight ----
s, told, put = session()
s.position = (0.0, 0.0, 10.0)
near, other, far, alone = [s.enemies.add(prologue.WRETCH, list(at)) for at in ((0, 0, 0), (10, 0, 0), (0, 0, -60), (5, 0, 0))]
s.enemies.together([near, other, far])
s.enemies.find(near).sees, groups = enemies.IN_SIGHT, {group.members[0].eid: group for group in s.enemies.groups}
for _ in range(50):
    clock[0] += .1
    s.enemies.tick()
check("who sees him comes", groups[near].alert, True)
check("and calls the one beside him", groups[other].alert, True)
check("but nobody who is far away", groups[far].alert, False)
check("and nobody of another fight", groups[alone].alert, False)

# ---- a hit ----
s, told, put = session()
s.enemies.add(prologue.WRETCH, [3.0, 0.0, 4.0])
enemy = s.enemies.groups[0].members[0]
s.combat.feel(enemy, 12)
(method, (hit,)), = told
check("the client shows a hit", method == "Behavior.OnHitServer", True)
check("and where it comes from", hit[combat.KEY_START_POS] == [3.0, combat.CHEST, 4.0], True)
check("and how hard it was", hit["maxHitDamage"], 12)

# ---- those that a Servitor guards ----
eid = b"M" * 16
towers.put_on(s, eid, towers.BUFFS["protect"], 60.0)
check("one sees that they are guarded", len(put), 2)
towers.take_off(s, eid, towers.BUFFS["protect"])
check("and that they are not any more", [value for _, _, value in put[2:]] == [None, None], True)
check("the mission has such a fight", any("guard" in step for step in unsheathed.STORY), True)

# ---- Jaren: whom his abilities mark, and what they cost ----
s, told, put = session("h303")
me, made, hits = s.avatar_id.decode(), {}, []
s.create_in_space = lambda kind, props, *args, **more: made.setdefault(kind, props) and os.urandom(8).hex().encode()
s.yaw, s.position = 0.0, (0.0, 0.0, 0.0)
front, side, behind = [s.enemies.add(prologue.WRETCH, list(at)) for at in ((0, 0, 20), (3, 0, 20), (0, 0, -20))]
for group in s.enemies.groups:
    group.members[0].sees = enemies.IN_SIGHT
check("an enemy is not protected", made["Monster"]["protectedParts"] == {"all": 0}, True)
s.damage = lambda enemy, hit, amount, **more: hits.append((enemy, amount, more["how"]))


def does(*events):
    s.cs_SkillLite__HandleTotalSkillLiteEventFromRPC(s.avatar_id, [[me, *event] for event in events])


def later(seconds):
    for _ in range(int(seconds * 10)):
        clock[0] += .1
        s.abilities.tick(clock[0])


does((prologue.CMD_START, {10: abilities.VOWS, 1: 1}), (prologue.CMD_EFFECT, {1: 2, 3: 1, 11: 1474}))
later(3)
check("while he aims nobody is hurt, and neither is anybody without a target", len(hits), 0)
bullets = 1475, 1622, 1623, 1624, 1625, 1855
for i, bullet in enumerate(bullets):
    does((prologue.CMD_EFFECT, {1: 10 + i, 3: 1, 11: bullet}),
         (prologue.CMD_HIT, {1: 10 + i, 16: [{prologue.KEY_TARGET_ID: (front, side)[i % 2].decode(), prologue.KEY_HIT_POS: [0.0, 1.0, 20.0]}]}))
later(3)
check("each of his six bullets hurts once", [enemy for enemy, *_ in hits] == [front, side] * 3, True)
check("as an ability", {how for *_, how in hits} == {abilities.VOWS}, True)
check("what a bullet costs", {abilities.HURTS[bullet] for bullet in bullets} == {"@303_a1_05"}, True)
check("he has marked those before him", s.abilities.marked == [front, side], True)


def aims():
    return [args[0][0] for method, args in told if method.endswith("EventFromRPC")]


told.clear()
s.abilities.enter(abilities.form(385))
begun = aims()
check("his Super looks for a target", [(command, data[11]) for _, command, data in begun] == [(prologue.CMD_EFFECT, abilities.DUEL_AIM)], True)
s.abilities.leave()
s.abilities.leave()
check("and stops when it is over", [(command, data) for _, command, data in aims()[1:]] == [(abilities.CMD_END, {1: begun[0][2][1]})], True)
s.abilities.enter(abilities.form(385))
check("the next one has a number of its own", aims()[-1][2][1] != begun[0][2][1], True)
s.abilities.leave()

# ---- what an ability pulls in ----
s, told, put = session("h205")
ring = [s.enemies.add(prologue.WRETCH, list(at)) for at in ((0, 0, 8), (0, 6, 5), (0, 0, 1))]
s.enemies.put = lambda enemy, pos: setattr(enemy, "pos", list(pos))
s.position, kit = (0.0, 0.0, 0.0), s.traits.kit
kit.draw(s.position, only=ring, gap=3.0)
for _ in range(8):
    clock[0] += .1
    kit.tick(clock[0])
check("he comes to 3 m", round(s.enemies.find(ring[0]).pos[2], 1), 3.0)
check("nobody comes down from a roof", s.enemies.find(ring[1]).pos[1], 6)
check("who is nearer stays", s.enemies.find(ring[2]).pos[2], 1)

# ---- the lessons of the Handbook ----
check("who a wave is", bootcamp.crew("W1A手枪4N暴徒1E") == ["Common_Fallen_Dreg_Pistol_Normal"] * 4 + ["Common_Fallen_Vandal_Rifle_Elite"], True)
check("a name that does not say it", bootcamp.crew("W2A1") is None, True)
check("the waves are in order", sorted(["W3a手枪4N", "W2B暴徒2N", "W3B队长1E", "W1A手枪3N"], key=bootcamp.numbers)[-2:] == ["W3B队长1E", "W3a手枪4N"], True)
lesson = next((dungeon for dungeon in sorted(bootcamp.dungeons()) if any("take" in step for step in bootcamp.story(dungeon))), None)
if lesson:
    s, told, put = session()
    s.avatar.pop("lessons", None)
    bootcamp.finished(s, lesson)
    bootcamp.finished(s, lesson)
    check("a lesson is finished once", told == [("HandBook.BitsetAutoSyncFunc", ("finishedTrainDungeons", lesson, True))], True)
else:
    print("no level scripts of the lessons in runtime/levels: they were not checked")

# ---- New Region Unlocked ----
s, told, put = session()
s.list_append = lambda eid, name, value: put.append((name, value))
for _ in range(2):
    exploration.lift_fog(s, 1003)
check("a region is unlocked once", put == [("Destination_destFogFlag", 1003)], True)

# ---- artifacts that he has wished for ----
s, told, put = session()
launched = combat.table("ArtifactModuleLaunchData")
found = next(iter(launched.values()))
other = next(one for one in launched.values() if one["slotID"] == found["slotID"] and one["quality"] == found["quality"] and one["templateID"] != found["templateID"])
s.strikes.gameplay, artifacts.WISHED = 1300202, 1.0
check("no wish, no change", s.artifacts.granted(found["itemID"]), found["itemID"])
s.artifacts.wish(1300202, {1: other["templateID"]})
check("he gets the one that he has wished for", s.artifacts.granted(found["itemID"]), other["itemID"])
artifacts.WISHED = 0.0
check("but not always", s.artifacts.granted(found["itemID"]), found["itemID"])

# ---- the Red Sea ----
if os.path.exists(os.path.join(enemies.LEVELS, "RedSea_Cabal_Battle.json")):
    places = [group.points[0] for group in enemies.level_groups(100302)]
    check("its fights stand at all of their places", len(places) > 25, True)

# ---- what is changed in the client ----
if hotfix.opnames():
    for made in (hotfix.fishing_last(), hotfix.mouse_in_films(), hotfix.peaceful_places(), hotfix.no_aim_in_supers(),
                 hotfix.lumia({"Strike_Normal": 60})):
        check("one function is replaced", len(made), 1)
        check("and it is code", made[0][:1] == marshal.dumps(compile("0", "", "eval"))[:1].replace(b"\xe3", b"c"), True)
else:
    print("no runtime/opmap.json: the changes for the client were not made")
simfight.done()
