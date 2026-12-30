# PvP

Players who fight each other. So far: damage between players (`server/pvp.py`) and Iron Bar (`server/ironbar.py`, its rules in `server/control.py`).

## Friend or enemy

For the client this is one number of each player, `camp` (`UConst.CampRelation.MAP`, `CampComponent.IsEnemy`): 2 everywhere else, 101 and 102 in a match
(`ActivityRuleData.teamCamp`). The server sends it, and `camp` is among what the others see of a player (`others.PUBLIC`). The client reports a hit on a
player like one on an enemy: `CMD_HIT` with the entity id of the other one.

## What a hit costs

- **The guns have numbers of their own against players**: `maxHitDamage` and `maxExplosiveDamage` in `FixPerkData`, beside `maxHitDamageMonster`. Distance
  and precise hits count as with enemies (`hitRange`, `maxDecayRange`, `minDamageRatio`, `hitRatio`).
- **Everybody is the same** in a match. `DungeonNumericalData` 5 has `weaponDamageRatio`, `hpRatio` and `shieldRatio` 0. Dot Esports describes it for Iron
  Bar as Fair Play: abilities at level one, no bonus from weapons, no talents (https://dotesports.com/destiny/news/does-destiny-rising-have-pvp). Here
  everybody has the health and shield of the first level (250 and 500), and weapon level, artifacts and gems do not count.

- **Abilities, the fist and swords** have theirs, too: `PVPVal` in `SkillLiteParamData`, without levels (`CalcSkillParamNum` with `isInPvP`), and
  `maxChargedDamageRatio` for the heavy blow of a sword (`…PVE` is against enemies). `TrovePVPVal` is for Shifting Gates.

## Iron Bar

`ActivityRuleData` 1100101: two teams of six, maps 400101 (Meltdown) and 400201 (Vostok). `DungeonData` has 100 points to win, 300 seconds and 30 more.
The level scripts have three zones each (`OccupyPointPVP`), a beginning for each team (`BornPoint`) and nine to twelve places to come back
(`RebornPoint`). Which map comes is drawn with the weights of `dungeonQueue`, 10 for each. The match runs in the session of the host, as other missions with several players do ([crew.md](crew.md)).

The client's `DungeonPvpDataEntity` wants `readyTime`, `startTime`, `endTime`, `extraTime`, the score in `camp2Score` (`{camp: points}`) and
`avatarInfo`; its result (`Dungeon.Succeed`) wants `allScore`, `winnerCamp`, `finishTime`, `mvp` (a list: the best player of each team, and each team sees its own) and `avatarInfo`.
The score on the screen moves when one entry of `camp2Score` changes, not when the whole map is replaced. A zone has `name` (A, B, C: `NodePoint{}` in `PVPMainUI`), `occupyCamp`, `changingCamp`, `statusCode`
(`UConst.OccupyStatus`: 0 nobody, 1 being taken, 2 both are in it, 3 going back, 4 taken) and `CProgress`.

## Clash and Rumble

The same match without zones (`ironbar.ZONES`). `DungeonData` has the numbers: Clash (1100201, map 400102) is two teams of six, 80 points, 300 seconds
and 30 more if it is even; Rumble (1100401, map 400104) is six players, each a team of his own, 15 points, 300 seconds and no extra time. Both use
`DungeonPvpDataEntity`, as Iron Bar does. In a Rumble the members of a fireteam are opponents, too. Tested with test_ironbar.py only, not in the
game yet.

Elimination (1100301) has rounds and `DungeonEliminationDataEntity`; the variants 1100601 to 1100603 have data entities of their own. Not here yet.

## Different from live

| Live | Here | Why |
|---|---|---|
| What a kill and a zone give: not known | 1 for a kill, 2 with two zones, 3 with all; 1 for a zone | Control in Destiny 2 (https://www.destinypedia.com/Control), which also ends at 100 |
| How long a zone takes: not known | 8 seconds, faster with two or three | **Ours** |
| How big a zone is: not in the level script | 5 metres | **Ours** |
| Where one comes back: not known | A place of the level script, near the own team and 25 metres from enemies | **Ours** |
| A kill in Clash and Rumble: not known | 1 point | **Ours** |
| Where one begins in a Rumble: the level script has two places only | Places to come back, far from each other | **Ours** |
| Bots after 14 seconds | None yet: the search goes on until somebody comes. Offline it says that it is not open | Bots come later |
| Wolf sets players on fire, too; other lasting effects | Only what hits at once hurts them | Later |
| A team that has left altogether: not known | After 10 seconds the other one wins, with 100 points | **Ours** |
| Somebody leaves: not known | The others play on. If it is the host, the match is over for all | Later: another one takes over |
| Kill streaks, medals, heavy ammunition, prizes | None yet | Later |
