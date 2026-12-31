# The Triumphs, the Seals and their points

Ghost menu. `server/triumphs.py`, tested by `tools/test_triumphs.py`. Read from the scripts of the client (`AchievementComponent`, `AchievementTools`,
`AchieveRequest`) and its tables. **Not tried in the game yet.**

## Where it comes from

- `AchievementData`: the Triumphs. Each belongs to a Seal (`badgeID`) or to a career (`careerID`), and those of a career give points (`achiNum`).
- `TargetListenData`: the number of a Triumph is also that of its target: what it waits for, how often, and how to count it (`handleType`: `addOne` one
  more, `addVar` as many as there were, `cover` and `maxCover` the highest number). Some only count different ones (`deduplication`).
- `subTargets`: some consist of several targets, each with what it is worth. A target can be worth less than nothing: for "seven in a row" a win is 1 and
  a defeat -13. So these go up and down, and never below 0.
- `BadgeTypeData`: the Seals, with their title (`titleItem`), their season, whether they are over (`expired`), and the one that gilds them (`gildedBadge`).
- `CareerAchiNumReward`: what there is for so many points.

`tools/gamedata.py` makes these tables. A copy made before this page needs it once more; without them the page stays empty as before.

## What the client gets

| Property (`Achievement_…`) | What |
|---|---|
| `finishAchiData` | {Triumph: when it was finished} |
| `listenAchiData` | {Triumph: how far}, for those that are open |
| `needReceiveRewardAchi`, `needReceiveRewardAchiNum` | the Triumphs, and the points, whose reward waits |
| `careerAchiNum` | his points |
| `trackingAchis` | those that he follows |
| `finishBadgeData` | his Seals: a set of bits, sent after the arrival (`Achievement.BitsetAutoSyncFunc`) |

Calls: `ReceiveAchievementReward` (a list), `ReceiveAchiNumReward`, `TrackAchievement`, `GetSeasonBadgeFinishNum` (answer: `GetSeasonBadgeFinishNumCB`).

The Triumphs that gild a Seal begin once he has that Seal: before, the client does not show them.

## What is ours

- What can be read from what the player has done and owns counts from before too, as for the Handbook. Everything else counts from now on.
- One gets a Seal, and its title, with the last reward of its Triumphs. The client only says that the server decides it.
- Triumphs give their points when they are finished, not when their reward is claimed. The client adds up those of other players like that.
- The Seals of other seasons are closed, and so are the events that are over.
- He is alone in his team, and its best player.

## Chat

Target 18005 listens for `ChatClientSendMsg` 1,000 times without a channel filter.
Count an accepted send once for its author. A whisper echoed only to its author counts too,
so the progress display cannot reveal a block. Rejected sends and failed channel writes do not count.
Older messages are not backfilled because history is limited and public channels are temporary.

## Crota's End

The Enlightened reader at a completed altar gets the lantern credit. The player killing a Swordbearer
or a member of the Deathsinger choir gets the corresponding kill. The second winning sword breaks
the shield and gives its wielder the shield credit. Locally the finishing kill means the final blow
on Crota. Reaching half health or defeating the Oversoul does not count.

## Fishing

11306 counts the six different rod types in its subtargets. Worn-out rods keep their credit.
The first login with an older save includes rods still present. Rods already lost before the
upgrade cannot be reconstructed. Learning skill 8 gives 11307 even if the player resets later.

## Bulwark Ops

A paid upgrade to tower level four counts for 12905. Complete wave 15 in both the solo and squad
groups for 13003. Repeats of one group do not replace the other. Practice gives neither credit.
For 13004 the save needs one Bulwark level and all published tower types. This treats the two
subtargets as separate requirements. Closed seasonal Seals stay closed.

## What counts how

| Event | When | Where it comes from |
|---|---|---|
| `DieEvent` | he dies: the place, the skill and its element, whether he rides, and whether he fell or drowned (`deadLandmine`) | the server's own deaths. "FallDown", a hard landing, is not known: here nobody dies of that |
| `GamePlaySucceed` with `abyssLevel` | each level of The Expanse | ten for each tower below, as the client counts (`DCHelper.GetInfTowerLevel`). An older save counts for the level, not for its time or deaths |
| `LMTargetAchived` | a mission of the Legendary Campaign in time | that `index` 0 is gold and 1 silver, and that a gold run counts for both, is **a guess** |
| `WeaponMasterWork` | nothing of a weapon can be made better | `EquipUtils.IsMasterWeapon`: the highest gear level of the season, five stars, and three exotic mods at level 10 or, for an exotic weapon, its whole catalyst |
| `KillMonster` with `gunSery` | 1,000 kills with one weapon of a series (`WeaponData.gunFactorySery`) | counted from now on |
| `KillMonster` with `vehicleHit` | his Sparrow has run over an enemy | |
| `FinishFootBall` | the last goal of a tour (`gameType` 1) or a match (2, if he plays on a side) | `UConst.FootBallGameType` |
| `GetCard`, `BubbleFullExporation` | cards for the duels, without those that everybody has; areas explored completely | read from the save |

For an activity victory the server reports the crew still present, including the player.
For 160225 through 160227 we interpret `sameElementNum` as the number of *other* crew members
matching the player's element. A trio needs both teammates to match. Public events count
participants separately (see [public events](publicevents.md)).

## Not there yet

- An earlier count found sources for 369 of 587 Triumphs and all targets in 8 of 38 Seals (season 7).
  This predates public event and fireteam credit. Some activities still run solo only.
  Remaining gaps include friends, Crucible matches, destination renown, special activity feats (`CustomEnumTrigger`) and clans.
- The commendations at the end of an activity (`Dungeon.likeDict`).
- The Triumphs on the name card, but for the number of Seals and the points.
