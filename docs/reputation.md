# The reputation of the destinations

Mu Ying (Jiangshi) and Shira (Red Sea Rift) > Your Reputation. `server/reputation.py`, tested by `tools/test_reputation.py`. Read from the scripts of the
client (`PrestigeComponent`, `RenownTools`, `RenownManager`) and its tables. The game calls it reputation, its scripts prestige or renown.
**In the game** (29 December 2026): "Your Reputation" at Mu Ying, the reward of rank 2 claimed with a real press, rank 20, "Honor Chest acquired. Claim it
from Mu Ying", two Honor Chests claimed with one real press, and the Triumphs for ranks 10 and 20. A script gave the points and opened the panel.

## Where it comes from

- `PrestigeData`: the two destinations with their items, the points a day (`dailyLimit`, 800), and the box after the last level (`honorBoxValue`, 500).
- `PrestigeLevelData`: 20 levels, the points for each (`itemNum`, all of them together: 70 for the second, 8,385 for the last) and its reward.
- The points are items in the rewards of a destination (class `prestige`): 2600001 for Jiangshi, 2600003 for the Red Sea Rift. There is one more, 2600005,
  in the rewards of a third destination, which has no levels.

A commission brings 70 and a public event 20 or, a heroic one, 25. The Front Lines are the "flash events" of the tables (`FlashEventData`, with the
icon `Frontline_Icon`): 5 for each of the small ones and 35 for the chest of the boss after them. A camp of enemies and a patrol bring 15. That is what two
guides say too: 70 for a commission, about 25 for a public event and 35 for a Front Line. Our server has neither public events nor Front Lines yet.
<https://gamingonphone.com/guides/destiny-rising-reputation-guide-and-tips> (29 September 2025) and
<https://www.mumuplayer.com/blog/destiny-rising-reputation-level-up-guide.html> (12 March 2026).

`tools/gamedata.py` makes the two tables. A copy made before this page needs it once more; without them everything is as before.

## What the client gets

`Prestige_prestigeData`: {destination: record}.

| Field | What |
|---|---|
| `destId`, `level`, `value` | the destination, the level (from 1) and all the points |
| `levelRewardData` | {"1002_3": 0 the reward waits, 1 claimed}, only for the levels that he has reached |
| `honorBoxSchedule` | the points after the last level; there is a box for every 500 |
| `unlockTime` | since when the destination is open for him |

Calls: `Prestige.ReceiveLevelReward(destination, level)`, `Prestige.ReceiveHonorBoxReward(destination)`.

Quests, goals of the Handbook and Triumphs wait for a level (`PrestigeLevelChange`), and so do some things that open (`prestigeInfo` in
`UnlockConditionData`).

In the first days after `unlockTime` there is a highest level for each day (`PrestigeDayLimitData`, `RenownTools.GetPrestigeLvlDayLimit`): at that level
the panel says "Daily Rank Cap Reached". The client only loads the table with the panel, so we do not have it, and which levels those are is not
known. Without a cap there must be no such message, so everybody gets the day when the game came out.

The level has to come before the points: with the points the client draws an open panel again.

## What is ours

- No highest level for the first days (above).

- Points count from now on. What somebody has done before is not made up for: the server did not write down which rewards had some.
- The 800 points a day are a limit only with `DRGATE_LIMITS=1`, like the others (docs/strikes.md). Whether they are counted for each destination or
  for both is not known: here for each.
- That points only go towards boxes after the last level. One press brings all the boxes that wait: the client sends no number.
- The panel says "Chests Claimed: 0" for good: the name of that field is not known yet.
