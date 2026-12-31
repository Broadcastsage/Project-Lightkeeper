# Quests

How the quests work, and how `server/quests.py` runs them. The story goes from **The City of Light** (10001), the quest after the
prologue, to 10223; the side quests and those of the characters follow the same rules. First found with client 1.3.61482375, the
rest with 1.4.64158322.

## The client has the quests, the server has the progress

Every quest has a script in the client, `Universal.UData.TaskFlowData.taskData_<id>`: its steps (`NodeData`), what each
one waits for (`Type`, `Param`), its texts, and the next one (`Output.__out__`). The client shows a step, draws its mark on
the map and notices some of what the player does. The server says which step it is, does what the step needs, and gives the
rewards. So a quest does not have to be programmed: the server follows the script.

`TaskData` lists the 432 quests, `TaskGroupData` their chapters.

## Getting the scripts from your own copy

They are game data: they stay below `runtime/` and are never committed. `tools/gamedata.py` makes them with everything else that the
server needs; its second step (`DRGATE_LEVELS=1`, about eight minutes) makes the client load them all. Client 1.4 has 430 of the 432:
10000 and 20307 do not load. Without the script of a quest the server says so in its log and the player does not get it; nothing else
changes.

The steps name 307 level scripts, with the people, things and enemies of a quest. The server asks for them in the next round with `DRGATE_LEVELS=1`,
because their names are in the scripts of the quests (`quests.scripts`). Before that, 177 of them were missing in a complete copy.
`tools/prepare.py` (**Prepare** in the launcher) saves the scripts of the quests while the client still loads the rest, and the server asks
for what they name in the same round.

## Who gets which quest

Normally a player gets a quest when

- `TaskData[id].Formal` is 1 and its script says `autoGet`, and
- the quests or steps of `frontTask` are done: `"10157"` is a quest, `"10157:6"` its step with `idx` 6, and
- his team level is at least `level`, `condition` (`UnlockConditionData`) is met, and he has the character of `roleLock`.

`TaskData` has these for some, the script (`TaskData` in it) for all. The recording of a new account agrees: it gets 10001 and 20306
at the start. Two quests (20218, 20220) wait for one that is not in the game; the Handbook asks for them, so they come with its chapter.
Without `TaskData.json` only the quests in `postTask` of the last one follow.

The emulator makes two exceptions. We chose to offer 20207 (Chaos) and 20211 (The Expanse) after 10164 (Order)
when their runs are playable. The client marks both as unreleased (`Formal` is 0), and 20207 also has `autoGet` off.
20211 still requires team level 40. Both scripts have titles, objectives and dialogue references. Neither has a node
reward, so finishing the quest gives nothing extra beyond what the activity itself pays.

Following the mission step starts the matching tower. 20211 names 2000201, outside the current Expanse rotation.
We keep the first playable tower in that rotation (2000501 in the tested tables) for the quest.
The older tower is also available as a direct start. `tools/test_realm_quests.py` simulates the three quests, including client step completions.

20820, the first of Efrideet's eight quests, has no `autoGet`: what gave it to the player is not known. Here it comes to who has her after step 35 of
10191, the one that the quests of Jaren and Maru wait for (`quests.GIVEN`, ours). The seven after it follow by themselves.

`10302` has no `autoGet` either. It is one call of Radegast's, and the name of the call (`PrimaryQuest_Season3_weekcrota`) says that it is about the weekly
Crota. It has the condition of `10301` (80052), the quest that opens Season 3. Here it comes when that one is over; what gave it in the live game is not known (ours).

`20309` and `20310` are conversations of two events, by the names of their dialogues: `side_guide_SQ_ReunionDay` (`TaskData.end` is 2025-12-04) and
`side_guide_SQ_Dawning` (2026-01-08). Those events are over, so the quests do not come, on purpose.

## What the server sends

| What | How |
|---|---|
| The quests the player has | `Task_taskData[id]` = `{taskID, taskAcceptStatus: 2, firstShow, finishIdxs, nodeMap: {node: {nodeID, customData}}}` |
| The quest on the screen | `Task_topTask`, and `Task.OnTopTaskChange(old, new, asked)`: the client has no listener for the property, and without the call it goes on showing quests by their weight. `Task.SetTopTask(id)` when the player follows another one; `asked` is `True` then |
| Finished quests | `Task_finishedTaskRecord[id]` = `{taskID}`: a record, a number is an error |
| A quest is over | `Task.TaskSuccess(id)`; without it its line stays on the screen until another quest takes its place |
| "Primary Quest Start" | `Task.AcceptTask(id)` |
| Who is where, for the marks on the map | `RadarMap.RefreshNpcData(place, {level script: {entity: {taskID, pos}}})`, when the client asks with `Task.GetNpcPosData(place)` |
| A step begins, changes, ends | `Task.StartTaskNodeFromServer(id, node, {customData}, isRecover, firstRun)`, `UpdateTaskNodeFromServer(id, node, {customData})`, `EndTaskNodeFromServer(id, node, result)` |

`finishIdxs` holds the `idx` of the finished steps. After a login or a travel, the server starts the current step again with
`isRecover`. The client reports with `Task.TryFinishTaskNode(id, node, data)`; the server believes it only for the kinds that the
client is meant to report.

Nothing of this may come while the client loads another place. The line of a quest that begins then stays on the screen for good, below
that of the next one, and a character who is created then never works: error reports until the game is closed. So a quest that begins
on the way waits until the player has arrived (`Quests.loading`).

### Starting and ending a step

Across seven recordings (Fei, Ikora, Jiangshi, two Kabr and two Tan), the 21 starts with
`firstRun` set match the 21 `AcceptTask` calls in order by quest. The 275 ordinary advances
have both flags clear. The 437 recoveries have only `isRecover` set. Use the same pending
announcement that sends the banner to decide when to set `firstRun`.

All 319 observed ends had integer result 1. Send 1 for a completed step. The recordings do
not identify the result of a timeout, so leave the old value 0 on the failure path.

### Remembering which quests the player has seen

