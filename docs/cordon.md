# Operation Cordon

`server/cordon.py`, and `server/strikes.py` for the run itself. In the client it is `RealmStrike`, `gameplayType` 42. Two towers of stages:
Diffusion (1), ten stages and then more without an end (all like stage 11 of the table), and Containment (2), ten stages. A cycle is two weeks.

### Brute Walker

Containment 301108 and strike 300902 share the Strike7new layout. Its group placements have no monster list in this build.
The local course fills unrecorded groups with regular enemies from the earlier Strike7 roster (300901), subtracting enemies
already placed. The three ghosts, shielded knights and Virlashin come from the new layout. The course visits the right
wing of L3 first and transfers to the separate boss area. Wave sizes, order and the final fight are approximations.
This does not implement Vile Trap.

| Table | |
|---|---|
| `ScheduleMultipleData["201007"]` | when the cycles are; `timeID` is the cycle |
| `RealmStrikePeriodData[cycle][tower]` | the map (`ID`, a dungeon), what a run is worth (`PreTotalScore`), the scores for B, A and S by stage, and `TimePenalty` |
| `RealmStrikeLevelData[tower][stage]` | difficulty, stars, first reward, how many modifiers one has to take |
| `RealmStrikeDiffcultyData` | the activity of a difficulty (`gameplayID`), its share of the score, the least Power |
| `RealmStrikePassUnlockData` | how many more stages a score opens (`normal`) |
| `RealmStrikeStarRewardData`, `RealmStrikeAffixGroupData`, `PrestigeModifierData` | rewards for stars, the modifiers of a cycle, and what each adds to the score |

The maps are those of strikes, and most have level scripts of their own (`301201` to `301207`, `301108`). `missions.py` works out the way
through them as for strikes.

## Properties and calls

Component `RealmStrike`. Without `isUnlock` a tap on the card does nothing but show a tip.

- `periodID`, `seasonPosterFlag` and `periodPosterFlag` (what is shown at the first visit; then `RealmStrike.AfterShowPoster()`).
- `realmLevelData` `{tower: {unlockLevel, maxPassLevel, firstRewardData, rolePassLevel {role: stage}, roleStarLevel {role: stage}}}`.
- `maxStarNum`, `starRewardData`. For the stars two characters count in each tower, and none of them in both.
- `affixGroupData` `{tower: {challengeAffixs, decAffixs, incAffixs}}`; `SetAffix(tower, kind, modifiers)`.
- `ReceiveFirstReward(tower, stages)`, `ReceiveStarReward(stars)`.
- `Gameplay.RealmStrikeSetGamePlay(tower, stage, activity, matching, _)` starts it. LAUNCH takes the player's own modifiers. With START MATCHING
  he votes for one of two presets, and `Match.ConfirmOperate(True, gear)` says which: 1 `sConf`, 2 `aConf`. The window before a run shows the two
  presets when `Match_isMatchStart` is 1, else the modifiers of the leader (`Match_confirmDict`: `is_leader`, `realmLevel`, `realmAffixGroup`).

## A run

The entity is `DungeonStrikeDataEntity` with `realmLevel` `{player: stage}`, `realmChallengeAffixs`, `realmDecAffixs`, `realmIncAffixs`
`{player: modifiers}` and `nodeScore`. `Dungeon.SetGameTime(time)` puts the score and the clock on the screen. At the end
`Dungeon.Succeed` or, with a C, `Dungeon.Failed`; the client then shows what the score was worth by itself. For that it needs `nodeScore` and
`isFinish` before, and `Gameplay_gameplayID` must still be that of the run.

The client knows what a whole run is worth: `PreTotalScore` x the share of the difficulty x the modifiers (the sum of their `scoreRatio`, at
least 1). With the preset S that is exactly the score for an S. When the time is over (`TimePenalty`: from so many seconds on, so much), the
score falls.

## Personal bests

