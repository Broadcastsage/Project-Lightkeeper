# Shifting Gates

`server/trove.py`, with what the players of a match have together in `rivals.py`, the quests in `contracts.py`, the detectors in `detectors.py`, the Prime Anomalies in `anomaly.py` and `trials.py`, and the
events in `surprises.py`. The tutorial is `lesson.py`. Activities > Season, 7000103 (and 7000101 for high ranks), dungeon 490101. In the client it
is "Trove", `gameplayType` 20.

Six fireteams of three collect Data for eight minutes. Whoever is alone here plays against the clock.

## Against other fireteams

In a three-client test with 15 bots, the client reported a missing `CancelTimer` in `ModelComponent.ClearAll` during cleanup. All three players received results and returned to Haven.

`server/rivals.py`. Whoever starts 7000101 or 7000103 looks for others who want the same (`matches.py`), 18 at most. Who is in a fireteam stays with it. Everybody else is a
team of his own as long as there are camps left (101 to 104, 115 and 116, `ActivityRuleData.teamCamp`), so two strangers are rivals.

The teams are spread over three sectors. So this is not as in a strike, where everything runs in the session of one player (`crew.py`): each has his own
course of the match, in the same copy of the place, and `rivals.Match` has what is the same for all:

- **The clock.** It starts when everybody is there, or after a minute.
- **What chance decides**: the event of the match, the surprise, which bosses come and where, the closed sector, the pools of plasma (`Match.draw`).
- **The score of each team**, with its place. Everybody hears all of them. `preScore` is what the whole team carries.
- **The enemies.** The first one who comes near a group has it, and the others are its guests, as in the open world (`camps.py`). If he goes to another sector it goes on with them.
- **Data on the ground.** Everybody in the sector sees it, and whoever is there first has it.
- **Fighting each other**, once the gates are open. Players keep their own strength, because they fight enemies as well (`Pvp.enter(fair=False)`). A hit takes
  as big a share of a rival as it does in the other matches. Who is defeated loses 25 pieces of Data as always, and a nucleus, and the rivals can take them.
- **Coming back after a lost connection** (`rivals.lost`, `Match.rejoin`). Whoever logs in again while the match has at least a minute left goes from Haven to the bottom of the tower,
  in his old team, and through a gate again. What he has stored, the rivals he has defeated and his kills still count. Of the Data that he carried he loses as much as if he had died, but
  nothing lies there. The clock of the match runs without anybody, so it also works for somebody who was alone. Whoever left by the door does not come back. All of that is ours.

The page with the result counts the rivals that somebody has defeated (`trovePlayerKill`).

The quests are the same for everybody in a sector (`contracts.Deed`): spheres that one has shot are gone for all, the Data lies there once, and who comes
later finds what is left. Points are held together by a fireteam; while rivals stand in one, too, nobody holds it. The weapons under a cover are there once as
well: whoever shoots the cover opens it for all, and each weapon is for whoever takes it first. When the last player leaves a sector, what was begun there
begins anew. That rivals share them follows from the one place that all are in; the rules for a point and for an empty sector, and that "Quest complete" is
only for the fireteam that did it, are ours.

The Prime Anomalies are the same for everybody, too (`anomaly.Fight`). Whoever goes through a gate first has the boss and those who come with him, and the next
ones are his guests, as with the enemies of a sector. All see the same lenses, traps and points of his arena, and anybody can shoot or hold them. If the first one
dies or leaves, somebody else has the fight; if nobody is there, the boss keeps his wounds. The client's list says which fireteams are there (`camps` in
`bossStatus`). One nucleus and one lot of Data lie there. Ours: the boss gets another sixth of his full health for each player who comes, up to six; the weapons
for a fight (skulls, rocket launchers) are there once for each player; and rivals can hold the points of the Shrieker together.

## A match

0. The loading screen draws the event of the match like a wheel. That takes 5 seconds after everything is loaded; then the client says 100 (`Match.SyncMatchLoadingProgress`), and only then the
   server closes it (`Strikes.loaded`), after 10 seconds at the latest.
1. He begins at the bottom of the tower. In his first match the client shows Donovan's film (`iec_trove02_intro`) by itself.
   It keeps `TroveS2IECPlayed_<id of his entity>` in its own settings (`TroveDataEntity.ShowTroveRandomEventTip`), so a character has the same id at every login
   (`gate.entity`). With a new one each time the film came again after a lost connection, and the server did not wait for it.