In the Fei, Kabr and Tan recordings, the client sends `Task.SetTaskClientBB(id, "firstShow", 1)` repeatedly.
For example, in quest 20503 the server clears `firstShow`, calls `Task.OnMarkTaskRead(id, 0)` and sets
`clientBB.firstShow` to 1 before the first `FirstShowTask(id, 0)` call. The animation has a separate
`firstAnim` flag. Save both flags with the active quest so later steps and reconnects keep them.
An older save without these flags starts unread. Ignore repeated calls and calls after the quest ends.

## The steps

`server/steps.py` has a class for each kind that the server does something for. How often each one is in the 430 scripts:

| Step | How often | Done when |
|---|---|---|
| `TaskActivate`, `TaskDelay` | 759 | at once; the server passes over them (the client fails with KeyError on the first one) |
| `TaskTargetPos` | 922 | the client reports that the player is there. `targetType` 0: anywhere in the place, 1: at `position`, 2: at `target`, whatever `position` says. With `node_phaseNotifyAvatar` it asks him first: "Switch to the above character and launch Story Quest: Hero's Trial I?" |
| `TaskTalk` | 726 | the conversation is over |
| `TaskTeleport` | 470 | the server has moved the player. With `node_phaseNotifyAvatar` or `needConfirm` the client asks him first and reports his yes. `customData.TaskTeleport_flag` 1: nothing happens until he taps on the line of the quest |
| `TaskInteract` | 400 | the player has used things, or asked somebody, `num` times. `interactOnlyOnce`: each thing once. `customData.TaskInteract_num`, `TaskInteract_done` (keys) |
| `TaskKillMonster` | 293 | `num` enemies are dead, or with `numType` 1 all of them. `customData.TaskKillMonsterNew_killCnt`, `TaskKillMonsterNew_total` |
| `TaskMonitorHp` | 7 | the enemy `target` has only `hp` percent of its health left. `customData.TaskMonitorHp_hp`: how much it has now. 630011 wants 81 and then 51 of the same one, so it is what is left, not what it has lost. That it is gone then is ours |
| `TaskCommunication` | 76 | the player has heard the call |
| `TaskPlayTimelineMovie`, `TaskPlayVideo` | 55 | the client reports the end of the film (`Movie.PlayMontageOver`, `Movie.PlayVideoOver`) |
| `TaskGamePlaySuccess` | 55 | the mission is won. `autoAddInteract_cfgs` is the way in ("Start Mission") |
| `TaskNewbie` | 28 | `achievementType` 1: the player has reached chapter `num` of the Handbook (below); otherwise his team level is `num`. `customData.TaskNewbie_value` is how far he is |
| `TaskTargetListen` | 25 | the event of `TargetListenData[targetID]` has happened often enough, such as `ChangeEquip` with a certain item. The server counts (`customData.targetProcess`); with `waitHud` 1 the client reports back at the main screen |
| `TaskOccupy` | 18 | the player has held the place: `customData.TaskOccupy_degree`, 0 to 100. With level scripts its `OccupyPointPVE` is there (`server/holds.py`) |
| `TaskDeliverItems` | 12 | he has brought the items to somebody. The client has a window for it (choice `TASK_DELIVER_ITEM`, `TaskDeliverItemUIProxy`), which is not built: the server offers "Interact" (`InteractData` 99). As `TASK_INTERACT` it cannot be pressed if it is the only choice of that character: the client then takes the time from `dur` of the step, which only `TaskInteract` has. With more choices (Kevarrh) there is a list, which does not ask for it |
| `TaskItemNum` | 9 | the client reports that he has so many of an item |
| `TaskGuideComplete` | 8 | the client reports that its lesson is over |
| `TaskGroup` | 3 | `groupNum` of the steps in `childNodeList` are done; the client shows those that are not in `invisibleNodes`. Only the one of 10165 works: three runs of Morgran's Prey, of which one is enough ([prey.md](prey.md)). That any run counts, also a harder one, is ours |
| `TaskEntityAttrCheck` | 28 | a thing in the level script has counted far enough: 7 are rides against the clock (below), the others count what is collected or destroyed, or the enemies that are left in a camp |
| `TaskFinishNode` | | the end |

**A place that is only there for a quest** (`Task_phaseTaskId`, `Quests.enclose`): the client counts no step of another quest there
(`TaskComponent.CheckInOtherTaskPhase`). Several quests can have the same place, such as 10212, 10213 and 10222 the Leviathan (6054). The server names
the one that the player follows, also when he changes it there; before, it was the first one that he had, and he stood at his goal in vain
(`tools/test_quest_places.py`).

**Where a step counts** (`TaskNodeBase.GetTaskActiveSpaceNos`): `space_type` 1: in the places of its `ets_spacenos`, 0: in those of the quest
(`task_spacenos`), 2: anywhere. `guideTargetSpaceNo` is only the mark, and in some steps an old one: 20434 has 6051 in three steps that happen in 1003,
20704 has 602704 in two in the middle of 604101, 20431 has 6026 in two fights of 602605 and 1002 in a conversation of 1003, and 10201 has 1003 in the
conversation that begins the part in 100300. `place_of` goes by the list then. Not for the hall behind the gate in Haven (5002, 10164): there the
player walks in.

**Films of the client** (`State.Handle` 56 when one begins, 57 when it is over): for a conversation with cameras it can hide a part of the map
(`DialogManager._StartFilmDialog`, `CueHelper.SceneLevelModify`). In the metro of Jiangshi the floor goes with it: in 20106 the player fell from
-17.6 to -47.3 while the film ran, into the zone `JSM_fall_death`, and the client reports that 2 s later as a death. The server lets no such fall count,
and puts him back where he stood when the film is over (`Prologue.filming`, `tools/test_film_falls.py`). What the live server does here is not known.

Three steps only wait for a signal, but their level script has such a point as well (`holds.GUARDS`): 20403:17 (protect the Ghost until the power is
back), 20704:9 (hold the control room) and 210406:17 (Parrot cracks the gate). They are over when the player has held it, 12 seconds for each wave (ours).

