# Morgran's Prey

`server/prey.py`. Activities > Adventures: five rounds of 90 seconds against waves of enemies. A round needs a number of points. Before each round
the player gets one of two mutators; they all stay until the end, make the enemies harder, and their kills worth more. In the client it is `Mutator`
(`Addons/Mutator`), its type (`ActivityRuleData.gameplayType`) is 7.

The common form uses dungeons 310101 to 310103 and two entries on 310106 (3000401 and 3000402).
These two share `MutatorHighDifficultyDataEntity` with the hardest form but use their own five-round
score and time settings. Only entries with a `hardcoreConfID` use the hardest form below.

## Where what comes from

| From the files of the game | Worked out from the client's code | Ours |
|---|---|---|
| rounds, seconds, points for each rank and for special kills (`MutatorDungeonConfData`, `MutatorMonsterScoreData`, `MutatorPlaySkillScoreData`) | the order of the properties and calls below | which area comes when, which enemies a group has (its name says "snipers" or "dogs": `KINDS`), how many are there at the same time |
| the three areas, the places of all groups, the bosses, the points where the player arrives (level scripts `Mutator_JSC_*`, `Mutator_Iron_Total`) | how the points are added up | how much a mutator does, where the client's text has no number |
| the mutators, what each is worth, and which do not go together (`MutatorsData`) | | a third of the points: the table has them for a fireteam of three |

There is no recording of it yet.

## The data entity

`MutatorDataEntity`, created when the player arrives:

| Property | |
|---|---|
| `mutatorsChoseTime` | server time: the window for choosing opens and counts down 20 seconds. `-1`: nothing to choose |
| `curMutator1`, `curMutator2` | the mutator on the left (an easy one) and the one on the right |
| `mutator1List`, `mutator2List`, `confirmList` | who has chosen which, and who has confirmed (ids of the players) |
| `selectedMutators` | all that he has. When one more comes, the window shows it for 8 seconds, then all of them for 5, and closes |
| `retryChoseTime`, `againList`, `changeAgainList` | the same window after a lost round: try again, or with another mutator |
| `curRound`, `maxRound`, `curScore`, `maxScore` | |
| `roundEndTime` | the client says which round comes, and opens the page with the points |
| `roundStartTime`, `roundDuration` | the clock runs, as long as `roundStartTime` is later than `roundEndTime` |
| `curKillStreakLevel`, `killStreakTime` | 0 to 3, and when the last special kill was. It ends 8 seconds later |

The lists have to be changed element by element (`list_append`, `list_pop`): the client does not notice when a whole list is replaced, and the window
stays open.

Another mutator after a lost round is in `selectedMutators` before `retryChoseTime` becomes `-1`. The window draws it, and stays open until it hears of
the list once more. Who wants one must not be in `confirmList`: the window would look for the points of a mutator that is not drawn yet.

`Mutator_playSkillScoreID` of the player: the kind of kill that brings more points in this run (`MutatorPlaySkillScoreData`: 1 in the air, 2 precise,
3 with a signature ability, 4 unscathed, 5 with the Super).

Calls of the client: `Mutator.SelectMutator(0 left, 1 right)`, `Mutator.SelectRetry(1 again, 2 another mutator)`, `Mutator.ConfirmSelect()`. Call of
the server: `Mutator.SyncMutatorScoreInfo({InfoType: 0, RankTier, SkillScoreID})` for each kill; the client works out the points that it
shows. (`MutatorID`, a list, would add a line for each mutator with a score of its own.)

A kill brings `(rankScores[rank] + playKillScore * scoreRatios[level of the streak]) * (1 + the mutatorScore of all mutators)`.

## The reward

The player says before what he wants (`Gameplay.SetMutatorWish(playlist, "choose1")`, property `Gameplay_mutatorWish` `{playlist: wish}`): without a
wish the client does not let him in. `GameplayRewardData` has a reward for each wish, and in the Heroic form a better one for one time a week
(`week_choose1`). On top come 30 Lumia Leaves for each run, which is ours ([strikes.md](strikes.md)).

