# Fireteams: what the client expects

There are no fireteams yet (#183). This page says how the client talks about them, for whoever builds them. Unless it says otherwise, it is
read from the client's own code (`Client/Component/AvatarComponent/TeamComponent.py`, Season 7), not from a recording.

## The properties

They belong to the player's entity. A player on his own has a fireteam of one, and `strikes.team` makes it at the login:

| Property | What |
|---|---|
| `Team_teamID` | `"0_"` and the entity id of the leader |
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

## Tried in the game

On 2026-12-29 (Season 7, one client), with a second member who does not exist. No errors, no reports of the game.

- **Somebody comes:** one new entry in `teamMemberDict` is enough: `session.set_attr(player, ["Team_teamData", "teamMemberDict", id], member)`. The team does
  not have to be sent again as a whole, and nobody has to log in anew.
- **Another leader:** the same with `["Team_teamData", "leaderID"]`.
- **Somebody goes:** the entry is set to `None`, then `Team.OnMemberExitTeam(name, 0)`. The client shows "Fireteam disbanded" when only the player is left.
- **An invitation:** an entry in `Team_teamInviteData` (`id`, `uid`, `name`, `roleID`, `teamLevel`), then `Team.BeInvitedToTeam`. Without an answer the client
  sends `Team.RejectBeInvited(id, True)` after five seconds.

Not tried: a member who really exists, the page of the fireteam, the finder, codes, and going into an activity together.
