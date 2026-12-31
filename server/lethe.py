"""The end of the mission M11 (dungeon 604601): Zauul and his great sword, and the rooms below the arena. From a recording of the live game
(30 December 2026, client 1.3.61482375, one player); docs/missions.md has its times.

The sword is not a boss of its own. Zauul wishes for it at half of his health, and again at 35 %: nothing hurts him until it is broken. When he is
dead the last film comes, and then the rooms. Its model has three combat states (MonsterCombatStateData, "other", "M11_machete"): "default", in
which it is invisible, "visible", with its pieces apart, and "mergeFinish", when it is one blade. It has no body to hit, only pieces
(MonsterWeakSpotData), and each of its forms has a group of them that opens.

The rooms are the folder "10_Final" of the level script. Their parts of the map are hidden until the server names them, the walls of the small room
as well. That room is an entity (M11MovingWall) which does nearly all of it: from its startTime on the walls come closer, a button appears for whoever
stands in front of the right one, and after three blows he is out. The client says how it went (MovingWallResult).
Ours: that the third time the room lets him out in any case, and that he goes on if the client says nothing."""
import math

import combat
import missions

ACTIVE, WON, LOST = 2, 3, 4  # Status_state of the small room (UConst.SceneEntityStatus)
BEGINS, AGAIN = 5.0, 2.0  # seconds until the walls move: the first time, and after he is back
DARK, CRACKS = 9.1, 12.1  # after that something looks at him, and he is told to break out
OUT, DIES = 1.5, 1.1  # seconds from what the client says to what follows
TRIES = 3  # ours: nobody gets stuck here
FREED = 12.0  # ours: let out like that, he sees how the walls break, and then the client says that he is out. That took it 8 seconds
SILENT = 30.0  # ours: the walls need 24 for all of it. If the client has said nothing by then, he goes on
DEEP, LONG = 25.0, 240.0
NOW, GONE = "now", -1  # courses.Acts.set puts the time there; it is not there any more
LINE = "camp_ch03_M11_"  # DialogData
FIGHTS, ROOMS = "TID_ETS_M11.09_Boss_NOD.{}.Data.nodeDesc", "TID_ETS_M11.10_Final_NOD.{}.Data.nodeDesc"
DEFEAT = FIGHTS.format("X9qoGckHnyLVKENkrDsSg6")
EXPLORE, AWAKE, BREAK, LEAVE = map(ROOMS.format, (
    "iEZjkAXb9HUrCkBLBMEEh6", "AekmRMGDdcKbveEykGYA9L", "M4yCB75j28nHv4xZb9avcc", "QKj73wy8bhUVvNvkD2HeMS"))

BOSS = "M11_Cabal_Centurion_BFG_Boss"
SWORD = "M11_Cabal_Gladiator_Cleaver_Boss_"  # and the letter of its form
GROUPS = {"A": "M11_Machete_S1", "B": "M11_Machete_S2", "C": "M11_Machete_S3"}
WISHES = (0.5, "A", "39"), (0.35, "B", "39_3")  # his share of health, what comes, what one hears
LOOKS = (0.3, "visible"),  # seconds after it has come
OPENS = 1.6
CREW = [f"军团士兵_{number}" for number in range(9, 15)]  # who stands around him
HELP = 0.26  # two more come

TOUCH = 210  # InteractData, as in the recording
SMALL = ["10_final_c_01_small02", *(f"10_final_c_01_small{letter}" for letter in "abcde")]  # the parts of the map with the walls
AROUND = [*(f"10_final_c_{side}" for side in ("front", "left", "right", "top", "dimian", "diaoxiang", "03_out")), "10_final_c", "10_final_b", "10_final"]


def pieces(prefab_id):
    """Those that can be hit in this form."""
    group = GROUPS.get(prefab_id[-1])
    return [name for name, spot in combat.weak_spots(prefab_id).items() if group in (None, spot.get("group"))]


