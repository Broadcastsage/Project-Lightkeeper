# Legacy

`server/legacy.py`. Activities > Adventures: clusters and enemies leave detritus. The player picks it up, up to 60, and brings it to the
Sentinel's Piece in the middle of the square. With some of it a portal opens, to a room with a boss, who has much more. When all that is needed is
there, he gets a chest. In the client its type (`ActivityRuleData.gameplayType`) is 9.

All forms of the menu are there: Arc (Fallen; activities 1400101, Heroic 1400401), Solar (Hive; 1400201, 1400501), Void (Cabal; Heroic: 1400301) and
Absorption (1400001: the first or the second), all in dungeon 320101. Which race and element a form has is in `ActivityRuleData.challengeInfoNew`.

## Where what comes from

| From the files of the game | Read off the client's screen or worked out from its code | Ours |
|---|---|---|
| the clusters, the places of the enemies, the three rooms and their bosses, the portals, the thieves and where they steal, the chests (level script `Legacy_Sewer_mix`) | how much is needed: 180, or 230 in the Heroic form, and that the portal opens at a fifth of it (a door on the bar) | how much an enemy, a boss or a cluster leaves |
| which enemies there are, for each of three races (folder `怪物范例`) | the properties and calls below | which room: at random |
| how much he can carry (`ItemData.pickupCap`), the rewards (`GameplayRewardData`) | how a cluster looks and breaks (`BaseModel`: "Legacy晶簇"), and its size; the client's own table for that, by the name of its prefab, is not in our files | how many clusters and enemies are there at the same time, how often a thief comes and how fast he steals |

There is no recording of it yet. The live game is for a fireteam of three. Here one player has to do it alone, so things leave plenty.

## The data entity

`LegacyDataEntity`, created when the player arrives:

| Property | |
|---|---|
| `stage` | 0 before, 1 collecting, 2 and 3 over: the bar shows "MAX" |
| `collect`, `totalCollect` | what he has brought (the bright part of the bar), and that with what he still carries (the grey part) |
| `maxCollect` | how much is needed |
| `collectorID` | the entity of the Sentinel's Piece (`DropItemCollectEntity`) |
| `stealing`, `stolenNumber` | a thief is at it, and what he has |

`OnPlayerStore(player, number)` on it shows "Infused Detritus +20" on the screen. How much the player carries is in his own property
`Task_etsResourceData`: `{name, icon, limit, value, nodeID}`, where `nodeID` is the name of what he brings it to. An empty one takes it off the screen.

## The clusters

`LegacyDestructibleCrystal`. At each spot the level script has one for each element and one without; only the name says which it is. The
client's page with the rules says: a Light Cluster explodes upon any damage, one with an element only when it is hit with the same. That is how it is
here. A run has the light ones and those of its element, half and half; that is a guess.

It needs `charid` (an invisible model, `s3127`), its shape, `canReportIdleEffectID` for what one sees, and `customDestroyEffect`. Without `charid` the
client can't load it.

## Not there yet

- The high difficulty with a clock (the client shows one when the player has buff 1853), and perks from the Chaotic Space.
- The special rooms (`SRMA`, `SRMB`), and the clusters and enemies that the reward room has.
- What the clusters and the Sentinel's Piece look like as it fills up (effects e30929 to e30937).
- What the bosses do. The shields of the enemies ("Elemental Modifiers" in the menu) are in `docs/shields.md`.
