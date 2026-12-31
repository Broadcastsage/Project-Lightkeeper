# The Training Ground

A hall of its own (`SpaceData` 9982) where a player tries his weapons: he chooses enemies at a console, and a display on the left counts what
he does to them. Server: `server/training.py`. One visit was recorded, of about eight minutes, with seven choices and all three kinds of Shinkas.

## The way in

| Live | Here |
|---|---|
| The members of a clan that has the building go there from the map or a page of the clan. The client calls `Guild.ReqEnterGuildRange()`, and the server brings him to (-57, -11, -124) with `exitSpaceNo` 100101 | The same for whoever has a clan ([clan.md](clan.md)): the building is there from the start. Bazinet in the Armory has one more choice (`InteractData` 145), also without a clan |

He leaves by the map.

## What stands there

All of it is in the level script `TrainingGround`; `tools/gamedata.py` saves it (whoever made the files before needs `DRGATE_LEVELS=1` once more).
What one can do with it is from the recording:

| Class | What | How |
|---|---|---|
| `InteractEntity` | the console | choice 133, opens the page `ClanMonsterMainUIProxy` |
| `SupplyPoint` | ammunition: live for the heavy weapon, here for all | choice 144, then `Weapon.OnAmmoAdd(weapon, number, 2)` |
| `GuildRangeChargeSpiling` | pillars that charge the abilities and the Super | choice 99 (a thing without choices) |
| `TrackBall` | four targets over the water | `mechanicsTemplate` `UnlimitedHP_Destructible`: 1,682,500 health, and they never break |
| `GuildRangeSpiling` | the statues of the best players of the clan, by `rankList` | empty |
| `InteractDressEntity` | chairs | as in Haven ([haven.md](haven.md)) |
| `WorldGuildRangeDataEntity` | the state of the hall. Not in the level script; the server creates it | below |

## The enemies

PLACE on the page calls a method of the data entity whose name we do not know (its id is 1265259860):

    #1265259860({activity: {spot: MonsterPrefab}}, 1, 0, False)

There are five spots, 0 to 4, and one can mix the enemies of several activities. The other three are the settings behind the gear beside PLACE: where they
come (1 closer, 2 farther), their level (0: "Dynamic Level", else 1 to 90) and whether they have unlimited health. The activity (`ActivityRuleData`) says
how strong they are with the dynamic level: its `combatSceneId`, and there the fixed `level`, or that of the player between `minMonsterLevel` and `maxMonsterLevel`.

The server answers with:

1. `aoiLevels` of the player: `[10, 1001]`, and the call `EnterMonsterAoiLevel(0)`. Live he has a copy of the hall for himself from then on.
2. `avatar2level[player] = 1001` in the data entity. Now the client shows the button at the top.
3. The enemies. When there were some already, they go, and `ShowTips("TID_Clan_PY_ShootingRange_Reset_Level", {name})` says so.

The dead do not come back. Three more calls of the data entity: `RequestLeaveAoiLevel` (the button at the top), `RequestClearMonster` (nobody is
there any more) and `RequestResetMonster` (the same enemies again). When the player leaves, or dies and stands up again, all are gone,
`aoiLevels` is `[0, 10]`, and his entry in `avatar2level` is deleted.

## The count

`damStatistics[player]` is a list of counts. The first damage begins one:

| Field | |
|---|---|
| `startTime`, `lastDamTime` | of the first and of the last hit |
| `lastDamage`, `totalDamage` | |
| `weaponDamage`, `baseSkillDamage`, `superBilityDamage` | the total, by what did it |
| `lastDis` | how far away the last target was |
| `finishTime`, `dps` | 30 s after the last hit; the total divided by the time from the first hit until then |

Each field is a change of its own (`set_attr`). A finished count is followed by an empty one at once, and the client puts the finished one into its
history. An empty list is sent with oper 1; with the oper of a map the client does not find the entry, and each change is an error report.

## What is ours, and what is missing

- Ours: the choice of Bazinet; how much a target over the water takes from a weapon (as an ordinary Dreg does) and from an ability (its number, without what
  depends on an enemy); where "farther" is (on the other side of the round floor); that the enemies stand still and do nothing; that primary weapons have endless
  ammunition; that a pillar charges everything at once, but not while a Super lasts.
- The health of the enemies follows our rule for all enemies (`combat.health`), which leaves out a factor. In the recording they had about a quarter
  less.
- What the three calls do is worked out from their names and the texts of the page; nobody used them in the recording.
- The statues, and trying the character of another player.
- Other players: each has the hall for himself.

# The lessons and the trials

`server/bootcamp.py`. BEGIN on a page of the Handbook, or of a character, is `HandBook.StartTraining(dungeon)`. There are 67 dungeons on map 9980
(`DungeonData.dungeonType` 37): the lessons of the characters, the basic ones, and trials. `TrainingLevelData` says whose each one is, and he is that character
there.

Their level scripts (`Bootcamp...`, `Tryout...`) have the enemies of the practice room, the platform out of it, where the challenge begins, and its waves. The
names say who comes and when: "W2A手枪4N" is four normal Dregs in the second wave. Where they do not, `DungeonMonstersData` does.

- `HandBook.StartTrainingFaild()` is the answer when there is no level script. Who prepared the game before this has to do it once more.
- What he has finished is a set of bits (`HandBook.BitsetAutoSyncFunc("finishedTrainDungeons", dungeon, True)`).
- **Ours:** in the practice the enemies only have to be beaten. The live server asked for an ability at a time, and what it said is not in the client.
- **Not there yet:** the friendly robots and the first lesson's lift. That one only has its marks to jump to.

### Lesson rewards

Prepare includes `TrainingRewardData`. The server awards milestones automatically on completion.
Replaying a lesson on an old save collects outstanding milestones of its category. Repeats of the
same dungeon count once. If reward data is absent the completion still counts.

The category mapping is inferred from the Handbook lists and thresholds. Group 1 covers common
lessons, 2 covers character lessons and 4 covers trials. The local copy has 38 listed character
lessons, so the 40-lesson milestone stays locked. The original reward claim UI is unverified.
Run `python -I tools/test_training_rewards.py` for replay and migration checks.

The videos of the abilities on the page of a character are not in the game's packages: the client downloads each one from NetEase when somebody
looks at it for the first time (`VideoTools.DownloadVideo`), which the loader does not let it. Only those that were seen on the device before are there.
