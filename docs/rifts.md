# Rifts and sieges

Solo combat routes for Rifts are available when the local tables and levels support them ([activities](activities.md)). Sieges remain unconfirmed.

## Rifts

Two dungeons have the data entity `DungeonRiftDataEntity` (`Addons/DungeonRift`). Client 1.4.64158322 lacked activity rows for them. The later local tables have eight type 50 activities for these two maps.
The server uses the mission planner for the combat route. It does not simulate the special scoring, trader or extraction mechanics.

| Dungeon | Map | Level script | What is in it |
|---|---|---|---|
| `301401` | 6006 | `VexStars` | 423 things: 99 groups of enemies, crystals of an element, electric nets, chests, a boss (`Vex_Stars_Vex_CoreMind_Boss`) and its doubles, a trader |
| `301301` | 6066 | `StationExplore` | 300 things: 82 groups of enemies (Hive), a hall, a store, a lab, a hangar and a part in space, three places to capture, 28 chests, locks with keys, and a plane to leave with |

Prepare now requests the level scripts referenced by the activity rows. The client loads one when an entity names it in `belongEtsName` (`Enemies.load_level`), and
`tools/livetable.py --levels` saves it.

The data entity has `section`, `collect`, `runScore`, `exploreScore`, `bossScore`, `wipeOutCnt` and `wipeOutLimit`, `reviveTime`, `gameStartTime` and
`gameEndTime`. The stages are in `RiftSectionData`, which our dumps do not have. The conversations `game_Rift_VexStars_D1_intro` and others are in
`DialogData`.

### Solo routes

Use 4500101 through 4500104 for Vex Stars and 4500201 through 4500204 for Station Explore.
When the dungeon has no roster, `server/rifts.py` uses each map's own enemy family for empty spawn groups.
Recorded groups take priority. Named sniper, elite and leader points get specialists. Most other groups get a pair.
These choices and the order within each section are approximations. The local Prepare run did not find RiftSectionData.

Station runs from the entrance through the hall, warehouse, hangar and space section. Out-of-combat replacements
and repeated refreshes are omitted. Vex Stars visits the five main rooms and two isolated rooms before the arena.
The two clones come before the Core Mind. Return points carry the player across gates and platform gaps.
The combat route ends on the last fight. It does not award a Rift score or simulate extraction.

`tools/test_activity_routes.py` checks the groups, transfers, final boss and simulated clears. The simulation
moves directly to markers and uses lethal hits. Actual travel and enemy balance still need a playthrough.

## Sieges

`LvCtrl_icefield_siege`, a level script of the ice lake (`100204`), has four points to come back at and two radars, and no enemies. Nothing else about
sieges was found. A recording or a video would help (#187).
