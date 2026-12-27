# Osiris (113) as a character of his own

He was never finished, and never playable. With `DRGATE_OSIRIS=1` (off by default) he is in CHARACTERS next to Tan-2, who stays as she is.
The code is `server/osiris.py` (his rows), `server/osiris_fight.py` (how he fights), `server/hotfix.py` (`rows`) and a few lines in `gate.py`,
`abilities.py`, `prologue.py` and `enemies.py`.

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

## How he fights

Burn and Seal are a gesture. For 10 seconds after it the two ability buttons offer how it goes on. All of it lives on one Solar energy of 200,
which the bar over his health shows (passive skill 813): a choice costs 40, 5 come back in a second, 4 with a shot that hits and 4 more
if it is precise.

| Skill | Where | What it does |
|---|---|---|
| 1841 Burn | first ability | the gesture for 1842 and 1845 |
| 1842 Burn: Phoenix | Burn, first ability | spells 984 and 982, a phoenix that returns to its enemies: 5 s from its first hit, 1 s more with each kill, at most 10 s. An enemy is hit at most five times a second |
| 1845 Burn: Reflection | Burn, second ability | spell 1018 hits one enemy and gives him a weak point (state 2711) for 6 s or 6 hits |
| 1848 Seal | second ability | the gesture for 1849 and 1851 |
| 1849 Seal: Phoenix | Seal, first ability | spell 1041; health at once and every second for 7 s (state 2703). Precise hits give more, and 2 s more, up to 15 s |
| 1851 Seal: Reflection | Seal, second ability | a field (spell 1035, state 2824) for 7 s: it strikes and slows up to 3 enemies within 5 m, and he takes 25% less damage |
| 171 Phoenix Strike | Super | he burns, hovers and has a sword of fire; ends by itself after 30 s |
| 2203 | fire button in the Super | spells 1178 (hits what is straight ahead) and 1177 (hits all around); 1179 never hit |
| 2204 | first ability in the Super | a dash |
| 2207 | second ability in the Super | a dive, spell 1250; hits all around where he lands |
| 824 Reckoning | Weapon Mastery | a choice gives 3 stacks (state 2748, at most 10); each shot that hits uses one for more damage |
| 902 Forbidden Words | first trait | 10% less damage for 2 s after a gesture (state 2707) |
| 904 Master's Wisdom | second trait | a gesture makes precise shots 2% stronger for 10 s, up to 10 times (state 2706) |
| 912 | third trait | not known; does nothing |

His punch is that of the Warlocks. The server binds the buttons (`SkillLite_skillData[skill]["button"]`, then `Slot.UpdateSlot`). A button shows
the last skill it was given, so an open choice is closed before the Super gets its attacks: afterwards it would take the buttons back.

The rules come from the [CN Character Lab](https://github.com/criersjs7030-ux/Lightkeeper-CN-Character-Lab) by criersjs7030-ux (AGPL-3.0,
`integrations/osiris/v12`, `90dc08f`), written anew for this server. There he takes the place of Tan-2 in the Chinese client; here he is a character of
his own. Left out: its overlay, tips and practice range, and how it works out by itself whom the phoenix reaches: our client says so.

## What is a guess

- **How the choice is offered, what it costs, and every number above** but the two times of the phoenix (`113_a1_01`, `113_a1_02` in
  `SkillLiteParamData`). The numbers of the first level (`osiris_fight.NUMBERS`) are the Lab's; they grow like Tan-2's.
- **The damage in the Super** (`osiris.HURTS`): his spells borrow the numbers of like attacks of Wolf and Attal.

## Tried

Simulated fights: `tools/test_osiris.py`. In the game (Global Season 7, 1.3.61482375, local emulator, Jiangshi, 2026-12-27), without a script error:
all four choices with their effects, icons, energy and damage, shots at the weak point, the dash and the dive in the Super, the gestures again after it, his
death and return, and his page Relic Abilities with the names and texts of his mastery and traits. The blows of the sword were made, but went over
the enemies, as he hovers: their damage was only seen in earlier runs. Not tried in the game: artifacts 1690 to 1692, which make the
phoenix stronger, and a second player.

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
- The fragment shader writes the five targets the engine lights later. The ambient pass uses a simple local lighting model with the scene tint, a hemisphere term and a soft camera-facing term. The engine still applies its sunlight and shadows.
- The joints of the skeleton: where a bone and its parent move the same point to the same place, in 115 poses.
- Only the nearest body to the camera changes, within 9 m; so another player's or a person's Tan-2 stays (not tried with a second player).

