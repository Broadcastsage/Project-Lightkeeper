# Missions of the story

How `server/missions.py` makes the course of a mission from what the client knows of it. The first two missions are written
down by hand, from recordings ([prologue.md](prologue.md), [unsheathed.md](unsheathed.md)). All others use this. Client
1.4.64158322, game data 202612222252.

## Who has what

| | Where |
|---|---|
| what stands in the mission, and where: return points, groups of enemies, single enemies | the level scripts of the dungeon (`DungeonData.startEvent`, `runtime/levels`) |
| who fights there, and how many of each kind | `DungeonMonstersData` |
| the films at the beginning, in between and at the end | `TimelineMovieData`, by the space of the mission and by their names |
| where the player begins, and where he goes afterwards | `DungeonData.bornPos["2"]` and `exitPosition`. The first place of the map (`SpaceData.location`) is not always one where one can stand |
| how strong the enemies are | `CombatSceneData`, by `DungeonData.combatSceneId`: a certain level (3 in the third mission, 80 from the eleventh on), or that of the player within limits. 998 means that the scene has none of its own; then we take that of the player |
| where one dies or has to turn back | `OfflineLandMineData`; the client watches the areas that the server names (`ClientOfflineLogic_landmineByVolumeMap`) |
| what the enemies can do | `MonsterSkillData`. The client only loads what it meets, so `gamedata.py` shows it 67 of them that have all skills of the others between them (`kinds()`) |
| **what comes when**, who belongs to which group, what lifts, gates and machines do, the phases of the bosses | nobody any more: that ran on the live server |

### Whom the player is

The missions of the campaign are played as Wolf, whoever the player has chosen: the films and the scenes in which one presses a button
are made for Wolf alone, and another character keeps his weapon in his hands there. `Quests.lead(dungeon)` says it: a few
missions name a character themselves (`DungeonData` `useRole`, or `switch_roleID` of the entrance), for the others of the campaign (`gameplayType` 17) it is Wolf. The server changes him on the way in (`Characters.lend`), remembers who he was (`lent`) and gives him
back outside, also after the game was closed inside. Nobody can change the character in there.

## How the course is worked out

The planner uses `names(dungeon)` to find level scripts for launch pads. Keep the dictionary of entity labels
separate from that function. Shadowing it stopped all 84 generated courses in the tested levels before the route was built.

`plan(dungeon)` returns a list of steps, as `prologue.Prologue` runs them (`movie`, `go`, `fight`).

1. **The way.** It begins at the `BornPoint` of the level script, or at `bornPos` if there is none. The two missions that the player
   rides through begin with his way ("路径-玩家", "玩家路径1"). The return points are numbered by their makers (`复活点3`), or their
   folders are. One that was added later has a high number, but stands where it belongs: `route()` moves such points when that makes
   the way a lot shorter.
2. **The groups.** Many names say to which part of the mission a group belongs, and its wave: `4-第二波近战2` is part 4,
   second wave, fists. In some missions words do it: "approach", "encounter", "void", "crossing" (`STAGES`). If enough of them do,
   that is the order; otherwise the groups come along the way (`order()`).
3. **Who stands where.** The names also say who a group is: sniper, captain, Dreg, exploding. The enemies of
   `DungeonMonstersData` are spread over the groups that fit; when those are full, over those whose names say nothing. A group that is in a recording of the live game has those that were seen there
   (`server/seen.py`), and they are not given to another one. Bosses that have no place of their own wait in the last groups, one in
   each (`cast()`).
