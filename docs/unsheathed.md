# "Unsheathed" (mission M2)

The second mission of the story: dungeon 601901, map 6019. Wolf and Zev go through the sewers and a water plant to the Giant
Hammer, and beat Sabikis there. `server/unsheathed.py` is its story, `server/prologue.py` runs it (`MISSIONS`), as it does
the first mission. Here the player has the weapons and the abilities he has in the open world.

## Sources

| What | From |
|---|---|
| Start, exit, difficulty (`combatSceneId` "M2") | `DungeonData["601901"]` |
| Where to go, checkpoints, where the enemies are, where Sabikis goes | the client's level script `Sword` (`tools/livetable.py`) |
| Which enemies, and how many in all | `DungeonMonstersData`: 71 Dregs, 30 Wretches, 16 Shanks, 8 Vandals and an elite one, 9 Captains, a Servitor, Sabikis |
| Objectives and their order, the scenes between them | a recording of the live game |
| The lines, the music, the doors, who comes with whom and when, the shield of the Captains, the defence | a recording of the traffic of one run (Season 7), read with `tools/recording.py` |
| When Sabikis falls back, how long the crew of a Skiff takes, a few places on the ground | **ours** |

## Course

1. `iec_m2_intro_new`; down to the entrance of the sewers, which is blocked; around, over the cliff and through a pipe.
2. Three rooms. In the last one **the Servitor makes the others immune** until it is dead (`guard`). They have the
   violet shimmer of buff 2763 and a pink bar meanwhile, or it looks as if they took no damage.
3. The Sentinel's Piece: `iec_m2_mid01`.
4. A room above the plant: the shutter to it opens with the last of the six Wretches, that to the way down 14 seconds after the player is in.
   Then the plant: three fights in the hall, then two Captains with their men; a vent and a cave to the hammer.
5. `cj_m2_wanjiachajian_001`; the defence of Zev; `iec_m2_mid02_new`.
6. Sabikis. His health bar has three parts, and the script three places for him: with every part he goes to the next one,
   where others wait. `iec_m2_outro_new`, "Mission Complete", back to Haven.

## What the recording of the traffic shows

- **Lines.** 26 of `camp_Prologue_M2_*`, each once. Of `74` and `77` it is only known that they belong to the end of the fight with Sabikis.
- **Doors.** Three `Door` (`Status_state` 16 shut, 32 open) and two `EffectDoor` (1 open) of `Sword`, made with the first enemies:

  | Key | Opens |
  |---|---|
  | `NNTFmue7WJnasvfJE9mxRN` | with the death of the Servitor |
  | `jPTy4ooNx7FodqNKy2GyQJ` | when the six Wretches are dead. It shuts again behind the player; here it stays open, so that nobody is locked out |
  | `cMcQCeUMxanLadc88yt7mi` | 14 s after the player has come into the room between the two |
  | `wVqeS8oJEzM3FV7PbZxwu4` | after the second Captain. It is high up: nobody has to go through it |
  | `Rzr2RHnMDoPXGgLgLkHz9k` | the vent, after Sabikis's minions |

- **Captains** (522 health) have a Solar shield (`shieldType` 2) of 165, nobody else has one. No table says so: `shields.MISSIONS`.
- **The defence** is an `OccupyPointPVE` (`C4DNQ35HS3KRbWByRvGSQN`) that goes up by 1.8 % a second, so it takes 56 s, and only while the player is within
  5.5 m. Its enemies come with `SpawnShip`s and jump 4 s after it has appeared. Seconds are from the start of the point:

  | Jump at | From | Who |
  |---|---|---|
  | 6.6 | middle | 2 Captains |
  | 10.6 | right | 3 Dregs |
  | 12.6 | left | 3 Dregs |
  | 30.2 | left | 3 Dregs |
  | 45.8 to 46.8 | all three | 4 Dregs each, 2 Captains in the middle, one on each side |

- **Sabikis** (9106 health) begins with 4 Wretches. 10 s later 8 more come, and at 14 s two Skiffs with 3 Dregs and a Captain each. On each of the other
  two platforms are two Skiffs with 3 Dregs each, 4 Vandals, 4 Shanks and 4 Wretches. With which share of his health he goes there the recording does
  not show: he was down to 1 % at once, and both parts came together.
- **Music.** `play_m2_section_` 02, 03, 04, 05, 07, 08, 09 and 12, at the places where `STORY` has them. 13 for the victory is ours.

The step key `skiffs` (`courses.py`) says which ship is above which place: who is to appear there comes with it. A fight can have `waves` like a defence.

## The lesson in `iec_m2_mid01`

This scene has the lesson of Wolf's Strike in it: the client stops at a panel, then waits for the player to use the ability,
all by itself. At its end it reports `Movie.PlayMontageOver` and stops the time (`State.Handle(236, {speed: 0.01})`).
Without an answer everything stands still, actors of the scene included, while the objectives go on. After
`Movie.FreezeTime(False)` the scene ends, and stops the time, **once more**; the second answer sets the player free.

It shows six Wretches of the level script `Sword` (`MontageData`), and waits up to 10 s for each that is not there. They are the enemies of
the fight after it, created one step earlier: see "Films" in [prologue.md](prologue.md).

## Weapons of the enemies

Captains, the Servitor and Sabikis shoot only with `SunshineData/MonsterSkillData/MS_Captain_Rifle_10`,
`MS_Servitor_Default_13` and `MS_Captain_M2_04` in `runtime/tables`. The client loads them when it meets the first one, so
play up to Sabikis once, then make a dump (`tools/pydump.py`) and
`tools/tables.py DUMP "SunshineData/MonsterSkillData/*" --out runtime/tables`.

Blows need `MS_Wretch_Spear_05` to `_09`, `MS_Dreg_Pistol_01`, `MS_Vandal_01` and `MS_Captain_02` from the same place. The
client loads them when an enemy strikes, or all at once with `DRGATE_LEVELS=1` ("Fights" in `port.md`). Without them a blow is
only shown and does not hurt.

## Not there

- The lesson about the Solar shields of the Captains, and the short scenes of the Ghost and of Fallen at work (`cj_m2_ghostsaomiao_001` and others).
- The platform `sPaBHYqHJ9uojvBhTHswtK` in the plant, which moves in the live game.
- Zev cannot be hurt in the defence.
- What is new here since the recording of the traffic was read was played in the game once, from the start to the return to Haven, by teleport from
  place to place, with the enemies killed from the server and the player healed by it. The places where the Skiffs' crews land were then measured on
  the ground and corrected, and looked at once more in the fight against Sabikis. Not tried: a fight won with weapons alone, how hard it is, and two
  players.
- If the group of the second Captain is dead before 12 s, the three Wretches that come then never do.
- The choice to leave at the end; the player goes after 5 seconds. Who leaves in the middle starts again.
