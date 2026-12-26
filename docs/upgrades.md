# Upgrades: how a character gets stronger

`server/relics.py`, `server/artifacts.py`, `server/weaponry.py`, `server/conditions.py`. Client 1.4.64158322: Relic Abilities, the Talent Tree, Ascend,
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

**Not there yet:** what the server would have to do for the traits, Weapon Mastery, the talents and Ascend in a fight. They can be unlocked, count for the
Power and for the Handbook, and the client knows about them.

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

**Attribute Transfer and Point Transfer** use up another artifact with the same name and quality, and what `CostData` says (`artifact_transfer_3` to `_6`). The
first one puts "one not-repeated attribute at random" in the place of another one, and the player decides whether he takes it. The second one gives the
attributes the points that the other artifact has, in the order of their numbers.

**In a fight** the server uses the shares that need no more than a number: how fast health comes back, healing, the damage of Primary and Power weapons, of
abilities, Supers and elements, and how much less a hit hurts, from near and from afar. That they are added up is ours.

**Not there yet:** the skills of the artifacts and of the attributes in a fight ("Casting Signature Abilities grants more weapon damage"), Refactor (from gear
level 80 on), locking by itself (`SetAutoLock`), the wish list (`SetArtifactWish`), and the items that choose an attribute.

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
place of `perkList`. The server reads the numbers from there, and does itself what the text says for about 90 perks: those that change the damage, the magazine
or the reserve. It knows of every shot, hit, kill, reload and change of weapon, and when the player is hurt.

Ours: everything that makes a hit stronger is added up. How long "temporarily" is (5 seconds), what "rapid" is (1.5 seconds), when a fight is over (6 seconds
after the last hit), and the other numbers that no text says: they are together at the top of the file. A shot that has hit nobody by the next one has missed.

**Not there yet:** perks for handling, stability and reload speed, those that need allies, and those of exotic weapons. What the client shows while a perk is
active. What mods do besides ("reload faster after a kill"), and what comes at team level 80 (Perk Echo).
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
change the damage of a hit; the rest is up to the client. No recording has this page. The talents of the third slot count for the Power, but do nothing in
a fight yet.

### Exotic Refinement

`server/catalysts.py`, the tab with the catalyst. `WeaponCatalyst.WeaponCatalystUnlock(weapon, group, weapons to give away)` unlocks the next node of a group
(`WeaponCatalystNodeData`: price, condition, weapons of the same kind, Power). The first one takes the catalyst of the weapon (`WeaponCatalystData`).
`WeaponCatalyst_weaponCatalyst` is `{weapon: {group: its last node}}`, and the page waits for `OnCatalystNodeUnlock(weapon, group)`.

**Not there yet:** what most catalysts do in a fight. Only the seven that just make some hits stronger do. How one gets a catalyst (the wish list, the kills that
its task counts) is missing, too: they come from Synthesis and from rewards that have them.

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
of the Handbook, targets (`TargetListenData`), quests, missions, characters and their Power; `orLogic` says whether one of several is enough. What needs a
season, the clan or the battle pass is never met.

## Power

The yellow number over a character (`CharacterUtil.GetRoleScore`): the team level (`RoleTeamLevelData.score`), his two weapons, his abilities
(`RelicScoreData`), 4000 or 3500 for the Talent Tree of a mythic or a legendary character, and his artifacts (`ScoreUtils.CalArtifactScoreNew`). A weapon
counts what `WeaponLevelAttr` says for its level and quality, its stars (`enhanceScore`), its perks by their rarity, and its mods (`power` and `eachPower`,
times their level). With this the server gets the Power that a recording of a new player shows (6930). `Role_roleData[role].maxScore` is the highest one that the
character has had.
