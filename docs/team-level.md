# Free team-level rewards

A loot recording shows two calls to `TeamLevel.GiveAllReward()`. Each removes the first
entry of `TeamLevel_freeReward`, increments a lifetime count and sends the items. The
first pays the level 50 reward. On reaching level 57 the server appends 55 to the list,
and the next claim pays the level 55 reward. Their lifetime controls are 392 and 393.

The local server lists levels reached with a matching `Teamlevel_Normal_` reward in
`RewardDetail` and a one-time lifetime limit in `RewardControlData`. Levels 40, 50,
55, 60, 65, 70, 75 and 80 qualify in the tested copy. On login, including with older
saves, an absent lifetime count means the reward is available. Level gains append
new milestones. The server decides what can be claimed. For several at once we remove
the pending entries in reverse index order and give the rewards together.

The paid fund is outside this handler. Run `python -I tools/test_team_level.py`
with prepared tables to check level gains, repeat requests and reloads.
