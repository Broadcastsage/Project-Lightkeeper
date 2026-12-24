# Upgrades: how a character gets stronger

`server/relics.py`. Client 1.4.64158322. So far: Relic Abilities, the Talent Tree, Ascend and the Power. Artifacts and weapons are to follow.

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
with chapter 7-2 of the Handbook, number 22 (condition 85001).

**The Overview page** has two small buttons with calls of their own: `Role.SetStarRole(role, on)`, a star for the player's favorites, which come first in the
list (`Role_starRoleList`), and `Dress.SetHelmetShowFlag(role, on)`, with or without the helmet (`showHelmet` in `Role_roleData`).

## What the levels do

`SkillLiteParamData` has the numbers of the abilities for each level (`PVEVal`, `PVEVal_2` to `PVEVal_18`), and in `skillID` whose level counts. At level 18 an
ability does four times the damage of level 1. The formulas of the client add nothing to that (`SkillParamFormulaData`: all of them are `base`).

**Not there yet:** what the server would have to do for the traits, Weapon Mastery, the talents and Ascend in a fight. They can be unlocked, count for the
Power and for the Handbook, and the client knows about them.

## Power

The yellow number over a character (`CharacterUtil.GetRoleScore`): the team level (`RoleTeamLevelData.score`), his two weapons, his abilities
(`RelicScoreData`), and 4000 or 3500 for the Talent Tree of a mythic or a legendary character. A weapon counts what `WeaponLevelAttr` says for its level and
quality, and its perks by their rarity. With this the server gets the Power that a recording of a new player shows (6930). `Role_roleData[role].maxScore` is the highest one that the character
has had. Artifacts and mods do not count yet.
