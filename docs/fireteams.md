# Fireteams

Server: `server/fireteams.py`; tests: `tools/test_fireteams.py`. The first part says what works, the rest how the client talks about fireteams. Unless
it says otherwise, that is read from the client's own code (`Client/Component/AvatarComponent/TeamComponent.py`, Season 7), not from a recording.

## What works

- **Inviting, accepting, saying no, leaving, throwing somebody out, handing over the lead.** The first one is the leader; when he goes, it is the one who came
  next. Up to six. A fireteam lives in the memory of the server and ends with it.
- **Coming to the leader.** Who accepts is brought to the leader's place and copy of it, if both are in the open world. Later, whoever comes to a place where
  one of his fireteam is gets into the same copy, if there is room (`copies.choose`). Nobody is taken out of a mission.
- **Into an activity together.** The leader presses START (only the fireteam goes) or MATCHING (strangers can fill the places that are free); that is the second
  argument of `Gameplay.SetGamePlay`. All look together, as one block: a party that has not enough places for all is not joined, and what
  is not for so many players is left out of a playlist (`Strikes.mates`). If one of them stops looking or presses REJECT, it is over for the whole
  fireteam; if a stranger does, they look again together. Nobody else online: it does not wait for the time of the bots. If one of them is in another mission, still loading,
  or may not play it, the leader hears who. Who has lost the connection stays behind.
