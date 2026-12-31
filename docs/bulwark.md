# Bulwark Ops

`server/bulwark.py` has the course, the shop and the buildings, `server/towers.py` what the towers and the enemies do to each other,
and `server/archive.py` which towers the player has.
Activities > Season: a tower defense. Enemies walk along a path to the base, and the player builds towers beside it and shoots, too. In the client it
is `TowerDefense` (`Client/Addons/TowerDefense`), its type (`ActivityRuleData.gameplayType`) is 37.

The nine stages for one player are there (3500101 to 3500109, "Normal"), and the endless one (3500110). Four squad stages (3500201 to 3500204) can be started
[solo](activities.md). The player controls the tower sites in one zone. Three additional variants run as solo practice. The local tables lack waves for
3500205 and 3500206. They use the five and 99 rounds of 3500203 and 3500204 respectively.
Early endless 3500111 uses the rules and 99 rounds of 3500110 on the same map.
These routes require matching tower sites and ground paths. Their wave choices are local estimates. Evolution (3500114) and the PvP map (3500301) have solo practice routes. Both use the regular
tower defense rules and the waves from their own stage. One player controls all sites. The local
tables give 99 waves for Evolution and five for the PvP map. All five practice entries omit competitive win credit, stage rewards and personal records.
Evolution has a separate talent draft after Prepare. PvP still lacks a human opponent.

## Observed in the live game

That1Guy reported these behaviors on 2026-12-29. Towers appear immediately when bought. The preparation
clock is a pause before a wave. Marching enemies do not shoot, including those with turrets.

- A red bar gave 44 gold and an elite 348. Their `TowerDefMonsterConfigData.goldWeight` values are 1 and 8.
  We multiply by 43.5 and round halves up. The reported decrease of one or two gold during a round remains
  unexplained. The available tower, wave and enemy tables gave no rule for it, so payouts stay constant.
- Flyers use a separate route. In stages 6–10 the spawn's `flyPath` names a `MonsterAIPath` in the same
  script. We connect its `nodeList` to the spawn and base. Stages 1–5 have no flight nodes, so we keep the
  direct line. The round timer uses the route taken by each enemy type.
- Displaced enemies return to the furthest point reached before continuing. Ground units use normal pathfinding
  back to that point. Our fallback when the terrain is unknown is a straight return, also used for flyers.
  A second push during the return keeps the original destination. Blink advances along the route.

## Where what comes from

| From the files of the game | Worked out from the client's code | Ours |
|---|---|---|
| gold at the beginning, health of the base, how many towers (`TowerDefDungeonConfData`) | what a shot does: the client shows the same numbers on the page of a tower | constant payout per weight, as above |
| the rounds: who, how many, and when (`TowerDefWaveConfigData`, `TowerDefMonsterWaveData`), and the race of a stage (`TowerDefensePerkGroupData`) | the pace of the shots | preparation pauses of 45 seconds before round one and 30 before later rounds |
| speed, damage to the base (`TowerDefMonsterConfigData`) and health of the enemies (`MonsterDifficultyConfigData`: `TD_…`, level 1 as the scene `default` has it) | the properties and calls below | |
| damage, range, targets and prices of the towers and what an upgrade adds (`TowerInternalData`, `TowerExternalData`, `TowerBulletData`) | | |
| the places for the towers and the paths (level scripts `TowerDefense_solo_map…`) | | that all weapons count as new ones, without upgrades |
| which races and which special enemies the endless stage has now (`ScheduleMultipleData` 201005, `TowerDefensePerkGroupData`) | | what the special enemies do in numbers (`OURS` in `towers.py`); the texts only say what it is |
| the chips, how often each kind comes (`shopItemPickData`), and in which rounds there are new ones (`openShop`); a boss is worth one chip (`shopGoldCnt`) | that a chip changes the cards, and that new ones cost 200 | which of the chips there are: 59 to 101 of `TowerShopData`. It has older ones with the same effects, too |
| what an effect does, and how often it comes: from the texts of the towers, chips and effects | | that the enemies get 1.2 times the health with every round after the 15th. From there on the table has the same wave for all rounds |

There is no recording of it yet. That the numbers fit together says a simple count: somebody who only builds, and never shoots, wins the first five
stages and loses the other four in the second or the third round. With all chips he comes to about round 30 of the endless one.

## The data entity

`TowerDefenseDataEntity`, created when the player arrives:

