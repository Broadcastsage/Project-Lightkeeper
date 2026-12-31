# Bots for empty places

The aim: where the live game filled a team with bots, ours does it too. `server/bots.py`, tested by `tools/test_bots.py`.

## What there is

They come, follow, shoot at enemies, are shot at, fall, get up again and leave. `DRGATE_BOTS=2` fills any strike up with so many, for tests.

- A bot is no session, only something that belongs to the mission (`Crew.bots` of the host). So he can never be the host, and if only the player of
  the host goes, he stays with the others.
- He follows the first one of the team who is on his feet, along the very way that player has walked. So the server needs no map of the place. Places in
  the air are left out, which makes a jump a straight line for him.
- More than 40 m of way behind, or when the player is taken somewhere, he is put next to him.
- When there are more players and bots than places, a bot goes.
- He has the parts of a player that others ask for (`avatar_id`, `avatar`, `position`, `arrived`, `combat.dead`, `combat.life`). What PvP needs is
  still to come.

Seen in the game (strike 1300201, one player): two bots stood there, ran after a player who really ran, 2.5 to 4.7 m behind him, came along on a teleport,
and one of them left. Not tried with two games.

| | Live | Here | Why |
|---|---|---|---|
| How he moves | by the behavior tree of a live server | along the way of the player | the tree is not in the client |
| Names, looks, weapons | not known for strikes | those of the bots in our races, under our names | they are complete, and known to work there |
| What a bot's kill counts for | not known | the same as that of a real teammate | **Ours**: with bots it is worth the same as with people |
| How he fights | each of 15 characters has a behaviour of its own (`RobotPrefab`: `BT_RobotCommonCombat_102` and others) | all alike: bursts at the nearest enemy who sees somebody of the team | the behaviours are not in the client |
| How far he sees and shoots | he sees 80 m all around, and likes to be at most 30 m away, some of them at least 10 m (`RobotPrefab`) | he shoots up to 45 m, from where he stands | **Ours** |
| How well he hits | not known | 4 of 10 shots, 5 to 9 shots in a burst, 0.8 to 1.8 s in between | **Ours** |
| Whom enemies go for | not known | the player they see or a bot within 15 m of him: one of the nearest, chosen again every 4 to 8 seconds | **Ours** |
| How often a bot is hit | not known | 35 of 100 shots at him; grenades, blasts and blows as they would reach a player | he has no client to report a hit. **Ours** |
| His health | 250 and a shield of 500 for bots in races | the same; comes back as a player's does | not known for strikes |
| Falling | not known | a player can help him up; if nobody does, he gets up by himself after 20 seconds, next to the player | **Ours** |
| Whether bots help players up | not known | they do not | |
| Distances and speeds in catching up | not known | ours; only the 6.8 m/s are from `RobotPrefab` | |

## What is known of the live bots

Looked up on 2026-12-30. The official patch notes name them four times:

| When | What | Source |
|---|---|---|
| March 2026 | The Iron Games: bots fill the match after 2 minutes if there are 4 fireteams, after 5 minutes if there are 2 | [0312](https://www.playdestinyrising.com/news/20260311/41118_1290660.html) |
| April 2026 | Strikes: they no longer get stuck near the places where a Malevolent Dome or Shinkas come | [0423](https://www.playdestinyrising.com/news/20260422/41118_1297251.html) |
| July 2026 | PvP: bots in Iron Bar, The Clone Warriors, Tag-Team Rumble "and other modes" | [0709](https://www.playdestinyrising.com/news/20260708/41118_1306950.html) |
| August 2026 | Operation Cordon: its bots fight better | [0820](https://www.playdestinyrising.com/news/20260819/41118_1311693.html) |

- They fill a team of three when the search takes too long ([TheGamer](https://www.thegamer.com/destiny-rising-multiplayer-modes-battle-pass-explained-guide/)).
  Somebody who played the closed alpha calls them "somewhat decent"
  ([The Nerd Stash](https://thenerdstash.com/bungie-should-take-a-page-out-of-netease-games-book-with-this-destiny-rising-feature)).
- So they did fight, and walked by themselves: one that only follows would not get stuck at a place where enemies come. That is our conclusion.
- **Not known**: whether they revived anybody, used abilities, how well they hit, how much they had of health, and whether one could do without them.
  Nothing found in English, Korean and Chinese.

## How he moves and shoots

**The animation** (`bots.Moves`). The client takes that of another player from that player's client (`PositionInfo.sextra`, `AvatarBehavior.CanUseGraphSync`;
docs/others.md), and a bot has none. So he does what a player of the team has done. Known from runs of 2026-12-30:
- While a player runs, his client sends how his body moves ten times a second, and in it one number goes up evenly for about 2.1 seconds and then begins
  anew: how far he is in his steps. So a stretch of that length is kept and repeated. The seam is not quite exact.
- When he stands, it comes a few times and then no more: the last one is enough.
- `PositionInfo` never says how fast he is (field 6 is not there). The speed comes from his places.
- What an h308 has done fits an h102 as well (seen).
- **Aiming**: after a shot one byte in it goes from 0 to 99 within 0.1 to 0.2 seconds, and down again after about 0.25: how far the weapon is up. The last moment
  of a shot is therefore no good, and the bots held their rifles low. Kept is one from 0.13 s after the first shot to 0.25 s after the last one: in the recording
  all 19 of those have 93 to 99. As long as nobody of the team has shot, a bot shoots with his weapon low.
  Seen in six pictures of a fight: the h308 bot aims in all of them, the h102 bot in three; in the others his rifle is low. **Why is not known**: both get the
  same pose, which came from an h308.
- **Falling**: after a teleport the player falls the last metres, and his client does not say that he is in the air. A way that goes down more steeply than 45
  degrees is therefore none for the bots; one of them stayed in the air there.

**The shots.** The server decides whom he shoots at: the nearest enemy who fights and sees somebody of the team. Whether there is a wall in between it does not
know. The damage is that of his rifle at the level of the player's weapon, taken by `Bots.hit` and not by `Prologue.damage`: that is all about the player whose
session it is, his perks, feats, bounties and ammunition. What both need when an enemy dies is in `Prologue.enemy_dies`. The client shows a shot
(`State.HandleFromRPC` 316 and 317, `SkillLite.HandleTotalSkillLiteEventFromRPC`) only if the bot has the skill of the weapon, 100001, in `SkillLite_skillData`.

**The search** (`matches.Party.fill`). START MATCHING: bots for the places that are still empty if `enableAI` is set, and they are in the window with READY.
LAUNCH: none. None either in a mode with rules of its own (`strikes.GAMES`, Operation Cordon), except in PvP (below).

Seen in the game (strike 1300201, one player, two bots): three Dregs killed by the bots, the first one before the player had fired; a flash at the rifle of a
bot. With START MATCHING both were in the window with READY, each with a green tick, and came along into the strike.

**Being hit** (`bots.Body`, `Bots.lure`). `Enemies.target` is a bot when the enemy has chosen one. An enemy sees a bot if it sees the player next to him: the clients say
what enemies see, and only of their own player. When he falls, the others get what the client of a player says of himself: `State.HandleFromRPC` 50, and 53 when he is
back. That is enough for the client: it shows his Ghost with "Help!", and begins to help him by itself as with a player (`Revive.BeginReviveOther`). `revive.py` treats him as
somebody who has acknowledged everything at once.

Seen in the game (strike 1300201, one player, two bots, 12 seconds of fight): the enemies had a bot as their target in 61 of 86 looks, and hit them ten times. A script then let one
fall: Ghost, "Help!", the player's client helped him up. The other one, too far away, got up by himself after 20 seconds.

## In PvP

Control, Clash, Rumble, Elimination, Tag-Team Rumble, The Clone Warriors and Arsenal Unleashed.

The live game had them, too: the [notes of 9 July 2026](https://www.playdestinyrising.com/news/20260708/41118_1306950.html) say that bots were added to
Iron Bar, The Clone Warriors, Tag-Team Rumble and other modes. That is one line. It does not say after how long they came, or how well they played.

`server/pvpbots.py`. `ironbar.Match` makes a `Squad` in the session of the host when the search has left places empty (`crew.bots.wanted`). Real players come
first; the bots are dealt to the teams until each is full (six against six, or six who are each on their own). Offline there are only bots.

- **What he does**: to the nearest zone that is not his team's (a zone where mates are going already counts as 20 m farther away), or to an opponent when
  there is none. He shoots at whom he meets. A quarter of his shots hit, with the damage a player's weapon has there (`pvp.costs`). He has the health of
  a match (250/500) and comes back after 5 seconds where the match says (`Match.birth`).
- **Where he walks**: the server knows no walls and no floor. `net()` joins the places that the level scripts have on a map (births, zones, stations: 25 on
  400201, 29 on 400101) by their nearest neighbours. Where players walk is learned (`ground.Ground`) and kept in `walked/` beside the database,
  so later matches know it.
- **The client puts enemies on the ground, but not `Avatar`s.** On a slope between two levels a bot is in the air. So he shoots only where the height is
  certain (`firm`), and takes the learned height where there is one.
- **Kills**: `Dungeon.SyncKillInfo` needs `position` in the message itself, not in `killedInfo`. Without it the client reports `KeyError 'position'`
  (`PVPMainUIBase._ShowTeammateDeadUI`) whenever a mate dies, real or not.

- **Rumble**: everybody is on his own, so nobody helps in a fight. There 45 % of his shots hit (`ALONE`), else a match had about ten kills. With it, matches
  in the test had 14 to 22.
- **The Clone Warriors**: he is the character of the day, as everybody, and his Momentum gives him an overshield.
- **Tag-Team Rumble**: he is somebody else after each death (`Fighter.become`: the client only needs `Role_roleID`, `Reliquary_nowReliquaryID`, `charid`
  and `bodyType`), goes for Sparks of Light, and can be the one who is wanted, with overshield and pace.
- **The host loses the connection**: the match and the bots go on for the others (`Crew.abandon`). If he leaves by the door,
  somebody else takes over the match with its bots ([pvp.md](pvp.md)). Both played with two games and ten bots.
- **Several real players** who did not come together are against each other, as far as that goes; bots fill up both teams. A fireteam stays together.
- **Somebody comes later**, where the mode allows it: one of the bots of his team makes room ([pvp.md](pvp.md)).

In the game, one client each: Clash (400102), Rumble (400104), The Clone Warriors (400220) and Tag-Team Rumble (400221), 75 seconds of play. All bots there, with the
right characters, kills and score; no server error, no error report. Before that Control (400101): READY (11/12), 6 against 6, all eleven with a body, kills and zones in the HUD, the player was hit and killed, the
result with the MVP. No server error and, with `position` in the right place, no error report.

| | Live | Here | Why |
|---|---|---|---|
| How they play | unknown, it was on the server | nearest zone, a quarter of the shots hit, 45 % where all are alone | ours |
| Way | a map of the ground | known places, and where players have walked | the map is not in the packages; they can go through walls |
| In a PvP fight | not known | between two bursts he runs 2 to 4.5 metres aside, where a player has walked, or a bot in this match; else he stands (`Squad.dodge`) | ours; else he is a standing target |
| Slopes | on the ground | can be in the air while running, until a player has walked there | the same |
| Back after | unknown for bots | 5 s | ours |
| Weapons | unknown | one rifle, no abilities or grenades | still to come |
| Names | not known | our own, with [Bot] | ours |

## Still to come

**PvP**: bots are in every mode. They do not throw grenades, use
abilities or take weapons from a station.

**The question window.** If `enableAI` is not set, or the page has no LAUNCH, the player is asked whether he wants bots, with the seconds in our own text, as the
countdown is on the button for "yes" but the answer is "no".

## In the client

- **A bot in a team has to be an `Avatar`**, made as `others.show` makes a real player: the `PUBLIC` properties, then its position ten times a second.
  Then it has a body and follows the position. The client also has the class `Robot`, with prefabs in `BasePrefab/RobotPrefab`; our races use it.
  Outside of a race we never got a body for one (below).
- `ActivityRuleData`: `enableAI`, and `enableBotTime`, 14 seconds nearly everywhere. The page of a single strike has a button for the own team and one
  for the search, the page of a random strike only that for the search (#484).
- **A window with a question of our own**: `PlayerSystem.SendSecondConfirm(title, text, seconds, id, yes, no, default)`; the answer is
  `System.SecondConfirmCallback(1 or 0, id)`. The component has to be `PlayerSystem`: with `System` nothing happens. The id has to be a number: with a
  text the client says `ConvertError`. With both right the window opens with our text. If nobody answers, the answer is 0 when the
  time is over (`default` False), although the seconds are counted down on the button for "yes". A tap on the screen also closed it once, with 0.

## The body of a `Robot`

All in strike 1300201, with one game:

| Run | What was there | Seen |
|---|---|---|
| 2 | a `Robot` | name and dot, no body |
| 3 | `Robot` with all properties of a race bot; the same as h202; the same with the player's weapons | the same for all three |
| 4 | as 3, two of them with their position ten times a second, one also with `BORN_DONE` and `ALIVE` | the same, but those two move along |
| 5 | the test player (`DRGATE_GHOST=1`); an `Avatar` with the same properties, 3 m and 8 m away; a `Robot` with the same properties, without and with `prefabID` | **all `Avatar` have a body, no `Robot` has one** |

- So it is the class: with the same properties, place and positions, only `Robot` is without a body. Why is not known. `AvatarModel.GetModelData` takes
  another graph for it (`…01_robot.graph`), which may have to do with it.
- In runs 3 and 4 we also counted an `Avatar` as "no body". It stood behind the player's own figure in the pictures, so that was most likely wrong.
- With health 0 and the state `Dead`, "Help!" is over a `Robot`, as over a player. Not tried yet with an `Avatar`, nor is shooting.