4. **Fights.** Groups of the same part and wave that stand close together are one fight, with at most 9 enemies and one boss. A
   mission ends with the last of its great bosses (`MonsterPrefab.numericTier` 6; 5 is a small one): who would come after him within
   110 m helps him, one group after the other as his health goes down (`last_boss()`). That is ours.
   **One boss in stages** is several monsters in the same spot, `..._Boss_A` to `..._Boss_D` (`staged()`). Only M11 has one, a giant
   sword in the air. Its prefabs are called `M11_Cabal_Gladiator_Cleaver_Boss_A` to `_D`, but the model (`m21006`) is made of pieces of a greatsword.
   `MonsterPrefab` describes them as "assembled 1" to "assembled 4" (AI `BT_Cabal_Machete_M11_S1` to `S4`). Its 17 pieces are weak spots in
   three groups (`MonsterWeakSpotData`, `M11_Machete_S1` to `S3`). There are also four small "shards" (`M11_Cabal_Gladiator_Cleaver_P1` to
   `P4`), and three platforms in the arena that can fall (`DestructibleFallingPlatform`). We do not have those yet.
   `server/lethe.py` makes its real course of that, from a recording (below).
   **The end of M13** (604701, `server/foretold.py`), the last mission of the main story. The names in the level script tell the order: in the arena
   Njorun's puppet with six groups of soldiers, left and right in turn; a portal into the Chalice; a first dream with something to take at its end; a second
   one with Harrow, eight more puppets and something to take; a way out with four groups; and in the arena the circle that is to bring Njorun
   back, which can be shot. **Ours:** at what health of the puppet the soldiers come, which film belongs where in the dreams (two of them leave the player looking south,
   as the dreams do), and that Njorun's phantom and the eight puppets only stand there. At the circle the player has the sword of M13
   (`SkillLiteTransformData` 10031): the circle names its skills 1874 and 1875 as those that hurt it. Ours: that he has it only there, and that shots hurt the
   circle, too. In the second of these films he pulls the sword out by pressing a button again and again, under a
   bar "Njorun's Revival Ritual": the client does that by itself (`MovieComponent.M13QTEAppearance`). What is said (`camp_ch03_M13_01` to `35`) goes by the numbers and by triggers whose names
   tell of a talk; where a line has none, its place is ours. The film of Zau'ul's wish comes at the trigger "Zau'ul's speech", in front of the arena.
   A wall of magic bars the corridor behind the music until it is shot: a target of 7 × 10 m. The model of the level script for the wall is
   an empty one; what one sees belongs to the target (`Status.stateToLogicList`: in state 0 the effect `e32124`). The client plays it only if the
   state of the target is exactly that number (`StatusComponent.DoStateChangeLogic`; step key `glows`). The server sends the list along as well; three
   quest targets do not need that (docs/quests.md), here it has not been tried without.
   **Missing:** the second one (`可破坏物-幻影墙2`, `e32125`), which lies flat on a
   grate at height 122, 22 m above the baths (it can be shot away, but the grate holds the player also without it, measured at nine places, z 165-187;
   how one gets up there and on is not known, so it must not be a step yet); Harrow's shield (the client has a form for the player with a shield as well, 10032), the blow the shield helps against, and the phantom's
   attacks. If a part of the level script is missing, the mission keeps its general course, so that it can always be finished.
5. **Films** (`films()`, `show()`). A place has also the films of other missions that lead there. The names tell whose a film is:
   `iec_m7_outro_new`, `iec_tan2_intro_new`, `iec_jaren_quest003`. The first one comes at the start, those with "outro" at the end,
   one with "boss" when the player gets to the boss. Some leave him at a certain place (`endPos`), where the next part begins, and a
   few level scripts have a mark for one (`[R]IEC播放`). The others are spread evenly; that is ours.
6. **Gaps.** The level scripts have something every few metres. Where there is nothing for 90 m, or the way goes straight up,
   the original had a lift, a gate or a launch pad. The pads and the gates of the Vex are in the level script, with the place where
   they lead (`ways()`): the server puts them there, and they are goals on the way (`stretch()`). The client throws the player by
   itself; at a gate it asks the server (`OnEnterGate`). We put all of them there from the start; when the live server did is not
   known. Where there is neither, nor a lift (below), the player is taken to the next point (`take`).
7. **Rides.** Where the map allows it (`SpaceData.enableCallVehicle`), he can call his Sparrow. In "The Chase" he cannot, and gets one.
8. **Areas** (`shut()`). Only those that are there from the start (`isStartEntity`) are on, and none that the way leads into: we do not
   know when the live server turned the others on and off.

So the places, the enemies, their numbers and the films are those of the game. The order is, as far as the names tell it.
Who stands in which group is ours, and so are the texts of the objectives, which are only general ones. **We have no recording of
these missions**, except of those with a course of their own (below). They have been run from start to end by a script
that jumps from goal to goal and kills the enemies by command: that shows that a mission does not get stuck, not that it feels like the original,
or that one can walk everywhere.
A recording is worth more than all of this.