## The mutators

These do something here. "Powerful" are all but the common enemies. Some of their numbers are in the tables: `MutatorsData.perk` names a row of
`GameplayModifierData`, and that has `params`. Where such a number is used here, the list says "table".

| | |
|---|---|
| 1001 Rampage | common enemies at half health or below deal 30 % more damage and move faster. We estimate the speed increase at 30 %. Each movement step checks health again so healing can end the boost mid-route. |
| 1002 Deadly Blast, 1007 Self-Detonation Mania | common enemies explode when they die, at once or 1.5 seconds later |
| 1006 Reflective Pulse | common enemies that are hit hurt all within 8 metres |
| 1014 Vertigo Susceptibility | powerful enemies take 75 % less damage until a melee hit |
| 1010 Buddy System | powerful enemies are linked in pairs. If the second one still lives 8 seconds after the first one fell, the first one comes back with half its health (table). It brings no points a second time, which is ours |
| 1011 Reconstruction | the first hit that would kill a powerful enemy leaves it with 1 health. For 7 seconds nothing hurts it, and it gets half its health back (table). That it does so only once is ours |
| 1021 Glass Cannon | all take twice the damage and deal 80 % more |
| 1023 Safeguard | common enemies within 5 metres of a powerful one cannot be hurt |
| 1024 Hardened Helmet, 1122 Sweet Crit | weak spots take 53 % less damage and the rest 30 % more; or, with a weapon, 50 % more and 50 % less (table) |
| 1101 Mega Impact | powerful enemies deal less damage (that they push him farther is not there yet) |
| 1105 Detonating Nuke | powerful enemies leave a great explosion |
| 1106 Resistance Injection | powerful enemies take less damage near others |
| 1107 Wild Growth | powerful enemies hurt more and more |
| 1108 Self-healing Gene | common enemies heal after a hit |
| 1110 Medic | one extra elite treats the nearby ally missing the largest share of its health |
| 1115 Anti-heal Rounds | a hit keeps him from healing for a while; a kill heals him |
| 1117 Quantum Entanglement | all take 2.5 times less damage, but the others within 8 metres take it, too |
| 1118 Sound the Alarm | a second after a death, surviving neighbours within 10 metres gain a shield worth 25% of maximum health. Refresh it on another death, without stacking or regeneration. Top up existing elemental shields to their cap and leave Shinka weak spots alone. The amount and timing are local choices. |
| 1119 Chameleon | a hit makes powerful enemies immune to its element, until 5 seconds later another element hits them |
| 1120 Lysis | powerful enemies split into three common ones: a Legionary, Dreg or Thrall (table) |
| 1121 Broken Armor | all take 40 % more damage (table), but a single hit takes at most a quarter of the health, which is ours: the table has 18,000 for weapons and 50,000 for skills |

## Flights between areas

After the mutator choice, the team goes to the launch pad for the next area. The client flies each player
along the level's trajectory. Allow five seconds beyond the scripted flight for position updates, then
move anyone still more than 15 metres away to the checkpoint. Round time excludes travel.

The first arrival and retries use the checkpoint directly. So do transitions without a matching pad
or with an endpoint more than 12 metres from the checkpoint, including some hard mode routes.

## Ammunition boxes

Each of the six routes between the lake, corridor and factory has a box (`弹药箱`) with the same
route number as the arrival point. On 310101 through 310106 the server uses the position, model
and three-metre range of that box. Interact once per player per attempt for a magazine of heavy
ammo, capped at the normal reserve. A retry makes a new box. The pickup button and amount are our
choices. With a missing route or box the old heavy ammo drop at arrival remains available.

## The hardest form