- **Once more.** It begins when all have agreed (the client's text: "once all members agree in the vote"); the leader's session starts it, so he has to be there.
  *On the result* only the leader can ask (`EnterPlayAgainProcess`; his own window counts him as confirmed): `Gameplay.TryPlayAgain`, then `Gameplay_againConfirm` (`{entity id: 0 not yet, 1 yes, 2 no}`) and `Gameplay_againTime`, at which the client opens the window (`PlayAgainSidePopUI`). They answer
  with `Gameplay.PlayAgainConfirm`; at the end comes `Gameplay.AllPlayerConfirm`. *In the middle of it* anybody can, by the door: `Gameplay.TryExitDungeon(True)`, and all is as with "All leave together" below, with
  `Gameplay_exitPlayAgain` 1 and `Gameplay_voteStarter`, whose name is in the title.
- **How long a question is open:** 10 seconds (`ConstData.VOTE_TIME`, measured at the bar of the window), and it closes 2 seconds later.
- **Asking to join, and asking for the lead.** The leader decides, whoever of them was asked. `teamJoinList` has no listener of its own: the client looks at it when an entry in
  `teamMemberDict` changes, so his own entry is sent again after it.
- **The way out of an activity.** The client has two (`UConst.ExitDungeonType`): `EXIT_DUNGEON_OWN` (1) is out of the activity *and* the fireteam (its text is
  `..._Exit_Dunegon_And_Team`), `EXIT_DUNGEON_OWN_IN_TEAM` (5) only out of the activity.
- **All leave together.** The client offers this only to the member whose id is the `quitTeamTag` of the entries in `teamMemberDict`, the leader of the fireteam (`IsTeamLeaderByQuitTag`), and only with
  another one who has the same. It counts only entries with an `aid` (`GetAllTeamRealMembersID`); without it everybody sees the window for a player on his own. In the window he ticks "Leave as Fireteam"; the others
  can only leave the activity and the fireteam. It calls `Gameplay.TryExitDungeon(False)`. The others are asked with `Gameplay_againConfirm`, `Gameplay_voteStarter` and then `Gameplay_exitTime`, at which the
  window opens. They answer with `Gameplay.ExitDungeonConfirm(True or False)`; a no turns the window red ("One or more teammates refused."). If all want to, `Gameplay.AllPlayerConfirmExit` shows a countdown of three seconds.
- **Chat.** Each fireteam has a channel of its own (`server/chat.py`, `docs/social.md`). Who joins sees what is written from then on.
- **A lost connection.** After 15 seconds of silence the others see him as "reconnecting", and his place is kept for two minutes. If he logs in again within that time he has a new session
  and a new entity id, and gets his place, his number and the lead back.

| Different from live, or not known | Here |
|---|---|
| Who can invite | any member. The client does not look; there is a code for "not the leader" and one for "a member has accepted" |
| An activity that is for one player here but was for more | the leader goes alone (`matches.size`) |
| Once more: somebody says no, or nothing | all stay. Strangers come along with the host |
| Not all want to leave together, or somebody does not answer | all stay. The client only says that all leave together |
| How long a code counts | ten minutes; ours. The window shows the time that is left |
| Entering a code | lets in at once, also if the leader takes no requests: he has given the code away himself. Ours |
| A listing in the finder | ends when the leader takes it back, when the fireteam is full, when they begin an activity, and when he has lost the connection. The next leader takes it over. Ours |
| Requests to join a listing | arrive even if the leader has switched off requests in his settings; ours |
| Who joins a listing while he is in another fireteam | leaves that one at once, not only when he is let in; ours |
| How many of his own earlier listings are in "Fireteam Finder History" | ten; ours. One that says the same as an earlier one takes its place |
| A whole fireteam that joins another one (`RequestRecruitmentTeam`) | not there. The client has the call, but its JOIN buttons never use it: `OnClickBtnJoin` makes `_TeamEnterCallback` and passes only `_EnterCallback` on |
| The settings for invitations and for requests to join | "Accept Fireteam Invites" and "Accept Fireteam Requests": All (0), Friends Only (1), Off (2), as the client names them (`UserSettingData` 156, 157). What a leader has chosen counts for his fireteam; ours |
| Joining an activity that has begun (`joinAfterStart`) | who accepts goes into it at once, if there is room and it is open to him (`Strikes.open`, `docs/crew.md`). That he is not asked first is ours. PvP matches: [pvp.md](pvp.md). Hunts too. The others with a course of their own (`strikes.GAMES`), the Leviathan and Operation Cordon do not have it in the table, and the Legendary Campaign is for one player. There he joins the fireteam, and comes along the next time |
| How long a place is kept | two minutes; ours |

That players come together after accepting is also in two guides ([GamingonPhone](https://gamingonphone.com/guides/destiny-rising-co-op-guide-how-to-play-with-friends): "Once accepted, all team
members spawn together", [FdayTalk](https://www.fdaytalk.com/how-to-play-destiny-rising-with-friends/)). Neither says what happens when somebody leaves.

## The properties

They belong to the player's entity. A player on his own has a fireteam of one, and `strikes.team` makes it at the login:

| Property | What |
|---|---|
| `Team_teamID` | `"0_"` and the entity id of the leader |
| `Team_teamData.teamSize` | how many fit. With that many the client does not invite any more (`IsTeamFull`); 6 here |
| `Team_teamData.leaderID` | entity id. Whoever has it sees the buttons of a leader |
| `Team_teamData.teamMemberDict` | `{entity id: member}`. The number of members is the length of this map, the player included |
| `Team_teamData.teamJoinList` | who wants to join. Only the leader gets a mark for it |
| `Team_teamData.leaderRequestDict` | who wants to be the leader. A small window, for the leader only |
| `Team_teamData.teamRecruitment` | the entry in the fireteam finder: `id`, `editTime` and more. An empty `id`: none |
| `Team_teamInviteData` | invitations that the player has got |

A member has the fields that `strikes.team` sets, and these, from which the client works out the sign beside his name
(`GetTeammateState`; the later one in this list wins):

| Field | Sign |
|---|---|
| `online` and `afkStatus` | away |
| `online` is False | reconnecting |
| `dead`, without `canRevive` | dead |
| `dead` and `canRevive` | can be revived |
| `superskillReady` | his Super is ready, or in use |

The client does not have to be told when somebody comes or goes: it compares `teamMemberDict` and `leaderID` with what it had before, and shows
"... has joined" and the change of the leader by itself (`_CheckTeamMemberJoinOrQuit`, `_CheckLeaderChange`). When somebody leaves it needs
`Team.OnMemberExitTeam`, or it does not say who it was.

## From the client to the server

All are `Team.<name>` on the player's entity.

| Call | With | When |
|---|---|---|
| `RequestInvitePlayer` | entity id, uid, activity (0: none) | he invites somebody |
| `AcceptBeInvited` | entity id of the other | he takes an invitation |
| `RejectBeInvited` | entity id, whether it was the time that ran out | he does not |
| `RequestJoinTeam` | uid of the leader | he wants to join |
| `AcceptJoinTeam`, `RejectJoinTeam` | id | the leader's answer |
| `ReadJoinRequest` | | the leader has looked at the list |
| `RequestQuitTeamFromRPC` | | he leaves |
| `RequestKickMember`, `RequestChangeLeader` | entity id | the leader |
| `RequestLeader` | team id | a member wants to lead |
| `AcceptRequestLeader`, `RejectRequestLeader` | entity id | the leader's answer |
| `SetTargetGameplayID` | activity, team level | what the fireteam is for |
| `GetCanInvitePlayerList` | | the list of whom he could invite |
| `RequestNewTeamCode`, `RequestReleaseTeamCode`, `RequestJoinTeamByTeamCode` | the last one: the code | joining with a code |
| `PostRecruitment`, `EditRecruitment`, `CancelRecruitment`, `CancelSyncRecruitment`, `RequestRecruitment`, `RequestRecruitmentTeam`, `GetRecruitmentList`, `GetRecruitmentListByUIDList` | | the fireteam finder |
| `BanInviteOption`, `BanJoinOption`, `SetAutoJoinFlagFromRPC` | | settings |
| `SyncPlayEmoteAnim`, `SyncPlayAIEmoteAnim`, `ChangeChatState` | | the page of the fireteam: poses, microphone |

## From the server to the client

| Call | With | What the client does |
|---|---|---|
| `BeInvitedToTeam` | who | takes the newest entry of `teamInviteData` and shows it at the side. So the property has to come first |
| `InviteRequestReply` | code, data (`entityID`, `uid`) | to him who invites: sent, or why not |
| `InviteRequestResult` | code, entity id, name | to him who invites: accepted, rejected, no answer |
| `BeInviteReply` | code, data | to him who accepts: why it did not work |
| `RequestJoinTeamReply` | code, data | to him who wants to join, at once |
| `JoinTeamApplicationRespToApplicant` | code, team id | the leader's answer |
| `ApplyJoinTeamRespToLeader` | code, data | to the leader, if somebody whom he took cannot join |
| `OnMemberExitTeam` | name, reason | to those who stay |
| `RpcNotifyExitTeam` | reason | to him who is out |
| `RequestChangeLeaderReply`, `RequestLeaderReply`, `RejectRequestLeaderReply` | | about the leader |
| `SetTargetGameplayIDReply` | code, data | |
| `GetCanInvitePlayerList` | a list | the answer to the call of the same name |

The codes are in `UConst.TeamConst`. Those that one needs first:

| Group | Codes |
|---|---|
| `INVITE_RESULT_` (`InviteRequestReply`, `InviteRequestResult`) | offline 3, waiting 4 (the invitation is sent), already invited 5, full 8, no answer 9, rejected 10, not the leader 13, accepted 17, in the team already 21, blocked 22, rejected too often 24, wants none 25, only from friends 29 |
| `ACCEPT_INVITE_RESULT_` (`BeInviteReply`) | in a team 1, too late 2, not invited 3, full 4, the team has changed 6, has begun 7, offline 21, blocked 22 |
| `JOIN_RESULT_` (`RequestJoinTeamReply`, `JoinTeamApplicationRespToApplicant`) | full 2, no team 3, in a team 4, waiting 5, asked already 6, rejected 7, no answer 8, accepted 20, offline 23, wrong code 26, wants none 28, only friends 29, blocked 31 |
| `ACCEPT_JOIN_RESULT_` (`ApplyJoinTeamRespToLeader`) | not the leader 1, too late 2, full 4, in another team 5, offline 13, blocked 16, in the team already 17 |
| `QUIT_TEAM_REASON_` | by himself 0, logged out 1, thrown out 4, lost 5, he was the last one 14, left the activity alone 19 |

`TEAM_SIZE_TYPE_TO_SIZE`: a fireteam is one, three or six players (`MaxTeamMember`). A request to join is valid for 180 seconds (`MaxApplyJoinTeamTime`), one
for the lead for 10 (`MaxRequestLeaderTime`). Who rejects twice within 60 seconds is left alone for 120 (`CONSECUTIVE_REJECT_...`).

## Codes and the finder

`server/finder.py`. Both belong to the leader, and all in the fireteam see them. If nobody else has a listing the window says "No available Fireteam Finder listings"; nothing goes on searching.

- **A code** is a number of at most 31 bits, which the window shows in base 36: `Team_teamData.teamCode` and `teamCodeValidTime` (0: none). `RequestNewTeamCode` and `RequestReleaseTeamCode` make and end it.
  The client only takes a code from the clipboard. After `RequestJoinTeamByTeamCode(number)` it wants `Team.TeamCodeAutoJoinSucceed`, which closes the window and opens the fireteam, or
  `RequestJoinTeamReply(26)`: not valid.
- **A listing** is `Team_teamData.teamRecruitment`. The button POST sends `PostRecruitment` with `title`, `gameplayID`, `language`, `teamLevel`, `troveRank`, `prestigeLayer`, `prestigeModifierData` and
  `autoJoin` ("Auto-Accept Applications"); the server adds `id` and `editTime`. The answer is `RequestPostRecruitmentReply`.
- **The list:** `GetRecruitmentList(filters, how many)`, answered with `OnGetRecruitmentList`: `[{teamID, leaderID, teamMemberDict, teamRecruitment}]`. The client adds the player's own listing itself.
  While the window is open changes come as `SyncUpdateRecruitment(teamID, what is new, what is gone)` and `SyncDelRecruitment(teamID)`, until `CancelSyncRecruitment`. The filters work as in
  `GameplayUtil.UCheckRequestRecruitmentFilter`: activities by type, entrance and difficulty, language, voice and level.
- **Joining:** `RequestRecruitment(teamID, uid of the leader, id of the listing)`. With `autoJoin` at once, else as a request to the leader. `SyncRecruitmentFull(activity)` tells all members that it is full.
- **In the chat:** SHARE sends a chat message with the listing in its `extra` (`recruitData`), and the JOIN button of that message sends the same `RequestRecruitment`. Nothing else is needed.
- **Fireteam Finder History** (the button is there when it has something in it) shows the player's own earlier listings: `Team_teamRecruitmentHistory`, `{id: listing}`, the newest first. "Post again"
  sends `PostRecruitment({"templateID": id})` and nothing else, so the server takes the rest from the history. The pen opens the window for a new listing with everything filled in.

| Codes of `UConst.TeamConst` | |
|---|---|
| `RECRUITMENT_RESULT_` (`RequestRecruitmentReply`) | not there 1, full 2, conditions 4 and 5 |
| `POST_RECRUITMENT_RESULT_` (`RequestPostRecruitmentReply`) | done 0, something is missing 1, full 2, has one 3, not the leader 4, plays 5, conditions 6, locked 7, not allowed 9, level 10 |
| `SET_GAMEPLAY_` (`SetTargetGameplayIDReply`) | done 0, not the leader 1, not valid 2, plays 3, conditions 4 |

## Tried in the game

On 2026-12-29 (Season 7, one client), with a second member who does not exist. No errors, no reports of the game.

- **Somebody comes:** one new entry in `teamMemberDict` is enough: `session.set_attr(player, ["Team_teamData", "teamMemberDict", id], member)`. The team does
  not have to be sent again as a whole, and nobody has to log in anew.
- **Another leader:** the same with `["Team_teamData", "leaderID"]`.
- **Somebody goes:** the entry is set to `None`, then `Team.OnMemberExitTeam(name, 0)`. The client shows "Fireteam disbanded" when only the player is left.
- **An invitation:** an entry in `Team_teamInviteData` (`id`, `uid`, `name`, `roleID`, `teamLevel`, `inviteTime`: it shows the newest), then `Team.BeInvitedToTeam`. Without an answer the client
  sends `Team.RejectBeInvited(id, True)` after five seconds.

Not tried in that run: a member who really exists, the page of the fireteam, the finder, codes, and going into an activity together.
