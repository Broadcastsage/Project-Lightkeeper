# Quests

How the story quests work, and how `server/quests.py` runs them. First used for **The City of Light** (10001), the
quest after the prologue; the next one is **A Great Expedition** (10002). Client 1.3.61482375.

## The client has the quests, the server has the progress

Every quest has a script in the client, `Universal.UData.TaskFlowData.taskData_<id>`: its steps (`NodeData`), what each
one waits for (`Type`, `Param`), its texts, and the next one (`Output.__out__`). The client shows a step, draws its mark on
the map and notices when the player has done it. The server says which step it is, and gives the rewards. So a quest does
not have to be programmed: the server follows the script.

`TaskData` lists the 432 quests, `TaskGroupData` their chapters, `postTask` in a script the quest that follows.

## Getting the scripts from your own copy

They are game data: they stay below `runtime/` and are never committed. `tools/gamedata.py` makes them with everything else
that the server needs. For the script of another quest: `tools/tables.py` cannot decode them, the running game has them as
soon as the player gets the quest:

1. Start the emulator with `DRGATE_CONSOLE` set to a file, use a save you do not need, and wait until you are in Haven.
2. Append the line `["quest", 10001]` to that file. The client shows the quest's name.
3. `python -I tools/livetable.py PID Universal.UData.TaskFlowData.taskData_10001 --out runtime/tables/taskData_10001.json`
4. Restart the emulator.

Without the script, the server says so in its log and there is no quest; nothing else changes.

## What the server sends

| What | How |
|---|---|
| The quests the player has | `Task_taskData[id]` = `{taskID, taskAcceptStatus: 2, firstShow, finishIdxs, nodeMap: {node: {nodeID, customData}}}` |
| The quest on the screen | `Task_topTask` |
| Finished quests | `Task_finishedTaskRecord[id]` = `{taskID}`: a record, a number is an error |
| A quest is over | `Task.TaskSuccess(id)`; without it its line stays on the screen until another quest takes its place |
| "Primary Quest Start" | `Task.AcceptTask(id)` |
| A step begins, changes, ends | `Task.StartTaskNodeFromServer(id, node, {customData}, isRecover, firstRun)`, `UpdateTaskNodeFromServer(id, node, {customData})`, `EndTaskNodeFromServer(id, node, 0)` |

`finishIdxs` holds the `idx` of the finished steps. After a login or a travel, the server starts the current step again with
`isRecover`. The client reports with `Task.TryFinishTaskNode(id, node, data)`.

| Step | Done when |
|---|---|
| `TaskActivate`, `TaskDelay` | at once; the server passes over them (the client fails with KeyError on the first one) |
| `TaskTargetPos` | the client reports that the player is there |
| `TaskTalk` | the conversation is over |
| `TaskTargetListen` | the event of `TargetListenData[targetID]` has happened often enough, such as `ChangeEquip` with a certain item. The server counts (`customData.targetProcess`); with `waitHud` 1 the client reports back at the main screen |
| `TaskTeleport` | the server moves the player |
| `TaskNewbie` | `achievementType` 1: the player has reached chapter `num` of the Handbook (below); otherwise his team level is `num`. `customData.TaskNewbie_value` is how far he is |
| `TaskGamePlaySuccess` | the mission is won (`Quests.won`). `autoAddInteract_cfgs` is the way in ("Start Mission") |
| `TaskFinishNode` | the end; the quests in `postTask` begin |

### Conversations

`Interact.PreGetInteractChoiceList` asks for the choices of a character. Each is `{uiType: 1, id: dialog, fromType: 2,
taskID, taskNodeID, interactData}`. When the player picks one, the client calls `Dialog.PlayDialog(dialog)` on the
character. The conversation starts when it appears in the map `Dialog_dialogData` (`{id, fromType, taskID, taskNodeID,
entityID}`); there is no RPC for it. `Dialog.FinishDialog(dialog, skipped)` ends it, then the server removes it from the
map, once: deleting a missing key is an error report. With `skipNpc` in the step nobody has to be asked: the server begins the
conversation by itself, after 1 s (ours).

