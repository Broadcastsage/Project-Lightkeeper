# The prologue of a new player

What a new account goes through before and after creating its character, reconstructed from a
53-minute recording of the Android client (not committed) and matched against the game's own data
tables (`tools/tables.py`, output in `runtime/tables/`). Times are positions in that recording.
Quest titles are given in English as the client shows them; objectives are paraphrased.

This is the reference for what the emulator has to reproduce for a fresh account. By default
`server/gate.py` skips all of it (`DRGATE_PROLOGUE=1` starts it, see below): a new character goes straight into Haven, as
Wolf (`h308`) with the two starting weapons.

## Order of events

| Time | What happens | Notes |
|---|---|---|
| 0:00 | Narrated intro (The Speaker), skippable | Before any character exists |
| 1:40 | Choice of **body type** (1 or 2) and **voice** (1-3) for "Wolf" | Only these two choices here; the face comes later |
| 2:50 | Cutscene: a forest fight, then a library where the Ghost Zev revives the player | |
| 4:10 | **Primary quest start: "Resurrection" (Prologue)**. Follow Zev out of the library | Movement tutorial (virtual joystick) |
| 4:40 | Pick up a militia soldier's weapon; find a way out | First weapon: an auto rifle |
| 5:00 | **"Escape"**: defeat the Fallen (Dregs) | Reload tutorial |
| 6:00 | View of Haven; dialogue: the Fallen captain is Sabikis, the Patroller; the player is named Wolf | |
| 7:30 | Find a way out of the library | Double-jump tutorial |
| 9:00 | Defeat the Fallen blocking the way; leave the library | |
| 10:30 | **"The Old City"**: cross the urban district; take a grenade launcher | Power-weapon tutorial |
| 12:00 | Cross the concert hall | |
| 13:30 | Wait for Zev to examine a dead Lightbearer; Wolf takes a sword; defeat the incoming Fallen | The sword is the Relic |
| 15:00 | Head toward Haven | |
| 16:30 | Help the Haven militia; boss: **Fallen Walker** (legs, then its core) | |
| 18:00 | Cutscene: Radegast, commander of the Iron Lords, flies Wolf to Haven | Title card "Destiny Rising" |
| 19:30 | Loading screen "Haven"; Zev: "tidy up before you meet everyone" | |
| 20:30 | **Character customisation**: face, skin colour, hair style and colour, then body type and voice again | `CUSTOMIZE` screen |
| 22:30 | **Create character**: enter a name, START | This is where our emulator's flow begins |
| 23:00 | Haven loads; welcome cutscene (Kevarrh, Skorri, Radegast, Morgran, Bazinet) | Other players are visible from here on |
| 24:30 | **"The City of Light"**: go to the Traveler viewing platform and talk to Radegast | Dialogue with three choices |
| 27:00 | "New content preview" panel (Strike, Shifting Gates, new characters, Singularity) | Unlocks at chapters 1-2 and 2 |
| 27:30 | Go to the Armory and talk to Bazinet, the Gunsmith | |
| 29:30 | **Weapons screen** (`WEAPONS / Wolf`): replace the "Broken Type 301" auto rifle with **Cognitum Carbine** | Wolf's power goes from 500 to 1380 |
| 31:00 | Find Radegast at the city gate: take the sword to a Sentinel through the Old City sewers | |
| 32:30 | **Campaign screen, mission "Unsheathed"**: recommended power 6310, "you must use Wolf", fixed combatant level 1, LAUNCH | Rewards shown: Lumia Leaf 50, Cognitum Carbine, Team XP 1000, Glimmer 3000 |
| 34:30 | **"To the Giant Hammer"**: find the entrance to the sewage facility; **"Detour"** | Loading screen "Consuming Energy" first |
| 36:00 | **"Into the Sewage Facility"**: defeat the Fallen (a Servitor shields them); approach the Sentinel's piece | |
| 39:00 | The sword ignites; **"Underneath the Old City"**, **"Water Purification Plant"** | Tutorials: Wolf's Strike ability, Solar shields |
| 40:30 | Sabikis appears; defeat his minions | |
| 42:00 | Find a way to the Giant Hammer; resonate with it | |
| 43:30 | **"Almost There"**: stay close to Zev and defend him | |
| 45:00 | **"Take Hold of the Light"**: boss **Sabikis, the Patroller** | Super tutorial ("Wolf's Butchery") |
| 48:00 | Mission complete; **Items acquired**: Lumia Leaf 50, Cognitum Carbine 1, Team XP 1000, Glimmer 3000 | Then "Leave" |
| 48:30 | Back in Haven. **Primary quest start: "A Great Expedition" (Prologue)**: report to Radegast at the Archives | |
| 49:30 | Archives cutscene: the House of Devils, Jiangshi Metro; Kevarrh's skiff will take Wolf there | |
| 52:00 | **New chapter unlocked: Prologue "New Light"** (M.I.N.D., weapon, characters) | |
| 52:30 | Ghost menu → Handbook: Prologue "New Light", quests 0/2: complete "A Great Expedition"; equip a character with a gear level 5 weapon | Claiming gives Lumia Leaf 50, New Light XP 10, Glimmer 3200 |

