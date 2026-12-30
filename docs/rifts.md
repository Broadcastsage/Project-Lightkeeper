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

Open: how one gets in, who is in a group (the names say "sniper", "elite", "head"), and what the points are for.

## Sieges

`LvCtrl_icefield_siege`, a level script of the ice lake (`100204`), has four points to come back at and two radars, and no enemies. Nothing else about
sieges was found. A recording or a video would help (#187).
