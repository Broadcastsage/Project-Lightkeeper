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
that page, so the server advances automatically when both the date and level requirements are met.

The twenty `EndlessTowerLevelUp` challenges use the best cleared floor across the four character rows.
The earlier date uses the same record and the phase's `phaseUpTowerLayer`. These checks use the saved
room number plus ten floors per preceding tower, as for Triumphs. Rows do not add together. Direct starts
outside those rows have no height. The event targets 34121 through 34124 link this signal to
`ActivityPanel_PVE_DC_Abyss` in the local tables.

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
| `fullLvRewardCounts`, `fullLvAdvRewardCounts` | the chests for levels above 50, free (`seasonChestRewards`) and premium (`advSeasonChestRewards`) |
| `advState` | `UConst.BattlePassState`: 0 no premium pass, 1 premium, 2 premium Plus |
| `advUnlockShow` | whether the premium row has been shown opening (`Seasonpass.SetAdvUnlockShow()`) |
| `shopUnlockState` | the last pass whose "unlocked" screen he has seen (`Seasonpass.SetShopUnlockState(state)`); as long as it is behind `advState` the screen comes back each time that the page opens, and he cannot leave it |

`Seasonpass.ReceiveAllTaskReward(type)` claims all quests of a type (0: of the act, 1: weekly), `ReceiveRewardAll()` the levels,
`ReceiveFullReward()` the chests. `BuyLevel(n)` (BUY RANK) gives n levels, up to level 50. It was never sold for money: a level
costs 100 Lumia Leaves in the client's own table (`CostData`, `bp_level_up`). That its XP does not count for the weekly limit is ours.

The limit is ours: 1200 for each week of the act so far. The only one that we know, 10800, is from a recording in the ninth week of an act.
That the free row has chests above level 50 is from the tables; the rules in the game speak of them only for the premium pass.

### The passes of earlier acts

Everything on the page follows `Seasonpass.seasonID`: name, picture, levels and rewards. The client's tables have 14 passes (seasons 1 to 7), each
with 50 levels, and it opens the old ones too (tried in the game: 1, 5 and 9 on the normal page). Passes 1 to 8 have a weapon of their own at
level 10; 9 to 14 share one item there (`RewardDetail`). `BattlePassTaskData` has quests only for pass 14.

That a player can go back to an old pass is ours (`BattlePass.choose`). Without that he has the pass of these weeks, as on live. Rules:

- Only passes that have begun can be chosen (`passes`).
- Each pass keeps its XP, claimed rewards, premium pass, chests and poster: the open one in `avatar["pass"]`, the others in `avatar["passes"]`.
- The quests and the weekly limit belong to the act and are the same for all passes. Their XP goes once, to the pass that is open when it is claimed.
- When an act begins, who has the pass of the weeks goes on with the new one, and the last one is kept. Who has an older one open stays in it.
- What the quests of the season and the triumphs count (`BPLevelUp`) is the level in the pass of these weeks, whichever is open.

He switches with three buttons at the top left of the page: the pass before, which one is open (a tap goes back to that of these weeks), the
next one. The middle one says "SEASON 5 - PASS 1": `seasonID`, and its place among the passes of that season. They are ours. `server/client/passes.py` runs inside the client, like the emotes (docs/custom_emotes.md), and adds them to
`BattlePassHomepageUI`: copies of BUY RANK, wrapped in the client's own type (`WrapperNode`, with the `_uiFile` of the original, or `ComUIButtonBase`
fails). A tap says `Recharge.CheckRechargeValid("lightkeeper passes", {"turn": -1, 0 or 1})`; the server answers with the properties of the other pass.
The page follows `EventSeasonIDChanged` by itself, except for its background, which is drawn anew here. Without `runtime/opmap.json` there are no buttons.
Tried in the game with real taps: 13, 12, 1 to 6 and back.

The layout of the page only holds the backgrounds `PanelMove03A`, `03B` and `04A`. The table also names `01A`, `01B` and `02A` for passes 1 to 4, but
they were taken out, and the page is black there. What the game still has of these passes: their pictures in the shop (`shopBg`), the opening
screens (`firstScreenCsb`) and, of pass 1, the placard behind them (`secondScreenCsb`; that of pass 3 is empty). The page gets the picture from the
shop: gold, a green swamp, and a red desert for season 2. That it is this one is ours. How it looked back then is not known; we found no video.

The client also has a second pass beside the normal one (component `ExtraSeasonpass`, page `BattlePassExtraMainSwitchUIProxy`). It opens too
(tried: 3 and 12), but nothing here uses it.