**Fights that a step only waits for** (`server/fights.py`). 58 steps of 35 quests wait for a signal or a counter
that a fight gives in the live game (`TaskWaitEtsSignal`, `TaskEtsVarCheck`, `TaskEntityAttrCheck`): Finnala's siege, the fights D, E and F of Rossi's foundry,
the three waves at the missile bases, and others. What `ets_switch` turns on is not in the client's level scripts, so nothing says which
enemies belong to such a step. The scripts do have the groups, in folders that no step names. A step has one of these if the place, the
order of the steps and the name agree (the counter of 20712 is called `d完成战斗`, and the folder at that place `D战斗集合`). This is put
together by us. So is that a wave comes when the one before it is dead, and that the step ends with the last enemy: where the live game
also wants something destroyed or carried (10201, 201003, 210304), only the fight is there.
The name of a group often says who is in it: `军团3N 辅助1E` are three normal Legionaries and an elite Psion. The groups of
`TaskKillMonster` use that, too. If the name has no number, the number is ours.
41 steps also want something destroyed (`fights.TARGETS`): the three rifts of 20405, Xuanwei's three stabilizers, Jaren's control hubs, the runes and the spine of
the Ahamkara in 20810, Efrideet's three walls of Vex lenses. These are `Destructible` in the level script, at the place of the step. One hit
is enough, with any weapon: that is ours (20902 has bombs for it, 20801 wants an ability). In 10232 some are called right and others
wrong; that a wrong one brings all of them back is a guess. The nine "crack the data matrix" of 202452 to 202457 and 202501 to 202503 have
three each, and want the laser prism that their minotaur leaves (`effectSkillList`); here any weapon does it.
The camps 630011 and 630012 have lenses (one at the entrance, five around the boss) and three generators of a shield. They are
`CombatDestructible` in the script and are shown by an effect (`customShowEffect`), which the client only plays if `createTime` is new. Ours:
all five lenses have to go, any weapon does it (the live game wants the laser prism and an overcharged battery), and which generator belongs
to which step: from their places.
In 630012, steps 6, 11 and 13 also have throwable slag. All three missiles use bullet 581 in the installed level,
as in the Foundry. The pickup starts at the corresponding support soldier and comes back after a miss or death.
The pairing is local. Shooting still works while the throw awaits a client check.
The client's scripts leave out what a `Destructible` looks like, and without a `charid` it reports an error and shows nothing. `fights.LOOKS` has
the models that `BaseModel` names after the thing ("JarenQuest - steam valve of the Cabal", "Maru, canister of ether", the overload
stabilizer, the spine of the Ahamkara). The runes and lenses are effects. For 10201 and 20801 no model has a fitting name: there the thing can be
hit, but is not to be seen.
Three have their look in the level script after all, in `Status.stateToLogicList`: an effect for each state (`fights.states`). 10232 has the hint
that the Eye of Malice can be shot, 20106 a current while the core is whole and an explosion when it breaks, 20405 a rift. The client plays them only
if the state of the thing is that number exactly (`StatusComponent.DoStateChangeLogic`): 0 in 10232 and 20405, 2 in 20106. It knows the list from its
own level script: in the game all three look the same if the server leaves the list out.

It is the same with what one uses (`TaskInteract`): 17 things have a look only for another state than 0, mostly `1 << 20`, "it can be used"
(`steps.shown`). Without it the start of the sparrow races and the floating box of 10182 were not to be seen, because their model is the empty
`s3127`, and the disguised communicator of 10232 was a plain rock. `tools/test_quest_things.py` checks all of them.
In 10213 Zaul and eleven tentacles fight at the same time, six of them at once at most. The tentacles stand and are only there to be shot:
what they do in the live game is not known here. In 20710, step 13 waits for the three Cabal waves and the destructible in the same folder
(`D组件-可破坏物`). It uses the position and hit shape from the level and the generic destination destructible for visibility.
The model and the one-hit rule are local choices. The nearby electric barrier is still absent.
Folders that did not fit any step for sure were left out (10192, 20822 and others).

**Enemies along the way** (`server/wayside.py`): 126 groups in 22 quests have names like `沿途` (on the way), `通道` (corridor), `过渡` (in between) or
`巡逻` (patrol), and no step names them. Nobody has to defeat them: the step goes on when the player gets to its place. A group appears once, when the
player who follows the quest is within 60 metres, at most nine enemies at a time, and goes when he is far away. Ours: from which step on they are there
(place, order and name), the distance and the number, and who it is where the name does not say so. Who has been defeated comes back after a
new login at the same step.

**Camps** (630000 to 630015, daily commissions): their steps say that the race is Fallen, also where the text and the names say Hive or Cabal
(`fights.RACES`). The boss of a camp is a `Monster` in the level script, with its model. Its step names a `BatchSpawn` with the same name and the
word for "cage" behind it, so whoever has the name comes out of it (`fights.caged`): Umbrix-8, Ramagoth, Helix. In 630000 and 630002 the step
before that also speaks of the boss; there only the others of its folder fight, because he belongs to the next step. In 630015 step 4 the player must reach the broken bridge.
The three remaining B groups (S1 to S3) run along that approach, between the war beasts and the C turrets.
We use them as successive patrols before the bridge marker counts. The order and the Cabal roster are inferred.

The other kinds (`TaskWaitEtsSignal` 209, `TaskEtsVarCheck`, `TaskRadarMonitor`, `TaskMonitorHp` ...) wait for
something that happens in a level script, and so do the other `TaskEntityAttrCheck`s. The client has the names of these signals, but not what sets them off. They go on when the
player has been near the place of the step for a moment; that is ours.

In 10211 step 302 the guide targets a portal. Use it to advance to the mission objective.
In 20108 steps 27, 62 and 64 the player follows the trail to footprint radars 3, 4 and 5.
The six metre radius and interaction timing are local choices. With missing marker data
the usual proximity fallback still applies.