`server/hardprey.py`. In the live game it was an event for fireteams from team level 71 on, nine times from September 2025 to June 2026 (activities
3001101 to 3001901, dungeon 310105; `ActivityRuleData.schIDList`). Its rules are in `MutatorHardcoreConfData`, six sets of them:

- **Up to 12 rounds** (`highDifficultyMaxScore`). The points of all rounds are added up, and at the end of a round they must have reached its number.
  A round takes 60 or 120 seconds (`roundDurationSet`). A kill brings more than in the normal form (`MutatorMonsterScoreData` 2), but special kills and
  mutators bring nothing on top (`banPlaySkill`).
- **Two mutators** to choose from before the rounds 2 to 6 (`roundMutatorsSet`). They are always the same two.
- **An extra task** (`highDifficultyChallenges`, `MutatorChallengeConfData`) for 3000 points: 6 precise kills, for example, in 40 seconds.
- **Chests** after the rounds 2, 3, 5, 6 and 8 (`rewardRound`). The client shows how many rounds are missing until the next one.

| Property | |
|---|---|
| `roundChallenge`, `challengeStartTime` | the number of the task, and since when: the client shows its text and its clock |
| `challengeCurValue`, `challengeTargetValue` | how far he is |
| `challengeState`, `challengeEndTime` | 1 running, 2 failed, 3 done; five seconds after the end the client takes it away |
| `lastRoundMaxScore` | his best run so far |

**Team level 71**, as in the live game (`ActivityRuleData.minRoleLevel`, and its condition 43006; `minLevel` is the level that the client shows, and no limit). Below that the server refuses to look for others:
`Gameplay.ServerStartGameplayFail(activity, GAMEPLAY_MEMBER_LOCK, {"avatarData": {player: LOW_LEVEL}, "avatarName": {player: name}, "gameplayID": activity})`,
and the client says whose level is too low. (`GameplayComponent.ServerStartGameplayFail` reads it, `UValidSetGameplay` makes the same dict.)

**Ours:**
- One of the nine is open each week, all year. The client only shows it without its dates, so the server corrects its row in `ActivityRuleData`
  (`hotfix.rows`), with those things of the Heroic form that let a single player in.
- One player needs a third of the points, as in the normal form, and a full fireteam all of them (`server/solo.py`, [live.md](live.md)). A task
  counts in full.
- The run ends with the first round that is lost. From two rounds on there is the chest, one and not one for each step, with the
  reward of the Heroic form and the player's wish: what was in the real ones is not in our files.
- Task 24 checks whether the player who got the kill was standing still, as the client requests.
- For a mutator without a number of its own, that of the normal form counts.

These of its mutators do something, with the numbers of the table: 3007, 3106, 3206, 3210, 3211, 3213, 3215, 3217, 3219, 3220, 3223, 3224, 3225, 3226,
3239, 3247, 3249, 3259, 3272, 3274, 3276 (more enemies, but not smaller), 3278, 3280, 3283, 3285, 3287, 3291, 3297,
3299 (weakened is who burns, is weak or slow because of him) and 3305.

Toppling Torrent (3297) adds an eight-metre blast to server-directed enemy displacement such as a pull
or knockback. It hits players and enemies for 5% of each target's maximum health before mitigation,
including the displaced enemy. Each source has an eight-second cooldown. Ordinary movement and client
animation reports do not trigger it. There is no separate explosion effect.

Apple-Shot (3270) marks overlords and stronger enemies after eight seconds. They take half damage until
a precision weapon hit deals triple damage and removes the marker for eight seconds. We use the enemy's
weak point and a guide marker in place of a separate fruit and explosion.

Duelist (3293) lets each overlord choose its first attacker until that player falls or leaves. Other
players deal 15% less damage to that overlord. Its opponent charges the two active abilities 30% faster.
We credit extra energy about twice a second. This does not stack or affect the Super.

Gravity fields (3222) mark a random grounded player's position every 15 seconds, the interval from
MutatorGravityGenerator. After 1.5 seconds, grounded players within six metres are pulled to that point
once if the ground is known between them. The warning, distances and use of a single teleport are local.

