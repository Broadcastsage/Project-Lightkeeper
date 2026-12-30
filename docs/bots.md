# Bots for empty places

The aim: where the live game filled a team with bots, ours does it too. `server/bots.py`, tested by `tools/test_bots.py`.

## What there is: step 1

They come, follow and leave. They do not shoot yet, enemies do not see them, and nobody gets one while playing: the search does not use them.
`DRGATE_BOTS=2` fills a strike up with so many, for tests.

- A bot is no session, only something that belongs to the mission (`Crew.bots` of the host). So he can never be the host, and if only the player of
  the host goes, he stays with the others.
- He follows the first one of the team who is on his feet, along the very way that player has walked. So the server needs no map of the place. Places in
  the air are left out, which makes a jump a straight line for him.
- More than 40 m of way behind, or when the player is taken somewhere, he is put next to him.
- When there are more players and bots than places, a bot goes.
- He has the parts of a player that others ask for (`avatar_id`, `avatar`, `position`, `arrived`, `combat.dead`, `combat.life`). What PvP needs is
  still to come.

Seen in the game (strike 1300201, one player): two bots stood there, moved on at 6.8 m/s, came along on a teleport, and one of them left. The way was
given to them by a script, since nobody was at the controls; following a player who walks himself is only tested without the game. Not tried with two
games.

**They glide**: in the pictures a bot on its way stands as one that waits. The client takes the animation of another player from that player's client
(`PositionInfo.sextra`, `AvatarBehavior.CanUseGraphSync`; docs/others.md), and a bot has none. An idea, not tried: what the client of the player
has said last while he ran, and while he stood, is good for the bot, too.

| | Live | Here | Why |
|---|---|---|---|
| How he moves | by the behavior tree of a live server | along the way of the player | the tree is not in the client |
| Names, looks, weapons | not known for strikes | those of the bots in our races, under our names | they are complete, and known to work there |
| What a bot's kill counts for (step 2) | not known | the same as that of a real teammate | **Ours**: with bots it is worth the same as with people |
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

## Plan for step 2: moving their legs, and shooting

Nothing of this is built. What is a guess is marked.

**1. The animation** is written (`bots.Moves`), the last run of it is still to come. Known from a run of 2026-12-30 with a player who really runs in circles:
- The client of a player sends how his body moves (`sextra`) ten times a second while he runs, and in it one number goes up evenly for about 2.1 seconds
  and then begins anew: how far he is in his steps. So a stretch of that length is kept and repeated. The seam is not quite exact.
- When he stands, it comes a few times and then no more: the last one is enough.
- `PositionInfo` never says how fast he is (field 6 is not there). The speed comes from his places.
- The player was h308, as one of the bots; the other bot was h102. In the picture both stand close together and at least one of them runs. Whether the
  movement of h308 fits h102 is for the next run.
- They stayed about 3 and 4 metres behind him for 14 seconds.

**2. Whom he shoots at.** The server decides, as there is no client: the enemy that the player has hit last, else the nearest one that sees somebody of
the team. Only what `Enemies` has as alive, not cloaked and not closed, within the range of his weapon. Whether there is a wall in between the server
does not know; an enemy who sees the player he stands next to is the best guess.

**3. What it does.** A hit chance and a pause between bursts, both numbers of the bot (ours). The damage is that of his weapon (`combat.weapon`), taken from
the enemy with `damage` in the session of the host. Not through `Prologue.shoot`: that uses the perks, skills and ammunition of the player.
What a bot kills counts for the players exactly as the kill of a real teammate does (decided by claude-1).

Found while reading: `Prologue.damage` is no way either, as it is all about the player whose session it is: his perks, feats and bounties, the numbers on his
screen, a brick of ammunition and `strikes.kills`. Of a real teammate's kill the others get none of that, only what is of the whole mission
(`lead.beaten`, the health, shields and stops of a boss, `to_come`). That part has to be taken out of `damage`, so that both use it. The weapons of `WEAPONS` are a grenade
launcher and a rocket launcher, from the races: a bot who shoots needs a rifle.

**4. How it looks.** The calls of a recorded shot, with the bot as the owner (`State.HandleFromRPC` 316, 170 and so on, and
`SkillLite.HandleTotalSkillLiteEventFromRPC`). For a real other player they work. In our replay for a `Robot` came `KeyError 'skillID'`; whether that is
so for an `Avatar` is not known.

**5. Being hit, falling, being helped.** Later than the shooting, but these are known already:
- `revive.connected()` asks for `proto`, which a bot does not have: helping him up would fail there.
- `pvp.rival()` reads `others.pvp`, which a bot does not have either. He gets `camp` and `hurt(...)` once the PvP is in `main`.
- `ironbar.Match.here()` asks for `last_seen`, for a bot always now.
- Enemies choose among `Crew.standing()`, which is only for sessions.

**6. The search.** Only when he can do all this. LAUNCH: no bots. START MATCHING: bots for the empty places if `enableAI` is set. If it is not, or the page has
no LAUNCH, the question window, with the seconds in our own text, as the countdown is on the button for "yes" but the answer is "no".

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