**The two dialogs of 10001 are not in this client** (`Data.DialogFlowData.<id>`): without the file, the client ends a
conversation after exactly 2.0 s (`NoFindDialogFinish`), and Radegast says nothing. Other dialogs play, choices included.
Its level script `PQ-C0-01` does not load either. The optional packs that this copy lacks are only cosmetics and
languages, so it is not one of those. Whether another client version has them is open.

### People

The characters of a quest are in `NpcEtsExportData`, under the quest's level script. In 10001 Radegast stands on the
viewing platform; the recording of docs/prologue.md shows him there too (24:30). There he uses the standing pose of
`NpcPrefab`; the seated one belongs to his throne. While a quest has him elsewhere, the throne stays empty: with
both of them created, the client does not draw the one of the quest and offers no conversation. So a new player gets the
quest before the characters of the place are created (`Quests.prepare`).

## The City of Light, step by step

Viewing platform; talk to Radegast (reward: Cognitum Carbine and 500 Glimmer); equip the carbine; talk to him again;
travel to the city gate; "Unsheathed", whose screen opens at the gate. `LAUNCH` there calls a method we have no name for
(index 1773534942) on the entity of the gate, with `(100100, "M2")`. Mission M2 is dungeon 601901: docs/unsheathed.md. Once
it is won, the player gets `RewardDetail["Mission_M2"]`, the step `TaskGamePlaySuccess` ends, and the next quest, 10002 "A
Great Expedition", brings him to the market of Haven.

Left out: `ex_delItems` (the broken starting rifle is not taken away), `ex_unLockNewFuncs` (everything is unlocked
already), `ets_switch` (switches in level scripts), `Task.GetNpcPosData` (not answered). In the recording, which is of
another version, Bazinet is visited before the weapons screen, and Radegast is at the gate at the end.

## A Great Expedition, step by step

| Step | What happens |
|---|---|
| `TaskTeleport` | to the market of Haven |
| `TaskTargetPos`, twice | walk up to the door of the Archives |
| `TaskTalk` | talk to Radegast at the door |
| `TaskDelay`, `TaskTalk` with `skipNpc` | the second conversation, which begins by itself |
| `TaskTeleport` | into the Archives; `ex_unLockNewFuncs` "80032_..." opens the Handbook |
| `TaskNewbie`, "Radiant Path: New Light" | claim the prologue in the Handbook, until chapter 2 is reached |

The two dialogs of this quest are missing from the client as well, so both conversations are silent and end after 2.0 s.

**People.** After the first talk Radegast and Kevarrh stand inside (`SCENES`): the level script moves them with switches that the
client names but does not explain, so which step moves them is taken from the recording. Kevarrh stands 2.5 m beside the place where
the player arrives and looks at Radegast, not at the player. That is what the client's own level script says.

**The next quest**, 10153, starts by itself as soon as `runtime/tables/taskData_10153.json` is there. Until then the server only says
so in its log. With the script it begins ("A Secret Liaison": equip the grenade launcher that the prologue of the Handbook gave), and
nothing past that has been tried. A character that finished a quest before the script of the next one was there gets it at the next login.

## The Handbook

`HandBookChapterData` has the 23 chapters: their targets, the rewards of each target and of the chapter. `TargetListenData` says which
event a target waits for. `server/handbook.py` follows both, so a later chapter works without new code if its events are known
(`COUNTED`: levels, weapons with their stars and mods, artifacts, upgrades of the characters, won missions). For any other the log
says "nothing counts yet for targets".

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

## What is missing

- The lines of the conversations. The client looks for a dialog by its name among its own modules (`DialogManager.GetDialogPy`), so
  the server cannot send one, and `OpenUIFromEts` has 28 screens, none of them a conversation. Two calls could stand in; neither has
  been tried: `PlayerAvatar.ShowTips(msg, extraData)`, an ordinary tip with a text of the server's, and `Npc.PlayBubble(bubbleID)`,
  one of the 126 fixed lines of `NPCBubbleData` over a character.
- Training ranks and the Training Ground: the Handbook shows "20/0" where the recording has "0/346".
- The events of most targets of the later chapters.
