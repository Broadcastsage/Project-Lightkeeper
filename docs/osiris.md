# Osiris (113) as a character of his own

He was never finished, and never playable. With `DRGATE_OSIRIS=1` (off by default) he is in CHARACTERS next to Tan-2, who stays as she is.
The code is `server/osiris.py`, `server/hotfix.py` (`rows`) and a few lines in `gate.py` and `abilities.py`.

## What the client has of him

- How his skills work: `Data.SkillLite.SkillCls.Skill113`, `SkillSpell113`, `SkillEvent113` and `Buff113`.
- `relic113`, his relic, which looks like Tan-2's sword, and form 100 in `SkillLiteTransformData` (his Super, 30 s).
- His Ghost, Sagira (NPC n2298, model n368).

It has no rows for him in `RoleData`, `ReliquaryData` and `RoleReliquaryCfgData`, none for most of his skills in `SkillInfo`, no numbers for
what his skills cost an enemy, and no body, portrait, voice or talents.

The rows of `SkillInfo` that it does have (799, 823, 812, 1703, 1725) are of an older design. `SkillLiteFilePath` files them under
"Abandon": they have no class any more, and choosing a character with them gives a script error (`'NoneType'` has no `FireType`).

## How he gets in

The client has its own way to correct its data: `CommonUtil.BeforeHotfixData()`, new rows in `table.Data`,
`CAReleaseUtils.AfterHotfix(table)`, `CommonUtil.AfterHotfixData()`. `hotfix.rows` makes the code for that, one piece for each row, and
the server sends it with `Account.Hotfix` right after `OnLogin`, before there is a player. The server adds the same rows to its own tables.
A row is a copy of Tan-2's, or of the older skill's, with what is different. Without the variable, a save where he was chosen starts as Wolf.

## His skills, as seen in the game

| Skill | Where | What it does |
|---|---|---|
| 1841 Burn, 1848 Seal | not on a button | only a gesture; what they do comes from a second skill |
| 1842 Burn: Phoenix | first ability | spells 984 and 982; 982 hits every enemy near it, about twice a second each |
| 1849 Seal: Phoenix | second ability | spell 1041; a phoenix. No hit seen. Its class names a healing effect, but no healing was seen or made |
| 1845, 1851 Reflection | not on a button | not tried |
| 171 Phoenix Strike | Super | he burns, hovers and has a sword of fire; ends by itself after 30 s |
| 2203 | fire button in the Super | spells 1178 (hits what is straight ahead) and 1177 (hits all around); 1179 never hit |
| 2204 | first ability in the Super | a dash |
| 2207 | second ability in the Super | a dive, spell 1250; hits all around where he lands |

His punch is that of the Warlocks.

## What is a guess

- **The damage** (`osiris.HURTS`): his spells borrow the numbers of like attacks of Wolf and Attal.
- **The recharge times**: those of the older skills.
- **The buttons**: how the live server offered Phoenix or Reflection after the gesture is not known, so the phoenixes are on the buttons.

## Not done

His own body, portrait, voice, talents and the texts of his skills: all but the names are Tan-2's or missing. A body needs one of the
skeletons of the game; Tan-2's (`a103`) uses `Graph/char/111/base/01.graph` and the parts `char01f123` to `char05f123`.
