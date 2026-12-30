# The exploration of the destinations

The map shows how much of an area has been explored, with a reward at 80, 180 and 300 points. The emulator counts area quests, photographed sights and opened chests, including those revealed by supported puzzles. The client methods in `DestinationComponent` and `ExplorationModel` describe the display and claims.
The counts below come from the local tables used for testing.

## The points

- `ExplorationEntryData`: what there is to find in an area (`bubbleID`), and how many of it (`totalNum`). `ExplorationEntryTypeData`: what each one is
  worth (`exploreValue`). In all nine areas the sum is exactly `BubbleExplorationData.maxValue`: 300, or 380 in two areas of the Red Sea Rift.
- `BubbleExplorationData.levelCfg`: the three rewards. All 27 are in the `RewardDetail` of season 7.
- `explorationID` of a row says which entry it counts for:

| `Ets2Data/` | What |
|---|---|
| `DestTreasureBoxData` | chests, also the ones that a puzzle leaves |
| `DestViewPointData` | sights, of which one takes a photo |
| `DestGamePlayData` | the puzzles |
| `DestInteractExplorationData` | who gives the 46 quests of the areas (races, camps and so on), in Jiangshi and the Red Sea Rift |

## What the client expects

- Property `Destination_exploreRecord`: {area: {`finishedEntries`: {entry: how many}, `rewardRecord`: the rewards that he has}}. The client works out
  the points itself. The client tests membership of the point threshold in `rewardRecord`
  (`ExplorationModel.GetBubbleProgressRewardState`). We send a list of those thresholds and `value` for the total points. `Destination.viewPointRecord` is a bit set of the sights.
- `Destination.ReceiveExplorationStageReward(area, points)`: he takes one of the three rewards.
- `Destination.OnViewPointPhotoStart`, `…Success`, `…Cancel`, `…Close` (sight).

## Area quests

On arrival, only markers in the current space's scripts are eligible. The table key `onlyKey` joins the script name and
the entity key with an underscore. All 46 markers matched an `InteractExplorationEntity` in the tested files.
The generic Interact button (99) is our choice. The client calls the end of the interaction after confirmation.
Active and completed tasks do not get a marker. Leaving a space clears its markers and pending photo immediately,
so delayed callbacks cannot accept a task or finish a photo while the next map loads.

The client takes the look of a marker from its own level script, by `belongEtsName` and `entityKey`
(`ClientEntity.InitPureClientProperty`), so the server does not have to send it: the marker of a sparrow race, whose
model is the empty `s3127`, glows without it.

**A client error that only the fast test script has caused so far.** Seen: while the client clears the area for a transfer,
the effect with which a marker disappears (`customDestroyEffect`, `e19186`) fails in `ClientEntity._PlayCustomEff`, because
the marker has no `translation`. Each later `TaskSuccess` then reports that a marker has no `explorationID`. No step got stuck.
Suspected, not shown: the marker had no body yet or any more, and stays behind half destroyed. Ten departures, 0.2 to 12 s
after the markers were made, did not reproduce it: five with the original code, five with a change that left the effect out.

On login and completion, `server/exploration.py` counts completed task IDs in `questsDone`, capped by each entry's
`totalNum`. Old saves get the same credit. The six areas with tasks yield 60, 70, 80, 80, 80 and 90 points.
A player can therefore claim the first reward in four areas from quests alone. The server looks up the reward
in `levelCfg` and saves the claimed thresholds in `areaRewards` with the inventory change. An empty payout leaves the threshold available for retry.

## Sights

`DestinationViewPoint.OnEventSendServerInteractEnd` starts the camera. The client sends
`Destination.OnViewPointPhotoStart` and reports success, cancellation or closure by viewPointID. Count only
a success for a picture started in the current space. Persist the distinct IDs in `sights`, sync the bits of
`viewPointRecord` on login and success, and leave the marker until the camera UI closes.

The local levels supplied 24 of 38 exploration sights, four in each of the six areas above. Those four
pictures add 40 points per area, enough to reach the first reward with the area quests in all six.
The other 14 are in Ceres, whose corresponding scripts were missing in the test setup.

Run `python -I tools/test_exploration.py` with tables and levels from `tools/gamedata.py`. The checks simulate
interaction, picture callbacks, progress and reward claims. Marker appearance, camera controls, confirmation and reward display still need in-game checks.

## What is missing

The tests take all 46 area quests from acceptance through completion, photograph 24 sights and open
48 standalone and 78 puzzle chests. Each quest runs on a fresh simulated player. The tests supply
movement, timer callbacks, enemy deaths and client reports, then combine the completion records.
They omit travel, quest payouts and unrelated quest triggers.
This reaches the table maximum in all six tested areas, 300 points in each Jiangshi area and 380, 380 and 300
in the Red Sea Rift. A full client playthrough remains unverified. A Jiangshi Metro client test opened chest
1598 and recorded the ID once in a temporary save.