Web mines (3103 and 3212) have a 25% chance to drop from a defeated common enemy. They use the thief's
mine marker, timing and trigger radius. They slow players for three seconds. Slowing fields (3221) apply
within eight metres of a living overlord or stronger enemy. Both send a single 35% movement penalty for
walking, running and crouching. Distances, chance, timing and strength are local. Fields have no visible boundary.

Earthquake (3295) pushes nearby combatants away when an overlord or stronger combatant takes damage, once
every eight seconds per source. Shockwave (3264) uses a local 20% chance on any rank and the same cooldown.
Both move enemies within eight metres up to three metres across known ground. Distances are local. Vehicles,
scripted runners and players stay put.

Fusion (3203) pairs regular wave enemies by rank in spawn order. The second spawn instead adds 5% damage
and extra maximum and current health to the first living partner, preserving damage taken. As for Growth,
we use the boss amount (80%) for overlords and stronger enemies and 50% for elites. Special spawns stay separate.

Missiles (3202) retaliate against hits from over ten metres on powerful enemies. When those enemies die they
fire two missiles, three for an elite. The death-only variant (3301) fires twice for base enemies and elites,
following the description even though the table gives zero for Normal. We mark the attacker's position and
allow 1.5 seconds to move two metres away, then 0.4 seconds between impacts. Each hit starts at 5% (3202)
or 10% (3301) of maximum health. The markers and timing stand in for missile flight.

Contamination (3266) gives defeated enemies a chance to leave crystals straight ahead. The count comes from the
enemy rank. We use a 25% chance and space them three metres apart. For five seconds a player within two metres
takes a hit worth 10% of maximum health before mitigation, at most once per second even in overlapping patches.
Timing, distance, probability and damage are local choices.

Medics (1110 and 3208) heal once per second. On ordinary runs they restore 25% of a common enemy's
maximum health, 15% for an elite and 10% for overlords and stronger enemies. In Hard Prey those amounts
are 30%, 20% and 15%. We use a marked elite of the round's faction near the first wave. It heals one
other enemy within 12 metres and stops when killed. The choice of medic, target and range is local.

Barrier modifiers 3218 and 3289 add a group from the area's barrier spawn markers. Its first enemy carries a barrier
of eight or ten metres respectively. Move inside to shoot the carrier. The server blocks gunfire in both directions,
including shots that would cross the sphere between two outside points. It uses the positions at hit time.
The local version uses one group per round and a marker and objective in place of a rendered dome.
It does not change Power or stop abilities, Sparrow hits or shots against scenery.

Phantom Thieves (3268) sends a fleeing treasure enemy along a patrol path in 3001201 and 3002101.
One appears 3–12 seconds into each affected round. Catch it for twice the ordinary elite score. An escape gives no points.
It leaves up to four mines, spaced at least three metres apart. Each arms after one second, lasts eight more and
detonates within two metres. The modifier supplies the cap, half-second placement interval and damage ratio.
The patrol, appearance timing, score multiplier, bomb marker, distances and use of maximum health for damage are local choices.

With 3245, overlords and stronger enemies take 10% less damage. A player within eight metres of one takes
20% less enemy damage. Here the protection does not stack and ends when the last nearby overlord dies.

The frontal shield (3251) covers elites and stronger enemies for five hits, refreshing every eight seconds from spawn.
The local rule counts hits from the forward half of the target, shared across the team. Side and rear attacks bypass it.
There is no shield visual yet.

Hard Anti-heal Rounds (3214) prevents health recovery for three seconds after enemy damage to the player's
shield or health. Another hit restarts that player's timer. The modifier has no healing pickup on kills.
Damage absorbed entirely by an overshield or barricade does not start the timer here.

