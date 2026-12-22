# The prologue of a new player

What a new account goes through before and after creating its character, reconstructed from a
53-minute recording of the Android client (not committed) and matched against the game's own data
tables (`tools/tables.py`, output in `runtime/tables/`). Times are positions in that recording.
Quest titles are given in English as the client shows them; objectives are paraphrased.

This is the reference for what the emulator has to reproduce for a fresh account. Today
`server/gate.py` skips all of it: a new character goes straight into Haven, as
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

  Which quest title belongs to which task id is still open. The titles are ids of the localisation
  files, which no tool reads yet. A likely match: 10001 is the Resurrection → Sabikis line, and
  10002 is "A Great Expedition".

## Open questions for the emulator

- How the client starts the pre-creation part (intro, body type and voice, the library mission).
  It may be a local flow, or one the server drives before `CreateRole`.
- Which RPCs start and complete a quest step, and which property holds quest state.
- How the "Unsheathed" mission is launched (the campaign screen, `combatId`, dungeon tables) and how
  the server grants its rewards ("Items acquired").
