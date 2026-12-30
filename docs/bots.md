# Bots for empty places

Notes, nothing is built yet. The aim: where the live game filled a team with bots, ours does it too.

## In the client

- **A bot in a team has to be an `Avatar`**, made as `others.show` makes a real player: the `PUBLIC` properties, then its position ten times a second.
  Then it has a body and follows the position. The client also has the class `Robot`, with prefabs in `BasePrefab/RobotPrefab`; our races use it.
  Outside of a race we never got a body for one (below).
- `ActivityRuleData`: `enableAI`, and `enableBotTime`, 14 seconds nearly everywhere. The page of a single strike has a button for the own team and one
  for the search, the page of a random strike only that for the search (#484).
- **A window with a question of our own**: `PlayerSystem.SendSecondConfirm(title, text, seconds, id, yes, no, default)`; the answer is
  `System.SecondConfirmCallback(1 or 0, id)`. The component has to be `PlayerSystem`: with `System` nothing happens. The id has to be a number: with a
  text the client says `ConvertError`. With both right the answer 0 came back after two seconds, when our test script tapped the screen. The
  window itself is not in a picture yet, so that a tap next to it means "no" is a guess.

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
