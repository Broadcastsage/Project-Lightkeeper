# Showdown on the Leviathan

`server/leviathan.py`. Activities > Season: the raid of Season 7 for up to six players, in four parts that are activities of their own. In the client
its type (`ActivityRuleData.gameplayType`) is 999.

| Activities | Dungeons | |
|---|---|---|
| 1090101 to 1090104 | 200901 to 200904 | Grandmaster Fair Play |
| 1090001 to 1090004 | 200901 to 200904 | Endgame Challenge |
| 1090201 to 1090204 | 200911 to 200914 | a form in between (`GH2平衡版中等版`) |
| 1090301 to 1090304 | 200921 to 200924 | Normal Fair Play |

## Fair Play

On arrival the host and guests use the same base health, shield, defence and ability strength in the
twelve activities with power rule 3. The activity chooses a fixed level from CombatSceneData (80 in
this copy), then RoleTeamLevelData supplies those four values. The four Endgame Challenges use
power rule 5 even on the same maps and keep normal progression. Leaving restores the usual stats.
This is a local interpretation of the rule. It changes combat values only. Equipment and team level
stay on the save, and weapons, special effects and damage bonuses still differ.

## The rules, and where they come from

| Part | Folder of the level script | What it asks for |
|---|---|---|
| 1 Prow | `Part1` | six braziers show their element for a few seconds. When enemies are dead there are crystals, and each one belongs in a brazier of its element. The player can carry one |
| 2 Narrow Encounter | `Part3` | enemies leave motes of an element. A brazier that is full gives an orb of energy. The player picks it up and throws it at an enemy with a shield of the same element, which breaks. There are four of those |
| 3 Cornered | `Part4` | Dadaak cannot be hurt from half of his health on, until the war beast is dead or, in Grandmaster and Challenge, all six charges hit his matching shield |
| 4 Endgame | `Part2` | (the harder modes have their own, below) Zau'ul cannot be hurt from two thirds on, until a crystal from the sewers is at the device, and from one third on until the six braziers burn. Meanwhile the device has to last |

