# PvP

Players who fight each other. So far: damage between players (`server/pvp.py`) and Iron Bar (`server/ironbar.py`, its rules in `server/control.py`).

## Friend or enemy

For the client this is one number of each player, `camp` (`UConst.CampRelation.MAP`, `CampComponent.IsEnemy`): 2 everywhere else, 101 and 102 in a match
(`ActivityRuleData.teamCamp`). The server sends it, and `camp` is among what the others see of a player (`others.PUBLIC`). The client reports a hit on a
player like one on an enemy: `CMD_HIT` with the entity id of the other one.

## What a hit costs

- **The guns have numbers of their own against players**: `maxHitDamage` and `maxExplosiveDamage` in `FixPerkData`, beside `maxHitDamageMonster`. Distance
  and precise hits count as with enemies (`hitRange`, `maxDecayRange`, `minDamageRatio`, `hitRatio`).
- **Everybody is the same** in a match. `DungeonNumericalData` 5 has `weaponDamageRatio`, `hpRatio` and `shieldRatio` 0. Dot Esports describes it for Iron
  Bar as Fair Play: abilities at level one, no bonus from weapons, no talents (https://dotesports.com/destiny/news/does-destiny-rising-have-pvp). Here
  everybody has the health and shield of the first level (250 and 500), and weapon level, artifacts and gems do not count.

- **Abilities, the fist and swords** have theirs, too: `PVPVal` in `SkillLiteParamData`, without levels (`CalcSkillParamNum` with `isInPvP`), and
  `maxChargedDamageRatio` for the heavy blow of a sword (`…PVE` is against enemies). `TrovePVPVal` is for Shifting Gates.

## Lasting damage

`server/lasting.py`; tests in `tools/test_pvp.py` and `tools/test_pvpbots.py`. It hangs on the player who suffers from it: it goes on when the other one is dead, and ends when he
himself falls, one of the two leaves or changes sides, or the match is over. All numbers are `PVPVal` of `SkillLiteParamData`:

| Whose | When | What it costs | Names |
|---|---|---|---|
| Wolf | his flames hit | 8 a second, 8 seconds (18 against enemies) | `308_a2_05`, `_04` |
| Finnala: Scorched | a hit of her Super, 1 stack; at her barrier, 2 stacks every 2 seconds | 3 for each stack every 0.5 seconds, 9 seconds, up to 6 stacks. Funerary Flames takes the rest at once | `207_b1_01` to `_04`, `207_s1_07` |
| Helhest: Arc residue | a rocket hits while her boost drone is there | 7 a second for each stack, 3 seconds, up to 4 stacks | `309_a2_10`, `_07`, `_11` |
| Both Kabrs, Maru | whoever touches the barrier | 22, 14 and 16 every 0.5 seconds | `202_a1_04`, `211_a1_04`, `206_a1_05` |

The client shows it with the buffs 1002, 1988 and 2183 (`BuffLite_syncBuffData` and `BuffLite_detailBuffData` of the player who has it).
A whole new entry for a buff that is there already changes neither the number nor the clock on the screen. Its fields do: `stackNum`, and `startTime`, `duration` and `endTime`.

Tried with two games in Control: Wolf's own button for the flames hits (spell 1143) and sets the other one on fire, who loses 8 a second for 8 seconds. Fire, icon and time
show, the fire also in the other game. 2 and then 4 more stacks of Scorched show as 6, with the full time again; Arc residue shows as 4. A bot burns too. Dying of the fire
counts for the one who lit it ("Killed by ... Wolf's Flames"), and nothing is left after coming back. No reports. Scorched, the residue and the last two fires were set by the
server in that run; Finnala's and Helhest's own abilities, and the barriers, have only been tested without the game.

## Iron Bar

`ActivityRuleData` 1100101: two teams of six, maps 400101 (Meltdown) and 400201 (Vostok). `DungeonData` has 100 points to win, 300 seconds and 30 more.
The level scripts have three zones each (`OccupyPointPVP`), a beginning for each team (`BornPoint`) and nine to twelve places to come back
(`RebornPoint`). Which map comes is drawn with the weights of `dungeonQueue`, 10 for each. The match runs in the session of the host, as other missions with several players do ([crew.md](crew.md)).

The client's `DungeonPvpDataEntity` wants `readyTime`, `startTime`, `endTime`, `extraTime`, the score in `camp2Score` (`{camp: points}`) and
`avatarInfo`; its result (`Dungeon.Succeed`) wants `allScore`, `winnerCamp`, `finishTime`, `mvp` (a list: the best player of each team, and each team sees its own) and `avatarInfo`.
The client shows the result when `Gameplay_activityState` becomes 0 after `Dungeon.Succeed`, and at every further 0 the MVP once more (`DungeonDataEntity._OnActivityStateChanged`), so it is sent only once.
The score on the screen moves when one entry of `camp2Score` changes, not when the whole map is replaced. A zone has `name` (A, B, C: `NodePoint{}` in `PVPMainUI`), `occupyCamp`, `changingCamp`, `statusCode`
(`UConst.OccupyStatus`: 0 nobody, 1 being taken, 2 both are in it, 3 going back, 4 taken) and `CProgress`.

**Prizes** (`ironbar.Match.prize`): `GameplayRewardData` 1100101 names `PvP_Win`, `PvP_Tie` and `PvP_Lose`: Glimmer, experience, materials and sometimes a
rare weapon, as the guides say. The three variants have prizes of their own (`PvP_XianShi_…`). Clash, Rumble and Elimination have none in the tables and
give none, so they were most likely never open on the live servers.

## Medals and streaks

`server/killfeed.py`. The server says what happened, and the client makes the medals ("First Blood", "Three In A Row"), the lines and the words of the
announcer of it:

- `Dungeon.SyncKillInfo` to everybody: the line of the kill.
- `Dungeon.SyncMyKillInfo` to the one who did it, and with the `killerID` of the other one to those who helped: `killNum` (so many shortly after each other),
  `point`, `firstKill`, `shutDown`, `weakPart`, `weaponID` (names of `UConst.KillInfo`).
- `Dungeon.SyncRevengeInfo` (`beRevengeInfo`), when that player had killed him before.
- `Dungeon.SyncKeepKillInfo` to everybody: "defeated 3 in a row". Its `killedInfo` is the one with the streak.

`killInAir`, `stopSuperPower`, `farKill` and `protectKill` are not sent yet.

## Heavy ammunition

"Shared Heavy Ammo" on the screen of the activity is a box on the map, `HeavyBulletDepot` in the level script, with its times: there 60 seconds after the
start (`firstChangeSpeed`), again after 120 (`changeSpeed`), and for 10 seconds after the first player has had some (`availableInterval`) the others can have
some, too, everybody once (`pickedAvatarID`). The client calls `AchieveHeavyBullet` on it. In the script of Rumble `availableInterval` is 0: only one gets it.

In the recording (4 to 300 s, the numbers of the weapons every five seconds) the reserve of the primary weapon is endless, and a heavy one has one magazine
and nothing in reserve ("3 / 0"), again after each death. `Pvp.filled` does the same. The client writes ∞ for a reserve of more than 999.

## Another character while dead

`ActivityRuleData.enableSwitchRole`: the screen of the dead has a button for it, and the client sends the same `Role.SwitchRole` as elsewhere.

## Clash and Rumble

The same match without zones (`ironbar.ZONES`). `DungeonData` has the numbers: Clash (1100201, map 400102) is two teams of six, 80 points, 300 seconds
and 30 more if it is even; Rumble (1100401, map 400104) is six players, each a team of his own, 15 points, 300 seconds and no extra time. Both use
`DungeonPvpDataEntity`, as Iron Bar does. In a Rumble the members of a fireteam are opponents, too. Both were played with two
games. The client shows only the best player of the own team (`DungeonPvpDataEntity.ShowMVPResult`), so in a Rumble everybody sees himself.

Elimination (1100301) has rounds: see below.

## Elimination

Three against three on DungeonData 400103 (`server/elimination.py`, `DungeonEliminationDataEntity`). `camp2Score` are the rounds that a team has won. The
table has the numbers: 4 rounds win (`winScore`), at most 10 (`maxRound`), 90 seconds each (`roundTime`), 30 more (`roundExtraTimeLimit`), the result
after 5 seconds (`roundDelayResultTime`) for 6 seconds (`roundresultTime`).

- Who falls stays down: `bornLimit` hides the button in the client, and the server does not take the tap either. A teammate can help him up
  (`revive.py`); of the bots the nearest one goes there and does it (`Rounds.care`).
- A team that is all down has lost the round. A kill is no point.
- After 90 seconds the zone in the middle opens, and who gets it has won the round. If nobody does, the team with more on their feet, else nobody.
- Then `ShowBattleResultIcon` with `isRound` on the data entity opens PVPRoundScoreUI, and `TurnBasedResult` closes it. All are at their start again,
  with full health and magazines, and `curRound` goes up ("Round 2").

The row of icons beside the score (`PVPPlayerMainSkillInfo.RefreshIconState`) comes from `avatarInfo` of the data entity: `id` (whose it is, for the marker
under one's own), `reliquary` (his Super; without it the client reports an error), `inSpace` and `isDead`. The server sends `isDead` when somebody falls or
gets up (`Match.icons`), and from that the client also knows who is the last one of a team. The skull is played with `deadNum`, and
goes away with `reviveCount`. The client plays it once for each player in a match (`playDeadVX`, which only `Init` and `Reset` clear); after that `deadNum`
takes it to frame 55, where neither is seen: whoever falls again has an empty place. Without `deadNum` he would look as if he was up. `inSuperPower` is there, too, and not sent yet: the icon does not show that somebody is using his Super.

## Iron Medley

Iron Medley was an event from 27 November to 11 December 2025 with three modes, another one each day: The Clone Warriors (1100601), Tag-Team Rumble (1100602)
and Arsenal Unleashed (1100603). The rules in words are in the [patch notes](https://www.playdestinyrising.com/patches/20251127/41119_1273481.html). See `medley.py` and `arsenal.py`.

### The Clone Warriors

It is Control on the maps 400120 and 400220, which have the zones, places and boxes of Meltdown and Vostok, and:

- **Everybody is the character of the day.** `ScheduleMultipleData` 401005 says who that was (`pvp308` is `h308`, Wolf). `Characters.lend` gives him to the players for the
  match and takes him back afterwards. Nobody can switch.
- **Weapons at the beginning: not here yet.** `PvpCloneOccupyDataEntity` waits for `Gameplay.pvpWeaponChoseEndTime` and opens the page of the weapons until then
  (`JumpToPanelTools.OpenPvpCloneChangeWeaponUI`, `CharacterUIManager.Open`). Set after the film, the page opens and closes in time (`State.Handle` 203 and 204), but the
  screen stays black all the time, in both games and without a report, also 5 seconds later. Why is not known. So the server does not set the property. After a
  death "Switch Weapon" opens the same page; that has not been tried.
- **Momentum.** Zones and kills fill it. Then there is an overshield, and the abilities come back faster. The client has a bar for it (`PVPStrengthUI`), which shows
  two buffs of the player: 2600 with 0 to 100 stacks, and 2766 with the time that is left. The numbers of the two are globals of that module, read from the running game with `tools/livetable.py`.

### Tag-Team Rumble

Up to six players, everybody on his own, on the maps 400121 and 400221: 20 points or 300 seconds (`DungeonData`).

- **Somebody else after each death**, by chance. `ScheduleMultipleData` 401006 has six characters for each map and day. The server changes him while he is dead, as
  when a player does it himself.
- **Wanted.** From the middle of the match on the one with the most points has the buff 2944 (its picture is `buff_pvp_wanted`; the client writes "Wanted Poster" under the score), an
  overshield, and is faster (`incBaseSpeed`). Who defeats him gets more points. Whether the others see it on him has not been found: in a picture of the other player nothing is to be seen.
- **Sparks of Light.** The level scripts have five and six `OccupyPointPVP` with the charid `s3127` and no settings. The client draws a Spark when the `name` of such a zone is `SPARK`
  (`OccupyPointPVP._PlayOccupyEffect`). A Spark gives a point, a magazine for the heavy weapon, and energy for the abilities.

The page of the event, where one started these modes, is not here: the event is over. The server starts a match for these activities as for the others.

### Arsenal Unleashed

The [November 27 patch notes](https://www.playdestinyrising.com/patches/20251127/41119_1273481.html) describe Scorch Cannons and three timed pickups.
ActivityRuleData 1100603 puts six players on each side. DungeonData for 400122 and 400222 specifies
`PvpDeathMatchDataEntity`, 80 points to win and 30 seconds of extra time. Each kill earns one point.

The server lends each player the kinetic cannon (`pvp1000`) without writing it to the save. The four
`PVPWeaponStation` entries in each level link to an `InteractWeaponEntity` through `defaultWeaponEntityKey`.
Three supply Hive Swords on 400122 or Arc Craniums on 400222. The fourth supplies a Volatile Core.
The pickup uses SkillLiteTransformData 10038, 10037 or 10039 respectively. Death, dropping the item or
running out of ammunition restores the cannon. Leaving or finishing restores the original equipment.

## A match on the live servers

https://www.youtube.com/watch?v=xR5QS8zaN78, Meltdown, 87 to 65 when the time was up. Seen there: 300 seconds, 100 points on both sides of the score, back about 5 seconds after a death, and
another character can be chosen meanwhile. The ammunition of the first weapon does not run out, that of the second one does. There are medals for kills
and assists, a line when somebody kills several in a row, and the lines of an announcer. All of that is here.

## Different from live

| Live | Here | Why |
|---|---|---|
| A kill gives 1 point, and 2 with two zones; taking a zone gives 1 ([video](https://www.youtube.com/watch?v=xR5QS8zaN78), the score every two seconds) | The same, and 3 with all three zones | Three zones are not in the video: from Control in Destiny 2 (https://www.destinypedia.com/Control) |
| Open at weekends only ([BlueStacks](https://www.bluestacks.com/blog/game-guides/destiny-rising/desr-pvp-guide-en.html)) | Always open | So that it can be played |
| A zone takes about 4 to 6 seconds at the beginning ([video](https://www.youtube.com/watch?v=xR5QS8zaN78); how many stood in it cannot be seen) | 8 seconds, faster with two or three | **Ours** |
| Elimination: what is known are the numbers of the table and what the client can show | Who falls stays down, helping up, a round for the team that is left, the zone after 90 seconds: as in Destiny 2 | **Ours** where the client says nothing |
| Elimination: nobody has got the zone in the extra time: not known | The team with more on their feet has the round, else nobody | **Ours** |
| How big a zone is: not in the level script | 5 metres | **Ours** |
| Where one comes back: not known | A place of the level script, near the own team and 25 metres from enemies | **Ours** |
| A kill in Clash and Rumble: not known | 1 point | **Ours** |
| Where one begins in a Rumble: the level script has two places only | Places to come back, far from each other | **Ours** |
| Bots after 14 seconds | Also offline ([bots.md](bots.md)) | So that every mode can be played alone |
| Lasting damage: the numbers are in the tables; how often a barrier hurts whoever stands at it, and how near that is, partly not | The numbers of the tables; 2 metres, Maru's every 0.5 seconds, Finnala's 2 stacks every 2 seconds, as for enemies | **Ours** |
| Two players set the same one on fire: not known | Both burn him | **Ours** |
| Whether lasting damage shakes the screen as a hit does: not known | Only the bars go down | **Ours** |
| The auto rifle `aw07s02` sets on fire: 50% of a hit every 0.25 seconds for 5 seconds, says its text. No table has a number against players | It does not burn players | With that number one bullet kills: 112 + 20 × 56 against 500 shield and 250 health, which count twice |
| Finnala's shots through her barrier scorch (Weapon Mastery) | Not against players | Fair Play has no such bonus |
| Zones and helpers that shoot by themselves (Efrideet's storm, the drones of Helhest, Illusions) | They do not hurt players | Later |
| A team that has left altogether, or says nothing any more: not known | After 10 seconds the other one wins, with 100 points. Without a word a player counts as gone after 15 seconds | **Ours** |
| Somebody leaves: not known | The others play on, also if it is the host: the first one who is there and connected takes over the match (`Crew.pass_on`). Only if nobody is, it is over | The match runs in the session of one player |
| A lost connection: the place was kept, and the client logs in again by itself (`GGameController._OnAutoReconnect`). For how long is not known | Whoever logs in again while the match runs goes into it from Haven, in every mode, with his team and his numbers (`Match.seats`, `Bar.back`). If nobody else is there, the bots go on alone for up to five minutes (`crew.KEPT`). Whoever leaves by the door has no place any more. In Elimination he comes back down, for a teammate or the next round, or it would be a way to get up again | He is in Haven first for a moment |
| Coming into a match that runs: The Clone Warriors, Tag-Team Rumble and Arsenal Unleashed allow it (`joinAfterStart`), the others do not. Whether the live server filled places by itself is not known | The same modes. Who is invited by somebody in it, or looks for the same mode while one of his fireteam is in it, goes into it at once; somebody alone also into one of strangers with bots (`Strikes.running`). He is in the team of his fireteam, else in the one with fewer players, a bot makes room, and who comes back has his numbers (`Match.welcome`) | The client has nothing for coming back. On the loading screen he sees the players, not the bots |
| The Clone Warriors: each day of the event had its character  | The five entries of the schedule go round, one a day | So that it can be played |
| How fast Momentum fills, how long it lasts and what it gives: not known | A zone 50, a kill 34 of 100; 10 seconds with 30% of health and shield as overshield, and 5% of the energy each second | **Ours** |
| How long a match waits before it begins: not known | As long as the film of its map takes, 11 or 14.5 seconds (`TimelineMovieData.movieTime`) and 1.5 more, in all modes; 5 on a map without one | **Ours** |
| Everybody chooses his weapons at the beginning | He has those that he wears; the match begins after the film | The page stays black, see above |
| Tag-Team Rumble: how much the wanted one gets, and who defeats him: not known | 30% of health and shield as overshield, 15% faster; 2 points more | **Ours** |
| Sparks of Light: when they come, how many, and how much they give: not known | Two at once, the next one 15 seconds after one is taken; 1 point, one heavy magazine, half of the energy without the Super | **Ours** |
| Several with the most points: not known | Nobody is wanted until one is ahead | **Ours** |
| When a kill counts as a double one, an assist or a streak: not known | Within 5 seconds (the client counts with the same time); hurt in the last 10 seconds; from 3 in a row on | **Ours** |
| Arsenal Unleashed: whether bots take weapons from the stations: not known | They keep to the cannon and leave the stations to the players | **Ours** |
| Arsenal station timing and pickup distance are not known from live | Use chargeSpeed as seconds before the first spawn and after a pickup (30 or 60). Take within four metres. | **Ours** |
| Arsenal loadout restrictions and pickup UI are not known from live | Fixed character during play, temporary cannon, standard pickup prompt and no station countdown | **Ours** |
