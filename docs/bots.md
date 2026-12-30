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
| Distances and speeds in catching up | not known | ours; only the 6.8 m/s are from `RobotPrefab` | |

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
