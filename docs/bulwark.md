# Bulwark Ops

`server/bulwark.py`. Activities > Season: a tower defense. Enemies walk along a path to the base, and the player builds towers beside it and shoots,
too. In the client it is `TowerDefense` (`Client/Addons/TowerDefense`), its type (`ActivityRuleData.gameplayType`) is 37.

The nine stages for one player are there (3500101 to 3500109, "Normal"). The endless ones (3500110, and for a fireteam 3500201 to 3500206) have a
shop, too, and are not there yet.

## Where what comes from

| From the files of the game | Worked out from the client's code | Ours |
|---|---|---|
| gold at the beginning, health of the base, how many towers (`TowerDefDungeonConfData`) | what a shot does: the client shows the same numbers on the page of a tower | the gold for an enemy: 50 times its `goldWeight` |
| the rounds: who, how many, and when (`TowerDefWaveConfigData`, `TowerDefMonsterWaveData`), and the race of a stage (`TowerDefensePerkGroupData`) | the pace of the shots | the time to build: 45 seconds before the first round, 30 before the others |
| speed, damage to the base (`TowerDefMonsterConfigData`) and health of the enemies (`MonsterDifficultyConfigData`: `TD_…`, level 1 as the scene `default` has it) | the properties and calls below | that they do not shoot |
| damage, range, targets and prices of the towers and what an upgrade adds (`TowerInternalData`, `TowerExternalData`, `TowerBulletData`) | | which towers he has: those with `isInitial` |
| the places for the towers and the paths (level scripts `TowerDefense_solo_map…`) | | that all weapons count as new ones, without upgrades |

There is no recording of it yet. That the numbers fit together says a simple count: somebody who only builds, and never shoots, wins six of the nine
stages and loses the other three in the second or the third round.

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

## Not there yet

- The endless stages, their shop and their boxes.
- What the towers do besides damage: fire, scorched earth, auras (`TowerAuraData`, `triggerList`), and what the enemies can do (`monsterAbility`,
  `monsterAffix`: shields, fog, speed, …).
- The Bulwark Ops level, the archive with the other towers and their stars, and the weekly tasks.