The scheduled challenges (`challengesSet`) can replace the kill task. Rounds 3 and 7 ask for nine Wish-wrought Bombs in
3001101 and 3001901 (13 and 15), and in 3001401 and 3001701 (30 and 32). Use **Take** within three metres of each marker. Everyone shares the nine bombs.
The last one adds the table bonus once, before the challenge clock or round ends. The placements on the area's
walking paths, the model, prompt and distance are local choices. Missing paths fall back to the common task.

3001101 and 3001901 have Survive the Storm (14 and 16) in rounds 5 and 9. Each of three warnings targets
the players' current positions. Get at least four metres from each target within three seconds to
avoid damage. At least one player must stay up. The timing, distance, damage and pulse count are local rules.

3001301, 3001601 and 3001801 have Annihilator Swarms in rounds 5 and 9 (27 and 28).
Each arena's spawn marker specifies the opponents for the round's faction. Only the challenge group counts,
even when the ordinary wave includes the same kind of enemy. Use the two Morgran Destroyer prefabs. Two groups of three are a local choice.

3001501 has deathless rounds 5 and 9 (36 and 38). Reach the score target before the bonus can be awarded.
Deaths before this round do not count. A death by any teammate during the challenge loses the bonus.

Defend the barrier (20, 22, 35, 37) and stop the escape (21, 23) use a patrol lane and the
Defector for the current faction. Stop twelve runners, spaced two seconds apart, before they
reach the marker. Four arrivals break the barrier. The escape challenge allows ten through,
as in its task text. The route selection, count, timing and barrier strength are local choices.
The barrier is represented by its marker and remaining strength.

Wish Detritus (25) gives the team three marked crystals to shoot. For the prison (31 and 33), break
three locks and have one player reach the exit. Players can move while breaking the locks. For the
Wishing Ritual (26), defeat both Wishseekers. They only pay the challenge bonus together. The ordinary
miniboss score would finish a solo round on the first kill. These mechanics are local interpretations
of the task descriptions. All forty scheduled rounds across the ten activities have a task.

For a fixed Hard Prey challenge use the listed number with `/1`, for example `DRGATE_ACTIVITY=3001101/1`.
This local variant assigns the five `challengeMutatorsSet` entries in rounds 2 through 6 instead of opening a vote.
The ordinary number keeps the two choices. The fixed sequence applies to the direct start only, with the same level check,
tasks, score and rewards. The original activation rule is unknown.

**Not there yet:** what "significantly higher Power" is. Activity 3002101 uses the hardest rules on 310106 when its tables are available.

## Checking the full score progression

Run `python -I tools/test_prey_clears.py` with prepared tables and levels. Each available variant
starts through the activity request, votes for the first offered mutator and uses lethal hits against
the waves. The test checks combat in every round, the number of completed hard rounds and one victory
notification. It skips travel time, the real combat clock, optional challenge play and loot.
Use the individual mutator and hard mode tests for those mechanics.

## Not there yet

- The window looks for a film for each mutator. That of 1014 (`311`) is not in our files: the client reports an error, and goes on without it.
- What the shield of 1011, the link of 1010 and the protection of 1023 look like.
- Which enemies the labels for 1110 (`sp3`), 1111 (`sp4`), 1125 (`sp5`) and 1026 (`sp1`) refer to.
- 1003, 1008 and 1013 bring no points, and have no picture and no film: so they were most likely not offered.
- Other numbers of the table that are not used, because it is not clear what they are a share of, or how they go with the text: 1006 (damage 50,
  range 4, but the text says 8 metres), 1105 (0.1, 0.13 and 0.2 by rank), 1107 (three steps, 10 seconds apart), 1108 (0.2 for 3 seconds, again after 20).
- The other mutators, among them all that need shields, things on the ground or special enemies, and what the mutators above look like on an enemy
  (the client has buffs for them).
- Walls: the enemies walk from place to place as the level script has them (`lanes`), and the client lets them through what is in between.
- The live ammunition box reward and interaction, and the special rounds described above.
