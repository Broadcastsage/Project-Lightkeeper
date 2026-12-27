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
| 1849 Seal: Phoenix | second ability | spell 1041; a phoenix. No hit seen. Its class names a healing effect, but the client asks for none: the server gives some health back |
| 1845, 1851 Reflection | not on a button | not tried |
| 171 Phoenix Strike | Super | he burns, hovers and has a sword of fire; ends by itself after 30 s |
| 2203 | fire button in the Super | spells 1178 (hits what is straight ahead) and 1177 (hits all around); 1179 never hit |
| 2204 | first ability in the Super | a dash |
| 2207 | second ability in the Super | a dive, spell 1250; hits all around where he lands |

His punch is that of the Warlocks.

## What is a guess

- **The damage** (`osiris.HURTS`): his spells borrow the numbers of like attacks of Wolf and Attal.
- **What Seal gives back** (`osiris.HEALS`): as much as Attal's skill that heals.
- **The recharge times**: those of the older skills.
- **The buttons**: how the live server offered Phoenix or Reflection after the gesture is not known, so the phoenixes are on the buttons.

## A body of the player's own

`loader/src/own_body.c` draws another body in the place of Tan-2's while the player is h113. The body is a file of the player's own,
`runtime/osiris/body.osm`. It is not in the repository and must not be. Without it none of the Vulkan functions for this is hooked, and
one sees Tan-2's body. With a file that is not sound, the log says so, and the same happens.

The file: `u32` magic `OSM1`, version 2, vertices, indices, 68 bones, 44 bytes a vertex, pictures, 1024 pixels a side; the vertices (position,
normal, uv as floats, 4 bones and 4 weights as bytes, `u32` picture: +256 it glows, +512 it is cut out by its alpha); the `u32` indices; the
pictures in RGBA8, two for each material: colour, then normal x and y, roughness, metal. Metres, up +Y, forward -Z, in the rest pose of
Tan-2's skeleton; the bones are numbered as in the body from nearby.

Who plays: the loader asks the emulator (`http://drloader.local/player-role?was=h113`, over loopback), which answers as soon as the
character is another one, or after 5 s. With two games on one emulator the answer is nobody, as neither loader would know which one is its own.

Which draws and which bones: from the [CN Character Lab](https://github.com/criersjs7030-ux/Lightkeeper-CN-Character-Lab) by criersjs7030-ux
(AGPL-3.0), made for the Chinese client. Seen the same in ours (1.3.61482375), 2026-12-27:

| Draw | Indices |
|---|---|
| body from nearby, in three parts | 39021, 4656, 17982 |
| from afar, with 71 bones in another order | 27153, 3360, 6006 |
| first person: sleeves, hands, legs | 12024, 17229, 17814 |
| shadow, 93 bones; the braids' | 3342, 312; 5976 |
| the braids | 28440 |
| the fire in the Super: the same parts once more | shaders `36644d17`, `09bb9647` |

- The body has the vertex shader `3e207b6e` (`a0257461` in first person) and the fragment shader `76e5588e` (FNV-1a of the SPIR-V words).
  Set 0 has the camera and the bones (3x4, from byte 80), set 1 the material with the light of the place.
- The fragment shader writes five pictures that the engine lights later: light from around (a: distance); metal, roughness, occlusion,
  visibility; colour, linear; normal; distance / far. `own_body.frag` writes the same from the same constants, so the light is that of the place.
  A body that brings its own light instead looks right in the snow and blue in Haven.
- The joints of the skeleton: where a bone and its parent move the same point to the same place, in 115 poses.
- Only the nearest body to the camera changes, within 9 m; so another player's or a person's Tan-2 stays (not tried with a second player).

Tried in the game: standing, running, jumping, shooting, the abilities, the Super, first person, Osiris -> Tan-2 -> Osiris, Haven and Jiangshi.
The validation layer has the same complaints with it and without it.

Not done: the character screen still shows Tan-2's body. The client does not say whose page is open, and hers would change as well. In first
person the legs are hers. The robe follows the legs, not the wind. The glass of the bracers is left out.

## Not done

His own portrait, voice, talents and the texts of his skills: all but the names are Tan-2's or missing. A body needs one of the
skeletons of the game; Tan-2's (`a103`) uses `Graph/char/111/base/01.graph` and the parts `char01f123` to `char05f123`.