## When the player cannot get on

Nobody has walked through all of this, and some of it cannot be reached: in the eighth mission, for example, two platforms of a room
are not there, since nothing in the level script makes them. So that nobody gets stuck (`Prologue`; the log says each time what
happened and where):

- He walks for 90 s and does not get any closer to the next point: he is taken there (`search_way`).
- He walks for 90 s in a fight and does not hurt anybody: the enemies that are left come to him (`search_enemies`).
- He falls: he comes back at the last return point. If he falls from there as well, or three times, there is no ground. Then he comes
  back where he stood last (`comeback`), does not have to get to what is within 60 m of that place, and the enemies there come to him
  (`go_around`). The client says when he takes off and lands (`Behavior.OnLandedChanged`).
- How deep a fall may be is worked out for each stretch of the way, from what is around it (`floor`).

## Parts of a map that come later

A map is made of levels, and the client leaves some of them out until the server says so: the dream of the Sentinel in Armageddon, for
example. Who goes there before falls through nothing. To show one, the server makes a `DungeonDataEntity` (one for the visit) and puts
an entry under the name of the level in its `SceneLevelVisibleData`, with `state` 2 (`UConst.SceneLevelShowType`: 1 hides, 2 shows;
`Acts.show` in `server/courses.py`, the key `levels` of a step). Loading takes the client some seconds, so say it well before the player
gets there. In a course the names are ours to know: the level scripts do not have them. They are in the memory of the client while it is
in the map (`M10_10_Giant1`, ...; upper and lower case count).

## The end of M11: Zauul, his sword and the rooms below

`server/lethe.py`, tests `tools/test_lethe.py` and `tools/test_lethe_rooms.py`. From a recording of the live game (30 December 2026, client
1.3.61482375, one player). Played with the client from Zauul's fight to the way out on 30 December 2026, one player, who was put from place to
place and hurt Zauul through the server: the swords, the film, every hall, the shaft, the button, the small room (lost, and broken), the bridges
and the return to Haven. Not played: the way there on foot, and two players.

**The sword** is not a boss of its own: it comes while Zauul lives, and nothing hurts him until it is broken.

| | Recorded |
|---|---|
| Around him | six Legionaries (`Wishseeker_Cabal_Legionary_SlugRifle_Normal`), there from the start |
| Form A | he was stopped at 48.6 % of his health; ours: 50 % |
| Form B | at 34.2 %; ours: 35 % |
| It appears | combat state "visible" (`CombatState_curState`) 0.3 to 0.4 s after it has come. The six pieces of its group open (`WeakSpot_weakSpotData`, state 1) 1.6 to 1.7 s after it has come |
| It is broken | with its sixth piece |
| Two more Legionaries | at 26 % |
| His end | he stops at 1 %, and is dead 2.7 s later. The last film begins 0.9 s after that |

Form C came 0.3 s after the film had begun, became one blade ("mergeFinish") after 13.7 s, and the three platforms fell 5.6 s after that. The player was
watching the film. Whether one can meet it by being slower is not known, and form D has not been seen: we have neither.

**The rooms** are the folder "10_Final" of the level script. Their parts of the map are hidden until the server names them in `SceneLevelVisibleData`,
and so are the walls of the small room: `10_final_c_01_small02` and `10_final_c_01_smalla` to `smalle`.

| Seconds after the film | What | Where the player was |
|---|---|---|
| 0 | statues `a1` to `a3` (`Status_state` 256), door `a` (16). `10_final_a`, `_b` and `_c` are shown since the film began | respawn point 13 |
| 28 | the statues move (512) | on their way up |
| 34 | door `a` opens (192), `10_final_b_ets`, the statue of the next hall (2^44) | (1232, -259, 27) |
| 51, 54, 56 | that statue: 2 x 2^44, 3 x 2^44, 4 x 2^44; a second later that and 512 | (1134, -247, 71), (1114, ..., 68), (1096, ..., 65) |
| 60 | door `b` opens (32), everything of the next room is there | (1059, -246, 70) |
| 74, 76 | the statue's platform moves, and then the walls, floor and ceiling, for 20 s | (1014, -382, 71) |
| 101 | "Stay awake", a button (`InteractData` 210) | (983, -386, 73) |
| 106 | he has used it: `M11RoomEnvController` (`Status_state` 2, `startTime`) makes it dark for 10 s | |
| 116 | the small room: its walls are shown, the large one is hidden | respawn point 19 |
| 121 | the walls come closer (`M11MovingWall`: `Status_state` 2, `startTime`) | |

