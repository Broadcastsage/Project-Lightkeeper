# Shields of the enemies

In many activities the elites have a shield of an element. This page is about how it works; the code is `server/shields.py`.

## Where it comes from

- The recording of The Pit (Heroic) has all of the first table below, with numbers.
- `ActivityRuleData.challengeInfoNew` says which elements an activity has, for example `voidSolar`. For Operation Cordon it is `challengePerk` in
  `RealmStrikePeriodData`, for these weeks and each difficulty. `GameChallengeInfoData` says what such a name stands for (`monsterAffixId`).
- `CombatUtils.CalcDamageRateForHPShield`, which the live server shared with the client, and `DamageHPShieldData` say what a hit costs.

## Elemental shields

| What | How |
| --- | --- |
| who | elites and leaders (`rank` Elite and Head), if their prefab has `shieldModifierAvaliable` and `shieldEffects`. A Captain with the Molten Welder has none, nor has a Servitor |
| which element | `shieldTag` `Principal`: the first one of the activity (Void of `voidSolar`), `Vice`: the second one (Solar) |
| properties | `shieldType` (1 Arc, 2 Solar, 3 Void, -1 none), `shield`, `maxshield`, `finalValue.maxShield` |
| how much | 0.4 of the health of an elite, 0.18 of that of a leader |
| a hit of the same element | takes 2.5 times its damage from the shield (weapon), or 3 times (skill) |
| a hit of another one | half of its damage (weapon, with an element or without), or twice (skill with an element) |
| the rest of the hit | goes to the health |
| the shield breaks | `Behavior.RpcNotifyShieldExplode(same element, 1.0, who)`. With the same element it bursts and takes 67 % of the whole shield from the health (`MONSTER_ELMENTAL_SHIELD_BREAK_DAMAGE_PERCENT`) |
| it comes back | 6 seconds after the last hit it grows, in 3 seconds from nothing to full. A broken one is back at once and full, 9 seconds after the last hit |
| the numbers on the screen | `Behavior.ShowDamageHintList` with 87 (element of the hit), 89 (element of the shield), 90 (it has hit a shield) and, for the burst alone, 91 |

The recording fits the tables to the last digit for weapons: a shot that costs 16,280 health takes 8,140 from a shield of another element, and with the
same element it breaks one of 24,589 and takes 6,444 health. The rates of skills are only from the table.

## What is ours

- Which groups have the first element and which the second one: the level scripts do not say so. Enemies that come at the same time have the same one,
  as in the recording, and the rest is chance.
- Rams of the Sparrow do not touch the shield.

## Not there yet

- Shields of bosses, if they had any.
- Less damage from other elements (`eleResist`, in hard activities), and more damage of one element (`…Surge`).
- Shinkas, the enemies with a shield that wants a kind of weapon.