Tried in the game: standing, running, jumping, shooting, the abilities, the Super, first person, Osiris -> Tan-2 -> Osiris, Haven and Jiangshi.
The validation layer has the same complaints with it and without it.

Validation of the revised ambient shader on Global Season 7 (1.3.61482375): the custom body rendered in Haven and in the Training Ground. In a controlled Training Ground session the server set Osiris to 50 of 250 HP as Seal: Phoenix arrived. The normal cast handler restored him to 250 HP. (Seal: Phoenix then gave all its health at once; see "How he fights" for what it does now.)

The character overview uses the local body for Osiris. The optional H113 hotfix writes a local marker while the menu selects him and clears it when another role is selected or the menu hides. The loader checks the known preview draw signatures and hides the stock accessories and entrance effects it recognizes while the replacement is visible.

To use Dawnblade and the KinemIQ idle, build `runtime/osiris/preview.dat` from the fitted local rig, the KinemIQ animation pack and the local Dawnblade GLB. Run from the worktree with Blender 5.2.

```powershell
blender -b model/osiris_rig.blend -P tools/osiris_preview.py -- path/to/Idle_with_a_sword.glb path/to/Dawnblade_espada_80BC8D9C.glb runtime/osiris/preview.dat path/to/KinemIQ_Mannequin.glb path/to/Idle_talking.glb
```

The bake samples `Idle_with_a_sword` at 30 FPS and retargets it to the local body. The twelve-second overview blends `Idle_talking` into the left arm, upper torso and head during the crystal gesture, while keeping the legs and sword arm on the sword idle. The local bake adds a faceted crystal and three fragments. The preview shader animates the feather mantle and adds cool light and bracer highlights as the crystal appears. Dawnblade remains on the right hand. Dawnblade is rigidly attached to the right hand. A textured GLB supplies its base colour, normals, roughness and metalness. When the GLB has an emissive texture, the preview samples it separately and adds its glow without applying it to the whole blade. The earlier untextured preview file is still supported and uses a brass material. The fixed overview camera keeps the model in frame while the stock entrance runs. These assets are local only and affect the overview. Gameplay still uses the engine's own pose and equipment. Without the optional preview file the overview falls back to the last world pose, or to the bind pose if no world pose has been recorded. In first person the legs are Tan-2's. The robe follows the legs, and the glass of the bracers is left out.

Verified on Global Season 7 with the local emulator: the overview showed the custom Osiris body, Wolf and Rossi-11 kept their own previews, and the marker cleared when the menu closed. Burn: Phoenix, Seal: Phoenix and Phoenix Strike displayed the new short or expanded text in Relic Abilities. The stock relic title and demonstration video still appear there. A later Global Season 7 run verified Dawnblade in the overview and different poses across the 2.5-second idle. The stock sword and visible companion no longer appeared in the stable overview. A faint stock lighting or particle effect can still appear. Wolf kept his own entrance after switching from Osiris.

## Not done

The H113 skill rows carry original English short and expanded descriptions in the `tipDesc` and `detailedDesc` fields read by `CharacterUtil`. The Super description covers its transformed slash (2203), dash (2204) and dive (2207). The shared transformed and Warlock melee rows are unchanged. The descriptions say what `osiris_fight.py` does. The demonstration video is still that of another character.

His own portrait, voice and talents are still missing. A body needs one of the
skeletons of the game; Tan-2's (`a103`) uses `Graph/char/111/base/01.graph` and the parts `char01f123` to `char05f123`.

The textured Dawnblade replacement was checked in the Global Season 7 overview with the local emulator. The grip stayed aligned in both captured phases of the KinemIQ idle, and the emissive detail was visible on the hilt. This test covered the overview only.

The twelve-second presentation was tested in the Global Season 7 character overview through the local emulator. The captured sequence shows the left-hand crystal and its blue light ramp, with Dawnblade in the right hand. The mantle moves through small vertex offsets and does not use cloth simulation. The overview lighting is local to this draw.
