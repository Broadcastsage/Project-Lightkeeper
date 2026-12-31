# Public events

One in each area of Jiangshi and the Red Sea Rift (issue #368). Code: `server/publicevents.py`, tests: `tools/test_publicevents.py`. The enemies
come as in the [Front Lines](frontlines.md).

| Event | Area | Enemies, and the boss at the end |
|---|---|---|
| `PE1` | 100201 | Hive, a Wizard |
| `PEC1E4` | 100202 | Fallen, a Servitor |
| `Gold_Robbery_NEW` | 100203 | Fallen, a Heavy Shank |
| `PE_Human` | 100301 | Vex, a Hydra |
| `PE_Cabal` | 100302 | Cabal, the overseer of the drill |
| `PE_BB3` | 100303 | Cabal, a Colossus |

`PublicEventData` has the place, the time (300 to 420 seconds) and the number of the activity (9000101 to 9000106), `GameplayRewardData` the rewards:
`PE` and `PE_HERO` with `suc` and `fail`, and `PE_HERO_EXTRA`. The level script of the same name has the enemies and four chests: usual, heroic, one more
for the heroic form, and lost. 40 rows of `TargetListenData` count events that are over (`PublicEventEnd`: `eventID`, `destID`, `isHero` ...).

For Triumphs 11503 and 11603 the local team is everyone still joined when the event is won.
Three or more count. Players outside the fight do not count. Everyone gets the same elapsed time,
so a win in Gold Robbery in 60 seconds or less counts toward 18513.

## Hive detonators (9000101)

Hold the three circles next to the detonators in any order before clearing the last wave.
The capture bar pauses when empty. Players can cover different circles at the same time.
The script pairs each detonator with a capture point. Ours uses the 12-second quest timing.
Completing all three unlocks Heroic even after the fast-clear cutoff. The original trigger is unknown.

## Ether valves (9000102)

Shoot the three blue valves by the Servitor before the ordinary waves end. In `PEC1E4`
the active, inactive and broken valves share three sites below the arena. Here the three
active valves start two metres above the boss spawn. Their model and collision shape
share a pivot away from the valve, so the marker follows that offset too.

## Glimmer tanks (9000103)

Shoot the three marked tanks on the approach, then the four at the far end before finishing
the ordinary waves. The tanks use the two groups in `Gold_Robbery_NEW`. Their order and
the one-hit rule are local choices. The vehicle leaves at flag activation and follows the
26 points of the level at its configured speed. A late arrival sees the remaining route
while it is moving. It parks at the far end for participants who saw the drive.
Departure and visibility are local choices. No riding, stops for fights or Glimmer drops.

All participants share progress on valves and tanks. Both events still award Heroic for a
fast clear. The live Heroic triggers are unknown.

## Cabal drill (9000104)

To unlock Heroic, carry two cores to the drill before defeating the last ordinary enemy.
Walk up to a marked core, then approach the generator. A player carries only one at a time.
Two players may split the work. Death or leaving the event returns an undelivered core to
its patrol. After both deposits, clear the remaining enemies and the extra waves for the two chests.

Issue #368 describes the two-core trigger. The level has two heroic `CabalPEBall` objects and
one submission point. Ours uses the generator position and the core model, placing the cores
beside the first two patrols because the level stores both high above the ground. Pickup is
automatic within four metres. The drill accepts a core within six metres of its center. The player keeps their weapon.

## Floating platforms (9000106)

Stand on both platforms before defeating the last ordinary enemy. The two landings can
be in either order and can come from different players. The first player to land on a
platform claims it for everyone taking part. Both are needed for the extra waves.

The two-platform goal comes from issue #368. Ours uses the named A and B rocks in
`PE_BB3` and the same models as the mission. Use the lift at the flag and the other
about 16 metres away, near the patrol. The lifts are local shortcuts to the elevated platforms.
Each sends the player four metres above the rock and disappears when someone claims it.
An airborne player or someone walking underneath does not count.

## Vex lenses (9000105)

In Red Sea Rift, shoot the three marked lenses, then the second set of three before finishing
the ordinary waves. Anyone in the event can break a lens for the whole group. This unlocks
Heroic even past the fast-clear cutoff. The two sets come from the ordinary and health-lock
lenses in `PE_Human`. The order and one-hit rule are local choices. The boss has no health lock.

## What the client wants

- `NewPublicEvent`, an entity at the place, with `eventId`, `name`, `openTime`, `totalTime`, `isHero`, `exitTime` and the size of the ring in which the
  player hears of it (`tipsRadarRadius`). The flag is the model `s4032`. The level scripts of the Red Sea Rift (`PE_control_Human` and two others) have it whole: its effects, its sound and
  the ring of 80 m (`RigidBody_infoList`). It has no `InteractData` number of its own: the client writes "Talk" on the button and reports 99. Without
  `Interact_enable` false the button would be there before and after the event as well.
- `Status_state` (`UConst.SceneEntityStatus`): 1 announced, 4 the flag is there and can be used, 2 it runs, 3 over.
- `PublicEvent_joinStatus` of the player: 0 no, 1 near, 2 takes part. The client calls `PublicEvent.PreJoinPE`, `JoinPE`, `PreQuitPE` and `QuitPE`; the
  server sees by itself how near he is.
- `RadarMap.SyncPublicMapData` for the mark on the map: `pinType` 2, and in `extraData` the event, the place, the time and whether it is heroic.
- Condition 80116 (chapter 4 of the story). Before it the client shows nothing, and here there are none.

`tools/livetable.py PID Universal.UPublic.UConst --classes` prints the enumerations with these numbers, as far as they are plain classes; the others are set in
the `__init__` of a class with `Cls` at the end of its name (`tools/pydis.py`).

**The model of the flag does not show**, neither on this entity nor on an `InteractEntity` beside it. The cause is not known. Its row of `BaseModel` has a
space in the path of the skeleton (`Char/drop/d_publicflag001/ d_publicflag001.skeleton`), as no other model has. The tag `not_publish` is not it: common
enemies have that as well. So the server puts the effect of the flag there (`e19202`), and `e19203` when somebody uses it.

## Different from live

| Here | Live |
|---|---|
| the enemies come in waves by the numbers in the names of their groups, the boss last | each event had its own tasks: defend, carry orbs, follow a transport |
| Two cores at the Cabal drill, both platforms in BB3, three detonators in PE1, three valves in PEC1E4, seven Glimmer tanks or six lenses in PE_Human. The last four also allow a win with half the time left | Each event had its own secret task |
| the flag is only its effect | it had a model as well |
| the first flag comes 30 seconds after the player, the next one 4 minutes after an event | `readyTime` 300 |
| who takes part: within 80 metres of the flag (the ring in the level scripts of the Red Sea Rift) or of a place where enemies of the event come, which can be 200 metres from the flag; whoever is away for 10 seconds has lost it | not known |
| everybody in the area shares it, however many | everybody in the area shared it, up to six |
