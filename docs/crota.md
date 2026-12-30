# Crota's End, the raid (200601 to 200608)

One dungeon for each part, 200605 to 200608 are the harder form. Nobody has recorded any of them. The server runs each as a list of fights
(`missions.plan`); the Abyss and Crota have a course of their own (`server/crota.py`). Raids are for a team; here one player does it alone.

## The Abyss (200601)
- **The way**: the hall above with its first fights, then down (he would fall for a kilometre), 16 lanterns (`HiveLamp`, `Hive光能灯笼1` to `16`), the
  bridge and the door at the end. A lantern lights up when he is there, and its enemies come.
- **From the client**: the places of the lanterns and the respawn points, the groups (`刷怪笼N-...` belongs to lantern N, the others to the last one),
  and how many of each kind there are. The general plan left out 134 normal and 10 elite Thralls, because no group says that they are in it.
- **Ours**: how the Thralls are divided among the lanterns, that a lantern lights up at once, that he is put down there, and that the bridge is
  there when everybody is dead.
- **Not done**: the Chalice of Light and what it does, the darkness that slows a player down, the plate and the bridge of the first hall, the door.

## Ir Yut (200603 and 200607)
- Both level scripts place two phantoms to her left and right. Only the harder roster (200607) includes
  two `Wizard_Hive_Incarnation` enemies. The general plan put them in an earlier fight with two Knights.
- On hard, the Knights stay there and the two phantoms appear at their original positions when Ir Yut reaches
  half health. A hit cannot take her below half until both are dead. The other four waves do not protect her.
  The health threshold and immunity are our solo rules. Normal mode keeps its original encounters.
- The runes guarded by the Knights, their chains (`HiveCollectRune`, `HiveRuneChain`) and the choir are still missing.
  The phantom phase has been simulated, but sight lines and movement still need a playthrough.

## Crota (200604)
- **The order**: his guards in the hall, Crota, the Oversoul, then the inner arena, and Crota once more. The
  general plan had him last, but in the hall. The chest is in the inner arena, and the level script has eight respawn points on the way there (six in
  the harder form), so the end must be there.
- **Ours**: that he goes at half of his health and comes back with it, and that the player is put into the inner arena.
- **The way inside is not done.** Of the eight points at least three have no ground ((-87,203,249), (-77,207,324) and (-84,206,340), measured in the
  game): what one walks on there, or what carries one across, is not there yet. So the player is put at the last one, beside the arena.
- Not done: the chalice, the portals, the bridges of the inner arena, and what the Oversoul does (the client has no skill for it).

### His shield and the swords (`crota.Duel`)
Nobody has recorded this fight, and we found no video of it (2026-12-29). Guides of Crota's End in *Destiny 2*
([Shacknews](https://www.shacknews.com/article/136793/crotas-end-raid-guide-destiny-2)) say that Hive swords from Swordbearers break his shield. That is
another game, but the client of this one has the same pieces.

| From the client | Ours |
|---|---|
| eight swords in the level script (`InteractWeaponEntity`, prefab `CrotaSwordRelic`): six side by side in the hall, two named "test", one of these in the inner arena | that one lies there at a time, in the order of their numbers, and that the "test" one outside is not used |
| the sword bearer (`负剑者`, `CE_Hive_Knight_Cleaver_Head`) is only in the inner arena, once in the roster | that he leaves his sword where he dies, and is the last one before Crota |
| the form with the sword: `SkillLiteTransformData` 10040, weapon `o1040`, light blow 2100, heavy blow 2101 | six light blows or three heavy ones break the shield. Without a shield, or on somebody else, a blow costs what a common soldier has, a heavy one twice that |
| how large the shield is: `initMaxShieldRatio` 1.4 of `CE_Crota`, times `baseShield` of a boss (`MonsterLevelGrowthData`) | that nothing but a sword takes anything from it, that the sword is gone when it breaks, and that it is back after 30 seconds with another sword |

- Who dies with the sword in his hands loses it, and the next one lies there. So one player alone cannot get stuck.
- He fights on behind his shield. `strikes.protect` would stop him, so only `protectedParts` is set.
- Not done: the third skill of the sword, 2102 (`SkillCrotaPlace2102`, "clash"), and its passive one, 2120.

## What the client knows of it (Client/Addons/RaidHive)
- `HiveLamp`: `CHARGING` (8192) is dark, `CHARGE_END` (12288) is lit, `CHARGE_WARNING` (16384) is about to go out, with an effect and a sound.
- `HiveChaliceOfLight`: `carryOwnerID` says who has it. The buff "Light" adds up until it is "Engulfed in Light"; who is "Enlightened" can use a lantern.
- `HiveLightAltar`: the chalice stands on it (`placeChaliceEntityID`). Only who has "Light" can put it there.
- `HiveGroupBridge`: grows from `beginChangeProgress` in `maxChangeTime` seconds after `enterActiveTime`, and goes back after `leaveActiveTime`.
- `Status_state` is made of sections of four bits; each is a state of its own, so they can be added: 2 (ACTIVE), 80 (Openning), 256 (SHOW), 12288.
