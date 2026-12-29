"""The mission in Estela's quest "Final Choice" (20816, dungeon 603702, level script `Estela_Quest03_LOOP`): the skull of the Ahamkara Zelpachad
shows her the home that she had with Elathi, and she has to choose to leave it.

Nobody has recorded it, and no guide describes it. The places, the things and the lines are the client's; that they come in this order is
inferred from the names in the script, its folders (Heart, Dream, Wish) and what is said (docs/missions.md). The words of the objectives are ours:
the client's own are not in any table that we can read."""
import courses

MISSION = 603702
TITLE = "Final Choice"
TAKE, INTERACT = 41, 99  # InteractData: "Take", "Interact"
TARGET = "s4378"  # BaseModel: that of the targets which stand there at first (靶子)
WEAK = "Common_Fallen_Dreg_Pistol_Normal"  # a target has as much health as one of these. Ours
SKULL, SLOUGH, BREAK = "泽拉帕赫的头骨", "地下组件-蛇蜕交互", "地下组件-蛇蜕交互-破坏"
HOUSE, ELATHI, COOKING = "幻境雷达-判断是否进入屋子", "伊拉蒂", "伊拉蒂-做饭"
WOOD, PILE = [f"幻境交互物-木柴{n}" for n in range(1, 6)], "幻境交互物-木柴放置处"
BOW, YARD, INDOORS = "幻境交互物-拾取弓箭", [f"可破坏物-院中箭靶{n}" for n in (1, 2, 3)], "可破坏物-屋内箭靶4"
RUNE = "幻境交互物-阿罕卡拉符文"


def says(*lines):
    return [(wait, "side_char_Estela_quest03_" + name) for wait, name in lines]


def story():
    """For missions.plan. How near she has to come and how long the lines take is ours."""
    c = courses.Script(MISSION, TITLE)
    if not c.things:
        return []

    def people(*names):
        return c.people("Estela_Quest03_LOOP", *names)
    cave, home, yard = c.back("狼-对话"), c.back(HOUSE), c.back("幻境雷达-离开房子")
    here = c.sets(**{SKULL: None})
    stands = c.sets(靶子1=None, 靶子2=None, 靶子3=None, 桌上的书本=None)
    gone = c.sets(靶子1=courses.GONE, 靶子2=courses.GONE, 靶子3=courses.GONE)
    heart = [
        c.way("Follow the traces of Zelpachad.", SKULL, 7, lines=says((1.0, "01"), (6.0, "03")), sets=here),
        c.stay("Listen to your Relic.", SKULL, 26, *says((0.3, "04"), (6.5, "05"), (12.5, "06"), (18.5, "06_1")), back=cave),
        c.gather("Examine the slough.", INTERACT, SLOUGH, back=cave, lines=says((0.5, "07"), (6.0, "09"), (12.0, "10")))]
    dream = [
        c.stay("Look around.", HOUSE, 14, *says((1.0, "14"), (6.0, "15")), take=home, back=home, people=people(ELATHI), sets=stands),
        c.gather("Gather firewood.", TAKE, *WOOD, back=yard),
        c.way("Return to Elathi.", ELATHI, 5, lines=says((0.3, "16")), back=yard),
        c.gather("Put down the firewood.", INTERACT, PILE, back=home, lines=says((0.5, "17"))),
        c.gather("Take your bow.", TAKE, BOW, back=home, sets=c.sets(新放置的柴火堆=None)),
        c.smash("Shoot the targets in the yard.", WEAK, TARGET, *YARD, back=yard, lines=says((0.5, "18")), sets=gone),
        c.smash("Shoot the target indoors.", WEAK, TARGET, INDOORS, back=home, lines=says((0.5, "18_1")), people=people(COOKING))]
    doubts = [
        c.align("Glean revelations through observation.", 1, back=yard, lines=says((0.5, "11"))),
        c.align("Glean revelations through observation.", 2, back=home, lines=says((0.5, "20"))),
        c.align("Glean revelations through observation.", 3, back=home),
        c.align("Glean revelations through observation.", 4, back=home),
        c.gather("Examine the rune.", INTERACT, RUNE, back=home),
        *({"quest": TITLE, "chat": "side_char_Estela_quest03_" + name} for name in ("21", "21_1", "22")),
        c.stay("Make your choice.", COOKING, 14, *says((0.5, "23"), (7.0, "24")), back=home)]
    wish = [
        c.gather("Destroy the slough.", INTERACT, BREAK, take=cave, back=cave, people=[], lines=says((0.5, "25")), sets=c.sets(泽拉帕赫=None)),
        c.stay("It is over.", SKULL, 8, back=cave, people=people("狼-登场"), sets=c.sets(**{"泽拉帕赫": courses.GONE, SKULL: courses.GONE}))]
    return heart + dream + doubts + wish
