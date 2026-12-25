# Shifting Gates

`server/trove.py`. Activities > Season, 7000103 (and 7000101 for high ranks), dungeon 490101. In the client it is "Trove", `gameplayType` 20.

Six fireteams of three collect Data for eight minutes. **Here is one player and nobody else**, so he plays against the clock.

## A match

1. He begins at the bottom of the tower. In his first match the client shows Donovan's film (`iec_trove02_intro`) by itself.
2. The lift takes him to the top. 30 seconds after the beginning (and the film) the six gates there open. Each leads into another sector.
3. Enemies leave Data. He picks it up, not more than 100, and stores all of it at a Transmission Terminal.
4. Two gates in each sector lead to the other two. They go only one way, and the level script says where in their names, "A1(→B1)".
5. When he dies he loses up to 25 pieces, which lie there for 30 seconds.
6. In the last 90 seconds everything leaves twice as much, and he can carry 200.
7. When the time is over what he still carries does not count. He is on top of the tower, the page with the result comes, and there is a chest.

## Where it comes from

There is no recording of a match.

| What | From |
|---|---|
| the rules above | the game's own tutorial (`GuideContent` 10055 to 10058, 40068, 40098), and `ConstData`: `TROVE_READY_TIME`, `TROVE_PLAY_TIME`, `TROVE_STAGE_DISPLAY_TIME`, `TROVE_AVATAR_DEATH_DROP_COUNT` |
| where everything stands: the tower, gates, terminals, groups of enemies, the points where one comes back to life | level scripts `S2_New_Trove`, `S2_Born_Trove`, `S2_Trove_monster` |
| what an enemy leaves: 1, an elite 5 | `S2_Trove_monster`: they have the reward `Battle_52`, one piece of Data, once or five times |
| pieces of 1, 4 and 10 | `ItemData` 9200007, 9200017 and 9200010, and buff 1718 (`BuffInfo`, `InitialStackNum`) |
| which enemies there are | the examples in `S2_Trove_monster`, by race |
| how many come, how many at the same time, when a group is there again, which race is in which sector | ours |
| High-Value Targets: who and where | `S2_Trove_monster`. One at a time, a minute between two, and 20 pieces are ours |
| which gate of the tower leads where | ours |

`S2_Trove_monster` and the contracts (`S2_Trove_area_1` to `3`) are in no list of the client's tables, so the server names them itself for
`DRGATE_LEVELS` (`tools/gamedata.py`). Whoever made the files before needs them once more: without them the activity does not open.

## What the client wants

| | |
|---|---|
| `matchData.avatarData` | `troveRank`, or the loading screen stops for good. `gameplayEvent`: a number of `TroveGameplayEventData`. Without it the film never ends for the client, and the page with the result cannot be closed |
| `TroveDataEntity.startTime`, `endTime`, `doubleTime` | the clock; until when everything counts twice |
| `TroveDataEntity.troveScore` | `{camp: {campID, teamScore, preScore, ranking, blueprints}}`. `preScore` is what he carries |
| `TroveDataEntity.showIcons` | what the map shows: keys of `Ets2Data/TroveMapIconData` |
| `Trove_areaFlag` of the player | 1 Arcology, 2 Ice Field, 3 Aeronautic Campus: opens the list on the left |
| `camp` of the player | 101, the first of `ActivityRuleData.teamCamp`. After the match it is 2 again |
| buff 1718 | its stacks are the Data that he carries |
| `SpaceDrop.PickSceneDrops([ids])` | he has walked over Data (other things on the ground come with `PickDrops`). The answer is `PickSceneDropSuccess(id)` |
| `Interact.OnInteractEnd(1015)` | he has used a terminal |
| `Dungeon.Succeed` | `campRanking`, and 4009 in `avatarInfo`: the Data that he has stored |

The event of our matches is 5, "Ammo Emissary": High-Value Targets come and leave heavy ammunition. That there is less of it elsewhere is not done. The client's own list of the events (`TroveRandomTipsUI.ShowTip`) reports an error of its
own at the end of its turning; the card with the event comes all the same.

## Not there yet

- The other fireteams, and so the ranking: he is always first, and has no rank of a season.
- Contracts, detectors and drills.
- The Shifting Shrines with their Prime Anomaly, and the Data Nucleus.
- The events: Counterattack, Restricted Submission, Plasma Trap and the others.
- Light Cones, weekly challenges, Translation Credits, and the better rewards for more Data (`trove_lv_1` and so on).
- The tutorial (7000102, dungeon 490100).
