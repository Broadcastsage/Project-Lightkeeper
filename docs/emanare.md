# Emanare

`server/emanare.py`. The round board of a season, behind the button in the Ghost menu. From the core in the middle the player unlocks one node after
the other. All that it brings counts for all his characters. In the client it is "PeakBoard".

## Where what comes from

| | |
|---|---|
| `PeakBoardData[season][node]` | the nodes: their kind (`nodeType`), what hangs together (`linkNode`), the price (`consumeID`, `CostData`) and the core level that they need |
| `PeakBoardCoreNodeData`, `PeakBoardAttrNodeData` | the levels of the core and of an attribute. The row of a level has the price of the next one |
| `PeakBoardRoleNodeData`, `PeakBoardAssistRoleNodeData` | what a character brings, by its Power (`score`) |
| `PeakBoardGemNodeData`, `PeakBoardGemEffectData` | the gems, in three sets, and the attributes that they can have |
| `PeakBoardEffectData` | attribute and number |

What all of it comes to is in the client's own code (`Universal/UPropDefine/PeakBoardProperty`): `GetPeakBoardAttr`,
`GetRoleNodeAdd`, `GetAttrEffect` and `GetPeakBoardPower`. The server does the same.

## The nodes

| `nodeType` | |
|---|---|
| 1 | the core. The first level is free, the others need a stage of the season |
| 2, 3 | a character stands here (`PeakBoard.ReqNodeReplaceRole`, `ReqNodeExchangeRole`). The attribute nodes near it count for 10, 20 or 30 % more, by its Power (`includeNode`, `effectNodes`); for the characters of the season (`SeasonUpRoleData`) one step further |
| 4 | an ability that a character can take with him (`ReqAddRoleSkill`) |
| 5 | a place for a gem of one set (`ReqNodeInlayGem`) |
| 6 | an attribute with several levels |

A node can be unlocked when one of its neighbors is, the core has the level, and he can pay. `ReqNodeLevelUp` does both, unlocking and the next level. The
client gets `PeakBoard_nodeMap`: `{node: {id, level, roleID, gemUid}}`, and `PeakBoard_roleSkill`: `{character: node}`. A recording has the core alone:
`{1: {level: 1, id: 1}}`.

Gems are records of their own in the backpack, `Backpack_gemData`: `{id, effectId1, effectValue1, effectId2, effectValue2}`.

## What it does in a fight

Health, shield, Defense and Skill Strength are added to those of the team level (`combat.grow`). The bonuses for weapons, abilities and Supers are a
factor of their own.

## What is ours, and not there yet

- That the bonuses of the board are multiplied with those of the artifacts. The client only has their names (`incDamageWeapon2` beside `incDamageWeapon`).
- Which step the attribute of a new gem has: by the weights of the table, whatever the rarity of the gem.
- What the three abilities do in a fight, and what the special effects of the gems add to them.
- The refund at the end of a season (`ReqClaimSeasonRefund`), and putting gems together.