### The premium pass

It was sold for money; here it costs Lumia Leaves (item 2200001). `BattlePassSeasonData` names the three goods:

| Column | | Leaves |
|---|---|---|
| `premiumSell` (1013) | premium | 500 |
| `collectionSell` (1014) | premium Plus: also `sAdvRewards`, with 1000 XP (ten levels) | 1000 |
| `diffSell` (1016) | from premium to Plus; the page asks for it in the place of `collectionSell` when he has the first | 500 |

The page calls `Recharge.CheckRechargeValid(rechargeID, productID, 0)` before it opens a payment, and only opens it when the server answers with
`RechargeValidBack`. The server never does: it takes the leaves and gives the pass there and then, or refuses with `ShopCenter.BuyResult`
(4: not enough, 7: he has it, 8: not for sale). The game does not ask "are you sure?" before that call, because the payment did.

The prices on the buttons are those of the store, in money. `hotfix.prices()` puts ours in the place of `UIRechargeUtils.GetRechargeData`
for these three goods. They come some five seconds after the window opens: the page first waits for the store, which the loader does not answer.

`RewardControlData` allows `sAdvRewards` and the reward of each level once for a pass (`rewardCounts` in the save). To try a purchase again with the
same save, take those counts out too: otherwise he pays and gets nothing.

Ours are the prices, and that a pass that is bought late also gives the premium rewards of the levels that he had already reached.
The premium row gives 300 leaves back at level 1.

## Star of Afterglow

`server/afterglow.py`; in the client `ItemConsumeRank`. Who gets points on a day is put into a room of players, and the next day there is a reward for
the place in it. `ScheduleData` (class `ItemConsumeRank`) says when it is open: December 24, 2026 to January 7, 2027.

| | |
|---|---|
| `ItemConsumeRank_icrData` | `currentEpochID` (the day, 1 for the first), `epochScore` (the points of this day), `worldScore` (all), `currentRoomID`, `lastEpochID`, `lastRoomID`, `lastRoomRank`, `lastRewardClaimed` (0 none, 2 claimed), `worldRank`, `worldRankPos`, `worldRankPercent` |
| `ItemConsumeRank.ClaimDailyReward()` | the answer is `ItemConsumeRank.ClaimDailyRewardResult({success, reason, rank, score, rewardID})`, then `Item.OnReceiveItems` |
| `ItemRank_Branch_1` to `16` (`RewardDetail`) | the reward for each place in the room. Its points (item 1440101) count for `worldScore`, but not for the day |
| `ICRScoreReward` | comes together with the reward of a quest of the season: 50 points (1440101) and 50 of what one can spend (2700032) |

The page is under "Events" ("Special offers"). The client lists there what `GameEvent_gameEventData` has: `{number of the event: when it ends}`, 0 for no
date of its own. The number comes from `EventActivityData` (the row with this schedule); without that table the page says "No Events". Seen in
the game: the page with its rewards, the points, and "Claim reward" in the "Sub-district ranking", which works once.

From recordings of December 27 and 30, 2026. Ours: nobody else is there, so the player is always first; that every quest of the season is worth
50 points (two of them were); and 1 in `lastRewardClaimed` for a reward that waits. Not there: the list of the players in the room and in the world, the
rewards for the place in the world at the end (`S7_ItemRank1_Total_...`), the shop for 2700032, and the ten points for a match of the Iron Championship.

## What is ours, and not there yet

- What has to happen so many times is counted from the beginning of the season on, for the quests of later phases too.
- A day of the season is one on which the player logs in.
- Quests that need something the server does not have stay open.
  The same goes for the quests of the Battle Pass (Iron Bar, Adept difficulty).
- The weekly cap of the team XP.

## Event notifications and Hero Blessing

In the season 7 menu, loot and Bulwark recordings, eleven calls to `GameEvent.NotifyGameEvent` each
append the requested number to `GameEvent_notifyEvents`. Some numbers exceed 32 bits.
Use a list append for the client listener. The menu and loot recordings also show
`HeroBlessing.ChooseHero` followed by the same role in `HeroBlessing_heroID`.

The emulator keeps these values for the season, ignores repeated notifications and
accepts choices from the playable character list. The recordings do not establish the
reset dates or the full eligibility rules. Choosing a hero does not grant that hero.
The separate claim is `GameEvent.ReceiveTargetReward(event, target)`.

### Hero Blessing progress

