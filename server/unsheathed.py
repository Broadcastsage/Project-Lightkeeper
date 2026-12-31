"""Mission M2, "Unsheathed" (dungeon 601901, docs/unsheathed.md): the story that prologue.Prologue runs, see there for what a
step can have. The places and the order are those of the client's level script `Sword`, the objectives, the lines, the doors and who comes when those of
recordings of the live game."""
from missions import some

DREG, SHANK, VANDAL, ELITE, WRETCH, CAPTAIN, SERVITOR, SABIKIS = (
    "Common_Fallen_Dreg_Pistol_Normal", "Common_Fallen_Shank_Pistol_Normal", "Common_Fallen_Vandal_Rifle_Normal",
    "Common_Fallen_Vandal_Rifle_Elite", "Common_Fallen_Wretch_Spear_Normal", "M2_Fallen_Captain_Rifle_Elite_Hp1.5",
    "M2_Fallen_Servitor_Default_Elite_AlwaysShield", "M2_Fallen_Captain_Launcher_SecondCombat")

ENTRANCE, DETOUR = "Find the entrance to the Old City's sewage facility.", "Find another way into the sewage facility."
LONG = 600  # seconds: then the defence is over although he was not there
SEWAGE, PLANT = "Defeat the Fallen combatants in the sewage facility.", "Defeat the Fallen combatants."
HAMMER = "Resonate with the Giant Hammer to unleash your Light."

# The Wretches that the film in the middle shows: their keys in the level script, and where it leaves them (MontageData)
FILM_WRETCHES = {"7D9oBbwiEBmhPZdQAYMefY": (-116.3, 24.9, -222.3), "A3zaTW6PAnSeSLiLqHaWPa": (-110.8, 25.0, -224.7),
                 "ijpLwS7ub93nHdpztXzTjT": (-105.4, 26.1, -225.2), "y6UqZmiN8cz6i7XLjTY9cm": (-101.1, 26.4, -228.2),
                 "BH4jQcDVZ54mu4WzMxogTJ": (-95.7, 27.5, -228.6), "N7gNxUTHm3uVKSjQZmyLNS": (-89.3, 28.9, -230.8)}


def says(*lines):
    """What one hears: (seconds, the end of its name in DialogData). It is still to come if he is fast."""
    return {"lines": [(wait, "camp_Prologue_M2_" + name) for wait, name in lines], "listens": True}


# The doors, by their keys in the level script: that behind the Servitor, the two of the room above the plant, a gate high up in it, and a vent
SEWER, FIRST, SECOND, HATCH, VENT = (
    "NNTFmue7WJnasvfJE9mxRN", "jPTy4ooNx7FodqNKy2GyQJ", "cMcQCeUMxanLadc88yt7mi", "wVqeS8oJEzM3FV7PbZxwu4", "Rzr2RHnMDoPXGgLgLkHz9k")
# Where the Fallen land on the three platforms, and the Skiffs above these places. The heights are those of the ground, measured in the game. The right
# and the left one are where they land in the recording: nearer to Zev are rocks, and some of them stood 2 m deep in these
RIGHT, MIDDLE, LEFT = (-313.8, -37.4, -376.5), (-320.3, -36.7, -389.3), (-317.2, -37.6, -404.2)
FAR, NEAR, BEYOND, BEFORE = (-324.6, -35.8, -365.8), (-287.1, -35.3, -365.8), (-304.6, -36.7, -408.0), (-281.2, -36.7, -397.8)
SKIFFS = [("gwwAShwWGePSJER9guNEcE", RIGHT), ("8oZiCLvKT9wD99RG4affw7", MIDDLE), ("q4NRiJLFk7s5zmGRbB9NZZ", LEFT),
          ("j5hhxSRFYba5oE45dRkmfh", FAR), ("zWVAmamFsWX4rRMXrY8AJY", NEAR), ("8JfP43BYizxpdqDQGMWdWc", BEYOND), ("CKydKAoQA2NbnxhzcmzCSK", BEFORE)]