class Room:
    """The small room with the walls, for a session's player. The step is over when he is out."""
    def __init__(self, session, key, eye):
        self.session, self.key, self.eye, self.runs, self.tries = session, key, eye, False, 0
        self.freed = False  # he is let out, and the client still shows it
        session.acts.set(key, None)
        session.later(BEGINS, session.step, self.start)

    def start(self):
        session = self.session
        if session.combat.dead or self.runs:  # he has died while he waited: revived() begins it
            return
        self.runs, self.tries = True, self.tries + 1
        session.acts.set(self.key, {"Status_state": ACTIVE, "startTime": NOW})
        for wait, what in (DARK, self.look), (CRACKS, lambda: session.say(LINE + "62")), (SILENT, self.silent):
            session.later(wait, session.step, lambda number=self.tries, what=what: self.runs and number == self.tries and what())

    def look(self):
        self.session.acts.set(self.eye, GONE)
        self.session.acts.set(self.eye, None)

    def silent(self):
        self.session.log("lethe: the client has not said how it went")
        self.runs = False
        self.session.held()

    def result(self, out):
        """The client says how it went. When the time is up it does so many times a second."""
        session = self.session
        if self.freed and out:
            self.freed = False
            session.later(OUT, session.step, session.held)
        if not self.runs:
            return
        self.runs, self.freed = False, not out and self.tries >= TRIES
        session.acts.set(self.key, {"Status_state": WON if out or self.freed else LOST})
        if out:
            session.later(OUT, session.step, session.held)
        elif self.freed:
            session.later(FREED, session.step, session.held)
        else:
            session.later(DIES, session.step, lambda: session.combat.die(None, session.back))

    def stop(self):
        """The step is over. The entity stays: it still shows how he gets out."""
        self.runs = False

    def dead(self):
        if self.runs:
            self.runs = False
            self.session.acts.set(self.key, {"Status_state": LOST})

    def revived(self):
        """The live server made a new room for the next time."""
        self.session.acts.set(self.eye, GONE)
        self.session.acts.set(self.key, GONE)
        self.session.acts.set(self.key, None)
        self.session.later(AGAIN, self.session.step, self.start)


def duel(plan, things):
    """The course with Zauul's fight as it was: his crew, and the sword at his wishes. In the level script its forms are enemies of their own, so
    missions.plan has them after him."""
    at = next((number for number, step in enumerate(plan) if step.get("enemies", [("",)])[0][0] == BOSS), None)
    swords = {step["enemies"][0][0][-1]: number for number, step in enumerate(plan) if step.get("enemies", [("",)])[0][0].startswith(SWORD)}
    if at is None or not {form for _, form, _ in WISHES} <= swords.keys():
        return plan
    crew = [enemy for thing in things.values() if (thing.get("Edit") or {}).get("editName") in CREW and thing["Type"] == "Monster"
            for enemy in missions.stand([thing["PrefabID"]], missions.place(thing), missions.turn(things, thing))]
    help_ = next((plan[number]["help"][0][1] for number in swords.values() if plan[number].get("help")), None)
    fight = {**plan[at], "fight": DEFEAT, "around": crew, "lines": [(0.5, LINE + "38")],
             "wards": [(share, plan[swords[form]]["enemies"][:1], LINE + line) for share, form, line in WISHES],
             "forms": {SWORD + form: (LOOKS, (OPENS, pieces(SWORD + form))) for _, form, _ in WISHES},
             **({"help": [(HELP, help_)]} if help_ else {})}
    return plan[:at] + [fight] + plan[max(swords.values()) + 1:]