**Somebody goes ahead** (`server/walkers.py`): 16 `TaskRadarMonitor` steps, in 10181, 10192, 20906, 210301, 210302, 210304 and 210401.
`monitorType` is 4 (`NPC_MOVE`), `moveNpc` says who it is, and `position` where the way ends. The step is over when they are there. The ways are
in the level script (`MonsterAIPath`), without a word about whose they are: it is the one that ends nearest to `position`. They go like Zev in the
first mission, a few metres ahead, and wait for the player. Attal and Gwynn are `AvatarNpc` in the script; the server makes the ordinary character
(`NPC_Attal`, `NPC_Gwynn`) out of them. Ours: the speed, the waiting (the thief in 210401 waits, too, and does not notice who follows him), and
that Finnala runs where the way is meant for a vehicle. Eight steps that wait for a signal have somebody ahead as well, without saying who
(`walkers.LEADS`): the boy Bubbak in 20432, Kris in 20702, Estela in 20810, Zev in 210401 and the Wolf in 210404. Bubbak also leads in two
steps of 20432 that are over when the player is at a place (`walkers.GUIDES`); the client ends those, not he.
The Ghost Ophiuchus does the same in six steps of 20801, and Saladin in seven of 20822. If the player is there first, they stand at the end of the way; ours.
The tank in 10192 follows the six tank paths A0 through D. The fleeing boss in 20906 follows its cave escape path.
The server connects the path segments with straight lines and uses the same speed and waiting rules as for a guide.
Neither actor can be damaged during the pursuit. The step also ends if the player gets to the monitor first.
The level paths and movement are checked on the server. Client animation and clearance along the route are unverified.

**Rides against the clock** (`server/rides.py`): 202312, 202319, 202320, 202411, 202460, 202469 and 202479 (the script of 202319, `Vehicle_Icefield`,
is one that we do not have; that quest was not released). The step counts `num` up to its
`cmpValue` (10 to 17) in `timeLimit` seconds (40 to 80). Its level script (`bb_ets`, needs `runtime/levels`) has exactly as many
`SpaceRadar`s, numbered and with a finish, and at each of them a ring and an arrow (`SceneEffect`). The server shows those of the next
point only. `customData.TaskEntityAttrCheck_v` is the number of points passed. Who is too slow leaves the step by the output `__fail__`,
which leads back to the start, gets no reward and can try again. Ours: how near a point one has to come (10 m to the side, 12 m up or down,
also between two looks, because a Sparrow is fast), as the scripts give the radars no size; that the points only count in their order; and
that nobody checks that the player sits on the Sparrow. The client has no clock on the screen for this kind of step that we know of:
`GenClientData` gives a duration of 0.

**Two signals in the open world.** Attal's quest 20411 step 104 places two residents. Approach
any of the three rumour radars within five metres, even the one without a named resident. The number
required and range are guesses. No spoken rumours yet. In Ikora's 20804 step 12 the Icefield portal
appears at the normal effect from the level. Come within four metres of the guide point to continue
to the teleport. Without the level script both steps keep the old proximity check.

**Footprints and clue trails** (`trackers.TRAILS`): 15 steps use `OfflineDynamicTrack`
from the level scripts. This includes the three Haven clues (10164), the Cabal trail
(10232), Tan (20104, 20108), Attal (20414), Jaren (20432), Estela (20814) and Efrideet
(20824). Attal's path splits at two checkpoints so each leg starts near the previous goal.
The mapping comes from names and nearby endpoints. The trails disappear with the step.
They are visual hints. Arriving, interacting or completing a quest still uses the existing
rules, including when the local level is missing.

**Following a tracking device** (`server/trackers.py`): the rumours 202351 to 202359 (`TaskWaitEtsSignal`, 11 steps). It is the
`DynamicGuideEntity` of the level script (`JSM_Rumor_Mission_Arrow_1` to `_9`, needs `runtime/levels`), and the client flies it by itself: it waits
until the player is within `activeDistance` (5 m), goes on, and calls `FinishCurveMotionPath` at the end, once the player is there too. The
server creates it, says that the player's client moves it (`Hosting_hostingAvtID`), and sets `Hosting_hostingData.route` a second later: the
places of the `MonsterAIPath` in the script. The script leaves out the model; `s4547` ("detector") has the animations for it
(`dynamic_guide_detector`). 202355 and 202358 have a fight halfway. That the way is cut at the point nearest to that fight is ours.
The drone of 20712, the mine carts of 20713 and 210402, the lights of the stranger in 20810 and the Ghost that leads out of the space of pain
in 20405 are such guides as well (`trackers.GUIDES`, eight steps). Which one belongs to which step is put together from the places, and the models of
the lights and the Ghost are ours. A cart is a `MovingVehicleEntity` that goes along with its guide in the live game; here the guide looks like
the cart. The way in 210402 begins at its other end and comes back; ours: that the cart sets off where it stands. The other guides of 20405 and those
of M13 are not used yet. The other two carts (10182 steps 21 and 23, 20713 steps 7 and 26) have a beginning and an end
(`positionNavEnd`). Their routes are local approximations using nearby roads in other Red Sea quest scripts.
Each first leg ends at the intervening fight. The second starts there. As with the other cart, a guide
uses the cart model. Reaching the destination within eight metres also ends the step if the guide stalls.
Without the level paths the previous wait applies. Client movement through the terrain is unverified.

**Lenses in the right order** (`server/sequences.py`): the Vex portal in 20820, three steps. Each has four lenses (`VEX透镜1-1` to `1-4`) and four hint
effects at the same places, numbered differently: the hints give the order. Ours: a hint lights up every second, again and again, and a wrong
shot brings all four lenses back. Any weapon does it.

**Cracking a terminal** (`server/hacking.py`): three steps in 10168, Saladin's safe in 10192 and the three terminals of 20801. The things are `MiniGameEntity`, and the client has the
puzzles (`Data.MiniGameData`: kind, puzzle, part). It opens the one in the player's property `MiniGame_cur` (`type`, `step`, `subStep`, `fromEntityId`), and
calls `MiniGame.CompleteMiniGame(thing, kind, puzzle, part)` or `MiniGame.CancelMiniGame(thing, ...)`. The server names the next part, or empties
the property. Ours: which puzzle belongs to which terminal, from the places and the look of the puzzle; that he goes on with the part where he left. For 20801 it is
a guess: puzzle 7 has three parts and no other place, so each terminal has one of them.