In the recordings the choice initializes four counters. Ten normal or high-value
bounty receipts complete 181102. The next login with one completion shows level 1,
125 progress and two further receipts. The installed tasks also count successful type 46
operations with the chosen hero and received type 2000 enchantment materials.
The Iron Tournament counter stays at zero until actual tournament participation exists.
Reselecting a hero keeps the counters. Run Prepare for HeroBlessingTaskData and
HeroBlessingRewardData.

The recorded first week limit is 500 and an earlier season shows 2000 late in the season.
The local estimate is 100 points per level, with the cumulative cap increasing by 500
every seven days from the start of Afterglow up to 20 levels. Progress at the cap pauses.
The recordings do not confirm those intermediate thresholds or pending tasks.
The server does not grant fragments, process purchases or claim a reward here.
Run `python -I tools/test_blessing.py` after Prepare to check progress.

## Event target claims

Run Prepare for `EventActivityData`, `GameEventTargetData` and `GameEventTargetStageData`.
In the loot recording the client notified all three events before claiming these targets.

| Event | Property under GameEvent | Target | Observed result |
|---|---|---|---|
| 26122400002 | eventTemplateProgress | 35451 | targetRewards changes to 0 |
| 12243602 | templateTargetData | 33711 | targetRewards changes to 0 and the player gets team XP |
| 31401601 | eventTemplateStageTarget | 30728 | team level 57, removal from listenTargets, targetRewards changes to 1 and then 0 on claim |

`server/gameevents.py` handles unconditional login and team level targets of these three events.
The local tables have 25 such targets and 17 more that count matching activity wins and named rewards.
These use the existing GamePlaySucceed signal, including completed Sparrow race sessions regardless
of podium position. A win can match an activity, group, type or difficulty. A receipt must have the requested reward name.
Another 24 targets use destination levels, lifetime chest records, bounty and cat reward sources,
fishing and destination points. Current reputation and previously claimed chests count when the event
opens. The seven gold chests use distinct lifetime reward controls. Other counters start on notification
and stage unlock. A catch of several fish counts each fish and only accepted reputation points count.
The daily dismantling goal counts each exotic or set artifact removed from inventory,
including multiple pieces in one batch. Set pieces use the configured suit item reward.
Ordinary dust, locked pieces and repeated identifiers do not count.
The three [earlier Expanse](nine.md) goals require the exact tower and room named by FinishDCLevel.
New Light 30726 counts an Iron Commander deployment once a valid team of three has paid the key
and left. Rejected requests and collecting the team do not count.
New Light 30752 and 30776 use the Legendary Campaign medal checks already used by Triumphs.
We assume index 1 is silver (under 601 seconds) and index 0 is gold (under 421 seconds).
Gold counts for both. Only notified, unlocked stages count, even on a repeat clear.
Six join goals count arrivals in the Expanse, raids, Legendary Campaign, Bulwark and Cordon.
Waiting guests count when they load. A resumed tower, later room or practice run earns no entry.
The Iron qualifier is local practice and does not count for the qualifier event.
New Light 30770 asks for an Artifact Perk effect at level 3 on any one character. We use the shared artifact skill level
from `ArtifactS4LevelUpData` for that character's equipped pieces. Attribute and suit skills have separate levels.
The best level reached while the event is active survives equipment changes.

Thirteen New Light goals count characters meeting skill, trait, mastery, artifact or overall score
requirements, using the Handbook rules. Once notified and unlocked, each goal keeps its highest
observed count across equipment changes and logins. Five more goals check equipped weapons,
three mod slots on each qualifying weapon, refinement by mod type and relic Power.
Locally, quality is a minimum. The relic score uses only RelicScoreData contributions.
Handbook goals for weapon, artifact and relic Power use those separate scores as well.
A target can stay open if the activity or reward is unavailable locally.
Claiming uses the matching reward from the installed tables.
Daily claims use the reward day. Weekly joins and claims use the bounty reset on Monday at 04:00.
Permanent claims survive a change of season. Neither the list of ready
targets nor the reward comes from the request.

Local assumptions include using the menu notification to activate each template. For the first event
the season and schedule must also match. Its function unlock (2047) is unknown here. The second
requires its chapter unlock and stops offering daily XP at the closing level. The third counts unlock
days from server opening. The recording does not establish how to unlock later stages or claim stage
bonuses. Other types of event objectives, stage bonuses and event shops are outside these checks.

`python -I tools/test_gameevents.py` simulates the three claims, repeat requests, login, wins, bounties and daily reset.