def story(plan, things):
    """The course of the mission (missions.plan), with its end."""
    named = {}
    for key, thing in things.items():
        named.setdefault((thing.get("Edit") or {}).get("editName"), []).append(key)

    def at(name):
        """Two respawn points are called 13. The one that is meant is the lower one."""
        return min((tuple(missions.place(things[key])) for key in named[name]), key=lambda spot: spot[1])

    def back(number, towards):
        spot = at(f"阶段复活点_{number}")
        return spot, math.atan2(towards[0] - spot[0], towards[2] - spot[2])

    def sets(state, *names):
        return [(named[name][0], state) for name in names]

    def mover(name, control=None):
        """Something that acts.move can take somewhere. control: how the map calls the scenery that it moves. The level script does not say it."""
        way = things[named[name][0]]["MovingEnt"]
        far = math.dist(at(name), way["destPositions"][-1]["Property"]["pos"])
        return sets({"MovingEnt_speed": far / max(way["moveTotalTime"], 0.1), "MovingEnt_curRot": [0.0, 0.0, 0.0], "MovingEnt_needSyncRotate": 0,
                     **({"controlName": f"10_movinglevelcontroller_{control}"} if control else {})}, name)

    def says(*lines):
        return [(wait, LINE + line) for wait, line in lines]

    def way(to, near, since, **more):
        return {"go": EXPLORE, "at": to, "range": near, "back": since, "floor": min(to[1], since[0][1]) - DEEP, **more}

    def stay(seconds, since, **more):
        return {"hold": seconds, "text": EXPLORE, "at": room, "waves": [], "back": since, "floor": room[1] - DEEP, **more}

    needs = ["阶段复活点_13", "M11封闭小空间控制器_10", "M11大房间环境控制器", "触发器_10_f_离开传送球 ", "场景移动Entity_10_c_behind"]
    films = next((number for number in range(len(plan), 0, -1) if "movie" not in plan[number - 1]), 0)
    if any(name not in named for name in needs) or films == len(plan):  # another version of the game
        return duel(plan, things)
    statues = [f"M11动画雕像_10_a{number}" for number in (1, 2, 3)]
    sides = ["behind", "right", "top", "left", "front"]
    floors, scenery = [f"移动平台_10_c_phy_{side}" for side in sides if side != "top"], [f"场景移动Entity_10_c_{side}" for side in sides]
    door, room = at("模型门_10_a"), at("指引Entity")
    first, shaft = back(13, door), back(14, at("阶段复活点_17"))
    second, third = back(17, at("分段抛物线弹射板_10_b")), back(15, room)
    small, hall = back(19, room), back(21, at("触发器_10_结晶桥B"))
    giant, large, island = "移动平台_10_c_phy_diaoxiang", "场景移动Entity_10_large", "场景移动Entity_10_island"
    # The places are those where the recorded player was when the next thing happened
    end = [
        way(at("触发器_10_a_1"), 8, first, take=first, lines=says((0.2, "40"), (11.0, "42"), (19.2, "46")),
            sets=sets(256, *statues) + sets(16, "模型门_10_a") + sets(None, "场景特效_10_a_1")),
        way((1231.6, -259.0, 26.5), 8, first, sets=sets(512, *statues), lines=says((0.5, "50"))),
        way((1133.8, -246.9, 70.6), 9, back(16, at("阶段复活点_14")), levels=["10_final_b_ets"],
            sets=sets(192, "模型门_10_a") + mover("场景移动Entity_10_b", "b") + sets(1 << 44, "M11动画雕像_10_b") + sets(
                ACTIVE, "分段抛物线弹射板_10_b") + sets(16, "模型门_10_b") + sets(None, "场景特效_10_a_2")),
        way((1113.6, -246.6, 67.9), 9, shaft, sets=sets(2 << 44, "M11动画雕像_10_b")),
        way((1096.0, -247.4, 65.0), 9, shaft, sets=sets(3 << 44, "M11动画雕像_10_b"), lines=says((0.1, "54"))),
        way((1058.9, -246.1, 69.6), 9, shaft, sets=sets(4 << 44, "M11动画雕像_10_b"),
            soon=[(1.0, {"sets": sets(4 << 44 | 512, "M11动画雕像_10_b")})]),
        way((1013.6, -381.6, 71.1), 10, second, lines=says((4.5, "55"), (9.8, "58")),
            sets=[*sets(32, "模型门_10_b"), *(one for name in (*floors, giant) for one in mover(name)),
                  *(one for name, side in zip(scenery, sides) for one in mover(name, f"c_{side}")), *mover("场景移动Entity_10_c_diaoxiang", "c_diaoxiang"),
                  *sets(256, "M11动画雕像_10_c"), *sets(ACTIVE, "对象绑定管理器_10_c"), *sets(None, "场景特效_10_b")]),
        # the room closes around him
        stay(27.0, third, moves=sets(None, giant), lines=says((18.3, "58_1")), soon=[
            (2.0, {"moves": sets(None, *floors, *scenery)}), (10.0, {"sets": sets(512, "M11动画雕像_10_c")}),
            (22.1, {"sets": sets(None, "场景特效_10_e1", "场景特效_10_e面片")})]),
        stay(LONG, third, text=AWAKE, at=at("交互物_10_保持清醒"), gathers=(TOUCH, [named["交互物_10_保持清醒"][0]]), sets=sets(None, "M11大房间环境控制器")),
        stay(10.0, third, text=AWAKE, veils=["10_final_c_behind"], lines=says((2.2, "59")),
             sets=sets({"Status_state": ACTIVE, "startTime": NOW}, "M11大房间环境控制器") + sets(None, "场景特效_10_e2")),
        stay(LONG, small, text=BREAK, take=small, levels=SMALL, veils=AROUND, sets=sets(None, "指引Entity"),
             walls=(named["M11封闭小空间控制器_10"][0], named["场景特效_10_e黑眼"][0])),
        # and is a large one, whose walls sink
        stay(21.0, hall, text=LEAVE, levels=["10_final_c_02_large", "10_final_c_03_out"], veils=SMALL, lines=says((2.0, "62_1"), (20.1, "62_1_1")),
             sets=mover(island, "Island") + mover(large, "large") + sets(ACTIVE, "分段抛物线弹射板_10_f"), soon=[
                 (10.0, {"moves": sets(None, large), "sets": sets(None, "场景特效_10_f_水花")}),
                 (20.1, {"moves": sets(None, island), "levels": ["10_final_c_03_island"], "veils": ["10_final_c_02_large"],
                         "sets": sets(ACTIVE, "M11水晶桥_10_A") + sets(None, "场景特效_10_f_传送门")})]),
        way(at("触发器_10_结晶桥B"), 8, hall, go=LEAVE),
        way(at("触发器_10_结晶桥C"), 8, hall, go=LEAVE, sets=sets(ACTIVE, "M11水晶桥_10_B")),
        way(at("触发器_10_f_离开传送球 "), 8, hall, go=LEAVE, sets=sets(ACTIVE, "M11水晶桥_10_C"), lines=says((7.3, "62_2")))]
    films = [{**step, **({"levels": [f"10_final_{part}" for part in "abc"], "veils": ["10_final_c_03_out", *SMALL[:1], "10_final_c_02_large"]}
                         if not number else {})} for number, step in enumerate(plan[films:])]
    return duel(plan[:len(plan) - len(films)], things) + films + end
