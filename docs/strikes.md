# Strikes

How a strike runs in the client, and how `server/strikes.py` runs it. The first one is **The Pit** (dungeon 300301, map
3003), alone, from the menu to the chest. Client 1.4.64158322.

## Boss attacks from the prefab tables

`MonsterPrefab` says with what a boss stamps (`stampSkillID`) and what it throws (`grenadeSkillID`). `combat.extras` takes both for every prefab with
`Boss` in its name, mini-bosses included. `python -I tools/boss_skills.py` lists them, `tools/test_boss_stamps.py` checks each one.

The client only loads the data of a skill when an enemy uses it, so most of them were missing. With `DRGATE_LEVELS=1` one boss for each of these
skills (`combat.bosses`) shows it below the player, and `tools/gamedata.py` saves it. **Whoever made the tables before has to make them again.** Without
the data of a skill the boss just does not use it.

- **Stamps** reach as far as their data says (2 to 10 m). For some the server finds out who is hit (`Attack`), for others the client reports it
  (`NonPlayerGraphColliderFrame`).
- **Grenades** are bullets with a script of their own (`BulletData.workflow`). The client shows them, but does not report the explosion. So the server
  counts: flight time from `bulletSpeed`, range from `boomRange`, and from 40 % of it on less damage, down to half (`EXPLODE_…_DECAY_…`).
- **Left out**, because they do no damage in the client's data: `MS_Sphinx_Spear_Beacon`, `MS_Wizard_Default_03` and `MS_Psion_Sniperrifle_02`. Scripts of
  the live server did the rest.
- `MS_M0_Knight_Cleaver_01` has not been loaded yet.

Ours: when they do it. A stamp counts like any other blow. A grenade is for a player 8 to 35 m away, as rare as the skills of `SECRET`, and lands
where he stood when it was thrown. Of several at the same moment only one counts, because they fly apart. The others still get visual IDs,
but the server ignores hit reports for them so a late report cannot deal extra damage.

## Who has what

The client has the map, the **level script** (`JSS2`: every door, effect, enemy group and return point by name, with its
place), the texts, the film, the music and the skills of the enemies. It does not have the **course**: what comes when, how
many, and when a door opens. That ran on the live server.

So the course is written down in `COURSES`, one step after another, from a recording of the live strike
([recordings.md](recordings.md)). What the recording does not show is ours, and marked so in the code.