| From the files of the game | From [a public video](https://www.youtube.com/watch?v=DgFAxpvD4qQ) of a run in Normal Fair Play, and its description | Ours |
|---|---|---|
| where everything stands, who is in each group (its name says it) and in which wave (level scripts `LeviathanFlagship` and `LeviathanFlagship3`) | the rules above, and which text is on the screen when | all numbers below |
| the texts, the messages (`MessageData` de00033 to de00039), the buffs (`BuffInfo` 3548 to 3575) | that the braziers show their element for nine seconds, with the warning after five | where the crystals lie: the scripts have all of them in one spot |
| the counters of the motes (`fragmentNumMap`), and what a mote is (`ItemData` 9200030 to 9200032) | Leviathan's Gaze: one more every 4.5 seconds, and none near a burning brazier | what the most of it does: it costs health |
| the four enemies with a shield (`Head…` of `Part3`), and the braziers | an enemy leaves three motes | how many a brazier needs outside Grandmaster and Challenge (9) |
| | that the crystals come when the enemies are dead | the end of the last part: the video stops before the boss is dead |

The crystals of the Prow come in three pairs, one for each group of enemies. There are at most 14 enemies at once.
In Grandmaster and Challenge (200901), the elements show for five seconds and a full team needs one delivery per player
([#362](https://github.com/KIexster/Project-Lightkeeper/issues/362)). The warning still comes four seconds before the fires go out,
a local choice. A delivery counts when the brazier lights so a disconnect before delivery leaves a usable crystal.
With fewer than six players, or on other difficulties, each player can take another crystal after putting one down.

The six braziers of the Prow are where the script has a fire at the beginning (`初火`). Those of the Endgame are the places of the six Scorpius of the
first wave: each stands on one, and the only fire of that part that is not where it was in the Prow is there as well.

In Grandmaster and Challenge Cornered (200903, #362), pick up a charge at one of the six stand positions and
throw it at Dadaak when its element matches his shield. The team handles one throw at a time. A wrong throw
can be picked up again and returns to its stand after 15 seconds if left alone. The positions and two charges
per element come from the level. We shuffle the six elements since the original order is unknown.

**One player's enemies do half the damage**, because they are made for a team of six (`ALONE`; ours). With more players it will be more ([live.md](live.md)).

The map (space 6054) is also one of the open world. Its level scripts have areas where one dies in the middle of the raid; that of the raid has the same ones
somewhere else. So in the raid the client only gets the areas of the raid's own script.

That script too has places where one has to turn back or dies (`OfflineLandMineData`). Eight of them are not there from the start: one lies just above the upper
braziers of the Narrow Encounter, and Cornered begins inside it. So they belong to single parts, but the script does not say to which. We leave out those that come
within 8 metres of a place where a player has to go or an enemy of the part stands; the others stay, and catch who falls.

## The Endgame of the harder modes

`Leviathan.grand`, for dungeon 200904: Grandmaster Fair Play and the Endgame Challenge, which share it. The rules are from
[a run in Grandmaster](https://www.youtube.com/watch?v=rEPntZWCHNg&t=612s) (its picture and its description). That the Endgame Challenge has the same ones follows
from the official notes: both are said to have the full mechanics. The form in between (200914) and Normal (200924) stay as they were.

1. The two large pillars show Solar and Arc for a moment. Zau'ul can be hurt until two thirds of his health.
2. Then he has a Solar shield. The crystal from the sewers belongs on the Solar pillar, where it makes a **bubble**. Only who is in it hurts him.
3. From half of his health on: the six small braziers show their elements. Four Shinkas far out on both sides leave a crystal each, and two more are hidden.
4. When all six burn there is a **key** in the middle. Who takes it has to step on all six braziers in time, or he dies and begins the run again.
5. Then there is an Arc crystal in the middle, for the other pillar. Now his shield changes between Arc and Solar, and one has to change the bubble with it.

A hit does not take more from a boss than what is left of his phase (`Leviathan.hold`, ours): one blow over two phases would leave the raid without an end.
When an exposed player reaches ten stacks of Leviathan's Gaze, the entire standing team falls (#362). A death clears the stacks (ours).
A Shinka leaves its crystal where it dies, or at one of the four places if that is over an edge or in the air (ours). The bubbles do not help against it: in the video it grows inside of them.

| From the level script | From the video | Ours |
|---|---|---|
| the pillars (`输出站台`), the key (`右侧密钥`), the crystals of the sewers and of the end, one hidden crystal | the order of all this, and that the bubble is on top of the pillar | where the Shinkas stand (the script has all four in one spot), and the other places of the hidden crystals |
| that both pillars have a fire of each kind | 15 seconds for the run (19:04 to 19:19), 20 until the shield changes (it changed once) | that a hidden crystal comes at three and at four burning braziers |
| | the texts of the tasks | how large a bubble is |

**For one player** (ours, less with each more, `solo.py`): 37.5 seconds for the run, twice the time between two stacks of the gaze, and a change to the right bubble
takes the gaze away. At the end nothing hurts the device any more.

The key is a `RaidHopeKey`, as in Break In: InteractData 41, buff 1000028. The message "Leviathan Time Trial has begun!" is not shown: we do not know its number.
Not there either: the hidden crystal in the sky with its moving platform.

The last crystal hangs 5.8 m above the floor in the level script. Here who stands below it has it too, because nobody has to jump that well; ours.

Tested by `tools/test_leviathan.py`, and in the game on 2026-12-29 from the first pillar to the win, without a report of an error by the client. The player can
stand on both pillars, the bubble is seen from inside, the key shows "Take" within two metres and was taken with a real press, and the last crystal by
walking to it. A script did the rest: it moved the player, killed the enemies and set the health of the boss. So nobody has yet seen whether one player can
make the run in 37.5 seconds, or how one gets to the Shinkas and onto the pillars on foot.

## Narrow Encounter in Grandmaster and Challenge

Both activities use dungeon 200902. Each brazier needs 20 motes and a kill drops three of the
weapon's element or the character's for a skill. An unknown element uses the nearest brazier.
A full team gets one wave. When every survivor is shielded and there is no orb left, count
the motes held by the team and still on the ground, plus the amount in each brazier separately.
The team loses if it cannot fill any brazier for a remaining shield. These rules follow
[the comparison in #362](https://github.com/KIexster/Project-Lightkeeper/issues/362).

For fewer than six players, running out brings another group that drops the element of a remaining
shield, so a solo player can finish with a limited loadout. This help and the precise failure check
are local choices. Dungeons 200912 and 200922 keep the nine-mote cost, location-based drops and
recurring groups.

## The stands

Narrow Encounter uses the three fixed elemental stands and the fourth stand that matches the
random element. Grandmaster Cornered uses all six stands for the charges. Each is a
`RaidSeductionCandlelabrum` at its level-script position, using the model in RaidCandlelabrum.
A fragment at home names its stand in `candlelabrumID`. Picking up the fragment still uses
its own button. A dropped fragment has no stand until it returns home.

## The orbs of the Narrow Encounter

`server/orbs.py`. An orb is a `RaidSeductionFragment`, a thing that lies somewhere, is carried, and flies (`MissileEntity`).

| Who says it | What |
|---|---|
| client, `Interact.OnInteractEnd` | the player has taken it. He gets another form (`SkillLiteTransformData` 10016) with a weapon of its own and the button that throws, as with the orbs of The Pit |
| client, `MissileEntity.CalibrationEntityPosition` | where it is, many times a second from the throw on. The client aims and flies by itself |
| client, `MissileEntity.OnHitEnemy(entity, place)` | it has hit something of the classes in `filterEntityTypeList`: our server breaks the shield if the element is the same |
| client, `MissileEntity.OnHitScene(place)` | it has hit something else: it lies there |

From the files of the game: its three models, the bullet, the marker (prefabs `LeviathanFlagshipBallArc`, `…Solar` and `…Void`), and the form. The prefabs name
only the targets of the older raid in `filterEntityTypeList`; that enemies are in it as well is ours, because otherwise an orb never reports one.

Ours: there is one orb at a time, one that has not hit lies there for 15 seconds and is back at its brazier then (the client counts down), and it is back there at
once when its carrier dies.

A standing fireteam member can catch the orb. Aim at their chest. The server checks the positions reported
during flight and gives it to the closest teammate within a metre of the ball, at least two metres from the thrower.
Those distances are local choices. The catch replaces the flying entity so late messages from the first throw
cannot take it away. Covered in `tools/test_leviathan.py` with simulated players. Two-client play is still unverified.

## The data entity

`RaidLeviathanDataEntity`. Of its own it has only `avatarFragmentData`, `{player: {fragmentNumMap: {1: Arc, 2: Solar, 3: Void}}}`. The client looks at it
five times a second and shows the counters when one of them changes.

## Buffs

| | |
|---|---|
| 3572 | Leviathan's Gaze, up to 10 |
| 3565, 3566, 3567 | Arc, Solar and Void Crystal, on the player |
| 3575 | Leviathan Interdict: he cannot take another one |
| 3548, 3550, 3552 | an enemy that cannot be hurt, by element |

The device that has to last (`DCProtectedDevice`) names no model in the level data, and without `charid` the client cannot make it. It gets the shape
without a model that some clusters of Legacy have (`s3127`), so one sees nothing there.

## Encounter checks

Run `python -I tools/test_leviathan.py` after Prepare. For each available Prow the test remembers
the initial colors and takes the matching crystals to all six braziers. For each Narrow it uses
simulated kills and picks up the resulting motes, fills the matching stands and strikes all four
shields. Both checks require victory. They move the player directly and do not test traversal,
aiming a throw, or surviving enemy fire.

## Not there yet

- Others in the fireteam.
- The key (`RaidHopeKey`) and the bubbles of the Endgame in Normal and in the form in between.
- The scene has small blue flames on the braziers, which the live game hides. Here they are always there.
- Full Fair Play weapon and effect balancing. Only the four stats above are equalized here.
- What the bosses do besides shooting and striking, the leaderboard, and the display of the first fireteam.