| Property | |
|---|---|
| `curRound`, `maxRound`, `curHp`, `maxHp`, `curTowerCntLimit` | |
| `prepareTime`, `prepareDuration` | server time and seconds: he can build, and the clock runs. SKIP calls `TowerDefense.ConfirmSkipPreparation` |
| `battleStartTime`, `roundDuration` | the round runs. Either these two or the two above are 0 |
| `prepareSkipConfirmList` | who does not want to wait |
| `curMonsterCounts` | `{zone: how many are left}`. With one player there is only zone 1 |
| `batchSpawnInfos`, `batchSpawnRoundInfos` | by the entity from which the enemies come: `{zoneID, position, effectPosOffset, secondPathZoneID}`, and `{hasMonster, round, isHighPressure, affixList, abilityList}`, for the signs over it |
| `avatarTowerDict` | `{player: [the towers that he can build]}`, numbers of `TowerInternalData` |

Of the player: `TowerDefense_goldCnt`, `TowerDefense_towerCnt`, `TowerDefense_zoneID`.

The client asks for the time (`SyncServerTimeCB`, answered with `TickLoopSyncTime(time)`) and for the damage of the towers
(`TowerDefense.GetDamageStatisticsAll` and `GetDamageStatisticsPrepareRound`; the server also tells it by itself, with
`ServerDamageStatisticsTop4`): `{"total": damage, player: [name, character, damage], tower: [number, group, tower, level, damage]}`.

## The towers

`TowerCreator` is a place for one. With `ownerID` it is his, and `curTowerid` is what stands there. Its calls are `CreateTower(number)`,
`UpgradeTower()` and `DestroyTower()`.

A tower is a `BaseTower`: `towerID`, `groupID`, `level`, `ownerID`, `targetIDList`, `beginAttackTime`. The server says whom it aims at, and since
when; the client turns it, lets it shoot and shows the hits, and reports nothing. Only where a grenade goes it has to hear
(`ExplodeOnPos(position, seconds)`).

- `fireMaxNum` shots, `fireAnimTime + fireInterval` apart, and then a pause of `burstFireInterval`.
- A shot does `baseDamage`, divided between the hit and the explosion as `expBulletHitDmgWeight` and `expBulletExplosionDmgWeight` say.
  `level2` and `level3` add to it: 1 the hit, 2 the explosion.

## The effects

All thirty towers do what their texts say, with what each star adds. The effects, from `TowerRichTextLinkData`:

| | |
|---|---|
| Scorch | 50 Solar damage a second for each of up to 10 stacks |
| Scorched Earth | on the ground, 6 metres: 75 Solar damage every 2 seconds, 20 % slower |
| Bleed, Lacerate | 15 and 200 damage a second, and 15 % and 20 % more from everything |
| Jolt | 200 Arc damage to 4 enemies in 10 metres |
| Volatile | 300 Void damage around the enemy, every 2 seconds |
| Slowdown | 35 % slower, twice at most |
| Paralysis, Knockout | it stands still. Bosses and "Unstoppable" enemies do not feel the first one |
| Gravitational Field | pulls those in 7 metres to its middle |
| Shielded, Dark Fog, Invisibility, Warping | what some enemies of a wave have (`monsterAffix`): they take less damage; towers near them do not shoot; towers do not aim at them; nothing hurts them for a moment after a hit. Some towers take it from them, or have an aura against it |
| Accelerated, Protector, Unstoppable, Growing, Breaker, Regeneration, Flying, Blink | what kinds of enemies can do (`monsterAbility`) |

The client shows some of them when the enemy has the buff for it (`BuffInfo`, for tower defense): `BuffLite_syncBuffData` and `BuffLite_detailBuffData`.

The range and the pace of a tower are the only things of a tower that the client has to know: `syncAttrDict`, `{targetRangeInc: metres,
fireSpeedPct: 0.3}`. The signs over the places where the enemies come from show what is in the next round (`affixList`, `abilityList`, names of
`TowerDefMonsterHintData`), and the client explains each one by itself when it comes for the first time.

Not there: what else a tower drops (the runes of a Foxtrot M1, the slag of a Slag Launcher M33, the explosives of a Double-Clap Dance XF-14, the
charms of a Nocturne XG-4), and what the last star of a Gungnir XR-0 adds.

## Polymer