**Lifts** (`server/lifts.py`): five quests have some that the player needs: 210304 (a big one with three stops and a button), 210302, 20702, 20403 and
20434 (one, and five platforms that come when the console is destroyed). The level script has them, their stops and how long the whole way takes
(`MovingEnt.destPositions`, `moveTotalTime`). They move like those of the missions (`server/platforms.py`). Ours: from which step on one has to be at
which stop, by the places of the steps; that it goes when the player stands on it and comes back to a stop where he waits; and that the button of 210304
goes along (the level script only says where it is at the beginning). The map has a floor of its own where the lift of 210304 begins, the part
`ElevatorCube`: with it, the lift went down and the player stayed where he was. So it is hidden as soon as he is on the lift (`FLOORS`).
Not earlier, so that he always has something to stand on while the lift is away. The quest hides it in step 4 and shows it again in step 5; when the live game hid it for the ride is not in the data, so that is ours.
In 20403, step 12 now waits for the lift to reach the lower landing with the player.
A living player already within six metres of that landing also qualifies while the lift is idle.
This covers a return to the lower level. The signal's exact condition and radius are local choices.

In 20436 and 20712 the three round piston platforms (`跳跳乐移动平台`) swing between the two extremes
at the average speed of each recorded path. The third point lies between them. Repeating
the motion with the ordinary platform pause is a local choice. The map bounds describe
the shaft. We use a five-metre boarding radius around the disk at its foot. The local
client boarded about 4.3 metres from its centre in Rossi's quest area.

In 20434, the four platforms of the mine arena rise as the player reaches step 601.
The upper stop of the second platform lines up with the boss spawn. All four stay up
through the fight, including when returning at a later step. Each follows the level's
route in reverse at the speed given by its travel time. The trigger and direction are
local choices.

In 20436 two updrafts ("上升气流", four `ParabolaLauncherPad`) throw the player up by 12 m and by 67 m. The step after them is that much higher, and there
is no other way. They are in the level script and work like the launch pads of the missions; `lifts.py` puts them there.

**Efrideet's quests** (`server/efrideet.py`). In 20824 the Ghost Amy leads to the fuse box of the bar; whoever uses it goes on. The light does not go out
yet. In 20826 the player throws paint at a wall: another form with a ball in the hand (`SkillLiteTransformData` 10044,
bullet 593), as with the orbs of the Leviathan (`server/orbs.py`). The entity is a `StickerInteractMissileEntity`, and the client makes the spot. Ours: that three
throws are enough, at any wall. For the game with Astrid any of the machines in the
bar will do (`server/haven.py`): the step ends when he gets up (`LeaveGameArcade`), whoever has won; ours. The trial of the Nine in the same quest is a shooting gallery: `TargetDestructiblePad` in the level script, cardboard monsters and villagers, in folders for a
lesson and two rounds, and Rita-4 at the end. The client breaks one when its `Status_state` is 3, as with other things. Ours: who comes together, and that
the round begins again after a hit on a villager. The scenes between the rounds (Astrid, the fire) are missing.

**Two halves of a picture** (`server/pictures.py`): "gain a revelation through observation", three times in 20812. They are a
`SceneEffectJigsawPuzzleEntity` with `leftEff` and `rightEff`, as in the mission "Final Choice" ([missions.md](missions.md)): the client sees when the halves
fit together and calls `Finish`. Which picture belongs to which step is clear from the places. That the thing to stand on (`解谜用垫脚物`) is there
from the beginning is ours. The script also has an effect at the right spot (`正确位置提示特效`); when it is shown is not known, so it is left out.

**The wounded of 20412** (`server/wounded.py`): three of them are in the level script. The step asks for an ability ("hold it and aim"), and waits for a
signal that we do not know. Ours: either of the two abilities will do, whoever plays, and it helps everybody within 12 metres. One cannot see on them yet
that they have been healed.

**The Ghost at work in 20106** (`server/ghostact.py`): the interference in the data centre (idx 38). The client has a kind of thing of its own for it,
`InteractGhostActEntity`: while the player uses it, for the 12 seconds that the level script says, the Ghost works on the machine. The step does not
name it; it is the only one in all level scripts, at the place of the step.

**The Gate of Thirst in 10211** (`server/braziers.py`): the player lights two braziers with a shot each. Their flames (`e32408`), four more along the way,
the gate (`e30716`) and its end (`e32482`) are in the level script `PQ-D9-01-bb3`. In the live game only some abilities could light them
(`effectSkillList`); here every hit does. That the step ends four seconds after the second one is ours.

**Parts of the map** (`server/mapparts.py`). 19 quests have steps that show or hide a part of the map (`TaskSceneLevelChangeComponent`, `ex_sceneLevel_*`:
the place, the name of the part, and 1 to hide or 2 to show it). The client does nothing with that by itself. It wants an entry in
`SceneLevelVisibleData` of a `DungeonDataEntity`, as in the missions ([missions.md](missions.md), "Parts of a map that come later"). The property
`Weather_sceneLevels`, which we tried first, changed nothing that could be seen. Each player has an entity of his own, so others in the same place see no
difference. A part stays as the last step has left it. After a login, or when he comes back, the client is told how it is after all of the steps that are over.
For the client a part is there as long as nobody says otherwise (`ModifyLevelDefaultData`). Ours: what a quest has hidden comes back when the player
gives the quest up; after the last step it stays as it is until he goes somewhere else. No part belongs to two quests.

**The quest that the player follows.** Films, fights, journeys and conversations that begin by themselves only go on for this one, or
in steps with `ex_stillRun`. Things to use, calls and missions also count for the others. That is ours too: otherwise a side quest
would carry the player away from the story.

### Conversations

`Interact.PreGetInteractChoiceList` asks for the choices of a character. Each is `{uiType: 1, id: dialog, fromType: 2,
taskID, taskNodeID, interactData}`. When the player picks one, the client calls `Dialog.PlayDialog(dialog)` on the
character. The conversation starts when it appears in the map `Dialog_dialogData` (`{id, fromType, taskID, taskNodeID,
entityID}`); there is no RPC for it. `Dialog.FinishDialog(dialog, skipped)` ends it, then the server removes it from the
map, once: deleting a missing key is an error report. With `skipNpc` in the step nobody has to be asked: the server begins the
conversation by itself, after 1 s (ours). It waits until the loading screen is gone (`Space.OnTeleportDoneSec`), and so does a film:
behind the loading screen the client reports at once that the film is over.

