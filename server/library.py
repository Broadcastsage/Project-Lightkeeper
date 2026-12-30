"""The mission in the side quest 20305 (dungeon 602202, level script `SQ-Oldcity-M1`; its name is "Wolf and the Old City"): back to the library of
the Old City, where the Fallen steal what is stored there.

Nobody has recorded it, and no guide describes it. The places, the things and Zev are those of the level script, and DungeonMonstersData says how
many of each enemy there are. The names in the script say who belongs to which place, though mostly not how many: that is shared out here so that
it comes to the numbers of the table. The order is inferred from the names, the folders and the map. The words of the objectives are ours, and
nobody speaks: no line is known (docs/missions.md)."""
import courses

MISSION = 602202
TITLE = "Wolf and the Old City"
INTERACT = 99  # InteractData: "Interact"
BOSS = "Quest_Fallen_Captain_Rifle_MiniBoss_Oldplace"
DREG, WRETCH, VANDAL, SNIPER, CAPTAIN, SERVITOR, SHANK, EXPLODER, SNIPES = ("Common_Fallen_" + kind for kind in (
    "Dreg_Pistol_Normal", "Wretch_Spear_Normal", "Vandal_Rifle_Normal", "Vandal_WireRifle_Elite", "Captain_Blade_Elite", "Servitor_Default_Elite",
    "Shank_Pistol_Normal", "Shank_Exploder_Normal", "Shank_Sniper_Normal"))
DOWNLOAD = 40  # seconds that the archives take; ours


def story():
    """For missions.plan."""
    c = courses.Script(MISSION, TITLE)
    if not c.things:
        return []

    def zev(name):
        return c.people("SQ-Oldcity-M1", name)
    door, upstairs, hall, cliff = "门前复活点", "大厅前复活点", "走廊复活点", "悬崖复活点"
    waves = [(1.0, [*c.group("下载刷怪左-狙击", *[SNIPES] * 2), *c.group("下载刷怪左-自爆", *[EXPLODER] * 3)]),
             (14.0, [*c.group("下载刷怪右-dreg1", *[DREG] * 2), *c.group("下载刷怪右-近战1", *[WRETCH] * 4)]),
             (27.0, c.group("下载刷怪右-队长", CAPTAIN))]
    return [
        c.way("Return to the library of the Old City.", "大门前雷达", since="初始复活点"),
        c.fight("Defeat the Fallen in the library.", "热身dreg1", "热身dreg2", "热身dreg3", "劫匪", ("热身二楼", *[VANDAL] * 3), back=c.back(door)),
        c.gather("Examine the bookshelf.", INTERACT, "初始环境扫描点", glows=True, people=zev("泽薇初始扫描"), back=c.back(upstairs)),
        c.fight("Clear the corridor.", "走廊翻书小怪", "走廊翻书小怪1", ("走廊遭遇战", *[WRETCH] * 4), back=c.back(upstairs), people=[]),
        c.fight("Defeat the data thief.", ("数据窃贼魔眼", SERVITOR), ("魔眼的小飞机", *[SHANK] * 8), back=c.back(hall)),
        c.gather("Examine the Fallen terminal.", INTERACT, "堕落者终端", glows=True, people=zev("泽薇图书馆"), back=c.back(hall)),
        c.capture("Stay there until the archives are downloaded.", "图书馆档案下载点", DOWNLOAD, waves=waves, people=[], back=c.back(hall)),
        # He falls back twice: the level script has three places for him, with others of his crew at each
        c.fight("Defeat the Captain.", ("焚书队长", BOSS), ("Boss阶段1-shank", *[SHANK] * 6), until=2 / 3, back=c.back(cliff)),
        c.fight("Defeat the Captain.", ("BossBubble1", BOSS), ("Boss阶段2-近战", *[WRETCH] * 3), ("Boss阶段2-暴徒", SNIPER),
                starts=2 / 3, until=1 / 3, back=c.back(cliff)),
        c.fight("Defeat the Captain.", ("BossBubble2", BOSS), ("Boss阶段3-近战1", *[WRETCH] * 3), ("Boss阶段3-魔眼", SERVITOR),
                starts=1 / 3, back=c.back("BossBubble1")),
        c.gather("Search the room behind the hall.", INTERACT, "背包", "电子备忘录", "手枪", glows=True, people=zev("泽薇背包"), back=c.back("BossBubble2"))]
