# Osiris (113) as a character of his own

He was never finished, and never playable. With `DRGATE_OSIRIS=1` (off by default; the switch on the launcher's page **Mods**, see `launcher.md`) he is in CHARACTERS next to Tan-2, who stays as she is.
The code is `server/osiris.py` (his rows), `server/osiris_fight.py` (how he fights), `server/hotfix.py` (`rows`) and a few lines in `gate.py`,
`abilities.py`, `prologue.py` and `enemies.py`.

## What the client has of him

- How his skills work: `Data.SkillLite.SkillCls.Skill113`, `SkillSpell113`, `SkillEvent113` and `Buff113`.
- `relic113`, his relic, which looks like Tan-2's sword, and form 100 in `SkillLiteTransformData` (his Super, 30 s).
  Where there is fighting a relic hangs on the back of its character (`AvatarWeaponBase._RefreshCarryWeaponPos`). His does not show there: `carryScale`
  in `BaseModel` is 0.001 for him. In the hand the client sets the size again (`_ResetScale`), so his Super keeps its sword.
  To the player his relic is the bracers that glow on his arms: `osiris.RELIC`, Phoenix Bracers, is the title of his page Relic Abilities, and the sword
  of his Super comes from them. The name is OURS (`BaseModel` calls the unfinished one 亡者之书, Book of the Dead). The model stays the sword, so the
  screen after an activity gets none for him (`hotfix.osiris_result`). The ready room (`MatchEntityManager._CreateRelicForActor`), which the emulator
  does not open, would still show it.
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
| 1842 Burn: Phoenix | Burn, first ability | spells 984 and 982, a phoenix that returns to its enemies: 5 s from its first hit, 1 s more with each kill, 0.5 s with a precise shot (1.5 s with a linear fusion rifle), at most 10 s. An enemy is hit at most five times a second, 10% harder with each second |
| 1845 Burn: Reflection | Burn, second ability | spell 1018 hits one enemy and gives him a weak point (state 2711) for 6 s or 6 hits. Every third hit is an Overload: half of what the last three shots did, once more |
| 1848 Seal | second ability | the gesture for 1849 and 1851 |
| 1849 Seal: Phoenix | Seal, first ability | spell 1041; health at once and every second for 7 s (state 2703). Precise hits give more, and 2 s more, up to 15 s |
| 1851 Seal: Reflection | Seal, second ability | a field (spell 1035, state 2824) for 7 s: it strikes and slows up to 3 enemies within 5 m, and he takes 25% less damage |
| 171 Phoenix Strike | Super | he burns, hovers and has a sword of fire; ends by itself after 30 s. While the phoenix flies, a blow has three of its hits in it, too |
| 171, Eye of Horus | Super, within 8 s after Burn: Reflection | he hovers for 10 s with his own weapon, see below |
| 2203 | fire button in the Super | spells 1178 (hits what is straight ahead) and 1177 (hits all around); 1179 never hit |
| 2204 | first ability in the Super | a dash |
| 2207 | second ability in the Super | a dive, spell 1250; hits all around where he lands |
| 2208 | second ability in the Super, while he stands on the ground | back up into the air |
| 824 Reckoning | Weapon Mastery | a choice gives 3 stacks (state 2748, at most 10); each shot that hits uses one for Phoenix Pursuit, a small phoenix that hurts the enemy |
| 902 Forbidden Words | first trait | 10% less damage for 2 s after a gesture (state 2707) |
| 904 Master's Wisdom | second trait | a gesture makes precise shots 2% stronger for 10 s, up to 10 times (state 2706) |
| 912 Sagira's Echo | third trait | ours, see below |

His punch is that of the Warlocks. The server binds the buttons (`SkillLite_skillData[skill]["button"]`, then `Slot.UpdateSlot`). A button shows
the last skill it was given, so an open choice is closed before the Super gets its attacks: afterwards it would take the buttons back.

The rules come from the [CN Character Lab](https://github.com/criersjs7030-ux/Lightkeeper-CN-Character-Lab) by criersjs7030-ux (AGPL-3.0,
`integrations/osiris/v12`, `90dc08f`, and for the second Super, the echo, Overload, Phoenix Pursuit and the phoenix that grows `integrations/osiris/v40`,
`9d5cbac`), written anew for this server. There he takes the place of Tan-2 in the Chinese client; here he is a character of
his own. Left out: its overlay, tips and practice range, and how it works out by itself whom the phoenix reaches: our client says so.

### The second Super, Eye of Horus

The last attack before the Super decides which one it is: the sword, or within 8 s after Burn: Reflection the Eye of Horus. The skill is 171 both times.
It brings him up by itself (its event 5229). For the Eye the server does not give him form 100, which has the sword, only state 3125, whose end lets him
down again. The client goes into the form all the same when he uses 171, so it hears that he leaves it (`SuperAbility.ExitTransformServer`). That
ends `SkillFloat` and makes him fall, and an event of 2208 from the server changes nothing. So `hotfix.osiris_float` gives `ExitTransform` one more
argument, `HOVER`, with which he goes back into that state at the top of his rise. Another skill on the button does not work: 2208 was tried, and the client drew no button.

- His weapon reloads itself from what he has in reserve, and weak points do not pass: a shot anywhere hits them, and they take more than six.
- First ability: the dash (2204). Second: Burn: Reflection once more, but it makes a Fire Ring, once: 5 s long it burns who is within 4 m, slows him
  and makes shots at him 10% stronger. It opens where the flare meets an enemy, or on the ground that he rose from (15 m ahead if he does not look down); the server works out where that is.
- He takes 30% less damage (in the sword 50%), and with Weapon Mastery a stack of Reckoning comes in each second.

What V40 has and this has not: its pictures (golden feathers, the figure of the echo), its own display for the weak points and the Super, twelve blows
instead of 30 s for the sword, the bigger heals and the numbers. Ours are set by the abilities of the other characters in `SkillLiteParamData`: a choice of
his comes every five or six seconds, theirs every fifteen to thirty.

### He stays in the air in his Super

He rose, sank slowly, stood on the ground after 26 of the 30 seconds and could not get up again (height in the log of the server: -0.005 m
times the square of the seconds). The Super puts him in the state `SkillFloat` (`SkillEvent5184`) without gravity, but
`GravityKeyMotion.SetGravity` makes -0.01 of 0, so that the client still finds out about the ground, and that adds up frame by frame. Three
things were missing:

- `hotfix.osiris_hover` takes the speed that has added up away again, only for the player, only in form 100 and only while the gravity is that
  -0.01: the dive and the dash have motions of their own.
- After a dive he stood on the ground for good. The client has the move for it, 2208 ("back to hovering"), but its table puts it on the jump
  button, and that makes the dash in the Super. `osiris_fight.hover` puts it on the button of the dive while he stands on the ground.
- State 3125 ("113 Super", the first in the `AddLogicEffectList` of form 100). Its end makes `SkillEvent5229` leave `SkillFloat`. Without it he
  went on hovering after the Super, with his gun in his hand; nobody saw that as long as he had sunk to the ground before.
  `Abilities.leave` takes it away at once and does not wait for the next tick, which left him hanging for up to 0.3 s. Measured: `SkillFloat`
  ends about 10 ms after `OnExitTransform`, and he falls 6.5 m in 1.03 s, as gravity -12.8 has it. (Taking pictures of the window makes the game
  three times as slow: do not time a fall while doing that.)

## His weapons

A scout rifle like Tan-2, but a linear fusion rifle (`GunTypeData` 5, the kind of Attal) in the place of her sniper rifle (10). That is OURS: the game
says nothing about his. In `RoleData` it is `heavySlotGunType`, which the client asks wherever it matters (his bag, his page, who can use a weapon), and
`Slot2Weapon`, the one that he begins with: `aw05c01`. Both kinds go into the same slot (`energyType` 2).

`osiris.rearm` sees to saves from before, at the login: the sniper rifle that he began with becomes the linear one, with its level and without its mods
(they are free again). Another sniper rifle goes back into the bag. If he had changed rifles with somebody else, each has his own again.

Seen in the game on 2026-12-28, in a strike: he draws it, aims, charges, fires, reloads and hurts enemies; his page and his bag show
linear fusion rifles only, and a Solar one from the bag could be put on. Old saves only in `tools/test_osiris.py`.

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

The second Super, 2026-12-28, in a strike, with Osiris from the mod: he rises with his gun, hovers for the ten seconds about 3.5 m up (he sinks 0.3 m) and comes
down; the magazine stays full and the reserve pays; shots at the weak point, Overload, the dash, another weapon, the Fire Ring with its five hurts, and the
echo with its golden figure. The phoenix grew from 107 to 149. The sword as before, ended early with the button in the middle. Phoenix Pursuit, the
sword with the phoenix in it and the echo of the sword: only in `tools/test_osiris.py`.

## Nothing of Tan-2's stances

Twilight Shift (1815) turns Tan-2's abilities around: Sunset (1814) and Sunrise (1813) change places. His row in `ReliquaryData` is a copy of hers, so
what is not said there is hers. In a fight none of that reaches him: `skillPairDict` is empty, the client's own code for the stances asks for relic 104,
and the server's for `h104`. Tried in Jiangshi, with the character changed by the server in the middle of the game: Sunset and Twilight Shift as Tan-2, then
Osiris; from his Super to her, and from her Super to him; a choice that was open when the Super began. Each time he had Burn, Seal and Phoenix
Strike, and they did what they should.

What he did have of hers was only to be seen, and is gone:

- Burn had the icon of Twilight Shift (`104c1`), and pressing it gives both buttons other abilities, as his kit does. Now it is `308p2`.
- Her six talents, which speak of Duskstar and Dawnstar. In their place there are six of our own (113001 to 113006), see below.
- What comes after her talents (`halo_0` to `halo_6`). Without them the client leaves that part out, as for most characters.
- Ascend, with a text about her stances. It has a row of our own, too (113007).

## His talents, third trait and Ascend

The game has none for him, and what trait 912 was meant to do is not known. **All of this is OURS**: names, texts, rules and numbers
(`osiris.TEXTS`, `osiris_fight.py`). Each one builds on something that he does already.

| What | What it does |
|---|---|
| Trait 3, Sagira's Echo | an enemy who falls with the weak point gives 20 Solar energy |
| Talent 1, Tireless Wings | Burn: Phoenix deals 25% more damage |
| Talent 2, Many Paths | a choice after Seal within 10 s of one after Burn gives 15 Solar energy back, and the other way around |
| Talent 3, Foreseen | the weak point lasts 2 s longer, and hits on it deal 30% more |
| Talent 4, Sunlit Ward | each strike of the field heals him by 25, growing with the level of Seal |
| Talent 5, Dawn Without End | each enemy who falls to Phoenix Strike makes it 5% longer, at most 40% for one use |
| Talent 6, Rebirth | a hit that would kill him leaves him with 30% of his health, all his Solar energy and the healing of Seal: Phoenix; nothing hurts him for 1.5 s. Once every 120 s, also if he goes to another place in between. An abyss still kills him. And when one of his Supers ends, an echo repeats his attacks of its last 4 s, each 4 s after it was, with half the damage; if whom he had hit is dead, the nearest one gets it. The Lab has this at a second press during the Super, but in the sword that button ends the Super, in the client itself |
| Ascend | for 6 s after a choice he deals 8, 10, 13, 16 or 20% more damage: the numbers of Jaren's (`303_prime_1`) |

The others pay for talents with their Light Crystals, which come from draws. So that nobody needs luck for his, he has a crystal for each of the team levels 10, 20,
30, 40, 50 and 60 (`osiris.CRYSTALS`). They are not in a bag: the server counts them (`relics.crystals`) and tells the client the number in
`Reliquary_specialityItemDict`, where the Talent Tree looks. Those from the draws (below) come on top, and are only taken when none of the
others is left. Ascend takes the universal condensate, or his own from the draws.

The sixth talent also brings a moving portrait. He has one of his own if his pictures are there, see below ("The one that moves"); without them his usual one stays.

Tried in the game: all six talents taken on their page, with the crystals counted down; the pages of the third trait and Ascend; Rebirth (30% health, 200
Solar energy, and a second hit within 120 s kills). The other effects were only seen in the simulated fights of `tools/test_osiris.py`.

## A body of the player's own

`loader/src/own_body.c` draws another body in the place of Tan-2's while the player is h113. The body is a file of the player's own,
`runtime/osiris/body.osm`. It is not in the repository and must not be. Without it none of the Vulkan functions for this is hooked, and
one sees Tan-2's body. With a file that is not sound, the log says so, and the same happens.

The file: `u32` magic `OSM1`, version 2, vertices, indices, 68 bones, 44 bytes a vertex, pictures, 1024 pixels a side; the vertices (position,
normal, uv as floats, 4 bones and 4 weights as bytes, `u32` picture: +256 it glows, +512 it is cut out by its alpha, +4096 it is only light over the rest, +8192 with that: it is the glass of
the bracers, +16384 the glow around it, +32768 a piece of the helmet, +65536 his sword); the `u32` indices; the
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
| at a middling distance the head is other pieces | 6720, 6924 instead of 6006 |
| first person: sleeves, hands, legs | 12024, 17229, 17814 |
| shadow, 93 bones; the braids' | 3342, 312; 5976 |
| the braids | 28440, from farther away 21516 |
| the fire in the Super: the same parts once more | shaders `36644d17`, `09bb9647` |

- The body has the vertex shader `3e207b6e` (`a0257461` in first person) and the fragment shader `76e5588e` (FNV-1a of the SPIR-V words).
  Set 0 has the camera and the bones (3x4, from byte 80), set 1 the material with the light of the place.
- The fragment shader writes the five targets the engine lights later. The ambient pass uses a simple local lighting model with the scene tint, a hemisphere term and a soft camera-facing term. The engine still applies its sunlight and shadows.
- The joints of the skeleton: where a bone and its parent move the same point to the same place, in 115 poses.
- Only the nearest body to the camera changes, within 9 m; so another player's or a person's Tan-2 stays (not tried with a second player).

Tried in the game: standing, running, jumping, shooting, the abilities, the Super, first person, Osiris -> Tan-2 -> Osiris, Haven and Jiangshi.
The validation layer has the same complaints with it and without it.

Validation of the revised ambient shader on Global Season 7 (1.3.61482375): the custom body rendered in Haven and in the Training Ground. In a controlled Training Ground session the server set Osiris to 50 of 250 HP as Seal: Phoenix arrived. The normal cast handler restored him to 250 HP. (Seal: Phoenix then gave all its health at once; see "How he fights" for what it does now.)

The character overview uses the local body for Osiris. The optional H113 hotfix writes a local marker while the menu selects him and clears it when another role is selected or the menu hides. The loader checks the known preview draw signatures and hides the stock accessories and entrance effects it recognizes while the replacement is visible. Some of those effects (the trail of Tan-2's sword, the smoke of her entrance) are drawn with `vkCmdDraw`, not `vkCmdDrawIndexed`: `vk_follow_hook` has to hand out both, or they stay on the screen although their shaders are in the list. Character Lab hooks both as well, and its list of shaders is the same.

That list also took away what is behind him, so that he stood in the dark. The orange light on the floor, the band of the horizon and the haze are the stage's own, as for Wolf, but in the Global client they have the same shaders as threads, beams and trails of Tan-2's. (Character Lab paints no background: what its video shows is the stage of the Chinese client.) `own_body_backdrop` tells them apart:

| Vertex / fragment shader | Backdrop | Tan-2's |
|---|---|---|
| `4a3adc11/f7fa2d2c` | light on the floor, 6 vertices | other counts |
| `57dc2e3e/54c92ac5` | horizon, 504 indices | other counts |
| `95a6416d/92fc2a6e`, `ea88678f/92fc2a6e` | haze: float 11 of its material (set 1, 100 bytes) is 0.2 | trails: it is 1 |

The floor is nearer to his camera than his feet and would cover them, so these draws get a viewport whose depth ends at 0.001 (the depth is reversed: 0 is the far end).

Her entrance is left out where it begins. `CharacterUIManager.PlayMontageAnim` plays what `fightMontage` in RoleData names (`ui_tayn` for Tan-2), and nothing if that is empty, as it is in his row in `server/osiris.py`. Hiding its draws one by one was not enough: it also moves the camera of the stage and darkens it for seconds.

For his idle there, build `runtime/osiris/preview.dat` from the fitted local rig and KinemIQ's animation pack (CC0). Run from the worktree with Blender 5.2; with a third path it also draws a few of the poses.

```powershell
blender -b model/osiris_rig.blend -P tools/osiris_preview.py -- path/to/KinemIQ_Free_Animations_CC0_GLB.zip runtime/osiris/preview.dat [picture.png]
```

The idle is that of Character Lab: twelve seconds at 30 FPS, without a sword. The body is `Idle_relaxed`; `Idle_talking` gives the gesture of the left arm. He stands with his arms at his sides. From 2.35 s the left hand comes up, palm up; from 3.19 to 4.17 s a crystal with four faces forms over it and he looks at it; from about 6.9 s it breaks into 144 shards and dust, which are gone at 8.42 s; at 9.42 s the arm is down again. The retarget in `tools/osiris_preview.py` follows the Lab's `profiles/h113/preview/motion.py` and `presentation/idle.h`. Ours: how he stands with his arms down (`STANCE`, `CURL`), set by eye after a video of the Lab's.

`lamp()` in `own_body.c` tells the shaders where the crystal is (row 252 of the slot) and whether it comes apart (row 253); `own_body.vert` makes the crystal, its shards and the movement of the feathers, `own_body.frag` its light on him. The game multiplies the light with the colour of the surface, which left the crystal and its light on his dark clothes almost black, so the shader gives the brightness as light and the hue as colour. They are 1.8 times as bright as the Lab's numbers, by eye.

The light on him there is the Lab's too (`studio()` in `own_body.frag`, after its `profiles/h113/render/model.frag`): a cold lamp from the right, a warm one from the left, violet from above, and a sheen of its own for black cloth and feathers. He is written as a dark surface in a strong light, so that the lamps of Tan-2's stage add little. The strength of it all, and more colour for the coat, its gold and its tips, are ours, by eye after the Lab's video: its model has a colour on each part and ours has not. The coat's tails are cut out by their alpha like the feathers, but are not lit like them, so the shader goes by the numbers of the pictures: 1 and 10 the coat, 9 the feathers. With another `body.osm` those have to change. What is behind him is described above; in the video it is a little redder and more uneven than ours.

The camera is the game's, and so is the way he faces: `own_body.c` takes both from the constants of the draw, as for the body in the world. So he can be turned by dragging and brought nearer with the wheel, as
the others can, and each page of the menu has its own distance. (Until 2026-12-28 he had a fixed camera, from the time when the entrance of Tan-2 moved that of the stage. The client turned a body that nobody saw.)
Our idle looks the other way than the game's bodies, so it is turned by half a turn. The lamps stay where they are when he turns. As long as the entrance film of a character plays, the client allows neither; he has none.

All this is only for the overview: elsewhere he has the engine's own pose and equipment. Without the file the overview falls back to the last pose in the world, or to the bind pose. A file made by an earlier version, with Dawnblade in his right hand, still loads, but without its crystal. A file without vertices of the crystal has no light of it either, so an idle whose hands are elsewhere can leave it out (three vertices in one place will do); the light of the stage and the feathers need twelve seconds, or a multiple of them. The crystal comes in the last twelve, at the times above. A file has at most 600 samples: 24 seconds at 25 FPS. In first person the legs are Tan-2's. The robe follows the legs.

### After an activity

The film of the most valuable player and the results screen after it have the body of the menus: pieces of 15762, 16899, 17814, 1152 and 4656 indices, and
the braids. Unlike in the overview he does what the game's body does there, so his bones have to be found in theirs. Each piece has its own: `g_stage` in
`own_body.c` says which piece and which of its bones each of ours is. How it was found (2026-12-28, 100 poses of the film and the results screen):

- 4656 is also a piece of the body in the world. Its bones that move as ours do there are known, and with them their like in the other pieces: 14.
- The others follow along the skeleton. Two neighbours move their joint to the same place in every pose, and where the joints are was measured before. All are within 2 mm.
- Two bones of the feet are there twice, and the last bone of the left middle finger did not move against the one before it: it is the next in the order of the piece.

So that Tan-2 stays herself in the menus while the player is Osiris, the client says when these screens are there (`hotfix.osiris_mark`: `film` in the file that
has `h113` for the overview). The shadows of her body are left out, as they would lie on his.

The film is that of Tan-2, with the sword of his Super (below). The client takes it from `fightMontage`, which is empty in his row so that he does not come in
with it on the character screen; until `hotfix.osiris_film` there was nobody to see. Not tried: other players on the results screen, where only the nearest body changes.

### In films

The films of strikes and missions that show the player's character have the same body as the film above. Where the braids are not one piece of 28440 indices,
her head is one of 17982. `hotfix.osiris_films` marks the time from `MovieComponent._OnEnterMovie` to `_OnLeaveMovie` in the same way, except in the films of
Tan-2's own missions (`tan2` in the name), where she is there herself, and in what the menus play (`ui_...`). In a film with only one such body it is his however far
away; with more than one it is the nearest. Seen 2026-12-28 in `iec_strike2_intor`. Other films were not tried, among them those of missions.

### His sword

The sword of the Super and of the film is one mesh of the game, that of Tan-2 (24264 indices, shaders `241f254f` and `0b1ed367`, constants of 6320 bytes: the eye
at float 0, its three bones from 16 on, camera and world from 1552 on). If `body.osm` has a sword (+65536), `sword()` in `own_body.c` draws it there; without one the
game's own stays. It is in the space of the game's: the grip at 0, the blade along -Z, the guard along X, moved by bone 0 (in the Super that one turns it, in the film
it does nothing; the other two fold the guard). Its fire and its shadow are the game's draws with our mesh, its outline is left out. Another Tan-2 has the same
sword, so ours is only for one within 3 m of where his body was drawn in this picture or the last; it has the light of his body. In the menus Tan-2 keeps hers.

It is put into the file with

```
python -I tools/osiris_sword.py body.osm sword.dat out.osm
```

where `sword.dat` is a preview with a sword in it, as `tools/osiris_preview.py` made them until 7f0cc78. The model is a Dawnblade of Destiny 2, for the player's own use only.
Its own light is no more than three lines on the guard, so the tool marks the blade in that picture and `own_body.frag` makes it burn like the bracers.

Seen 2026-12-28 in a strike (the Super, standing and striking) and in the film.

### The light of his bracers

In Destiny 2 (the files of build 86657) this is no particle effect: his entity has no sequence player, only that of his golden reflection has one. It is
two materials of his model, drawn over it:

- **Rings and signs** at the elbow, the wrist and the knuckles: one picture, added as light. With `t` the picture and `q = (1 - N.V)^2`, the tint is
  `c = (.569, .558, .591) + q * (-.493, -.100, .012)` and the light `t * (c + t - 2ct) + ct`. It does not move by itself; it goes from white to cyan as one looks along it.
- **The glass** around the forearms and its tubes: a picture of facets, whose place is shifted by a second one. They move up by 0.1 and 0.05 of a picture each second
  (so all of it repeats after 20 s, `CLOCK` in `own_body.c`), the second at twice the width. The tint goes from `(.569, .558, .591, .4375)` to `(.028, .170, .224, 0)` with
  `min(1, 2.5 * (1 - N.V)^2)`. It is grey there. Ours is fire behind the
  facets: two layers of the same picture that move against each other, a wave that runs through, and around the glass a second shell of it, 11 mm further out, as its glow.

`over()` in `own_body.frag` does both. The game lights its five pictures later and has no place for light that is only added, so `own_body.c` makes a second pipeline (`look.over`)
that blends into two of them, the light and the colour, and leaves the depth and the others as they are. This takes the feature `independentBlend`, which `own_body_features` asks for;
on a GPU without it the bracers have no light. This pipeline must leave the stencil alone too: in first person the game draws the arms first
and keeps the world out of what they marked, so that light beside the arm left a hole of the sky's colour. The brightness (`BRIGHT`) is by eye. In `body.osm` both follow the bones of the metal and the glove under them: with one stiff bone for each piece
the rings sink into the bracer when the wrist bends. The Super's fire and the shadow leave them out.

### Sagira

The client has the model of his Ghost (`g_sagira_shell_lv1`), but only for somebody to talk to: NPC n2298, model n368, with `ghostRefRoleID` h113. What a
character has with him is an item of the wardrobe (`RoleData.ghostID` -> `DressData.ghostID` -> `BaseModel`), and he had that of Tan-2. So there are three
more rows: item 6110113, which only he can wear, and model g1113, a copy of g1028 (the Ghost of Ikora: the same skeleton, eye, lights and effects) with the
shell of Sagira. It needs no file of the player's.

The page of his looks takes the Ghost from `Role_roleData[role].dresses`. Without one there it shows that of Wolf, for every character, so the server
now always names it (`Wardrobe.props`). In the inventory of Ghosts one's own is not listed; that is so for all characters.

On the character screen a Ghost comes by from time to time, at times of its own, for about fourteen seconds. It is bound to the root of the character
(`RoleActor.NeedAttachGhost`, `ViceWorldRole.py`) and its way is in its animation, made for Tan-2: twice it comes down where he has his hand and the crystal of
his idle, and it was seen between the two. `osiris_ghost` in `server/hotfix.py` gives that binding (`instance.Tach.Transform`) 20 cm outwards and 25 cm up,
for him only, so she looks at the crystal from beside it.

Tried in Haven: she is above his hand in the Ghost menu and beside him on the page of his looks, and Wolf has his own there. Not tried: his death, where
the Ghost stays behind, and scanning.

### Without his helmet

His head is whole under the helmet, with beard, teeth and ears, and there is only this one: no other model in those files has his face. The golden mask with the hood's feathers, the hood
(a loose piece of the torso), the cloth before his mouth and the feathers of the collar that lay on the hood are marked in `body.osm` (+32768), and `own_body.c` draws them last of what is solid, or not at all.

He follows the game's rule for all (`AvatarHeadComponent.InitIsWearHelmet`): in the world the helmet is on wherever there is fighting and off where there is none (`NonCombatArea` in SpaceData, as in Haven),
whatever the player chose. The button on the Overview page is only for the character on that screen: `CharacterRequest.RequestShowHelmet` calls `Dress.SetHelmetShowFlag(role, on)`, which `relics.py` keeps as `showHelmet` of the character.
The loader hears of it where it asks who the player is: `osiris.who_plays` puts `-bare` behind `h113` for the world and `-menu` for the character screen, and answers at once when it changes. His pictures keep the helmet.

Verified on Global Season 7 with the local emulator: the overview showed the custom Osiris body, Wolf and Rossi-11 kept their own previews, and the marker cleared when the menu closed. Burn: Phoenix, Seal: Phoenix and Phoenix Strike displayed the new short or expanded text in Relic Abilities. The stock relic title and demonstration video still appear there. The idle was looked at over its whole twelve seconds, right after the screen opens, and after a change from Wolf to Osiris: no effect of Tan-2's is drawn over him any more, and Wolf keeps his own entrance. The backdrop was looked at when the screen opens, for eight seconds after a change from Wolf, and against Wolf's own.

## His pictures

The game has no pictures for him, and it finds one only by the names in its own index (`resource.repository`). So he borrows the names
of fourteen pictures that no table and no code of the client uses any more, and the loader puts his into them on their way to the GPU
(`loader/src/portrait.c`), as it does with the logo (`title_logo.md`). Tan-2 keeps her own.

| Field, of `RoleData` if nothing else is said | File in the zip of pictures | Its place | Size |
|---|---|---|---|
| `newRoleIcon`: the list of characters, the corner of the screen in a fight | `role_head_yx_h113` | `role_head_centurion` | 148x148 (that of the others is 140x140) |
| `newRoleIconN`: rankings | `role_head_n_yx_h113` | `role_h403` | 148x148 |
| `roleIcon`, with a frame: bag, teams | `role_yx_h113` | `role_h402` | 148x148 |
| `newRoleIcon` and `_xs`: who has a weapon | `role_head_yx_h113_xs` | `icon_creation_305` | 52x52 |
| `gachaImage` | `gacha_yx_h113` | `bg_et_cs_wp_share` | 2048x2048 (2048x1996, the last lines are empty) |
| `roleBodyImg` | `cloth_yx_h113_0001_xl` | `cloth_yx_h303_t1_0001_xl` | 632x1080 |
| `roleCardPortrait`: duels | `score_yx_h113` | `card_l_Donovan17` | 1476x1916 |
| `rolePortrait` | `dec_strategy_yx_h113` | `bg_event_reappearday_book01` | 804x956 (1000x1200) |
| `img_card` | `img_card_yx_h113` | `bg_clan_create_flag` | 624x1272 (292x596) |
| `driftbottleIcon`, `energySquadIconNew`: the page with comments on him | `img_story_rj_yx_h113` | `bg_event_roletopic_yx_h312` | 956x1140 (900x1080) |
| `icon` in `DestinyCardData`: his card | `card_yx_h113` | `card_Ata` | 312x480 |
| who is chosen for a draw (no field, `GachaUtil.GetOptionalRoleAvatar`) | `gacha_role_avatar_yx_h113` | `icon_battlepass_advanced` | 324x332 (192x196) |
| the tab of that draw (`GachaUtil.GetOptionalRoleTabImg`) | `tab_gacha_role_yx_h113` | `bg_event_tab09` | 340x168 (348x168) |
| his moving portrait (see below) | `avatar_anim_yx_h113` | `card_l_Pandora7` | 1476x1916 |

In brackets, the size that the others have: no unused picture has it, so one of nearly the same shape (within 2.5%) takes its place.
Four of them turned up in the 4151 layouts of the interface, which were looked through later: `bg_clan_create_flag` (`OG_Clan_Create`),
`bg_event_roletopic_yx_h312` (`OG_Event_RoleTopic_Bg312`), `bg_event_reappearday_book01` (`OG_Event_ReappearDayProgress`) and `card_Ata`
(`IG_CardBattle_CardSlotL`, where a card of the duel most likely takes its place). If the game still opens these pages, they may show Osiris while
the mod is on. This was not tried.

The loader knows a picture by what is in it, not by its name, so a borrowed one must not exist twice. `gacha_yx_210`, the first choice for
`gachaImage`, is the same as `gacha_yx_h210`, and Cassian looked like Osiris in the draws. Of the fourteen now none has a twin. 728 other textures of
the game are 2048x2048 as well: the loader reads each of them once more when it is loaded.

There is no unused picture with a name that ends in `_xs`, so `hotfix.osiris_small_picture` gives another name for that one. Two places of the
client add `_xs` by themselves (`ItemRole.SetData` and the characters recommended for an activity) and find nothing.

The file is `runtime/osiris/portrait.dat`: `OPT6`, then the pictures in BC7 (mode 6, with alpha) in the order of the table. `tools/osiris_mod.py`
makes it from a zip of PNG files with the names above; `test_pictures_agree` compares the lists of the tool, the loader, the server and the
launcher. The pictures are not in this repository. The server only uses the names if the file is there (`osiris.rows`); without it he has the
pictures of Tan-2. As with the logo, it needs a GPU without ASTC and a copy of the game with BC7 textures: elsewhere the borrowed pictures would show.

Seen in the game on 2026-12-27, with no script error: the list of characters, the corner of the screen, the page with comments
and his card. That of a duel was put in its place when one began (the log says so), without a look at it. The other big ones, `role_h403` and `role_h402` were seen by giving their names to other characters in the list for a moment, not in their own places. Not seen: the one of 52x52.

### His texts in the languages of the game

The client has files for eleven languages, but only lets one choose five (`SUPPERT_LANGUAGE_SET` in `Public.Localize`): Chinese (simplified `cn` and
traditional `hk`), English, Japanese and Latin American Spanish. The game's own texts are complete in these; of Korean, French, German, Russian and
Portuguese there are only the few of the patcher. The texts in our rows are English. The mod may bring the others, as `osiris/texts.json`:
`{language: {the English text: how it is there}}`.

- `server/osiris.py` (`texts`) takes the languages that it knows and, of each, only texts that Osiris has. So a mod cannot change other texts.
- `hotfix.osiris_texts` gives them to the client's own way to correct texts, `LocalizeManager.SetHotFixData({number of the language: {key: text}})`.
  It keeps them for all languages and puts those of the chosen one in place, also when the player changes the language in the game. A key is what
  stands in the table, usually an ID, but any text will do: for him it is the English one. One that is missing stays English.

`tools/osiris_texts.json` has the translations, which are ours, with the game's own words where it has them (Phoenix Strike, Eye of Horus, Solar,
precision hits). `tools/osiris_mod.py` puts it into the zip. Who changes an English text in `osiris.py` has to change it there as well:
`test_texts` compares them, and the numbers in them. Seen in the game in all five languages, on the pages of his relic, also after a change
of the language there; the draws, his card and the items were not looked at.

### His mark on an enemy

The weak point of Burn: Reflection has an effect of its own in the client, `e113a1_weakness` (`Buff2711.OnStart`), but its row in `BaseModel` leads
to the purple star of Umeko, `310_ht_void_a2_weakness`. Her row is `e310a2_weakness`. The star is made of 19 textures that other effects have, too,
so none of them can be changed. The mod may bring a picture instead, and then:

- `server/osiris.py` (`rows`) gives only his row another effect, `Effect_raid/raid1/item/Raid1_UI_plane01`: one flat picture that faces the camera,
  twice as wide as high, with one texture that nothing else has (`RAID1_UI01`, 512 x 512). No table, script, level, graph, montage or prefab
  names it. (`ghost_icon01_renwu` looked free, but `Graph/scene/3003.graph`, the graph of every Ghost, has it.)
- `loader/src/portrait.c` puts the player's picture into that texture, in each of its eight sizes.

The file is `runtime/osiris/mark.dat`: `OMK1`, then the picture in BC7 from 512 x 512 down to 4 x 4. `tools/osiris_mod.py` makes it from
`mark_yx_h113.png` in the zip with the pictures; 80% of its alpha is kept, so that one sees the enemy through it. Without the file he has the star.
Like his pictures, it needs a GPU without ASTC and a copy of the game with BC7 textures: elsewhere the panel of the raid would show.

The client puts the weak point, and the mark with it, somewhere else each time: `AddWeak` draws how far to the side (up to about one body) and how
high with `random.uniform`. `hotfix.osiris_mark_place` gives that module a `random` that always says the middle, so both are in front of the
chest and the head. This is ours and not the game's: the weak point is easier to hit. It does not need the picture. Seen on several marks and
poses of one enemy, and shots at the eye still count as hits on the weak point.

Tried in one game, side by side: his row shows the new mark and Umeko's still the star. Hers was put on the enemy by the test server, as the
emulator does not have that part of her second ability yet (`310_a2_07` to `_09`: the client's tables call it Void entanglement).

### The one that moves

With all six talents a character's portrait moves (`dynamicIcon` in `Role_roleData`; the server sends it for everybody who has them, `relics.py`). Those
of the others are sprite frames, 128x128 and 15 a second, from a file in the packages of the game. The client can make none for him: `cc.SpriteFrame.create`
gives None, also for a picture that is there, `cc.Animation.addSpriteFrameWithFile` adds nothing, and a list of frames in the folder of the app
is not found (tried in the running game). `Sprite.setTextureRect` does work. So `hotfix.osiris_moving_picture` takes the place of `CommonRoleSlotBaseUI.SetDynamicAvatorSprite`,
which every place with such a portrait calls: for him a sprite shows one part of `card_l_Pandora7` after the other, 15 a second, without an end.

`avatar_anim_yx_h113.png` has 90 frames, 9 in a line, each in a cell of 164x164: 160x160, and 2 more on each side with the colour of the edge, so that the
next one does not shine through. The numbers are in `osiris.py` (`FRAMES`, `IN_A_LINE`, `CELL`, `BORDER`).

The ring below the sixth talent has a way of its own to the sprite frames (`CharacterTreeUI.ShowDynamicAvatar`) and stayed empty. `hotfix.osiris_ring`
lets it show that of Tan-2, takes hers out and puts his in, so that the client clears it as usual when another character is chosen.

Seen in the game on 2026-12-28, with no script error: the ring (also after Jaren and back), the list of characters, the window that shows it before the sixth talent, and the
one that comes with it; and that those of others in the list (Wolf, Jaren and one more) move as well. Not seen: the list of a team in a fight.

### His signature

The page where a character ascends has a signature (`CharacterPrimeUI`). The client takes its name from `diaryRoleSign` in `RoleStoryCtrlData`, by
`CharacterStoryTools.GetRoleSignImg`. He is not in that table, and what is missing shows as a white square. A row of his own there would also say that he has a story, so
`hotfix.osiris_signature` only changes the answer of that function: `img_tower_icon_bg_FeatheredArrowDamageIncrease_06`, a picture of 320x320 like
the signatures, which no table, code or layout names and which has no twin; or the client's empty picture if the player has no signature for him.

The file is `runtime/osiris/signature.dat`: `OSG1`, then the picture in BC7. `tools/osiris_mod.py` makes it from `signature_yx_h113.png` in the
zip of pictures. It is a file of its own, like the mark, so that older zips still work. Seen in the game next to Jaren's, at the first and the fifth level.

## In the draws

While the mod is on he can be chosen where the player says which mythic character it is to be: pool 1012 ("Sorteo a elección celestial" in Spanish), and any other pool with
`isOptional`. `osiris.add` puts him into `optionalRoleList` for the server and `osiris.for_client` sends the changed rows to the client. The
odds and the guarantee are those of the pool.

He needs three items of his own, like those of Tan-2: himself (4300113), his Light Crystal (4310113) and his condensate (4320113), and a row in
`RoleFragmentData`. As the player has him already, a draw of him gives a Light Crystal, as long as a talent wants one, and 36 Fortuna Crystals.

The client makes much from the name of the character, and there is nothing for h113 (`hotfix.osiris_draws`):

| What | The game has | He gets |
|---|---|---|
| the picture of who is chosen and on the tab | a name made from the character | two of his own: the places have a fixed size, so another shape is stretched |
| the banner | a layout for each, `OG_Gacha_Qualify_Bg_<n>` | that of Siorra (h301), with his picture and the desert of h303; she gets hers back |
| the entrance before the card | a montage | none; without this the client waits 15 s |
| the place of the mythic one among ten | `ClippingCharacter<role>` in `OG_Gacha_SsrSlot` | that of Cassian (h210), with his picture; Cassian gets his back |

The picture in that place is a `cc.Sprite`. In this engine it has neither `loadTexture` (so `LOAD_UI_TEXTURE` fails) nor `setTexture`;
`updateWithFile(name, cc.Rect(...))` works, and needs the rectangle.

With the mod off he is in no list, a pool where he was chosen has no choice, and the lines about him are left out of the history that the client gets. The save
keeps them.

Seen in the game on 2026-12-27, with no script error: the list, the banner, ten draws with him as the mythic one, his card, the place among the ten,
the details and the history; then Cassian with his own picture, and the banner of Siorra after that of Osiris. Not tried in the game, only in
`tools/test_osiris.py`: a talent paid with a crystal from the draws, Ascend with his own condensate, and the draws without his pictures.

## His card

In Shadowshaper Duels (`duels.md`) he has a card, 10300, with the item 13010300: rows like those of Tan-2's in `server/osiris.py`, which
go to the client as the others do. The numbers are far from those of the game. The player has it as long as the mod is on, without a reward.

The game has no card of him, so what it does is ours: Exotic, cost 5, Power 6; when played it deals 3 damage to an enemy card and gives 1 Power to the
others in its row. Both effects are of the kinds that cards of the game have, and a like card (10101) costs 6.

A deck may have the card when the mod is turned off. The client would not know it, so `Duels.for_client` and `Duels.cards_of` put a common one in its
place, and the cover of the deck goes back to the first; the save is not changed, so with the mod the card is there again.

Seen in the game on 2026-12-27, in a duel that a test had set up: the card in the hand, its page, the choice of the enemy, the 3 damage and
the Power of the others in the row. Not seen: the page where decks are made, which shows a part of the picture (`inDeckPos` is that of Tan-2's card).

## Not done

The H113 skill rows carry original English short and expanded descriptions in the `tipDesc` and `detailedDesc` fields read by `CharacterUtil`. The Super description covers its transformed slash (2203), dash (2204) and dive (2207). The shared transformed and Warlock melee rows are unchanged. The descriptions say what `osiris_fight.py` does. The demonstration video is still that of another character.

His own voice and talents are still missing. A body needs one of the
skeletons of the game; Tan-2's (`a103`) uses `Graph/char/111/base/01.graph` and the parts `char01f123` to `char05f123`.

The feathers move by small offsets in the shader, without cloth simulation.
