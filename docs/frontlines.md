# The Front Lines

Small fights in the open areas of Jiangshi and the Red Sea Rift (issue #368). The client calls them "flash events". Code:
`server/frontlines.py`, tests: `tools/test_frontlines.py`.

## How it goes

Each of the six areas (100201-100203, 100301-100303) has two groups of three small fights, and a boss.

1. A small fight is on the map. Whoever comes near takes part. Its enemies come in waves, most of the time with a strong one at the end.
2. After it the next one begins, somewhere else in the area. After three of them the boss is there.
3. The boss leaves a chest. With a **Front Lines Keycode** (item 5000003, at most six in the bags) the player chooses one of four better rewards;
   without one there is a smaller one. The keycodes are in the weekly rewards of the bounties (`Bounty_Reward_Stage1` to `4`).
4. After 60 seconds it begins again with the other group of three.

Sources for this: the tables below, and for the live game a [guide to the New Light Challenges](https://overgear.com/guides/destiny-rising/new-light-challenges/)
("three mini-quests that culminate in a boss battle", "open the final boss chest"). A search result of
[NamuWiki](https://en.namu.wiki/w/데스티니%20라이징) says that the chest needs a key for the proper reward, and that there are six keys a week; the
page itself could not be opened.

## Boss chest progress

The Handbook (120097) and New Light challenge (30731) use a pair of generic reward
names per destination. The chest grants the actual selected loot and records one
matching receipt. Jiangshi counts for the Handbook. The Red Sea Rift counts for both and for diary entry 30308 (target 93037, three chests).
A key choice without a key records the free receipt, as that is the reward granted.
Multipliers give extra loot and still count as one chest.

## What the tables say

| Table | What |
|---|---|
| `FlashEventBubbleData` | for each area: `normalEventGroups` (two groups of three), `advancedEventIDs` (the boss), `advancedFlashVal` 3 (so many small fights before him), `advancedEventCD` 60 |
| `FlashEventData` | for each fight: `etsName` (its level script), `position`, `eventRange` and `tipsRange` (metres), `eventType` 1 or 2 (boss), `rewardID` |
| `GameplayRewardData` | for each boss: `rof`, `aoe`, `pen`, `imp` (a keycode each, team level 46) and `no_cost` |

Three fights have a wrong `position`: `JSM_Frontline_station_03`, `JSM_Frontline_campus_01` and `JSM_Frontline_campus_02`. The numbers are round, about
twice as large as those of the enemies, the chest and the sign (`闪点定位点`) in the level script, and lie 330 to 630 metres away from them. The client
puts its marks there as well. So the server takes the place from the level script and tells the client (`frontlines.places`, `hotfix.rows`). We do not
know what the live server did with them. In `JSM_Frontline_station_05` and `JSM_Frontline_icefield_03` one group stands more than 100 metres away from
all others, and the chest of `JSM_Frontline_icefield_05` lies 200 metres under the ground: here they come in the middle of the fight.

The rewards bring 5 points of [reputation](reputation.md) for a small fight and 35 for a boss.

51 fights are in `FlashEventData`. Nine of them (`..._Blooming`) belonged to a spring festival. No area names
them in its regular rotation. Prepare requests their scripts too. The [activity shortcuts](activities.md)
offer each complete set of two small fights and a boss as a separate round. The order follows the event
numbers within each area, a local choice since we have no festival schedule. The boss needs two wins here.
The festival boss is an Ogre with a MiniBoss prefab. Its chest has a free option and one paid option
for a single key. After the cooldown the first regular group opens. A player joining an occupied area follows its current round.

All three rounds reached the chest and resumed regular play in simulation. A local client starting 10020208
entered area 100202 and reported entering event range. The complete rounds still need a client playthrough.

## The level scripts

Each fight has one (`JSM_Frontline_station_01`, `RedSea_Frontline_human_Boss_01` ...). `enemies.py` asks for them together with the others when
Prepare runs, so they come from the player's own copy. In them are the enemies (`Monster` with the name of a prefab, and `BatchSpawn`, groups
without one) and, in Jiangshi and for all bosses, the chest (`SceneTreasureBox`). What the graph of a script does cannot be read, so the order of
the waves comes from the names: "2-1" is in the second wave, "敌人第三波" is the third, "初始" the beginning, "增援" a reinforcement, and
a `MiniBoss` or `Boss` comes last.

## What the client wants

- A `WorldDataEntity` in the place, with `flashEventInfo`: `stage` (0 none, 1 playing, 2 old, 3 the boss has begun, 4 the boss is over), `progress`
  (0 to 3) and `events` `{number: {"startTime"}}`. It makes the mark on the map and the range around the fight from it by itself.
- `FlashEvent_joinStatusMap` `{number: 0 apart, 1 near, 2 takes part}` and `FlashEvent_curJoinEventID` of the player: the line on the left of the screen.
- Condition 80117 (`Const.DestinationGameplayConditionID.FLASH_EVENT`): chapter 4 of the story. Before it the client shows nothing, and here there are none.
  80116 is the same for the public events.
- It follows one open fight at a time (`_GetOpeningEvent` takes the first of `events`), and turns to the next one when that begins
  (`OnTrackNextEvent`). So the three come one after the other and not all at once.
- The chest of the boss looks its choices up with `Gameplay_gameplayID` of the player (the number of the fight), `gameplayRewardType` "FlashEvent"
  and `gameplayRewardEnumDict` `{player: [choices]}`. The button calls `SetFEReward(choice)` on the chest, and then the usual end of an interaction.

Without a keycode there are buttons for the basic reward two or three times (`NeedUseSPB` with 2 or 3), for one of the items
5000002 or 5000005. Most other activities have them, too: the flags `double` and `third` in `GameplayRewardData`, with a condition in some rows
(`rewards.py`, `multiplied`; `tools/test_multiple_rewards.py`). The better rewards of a week count each time, as the warning of the client says.

## Different from live

| Here | Live |
|---|---|
| who is in a group without a prefab: three common soldiers of its race | not known |
| the next wave comes when two are left, at most nine at a time, at most twelve in a wave | not known |
| orbs, doors, mines, bombs and places to hold are left out: a fight is won when its enemies are defeated | many fights had such a task |
| the boss is there at the beginning, and the waves come to his help; he dies, and it is over | not known |
| the reward of a small fight of the Red Sea Rift comes at once, its script has no chest | not known |
| the next small fight begins after 5 seconds | not known |
| everybody in the area shares a round, however many | everybody in the area shared it |