2. The lift takes him to the top. 30 seconds after the beginning (and the film) the six gates there open. Each leads into another sector.
3. Enemies leave Data. He picks it up, not more than 100, and stores all of it at a Transmission Terminal.
4. Two gates in each sector lead to the other two. They go only one way, and the level script says where in their names, "A1(→B1)".
5. When he dies he loses up to 25 pieces, which lie there for 30 seconds.
6. In the last 90 seconds everything leaves twice as much, and he can carry 200.
7. When the time is over what he still carries does not count. He is on top of the tower, the page with the result comes, and there is a chest.

## Quests

A beacon stands on the right and on the left side of the sector. Whoever starts one has to

- shoot three spheres in the air (8 pieces of Data), or
- find a chest nearby (5), or
- hold a point (8). Now and then a few enemies come.

Then there is another one on the same side. In the last four minutes there is a golden one as well: five spheres (20), or two points (10 each).
Finishing the last part of a golden quest also refills the player's shield once. The client has a golden contract
charge (buff 638) but does not give the shield value there. A full refill at completion is our choice, using the
same shield as the cards.

The names in the level scripts say this: where each thing is, "掉落块8" what lies there afterwards, "10%干扰怪" how often enemies come, and "右1" to
"右4" and "左1" to "左4" in which order they go on.

## Detectors

The server adds all three detector icons to `showIcons` when their clocks start, keeps them across sector changes
and removes them with the clocks. Only the current sector spawns a detector and drops Data.

There is one in the middle of each sector. 75 seconds after the beginning all three begin to work by themselves, for 75 seconds, and throw out seven
pieces of Data every five. Enemies come three times. In the recorded match they did not come back. During a Data Stream they do in the last part.

The level script `S2_Trove_play` has the 75 and the 5 seconds, how far the Data flies (6 to 12 metres) and all places.

## Prime Anomalies and the Data Nucleus

Handbook target 120160 listens for the carrier buff (2454). The first pickup in 7000101 or 7000103 counts,
even if the player drops it later. The tutorial is excluded. Translation and its rewards still require the full carry.

Three minutes after the beginning the client's clock says "Hunt the Prime Anomaly" and shows two bosses. 30 seconds later two gates open in the Ice
Field and in one of the other two sectors, at the same moment. They lead into the Shifting Shrine, an arena high above the sector, with a boss. The
client's clock for them has 165 seconds. One that nobody fights is gone when the last part begins.

A beaten boss leaves 120 pieces of Data and a Data Nucleus. Whoever picks it up has to stay alive for 30 seconds, and then it is translated: it counts
for the result, but there is no Data for it. When he dies before, the nucleus lies there for 30 seconds. After the fight four gates lead back into the sector.

| Sector | Bosses |
|---|---|
| Aeronautic Campus | Captain, Hydra, Walker |
| Ice Field | Ogre, Harpy, Shrieker |
| Arcology | Servitor, Minotaur, Wizard |

They fight like other enemies of their kind. No table says what the Walker and the Shrieker can do: the live server chose. But the client has the
skills (`MS_Walker_Default_00` to `15`, `MS_Shrieker_Default_00` to `04`), and the names of their bullets say whose they are ("Trove_Hive_Shrieker_Boss").
Which ones they use, from how far and how often is ours (`SECRET` in `server/combat.py`). Both stay where they are. `tools/gamedata.py` saves these
skills with `DRGATE_LEVELS=1`; whoever has made the files before needs them once more, or these two do nothing.

### What is special about each of them

`server/trials.py`. The level script `S2_Trove_play` has a folder for each boss with what belongs to his fight. It does not say when it happens and
what it is for, because the live server knew that. So the things, the enemies and their places are the game's, and the rules are ours, guessed from
the things. Mostly it begins when the boss has 60 % of his health left. Then nothing hurts him until the player has done his part.