- The small room runs in the client. If the player does not get out, it says `MovingWallResult(False)` 24 s after `startTime`, again and again: the state
  becomes 4, he dies 1.1 s later, and comes back to a new room that begins after 2 s. After the third blow it says `True` (21 s in the recording):
  the state becomes 3, and 1.5 s later the small parts are hidden, and `10_final_c_02_large` and `_03_out` are shown.
- He gets out with three punches of 3.5 s each. The client shows the button only within reach of the mark before the wall, and if he faces it. After
  the third failure we let him out (ours): the client then needs 8 s to show how the walls break, and says `True`. The walls have to stay until then.
- `M11MovingWall.Destroy` reports "expired IObject" when he leaves the map, since the walls were hidden before. The client catches it.
- 10 s after that the large room sinks, for 10 s; then come the island and the first bridge. The second and third grow when he gets to their triggers.
- The mission is won 42 s after he got out of the small room, behind the last launch pad.
- What moves there (`MovingLevelEntity`, `MovingPlatformEntity`) gets `MovingEnt_state` 1 and `MovingEnt_curMovingDestPos`, and its place ten times a
  second. Where to and how long is in the level script (`MovingEnt.destPositions`, `moveTotalTime`; `Acts.move`). A `MovingLevelEntity` also needs a
  `controlName`, which only the live server knew.

## Lifts and moving platforms

`server/platforms.py`, from `missions.platforms()`. The level scripts have 179 `MovingPlatformEntity` and 42 `DynamicPlatformEntity`:
where each one begins, and for the map of the game where it ends (`positionNavEnd`). When it moves and how fast is not in there.

- The client does not move them. It follows the places that the server sends ten times a second (`update_aoi_info`), as for an enemy.
- **Getting on.** The server notices that the player stands on one and calls `EnterTriggerRadar(player)` on it. The client answers with
  `GetOnPlatform(x, y, z, yaw, ...)`, his place on the platform, and waits for his property `platformId`. From then on his positions are
  those on the platform. `LeaveTriggerRadar` and `GetOffPlatform` end that. While he stands still, the client says nothing.
- `platformIdx` has to be another number for each of them.
- A `DynamicPlatformEntity` also needs `Status_state` 256 (`UConst.SceneEntityStatus.SHOW`). Without it `DynamicBlockComponent` hides it and takes its
  body away: the client still says that one gets on, and then one falls through it.
- Whoever leaves the place while he is on one has to lose his `platformId` first, or his positions stay those on the platform.
- `mapExportOffset` leads from its place to the middle of what one stands on, `mapExportOffsetEnd` the same at the end, and
  `directionNavEnd` is how it is turned there (0 also means that nobody has set it).

An upright lift whose own two stops (`MovingEnt.destPositions`) begin beyond its start waits at the first of them. In the seven dungeons of
Fulminator it stood at a height that nobody could reach.

What each one does is ours (`RIDE`, `SWING`, `STAY`):

- A lift, or what goes across: it leaves a second after the player gets on, if he has to go where it leads. It comes back to him if he
  waits at the other end. Several alike on one way are the stops of one lift.
- The small ones of the jumping parts ("跳跳乐") go to and fro.
- One that runs on rails follows them. The rails are not in the level script, but the areas along them in which one dies are ("轨道").
- It does not leave while there is something to do where it is, a fight for example.
- A floor that rises or sinks somewhere in between is where the others around it are.
- 5 m/s, or faster if the way would take more than 25 s.

### Rocks that sink