Each tower saves its best passing score and the character who earned it under `best`, keyed by stage number as text.
A tie keeps the earlier clear. Records follow the existing two-week cycle reset. Older saves start recording on the
next clear because past scores cannot be inferred from grades. These are server records only. The ranking request
and display still need verification.

The normal `tools/gamedata.py` collection requests `RankData`, `RankTypeData` and `RankTitleData` for checking
ranking categories and titles against the installed version. Saving a score works even when these tables are absent.

## Combat modifiers

The percentages below come from the client descriptions linked by `PrestigeModifierData.desc`. The generic
`GameplayModifierData.params` values disagree for 1101, 1102 and 1113. We follow what the player sees in Cordon.
Only the challenge slots available at the current stage count.

| Modifier | Effect |
|---|---|
| 1101 Hyperfunction | A living enemy moves 30% faster below half HP. Its normal walk or run speed stays unchanged for posture checks. |
| 1104 Hardened Coating | A hit is capped at 5% of the target's maximum HP. |
| 1111 and 1112 AoE Resistance | Weapon explosions lose 30% or 60% of their damage. |

Our choices are to take the stronger resistance if both are selected, then cap the hit after weapon bonuses
and before shields. A shield burst is a separate effect. Scripted kills without hit data still work.
Only weapon explosions carry the blast flag. Area abilities still need classification.
`python -I tools/test_cordon_bests.py` checks the thresholds and stage limits.
`python -I tools/test_rampage.py` checks movement and the speed sent to the client.

## What is ours, and not there yet

- How the score grows: with each enemy, all worth the same. The penalty is taken each second.
- A stage with a B or better opens the next one, and `normal` more. What `cross` and `crossNeedLevel` do is not known yet.
- Each tower opens through `periodSettleLevel` of the highest stage cleared in the preceding cycle.
  Diffusion uses the stage 11 row for higher clears. If the saved season changed, use `seasonSettleLevel`.
  We assume older saves belong to the same season. A missed cycle starts at one. Only the unlock carries
  over for stage access. Scores, cleared stages, stars and reward claims start fresh.
- The highest stage actually passed in either tower also counts toward the ten Season 7
  level goals and New Light target 30778. This separate best survives rotations within a
  season. A C grade or a carried unlock does not count. Older saves can use their current
  cleared stages, but earlier records already lost at reset cannot be reconstructed.
- Besides the modifiers above, enemies can have more health and hit harder (Synaptic Stimulation, Mutated Metabolism, Continuous Activation).
  All others only count for the score.
- The leaderboard, the history, the emblems, and saved presets.

## Starting one stage from Haven

The [solo launcher](activities.md) accepts an activity and stage, for example `1700103/6`
for Diffusion stage 6. The activity number alone starts the first stage of that difficulty.
Stage locks apply. Diffusion repeats the difficulty of 11 for higher unlocked stages.
The server uses the tower's saved modifiers. If their maximum score cannot reach B it uses
the usual S preset for this run only. It leaves the saved choices unchanged.

## When the run appears (#363)

The client reads the run's isFinish flag in RealmStrikeComponent._OnTeleportFinished.
Waiting for Space.OnTeleportDone to create the entity can leave that callback without a run.
Three ordinary strike entries in two recordings show DungeonStrikeDataEntity immediately after
OnTeleportIn and 4.7 to 5.9 seconds before MatchLoaded. These were not Cordon runs.

For a solo Cordon launch, send the entity when enter_dungeon has put the player in the new space.
Reuse it on arrival. The start time, movie, countdown and MatchLoaded still wait for arrival.
A local client run with tower 1 open through stage 6 and `1700103/6` reached map 3003,
reported MatchLoaded and received game time. Containment 1700201 in period 19 also reached
map 3602 and received the game clock. The local simulation ran the 21 listed stages in period
19 through their movement and combat steps. It skips real traversal and deals lethal damage.
Stage completion was tested in simulation only.
