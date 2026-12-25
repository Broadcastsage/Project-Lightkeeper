# The season (Ghost menu)

`server/season.py`. The page is that of the seasons from the fourth on; its component in the client is `SeasonS4`. What it shows is in the
client's tables: 383 quests for season 7, in ten phases and four kinds (Activeness, Challenges, Experience, Upgrades).

| Table | |
|---|---|
| `SeasonQuestDataS4` | the quests: `phaseID`, `questTypeID`, `questExp` (their points), `rewardID`, `targetID` |
| `TargetListenData` | what a quest waits for. Some consist of others (`subTargets`) |
| `SeasonQuestRewardDataS4` | what there is for so many points of a kind |
| `SeasonLevelDataS4` | the experience and the reward of each level |
| `SeasonPhaseDataS4` | what a phase needs before the next one, and from which day on |

## Quests

- The client works out the state of a quest from three properties: `SeasonS4_questListenTargets` (`{quest: how far it is}`),
  `SeasonS4_questFinishs` (its reward waits) and `SeasonS4_questGotRewards` (it has been claimed). It shows the quests of the phases so far.
- The points of a kind are `SeasonS4_activeScale`, `challengeScale`, `experienceScale` and `cultivateScale`. They come with the reward of a
  quest ("Seasonal Quest Progress"). `...ScaleRewards` are the claimed rewards for them.
- Calls: `SeasonS4.GetQuestReward(quests)`, `SeasonS4.GetAllQuestReward()` (CLAIM ALL), `SeasonS4.GetQuestScaleRewardBatch(kind, rewards)`.
  The answers `ReceiveQuestRewardBatch`, `ReceiveAllQuestReward` and `ReceiveQuestScaleRewardBatch` make the page show the new state.
- "Adventures" are the strikes, operations, raids and the Legendary Campaign (`gamePlayGroup` 1), "Casual activities" those of
  `SeasonCasualGamepalyData` (5), and fishing.

## Level

Season XP comes from the rewards of the quests (item class `seasonExpS4`), and team XP becomes Season XP at the highest team level, 120.

## Casual points

Races, fishing and the like give 10 points each, a few times a day (`SeasonCasualGamepalyData`: `addValue`, `maxValue`), up to 100 in a week.
`Season_casualDailyValue` `{gameplayType: points}`, `Season_casualValue`, `Season_casualReward`; `Season.GiveAllCasualReward()` claims.

## Phases

`SeasonS4_seasonPhase`. The next one needs a level of the season (`phaseUpPhaseLevel`) and a day: `phaseUpTimeMin` for who has reached a floor
of The Expanse, else `phaseUpTimeMax`. In the client the player does that step himself, on a page of its own. Nobody has seen the call of
that page, so our server goes on by itself, on the later day.

## The Battle Pass

`server/battlepass.py`. Two in a season: `BattlePassSeasonData` (`seasonID`), the second from `SeasonData.partTwoTime` on. Properties of the
component `Seasonpass`:

| Property | |
|---|---|
| `seasonID`, `posterShow` | the pass, and whether he has seen its poster; without this the page always begins with it (`Seasonpass.PosterShowed()`) |
| `exp`, `level` | all his XP; the client works out the level itself, a hundred XP for each |
| `targetData` `{quest: n}` | how far a quest is (`BattlePassTaskData`, `TargetListenData`) |
| `taskData` `{quest: n}` | how often its reward can be claimed; -1: it has been, for good |
| `weekTaskRecived` `{quest: n}` | how often a weekly quest was claimed this week: they begin anew each time |
| `weekExp`, `weekExpLimit` | the XP from weekly quests, and its limit. The XP of the act's quests is another item, without one (`weekLimit` 0) |
| `freeReward`, `advReward` | the levels whose reward waits for him, in the free and in the premium row (`BattlePassRewardData`) |
| `fullLvRewardCounts` | the chests for levels above 50 (`seasonChestRewards`) |
| `advState` | 0: no premium pass |

`Seasonpass.ReceiveAllTaskReward(type)` claims all quests of a type (0: of the act, 1: weekly), `ReceiveRewardAll()` the levels,
`ReceiveFullReward()` the chests. `BuyLevel` and the premium pass are not there: they were sold for money.

The limit is ours: 1200 for each week of the act so far. The only one that we know, 10800, is from a recording in the ninth week of an act.
That the free row has chests above level 50 is from the tables; the rules in the game speak of them only for the premium pass.

## What is ours, and not there yet

- What has to happen so many times is counted from the beginning of the season on, for the quests of later phases too.
- A day of the season is one on which the player logs in.
- Quests that need something the server does not have stay open: The Expanse, Emanare, Harmonic Resonance, Operation Cordon, Singularity,
  the card game. The same goes for the quests of the Battle Pass (Iron Bar, Shifting Gates, daily commissions, Adept difficulty).
- The weekly cap of the team XP.