| Boss | What is in his folder | What we do with it |
|---|---|---|
| Harpy | four Minotaurs, four domes of the Void, an effect on each Minotaur | beat the four |
| Wizard | three phantoms, one of each element; a crystal above her with three orbs and rays; its shards; eleven Hive traps; places for groups | beat the three, then the crystal breaks. Four traps at a time: one pulls the player in and holds him, until he shoots it or for six seconds. At 30 % Cursed Thralls |
| Shrieker | three points to hold, each with a ray to him; places for groups | hold each for six seconds, Acolytes come |
| Hydra | three platforms, a Cyclops and an arc skull on each | beat a Cyclops, take his skull and break the shield with its ray (40 hits) |
| Minotaur | six lenses, an effect on him, a Harpy | shoot the six |
| Servitor | four places called "split" | four small ones come out of it, beat them |
| Walker | five Shanks and then seven, three rocket launchers high up, a fan that carries one there, warning lights | the first ones at 66 %, with the launchers and the fan, the others at 33 % |
| Captain | electric rays, two groups at two heights | they come in turn, all the time, two seconds after one sees where. The client says when the player touches one |
| Ogre | a shield and four balls to throw, but far away from his arena | one four-second shield at 60% health, then damage resumes automatically. The 60% trigger and four-second duration are ours. The balls are unused |

## Events

`server/surprises.py`. `TroveGameplayEventData` has two kinds. One of the first kind is chosen for each match, and the client shows its card at the
beginning (`gameplayEvent`):

| | |
|---|---|
| 1 Proliferating Echoes | who dies loses all of the Data that he carries, not only 25, and half as much again lies there (`extraRatio` 0.5) |
| 2 Data Split | enemies leave twice as much |
| 3 Hunting Ground | a third Prime Anomaly, together with the others |
| 4 Data Stream | the detectors throw out twice as much, and there are some in the last part, too |
| 5 Ammo Emissary | High-Value Targets guarantee heavy ammunition. The normal heavy ammo roll is half as likely during the event (local fraction). The tutorial keeps the ordinary rates. |
| 6 Super Powered | the Super comes back twice as fast |
| 8 Close Range Support | 50% more shield and 10% more damage within 15 metres of somebody of his team |