Three more strikes and three operations are read off a video ([below](#strikes-and-operations-from-a-video)). The others have neither. Their course
is worked out from the level script, with guesses ([below](#the-strikes-operations-and-raids-that-nobody-has-recorded)). A recording, from the start to the chest, would
replace those guesses with facts. The live servers close on February 21, 2027. After that nobody can make one.

## Getting the data

`tools/gamedata.py` makes everything, as for the other enemies: with `DRGATE_LEVELS=1` the client also loads the level
scripts of the strikes and the skills of their enemies. Without the script of a strike, the client says that it is not
available, and the server's log says why.

## From the menu into the strike

| Client | Server |
|---|---|
| `Gameplay.GetMatchHealth(id)` when START MATCHING is tapped | `Gameplay.GetMatchHealthCB(id, status)`. With 1 (few players) the client asks whether to post a listing |
| `Gameplay.SetGamePlay(id, True)` | `Gameplay_gameplayID`, `Match_confirmTime` and `Gameplay_activityState` 1: "searching" |
| | `Match.MatchSuccess`, state 12, then `Match_avatarState`, `Match_confirmDict` and state 2: the window with READY |
| `Match.ConfirmOperate(True)` | `Match_avatarState[player]` 1, state 4, then the journey |
| `Match.CancelMatch()` | state 0 |
| `Match.ConfirmOperate(False)` | `Match_avatarState[player]` 2 and state 0. The client shows who has declined and closes the window after 3 s |
| `Match.SyncMatchLoadingProgress(percent)` | the same back, as `{player: percent}` |

`ActivityRuleData` says which dungeons an activity has, and how hard they are (`combatSceneId`); a playlist lists its
activities. The Pit is 1300201 (Normal) and 1300202 (Heroic). `team()` gives the player a fireteam of one. The client only
takes that when the player is created, and `teamJoinList` has to be a list.

The journey is `OnTeleportOut` with `isMatchEnter` and `matchData` (it closes the menu and opens the loading screen), and
then `OnTeleportIn` as always. `Match.MatchLoaded` closes the loading screen. Two things to know:

- The **film** (`startMovieData` in `DungeonData`) has to be in `Movie_curMovie` before that, set as a whole. The client then
  plays it by itself, and `Movie.PlayMontageOver` says that it is over, or skipped.
- After `OnTeleportOut` the client does not show the player any more until he is teleported once more, when the loading screen
  is gone. So the strike begins with a teleport to the start.

## The course

A step is a dict. Its comment in `strikes.py` has all keys; the main ones are `text` (the objective: the client looks it up in
its own language), `enemies`, `events`, `back` (where the player comes back) and what ends it: an area (`go`), the enemies,
the orbs, a time, or the boss.

- **Enemies** come at a time, when the player enters an area, or when others are dead. `State` *Born* (51) shows how: out of a
  door (4), or with a jump over an edge (3), in so many seconds. Without a way of its own an enemy up to 80 m away fades in (6): its outline first.
  Bosses do not.
- **Shot from afar.** Enemies that wait for the player in an area come nevertheless 5 seconds into the step, once those that are there are dead, and a step
  whose enemies are all dead already is over (`passed_by`, `beaten_before`). Otherwise the gate after the first captain of The Pit stayed shut for ever.
- A step ends when its enemies are dead, but not always all: `left` and `until` are from the recording.
- **Areas**: the client has their middle, but not their size. Where it is known, it is from where the recorded player was.
- **The objective** is an entry of `Task_taskUIControlNodes`. `style1_type` 3 gives it a counter.

## Things in a strike

`create_in_space(class, properties)` with the name of the script (`belongEtsName`) and the key of the thing (`instanceID`,
`entityKey`; for a group of enemies `belongSpawnKey`). The client has the rest.

| Thing | Class | How |
|---|---|---|
| Door | `EffectDoor` | `Status_state` |
| Ray between two things | `LinkEffectMgrEntity` | which ones is in the script; `takeEffectID` -1 |
| Orb | `InteractWeaponEntity` | carried: `Interact_carryOwnerID`, and the player gets a weapon for it and other buttons (`SkillLiteTransformData`) |
| Terminal | `InteractSubmitorEntity` | `Status_state`, `Interact_open` |
| Lid of the shaft | `AnimationEntity` | `beginTime`, then `action` "AnimationOpen" |
| Middle floor | `BrokenFloor` | `Status_state` 4 shakes, 3 breaks |
| Air that slows down a fall | `BufferZoneEntity` | `Speeds` |
| A model of the map that has to go | `modelVisibleDict` of `DungeonStrikeDataEntity` | then its `OnModelVisibleChange()`. The player needs `aoiLevels` [0] |
| Chest | `UniversalTreasureBox` | `Dungeon_canPickReward` lets the player open it |

**Floors that hurt** (`hurts`): the electric lid, as long as it is shut, and the poisoned water at the bottom of the shaft.
The script has them as areas (`伤害电流`, `伤害毒水1` to `7`). How much they hurt is ours.

**The boss** (`Boss`) does one thing after another: `fight()` is a generator that yields how long it waits. His skills are
timelines (`MonsterSkillData`) with frames that wait for the server, see port.md, "Fights". `protectedParts` makes him
immune. When and how often he does what follows the recording; with a third of his health left he calls six Servitors.

**Exploding Shanks** fly to the player and burst. All of that was the server's: `State` 222 with their skill, one second
later 396 ("last words"), buff 1103, which shows the explosion, and 0.17 s later 50 (dead) with `dir` 4. It reaches 5 m and
sets off others. What it costs the player is ours: nobody was hit in the recording.

**Cursed Thralls** use the bomber melee skill that the local models list alongside passive 30607.
Finishing the attack or being killed starts a single explosion. Killing one during its windup cancels the
pending attack. The five-metre radius, fuse, damage falloff and chain reactions use the Shank rules as an
approximation. The Shank sound and buff stay specific to that enemy. Thrall visuals and balance still need
a client playthrough. Run `python -I tools/test_bursts.py` with prepared skills to check both families.

In a shared mission the host runs an explosion even when a guest kills the enemy. The host owns the
wave and checks for its last kill in `beaten`. Previously a guest killing the last Cursed Thrall or
Exploder Shank could leave an empty wave waiting forever. The fuse also stays with the mission if
the guest leaves. Public camps still use the camp owner. See `test_guest_kills_the_last_exploding_enemy`
in `tools/test_crew.py`. In a two-client run of Crota (1050104), step 19 stalled when the guest killed
the only enemy. Both players were alive and no enemies remained. With the fix the same guest kill
advanced the team to step 20 in two seconds.

## The end

`Dungeon.Succeed({...})` gives the result: the MVP, the time, and in `avatarInfo` the numbers of each player. They have the
numbers of `ResultTypeData`; what the screen calls them, and what is in the recording:

| Number | What |
|---|---|
| 1001, 1002, 1003 | damage to common enemies, elites and bosses. By `numericTier`: 1, 2 to 4, 5 and 6. In the recording 1003 of the whole team is the health of the two bosses, to the point |
| 2001, 2002 | healing for others, and for the player himself |
| 3001, 3002 | damage taken. The recording has only the first; the second one is "by shield" |
| `entryTypeDict` | the sums: 1 damage, 2 healing, 3 damage taken |
| `recordResultData` | the best the player has ever had: the same three, and `totalTime` |

The chest holds `GameplayRewardData[activity].Normal`: `first_replace` at the first time, then `default`. With
`Gameplay_activityState` 0 the player can start the strike again from there. `Dungeon.OnPlayerExitDungeon` is the way out,
`Gameplay_finishGameplays` counts.

On top come XP and Glimmer for the Energy that an activity costs: `Energy_Reward_<focusFactor>` (`GameplayRewardData`, `RewardDetail`). The
character gets that much proficiency too. A recording of a strike shows how it goes (`rewards.Rewards.won`):

- `Role_roleData[role].proficiency` and `proficiencyLevel` (`RoleProficiencyData`), and `Dungeon.GameplayAddProficiency(50, 20)` for the page
  with the character in the results. What the 20 were for is not known; we send 0.
- `Item.OnReceiveBoxItems(chest, {reward: {type: ...}, "Energy_Reward_50": {type: ...}})`, which the client confirms with
  `Item.EnsureReceiveBoxItems(chest)`.
- `Dungeon_rewardInfo` `{"Strike_Normal": {itemDict, equipData: {weapon: level}, moduleData}, "Focus_reward": {...}}` and
  `Dungeon_rewardDone` 1: the page with the rewards. They are empty again when he leaves.

**Lumia Leaves** (item 2200001) come with it, which is ours: 60 for each strike and 30 for Morgran's Prey, every time and at every difficulty
(`rewards.LUMIA`). They are not in the tables of the client. `hotfix.lumia` adds a row to what `RewardManager.GetRewardConfigList` finds for these
rewards, so that the previews show them. A team that is deployed there brings them too, by its share like everything else ([commander.md](commander.md)).
Gauntlet: Blitz, the operations and the Legendary Campaign give none.

Some activities have a better reward a few times a week (`server/highs.py`): `GameplayRewardData[activity].Normal.weekly`, instead of
`default`. The rule is in the client (`GameplayUtil._GetGameplayNormalRewardImp`), and the recording fits: `Strike_Heroic_high`, and
`Gameplay_highRewardDict.1 = 19` afterwards.

- `Gameplay_highRewardDict` is `{number: how many are left}`. An activity has its number from `ActivityTierData[gameplayType].highRewardId`;
  `GameRewardControlData` says how often (by reward level) and whether for a day or a week.
- Heroic strikes and operations have 20 a week together, from reward level 101 on, and raids have three from the beginning.
- The reward levels 101 to 110 are those of the season (`RewardLevelCfg`): 101 from team level 81 on, and one more for each stage of the season at
  team level 110. A Normal strike has nothing for them, so there the server gives what level 8 has; that is ours.

The Energy itself is not taken, as in the live game: Season 4 removed it on 26 March 2026
([The Game Post](https://thegamepost.com/destiny-rising-season-4-removes-pinnacle-energy-gacha-character-unlocks/)), and the
[official notes of 9 April](https://www.playdestinyrising.com/news/20260408/41118_1295217.html) speak of "the old Pinnacle Energy counter". A bounty gives proficiency too, 10 for a high-value one and 3 for a common one, as in the recordings.

### Rewards two or three times

At the chest there are buttons for the reward two or three times, if its row in `GameplayRewardData` has the flag `double` or `third` (501 activities,
with a condition in some rows). They cost one 5000002 or one 5000005, of which the battle pass and some vendors have the first. The client calls
`NeedUseSPB` with 2 or 3 on the chest, and opens it a moment later. The server pays and rolls the reward so many times
(`rewards.py`, `multiplied`). If the player has one of the better rewards of a week left, the first one is that, and so on until none is left; that is how
the client's warning (`TID_Interact_PY_DOUBLE_REWARD_WARNING`, with how many he gets of each) reads. What the activity itself costs is worth something only
once, which is ours. It is the same at the chests of the Realm of the IX.

## Not there yet

- Other players and bots (the shields of the elites are there: `docs/shields.md`). The live server filled up with bots after 14 seconds.
- The real course of the other strikes: that needs a recording.

## Strikes and operations from a video

| Module | |
|---|---|
| `fulminator.py`, `nexus.py`, `foundry.py` | the strikes Fulminator, Nexus Interface and The Foundry |
| `powercut.py`, `hack.py`, `lift.py` | the three operations of "Gauntlet: Blitz": Power Cut, Hack, Lift Chase |
| `breakin.py`, `menace.py`, `tabernacle.py` | the three parts of "Gauntlet: Onslaught": Break In, The Menace Above, Issakis's Tabernacle |

They are lists of steps like those of the filmed missions ([missions.md](missions.md) says how one reads them off, and what a video does not tell).
Each was played once, by three players or by six: Fulminator, the operations and the raid on Normal, the other two strikes on Heroic. The harder forms have the
same course (`missions.STRIKES`) and their own level script, so where that puts another enemy, he is there.

- **From the video**: the goals with their words and titles, their order, which kinds of enemies come where, and at which share of its health a boss
  goes behind his guards or his shield, or flees: Vanok at 55 % (two Servitors), Zephyrus at 77 % (the Sentinel), Tog'urk at 55 % (the troop of the
  Stabilizer), Vognos at 66 and 34 %, Dehlgor at 64 and 33 %, Kalviks at 82 and 50 %, Issakis at 44 %.
- **Things to shoot** (`Script.smash`, the key `breaks` of a step): the lenses of the Nexus, the cores of the Fulminator, the Shield Cores and
  Stabilizers of the Foundry, the circuit breakers of Power Cut (in the first room eighteen, as in the video). They are `Destructible`,
  `DynamicPillar` and `RaidHopeCrystal` of the level script, with `Status_state` 2, and 3 when they break. The client reports the hits on them like
  those on an enemy. How much they bear is ours. After four minutes he goes on in any case. The level script does not say which model they have:
  it is the one of `BaseModel` whose name in the table fits, the lens of the Vex for the Nexus for instance. A `DynamicPillar` has to be there
  closed (1) before it opens (2), or the client does not show it.
- **Power cells** (`Script.fetch`, the keys `cell` and `brings`): the `InteractBuffTransportEntity` of the level script with the prefab
  `Raid1BarrierBattery`, in Lift Chase and in The Menace Above. He takes one like the orb of The Pit and holds it instead of his weapon
  (`SkillLiteTransformData` 10008). When he dies he has to get it once more.
  The Menace Above has three rounds of two rooms each (#360). Solve a new passcode on each visit.
  For solo play, breakers stay broken after the first visit. The cell is put down at the end of the electrified
  corridor so the player can fight there. At the central end of the portal, pick it back up for the delivery.
  Dying on this leg returns the player to that pickup. The active portal and its effect disappear after crossing.
  A waypoint counts each delivery. After six deliveries, board the central lift. It follows the level's 20-second
  ascent. The team regroups at the upper checkpoint by teleport after the ride, including anyone left behind.
  The sequence, checkpoints, activation range and reuse of second-round spawns for round three are ours.
- **Issakis** (the keys `weak` and `core`): eleven weak spots of `MonsterWeakSpotData`, of which one opens, by chance. Nothing else hurts him until it is
  broken. Then his energy core is open. A portal takes the group to the control room. The server chooses a weak
  spot there, shows its label to the team, and opens that same spot on return. The extra objective stands in for
  reading the original monitor. Use the glow on the boss to confirm the target.
  After the reveal, hitting another one of the eleven targets drops the standing team at the arena checkpoint (#360).
  The closed core, unidentified hits, and hits after the break are safe. The same target stays selected on retry here.
  During each exposed core phase, jump when the Arc wave warning replaces the objective. Every 12 seconds it hits
  grounded players below 2 metres above the arena checkpoint in round one and 5 metres in round two. The 1.25-second
  warning, interval, heights and 150 ground damage are ours. This checks the team at once, without a moving effect.
  A hit can break the selected spot before its two-second reveal. The phase waits another 1.5 seconds after
  the break, so checking the step alone could still send OPEN after BROKEN. `tools/test_issakis.py` covers all eleven spots and the core.
- **The bar of a boss** is at the top of the screen, as in the video (`SetMonsterHpUI`).
- **Ours**: how many enemies a group has (so that the sum comes near `DungeonMonstersData`), how near one has to come to a goal, and when the
  helpers of a boss come. One player has the same enemies as three or six.
- **Passcodes** (`codes.py`), in Hack (one in each of three rooms) and in The Menace Above (at the gate and in both control rooms). A big screen
  (`RaidHopePortalScreen`, two parts: the back and the sign) shows a sign out of an outer and an inner figure (`graphicTag`, `graphicPointTag`),
  and every terminal (`RaidHopeOperationDesk`) has a screen of its own (`GraphicTagEntity`). In Hack the right one shows the same sign. In
  the raid each shows only a part (`halfPatternFlag`: 1 inner, 2 outer, 3 all), and the two that make the sign are right. All that is as in the video.
  `Status_state` of a screen: 4 the sign, 2 it is right (green), 3 it is wrong (red); of a terminal: 5 a blue ring, 7 a red one. The signs are
  drawn by lot. In the control rooms of The Menace Above a wrong terminal drops the standing team (#360).
  The players return at the room checkpoint with any correct half retained. The teaching gate and Hack remain safe.
  Ours: how long a wrong terminal stays red (3 s), that the order does not matter, and that the sign stands one metre
  in front of the place that the level script gives, because there the client shows it behind the big screen.
- **Scorch Cannons** (`Acts.leave`). Where a Scorch Vandal dies his cannon lies (`InteractWeaponEntity`), as the objectives and the level scripts say.
  He takes it like the weapons of Shifting Gates (`SkillLiteTransformData` 10004, the weapon `o1027`), and one hit breaks a circuit breaker or a
  crystal. It is gone when he dies or when there is nothing more to break. Ours: that any other weapon breaks them, too, only slower, and that
  the cannon has a whole magazine (99).
- **The prisms of the Nexus** (`Acts.leave`, too). The Minotaurs of this strike (`Strike3_Vex_Minotaur`) leave a `LaserPrism` (form 10009, the weapon `o1031`):
  100 bullets, no reserve, and 40 s, then it is gone (`pickedLifeTm` in the level script). He keeps it when the last lens is broken, as in the
  video. The blue box around the big arm (`锁定罩特效`), how it bursts, the arm that turns to glass and falls apart (`ArtModelMgrEntity`,
  `takeEffectID` 0 and 1: its groups), the stream of data where he goes on and the light that holds Zephyrus are things of the level script; when
  they are there is from the video (`sets`, with `GONE` for what is not there any more). Ours: that eight hits break a lens (in the video each
  cost about as many), that every other weapon breaks them, too, and that the mark over a prism has no hand in it.
- **The tunnel of the Nexus**: five belts that speed up the Sparrow (`AccelerateArea`; the client does that) and three fans of beams (`LaserEntity`).
  They turn by 45° a second, clockwise for him who comes, as in the video. The level script does not say that. Whether a beam hurts is not known.
- **Hot ground** (the key `bursts`). When a Stabilizer in the room of Tog'urk breaks, the platform in front of it gets hot and stays so (`左灼烧范围特效1`
  and the others). It costs 110 every half second; in the video it was 100 to 130. Ours: how far it reaches (10 m) and the warning of 1.5 s.
- **What one sees** (`sets`, `Script.about`): the steam over the vent of the Foundry and the air that rises, the current that Vanok draws out of
  the towers, the one that comes out of their cores when his Servitors are dead, and how a core breaks. The effects and their places are in the
  level scripts. When they are there is from the video for the vent, the current and the cores, and ours for the rest.
- **Break In**: two consoles (`RaidHopeAltar`, `Status_state` 1 a white beam, 2 captured, blue), the Access Key (`RaidHopeKey`: InteractData 41 and
  buff 1000028) and the drawbridge (`RaidBuildingBridge`: 1 up, 2 down, with `changeStatusTime`) that comes down when both consoles are captured. Who
  has the key gets through the big round doors (`FilterDoor`: 1 not there, 2 closed for everybody, else open for the buff in `canPassBuffID`, which
  the level script leaves out). At the end the gate rises (`RaidHopeDoor`: as soon as it has a state). Ours: a console is captured as soon as one stands
  on it, and he loses the key when he is over the bridge. The three rounds (#360) each have a fresh key, a pair of Scorch
  Vandals and one breaker, from the lowest to the highest. After the first two the team returns to the starting bank
  automatically. Only the last round uses the two far consoles. The order, return and repeated waves are local choices.
  A cannon breaks a core in one hit. Other weapons still work and the usual four-minute fallback applies.
- **Fulminator, from a recording** by another player of the community (a video does not show when things happen, nor which skill is which):
  - **Trip mines** (`mines.py`, the key `mines`): ten `TripMine` of the level script around the elevator. Who touches a beam sets it off, and so does
    a shot. How long each beam is, is from the recording, and so is the radius of 7 m. What it costs is ours.
  - **The storm of the last fight** (`storm.py`, the key `storm`): the rain (`Weather_weather` on a `WeatherVolume`), the light (`worldWeathers`), the
    current in the four cables, and the tower that opens, turns, and closes when Vanok is dead.
    The closing sequence lasts seven seconds. Leaving during it detaches the storm in `Acts.over`.
    Delayed callbacks check that the same storm is still attached, even while the old `Acts` object remains in the session.
  - **Vanok in the control room** (the keys `roars` and `flees`): he roars and runs away. Nobody can stop him.
  - **Ships** (the key `skiff`): the fourth group and the helpers of Vanok come in one. When they get off is ours.
  - **What Vanok does** (`combat.SECRET`): a blow around him, a leap at the player, a storm around him, a heavy shot. The live server hurt the
    player in that storm with a workflow that nobody has; how far it reaches and what it costs is ours (`combat.STORMS`). In two more skills
    (`MS_Captain_Strike1_02`, `_05`) lightning strikes at places that the server makes as magic fields. The client did not show ours (20010,
    20009 and 501 as `MagicField`, 2026-12-29), and nobody can get out of the way of what he does not see, so Vanok does not use them.
  - **Marauders** appear out of the air (two workflows, `enemies.cloak`), and the **music** goes on with the steps.
- **The control room of Fulminator** (`Script.capture`, the key `zone`): the `OccupyPointPVE` of the level script. He has to stand in its ring (5.5 m)
  for 55 s, as long as it took the three in the video. The client shows the bar. That what he has does not get less when he leaves is ours.
- **Slag** (`orbs.Slag`, the key `slag`), the "bomb" of The Foundry. The Colossi and the Centurion whom the level script calls "掉球怪" leave it when
  they die: an `InteractMissileEntity` with the prefab `genakurongzha`. He carries it (`SkillLiteTransformData` 10012) and throws it, as the orbs of
  the Leviathan ([leviathan.md](leviathan.md)); at a Shield Core or a Stabilizer it breaks that. Ours: slag that hits nothing is back after 15 s, any
  other weapon breaks them, too, only slower, and it counts as a hit when it ends in the middle of a core without the client calling it one.
- **High-voltage lines** (`GroupingRayTrap`, 1 off, 2 on) in The Menace Above and in Lift Chase, as in the video. The client says all the time while
  he is in one without a power cell (`TriggerInTrap`). What that costs is ours: 150 every half second, like the lid of The Pit. So is when they go on.
- **Messages** (the key `message`): what appears at the top of the screen, such as "Gate opened" (`MessageData`). Four of them can be read in the
  video. The others stand next to those in the table, and where they belong is our guess from their words.
- **Not there yet**: the last fight with Kalviks is at the top, not on the way up. The elevator of the raid that one charges is
  missing, Break In has none of its time limits, and nobody has to help him.

## The strikes, operations and raids that nobody has recorded

"The Pit" has its course from a recording (`strikes.COURSES`). For all others `missions.plan` works one out from the level script, as
for the missions ([missions.md](missions.md) says how, and what of it is a guess). That covers the kinds of
`ActivityRuleData.gameplayType` in `missions.TEAMS`: strikes (8), operations (5), raids (6) and their harder forms.

- The way in and the end are those of "The Pit": the search for a fireteam, the film at the start, the result, the chest
  (`UniversalTreasureBox` of the level script), CHALLENGE AGAIN and the way out. In between the story runs as in a mission (`Prologue`).
- A form without a list of enemies (`DungeonMonstersData`) takes that of a dungeon with the same level scripts, or in the same space
  (`listed()`).
- The order in an operation is that of the names: "2楼" (floor 2), "P2", "房间2" (room 2), "刷怪笼2-" (cage 2), and in each of these parts
  "波次3-1" (wave 3). The return points are called "阶段3" (phase 3). A boss comes at the end of his part, and the greatest one at the end
  of all, or the one at the chest if there are several (`ending()`). Where a boss belongs is ours.
- **Coliseum** (`998501`) has a last fight of its own (`server/coliseum.py`, `missions.ENDS`). Nobody has recorded it. From the client are: the
  order, out of the commentator's lines (`game_Strike_Strike5_Strike05_part7_1` to `_10`: the War Beast begins, its tamer joins, each falls by
  itself); the traps (`CabalTrap` tells the server with `ReqEntityEnterClientRadar` when that beast steps into one, and only then); the beast's five
  weak spots, legs and tail; and who stands on the terraces in which phase (names in the level script). Ours: when a phase begins (75 and 40
  percent of what the two have together), that a trap holds the beast for 8 seconds and opens again after 25, and that its weak spots are open
  just then. Only the three arena `CabalTrap` entities can trigger the hold. The cage shares their scene and previously
  could start the same hold and cooldown if reported as the trigger. A blow that is still to come has to be dropped when a trap catches it: after the state 269 it is a script error.
- **Apadana** (`300701`) has its bosses from `server/apadana.py`. From the client: who is there (`DungeonMonstersData`; with this course the
  numbers of all kinds are exactly those of the list) and the parts of the last fight (level script `RSS6`). Six "keepers of the dream" stand
  around Jaloc, Dreamkeeper; then comes the phantom of Ta'mor; in another place six more keepers, three tentacles while Ta'mor watches, and
  Ta'mor himself. Ours: that the keepers protect Jaloc two at a time (at 100, 66 and 33 percent), when the helpers of the phantom come, and who
  is in the groups without a list. The Arc and the Solar form (`Strike6_..._Boss_Arc`, `_Solar_Float`) are not in the list of this strike.
  A tentacle has seven weak spots in `MonsterWeakSpotData`. One, at its top (`..._WS4`), has no health of its own: it is open while the tentacle
  lives, and a shot there does six times the damage (`hitRatio` 5, as with the core of a Walker). That this is the one is our reading; a player's
  guide of the raid with Njorun only says that one shoots a glowing spot on each tentacle. The other six, three "right" and three "wrong" ones at
  its foot with 16 and 8 percent of its health, stay shut and count as no weak spot: nothing in the client says when they open or what a wrong one does.
- **The operation on the tracks** (`210401`) has its way and its Servitor (Labiks-2, Ablator) from `server/track.py`. The general plan wanted the
  player within 26 m of each group, but in the parts 2 and 3 he stands on a platform over a chasm, and the enemies on others: the nearest group is
  31 m away, so nobody could get past part 2. From the client: the places where the platforms begin and end, the groups (they stand where the
  platforms of the enemies end), the three places of the Servitor and the four waves of part 4. Ours: where his platform stops in part 3, that it
  goes on to the respawn point of part 4 (there is no ground), that he is put on it after part 1, that the platforms of the enemies are there from the start,
  and that it is one Servitor, which flees with 66 and with 33 percent. The batteries, the power walls and the black hole of the level script
  (`InteractBuffTransportEntity`, `GroupingRayTrap`, `GPBlackHoleModifier`) are not done.
- **The operation of the compactor** (`210501`) has its way from `server/compactor.py`. The general plan began with a Wizard 95 m above the first room
  and went to the respawn point of part 2 before part 1. The level script marks the real way with numbered respawn points
  (`SpecialProcessRebornPoint`), and the names of the groups say where they belong. Ours: which group waits at which point (`P1特殊阶段复活点3` has no floor below it, so another place is used), and that the three waves of
  the last fight come at 75, 50 and 25 percent of the Ogre. Left out: that one Wizard. Not done: the
  cores (`RaidHopeCrystal`), the traps, the doors and the moving wall of fire.
- **The operation of the key** (`210601`) has its way and the fight with Motraks-2 from `server/monitor.py`. From the client: the respawn points of the
  way, who is there, and three rooms around the eye with three small eyes at the walls of each (`SpiderEye`; the general plan had put eight of the
  nine where their guards stand). Ours: that the rooms wake one after the other, at 80, 55 and 30 percent, with their guards. Not done: the heat in
  the rooms, and the enemies that drop a ball (buff 2448) for the engine in the middle (`CombatDestructible`, two rounds). The groups A0 to C2 have
  no list of enemies in the client, so they are empty.
- **The operation of the collapse** (`210701`, twice Ogrom the Cursed) has its way from `server/collapse.py`: along the numbered respawn points, first one way with its hall and
  Gladiator, then the other. The general plan mixed the turrets and the waves of both. Ours: which group waits at which point, and that he is put at the
  beginning of each way, because we know nothing in the level script that leads there. **Not solved:** the floor in the middle
  of both arenas, three `BrokenAnimFloor` things each. Without it one falls through. We created them with the status 2, 256, 258 and 1, before he
  came and while he stood at the door: he still falls. The rim around the middle is solid (measured in 20 places), and
  the Gladiators stand on it, so the fights are there: he is put on the rim of the first arena and can walk to that of the second, and the mutants
  that belong to the middle stand beside the Gladiator. Not done: that the floor breaks, and the phantoms (`输出幻影`).
- **The operation of the torches** (`210801`, "Incomplete Domain", with Halimedron) has its way from `server/torches.py`: three places with a candelabrum each, then the lower and the upper arena.
  From the client: who is there, the names of the groups ("0-1" to "0-7" first, then "1-1" and so on) and the respawn points. Ours: the order of
  the places, three waves in each, that he is put at the beginning of each, and that the Minotaur is only in the upper arena (in the game he goes
  from one to the other). Not done: the sparks that one gathers and brings to the candelabra, the nets, the way between the arenas.
- **The raid with Njorun, the Ahamkara** (`200503`, harder `200506`) ends with him now (`server/ahamkara.py`). The general plan left him out, because the
  game's list has him with "Test" at the end of his name. From the client: he and the chest are in the middle of the first hall, two rooms are high
  above it, and there is a place "inside the ball" with six waves. Ours: that one meets him first and last, that he goes at half of his health and
  comes back with it, and that the player is put in the hall again. Not done: the six places to capture in the hall, the balls that one carries,
  the flight through the tunnel, and his long tentacles (`CompositeMonster`). Four tentacles of the list are missing.
- To read a line nobody has recorded: set `Dialog_dialogData` to its *name* (`DialogData[key].id`, not the key) and the client shows it.
- The strike 300902 is left out: its map was never published (`SpaceData.notPublished`), and the client has no page for it.
- About 50 of these activities have no page in the client (`ActivityShowInfoData`). No menu leads to them. If the server starts one all the
  same, the client stops at the loading screen.
- **What makes them special is missing**: the phases of the bosses (they fight with skills of theirs, see "Fights" in `port.md`), plates,
  orbs, and the tasks of a raid that need several players. Nobody knows the rules of those from the client alone.

## What is open in the menu

The client works that out by itself, from the schedules of its tables (`ScheduleData`). Some of them count the days since the server opened:
"4,[ST]09:00:00" is the fourth day at nine. The server says when that was with `ServerOpenTimestamp(time, zone, "")`, right after it has
created the player: the client asks its schedules once and remembers the answer. Without that call it takes today, and the raids ("Gauntlet:
Onslaught", schedule 326001) stay locked. We say 2025-08-28, the day of the worldwide release (`gate.OPENED`).

Some entries of the menu stand for another activity every day (`gamePlayListRotate` in `ActivityRuleData`): the raid and its hard form, one
operation and one strike for experts. Which one it is, the client reads from `Gameplay_rotateGameplay`, `{entry: activity}`. Without it, it shows a
page without a name and says "Unavailable at the moment". The page counts down to the next change, at the daily refresh. The order in which they
come is ours, and who plays past that hour has the old ones until the next login.

## The Legendary Campaign

`ActivityRuleData.gameplayType` 27: sixteen missions of the story in a hard form, alone. They have their own level scripts and run like the
strikes that nobody has recorded.

| Property of the player | |
|---|---|
| `Gameplay_legendMissionList` | the pages that are open (`entranceID`). Without it the page only says "LOADING" |
| `Gameplay_LMTaskDict` | the two times to beat, under 7 and under 10 minutes: 0, or -2 with the reward (`UConst.LMTaskState`). Four missions share theirs |
| `Gameplay_lmWeeklyItemLimit` | the Infusion Cores of this week by page. Until there are twelve, there are more of them in the chest (`GameplayRewardData`, `weekly`) |

- The state of the mission is a `DungeonLegendaryCampaignDataEntity`. `gameStartTime` starts the clock on the screen, `gameEndTime` stops it.
- `reviveTime` is how often the player can still come back: two times (`DungeonNumericalData` 35, `wipeOutLimit`). After that
  `Dungeon.Failed` with a result like that of `Dungeon.Succeed` ends the mission.
- In the live game four of the missions were open each week, until the reset on Monday. That1Guy, who played it, knows two of the weeks: "Surrounded,
  Revelations, Forgotten Bounty, Trespassers", then "Mine Rescue, Labyrinth, Desperado, Armageddon", and each mission "switches between" two shields
  and Shinkas each time it comes. The data fits: the sixteen pages are eight missions with two forms each (`ActivityRuleData.challengeInfoNew`), which
  makes four weeks. With `DRGATE_LIMITS=1` ([upgrades.md](upgrades.md), "Which activities are open") only those of the week are open.
- A fall out of the place costs a revive too, as he says: in the areas that the game has for it (`OnLeaveVolumeAfterTime`), and below the floor, where
  only our server sees it. "Surrounded" has no such area at all (`OfflineLandMineData`), the other seven do.
- Which four a week has is from the dates of videos: [Labyrinth on 14 May 2026](https://www.youtube.com/watch?v=uqND-VD7wvc), then
  [Surrounded on 18 May](https://www.youtube.com/watch?v=jFI6wde3iis). In 2025 the two groups took turns as well, but on the other weeks:
  [Revelations on 4 September](https://www.youtube.com/watch?v=-NMqNbUFxRw), [Labyrinth](https://www.youtube.com/watch?v=VwkAjYBzVyA) and
  [Desperado](https://www.youtube.com/watch?v=WAg1OLty2fs) on 23 September, [Forgotten Bounty on 1 October](https://www.youtube.com/watch?v=zwbNTnTfahM).
  These are the dates of the uploads, not of the runs. If they fit, the live game skipped or repeated a week in between; that is our conclusion, no
  source says so. We count from the latest one (`strikes.SEEN`).
- **What is ours**: without the switch all sixteen are open from the beginning. Which of its two forms a mission has in which week is a guess. Who is online on Monday at 4:00 gets the new four at once. Falls where the server finds that there is no ground cost
  nothing: we do not know every platform. The rewards for the times come by themselves with the result, no recording shows how
  the live server gave them. The special enemies ("Shinkas") are missing.
