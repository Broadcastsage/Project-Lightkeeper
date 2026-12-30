# Bots for empty places

Notes, nothing is built yet. The aim: where the live game filled a team with bots, ours does it too.

## In the client

- A bot is an entity of the class `Robot`, with a prefab of `BasePrefab/RobotPrefab`. Our races have them already (`races.create_bot`).
- `ActivityRuleData`: `enableAI`, and `enableBotTime`, 14 seconds nearly everywhere. The page of a single strike has a button for the own team and one
  for the search, the page of a random strike only that for the search (#484).
- **A window with a question of our own**: `PlayerSystem.SendSecondConfirm(title, text, seconds, id, yes, no, default)`; the answer is
  `System.SecondConfirmCallback(1 or 0, id)`. The component has to be `PlayerSystem`: with `System` nothing happens. The id has to be a number: with a
  text the client says `ConvertError` (`convert_rpc_args`, fourth argument). With both right it has **not been tried yet**.

## No body: what is known after three runs

Bots next to the player in strike 1300201 show their name and their dot on the map, but no body. Seen in one game each time:

| Run | What the bots had | Seen |
|---|---|---|
| 2 | a `Robot` | name and dot, no body |
| 3 | `Robot` with all properties of a race bot; the same as h202; the same with the player's weapons; an `Avatar` with the player's `PUBLIC` | the same for all four |
| 4 | as 3, three of them with their position ten times a second, one also with `BORN_DONE` and `ALIVE` | the same; those three move along, so positions arrive |

- With health 0 and the state `Dead`, "Help!" is over the bot, as over a player.
- **Ruled out as the only reason**: the position, and missing weapon properties: the `Avatar` had `Equip_weaponUid`, `Equip_showWeaponItems` and
  `Weapon_usingSlot`, all with values.
- **One error each time**: `KeyError 'skillID'` in `WeaponFireSpellLogicContext._GenNewBullet`, from our replay of a recorded shot. It comes after the
  first picture, in which the bodies are missing already.
- **Not checked**: whether somebody made by `others.show` (`DRGATE_GHOST=1`) has a body in the same strike with one game. That tells whether it is the
  way we make them or the place. And whether the model does not load, or is loaded and hidden: the pictures cannot tell.