**The name of a conversation.** `dialogID` in a step is only a key. The table `Data.DialogFlowData.DialogData` has the name for it
(`{key: {"id": "PrimaryQuest_Chapter00_PQ01_01_Int_Radegast"}}`), and the server has to send the name: then the whole scene plays, with its
cameras, lines and choices. With the key the client finds nothing and ends the conversation after exactly 2.0 s
(`NoFindDialogFinish`). 692 of the 726 talks are in the table. The client only loads it when it looks up what one can do with a
character.

### People, places and things

The characters of a quest are in `NpcEtsExportData`. The key is the name of the level script and of the entity, and the same one can
be in several scripts at different spots, so both parts of the reference in a step count. Nobody may be in two spots at a time: then
the client does not draw the one of the quest and offers no conversation. So there is one of each (`Quests.everybody`): he is where the
step of the followed quest has him, or else that of another one, or else in his usual place, and he answers for all quests that want
something from him. In 10001 Radegast stands on the viewing platform; the recording of docs/prologue.md shows him there too (24:30).
There he uses the standing pose of `NpcPrefab`; the seated one belongs to his throne. A new player gets that quest before the
characters of the place are created (`Quests.prepare`).

Things and spots for enemies are in `PyNeedEtsData[script][key]` (`{entityType, position}`).

| Number in a step | What |
|---|---|
| 1001-1004 | Haven, Jiangshi, the Red Sea Rift, Ceres: anywhere in it. Its maps are 100101, 100201-100208 and so on |
| four digits, such as 6033 | a copy of such a place that is only there for the quest (`SpaceData`, the same `alias`) |
| six digits, such as 602605 | a dungeon (`DungeonData`) |

The player travels through the open world by himself. To a place that is only there for a quest, and out of it, the server brings him.
`ex_switch_roleID` is the character that such a step goes on with: the client asks the player, and the server changes to him if the
player has him.

### Fights

`entSpawn` names the spots. Who comes there is only in the level script. Where we have it and it names an enemy, that one comes.
For a group that is in a recording of the live game, those that were seen there come (`CREWS` in `server/seen.py`, by the key of the group);
otherwise soldiers of the race that lives there (ours). At most six at a time, the others when these are dead (ours).

### Missions

`TaskGamePlaySuccess` waits for a mission (`ActivityRuleData`). The server has "Unsheathed", and makes the other missions of
the story, of the characters and the strikes from their level scripts ([missions.md](missions.md), [strikes.md](strikes.md)). A strike
counts for a quest at any difficulty. 10164 wants a run in the Realm of the Nine ("Complete Singularity: Order once", `2000107`,
[nine.md](nine.md)): any tower of that kind counts, once the player is in the hall behind the boss. That every tower counts is ours; the text
only names the kind. 20207 and 20211 work the same way. Anything else, or a mission whose level script is missing, is passed over: at its entrance the player taps
`LAUNCH` and it counts as won; without an entrance it does so after a moment. The log says which.

### SKIP

The button beside a quest calls `Task.PassTask(id)`. The client shows it when `TaskPassData[id]` has the `idx` of one of the next steps,
but not at the steps of `TaskNotPassData[id]`: missions and chapters of the Handbook. The server goes on to the first of these steps and
counts it as done as well, since they are the last ones before a mission, a chapter of the Handbook or the end of the quest. That
reading is ours; what the live server answers is not known.

### Calls

`CommunicationData[id].btIdx` is the number of a call. `Communication_unlockTimeRecord[number]` = time makes it ring,
`Communication.FinishCommunicationDialog(id)` says that the player has heard it, and then its bit in `rewardRecord` is set.

## The City of Light, step by step

Viewing platform; talk to Radegast (reward: Cognitum Carbine and 500 Glimmer); equip the carbine; talk to him again;
travel to the city gate; "Unsheathed", whose screen opens at the gate. `LAUNCH` there calls a method we have no name for
(index 1773534942) on the entity of the gate, with `(100100, "M2")`. Mission M2 is dungeon 601901: docs/unsheathed.md. Once
it is won, the player gets `RewardDetail["Mission_M2"]`, the step `TaskGamePlaySuccess` ends, and the next quest, 10002 "A
Great Expedition", brings him to the market of Haven.

Left out, here and in the other quests: `ex_delItems` (the broken starting rifle is not taken away), `ex_unLockNewFuncs`
(everything is unlocked already) and `ets_switch` (switches in level scripts). In the recording, which is of another version, Bazinet
is visited before the weapons screen, and Radegast is at the gate at the end.

## A Great Expedition, step by step

| Step | What happens |
|---|---|
| `TaskTeleport` | to the market of Haven |
| `TaskTargetPos`, twice | walk up to the door of the Archives |
| `TaskTalk` | talk to Radegast at the door |
| `TaskDelay`, `TaskTalk` with `skipNpc` | the second conversation, which begins by itself |
| `TaskTeleport` | into the Archives; `ex_unLockNewFuncs` "80032_..." opens the Handbook |
| `TaskNewbie`, "Radiant Path: New Light" | claim the prologue in the Handbook, until chapter 2 is reached |

**People.** After the first talk Radegast and Kevarrh stand inside (`SCENES`): the level script moves them with switches that the
client names but does not explain, so which step moves them is taken from the recording. Kevarrh stands 2.5 m beside the place where
the player arrives and looks at Radegast, not at the player. That is what the client's own level script says.

## Who is away

The story hides people and things, and brings them back. In the level script a character has the names of switches (`TaskBehavior.invisibleKeys`).
The client hides him while one of these names is in the player's `Blackboard_blackboard["task"]["customData"]`, whatever its value is. It only
looks when `Blackboard_blackboardValueForClientNotify` changes.

| In a step | |
|---|---|
| `bbListDel`, then `bbList` | names that go and come when it begins. Those with `deleteOnTaskFinish` go with the end of the quest |
| `bbListDelEnd` | names that go when it ends |

