# The Mentor Handbook

The Mentor channel uses `MentorTargetData` to count Orator messages. If you prepared your tables before this
was added to `tools/gamedata.py`, run preparation again. Without that table the channel has no daily target.


A page of the player's profile (`server/mentor.py`). A book for each step: New Light, Junior Mentor, Mentor, Adept Mentor. The local path reaches Mentor.

## What the client wants

The component `Mentor` has the player's own state as properties, `Mentor_…`. The page (`GhostPlayerTutorUI.NameCardDataLoaded`) takes the rest from the name
card (`docs/social.md`), and for other players everything.

| Property | Name card | |
|---|---|---|
| `status` | `mentorStatus` | `UConst.MentorType`: 1 New Light, 2 Junior Mentor, 3 Mentor, 4 Adept Mentor (`EXPERT`), -1 `ROOKIE_OUT` |
| `graduationTime`, `internshipTime`, `promotionTime`, `expertTime`, `rookieOutTime` | `mentorStatusTime`, by status: "1", "2", "3", "4", "-1" | since when |
| `effectFlag` | | 0: the promotion has not been shown yet |
| | `chapterLevel` | the chapter of the Radiant Path. The last one opens the questions |

Without `chapterLevel` and the times, the open book is empty.

1. At the last chapter of the Handbook (23 in Season 7) the book says when the player graduated, and the button "To Certification" appears.
2. Questions with two answers, until ten are right. A wrong answer brings the next question. The client has the questions and checks the answers.
   After the tenth it calls `Mentor.MentorQAFinished`. The server only checks that the player is a New Light at the last chapter.
3. The new status shows "Authentication Succeeded". When the page has shown the promotion, the client calls `Mentor.PromotionEffectFinish`.

The client reads the time and the flag when `status` changes, so we send `status` last.

Ours: for a save that was at the last chapter before, the time is that of its next login.

## The Mentor channel

A channel for all, like the world (`docs/social.md`): number 15 (`TUTOR_OFFICIAL_CHAT`) in `Chat_officialChannels`. Everybody may read and write there. Each
message of a Junior Mentor counts for the Daily Quest "Orator" (`Mentor_targetFinishCount`), up to its `dailyLimit` of 3.

## Promotion to Mentor

Earn 12 points across days and finish one activity from each of the four test groups in `MentorTargetData`.
The Heroic Strike playlist counts when a listed course is cleared. Prior clears count. A Junior Mentor can earn
three points a day in each of the Mentor channel, eligible runs with New Lights and new friendships
with New Lights. For the friendship task, both players must be online when either accepts. Each
New Light counts at most once that day. This is a local interpretation of the interaction task.
At 04:00 the earning limits reset. The client still receives cumulative counts, so its daily labels may show
totals. Older saves retain their points. The first day treats those points as already earned.

The server checks both requirements at login, after earning points and after activity settlement.
It sends the promotion time before changing the status. This order follows the Junior Mentor flow.
The promotion screen for Mentor still needs a client check.

## Mentor runs

The local server enables Mentor mode automatically when a New Light and a Junior Mentor or higher
start together on a course with `ActivityRuleData.mentorTutorial`. Both roles must still be playing
at victory. Late arrivals do not qualify. The Chapter 17 Handbook goal 120159 counts for both players.
Junior Mentors earn progress on the first daily task. The mentor's chest includes the course's
`mentorReward` once, even when the regular reward is multiplied. Solo practice gives no Mentor credit.
The client mode selector, optional buffs and extra revives remain unverified.

## Not there yet

- Drift bottle answers as an additional daily source.
- After that: the four departments (`MentorDepartmentData`) and their rewards (`Mentor.ReceiveExpertReward`), the tasks of an Adept Mentor
  (`Mentor.ReceiveExpertTaskReward`) and the titles (`Mentor.EquipMentorTitle`).
- `ROOKIE_OUT`: when somebody stops being a New Light without the Handbook is not known.

## Tried

In the game (2026-12-27, Season 7), with a save set to chapter 23: the book, the questions with right and wrong answers, the promotion, and the pages of a
Junior Mentor. Then, with a save of a Junior Mentor, a message in the Mentor channel: the quest went to 1/3. No game reports. Getting to chapter 23 by playing was not tried. `tools/test_mentor.py` tests the server.