The Red Sea has another kind, `FloatingPlatformEntity` ("M11浮力平台"): four in mission M11, and the first two of them also in the open world,
at the broken bridge of area 100303 (`LvCtrl_RSR_BB3`). Nobody created them, so there was a gap. The client does all of the work: it feels
the player on the rock, tilts it, sinks it after `fallTime` (3 s) and brings it back. The server only has to put it there
(`missions.sinking`, `Prologue.furnish`). The level script leaves out the model; the model table (`BaseModel`) has two with the same names,
A is `s5176` and B is `s5177`.

### Launch pads of the open world

The missions had theirs already (`missions.ways`). Area 100302 of the Red Sea has five as well (`CabalMachine`), around the Cabal machine, and the
quests 10191 and 20822 lead past them. `Prologue.furnish` now also looks into the level scripts of the place. In the scripts none of them is there
from the start (`isStartEntity`), so in the live game something must have switched them on. What that was is not known; here they always work.

## What the client needs

- **`Dungeon_dgNo`**, the number of the dungeon. Without it the client does not know that it is in a mission, and shows the
  quest instead of the objective (`TaskSidebarNewUIProxy._GetShrinkSidebarDataList`, `Dungeon.InDungeon`).
- The objectives use texts that the client has in every language: `TID_ReusableTerms_wn` "Go to the indicated location." and
  `TID_ReusableTerms_a4` "Defeat the combatants."
- For a film the client shows another part of the map, and the ground below the player can be gone meanwhile. A fall during a film does
  not kill him; after it he is put back to the last return point, as always.
- A film with an `endPos` ends there. If that is far away, the client asks for it: `Movie.TeleportWhenClientMovieEnd(film)`
  (`MovieComponent._OnLeaveMovie`).
- `UpdateSafePos(place)`: where the player had ground under his feet last. The client wants to hear it from the server, as the property
  `lastsafepos`: when he dies in the air, his Ghost waits there (`AvatarBehavior.UpdateSafePos`).
- LAUNCH: the quest's line says "Open Screen", which opens the page of the mission, or there is an entrance in the world.
  Both end in the call with the index 1773534942 and the name of the page, for example `M3`.
- The door on the right of the screen: `Dungeon.OnPlayerExitDungeon` and `Gameplay.TryExitDungeon`.

### Things to use that the worked out courses leave out

These missions have a course that is worked out, and their level scripts have things to use (`InteractEntity`) that our server does not build.
Nobody gets stuck: the player walks past the place and goes on. Steps with buttons are missing there. What they did on the live server is not known;
the names are those of the level scripts, translated.

| Mission | Level script | Things to use |
|---|---|---|
| 603601 (quest 210310) | `Gwynn_Mission2` | one without a name at (1031, 127, 313), "1-JSM thing", "4-altar", "5-after success" |
| 603701 (in no quest) | `Estela_Mission` | the end of memory 2, the birthday present and the wooden door of memory 3, the snakeskin (twice), breaking the snake bones |
| 219801 (in no quest) | `NPQ-D3-CHECK` | "berth 1", "berth 2", "platform 5", "platform 7" |

More than half of them have a look only for the state `1 << 20`, so whoever builds them needs `glows` (`courses.py`). The Front Lines are the same:
the devices in `JSM_Frontline_icefield_05`, `_station_01`, `_station_05`, `_campus_04` and `_campus_Boss_01` are not built.

## A course of its own for a mission

A mission that somebody has recorded or filmed gets one: a module with a `story()` that makes the list of steps, and a line in
`missions.WRITTEN`. It is then used instead of the one that is worked out. `server/courses.py` has what they share: `Script` makes the steps from
the names in the level script, and the top of the file says what a step can have (lines, conversations, enemies on the way, a boss who flees or
is protected). `prologue.MISSIONS` has the two that are older.

