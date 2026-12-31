# Crota's End, the raid (200601 to 200608)

One dungeon for each part, 200605 to 200608 are the harder form ("Another Calamity"). We have no recording of the traffic, but videos exist: the list is in
[issue 358](https://github.com/KIexster/Project-Lightkeeper/issues/358). The server runs each as a list of fights
(`missions.plan`); the Abyss, the Bridge and Crota have a course of their own (`server/crota.py`). Raids are for a team, and one player can do it alone (docs/crew.md has the team).

## The Abyss (200601 and 200605)
- **The way**: the hall above with its first fights, then down (he would fall for a kilometre), 16 lanterns (`HiveLamp`, `Hive光能灯笼1` to `16`), the
  bridge and the door at the end. A lantern lights up on arrival, and its enemies come.
- **The five altars**. Take the Chalice at the marker and let it fill (15 seconds solo), then approach the marked lantern.
  One member can do this for everyone. Death or leaving during the fill frees it for another player. The server sends
  `afterActiveAltarNum` at the lantern. A filled Chalice counts for the team even if the carrier dies on the way.
  We chose lamps 1, 4, 8, 12 and 16 on normal. On hard the fifth stop is at 14, the site with five rune targets.
  Each stop uses the same underground Chalice at a new position. After four minutes the course can proceed without
  finishing that stop, with no point sent.
- **Hard rune targets**. Starting at the second altar, charge the Chalice and shoot the marked runes. If another
  player is standing, the Enlightened player leaves the shooting to them. A lone survivor can do both jobs.
  The hard map supplies the groups of three, three, four and five targets. Locally each group has two decoys.
  Only the Enlightened reader gets the marks until they fall or leave. A wrong shot is safe to retry. Each puzzle uses the
  map's Chalice Guardian at the matching numbered spawn. Break all marked runes to take away the Knight's
  immunity, then kill it to advance. Which sites to use and the order of charge, runes and fight are local choices.
- **From the client**: the places of the lanterns and the respawn points, the groups (`刷怪笼N-...` belongs to lantern N, the others to the last one),
  and how many of each kind there are. The general plan left out 134 normal and 10 elite Thralls, because no group says that they are in it.
- **Ours**: how the Thralls are divided among the lanterns, that a lantern lights up at once, that he is put down there, and that the bridge is
  there when everybody is dead.
- **The first hall**: who stands on the plate for 20 seconds (ours) lets the bridge grow, and at its end a pad throws him into the shaft.
- **Darkness**. From the first lantern on, reach the next lamp within 60 seconds or the team falls back to its current
  checkpoint. Each attempt gets a fresh minute. Weight of Darkness slows walking and sprinting between lamps.
  A 20% penalty is our choice. The client gets it separately from equipment bonuses. Required fights and Chalice pickups
  have their own pacing. The last wave opens the exit door and brings up the bridge.
- **Not done**: manually depositing the Chalice and suppressing abilities in darkness.

## The Bridge (200602 and 200606)

Both versions start by the near bank's plate. The default SpaceData location lies over 1100 metres below it.
The harder course previously put the far bank first. Each bank keeps its enemy groups, ordered here by distance
from the crossing. After the near bank is clear, suppress its two Annihilation Totems. Stand within eight metres for
12 uninterrupted seconds per totem. A solo player can use either order. Teams need a different standing
player at each totem for the full interval. If either spot empties, both clocks reset.
When alone, leaving resets only the unfinished hold. The second pair appears at the far checkpoint. The four
positions and 12-second countdown come from HiveAnnihilationTotems on both maps. Treating the countdown
as a hold, the range and the three-minute fallback per bank are local choices. An isolated client
check on 1050102 started next to each of the four totems in turn. Each hold registered. Traversal
between them and simultaneous team holds have only been simulated.
The bridge grows and stays up for solo play. The far checkpoint becomes active after the crossing.
After the near waves, take the Chalice of Light and wait for Enlightened, then pick up the sword beside it.
In a local client check starting at the Chalice on 1050102, tapping it and then the sword equipped the blade
and marked the next waypoint. The rest of the crossing has been simulated.
Stand on the plate for 20 seconds and bring the sword to the far checkpoint. A teammate arriving without the sword cannot advance the crossing. Suppress the far totems and use the sword on the shielded Knight. Two heavy or four light blows defeat him.
During the crossing each player needs the sword, the Chalice or Enlightened to enter the far half.
An unprotected player falls back to the near checkpoint. The midpoint between checkpoints is a local
boundary. Once the carrier reaches the far checkpoint the rest of the team can catch up freely.
Another teammate can charge the Chalice while the sword is held. A change of step starts the next
timer again without losing or adding a stack. Both difficulties have simulated guest movement checks.
If the wielder dies or leaves, charge again at the current bank. Both pickups move to the far checkpoint
when the team reaches it. The sword goes away with the Knight.

The single shared sword, pickup beside the Chalice, four-minute fallback for the pickup step, order, timing,
damage and persistent bridge are local choices. Multiple sword deliveries and symbols remain unimplemented.

## Ir Yut (200603 and 200607)
- Both level scripts place two phantoms to her left and right. Only the harder roster (200607) includes
  two `Wizard_Hive_Incarnation` enemies. The general plan put them in an earlier fight with two Knights.
- On hard, the Knights stay there and the two phantoms appear at their original positions when Ir Yut reaches
  half health or the first 120 seconds expire. Both phantoms must die before damage can resume.
  The second 120 seconds start when the last phantom dies. Ir Yut keeps her remaining health.
  If she survives, the team loses the encounter. The other four waves do not protect her.
  The timing, threshold and immunity are local rules. Normal mode keeps its original encounters.
- The phantom phase has been simulated, but sight lines and movement still need a playthrough.

### The runes, the locks and the choir (200607, `server/deathsingers.py`)

Only the harder form lists the seven Knights with runes and the six bearers of swords (`DungeonMonstersData`), so only that one has this part. The level script
of the normal form places the same things. Whether live used them there is not known. It was
played in the game on 2026-12-30: the Chalice, the swords and the blows with real taps, the locks partly; a script moved the player and killed the Knights and bearers.

- **The order** (videos and wiki): a Knight leaves a rune, the rune opens the lock of the Chalice, then runes open rooms with Wizards of the choir, whom
  somebody with a sword kills. After three Wizards Ir Yut can be hurt.
- **From the level script**: the gate of the Chalice (four chains, seven doors) and seven rooms, each with a chain, a door and a Wizard (`NoAttack`, buff 3018).
  In the harder form there are three runes at each chain (`HiveRuneDestructible`), in the normal form one.
- **From the client**: a rune cannot be taken by somebody who holds a sword or has another rune (`HiveCollectRune._InteractCondition`), a sword not by somebody
  with a rune (`Dungeon3InteractWeaponCondition`), and only who is Enlightened sees the button of a sword.
- **The runes at the locks need a model** (`charid`) that the level script does not name. Without one `Destructible.InitLogic` fails, and the client does not show them. Ours
  is `s3127`, an empty one: the rune itself is an effect.
- **Ours**: one Wizard after the other, without the ten seconds that a team has for all three, and without the end after two tries. A mark shows the right
  rune at the lock. A wrong one costs nothing. Which rooms, which Knight and which rune are random. Four light blows or two heavy ones kill a Wizard. The button
  of the rune (84), as the client has no number for it. After half an hour it goes on without the choir.

## Crota (200604)
- **The order**: his guards in the hall, Crota, the Oversoul, then the inner arena, and Crota once more. The
  general plan had him last, but in the hall. The chest is in the inner arena, and the level script has eight respawn points on the way there (six in
  the harder form), so the end must be there.
- **Ours**: that he goes at half of his health and comes back with it, and that the player is put into the inner arena.
- **The way inside is not done.** Of the eight points at least three have no ground ((-87,203,249), (-77,207,324) and (-84,206,340), measured in the
  game): what one walks on there, or what carries one across, is not there yet. So the player is put at the last one, beside the arena.
- The Oversoul gets its own phase after the first duel. Take the Chalice again and charge it.
  Only Enlightened players can hurt the Oversoul. If it survives for 60 seconds (our estimate),
  the standing team falls and can try again from the checkpoint. Dying costs the player their light.

### His shield and the swords (`crota.Duel`)
What we have are two videos of the live game, read by their automatic subtitles (2026-12-29), and a fan
wiki: [a guide to "Another Calamity"](https://www.youtube.com/watch?v=r_6nHJKGqe8&t=742s), [a whole run in normal mode](https://www.youtube.com/watch?v=ikcYHWmbN-Q&t=2416s)
and the raid page of [NamuWiki](https://en.namu.wiki/w/%EB%8D%B0%EC%8A%A4%ED%8B%B0%EB%8B%88%20%EB%9D%BC%EC%9D%B4%EC%A7%95/%EB%A0%88%EC%9D%B4%EB%93%9C) (as of 2026-11-19). In our own words:
1. Crota comes when somebody touches the large crystal in front of the room.
2. One takes the chalice below. It changes hands only in a pool of light: the first is left by the champion above, later ones by marked enemies below. Who
   hands it on is "Enlightened". Only they can go through the large portal.
3. Behind it are some jumps, and on the last platform the Knight with the sword. The others kill two champions and two Ogres. Before a clock runs out, two who
   are "Enlightened" light the pillars beside the portal, which opens the way back. Of its three doors one is right, and only those outside see which.
4. Who has the sword walks up to Crota, and the **clash** begins: the attack button, again and again, until the bar is full (normal mode, 41:42). The others help
   by shooting at Crota's sword (guide, 15:18). Whoever loses the clash is hit (wiki).
5. When it is won Crota kneels, and the sword cuts his shield until it is used up. **That takes two swords**: the guide says so for "Another Calamity"
   (16:03). In the normal run it sounds like two as well (45:00 to 50:39). A lost sword only costs time.
6. Now normal weapons hurt him. The Oversoul appears, only the "Enlightened" can shoot it, and if it stays the team dies (guide, 16:33).
7. At a mark in his health he flees through the portal, which stays open. Behind it are four floating Thralls. He heals himself from them, so they have to die
   first. Then he fights on himself, on a clock (guide, 17:05). The wiki calls him the Oversoul there.

**The picture** (looked at on 2026-12-29). In the guide (15:24 to 15:31) the sword bearer walks up to Crota, both swing, and the clash is on the screen. No other
button is seen before it, but the picture does not show whether coming close is enough or their own swing starts it. The bar begins at about the middle and the
clash lasts at least 5 seconds; both recordings are cut before its end. In the normal run (50:39 to 50:44) one clash is seen from the side, and Crota can be hurt after it.

**What the client has for it.** The clash is a skill of the player: 2102, one of the four that the form with the sword has (`ReplaceSkills` of 10040). No button of
the client starts it, so the server does, with a `CMD_START` in `SkillLite.HandleTotalSkillLiteEventFromRPC`. The skill opens the screen by itself
(`RaidHiveCrotaDataEntity.ShowCrotaQTEUI`: `CrotaQTEMainUIProxy` after 1.5 seconds, closed 15 seconds later). The server cannot call `ShowCrotaQTEUI`: the client
answers "Cannot Find RPC Call Method". It tells the server `CrotaQTEStart`, `CrotaQTESuccess` and `CrotaQTEFail`. The fire button counts as the button to press
(`CommonFunction.ComFire`). `HiveCrotaMiscEnum` names three buffs of the clash: 2994 at its start, 3151 when won, 3143 when lost. We do not give them.

**Open: how the server ends the clash.** Seen in the game: the client reports the win at once, but keeps the screen open and the sword away until about 17 seconds
after the start of the clash, when its own timer closes the screen. So Crota kneels until then. Three tries to close it earlier did nothing:
1. a buff on the player (3035, which `SkillEvent5136` checks for), and `CMD_CLEAR` (15) for the skill
2. `CMD_END` (11) for the skill
3. `CmdFireEnd` (5) as an update of the skill, and `CMD_SKILL_EVENT` (23) with event 5136 (won) or 5137 (lost), then 5135, which closes the screen

The last one is the most promising. For a skill that the server has started the client waits for its events from the server
(`LogicEventComponent.TriggerSkillEventByServer`), but it never got as far as the event: it answered `KeyError 1`, because the data of the event was incomplete.
The message was `{203: [[number of the skill, 5136]], 206: player, 205: {0: 17, 12: "", 13: {}}}`; class 17 (`EvArgLiteEventTimelineCMD`) also wants 1 (attacker) and
2 (victim). That has not been tried.

**What follows from it.** After a clash the client starts no blow of the sword, not even in the 12 seconds after its screen had closed (seen in the game). In the live
game the player cuts the shield while Crota kneels. Here the won clash itself takes what a sword takes, and the sword is used up 2.5 seconds after it. Crota kneels until
the client has closed the screen (`Duel.wake`), because the player cannot do anything before that, and the time without his shield is counted from there.

**The fire button.** The sword puts one of its skills (2120) on slot 0, which is the player's own fire button. `strikes.skills` used to empty that slot when the sword
was gone, so the player could never shoot again. Now the player gets back what was on the buttons before.

When the server takes the sword away while the button is held down, the client reports `AttributeError ... GetSkillPhaseByGesture` once, and goes on.

In *Destiny 2* ([Shacknews](https://www.shacknews.com/article/136793/crotas-end-raid-guide-destiny-2)) the swords break the shield, too, but with blows.

| From the client | Ours |
|---|---|
| eight swords in the level script (`InteractWeaponEntity`, prefab `CrotaSwordRelic`): six side by side in the hall, two named "test", one of these in the inner arena | that only the one in the inner arena is used, and that it lies where the bearer dies |
| the sword bearer (`负剑者`, `CE_Hive_Knight_Cleaver_Head`) is only in the inner arena, once in the roster | that he leaves his sword where he dies, and comes again for each sword |
| the form with the sword: `SkillLiteTransformData` 10040, weapon `o1040`, light blow 2100, heavy blow 2101 | four light blows or two heavy ones use up a sword. On somebody else, or on him without a shield, a blow costs what a common soldier has, a heavy one twice that |
| how large the shield is: `initMaxShieldRatio` 1.4 of `CE_Crota`, times `baseShield` of a boss (`MonsterLevelGrowthData`) | that nothing but a sword takes anything from it, and that it is back after 30 seconds with another sword |
| (videos) the clash when one is close to him, two swords, that he kneels, that a used up sword disappears | that being close is enough, that "close" is 6 metres, that he kneels until the client has closed the screen of the clash, and that after a lost clash there is a pause of 5 seconds |

- **Only who is "Enlightened" (buff 2790) sees a button at a sword.** Things can ask for a buff (`conditionBuffList`, `InteractEntity.__IsPassBuffCondition`),
  and the raid asks for this one. Outside it comes from the chalice, inside with the sword. It goes with the sword.
- **The chalice, for one player** (`crota.Chalice`): it charges in his hands for 15 seconds, then he is "Enlightened" and it is back at its place. In the live game
  somebody else has to take it from him, in a pool of light, and it kills who holds it too long. How fast it charges is ours.
- Who dies with the sword in his hands loses it, and the next one lies there. So one player alone cannot get stuck.
- He fights on behind his shield. `strikes.protect` would stop him, so only `protectedParts` is set.
- **The way behind the portal** (`crota.Portal`). The portal, its three doors, the bridges to them, the arrival point and the runes (`HiveRuneIndexMap`) are
  from the level script and the client. Who is "Enlightened" goes in and meets four enemies with guns and the Knight. With his sword in hand the
  bridges grow, and only the right door has a marker. A wrong door, or a fall, leads back to the arrival point.
  The first entry starts a shared countdown. On timeout everyone still inside returns to the hall for another attempt.
  A sword left inside is lost. A sword already outside stays with its carrier. The 90 seconds are a local choice.
  There are still no pillars to light or jumps on the way. The marker replaces those outside who see the rune.
- **The end** (`crota.meal`). Four Thralls float around him. Every 10 seconds, from 30 seconds on, he eats one that is still alive, which gives him 5 % of his
  health. The Thralls and their places are from the level script, that he heals himself from them is from the videos, and the numbers are ours. He has no shield there.
- **Not as in the live game, yet:** nobody can help in a clash, and the Oversoul follows the duel instead of overlapping it.

## Passing the Chalice

A teammate within three metres can take a full Chalice. The outgoing carrier becomes
Enlightened right away. A nearby teammate has five seconds to take it at full charge.
Otherwise the automatic return still applies (15 seconds in total when alone).
On the way to an Abyss lantern the new carrier keeps the Chalice until death, departure
or arrival. In the other encounters the new carrier starts charging it again. Range and
timing are local choices. The client button still needs a two-player check.

## What the client knows of it (Client/Addons/RaidHive)
- **Countdowns and counters** at the top of the screen (`RaidHiveCrotaTopUI`), from properties of `RaidHiveCrotaDataEntity`. Only the Abyss altar counter is set here.
  - the Abyss: until the darkness kills (`darknessWipeOutStartTime`, `darknessWipeOutConfCountDown`), and five points for `afterActiveAltarNum`
  - the Bridge: `UpdateDungeon2CountDown`; the Deathsingers: `UpdateDungeon3LogicInfo`
  - Crota: the runes of the doors in the ping menu (`dungeon4AllRuneIndexList`). We have found nothing there for the Oversoul, which has a class of its own
    (`HiveCrotaOverSoul`) with two effects.
- `HiveLamp`: `CHARGING` (8192) is dark, `CHARGE_END` (12288) is lit, `CHARGE_WARNING` (16384) is about to go out, with an effect and a sound.
- `HiveChaliceOfLight`: `carryOwnerID` says who has it. The buff "Light" adds up until it is "Engulfed in Light"; who is "Enlightened" can use a lantern.
  - **Who may take it** (`_InteractCondition`): not who carries it, is "Enlightened" (2790), is "Exhausted" (2901) or holds the sword. From somebody else
    only when their light (`chaliceBuffID`) has all its stacks. With `mustLightArea` both have to stand in the same pool of light.
  - So the light grows in the hands of the carrier. When it is full the client says so by itself (`ChaliceChargeEnd`, on `engulfedInLightBuffID`).
  - The properties: `carryOwnerID`, `chaliceBuffID`, `engulfedInLightBuffID`, `enlightenedBuffID`, `exhaustedLightBuffID`, `mustLightArea`.
    The client hangs the chalice over the carrier's head, with a sign, when `carryOwnerID` changes.
- `HiveExchangeLightArea`: a pool of light, 3 metres. The client notices by itself who stands in it (`SetInLightAreaState`).
- `HiveLamp` again: only who is "Enlightened" gets its button, and not while it is `CHARGING`. `enterChargingTime` and `enterChargeEndTime` drive its colours.
- `HiveLightAltar`: the chalice stands on it (`placeChaliceEntityID`). Only who has "Light" can put it there.
- `HiveGroupBridge`: grows from `beginChangeProgress` in `maxChangeTime` seconds after `enterActiveTime`, and goes back after `leaveActiveTime`.
- `Status_state` is made of sections of four bits; each is a state of its own, so they can be added: 2 (ACTIVE), 80 (Openning), 256 (SHOW), 12288.