Gold to pick up: item 9200023 of `ItemData` (`TDCoinDrop`, `itemArgs.cnt` 20 gold, `pickRange` 7 metres). It lies there like all things that enemies leave
(`SpaceDrop_dropData`), and the client says when the player has walked over it (`SpaceDrop.PickSceneDrops`). From the texts of the towers in the Tower Archive:

| Tower | Stars | |
|---|---|---|
| Magnetized Clay A20 (102) | 2 | 2 Polymer whenever it inflicts Slow |
| | 4 | 2 Polymer for each hit on its main target below 50 % health |
| Muqam M25 (202) | 2 | 12 % chance of a golden bullet, which drops 4 when it hits |
| | 4 | 3 when an enemy dies from a golden bullet or soon after |
| Coyote G01 (302) | 2 | 1 within its reach every 30 seconds |
| | 4 | some with each Gravitational Field |

Up to 40 can lie there at a time. Two chips double it: 79 (`tdn061`, `ratio` 1) what a Magnetized Clay drops when it slows, and 87 (`tdn069`,
`goldMoneyPercent` 1) what comes from golden bullets. That is what their parameters say; we have not read their texts.

Ours: "soon after" is 3 seconds, 1 Polymer with a Gravitational Field, that Polymer lies there for 90 seconds, and that the one of a Coyote falls on the way of
the enemies.

In the game (2026-12-27, stage 1, the three towers with four stars): Polymer lies on the way, Fena picks up 24 of them, and each one gives its 20 gold once.
The client marks these three towers with "Bounty".

An enemy whose way is empty has reached the base. Whoever saw the player stopped, and so its way was empty: the base lost a life every second when the
player stood near the portal, and the towers had nobody to aim at. Now the enemies go on whoever they see (`Enemy.marches`). With the player at the same spot, the first wave ends with all 20 lives, and with the gold
of 13 enemies and 2 Polymer (690).

## The shop ("Chip Decryption")

In the rounds with `openShop` (4, 6, 8, 10, 12, 14). Of the player:

| Property | |
|---|---|
| `TowerDefense_shopItemInfo` | `{shopItem: [{itemID, isValid, isLock}], isFreeChoice}`: the three cards. The client opens the page in the first of these rounds, if they are there by then, and whenever `shopGoldCnt` grows |
| `TowerDefense_shopGoldCnt` | "Remaining decryptions" |
| `TowerDefense_itemList`, `TowerDefense_itemPerkList` | the chips that he has, and their perks |
| `TowerDefense_scheAffixID` | which enemies there are now |

Its calls are `TowerDefense.BuyItem(card)` and `RefreshShopItems()`. A chip that is only for one tower, or for an effect that none of his towers has,
does not come.

The endless stage is over when the base is lost. For every three rounds it gives its reward ("Every 3 rounds grants"); under three it is a defeat.

## The Tower Archive

All of it is in properties of the player, `TowerDefenseOG_…`. The page only looks at a map or a list again when something in it changes.

| Property | |
|---|---|
| `towerData`, `towerBag` | `{tower: its stars}` and `{tower: {stars: how many cards}}`. One begins with the three towers with `isInitial` |
| `treasureCnt`, `gTreasureProgress` | `{1: Research Caches, 2: Advanced Research Caches}`, and the fragments. 100 of them are an advanced one |
| `curGachaResult` | `[[tower, how many]]`: three cards, of which he has to choose one |
| `level`, `exp`, `levelReward`, `levelRepeatReward` | the Bulwark Ops level, 1000 XP each; the levels whose reward waits; how many wait after the last level |
| `weeklyTask`, `towerCollection` | `{task: how far, or -1 when it is done, or -2 when he has had its reward}` |

- **A cache** (`OpenTreasure(kind, …)`) has three cards. `TowerDefGachaWeightData` says how likely each rarity is and how many cards it gives. In one of
  four cases the player chooses one of them (`ChoseGachaLuckyIndex(index)`) and gets 2 to 5 times as many (`TowerCommonData.GACHA_LUCKY_…`). The answer is
  `TowerDefense.ChoseGachaLuckyIndexRes(index, times, cards, fragments)`, with -1 and -1 when there was nothing to choose.
- **Stars** (`TowerUpgrade(tower, stars)`, `TowerUpgradeAll()`): so many cards with the same stars become one with one more, and give some fragments
  (`TowerDefUpgradeData`). In a stage he builds the towers with the best stars that he has.