Missing level scripts omit their markers, including the remaining Ceres chests and sights in the tested files.
The separate offline chests in `OfflineTreasureBoxData` do not count.

## Separating treasure boxes from puzzle rewards

Of 163 boxes with an exploration entry in the tested tables, 89 have `recordType` 2 and their `onlyKey` occurs
as a puzzle's `boxOnlyKey`. Spawning all 163 on arrival would let the player bypass those puzzles.
The remaining 74 have `recordType` 5. The available level scripts account for 48 of those, eight per area in
Jiangshi and the Red Sea Rift. Their `treasureKey` selects a `SceneTreasureBox` and `bindPatternKey` points to
a `SceneModelEffect`. Each is worth ten points. With quests and sights these reach at least 180 in all six areas.

The server offers a box only if its script is active, its entity is present and it has no puzzle link.
The Open interaction (61, as in Front Lines) records the treasure ID in `areaChests`, disables the prompt and updates
the area total. Opened boxes stay gone on the next visit, including after a save reload. Travel clears pending
interactions. The associated pattern effects are not reproduced.

The 48 boxes have empty `rewardList` in the destination table. In the levels, 40 have a numeric `rewardID`
that does not directly match `RewardDetail`, and eight have none. The entry itself has a reward list, but
when it is paid still needs confirmation. Do not infer a per-box payout from the area threshold rewards.

## Jiangshi shooting puzzles

The three Jiangshi puzzle scripts place 30 shooting areas. Each controller shares a parent with five to eight
`TrackBall` targets and its own `SceneTreasureBox`. The quest and box tables must link to the same exploration
entry. On three Icefield boxes the box's area differs from the puzzle and entry, so use the latter for progress.

Shoot the visible target, then look for the next one. The local solo sequence uses the number at the end of
each target's name. The positions come from the script, including one with only a translation. All targets
use the Training Ground's stationary model. The original timing, movement and colour rules remain unknown.
One hit advances one step. Only the last hit reveals the linked chest. Open it for ten exploration points.
Leaving before opening resets that sequence. Once opened, the treasure stays recorded across visits and reloads.

## Anglerfish

The 18 Red Sea Rift chases (types 12 and 13) use the fish model from each level's NPC and its single
MonsterAIPath. Approach the fish and follow it to the end. The server uses the quest tracker mechanism
for both types with an eight metre activation distance and speed of five metres per second, both guesses.
The client's `FinishCurveMotionPath` reveals that route's chest. Open it to record ten points. Leaving
before opening resets the chase. The puzzle determines the area for credit where the box says otherwise.

## Dispel Mist

The twelve Red Sea Rift levels of type 20 each have one vision device and four genuine targets,
labelled either `1-real` and so on or `Real1` and so on. Shoot the device to reveal those four.
Shoot all four in any order for the chest. Opening it records ten points. The device and targets
use stationary Training Ground models. This version omits the decoys and keeps the targets visible
until hit or departure. The original vision buff and its timing remain unverified.

## Alignment

Stand beyond either end of the four symbols, line them up and shoot the stationary target.
All twelve type 19 levels have a destructible at one of the four effects. The server places
the symbols explicitly, as the native puzzle alone showed no visible effects on a test visit.
It checks whether the player's estimated eye position is within four metres of the line through
the outermost symbols. Both the tolerance and the 1.5 m eye height are local choices.
The original introduction and movement sequence are missing.

## Cabal container panels

Six switch panels use the dimensions and starting states of their `PuzzleSwitchGroup`.
Shoot a target to toggle it and its immediate horizontal and vertical neighbours. Each target turns a quarter
turn when toggled. Make all of them face the same way for the chest. Either direction works. Shooting the same cell twice undoes the move.
The rule, the spacing and the two orientations of the targets are local choices. The original
button models, reset control and animation are missing. Test solutions require two or three shots.

## New Region Unlocked

The map shows it for a destination whose fog can go, until the client has said `Destination.DestFogUnlock(destination)` and finds the number in the list
`Destination_destFogFlag`. The server keeps it (`exploration.lift_fog`). Without it, the message came each time that one opened the map.

## The enemies of the Red Sea Rift

In Jiangshi the numbers in the names of the groups are the waves of a fight, and only the first one stands there. In the Red Sea Rift they are places, up to
110 m from each other ("钻井1-1", "钻井4-1"): a group more than 20 m (`enemies.APART`) from the others of its fight stands there, too. That makes 76 groups
in the three maps, not 53.