| Name | Who | |
|---|---|---|
| `View_X _off`, `PQ_Gate_Off` | Xûr, and the gate to the Realm of the IX in Haven | on from the beginning, as recorded; 10164 takes them away |
| `Xur1_Off`, `Xur2_Off`, `Xur3_Off` | the places where Xûr is during 10164 | 10164 |
| `PQ_M_OFF`, `PQ_R_OFF` | Morgran and Radegast at the throne | 10165, and Morgran in 20312 |
| `Agan_OFF`, `JSM_MY_OFF` | Agan the dog and Mu Ying in Jiangshi | from 10154 on; she comes back in the same quest, he in 20301 |
| `Saladin_Hide` | Saladin | 20703 |
| `PQ7-OFF1`, `PQ7-OFF2`, `Maru_Off1`, `Maru_Off2`, `GH_off`, `JG16_OFF` | bystanders and things | 10202, 210404, 210303, 20302 |

The server keeps them in `runtime/gate_db.json` (`switches`). In a save from before that they follow from the quests that the player
has done. It leaves out the names of somebody whom a quest needs in his usual place at the moment: that is ours.

## The Handbook

`HandBookChapterData` has the 23 chapters: their targets, the rewards of each target and of the chapter. `TargetListenData` says which
event a target waits for. `server/handbook.py` follows both, so a later chapter works without new code if its events are known
(`COUNTED`: levels, weapons with their stars and mods, artifacts, upgrades of the characters, won missions, rewards of the bounties).
Chapter 11 counts distinct wins in activities 1210101, 1210201 and 1210301. Chapter 12 counts lessons 998030 through 998033.
Each completed subtarget contributes once, including clears before the chapter opened. Existing ready and claimed rewards stand.
Chapter 6 counts arrival in the Pack practice range (9982) after the level loads.
Joining or founding a Pack counts for 120135. Completing exploration or collection in Pack Hunt counts for
120136 even if the reward is still waiting. Sending a member out does not count. Credit survives a new week.
120137 counts ten nonempty messages sent to the player's own Pack channel.
Chapter 17 counts a [Mentor run](mentor.md#mentor-runs) for 120159.
Chapter 18 checks Sparrow participation (120161) at race settlement. A locally available track counts even without a strike course.
Chapter 13 asks for a Heroic Strike (120094), two Heroic Morgran's Prey matches (120149) and two Heroic Legacy clears (120150).
These targets say difficulty 3, absent for these activities. The Handbook checks difficulty 2 (Heroic, including the Pit 1300202)
for these three targets. The client tables stay unchanged.
The chapter 12 Journey target counts a character once every quest listed in `RoleStoryCtrlData.process` is finished.
The order does not matter. A character with no listed quests gives no credit. Run Prepare for this table on older installations.
Area targets read the same points as the destination map. Daily commissions count by destination after payment, across daily
resets. Earlier saves have no destination breakdown for past commissions, so these count from the next completion.
The story waits for the chapters, so a target that a chapter cannot do without (`mustTargets`) and that nothing counts yet, such as a
mode that is missing, is done when its chapter begins. That is ours; the log says "nothing counts yet for targets".

| Property | What |
|---|---|
| `HandBook_chapterLevel` | the chapter the player is at |
| `HandBook_listenTargets` | `{target: count}`: the targets that are not done, of all chapters |
| `HandBook_targetRewardData` | done, the reward is not claimed. A target in neither has been claimed |
| `HandBook_chapterRewardData` | chapters that are over, the reward is not claimed |
| `HandBook_trainingScore` | New Light XP |

The client asks with `HandBook.ReceiveTargetReward(target)`, `ReceiveMultiTargetReward([targets])` and
`ReceiveChapterReward(chapter)`. The chapter goes up before its reward is shown: when that window closes, the client announces the
chapter of `HandBook_chapterLevel` as "New chapter unlocked".

The prologue has two targets: 120051, the second conversation of this quest, and 120167, a weapon of Gear Lv.5 in use. One that is
already in use counts at once. The Ghost menu shows the card of the Handbook only while the season (function 2049) is locked, so the
server locks it during `TaskNewbie`.

The Handbook reads completed training dungeons from the saved lessons. Target 120053 waits for
998002 when that lesson is installed. With no playable script the mandatory fallback still applies.
The other basic lessons are 998001 and 998004. Character goals count distinct character lessons,
excluding trials. The optional activity goals use recorded fish, the first public event win
and five completed card games. NPC duels do not satisfy the PvP goal. Older saves retain
their lesson, fish and card records. Public event wins count from the first win with this change.

**Lists.** The client's listeners of a list property do not run when the whole list is sent again, so the CLAIM button stayed. They do
when an element is added or taken away. From the native code (the switch at `libGame.so+0x3012ff6`), the `oper` of a change in a list:

| `oper` | What |
|---|---|
| 12 | empty the list |
| 14-18 | insert an int, float, string, list, map |
| 20-24 | append one, the same kinds |
| 25 | take one away |
| 26, 27 | extend, assign (no listener ran with 27) |
| 29-33 | replace one, the same kinds |

If `HandBookChapterData.json` is missing, the log says so and the quest goes on without the Handbook.

### What somebody says on the way

The level scripts also begin lines without a conversation: somebody talks while the player walks or fights. The scripts of the quests do
not have them. Those of Ikora's quests are from a recording (`LINES` in `server/seen.py`): the step, how many seconds after
its start, and the name of the line. A line is only said if the quest is still at that step.

## Character diaries

A Diary entry can now contribute to chapter 7 of the Handbook and to Triumphs.
`server/diaries.py` reads the order of `RoleStoryCtrlData.diary` and matches it to
`TargetListenData`. The first target is 90000 plus ten times the numeric part of the role ID.
For h310 it is 92080 instead. Those targets refer to that character's quests and default Ghost.
Two recorded logins have the same split of 51 unlocked and 99 pending entries. This mapping
accounts for all 150 with no overlaps. Applying the pattern to the other characters is inferred.

`RoleStory_diaryRecord` marks each unlocked entry with 1. `RoleStory_diaryFinishTime` holds
its time and `RoleStory_listenTargets` the progress of unfinished goals. Keep the imported
properties intact and add local progress separately. Completion times for entries inferred
from earlier progress are the time the server first recognized them.

Quest completion, proficiency, skill levels and prior entries count from the save. Other
goals use new events, including activity wins, daily tasks, public events, fishing, Ghost
and outfit changes, weapon changes, revives and deaths. Only events with the required
facts count. Wins for repeatable alternatives add together. Level one counts for formal
characters because the server makes them all available. Run `python -I tools/test_diaries.py`.

Entering a map counts on arrival, including on login. Super activation counts once when
the ability is spent. Weapon kills use the weapon type and energy from WeaponData. Wins
against a card opponent count only cards that the player actually played in that duel.
For the weapon Power threshold, add the equipped weapons of the specified character.
PvP defeats count on a lethal hit with a match kill handler.

Team goals count once per activity won with other crew members. Any one of them can
supply the requested role or outfit. The original moment for team credit is unknown.
The full diary reward, progress for objectives without a playable source, and an end-to-end
client check of the diary page remain open.
The local client accepted the login and updates for two simulated quest completions.
The Handbook's supported-target check is not proof that every entry can be unlocked.

## Ikora's story

The quests 20802 to 20806. One player's run through them was recorded, and compared with ours: the order of the steps is the one that
the client's scripts have. From the recording come the enemies in the quests 20803 and 20805, the lines above, and the mission in 20805.

**"Conspiracy"** (dungeon 604201, level script `Ikora_Quest03_AR`) has a course of its own, `server/ikora.py`: her Phoenix leads the player over
the void to three altars. At each he defeats those who come, and then holds the place while Ikora reads the runes.

- The stones on which he crosses are parts of the level (`03_ikora_stone00` to `06`). The live server showed them one after the other: an entry for
  each in `SceneLevelVisibleData` of a `DungeonDataEntity`, with `state` 2 (`UConst.SceneLevelShowType`: 1 hides, 2 shows). In our client they are
  there from the start, and the entry changes neither the pictures nor where he lands. So we leave it out.
  Where a level is not there from the start, it does work: [missions.md](missions.md), "Parts of a map that come later".
- The music is `music_ikora` with the pieces `play_ikora_quest03_section01` and so on, each at the step where it was heard.
- The lines are `side_char_Ikora_quest03_01` and so on.
- From the recording: the enemies and their groups, the order of the goals with their texts, the lines, the music, and when each comes.
  From the level script: the places. Ours: how near he has to come to a goal, and where he stands again after a fall.
- Each of the three crossings has a four-point Phoenix trail (`OfflineDynamicTrack`).
  Its positions match the four successive waypoints. Reaching the fight removes that trail.
- The first two altars each have three glowing runes. Breaking all three can end the wait early.
  The original local waits of 18 and 9 seconds also let the story continue. The runes use
  their scripted effects and the health of a normal Thrall. Their health and this shortcut
  are local choices. The stones still do not appear progressively.

## Testing quest progress

After Prepare, run `python -I tools/test_quest_progress.py` for the first success path of each
prepared formal quest and the two Realm exceptions. Run `python -I tools/test_exploration.py` for
the separate area quests. Together these covered 242 and 46 paths respectively in the local build.

The first test starts each quest independently. It sends simulated client responses, places
the player at objectives, advances timers and supplies Handbook levels, enemy deaths and mission wins.
It checks that each quest reaches the finished record and leaves the active list. This does not check
the order in which quests unlock, alternative dialogue branches, real navigation or rewards.
Steps with no known signal can still use the server's proximity fallback.

## What is ours, and what is missing

- The point of a `TaskOccupy` can be seen, and it is attacked (`holds.ATTACKS`, 8 of the 11 steps): the names of the groups say "guard the
  point", "1st wave". Ours: 30 s for a point that is attacked, 12 s for one that is not; that the waves come evenly while the player gets on,
  and that nobody comes before he is there. For 20104 (idx 42) and 20106 no group belongs to the point.
- In 630010 a centurion leaves a control core, twice, and the player carries it to a machine that shuts a barrier (`server/batteries.py`, with
  the carrying of the Strikes). The form is `SkillLiteTransformData` 10024, whose name and model are those of the core. Ours: that the core lies
  where the fight was, and that it is there again if he dies. The barriers themselves (`EffectDoor`) are not shown: which side of them the
  machine is on has to be seen first.
- The answers to the three trials of 20814 (13, 19, 21) are crystals: the level script has one right and two wrong ones for each. A wrong answer
  brings all of them back, as in 10232; that, and that any weapon is good enough for them, is ours. They are plain `Destructible`s with the shape
  of the crystals of Legacy, whose own class wants the right element.
- 10232 (19): the battery is another form (`batteries.FORMS`). It lies where the Cabal who had it was; ours, as in 630010.
- The two warheads of 201003 want two keys each: the step counts to 2 (`cmpValue` of the variable "stored balls"), and the level script has four of the
  same cores and a machine at each warhead (`batteries.KEYS`). Ours: that a key lies where the group of its centurion was, and that all of them lie there
  when the fight is won.
- Quest 20401 step 22 ends with the tunnel fight. Six groups in TricksterPreQuest cover the entrance, the Heavy Shank
  and the exit. The three waves and their order are local estimates from the group numbers and positions.
- In 630013 the player loads Glimmersteel (`server/holds.py`): he stays at an `OccupyPointPVE` of the level script. The second one is done in two
  steps, with the boss between them (the variable is called "the capture brings the boss"). Ours: 12 s for a whole one, half of it before the
  boss, and that what he has stays when he leaves. At full load each cart leaves on its own vehicle route.
  The second cart disappears during the boss fight and returns for the last half of the load.
  The server moves each cart along the recorded stops without taking riders.
  Speed follows the scripted travel time up to 12 m/s, and the
  server removes each cart after the expected journey plus two seconds. These limits and the
  departure trigger are local choices. A missing cart never blocks the objective.
- Ours: who comes in a fight that nobody has recorded, how many at a time and where from; that a step which waits for a signal goes on
  when the player is there;
  that a place is held after 20 s; that only the followed quest brings the player somewhere; a mission that is not there counts as won; a player
  who has nothing for the draw that a quest wants gets what it costs.
- The switches of the level scripts: doors, machines and characters that should change with a step stay as they are. Who stands where
  after a step (`SCENES`) is only known for 10002.
- A step can go on in several ways (choices in a conversation). Only the first is followed, and the log says so.
- Calls that come by themselves (`unlockCond` in `CommunicationData`), without a quest.
- Training ranks (the hall itself is there, [training.md](training.md)): the Handbook shows "20/0" where the recording has "0/346".
- The events of many targets of the later chapters.