- **XP**: 250 for a stage, and for every three rounds of the endless one; not more than 15000 in a week (`TowerCommonData`).
- **Rewards**: `GiveLevelReward(level)`, `GiveAllLevelReward()`, `GiveWeeklyTaskReward(task, or 35001 for all rounds of the endless stage)`,
  `GiveTowerCollectionReward(task, or 0 for all)`. What the tasks count is in `TargetListenData` (`TDFinishBattlePhase`).

Ours: that the new card with more stars stays in the bag, so that it counts for the next star, and that cards of a tower with all stars become
fragments (`overflowCnt`), but not before.

## Elemental shields

A wave's `elementShieldIndex` selects a type 1 stage perk's `elementTag`, counting from one.
The shield uses scaled health and the ordinary elite or leader share. Bosses use the leader share as an estimate.
Tower hits use the spell rates for their own element. The separate Shielded affix still reduces damage.
The indexing, boss share and display after spawning need client verification.

All 188 parts of waves with a shield have index 1. So a stage with two elements only ever shows the first one. The element of a stage changes with the
schedule (`TowerDefensePerkGroupData`, 1 to 12): in schedule 6, stages 3500110 and 3500114 have Solar, 3500203 Void and 3500204 Arc.

## Proficiency and seasons

Prepare includes `TowerDefProficiencyRewardData`. Existing installations without that table need
another Prepare for these rewards. The six thresholds are 100, 200, 500, 1,000, 1,500 and 2,000.
The first two pay 100 Bulwark XP each and the rest pay 200 each. A claim waits if the full
amount would exceed the weekly XP limit.

`PlayerTowerDefenseOGComponent.UpdateTowerProficiencyRedDot` compares each tower group's proficiency
with the thresholds and checks its list of claimed indices. `GiveTowerProficiencyReward` takes a
tower and an index. The server accepts a group or one of its star variants and shares the claims.
The two maps survive a weekly reset. The earning rule is ours. Each successful round gives ten
points to each distinct group still deployed, up to the highest threshold. Practice stages give none.
Run `python -I tools/test_tower_proficiency.py` after Prepare. The page and the claim button still
need a client check.

In the same component, `OnSeasonRewardClaimedChanged` observes a reward flag. I found no
card reset signal in the TowerDefense scripts examined. The schedule used for stage perks
and the weekly task reset do not establish a season boundary. Keep the archive intact until
there is evidence for when a reset happens and which fields it affects.

## Evolution practice

Run Prepare to add `TowerAdvancePerkData`. Without that table the practice stage keeps its old
chip shop. With it, 3500114 offers three talents in the first preparation and at each of its six
`openShop` rounds. The first prompt waits until 15 seconds remain to let the map load. Select one
for free. If preparation ends or is skipped without a choice, take the first card. Leaving the
stage clears all choices. No archive or season progress is involved.

The client has `ShowTalentSelection(chosenList)`, `SelectTalent(perkItemID)`,
`OnTalentSelected(perkItemID)` and `OnTalentListSync(talentList)`. The stage has `enableShop`
off. In an isolated client on 3500114, tapping a card and then Select sent one selection
request and received one confirmation. The prompt also says a choice is automatic when time
runs out. An unattended run confirmed the server sent one choice. No live selection exchange
turned up in the recordings checked. Timing, choosing the first card on timeout, number of
choices, cost and additive stacking are local rules. Each pick uses the row's weight, excluding talents already
taken and ones that would affect no available tower.

The 105 entries use the twelve modifiers tdn084 through tdn095. The first nine cover damage,
firing speed and range for a tower group, all groups (element 4) or one element. The last three
are treated as Element Impact for Solar, Arc and Void respectively. Locally that increases
matching elemental damage from that group, with no change to untyped damage. Use the item's rate, which can differ from the
generic modifier. Existing towers get new range and speed immediately. New builds get the same
bonuses. Run `python -I tools/test_tower_talents.py` for selection, reset and effect checks.

## Wave checks

Run `python -I tools/test_bulwark_waves.py` after Prepare. This longer simulation starts each available
stage, skips the preparation timer, spawns every scheduled enemy and checks that each has a path.
It resolves kills directly and checks that every round advances, the base keeps its health and the
match sends one victory. This does not test actual movement, tower damage, build cost or difficulty.

## Not there yet

- The original proficiency rate and the end of a season, which takes all cards away.
- That one sees all effects: those on the ground, and those whose buff has no picture.
- Shared fireteam stages, role class selection and opposing players on the PvP map.