**Final Choice** (603702, Estela's quest 20816) has no source: nobody has recorded it, and Destinypedia ends with the mission before. Its level script
has the places, the things and the people, and the client has 23 lines for it. The order is inferred from their names, the folders of the script
(Heart, Dream, Wish) and what is said: the skull in the cave, Elathi's house with the firewood, the bow and four targets, four pictures, the rune,
the birthday, and the choice. The words of the objectives are ours.

**Its dream house is missing**: the things and the people are at their places, but the building around them is not. It is probably a part of
the map `Mission_Estela` that the server has to switch on (`SceneLevelVisibleData`, as quests do with theirs), but we do not know a name for it. There
is none in the tables or the level script, and a search of the running game's memory only found the name of the map itself. Not worth another search without a recording.

It brought two kinds of steps:

- `gathers`: things of the level script that he is to use (`InteractEntity`). With the last one the step is over.
- `aligns`: a `SceneEffectJigsawPuzzleEntity` with its two halves (`leftEff`, `rightEff`, found by their entity keys). The client compares where their
  ends are on the screen, ten times a second, from no more than 10 m away. When they meet it calls `Finish` on the entity. The server answers with
  `isFinish`. `EffectAlignPuzzle` is another kind (`OnPuzzleSolved`); the script has four of them, too, and what they are for is not known.

| Mission | Module | From |
|---|---|---|
| Conspiracy (604201) | `ikora.py` | a recording of the traffic ([quests.md](quests.md)) |
| Surrounded (601301) | `rescue.py` | a video, and a recording of the traffic for the boss, the mines and the shields, see below |
| Revelations (602001) | `revelations.py` | a video |
| Forgotten Bounty (601401) | `bounty.py` | a video |
| Trespassers, inside (601801) | `trespassers.py` | a video |
| Trespassers, the ride (601601) | `chase.py` | a video |
| Mine Rescue (602601) | `minerescue.py` | a video |
| Labyrinth (602401) | `labyrinth.py` | a video |
| Desperado (602701) | `desperado.py` | a video |
| Armageddon (602901) | `armageddon.py` | a video |
| Final Choice (603702) | `finalchoice.py` | nothing: the order is inferred from the level script and the lines, see below |
| Back Again (602202) | `library.py` | nothing: the order is inferred from the level script, see below |
| Strike Fulminator (300205, 300206, 300208) | `fulminator.py` | a video, and a recording for what is in [strikes.md](strikes.md) |
| Strike Nexus Interface (300501) | `nexus.py` | a video |
| Strike The Foundry (300601, 300602) | `foundry.py` | a video |
| Gauntlet: Blitz, Power Cut (210101) | `powercut.py` | a video |
| Gauntlet: Blitz, Hack (210201) | `hack.py` | a video |
| Gauntlet: Blitz, Lift Chase (210301) | `lift.py` | a video |
| Gauntlet: Onslaught, Break In, The Menace Above, Issakis's Tabernacle (200101, 200201, 200301) | `breakin.py`, `menace.py`, `tabernacle.py` | a video |

**Back Again** (602202, side quest 20305, from level 8) has no source either: a list on Game8 has the quest, but nobody describes it. Its level script `SQ-Oldcity-M1` has the places, the
things, Zev at three of them and the groups of enemies, and `DungeonMonstersData` has the number of each enemy: the groups in `library.py` come to
exactly those. The order is inferred from the names, the folders and the map: the first fight, the bookshelf, the corridor, the data thief (a
Servitor), the terminal, the download, the Captain with three places of his own, the room behind the hall. Ours are the words, who of the
enemies without a named place stands where, the 40 seconds of the download, and that the Captain falls back at two thirds and one third of his health.
No line and no film is known. The level script also has five doors without a look and danger ground, which are not built.

The quest travels into it by itself (`TaskTeleport`) and then waits for a signal (`TaskWaitEtsSignal`), whose script names the open world.
`quests.signal_of` counts that step as part of the mission: its end is the signal, and who has left it gets back in by a tap on the quest.

**The ride of Trespassers** (`chase.py`). The player sits behind Radegast, looks back and shoots. The client does nearly all of it:

- The Sparrow is a `DoubleVehicle` (`charid` `v2002`, `npcDriverCharID` is who drives). When `passengerID` becomes the player's id, the client lets
  him get on by itself, with the camera and the buttons of this mission (`DungeonComponent.InChasingBattle` is dungeon 601601). Then
  `Vehicle.StartAutoPilot(way, level script)` drives them along the `MonsterAIPath` "路径-玩家", and `Vehicle.ChangeDoubleVehicleSpeed` says how fast.
- Each Pike has a way of its own ("路径-段2派克左1") and a `SpaceRadar` that says where the Sparrow is when it comes. Rider and Pike are a `Monster` and a
  `MonsterVehicle`, driven like the bots of the Sparrow races.
- The Shank follows the ways "路径-boss段1" and "路径-boss段3" (`Hosting_hostingData`: `pathID`, `storylineName`, `mode`, speeds). `Hosting_hostingAvtID`
  is the player: his client moves these enemies and says where they are (`Hosted.UpdatePosDir`, `Hosting.UploadCurveMotionData`).
- The film `iec_m6_chaseBattle` lets him shoot at the Shank of the level script ("原型-boss蒙太奇段"), which has to be there before.

From the video are the speed, the lines and the moments when the Shank is lost. Ours are how far it stays behind, which of the soldiers beside the way
come, and that he goes on from the start of that part of the way when he has died.

**What a video tells, and what it does not.** On the picture are the goals with their words, the moment when one follows the other, what somebody
says and when, the films, who comes, and the bar of a boss with what happens at which share of it. With the words one finds the real ids, so none
of the lines and goals is made up:

- *Goals and titles.* A text has a number, the murmur3 (32 bit, seed 0) of its name. The page takes the number as text (`"31334766"`) as well as the
  name, like the client's own tables do. So one looks for the words among the texts of the client.
- *Lines.* `Data.DialogFlowData.DialogData` has the names of all lines; those of the campaign are `camp_ch01_M3_01` and so on, by mission. The
  client loads a line (`Data.DialogFlowData.<name>`) when it is said. It has the speakers, the seconds and the names of the texts.
- *Places.* The level script has them. `guidePos` of an area (`LandmineByVolume`) is where the mark of the goal was while the player stood in it.

Not on the picture: how many enemies a group has (counted, as far as one sees them, so that the sum fits `DungeonMonstersData`), which group of the
level script it was (told by its name and place), at which spot exactly a goal was reached, and what the player did not see. The levels and the
damage are those of our rules. Those who fight at the player's side stand there, but do not fight.

The video is from September 2025, and a few texts have changed since. Then the client's text of today stands there: "Check up on the guerrilla."
instead of "Check on the wounded guerrilla.".

**Surrounded, from a recording of the traffic** of one run (Season 7):

- The Prime Servitor is protected at 60 % of his health until one support Servitor is dead, and at 30 % until three are ("7-BOSS伴生魔眼1" to "3").
  It ends in the moment the last of them dies, while a Wretch is still alive: only the Servitors count (`keeper`), not the Dregs that come with the first.
  The bar in the video had looked like 78 % and 42 %. When the others come to help him is ours.
- Sixteen `TripMine` are there from when he goes to the bridge. `rescue.MINES` has them by key, because many have the same name, with the length of each
  beam (from `infaredEndpoint`). The live server gives them a `delayExplodeTime` of 0.5; ours is that of the strike, 0.3. Fourteen explosions
  (`BuffAreaMachine` "M3baozhadian") on the way are not built.
- The Vandal beside the first Captain, that in front of the station and that of the first Skiff there are elite ones, and two Servitors come with the last Captain.
- The line `camp_ch01_M3_05` is heard right before `06`.

`tools/test_live_missions.py` checks it without the game. It was also played in the game from the first film to the return to Haven, by teleport from place to
place, with most enemies killed from the server and the player healed by it. Seen there: the mines and their beams at the round gate, under the bridge
and at the door after it, which go off when one walks into the beam (one costs about half of health and shield) or shoots at the mine; the way
through all three on foot; the Solar shield of the elite Vandals and the Servitors; the boss who flees at 60 % and is protected twice. Not tried: a fight
won with weapons alone, how hard it is, and two players. Who runs straight through the door sets off three mines; by the damage counted, that leaves hardly any health.

Still missing in these missions:

- The weapon that Wolf finds on the Ketch, and the electric fences and energy barriers there.
- The 90 seconds to get out of the factory.
- In the ride of Trespassers: the Skiffs, the mines in the tunnel and the hint to interrupt the Shank.
- The tank that shoots at the player before the last fight of Mine Rescue.
- The part of Desperado in which one flies past the guards as Wolf's Ghost.
- The armor of a Sentinel that Wolf has in the last fight of Armageddon.
- Those who walk ahead of him, and the small films within the game (`cj_...`).
