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

## The invasion of the Hive (9000101)

Code: `server/hive.py`. The course is that of live as the [guide of 9 May 2026](https://www.youtube.com/watch?v=xnXve3w-c84) shows it (from 14:00).

1. There are three circles to hold, in any order. Players can split up. A circle keeps what it has when nobody stands there.
2. At 40 percent of a circle a Knight with a sword comes (`克洛塔之刃_1-3`), and one with a shield (`克洛塔之盾A/B/C`).
3. The sword stays when its Knight is dead. Only a blow with it breaks the shield of the other one; after that everything hurts him. If nobody has taken the sword in
   time, another one lies there as long as a shield is up (ours).
4. For heroic: leave a circle at 40 percent and go on to the next. All three sword Knights dead, and crystals show up (`水晶3` to `水晶12`). All of them
   shot before the last circle is full: heroic. A fast win is not enough any more.
5. The Wizard comes at the end, and for heroic with three more sword Knights. The event is won when it is dead.

The sword is the prefab `Pe_SwordRelic`, the form `10005`, as in Shifting Gates (`surprises.py`). The level script pairs each circle (`OccupyPointPVE`) with a
detonator. The crystals have no model there, only an effect that shows them (`canReportIdleEffectID` `e30451`): they get the invisible model `s3127`,
as the clusters of the [Legacy](legacy.md) missions. Three of the 12 have `XX` in the name; we take the other nine.

Ours, because the video does not show it: 30 seconds for a circle, two players in one are not faster, a group of enemies every 8 seconds where somebody
stands and six of them at most, 40 seconds with the sword, the names of the objectives, and that the shield Knights need not die for heroic.

`server/carried.py` has what this event shares with The Eyesore: something that lies there and that a player can use as a weapon for a while. An enemy that runs
down from an edge can die where the server has it in the air, so its charge hung nine metres up in the pit of The Eyesore. Such a thing comes down to the
first player who stands under it.

## The Eyesore: the Prime Servitor (9000102)

Code: `server/servitor.py`. The course is that of live as two videos show it: [9 May 2026](https://www.youtube.com/watch?v=xnXve3w-c84) (a guide to all
public events) and [28 August 2025](https://www.youtube.com/watch?v=rflsR10pdKY) (the event in English, with its objectives).

1. The Prime Servitor has a shield. Supplies Vandals (`持球暴徒`) leave a charge; thrown at the Servitor it breaks the shield.
2. Now they can shoot it. When it has lost enough it flees and comes back with a new shield.
3. Three Ether pumps show up (`英雄目标1-3`). All three destroyed before that shield is broken: heroic.
4. Heroic: smaller Servitors (`白盾小魔眼`) hold the shield. Each has one of its own, which a charge breaks. Without them the big one can be shot again.
5. The event is won when it is dead.

A charge is the form `10002` of `SkillLiteTransformData` (skill 210004): a weapon with one shot, as the bomb of Arsenal Unleashed. The client
does **not** count it as a shot (no `210` in the event of the skill). It tells of the skill (command 1, with a number), of what flies (command 2:
`3` is the number of the skill), and a hit repeats the number of what flies: so the server knows that it was the charge, and not a grenade. Nobody can have two, and who is first takes it away from the others.

In `PEC1E4` the active, inactive and broken pumps share three sites below the arena. Here the three active ones start two metres above the place of the
boss. Their model and collision shape share a pivot away from the pump, so the marker follows that offset too.

Neither video shows these numbers. They are ours: three charges for a shield, the flight at half its health, two small Servitors, two charges at a time,
45 seconds until one that nobody takes is gone. If the only player who has the enemies on his screen goes while the others still load, it begins again.

## The objective on the left

In the open world the client shows the objective of an event only if its type is `TaskTypeEnum.PublicEventTask` (1) and `Task_specialTopTask` has the same
value. Otherwise it goes on showing the quest that the player follows (`TaskSidebarNewUIProxy`). When he chooses for himself, the client asks with
`Task.SetSpecialTopTask`. It passes over a new objective for a node that it has already: the old one has to go first. Numbers change with `bbValueList`.

## How many rewards a day

**10 golden chests**, both destinations together, as on live: the player in the video of 9 May 2026 tried it out. After 10 heroic events the golden chest
stayed locked and the game said that the maximum was reached; the purple one next to it still opened. The table (`RewardControlData`, row 450) has 160, so
the server of live had another number (`rewards.LIVE`). We found no patch note about it. The row is also that of the chest for a usual win, so that one counts
as well: whether it did on live is not known. The purple ones of the heroic form keep the 160 of the table (rows 63 and 417).

A chest above the limit stays closed, and the client shows its own text for that (`TID_Reward_PY_FocusBoxReward9`). A day begins at 4:00.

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
| except in The Eyesore and the invasion of the Hive, the enemies come in waves by the numbers in the names of their groups, the boss last | each event had its own tasks: defend, carry orbs, follow a transport |
| Two cores at the Cabal drill, both platforms in BB3, seven Glimmer tanks or six lenses in PE_Human. The last two also allow a win with half the time left | Each event had its own secret task |
| The Eyesore: the numbers named above; the beams between the small Servitors and the big one are missing | the videos do not show the numbers |
| The invasion of the Hive: the numbers named above | the video does not show them |
| the enemies are as strong for one player as for six | not known |
| the chest of a usual win counts with the golden ones, 10 a day together | 10 golden ones; the usual one not known |
| the flag is only its effect | it had a model as well |
| the first flag comes 30 seconds after the player, the next one 4 minutes after an event | `readyTime` 300 |
| who takes part: within 80 metres of the flag (the ring in the level scripts of the Red Sea Rift) or of a place where enemies of the event come, which can be 200 metres from the flag; whoever is away for 10 seconds has lost it | not known |
| everybody in the area shares it, however many | everybody in the area shared it, up to six |