## What the data tables say

- **Wolf is role `h308`** (reliquary 308). It is the only `RoleData` entry with `initRole` true, so
  it is the role a new account starts with, and the default of `gate.py` (`DRGATE_RELIQUARY`).
- Wolf starts with two broken weapons, as in the recording:
  - `aw01c02` (`energyType` 1, kinetic): the "Broken Type 301" auto rifle;
  - `aw13c02` (`energyType` 2, energy): a broken grenade launcher.

  The repaired versions are `aw01c01` and `aw13c01`. `hAvatarNpc` (reliquary 99999) has the same
  broken pair; it seems to be the stand-in used in cutscenes.
- **Main quests** (`TaskData`, `TaskGroupData`):
  - task group 72573866 "主线剧情/Prologue" holds tasks 10001 (`combatId` "M1") and 10002 (`combatId` "M2",
    after 10001);
  - task group 69140291 "主线剧情/Chapter1" holds 10002, 10153, 10154, 20501, 10155, 10156 and 10157;
  - task 10000 ("角色任务/Wolf/Prologue") is Wolf's own role quest.

  Task 10001 is the quest *after* the character is created ("The City of Light", 23:00 to 32:30):
  its steps are the viewing platform, a talk, the weapons screen, another talk, the city gate and a
  success in the mission `M2`. It is not the library mission.

## How the prologue starts

The server drives it, before the character has a name or a face:

1. The character list holds a character with `login_step` 10 (`UConst.AvatarLoginStep`: M1 10, M2 20,
   M2Done 29, Done 30). `LoginManager.OnUnDoneAvatarLogin` logs in with it at once.
2. The server creates the player with `AvatarLogin_step` 10 and `Dungeon_dgNo` 602201. The number has
   to be there from the start: as a later change, `QuickMsgComponent` fails because there is no space.
3. `OnTeleportIn` into space 6022 (`Story_Resurrection_v2`) with `{"dungeon": 602201}` as exData.
   A dungeon is a space plus that entry. The client then plays the `startVideoData` of the dungeon
   by itself: `starmap_open`, the narrated intro (a video, see `login_video.md`).
4. The client reports `Movie.PlayVideoOver("starmap_open")` and `AvatarLogin.OnM1VideoEnd()`. The
   server's answer is the property `AvatarLogin_isM1VideoEnd`: with it, the intro is not played again.
5. `OpenUIFromEts("CreateRoleFastUI", 0, {})` opens the body type and voice screen. Its arrow sends
   `AvatarLogin.SelectAvatarFeature(bodyType, voice, pronoun)` and `Apperance.OnUIClose`.
6. The player stands in the library.

The mission `M2` ("Unsheathed") is dungeon 601901 in space 6019, with the start movie
`iec_m2_intro_new`.

`DRGATE_PROLOGUE=1` does steps 1 to 6 for a new player (it needs `DungeonData` and `SpaceData` in
`runtime/tables`). To try it without touching your characters, set `DRGATE_DB` to a new file. It is off by
default because the mission cannot be finished yet. The order of steps 5 and 6 is ours: the
recording shows the choice before the library, and the emulator opens the screen once the map is loaded.
The ammunition also shows 0/0 there.

## Quests

- The server starts, updates and ends each step with component RPCs. For a start:
  `Task.StartTaskNodeFromServer(taskID, nodeID, data, isRecover, firstRun)`; nodeID is a str. The client
  answers with `Task.TryFinishTaskNode(taskID, nodeID, data)`.
- The steps of a quest are in `Universal.UData.TaskFlowData.taskData_<id>`: `StartNodeID`,
  `FinishNodeID` and `NodeData` (`Type`, `Param`, and the next nodes in `Output.__out__`). The client loads
  that module when the quest starts. `tools/livetable.py` prints it from the running game.
- The first node (`TaskActivate`) and the last one (`TaskFinishNode`) have no text. Sent to the client, the first
  fails with KeyError `style1_type`: the server has to pass over it.
- `DRGATE_CALLS`, a JSON list of `[method, args...]`, is sent to the player when it is in the place. In
  Haven, `[["Task.StartTaskNodeFromServer", 10001, "8qbP8B3QPgzgzCnMDp9cKD", {}, false, true]]`
  is accepted without errors, but the quest tracker stays empty. Probably the player's own quest data
  (`TaskProperties`) has to list the quest as accepted.

## Open questions for the emulator

- What drives the objectives inside the library. It is not a `TaskData` quest; the dungeon names the level
  script `Resurrection` (`startEvent`), and `StartEtsTaskNode` is the matching RPC.
- The names and format of the properties that hold the player's quests.
- How the "Unsheathed" mission is launched (the campaign screen, `combatId`, dungeon tables) and how
  the server grants its rewards ("Items acquired").
