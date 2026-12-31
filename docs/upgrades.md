# Upgrades: how a character gets stronger

`server/relics.py`, `server/artifacts.py`, `server/feats.py`, `server/talents.py`, `server/traits.py`, `server/weaponry.py`, `server/conditions.py`. Client 1.4.64158322: Relic Abilities, the Talent Tree, Ascend,
artifacts, weapons with their mods, the Power, and the conditions that the client waits for.

## The pages

The Characters screen has six pages: Overview, Relic Abilities, Artifacts, Talent Tree, Ascend (mythic characters) and Lore. All but the last are functions
that the server opens, `FunctionOpen_funStateDict`: 0 is open, 2 is hidden. Elsewhere a function that the server does not mention is open; on this screen it
is locked (`CharacterUIManager.InitFuncOpenState`).

| `FunOpenData` | |
|---|---|
| 1001 | Overview |
| 2011 | Relic Abilities |
| 1009 | Talent Tree |
| 2009 | Artifacts |
| 2042 | the Power |
| 2014 | the levels of weapons |

The live server opened them one by one, when the player had come so far in the Handbook and in his quests (`unlockCond`, `UnlockConditionData`). Here they
are open from the start, because most of those quests are not there yet.

## Where the levels are

`Role_roleData[role].reliquaryData.levelData` has a number for each place (`UConst.ReliquarySlotIDConf`); `ReliquaryData` says what a character has there:

| Place | Field of `ReliquaryData` | |
|---|---|---|
| 1 | `superAbility` | the Super, level 1 to 18 |
| 21, 22 | `activeSkill_1`, `_2` | the two abilities, level 1 to 18 |
| 23, 24 | `activeSkill_3`, `_4` | the melee attack and the finisher: always 1 |
| 25 | `awokeSkill` | not there yet |
| 31 | `passiveSkill` | always 1 |
| 41 to 45 | `passive2_1` to `_5` | the steps of Weapon Mastery: 0 or 1 |
| 51 to 53 | `speciality_1` to `_3` | the traits: 0 or 1 |
| 61 to 66 | `talent_1` to `_6` | the Talent Tree: 0 or 1 |
| 71 to 77 | `halo_0` to `_6` | what comes after it for four of the characters |

`Reliquary_nowReliquaryDataDict["skillActiveLevelData"]` has the same once more for the character that the player is now, by the numbers of the abilities. The
client asks it in a fight (`ReliquaryComponent.GetSkillLevel`, `IsPerkUnlocked`).

## Upgrading

| Call | Answer | What it takes |
|---|---|---|
| `Reliquary.TrySkillLevelUp(role, ability, level)`; 0: one more | `Role.RoleSkillUp(role, ability, level)` | `RoleData.skillLvUpCosts`; the level has to be allowed by the team level (`RoleTeamLevelData.skillLevel`), 17 and 18 from team level 80 on |
| `Reliquary.UnlockPassiveSkill2(role, step)`, from 0 | `Role.RolePassiveSkill2Unlock(role, step)` | `weaponMasteryUpCost1` to `5`; the first three a Power that the character has had once, the others team level 66 and 80 |
| `Reliquary.UnlockSpecialNode(role, number)`, from 0 | `Role.RoleSpecialityUnlock(role, number)` | `traitUnlockCost1` to `3`; team level 15, 46, 71 |
| `Reliquary.UnlockTalentNode(role, number)`, from 0 | `Role.RoleTalentUnlock(role, number)` | the character's Light Crystals (`TalentUnlockData`): 6 for all of a mythic character, 12 for a legendary one |
| `Reliquary.UnlockHaloNode(role, number)`, from 0 | `Role.RoleHaloUnlock(role, number)` | one Light Crystal; the first is free, and comes with the sixth talent |
| `RolePrime.UpgradePrime(role, common)` | `primeLevel` in `Role_roleData` | 40 to 70 pieces of the character's condensate (`RolePrimeLevelData`, `RoleFragmentData`); `common`: the universal one for the rest |

The names of the prices are in `RoleData`, what they are in `CostData`. The Talent Tree does not look for the crystals in the inventory but in
`Reliquary_specialityItemDict` (role: how many).

**Missing materials.** With *Auto-Compensate Materials* on, the client looks for a way to make what is missing (`ItemUtil.SmartCheckCostMachine`), shows it, and
then sends the same call: the server has to do it as well (`rewards.ways`): a chest that has the material to choose from (`PanelJumpLogic`), a recipe
(`ItemComposeData`: three Relic Shards and 300 Glimmer make one of the next kind), or something that is dismantled into it.