1 and 8 count for players and bots alike. Their numbers are from the texts of the client ("Lightbearers drop all Data on death, and the quantity dropped is
multiplied by 1.5"; "Lightbearers gain +50% shield and +10% damage bonus when within 15m of an ally"). Ours: that the shield stays as full as it was when the
bonus comes or goes, so nobody gains by going to and fro; that an ally who is down does not count; and that the 10% count on top of cards and artifacts.

7, Lockdown ("half of the map will be locked down"), is not here: nothing says which half.

What the live game says about them. The [notice of 3 November 2025](https://www.playdestinyrising.com/news/20251103/41118_1268688.html) for the season "Vex
Incursion" lists them all by name: five Emergency Modifiers, chosen while the match is made (1, 3, 4, 5 and 8), and three Emergencies (102, 103 and 104). These eight
are the ones with `enable` in the client's table, so only they are drawn here. 2, 6 and 101 work, but never come. Of 1 it says "Lightbearers will drop all of their
Data upon being defeated", of 8 "additional shield and damage bonus while within 15m of an ally", without numbers. The
[notes of 6 November 2025](https://www.playdestinyrising.com/patches/20251106/41119_1269429.html): an Emergency will "last for the entire match". No guide or video
that we found shows the two in a match.

One of the second kind comes six seconds after the beginning (`dungeonEventID` of the `TroveDataEntity`: the client says what it is):

| | |
|---|---|
| 101 Danger Zone | one sector is closed (`destructArea`). Whoever is still there after 20 seconds loses health, and the gates into it are shut |
| 102 Counterattack | in each sector a cover with three weapons under it: rocket launchers in the Aeronautic Campus, Hive swords in the Ice Field, arc skulls in the Arcology. A shot opens it |
| 103 Restricted Submission | the two terminals of each sector are gone, and a third one is open |
| 104 Plasma Trap | pools in each sector that hurt |

The level script `S2_New_Trove` has all places (its folder "突发事件资源"): 58 for pools, three in each sector for the weapons, and the third
terminals. What the rockets and the skulls do to an enemy is in `FixPerkData` (o1027, o1031).

They stay until the end of the match, as the notes say; only 101 goes after a minute. Ours: which pools are there at the same time, how far they reach and how much they hurt, how a closed
sector hurts, what a blow with the sword does, and that he can keep a weapon for 40 seconds.

## Catapults

`TroveParabolaLauncherPad`, two in each sector. The level script has three throws for each, and the names of the states say when: to the Prime Anomaly,
to the detector and to a gate (`Status_state` 1, 2 and 3 << 32). So they throw to the boss while his gates are open, else to the detector while there is
one, else to a gate. The client turns the catapult and makes the flight by itself.

## The tutorial

Activity 7000102, dungeon 490100, level script `Trove_beginner`, for one player. The side quest 20303 brings him there: the mark of its step on the
map (`tempEntrance_type` 3) calls `Task.TryTeleport`. Donovan-17 leads him through everything once. What he says
(`game_Trove_Beginner01` to `038`) tells the course, and the level script has the places:

1. The tower. Then the Aeronautic Campus: Dregs, the first Data, a High-Value Target.
2. A quest: start it at its beacon, hold the point, get 8 pieces of Data.
3. The first Transmission Terminal.
4. The gate to the Ice Field, a catapult, and the door to the Shifting Shrine.
5. The Ogre, his Data Nucleus and its translation.
6. The second terminal, and the top of the tower with the chest.

Ours: which enemies stand in a group and how many (the level script has a Dreg, an Acolyte and a Knight as examples), when Donovan says which line, and
that the nucleus takes 20 seconds and not 30, and leaves 50 pieces of Data. Two rivals wait on the return from the Ogre. The tutorial uses the two Robot roles at the
kill reward markers, with the fireteam bot models and weapon effects. They stand still, shoot within 25 metres every two seconds for 25 damage,
and drop eight Data each. These are local rules. The player can also run past them and bank at B1. If the ambush costs the last Data,
the tutorial drops a replacement at the terminal.

## Rewards

Besides what every activity gives, the chest on the tower has the reward `trove_lv_1` to `trove_lv_5`. The level comes from points (`ConstData`, read from the
running game): 400, 300, 200 and 100 for the first four places, 20 for each defeated rival, and 50 to 550 for what the team has stored (1, 101, 151, 301, 400, 501 and 701 pieces of
Data). The client counts in the same way (`TroveDataEntity.GetExtraRewardPlayerData`). From 200 points on it is level 2, then
400, 700 and 900. In the recorded match 529 pieces of Data and the first place gave the reward of level 6; why is not known.

## Bots

`server/raiders.py`, tested by `tools/test_raiders.py`. Bots take all empty places of the six fireteams, 17 of them if one player is alone, because the
activity has `enableAI` and the live game did the same (16 of 18 players in the recording). Players come first.

- They walk, look and shoot as the bots of the other matches (`server/pvpbots.py`, `docs/bots.md`).
- A bot goes from one group of enemies to the next, and to a terminal when he has enough. He takes Data from the ground after it has lain there for four
  seconds, and now and then goes through a gate to another sector. His Data counts for his fireteam in the same way as a player's.
- After a player starts a point quest, bots within 45 metres can approach, hold or contest it.
  Helpers stay within 45 metres of their player when choosing a point. Players get credit first
  when standing with their bots. A bot that finishes a golden point quest refills its shield.
  The distance and decision to help are local rules.
- Up to two rival bots within 90 metres can head to a working detector in a sector with a player.
  They wait within 15 metres for actual drops. The ordinary four-second pickup delay still applies.
  Deposits and nearby Data take priority. The distances and crowd limit are local choices.
- He shoots at rivals he meets. Who defeats him gets 20 points and finds up to 25 pieces of Data; if he defeats a player, that one loses his in the same way.
- Those in the fireteam of a player go where he goes, help him against enemies that fight already, and leave the Data on the ground to him.
- Enemies choose between a player and the bots near him, as in a strike. If they kill a bot, some of his Data lies there.
- Where no player is there are no enemies. There a bot waits as long as a fight would take, and has the Data that such a group is worth.
- In matches without the game (`test_a_whole_match`, four times) the fireteams of bots stored between 150 and 330 pieces.
- A match goes on, with its bots, when its first player leaves.
- Whoever is still down three seconds after the end is revived: on the map with REVIVE the client never opens the result.

After a player starts a chest or sphere quest, helpers in that camp can take a nearby objective.
Both the helper and its player must be within 45 metres to set out. Helpers split up and wait
two seconds on arrival. A helper within six metres then opens the chest or breaks the sphere through
the shared quest rules. It leaves the Data on the ground. A player can finish the same objective
first. Leaving the sector or moving too far from the target cancels the helper's task.

A helper follows its player into a Prime Anomaly fight, returning with the player on exit. It
appears beside its player at the gate and regroups if separated by more than 20 metres.
It can shoot visible vulnerable enemies, including the boss, without adding a player's share
of health. The player still handles puzzle objects, collects the nucleus and takes it back.
A boss killed by a helper leaves the usual nucleus and Data instead of ordinary enemy loot.

All of how they play is ours: the live bots were on the server. They do not start quests, and
the server knows no walls, so they can run through one.

## Where it comes from

There is a recording of one match of 7000101 (December 30, 2026; six fireteams, 16 of the 18 players were bots). "Recorded" in the table is what
happened there. What is different from match to match cannot be told from it.

| What | From |
|---|---|
| the rules above | the game's own tutorial (`GuideContent` 10055 to 10058, 40068, 40098), and `ConstData`: `TROVE_READY_TIME`, `TROVE_PLAY_TIME`, `TROVE_STAGE_DISPLAY_TIME`, `TROVE_AVATAR_DEATH_DROP_COUNT` |
| where everything stands: the tower, gates, terminals, groups of enemies, the points where one comes back to life | level scripts `S2_New_Trove`, `S2_Born_Trove`, `S2_Trove_monster` |
| what an enemy leaves: 1, an elite 5 | `S2_Trove_monster`: they have the reward `Battle_52`, one piece of Data, once or five times |
| pieces of 1, 4 and 10 | `ItemData` 9200007, 9200017 and 9200010, and buff 1718 (`BuffInfo`, `InitialStackNum`) |
| which enemies there are | the examples in `S2_Trove_monster`, by race |
| how many come, how many at the same time, when a group is there again, which race is in which sector | ours |
| High-Value Targets: who and where | `S2_Trove_monster`. One at a time, a minute between two, and 20 pieces are ours |
| which gate of the tower leads where | ours |
| quests: 6.7 seconds to hold a point alone (15 % in a second), and 8 pieces of Data | recorded |
| quests: seconds until the next one, and when the golden ones begin; that one hit is enough for a sphere | ours |
| that one boss comes in the Ice Field | message ts01166, and recorded |
| that two come at the same moment, 210 seconds after the beginning, announced 30 seconds before; the clock of 165 seconds; that one is gone after 180 | recorded |
| the gates, where they lead, who the bosses are | level script `S2_Trove_play` |
| the nucleus: 30 seconds, and no Data afterwards | recorded. `GuideContent` says 60, and a teammate had carried this one before: maybe half of it was done |
| that one loses the nucleus by dying | `GuideContent`, and buff 2454 (`TrovePredator`) |
| 120 pieces of Data from a boss | recorded. 60 more lay there four seconds before he was beaten; why is not known, and they are not here |
| which bosses come, and in which of the other two sectors; that a boss has a sixth of his health, because two fireteams of three fight him in the live game | ours |
| detectors: all three from 75 to 150 seconds after the beginning, without anybody holding a point, seven pieces at a time | recorded |
| detectors: the enemies | ours |
| that there is one event, six seconds after the beginning, and that Counterattack stays | recorded |

`S2_Trove_monster` and the quests (`S2_Trove_area_1` to `3`) are in no list of the client's tables, so the server names them itself for
`DRGATE_LEVELS` (`tools/gamedata.py`). Whoever made the files before needs them once more: without them, or without one of `S2_New_Trove`,
`S2_Born_Trove` and `S2_Trove_play`, the activity does not open, and the log names the missing file.

## What the client wants

| | |
|---|---|
| `matchData.avatarData` | `troveRank`, or the loading screen stops for good. `gameplayEvent`: a number of `TroveGameplayEventData`. Without it the film never ends for the client, and the page with the result cannot be closed |
| `TroveDataEntity.startTime`, `endTime`, `doubleTime` | the clock; until when everything counts twice |
| `TroveDataEntity.troveScore` | `{camp: {campID, teamScore, preScore, ranking, blueprints}}`. `preScore` is what he carries |
| `TroveDataEntity.showIcons`, `hideIcons` | what the map shows, by the keys of `Ets2Data/TroveMapIconData`. Gates and terminals need nothing, and `hideIcons` takes one away. `showIcons` (`{key: 1}`) is for what comes and goes, the quests and the detectors: with a gate or a terminal in it the client fails, and shows none of the others either |
| `Trove_areaFlag` of the player | 1 Arcology, 2 Ice Field, 3 Aeronautic Campus: opens the list on the left |
| `avatarInfo` of the `TroveDataEntity` | besides what every strike has: `id`, `inSpace` and `level`; without `inSpace` the page with the teams shows only empty places (`TroveScorePopResProxy.setTeamInfo`) |
| `camp` of the player | 101, the first of `ActivityRuleData.teamCamp`. After the match it is 2 again |
| buff 1718 | its stacks are the Data that he carries |
| `OccupyPointPVE` | `statusCode` (`UConst.OccupyStatus`), `entityIDList` with the player, and `CProgress_point`, `_rate` (per second) and `_refreshTime`: the client counts on by itself |
| `Destructible` (a sphere) | `Status_state` 0 is its look, an effect. It needs a `charid`, also an empty one (`s3127`), or the client cannot make it |
| `TroveDataEntity.activeMiners` | `{key: {entityKey, startTime, endTime}}`: the clock on the left. `nextDropTime` of the `TroveMiner`: it opens |
| `TroveDataEntity.bossStatus` | `{key of the boss: {bossID (the same key), bossIcon, bossState (`UConst.TroveBossState`), countdownTime, camps: [camp]}}`. The pictures are called `icon_boss_captain` and so on. `camps` has to be a list |
| buff 2454 | he carries a nucleus: the shield, the clock and the entry on the left |
| `Trove.OnBlueprintSuccess(player, area)` | "... translated a Data Nucleus" |
| `SpaceDrop.PickSceneDrops([ids])` | he has walked over Data (other things on the ground come with `PickDrops`). The answer is `PickSceneDropSuccess(id)` |
| `Interact.OnInteractEnd(1015)` | he has used a terminal |
| `Dungeon.Succeed` | `campRanking`, and 4009 in `avatarInfo`: the Data that he has stored |

The client's own list of the events (`TroveRandomTipsUI.ShowTip`) reports an error of its own at the end of its turning; the card with the event comes
all the same.

## The page: rank, Season Rank, weekly challenges, Talent Deck

`server/research.py`. The client draws all of it from properties of the player, `Trove_` and:

| Property | What |
|---|---|
| `rank`, `rankScore`, `maxRank`, `rankRewards` | the rank (`TroveRankData`), the score, and the ranks whose reward waits (`Trove.GetTroveRankReward`) |
| `seasonLevel`, `seasonExp`, `rewards` | the Season Rank (`TroveSeasonLevelData`), and the levels whose reward waits (`Trove.GetSeasonLevelReward`, 0 for all) |
| `weeklyTask`, `targetData` | the challenges (`TroveTaskData`, `TargetListenData`): 0 in progress, 1 done, 2 claimed (`Trove.GetAllTaskReward`); and how far each is |
| `cardBag`, `cardPages`, `case`, `point` | the cards he has (`TroveCardData`), the four decks, the one in use, and his Research Emblems |

- The four tables come with `tools/gamedata.py`. XP for the Season Rank and Research Emblems are items of the rewards (classes `troveExp` and `troveTalent`).
- A recording has a player with one challenge of each of the four groups, the cards 1001, 2001 and 3001, and 1001 in his first deck. So does a new one here.
  In another one the reward of a rank is claimed.
- The deck opens after the side quest 20303. The fourth place in it needs Season Rank 5.
- A place in a match is worth `baseScore` of the rank, and `streakScore` for one win after the other. That these two are added up, and nothing else, is ours:
  `playScore`, `activeScore` and `eloKValue` are not used. A new season begins at `resetRank`; that its score is the lowest of that rank fits the scores of
  other players in recordings.
- The cards do what their texts say. Adapter (2006): abilities come back 20% faster in the zone of a detector. Boogieman (3001): 15% faster for 20 seconds
  after storing Data, once in 30 seconds. Academic Pirate (3006): 5% faster, too, while he carries a nucleus. Ours: that Adapter is not about the Super,
  that the parts of the damage are added up, how far the zone of a detector reaches (25 m), that Central Excitation gets
  a stack for each enemy defeated while a quest is active, and that an "overshield" fills up the shield. Those about Lightbearers (2001 to 2008 but 2006) have
  nothing to do here.

## Not there yet

- Bots do not initiate quests or enter a Prime Anomaly fight on their own. Sphere hits by helpers have no projectile.
- Verify that the big map displays all three detector markers in the client.
- The original amount and duration of a golden quest's shield, and the walls around a detector.
- Whether the four distant balls belong to the Ogre fight and how they were used.
- Lockdown: nothing says which half of the map is closed, and the client has it switched off.
- The server now sends the selected deck's passive `TroveCardData.addSkills` records during ordinary matches.
  It removes them on exit or deck changes and leaves weapon slots alone. The client effects still need verification,
  including whether they stack with the existing server effects.
- The card Group Work (3004): one second less until he is back. Here the server lets him wait for nothing: he is back when the client asks. Weekly
  challenges that want friends or other players are left out.