def crew(place, dregs, captains=0):
    """Who jumps down from a Skiff."""
    return [(prefab, one, yaw) for prefab, (_, one, yaw) in zip([DREG] * dregs + [CAPTAIN] * captains, some(dregs + captains, DREG, place, -90))]


STORY = [
    {"movie": "iec_m2_intro_new", "back": ((-269.6, 77.9, 150.9), -2.967), "floor": 30},
    # 1: the way down to the sewers
    {"quest": "To the Giant Hammer", "music": 2, "go": ENTRANCE, "at": (-274.2, 67.0, 114.6), "range": 7,
     **says((0.5, "01")), "doors": dict.fromkeys((SEWER, FIRST, SECOND, HATCH, VENT), False)},
    {"go": ENTRANCE, "at": (-240.7, 60.8, 78.2), "range": 5, "back": ((-255.0, 59.4, 90.9), 2.496), "listens": True},
    {"go": ENTRANCE, "at": (-204.7, 50.3, 67.5), "range": 6, "back": ((-209.8, 49.1, 84.6), 2.286), **says((0.3, "09"))},
    {"quest": "Detour", "go": DETOUR, "at": (-219.2, 48.0, 40.3), "range": 6, **says((0.3, "13"))},
    {"go": DETOUR, "at": (-224.3, 46.5, 7.2), "range": 6, "back": ((-216.4, 46.5, 42.5), -1.78), "music": 3, **says((0.3, "21"))},
    {"go": DETOUR, "at": (-216.8, 36.0, -34.6), "range": 6, "back": ((-224.0, 45.8, 13.4), 3.037), "floor": 20, **says((0.3, "22"))},
    {"go": DETOUR, "at": (-179.7, 42.7, 2.8), "range": 5, "back": ((-223.7, 34.9, -28.5), 2.269), "listens": True},
    # 2: the sewers
    {"quest": "Into the Sewage Facility", "music": 4, "fight": SEWAGE, "back": ((-168.4, 41.1, 11.2), 1.361), "enemies": [
        *some(4, SHANK, (-156.5, 43.0, 19.3), -25), *some(3, DREG, (-140.5, 42.2, 4.8), -25)], "listens": True},
    {"go": SEWAGE, "at": (-118.4, 45.0, 3.6), "range": 5, **says((0.3, "29"))},
    {"go": SEWAGE, "at": (-98.0, 41.3, -10.7), "range": 5, "back": ((-104.3, 41.3, -2.3), 2.077), "listens": True},
    {"fight": SEWAGE, "enemies": [
        (WRETCH, (-84.6, 41.1, -16.8), 27), *some(3, WRETCH, (-86.7, 41.1, -19.0), -18), (ELITE, (-93.0, 41.0, -28.2), -10)]},
    {"go": SEWAGE, "at": (-98.1, 41.0, -36.7), "range": 5},
    {"go": SEWAGE, "at": (-109.8, 32.7, -62.6), "range": 5, "back": ((-111.2, 31.4, -56.8), 2.967)},
    {"fight": SEWAGE, "music": 5, "guard": True, **says((0.3, "31")), "enemies": [
        (SERVITOR, (-109.6, 32.2, -90.9), 27), (DREG, (-113.4, 30.8, -86.0), 27), (DREG, (-111.3, 30.8, -82.6), 27),
        (DREG, (-108.4, 30.8, -83.6), 27), (DREG, (-106.9, 30.8, -86.4), 27)]},
    {"go": SEWAGE, "at": (-107.1, 33.0, -118.0), "range": 6, "back": ((-106.5, 32.8, -118.0), -3.124), "floor": 5, "doors": {SEWER: True},
     **says((0.3, "33"))},
    {"go": "Approach the Sentinel's Piece and observe the Light.", "at": (-104.7, 25.5, -195.3), "range": 7, "listens": True},
    {"go": "Resonate with the Sentinel's Piece to unleash Wolf's Light.", "at": (-134.0, 27.0, -206.6), "range": 6,
     "back": ((-108.6, 25.3, -200.4), -1.763), "actors": FILM_WRETCHES, **says((0.3, "34"))},
    {"movie": "iec_m2_mid01", "freezes": True},  # it has the lesson of Wolf's Strike: the player casts it
    # 3: the factory
    {"quest": "Underneath the Old City", "music": 7, "fight": "Proceed onward.", "back": ((-126.5, 23.9, -213.9), 2.199), "enemies": [
        (WRETCH, at, -65) for at in FILM_WRETCHES.values()]},
    {"go": "Proceed onward.", "at": (-82.8, 29.0, -237.3), "range": 5, "doors": {FIRST: True}, **says((0.3, "45"))},
    {"go": "Proceed onward.", "at": (-79.9, 28.9, -248.4), "range": 4, "back": ((-83.3, 28.9, -231.7), 3.089), "listens": True},
    # they watch the Fallen from up here, and then the way down opens
    {"hold": 14, "text": "Proceed onward.", "at": (-78.3, 28.8, -249.8), "waves": [], **says((0.1, "53"), (0.2, "54"), (0.3, "53_1"))},
    {"quest": "Water Purification Plant", "go": PLANT, "at": (-70.0, 17.5, -263.0), "range": 6, "back": ((-78.3, 28.8, -249.8), 2.897),
     "doors": {SECOND: True}, **says((0.1, "53_2"))},
    {"fight": PLANT, "back": ((-68.3, 17.0, -264.9), 2.967), "enemies": [
        (CAPTAIN, (-63.8, 17.7, -289.5), 17)], "listens": True},
    {"fight": PLANT, "back": ((-61.9, 17.9, -287.0), 2.199), "enemies": [
        (CAPTAIN, (-43.6, 19.0, -320.4), 17), *some(4, SHANK, (-42.5, 18.0, -313.0), 12), *some(4, DREG, (-42.5, 17.0, -312.3), 20)],
     "waves": [(12, some(3, WRETCH, (-42.9, 17.0, -311.3), 12))]},
    {"fight": PLANT, "enemies": [(DREG, (-34.1, 14.9, -349.2), 20), (DREG, (-42.8, 14.9, -351.2), 20)], "doors": {HATCH: True}, **says((0.5, "57"))},
    {"go": PLANT, "at": (-37.3, 16.0, -366.0), "range": 6, "listens": True},
    {"fight": "Defeat Sabikis's minions.", "back": ((-39.3, 14.9, -369.8), -1.745), "enemies": [
        (CAPTAIN, (-68.8, 17.4, -382.8), 107), (CAPTAIN, (-70.7, 17.4, -369.1), 107),
        *some(3, DREG, (-60.6, 14.9, -379.1), 96), *some(3, DREG, (-62.5, 14.9, -369.2), 108)], **says((3.0, "64"))},
    {"go": "Continue forward.", "at": (-73.5, 18.0, -382.9), "range": 4, "music": 8, "doors": {VENT: True}, **says((0.3, "60"))},
    {"go": "Continue forward.", "at": (-95.6, 15.5, -387.9), "range": 5, **says((0.3, "63"))},
    {"quest": "Underneath the Old City", "go": "Find a way to the Giant Hammer.", "at": (-122.2, 10.0, -402.2), "range": 5,
     "back": ((-97.3, 14.9, -387.4), -1.431), "floor": -30, "listens": True},
    {"go": "Find a way to the Giant Hammer.", "at": (-144.6, -2.0, -404.7), "range": 6, "back": ((-120.8, 9.1, -405.6), -2.531), "listens": True},
    # 4: the hammer
    {"quest": "To the Giant Hammer", "go": HAMMER, "at": (-168.0, -9.0, -384.0), "range": 7, "back": ((-143.2, -2.4, -408.0), -0.401), **says((0.3, "65"))},
    {"go": HAMMER, "at": (-357.5, -35.7, -388.8), "range": 6, "floor": -60, "music": 9, **says((0.3, "66"), (0.5, "69"))},
    {"movie": "cj_m2_wanjiachajian_001"},
    # He charges the Ghost while he stands with it: 1.8 % in a second. The times are those of the recording: a Skiff needs 5.5 s until they jump
    {"quest": "Almost There", "hold": LONG, "zone": ("C4DNQ35HS3KRbWByRvGSQN", 100 / 1.8), "unmarked": True,
     "text": "Stay close to Zev and defend against the Fallen.", "at": (-352.4, -36.0, -389.5), "zev": (-352.4, -34.5, -389.5),
     "back": ((-345.1, -36.1, -389.2), 1.623), **says((1.5, "73"), (47.0, "73_1")), "skiffs": SKIFFS, "waves": [
         (1.1, crew(MIDDLE, 0, 2)), (5.1, crew(RIGHT, 3)), (7.1, crew(LEFT, 3)), (24.7, crew(LEFT, 3)),
         (40.3, crew(MIDDLE, 4, 2)), (40.9, crew(LEFT, 4, 1)), (41.3, crew(RIGHT, 4, 1))]},
    {"movie": "iec_m2_mid02_new"},
    # Sabikis falls back to the second and the third platform; his escort is the `help`. When he does it is ours: in the recording he died too fast
    {"quest": "Take Hold of the Light", "music": 12, "victory": 13, "fight": "Defeat Sabikis, the Patroller.", "back": ((-345.1, -36.1, -389.2), 1.623),
     "enemies": [(SABIKIS, (-321.7, -36.7, -388.6), -90)], "skiffs": SKIFFS, "cries": [(0.66, "camp_Prologue_M2_74"), (0.33, "camp_Prologue_M2_77")],
     "waves": [(0, [(WRETCH, (-331.7, -37.0, -393.2), -90), (WRETCH, (-329.0, -37.1, -390.8), -90), (WRETCH, (-328.9, -37.0, -387.6), -90),
                    (WRETCH, (-332.2, -36.9, -384.9), -90)]),
               (8.7, [*crew(RIGHT, 3, 1), *crew(LEFT, 3, 1)]),
               (10.2, [*some(2, WRETCH, (-310.0, -37.7, -382.5), -90), *some(2, WRETCH, (-314.0, -37.3, -396.5), -90)]),
               (13.2, [*some(2, WRETCH, (-310.0, -37.7, -382.5), -90), *some(2, WRETCH, (-314.0, -37.3, -396.5), -90)])],
     "help": [
         (0.66, [*crew(FAR, 3), *crew(NEAR, 3), *some(4, VANDAL, (-307.0, -34.5, -355.0), 183), *some(4, SHANK, (-297.0, -33.8, -370.5), 206),
                 *some(2, WRETCH, (-328.0, -35.8, -357.5), 183), *some(2, WRETCH, (-287.5, -35.1, -361.5), 186)], (-307.4, -34.5, -356.5)),
         (0.33, [*crew(BEYOND, 3), *crew(BEFORE, 3), *some(4, VANDAL, (-291.0, -35.0, -413.0), -37), *some(4, SHANK, (-294.2, -34.5, -401.0), -37),
                 *some(2, WRETCH, (-307.0, -36.7, -413.0), 0), *some(2, WRETCH, (-279.0, -36.7, -393.5), -45)], (-291.0, -35.0, -410.0))]},
    {"quest": "Unsheathed", "movie": "iec_m2_outro_new"},
    # The line takes 11 s. He leaves 5 s after this step: 19 s after the line has begun, as in the recording
    {"hold": 14, "text": "Mission Complete", "at": (-291.0, -35.0, -410.0), "waves": [], **says((0.3, "80"))},
]
