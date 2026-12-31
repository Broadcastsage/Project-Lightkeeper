# Download center and ranks of the Black Market

Two rewards behind a button of their own (`server/bonuses.py`). What the buttons send is read from the client's scripts; there is no recording of
an answer. Not tried in the game yet.

| button | the client calls | the property that it watches | reward |
| --- | --- | --- | --- |
| Download center | `Space.TakeDownloadReward()` | `downloadMapRewardTaken`: true, and the button says that he has had it | `Download_Reward` |
| Black Market, ranks | `BlackMarketer.ReceiveAffectionLevelRewardList(levels)` | `BlackMarketer_affectionData`: `level`, `exp`, `levelReward` (the ranks that he has had) | `BlackMarketer_likability_1` to `_30` |

`RewardControlData` lets a player have each of them once in his life, and the server keeps that count with those of the other rewards
(`Rewards.allowed`). A rank whose reward an imported character has had in the live game (tools/character.py) does not pay again.

Ours, because it is nowhere to read here:

- That the names of the rewards belong to these buttons. `ConstData.DOWNLOAD_CENTER_REWARDID` and `AffectionLevelData.rewardID` are the client's own
  answer, but both load late and are not in our tables yet. `RewardDetail` calls them "reward for downloading resources" and "reward for the affection
  of the NPC of the Black Market".
- A character that never was in the live game has rank 1.

Missing: buying, selling and bounties in the Black Market, so nothing raises the rank; the rewards for the number of purchases
(`BlackMarketer.ReqReceivePurchaseRewards`); the boxes above rank 30 (`BlackMarketer_likability_MAX`).