**Steps back.** `ReqSkillLevelReset`, `ResetPassiveSkill2`, `ResetSpecialNode` and `RequestResetAllSkill` give back all that was paid (the client shows it before;
the reward is called `RoleSkillLevelReset`). The answers are `RoleSkillReset`, `RolePassiveSkill2Reset`, `RoleSpecialReset` and `RoleAllSkillReset`. That ends
with chapter 7-2 of the Handbook, number 22 ([condition](#conditions) 85001).

**The Overview page** has two small buttons with calls of their own: `Role.SetStarRole(role, on)`, a star for the player's favorites, which come first in the
list (`Role_starRoleList`), and `Dress.SetHelmetShowFlag(role, on)`, with or without the helmet (`showHelmet` in `Role_roleData`).

## What the levels do

`SkillLiteParamData` has the numbers of the abilities for each level (`PVEVal`, `PVEVal_2` to `PVEVal_18`), and in `skillID` whose level counts. At level 18 an
ability does four times the damage of level 1. The client itself adds nothing to that (`SkillParamFormulaData`: all of them are `base`), so we do not know how
the live server came to its damage.

**The team level** makes a character stronger as well (`RoleTeamLevelData`): `baseHp`, `baseShield`, and Defense and Skill Strength on the Overview page
(`baseDefence`, `baseAbility`). Constants for those two are in the client (`ConstData`), but no formula. We use them like this (`combat.toughness`, `.skilled`),
and **the formulas are ours**:

- an ability does `1 + Skill Strength / ABILITY_EFFECT_RATIO (125)` times its damage;
- a hit costs the player `1 - Defense / (Defense + DEFENSE_LEVEL (15) * level of the enemy + DEFENSE_CONST (250))` of what it would.

Nothing changes at team level 1, where both are 0. At level 60 abilities do 3.17 times as much, and 0.76 of a hit gets through. It fits the enemies: at level 60
they have 8.5 times the health of level 1, a weapon of that gear level does 3.9 times the damage, and an ability with the level that is allowed then 7.8 times.

**What talents, traits, Weapon Mastery and Ascend do in a fight** (`server/talents.py`, `server/traits.py`, `server/kits.py`). `SkillLiteParamData` has their numbers. The name
of a number does not always say whose it is: `102_t6_01` belongs to the *third* talent of Ikora, `204_t4_03` to the fifth of Jolder. `TEXT_TOKEN` in
`SkillInfo` says which numbers the text of a skill has, and that is what counts. What the texts say in English is from the Destinypedia, whose pages of the
characters quote them (`destinypedia.com/Wolf/Rising` and so on). Both agree with each other for all that is here. Some numbers are left over from older
versions and in no text (`204_t4_11`, a shorter recharge time for Jolder).

| Talents that always count | |
|---|---|
| one ability hurts more | the Super: Ikora the Hidden 5, Siorra 5, Umeko 4, Efrideet 3, Estela 5; another one: Ikora 3, Gwynn 3 and 5, Tan-2 4, Ikora the Hidden 4, Kabr 5, Jolder 5, Xuan Wei 5, Maru 5, Finnala 2, Kabr (211) 4, Ning Fei 3, Wolf 3, Umeko 3 |
| one ability is ready sooner | Tan-2 3, Attal 4, Kabr 4, Xuan Wei 3, Finnala 3, Kabr (211) 3 and 5, Siorra 3, Wolf 4: `rateData` of its slot, from which the client counts by itself |
| others | Wolf 5: what burns, burns 12 seconds instead of 8. Gwynn 4: more healing |

| Talents and traits that wait for something | |
|---|---|
| Ikora, trait 2 | Nova Bomb hurts more for each enemy that it reaches |
| Tan-2, talent 1 | more damage in Duskstar, hits hurt less in Dawnstar |
| Attal, trait 1 and talent 6 | Mint heals him during the Super; more damage after Mint Mend in the Super |
| Estela, talent 1; Siorra, talent 2; Jaren, trait 2 and talent 2 | hits give health: of enemies with Misfortune, of those with Corrupt (and when one of them dies), with abilities, after Emergency Evasion |
| Maru, trait 3 | who dies in his Super makes it longer |
| Finnala, trait 1; Ning Fei, trait 1; Efrideet, talent 1 | a kill gives an ability energy back (and Efrideet health) |
| Ning Fei, trait 2 and talent 2 | the Super hurts more with each hit in a row; more damage after the invisibility of Sidetrick |
| Wolf, trait 3 | more damage to elites that burn |
| Helhest, talent 3 | more for his Weapon Mastery |
| Umeko | Voidstep heals her every second (it does not get stronger yet as the text says); talent 1: the second one within 6 seconds at once, too |
| Attal, talent 2 | each hit of Arc Missile: hits hurt less, and more healing. Ours: that each hit is a ricochet |
| Kabr (211), trait 3 | precision hits hurt more while a barrier is there |

**Corruption** (`server/corruption.py`) is the energy of Estela for her Illusions. The client keeps it in the slot of her passive skill (2184, FireType 90),
and `Skill2212.CanUse` refuses the ability without that slot: she could never use it. A hit with a weapon gives 1.5, ten times a second at most, and each enemy
that gets Misfortune 7. From 15, 40 and 100 on, an Illusion has level 1, 2 and 3, and takes that much; 10, 15 or 20 come back when it is gone. Trait 2 makes
it faster during the Super, talent 6 gives some every second. Ours: that it begins full, that an Illusion leaves what is above its level, and that a fight is
over 2.5 seconds after the last hit.

**Weapon Mastery** works for the six whose text is "so much of the shot besides", and only waits for something that the server knows: Gwynn (4 seconds after
an ability, longer with step 4), Ning Fei (6 shots after an ability), Wolf (enemies that burn), Helhest (6 seconds after Salvo), Umeko (Shadow's Curse) and
Siorra (Corrupt).

**Ascend** gives more damage (`308_prime_1`, five levels), and for Tan-2, Jolder, Kabr (211), Helhest and Tariq hits also hurt less (`_prime_2`), while:

| | |
|---|---|
| for 6 seconds | Gwynn after a Void Spirit (a kill, or the Super), Tan-2 after Twilight Shift, Ikora the Hidden after an Overshield (with trait 2: after an ability) |
| while it is there | Estela's illusion, a barrier of Kabr (211), a drone of Helhest, the clone of Ning Fei |
| the enemy | burns (Wolf), has Corrupt (Siorra) |
| others | Jaren for 8 seconds after Emergency Evasion, Tariq for 15 after Cyclone Ablaze has hit, Jolder, Maru and Efrideet as long as they have Rage, Resonance and Competitive Advantage, Cassian near a Sacred Flame |

| Overshields | |
|---|---|
| Ikora the Hidden, trait 2 | an ability gives one, each hit with an ability a smaller one; if she has one already, it heals her, too |
| Rossi-11 | each thread that hits; Passive Energy, 1 for each hit with an ability, becomes one every 2 seconds (talent 3: twice as much; trait 3: below half of the health it heals, too) |
| Jolder | the whole of it with the Super |
| Siorra, trait 2 | the first hit ends her invisibility and gives one for 3 seconds |
| Gwynn, trait 3 | half of what Void Dance heals too much. The same for the Void Spirits |

Ours for these: that Jolder stays in her barrier for its 20 seconds, and that all Passive Energy goes at once.

Ours: that shares for everything are added up, and those for one ability and the part of Weapon Mastery multiply; that this part is not a hit of its own; that
what somebody has put up stands for its whole time and he is near it; and
how much energy an ability has by now when it gets some back (what the client has counted since its last use). A new recharge time comes with the next
weapon that he takes into his hands. Tested with simulated fights (`tools/test_feats.py`, `tools/test_traits.py`).

**Tariq** has his Solar energy, the marks of his scimitars and his Weapon Mastery (`server/cn_tarik.py`, `server/cn_tarik_mastery.py`), made by
[criersjs7030-ux](https://github.com/criersjs7030-ux/Lightkeeper-CN-Character-Lab/tree/09e4ea8/mechanics/tarik), who measured the energy on the practice range of the
live CN game: 1.5 for each enemy that a sidearm bullet, an ability or an explosion of the mastery hurts, 3 for a round of the grenade launcher. At 300 both abilities
are ready again, and the next one begins 10 seconds with more damage and faster reloading. The 6 metres of the mastery's explosion are a guess. His Super, melee and
barrier give no energy. Tested with simulated fights (`tools/test_tariq.py`) and the tables of the global client, not in our game yet.

**The client has a skill for every passive, trait, talent and step of Weapon Mastery** (`server/inborn.py`), and its other skills ask for them
(`LogicArgFunc.HasSkill`): with them Attal's missile ricochets more often, Rossi-11 launches more threads and Maru's cannon ejects five shells. It takes a record in
`SkillLite_skillData` without a button, and for a passive skill a `cid` that is not 0, which starts it (`_OnSkillDataValueChanged`). It is set once the player is there,
and again when he was made again.

**Energies, charges and second uses** (`server/kits.py`):

- An energy is in the slot of its passive skill (FireType 90; Tan-2 has two Flares in slots of their own), with a rate of 0: the server says how much there is, and the
  client draws the bar over the health. The kinds and how much is full: `kits.ENERGIES`.
- An ability that can be saved up ("max charges") has `maxEnergy` = charges x `useEnergy`, and the same rate as before. The client shows their number at the button.
- Some abilities have a second use, a skill of its own with FireType 52 or 56 and no button. The server puts it on the button of the first one
  (`SkillLite_skillData[skill].button`, the first one to 0 before) and calls `Slot.UpdateSlot`: Siorra's strike out of the Shroud (951), Wolf's enhanced strike and
  flames (1052, 1053), Cassian's second Solar Wall (1161).

**What each character has besides** is in `server/kits_warlocks.py`, `kits_titans.py` and `kits_hunters.py`, one class each, with the numbers of `SkillLiteParamData`:

| | |
|---|---|
| Ikora | Neutron Rebirth, singularity of Nova Bomb, mini satellites, energy for kills |
| Gwynn | Void Spirits: dropped, picked up, sent out with Void Dance; omens; Rending Wound |
| Tan-2 | both Flares, Phosphorus, enhanced Sunset and Sunrise, Scorch, Well of Blessing |
| Attal | Mint's Joy, Tranquility and Mini Missiles, Serenity |
| Estela | attacks, Intrusion and Sacrifice of the Illusions, the beam of the Super, Accidents, Misfortune that spreads |
| Rossi-11 | Weave and Ionic Cascade, the Photoelectric Gate that goes off, explosion of the cage |
| Ikora the Hidden | Annihilating Light, Volatile Energy and Prisms, empowered Traversal, Light Shattered |
| Kabr | hits through the barrier go on to others, Blind and Recovery |
| Jolder | Rage, Retribution, Starlight, Indomitable, what the bubble catches |
| Xuan Wei | Aftermath, Mighty Instinct, the tether |
| Maru | Resonance, split shells, Engulf |
| Finnala | Scorched, Firesprites and Ember, the barrier |
| Cassian | Sacred Flames, Judgment, Solar Wall, Silver Bullets and Flame Bursts |
| Kabr (211) | shots through barriers, Drifting Energy, Light Engraved, chains of the Super |
| Siorra | Night Energy, stronger hits on who is Corrupt, invisible again after a kill |
| Jaren | Stag Totem, Welling Light, Protection, Wanted |
| Ning Fei | Clones, Arc Disarray, Overloaded Arc and Tremor |
| Wolf | Lupine Nature, Overshield, recorded damage of Combustion |
| Helhest | drones and their levels, the Super drone, volleys of Salvo, Data Fragments |
| Umeko | stacks of Shadow's Curse, Shadow Energy, Spite, Redeeming Light |
| Efrideet | Competitive Advantage, points of Competition, charges of the javelins, the storm |

What the client does itself, it reports as hits of its own; what is only in the kits comes from the server as damage. What a text does not say (how much Rage a hit gives,
how near "through the barrier" is, below which health somebody can be finished off) is ours and marked `OURS` in the code. Blind, Knockout and Suppression stop an
enemy (`Kit.hold`), but no boss. Tested with simulated fights (`tools/test_kits.py`: every ability with every talent, and numbers of each character), and each of the 21
characters has used all abilities on the practice range of the game without an error of the client.

**What one sees of them** (`server/scenery.py`). The client draws nothing that somebody puts up until the server creates it. There are four ways:

- **Barriers, bubbles, panels, the cage:** an entity `SummonedShieldEntity` with its row of `SkillLite/SkillShieldInfo`. The client stops the bullets of enemies at it, lets those
  of the player through, and says when one has hit it. The server counts its health, and its cracks follow from that. Who it shelters is not hit until it breaks.
- **Illusions and clones:** entities of their own. A row of `BasePrefab/NPCLogicPrefab` says of which class an Illusion is (a table that `tools/gamedata.py` now makes, too; the
  launcher brings it to those who have prepared the game before). A Clone of Ning Fei is an avatar with state 10141.
- **Drones and Void Spirits:** the client makes them itself from the property `Summon_summoneds` of their owner.
- **Flames, the Well, the singularity:** an effect in the world, `SFX.PlayEffectInWorldByServer`. The client cannot end one before its time: `ClearEffectByServer` and
  `ClearEffectInWorldByServer` look for it at the body of the player, where those of the world are not. So the server sends a long one in pieces of about two seconds.

Everything of a player has **camp 2**. The client does not know a camp 1 (`UConst.IsFriendNew` reports an error), and in any other camp a barrier is red, as that of an enemy.
The dome of Jolder's Super also needs `Summon_ownerID`. The client sets `isDuringSuperAbility229` when the Super begins and clears it when the dome ends
(`SkillShield1.OnFinish`), on the owner of the dome, whom it looks up there. Without him the flag stays, and the button of the Super does nothing until the game is started again.
Where a thing belongs, the client says: event 23 of `HandleTotalSkillLiteEventFromRPC` is
`{64: [effect, entity, skill], 205: {9: {pos}, 13: {pos, direction}, 5: {aimTarget}}}`, 9 for where a projectile has landed and 13 for what the skill makes.
Other players in the same place see it all, but who comes later does not see the barriers and summons that are there already.

**Speed.** Measured in the game: `incBaseSpeed`, which some texts and artifacts have, changes nothing in the client (running stays at 7 m/s). `incSprintSpeed`, `incFlexibleSpeed`
and `incSquatSpeed` do: 0.2 makes 6.9 m/s into 8.4. `server/handling.py` sets these three instead, 0.4 at most (OURS), also for the artifacts 1594 and 1538, which did nothing before.
A reload that is twice as fast takes 0.72 s instead of 1.45. A sword swings faster with `SwingSpeedUpRatio@add@Kit@<slot>` (0.5: a slash takes 0.35 s instead of 0.52), not with `swordSpeed`.

**Allies** in the same place get their share of healing, shields and favors. **Super energy that depends on how one hits:** Xuan Wei (talent 4) and Ning Fei (talent 5). His final
strike is the first blow of effect 1104, within 0.2 s of its beginning. **Tan-2** turns the Well with the Super button, every 3 seconds (trait 2).

Played hidden: two stages of the strike 1300201 with Kabr, Tan-2, Estela and Cassian, against four and eight enemies.

**Not there yet:** the rest of the strike, and a real second player: allies are only tested in simulation and with the test player (`DRGATE_GHOST=1`), and whether the numbers feel right
only long play can tell. What makes an enemy take more damage counts only for the hits of the player who caused it. Jaren's third
talent and some numbers of Cassian are only in words, so they are written in the code.

## Artifacts

A character wears one artifact in each of four places: `Role_roleData[role].artifactDict`, {place: id in `Backpack_artifactFragmentData`}. Nobody else can wear
the same one; the client asks before it takes one away from another character.

An artifact has points for some attributes (`randAttr`; `ArtifactAttrLaunchData`), a gear level, and a skill of its own (`ArtifactModuleLaunchData`). From
season 4 on the gear level never changes. What the points of all four come to is sent for the character that the player is now:

- **`Artifact_effectAttr`**, {attribute: points}. The client makes shares of them (`ArtifactComponent.ChangePropertyParam`). There are two kinds: so much for
  each point (`value_PVE`), or `formulaX * points / (0.55 * points + 90)`, with `1.15 * (team level - 80)` more below the line after level 80.
- **`Artifact_skillLevel`**, {skill: level}: for the skills of the artifacts, all with the level that the sum of the points reaches (`ArtifactS4LevelUpData`),
  and for the skill of each attribute (`ArtifactS4AttrLevelUpData`). Both tables have a page for each gear level; the highest one that he wears counts.
- **`Artifact_suitSkillLevel`**, the same for suits (`suitID`, `ArtifactS5SuitData`): level 1 with two artifacts of a suit and 5 with four.
- **`finalValue`**: `maxHP` and `maxShield` with everything, while `maxhp` and `maxshield` stay those of the team level. From team level 71 on the sum of the
  points also makes an artifact class (`ArtifactS4ClassLevelExpData`): so much more health, shield, defence and damage. Then health is
  `(maxhp + addHp) * (1 + share of attribute 104)`, and the shield the same with 105.

Other players in our recordings show all of this, and the server gets the same levels and health for them: for example 1877.876 health at team level 109.

| Call | Answer |
|---|---|
| `Artifact.PutOnArtifactFragment(role, place, id, inherit, force)` | `Artifact.PutOnRefresh(role, place, id, the one before)` |
| `Artifact.PutOffArtifactFragment(role, place)` | `Artifact.PutOffRefresh(role, place, id)` |
| `Artifact.PutOnArtifactFragmentQuick(role, {place: id}, inherit)` | `Artifact.PutOnAllRefresh(role, {place: id})` |
| `Artifact.PutOffArtifactFragmentQuick(role)` | `Artifact.PutOffAllRefresh(role)` |
| `Artifact.RefineArtifact(id, {item or id: how many})` | `Artifact.StrengthenArtifactRes(id)` |
| `Artifact.RevertRefine(id)` | `Artifact.RevertRefineCB(id)` |
| `Artifact.RandAttrID(id, another id)` | `Artifact_attrRandResult[id]` = [an attribute of it, a new one] |
| `Artifact.RandAttrIDConfirm(id, take)` | that entry goes |
| `Artifact.TransferAttr(id, another id, refined)` | `Artifact.TransferArtifactRes(id)` |
| `Backpack.SetArtifactTag(id, tag)`: 0 nothing, 1 locked, 2 to throw away | `Backpack_artifactTag[id]` |

**Ascend** (`refine` in the code, `enLevel` in the data; the stars) takes Artifactual Dust and other artifacts of the same place, and half a Glimmer for each
point (`EquipUtils.GetArtifactEnhanceResult`): from gear level 60 on, up to three stars there, four at 70 and five at 80, each worth 20 % more points
(`ArtifactStarLevelUpData`). What is too much for the last star comes back as `ArtifactEquipLevelOver`. When a star is taken back, or the artifact is dismantled,
all of it comes back in dust, and above gear level 60 only 70 %.

**Artifact Refactor** (`polish` in the code), from gear level 80 on. The client shows an attribute as two numbers: what the artifact was found with (`fixAttr`, up to
`high` of `ArtifactAttrIntervalRandomData`) and what refactoring has added (`randAttr` minus that, up to `refinedMax`). At gear level 100 that is 60+90.
`Artifact.AttributeRandom(id, [locked attributes], {item: how many})` is answered with the new `randAttr` and `Artifact.AttributeRandomRes(id)`. `ArtifactS4RandomGuaranteeData`
has, for each gear level and the average that was added so far, the price (dust, a material, half a Glimmer for each point of dust) and how many points an attribute
gets (`randLow`, `randHigh`, `randStd`; that the middle is halfway is ours). Auto-Refactor sends the same call again and again.

**Conversions** (`ComUseArtifactRandomItem`), only for exotic artifacts. One item, one try: the client shows the result, and the player keeps it or not
(`ArtifactAttrCustomSuccessUI`); the item is gone either way. A result that he has not decided about is shown again at the next login (`CheckOpenArtifactRandomItem`). That goes for the attribute;
one about points or the set comes back when he uses the item on that artifact again, and does not cost another one. While a new attribute waits, Attribute Transfer
does nothing for that artifact: both could bring the same one. After a change of the set the client hides the rows of the page (`UpdateSuitChange`) and does not show them
again for the other items until it is started anew; that is the client's own fault.

| Call | Item | Result, `[id]` in | Decision (1: keep) |
|---|---|---|---|
| `Artifact.AttrRandChange(id, attribute)` | 4610302, Amorphous Dice | `Artifact_attrRandChangeResult` = [this attribute, a new one] | `Artifact.ConfirmAttrRandChange(id, keep)` |
| `Artifact.RandAttrValue(id, attribute)`, `RandAttrHighValue` | 4610304, 4610305 | `Artifact_attrValueRandResult` = [attribute, its `fixAttr`, a new one] | `Artifact.ConfirmRandAttrValue(id, keep)` |
| `Artifact.RandSuit(id)` | 4610303 | `Artifact_suitRandResult` = [its `suitID`, a new one] | `Artifact.ConfirmRandSuit(id, keep)` |

The new attribute comes from `ArtifactAttrPoolLaunchData` (all have the same weight) and has the points of the old one, as the page shows it. What the dice have shown
(`Artifact_attrRandChangeDedup`) does not come again before all others have; that the list goes on after he has kept one is ours. So is how the points are
drawn: like those of a new artifact, and for 4610305 at least one more than before. Not there yet: 4610301, where he chooses the new attribute (`Artifact.AttrTargetChange`).

**Attribute Transfer and Point Transfer** use up another artifact with the same name and quality, and what `CostData` says (`artifact_transfer_3` to `_6`). The
first one puts "one not-repeated attribute at random" in the place of another one, and the player decides whether he takes it. The second one gives the
attributes the points that the other artifact has, in the order of their numbers.

**In a fight** the server uses the shares that need no more than a number: how fast health comes back, healing, the damage of Primary and Power weapons, of
abilities, Supers and elements, and how much less a hit hurts, from near and from afar. That they are added up is ours.

**The Overshield** (`server/overshield.py`) is `temporaryShield` of the player, with `maxTemporaryShield`; the client shows the blue bar as soon as
it is more than 0 (`MainBloodNewUI._SetShieldBlueVisible`). It catches a hit before the shield. The client does not say what a share of it is a
share of, nor how much there can be: a share of health and shield together, and at most as much as the shield, are ours.

**What the skills do in a fight** (`server/feats.py`). `SkillInfo` has an entry for each of the 100 skills of artifacts and the 19 of attributes, and
`SkillLiteParamData` its numbers (`Artifact_Att_<skill>_<name>`), with a note what each is and a value for every level (`PVEVal`, `PVEVal_2` and so on). The English
texts name the same numbers (`{Artifact_Att_1583_ratio}`), so in the memory of the running game (read-only) a search for `Artifact_Att_` finds them, each with
its skill: 116 on 2026-12-28. The server does those where name, notes and text agree on what happens and when:

| Skill | |
|---|---|
| 1559, 1562, 1567 | more damage in the air, while standing (and hits hurt less), while moving |
| 1564, 1565 | more weapon damage in the air; more ability damage while moving |
| 1615, 1617, 1677 | hits hurt less while standing, in the air, while moving |
| 1618 | more damage for each tenth of his health that is gone |
| 1664 | body shots hurt more, precise ones less |
| 1671 | more weapon damage from 20 m on, and again from 30 m on |
| 1672 | more weapon damage for 10 seconds after a signature ability (its text says 6, its number 10) |
| 1546, 1614, 1667 | an Overshield: when the shield breaks; by itself from time to time; for a last shot that is precise |
| 1547, 1550, 1552, 1553, 1942 | more damage with an Overshield, after getting one, the bigger it is, for each hit taken with it, and of abilities |
| 1547, 1963, 2408 | hits hurt less with an Overshield, after getting one, and after getting one in the air |
| 1596, 1942, 2409 | health comes back with an Overshield; it can be bigger |
| 1554, 1561, 1566, 1619, 2410 | after a movement ability: hits hurt less; more damage; a stronger next signature ability; health; more damage if it was in the air. Which ones are: tag 8 in `SkillInfo.funcTagsList`. The client's name for the tag is not known, but all 13 skills with it move the character |
| 1600, 1609, 1610 | more damage for each kind of protection he has; Armored, or more damage, whenever he gets a new one. Ours: that one which only goes on is not new |
| 1592, 2264 | his health recovers sooner while he has a shield; while nothing hits him he gets stacks of protection, and each hit costs one. Ours: that this also counts with full health |
| 1544, 1964 | an Overshield from what an ability heals too much, and from explosions of his weapons if he has one already. Explosions of abilities do not count yet |
| 1560, 1568, 1569, 1570 | a healing ability also gives an Overshield for what he had lost, or when it fills his health: more damage, or more health for a while; more damage while health comes back. Only for himself: whom else he heals the server does not know |
| 1602 | more damage the more shield he has. Ours: that it is measured by his health |
| 1555, 1558 | after a hit of an element (1555), or any hit from up to 15 m away (1558), the next one of an element hurts less. The element is that of the bullet; blows without one have none |
| 1683 | several kills with one shot of a spread weapon heal. Ours: that kills within a tenth of a second are of one shot |
| 1577 | while his health is coming back, a hit may not interrupt that. Ours: that "Recovery" means his health, not his shield |
| 1623 | health every second while an enemy within 20 m burns, is weak or slow because of an ability of his. "Including the wielder" is not there: the server has no such effects on him |
| 2265 | more damage after such an ability, longer with every further one, up to its most |
| 1594, 1538, 1661 | he reloads and goes faster for each quarter of his health that is missing; goes faster after a hit; shoots faster after some hits on the same enemy. The client does this (`handling.py`) |
| 1605 | more damage when he is no longer critically wounded. Ours: that he is below 30 % of his health |
| 1613, 2266 | while a barrier of his is there: hits hurt less within 10 m of it; more damage. Barriers are the first signature ability of the second Kabr and Jolder's Super; those of others do not count yet |
| 1530, 1631, 1966 | some shield when it breaks; health for damage after an ability; health for precision hits from within 20 m |
| 1540, 1575, 1584 | after a signature ability or the Super: more weapon damage; more damage; 1584 only after the Super |
| 1563 | more weapon damage after a signature ability that he has used while standing |
| 1541 | more damage of Primary weapons after one was reloaded |
| 1601, 1608 | more damage without a shield, and he goes faster; more weapon damage with one |
| 1665 | more weapon damage when both weapons have the same element |
| 1526, 1529 | hits hurt less without a shield |
| 1622 | hits from up to 15 m away hurt less |
| 1604 | each hit that he takes makes the next ones hurt less, up to 20 times; one is lost every second |
| 1682 | hits hurt less for 3 seconds after a reload that has brought bullets |
| 1943 | more damage of explosions of weapons, and he goes faster for 3 seconds after one that has hurt an enemy. Explosions of abilities do not count yet |
| 1556, 1597, 1593 | less health for more shield; the other way round; less health, but hits hurt less |
| 1573 | a kill with an ability heals, one of an elite more |
| 1390, 1537 | below 50 % health he is healed at once, by a hit from more than 15 m away; below 30 % for 6 seconds; again after 30 and 40 seconds |
| 1571, 1572 | a signature ability or the Super heals at once; a signature ability heals every second for a while, three of them at a time |
| 1548, 1620 | a kill in the air, or while moving, heals |
| 1578, 1580, 1582 | a kill with Solar, Void or Arc damage heals |
| 1576, 1583 | a signature ability makes the next one stronger |
| 1574, 1637 | signature abilities heal a share of their damage (1574); so does each hit after five in a row on the same enemy (1637) |
| 1634, 1673 | each hit: hits hurt less for 3 seconds, up to 10 times; from up to 15 m away, stronger signature abilities, up to 6 times |
| 1662 | more damage with a weapon whose last magazine has hit 10 times |
| 1674 | precise shots hurt more while standing (that they are more accurate is not there) |
| 1675 | a hit that would cost more than a fifth of his health hurts less |
| 1965 | after a precise shot, hits from up to 15 m away hurt less |
| 1520, 1595 | above half of his health hits hurt less, but healing gives less; healing gives more |
| 1959 | while he is healed over time, healing gives more: a stack every 2 seconds, up to 5. OURS: a new one makes the others last as long |
| 1687, 1676, 1679 | something of his own takes the field: more damage for a while; hits hurt less for each one that is there, up to three; health. Ours: that all with a body of their own are Summons (Clones, drones, Illusions, Void Spirits, prisms and the like) |
| 1690, 1691, 1692 | his Summons hit harder: always; for a while after a signature ability; the enemy that his weapon has hit last |
| 1684, 1685 | more damage of an explosion: with a spread weapon after a shot that has hit several enemies; for the enemy that the shot itself has hit. The larger radius is not there |
| 1934 | more damage while abilities make him faster and protect him at the same time |
| 1936, 1962 | after an ability that blinds an enemy within 20 m (also one that is too strong for it): more damage. An enemy in Rossi's cage: more weapon damage from 20 m on, and again from 30 m on. Ours: that this counts with any weapon |
| 1957 | hits from more than 15 m away hurt less while he is healed over time and an ability gives him more damage |
| 2419 | more damage after an ability has brought bullets into a magazine |
| 1621, 1663 | he is healed every second while standing; for a while after a hit from up to 15 m away, again after 15 seconds |

Of 1562 the text says that he does *less damage while moving*, the note of the number says "less damage taken", and we go by the note. We have not seen which is right.

Ours: that 1576 and 1583 count for all hits until the next signature ability; that "damage dealt" is what the enemy has lost; that they are added up and multiply the rest; that at least a fifth of a hit gets through; half a second without a step is standing; the healing of 1537
comes once a second; a skill that an artifact and a suit have counts once, with the higher level; and that they do nothing in Bulwark Ops, like the perks
(his health and shield change when it begins and when he has left it).
Tested with simulated fights and the tables of client 1.0.55905540 (Season 7), not in the game yet.

**The wish list** (Challenger's Wish): `Artifact.SetArtifactWish(activity, {place: artifact})`, one for each of the four places. The client shows what
`Artifact_launchWishDict` says. An artifact that he finds in that activity is, half of the time (ours, no text gives a number), the one that he has wished
for its place, of the same quality.

**Not there:** 7 of the 100 skills that the artifacts can have, with the reason:

| | |
|---|---|
| 1625, 1628 | their texts have not been read. |
| 1669 | while aiming: the server does not know when he aims |
| 1680, 2263 | more health for his Summons, or healing them: nothing hurts them here |
| 1686 | a Summon helps with a final blow: who has helped with a kill is not kept |
| 1960 | makes his own "Ally Damage Bonus" stronger: which effects of an ability are one is only known for some characters |

What the client shows while one is active, locking by itself (`SetAutoLock`), and the item that puts an attribute of his choice there (4610301) are not there either.

## Weapons

The Weapons page of a character has three pages behind it. All of them wait for the property that changes, in `Backpack_weaponData[id]`; there are no answers.

| Call | Changes | What it takes |
|---|---|---|
| `WeaponEnhance.EnhanceWeapon(id, [], star)` | `enhanceLevel` | `WeaponStarAcquisitionData[quality][star].cost`: a price for each kind of weapon (`GunTypeData.weaponRole`); a gear level (`WeaponStarData`): 15, 41, 61, 71, 80 |
| `WeaponEnhance.PeelOffWeaponEnhance(id)` | `enhanceLevel` 0 | gives the price of all stars back (`EhancePeelOff`), of a mythic or an exotic weapon only 90 % of the Glimmer |
| `WeaponEnhance.InfusionWeapon(id, {id or item: how many})` | `level`, `exp` | see below |
| `WeaponModule.SetWeaponModule(id, slot, id of a mod or "")` | `moduleDict`, and `usingWeapon` of the mod | nothing |
| `WeaponModule.RefiningResult(kind of mod, level, ids)` | `refining` of all mods of that kind | `WeaponModuleRefiningCostData[quality][level]` |
| `Backpack.FocusItem(id, on)` | `isFocus` | nothing: a locked weapon is neither dismantled nor used up |
| `Backpack.SetWeaponModuleTag(id of a mod, tag)` | `Backpack_weaponModuleTag[id]` | nothing: 1 locks the mod in the same way |

**Stars.** Each one makes the weapon hurt more (`weaponDamageIncRate`: 70 % with all five, an exotic weapon 100 %): the client shows the damage of the bullet times
`WeaponLevelAttr.incValue` times one and that share, and the server counts the same (`combat.better`). Client 1.4 has no visible button to take them back.

**Gear level.** Other weapons of the same rarity bring points, if their gear level is higher than the one that this weapon has by then, and for mythic and
exotic weapons also cores (`weaponExp`); every point costs 0.8 Glimmer. `WeaponLevelData` says how many a level takes, what a weapon of that level is worth, and
which team level it needs (`EquipUtils.GetWeaponInfusionResult`). From 80 on all five stars are needed and there is one level for each season; in the highest
one of the season the stars begin anew with one (`WeaponElevationUtils._GetTargetEnhanceLvAfterElevation`).

**Mods** are for a scope, a magazine or ammunition (slots 1 to 3) of certain kinds of weapons (`WeaponModuleData`). One mod can be in several weapons, but a
weapon can only have one that is an adept mod. All mods of one kind are refined together: `WeaponModule_refiningLevel`, {kind: level}; the page waits for this
property. From level 11 on some of the mods themselves are part of the price (`sameModuleNum`). In a fight the server uses their shares for the damage of all
hits, body shots, precise hits and explosions, against weak and strong enemies, and by the distance. That they are added up is ours.

A weapon that comes to the player also has the perks of its kind now, `fixPerk` and `masterWorkPerk` (`WeaponData.fixPerkPropID`, `featurePerk`), as in the
recordings: the second one is shown first under *Traits & Perks*, and counts for the Power.

**Ours:** the points that are too many for the highest gear level come back in cores (`WeaponEquipLevelOver`), where there are some for that rarity.

**What perks do in a fight** (`server/perks.py`). `PerkItemData` has a text (`perkDesc`; `perkBaseDesc` in Chinese for those whose English text we did not
find) and its numbers (`descParam`, `num_0` and so on) for each perk. "101et1" is the enhanced form of "101": a weapon has it when `perkLevel` says so for that
place of `perkList`. The server reads the numbers from there, and does itself what the text says for about 110 perks: those that change the damage, the magazine
or the reserve. It knows of every shot, hit, kill, reload and change of weapon, and when the player is hurt.

Ours: everything that makes a hit stronger is added up. How long "temporarily" is (5 seconds), what "rapid" is (1.5 seconds), when a fight is over (6 seconds
after the last hit), and the other numbers that no text says: they are together at the top of the file. A shot that has hit nobody by the next one has missed.

22 of these have only a Chinese text, so the code has their numbers and no names: 173, 195, 286, 287, 291, 295, 309, 311, 329, 331, 368, 373, 389, 393, 613, 628,
629, ot108, and e158, e181, e211 and e212 of exotic weapons. What they need besides: heavy blows with a sword, whether these were charged (`Abilities.swing`),
and when a shield breaks (`Shields.catch`). Ours: that 173 waits ten seconds after it has ended ("interval: 10 seconds"); that who has not moved for half a second
stands still (613); that each enemy hit by a light blow counts for 286 and 629; and that "150 % precise damage" is half as much more (311). A miss with the last bullet of a magazine gives none back (295):
only the next shot tells that it was one. Of 173 to ot108 the
server only does the damage and the bullets: not the faster blows (331, e212), the energy of the sword (629) or the larger explosion and faster shots (373).
Tested with simulated fights (`tools/test_perks.py`), not in the game yet.

**In his hands** (`server/handling.py`, 23 perks). How fast a weapon is reloaded, aimed, drawn and fired, how steady and how precise it is: the
client does that, and takes changes from the server in `Attribute_attrSyncValueDict`, `{"attribute@how@who@slot": value}`. The attributes are
the `var` of its `AttributeData`. `reloadTime`, `aimTime`, `switchInTime` and `switchOutTime` are times (`multi`, -0.5 is half of it);
`addonReloadTime`, `addonOperationalCoe`, `stabilityCoe`, `advPrecision`, `addonHitRange` and `advWarheadSpeed` are points (`add`), and
`incFireSpeed` is a share more shots (`add`): the client divides `intervalTime` by it. It plays the reload faster by `basicReloadTime / reloadTime`.
Ours: how long "for a short time" is, and that 346 looks at 15 metres around him.
The enhanced forms of 132, 136, 163 and 609 number their values in another way than the plain ones (`perks.RENAMED`); a hit with one of
these used to raise a KeyError in the server.

**Parts and what perks always do** (`server/fittings.py`). Barrels, sights, magazines, grips and the nodes of a catalyst have `perkProperty`: its
entries lead over `PerkProData.customParam` to a row of `ParamReviseData`, with so much more of an attribute (`AttrsModify`), or with other numbers of
the gun or its bullet (rockets that track: 155, 272, 378; bullets that bounce or go through: b105, b106, b113; zoom of a sight: `aimFactor`). The
client applies them itself for `Perk_perkAttr`, `{"slot|perk|PerkList": {"applyType": 3}}` (`PerkComponent.AddPerkItem`), but leaves out attributes
with `_filterKey` `SERVER_CLIENT` (`PerkComponent.ChangeProperty`): range, reload, blast radius, warhead speed, draw time of bows, those of swords.
The server sends these in `Attribute_attrSyncValueDict`, like those above. Damage (`weaponHitIncDamage`, `weaponExplosiveIncDamage`, those of an
element, and the three `...Attachment` ones) it counts itself; that these are added to those of the mods is ours.
`tools/gamedata.py` makes the three new tables (`PerkProData`, `ParamReviseData`, `AttributeData`); without them nothing changes.
Not there yet: `capacityAdv`, the size of the magazine. No script of the client names it, so how many bullets a point is worth is not known;
what more range means for the damage from afar; and `weaponStateIncDamage`.

**Not there yet:** perks for hip fire and aiming (the server does not know when he aims), those that need allies, and what exotic weapons do besides (see below).
What the client shows while a perk is active. What mods do besides ("reload faster after a kill"), and what comes at team level 80 (Perk Echo).
Forging and inheriting are switched off in this client.

### Exotic Resonance

`server/resonance.py`, the last tab behind "Modify". Three slots, which all weapons of a kind share: Harmonic (1), Mastery (2, from gear level 90 on) and
the third one, "PACT" in the client. Each has a tier from 1 to 3, an attribute that belongs to the weapon (in the third slot its talent, if it has one)
and one to four that are rolled. The numbers are in `WeaponExoticResonanceData`, `WeaponExoticStarLevelData`, `WeaponExoticFixStarValue`,
`WeaponExoticAffixPoolData` and `WeaponExoticOtherConfig`.

| call (`WeaponExoticResonance.`) | |
|---|---|
| `UnlockExoticSlot(weapon, slot)`, `UpgradeExoticStar(weapon, slot)` | the first tier, the next one. What has been rolled stays; only the next rolls can be better |
| `WashExoticAffix(weapon, slot, locked)` | new attributes for those that are not locked (an Anchor Rune for the first, then 3, then 6). One more comes with a chance of 20 %, at the latest with the tenth roll |
| `ApplyExoticWash(weapon, slot)` | the player takes them |

`WeaponExoticResonance_exoticResonance` is `{weapon: {slot: {isUnlocked, starLevel, fixedAffix, randomAffixList}}}`, and `_exoticWashTmp` has what he has not
taken yet. The pages only look again when a slot, its `starLevel` or that list changes on its own.

Ours: which attributes a kind of weapon can have (swords have some of their own, blast radius and the like only launchers). The server counts those that
change the damage of a hit; the rest is up to the client. No recording has this page. The talents of the third slot count for the Power; what they do in a
fight is in the next part (07s01, 07s02 and 08s02 only).

### Exotic Refinement

`server/catalysts.py`, the tab with the catalyst. `WeaponCatalyst.WeaponCatalystUnlock(weapon, group, weapons to give away)` unlocks the next node of a group
(`WeaponCatalystNodeData`: price, condition, weapons of the same kind, Power). The first one takes the catalyst of the weapon (`WeaponCatalystData`).
`WeaponCatalyst_weaponCatalyst` is `{weapon: {group: its last node}}`, and the page waits for `OnCatalystNodeUnlock(weapon, group)`.

**What catalysts do in a fight.** Seven nodes only make some hits stronger (`STRONGER`). 23 more are in `server/perks.py`, which takes the nodes that he has
unlocked for perks of the weapon (`Catalysts.perks`). The record of an exotic weapon names the perk of its catalyst (`WeaponData.featurePerk`) even while that is
locked, so it does not count from there.

| | |
|---|---|
| more damage | 01s02, 03s02 and 03s02_02, 04s02, 04s03_01, 05s03_02, 06s02_01, 08s04_01, 10s01_01, 12s02_02, 14s01_01, 15s01, 15s02_01 and _02, 16s05_01 and _02 |
| bullets | 05s03, 06s02, 08s05_01, 09s02, 10s04 |
| the explosion of a shield, health | 10s01_02; 11s02 |

(All begin with `ctaw`.) Ours: that three enemies near him surround him (04s02); that 16s05 is at its most after ten hits, and 11s02 for two kills in three seconds;
that 05s03 fills the whole magazine; and that the time without a shot counts from half a second on (03s02). Not there: the three bullets that 03s02 gives each
second, the shorter charge time of 04s02 and 11s02. Tested with simulated fights, not in the game yet.

**What exotic weapons do by themselves** (`server/exotics.py`, tested by `tools/test_exotics.py`). `WeaponData.fixPerkPropID` names the perk that is the
weapon itself, `perkList` may have a second one. With them the nodes of the catalyst that change them, and the talent of the third resonance slot
(`WeaponExoticResonanceData.TalentId`; tiers 1 and 2 have the share `TalentStartCof` of it, or their own numbers).

| | |
|---|---|
| Concerto (07s01) | each kill 20 % more damage, up to 4 times, until he dies; with it a kill fills the magazine. Nodes: 25 and 30 %. Talent: bullets count, too, and each stack is worth more |
| 07s02 | who is hit burns for 5 seconds: half of a shot every quarter of a second. Node: when the enemy dies the fire goes over to those within 5 m. Talent: shoots faster after a reload, the emptier the magazine was |
| 08s05 | each precise hit makes the enemy take 20 % more from it, up to 5 times, for 8 seconds. Node: when the enemy dies, up to 3 of them go over to those within 6 m |
| SUROS Regime (01s02) | 50 % more with the second half of the magazine, and such a kill may bring his health back. Node: after such a kill the first half of the next magazine is as strong |
| 01s01, 08s02, 10s04 | nodes: more after 2 and 4 seconds of firing; more with the last shot of three (talent: and with the others after three precise ones); more precise damage after a lightning bolt |
| e218, e219, e180 | a precise kill brings a bullet, and the rest of the magazine does twice the precise damage; a reload after kills makes it stronger, up to 45 %, and loads the other weapons; two kills in a row load all of them |

Ours: that a second fire does not come on top of the first; that e219 is at its most after three kills; that two kills in three seconds are "several"; that
half a second without a shot stops a barrel; and that the numbers are added to those of the other perks.

**Not there, because the texts have no number for it:** the lightning of 08s05, 10s04 and 16s06, the void projectiles of 02s01, the poison of 11s02, the chains of
05s01, 06s01 and 11s01, the explosions of 03s01 and 08s03, and what the reload of 07s02 sets off. **Because the server does not know it:** hip fire or aiming
(08s04, 20s01, e209), and the second mode of a weapon (09s01, 09s03, 10s02, 13s02, 03s04, 06s03). The nodes that change one of these do nothing either.

**Not there yet:** how one gets a catalyst (the wish list, the kills that
its task counts): they come from Synthesis and from rewards that have them.

## Synthesis

`server/synthesis.py`, the second tab of the inventory: engrams, catalysts, Enchantment Stones, gems and a few exotic weapons out of materials. A recording
(Season 7) has one: `ItemCompose.ComposeItemNew(recipe, item, how many, {material: how many}, False)`, then the counts, `BagItemChanged` and `OnReceiveItems` with
`ComposeItem`.

| Table | What it says |
|---|---|
| `ItemComposeData` | the materials (`cost1` to `cost4`, `costNum1` to `costNum4`, `costCurrency`), the gear level (`equipLv`), the condition (`unlockCond`), and how often: `limitNum` in a week, a month or ever (`countType`) |
| `ComposeMaterialData` | for some, the price of the nth one; it starts again after `resetType` |

The client counts for itself with `Item_lifeComposeRecord` (always), `Item_weekComposeRecord` and `Item_monthComposeRecord` (the limits), and
`Item_weekComposeRTRecord` and so on (the prices).

## Engrams

Those for weapons and artifacts have a bag of their own, with the gear level in the name: `Backpack_bagCrystal.grids["5030602_110"] = 1`, and a reward says it
once more (`OnReceiveItems`: `1002: {5030602: {110: 1}}`). `Item.UseItem(engram, how many, {"equipLvInfo": {engram: {level: how many}}, "index": {key in RewardDrop: how
many}})` opens them; `index` only where the player chooses:

* `equipLvCrystalRandom`: one of the list (`clsParam.dropId`, `RewardDrop`) by its weight. "Has a higher chance of granting an unacquired weapon": we double the
  weight then, which is our guess.
* `equipLvCrystalChoose`: the one he likes.
* `equipLvCrystalDecode`: at Bazinet's in Haven ("Decrypt Engrams"), one that he has had before. The page shows it by `Equip.acquiredEquipItems` and its button by
  `Item.itemHasReceived`, two sets of bits that we send one by one after the login.

What he has looked at loses its orange dot: `Backpack.itemRedDotState`, a set of bits, and for engrams the list `Backpack_equipLvRedDotItemList` (2061110 is level 110 of
`bitSetIndex` 2061).

## Conditions

"Reach Team Lv. 21": the client does not look itself whether the player may do something. It asks a set of bits (`ConditionListenComponent.IsConditionUnlocked`),
by the numbers in `UnlockConditionData`: for the weapons 32006 (stars), 30304 (gear level), 30301 (mods) and one for each level of a mod; for the goods of some
shops; and for many pages. The live server sends the bits at the login, in a form that we cannot read (`ConditionListen__BITSET_unlockCondData`), and then one by
one, as we do from the start: `ConditionListen.BitsetAutoSyncFunc("unlockCondData", number, True)`. `EventConditionUnlock` then opens the page.

`server/conditions.py` looks at them after the login and whenever something changes that the Handbook waits for as well. It knows the team level, the chapter
of the Handbook, targets (`TargetListenData`), quests, missions, characters and their Power, and the stage of the season; `orLogic` says whether one of several is enough. What needs
the clan or the battle pass is never met.

### Which activities are open

`server/locks.py`, with `DRGATE_LIMITS=1`. **It is off by default**, and then everything is open but Morgran's Hunt below team level 71: one mission
that gets stuck would close the raids, and many missions of the story are still guesses. The limits are only for a character who begins with the
switch on (`limits` in his save, decided at his first login with it): whoever has a team level, a finished quest or a finished activity never gets them.

The rule is in code that the client shares with the live server (`GameplayUtil.UValidSetGameplay`). It refuses an activity

- that is in `Gameplay_lockGameplay` of a player: its `conditionID` (`ActivityRuleData`) is not met yet;
- whose `minRoleLevel` is above the team level.

**`minLevel` is not a limit.** That function does not read it; the client shows it (`ActivityUIHelper.GetMinAndMaxLevel`). The two differ a lot: the tower
`2000115` has `minLevel` 65 and `minRoleLevel` 1, and opens with a win in the tower before it.

A refusal is `Gameplay.ServerStartGameplayFail`, with what `UValidSetGameplay` returns: `GAMEPLAY_MEMBER_LOCK` (16) and `avatarData` with 9
(`UConst.ActivityLockState.CONDITION_NOT_MEET`) for each player whose condition is not met, or `MAX_ROLE_LEVEL_LESS` (18) and `avatarList` with those whose
team level is too low. The client then says which level it takes.

A win in a mission of the story counts for a condition too. The server does not save those as finished activities, so it looks for the step of the quest
that waited for the mission.

**Ours**, so that nobody gets stuck:
- What could never be opened here is open: conditions with team level 999 (the live game had closed those), with something that the server does not have
  (`masterLevel`), or with an activity that cannot be won here (the old towers of The Expanse and those of the event for Halloween).
- What a quest is waiting for is open for that player, except for the team level.
- What a player has won before stays open for him.
- A playlist only picks what is open for him, and is closed if nothing in it is. If a quest wants the playlist itself, only the team level of what is in it counts.

## Power

The yellow number over a character (`CharacterUtil.GetRoleScore`): the team level (`RoleTeamLevelData.score`), his two weapons, his abilities
(`RelicScoreData`), 4000 or 3500 for the Talent Tree of a mythic or a legendary character, and his artifacts (`ScoreUtils.CalArtifactScoreNew`). A weapon
counts what `WeaponLevelAttr` says for its level and quality, its stars (`enhanceScore`), its perks by their rarity, and its mods (`power` and `eachPower`,
times their level). With this the server gets the Power that a recording of a new player shows (6930). `Role_roleData[role].maxScore` is the highest one that the
character has had.
