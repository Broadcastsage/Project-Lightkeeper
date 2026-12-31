# The wardrobe and the emotes

Emotes from the player's own files: [`custom_emotes.md`](custom_emotes.md).

The pages of a character for his looks. `server/wardrobe.py`, tested by `tools/test_wardrobe.py`. Tried in the game on 2026-12-29: clothes,
helmet, Ghost, relic, teleport effect, saved outfits, emotes and the greeting.

Read from the scripts of the client (`DressComponent`, `EmoteComponent`, `ExteriorUitls`; `UConst.DressSlot` has the slots).

| Property | What |
|---|---|
| `Role_roleData[role].dresses` | {slot: item}: `roleDress`, `ghost`, `vehicle`, `reliquary`, `teleportEffect`, `helmet` |
| `… .dressSuit1` to `dressSuit4`, `dressSuitIndex` | his saved outfits, and the number of the one that he wears: **0 is `dressSuit1`** (LOADOUT A); -1: none |
| `… .defaultSayHiEmote` | the emote with which he says hello; 0: the client's own |
| `… .roleEmoteSlots`, `roleSettleEmoteSlots`, `roleBadgeEmoteSlots`, `roleBubbleEmoteSlots` | {place: item}: emotes, those after an activity, badges, and those of the chat. The client has its own for an empty place |
| `Dress_dressData` | what one sees now: {slot: item} |

| Call | Answer |
|---|---|
| `Dress.ChangeMultiPartsDress(role, {slot: item})`: a whole set | `Dress.OnEquipMultPartsSuccess(role)`; until then the screen is locked |
| `DressSuit.SwitchSuit(role, number)`: a saved outfit | `Dress.OnSwitchSchemeSuccess(role, number)`; the same |
| `DressSuit.ChangeSuit(role, number)`: SAVE LOADOUT | `Dress.OnSaveSchemeSuccess(role, number)` |
| `Dress.PutOnRoleDress(item, role)`, `Dress.PutOffRoleDress(role)` | `Dress.OnChangeRoleDressResult(item, role)`; 0: nothing |
| `Dress.PutOnHelmet(item, role, everybody)`, `Dress.PutOffHelmet(role, everybody)` | `Dress.OnChangeHelmetResult(item, role)` |
| `Ghost.SetRoleGhost(item, role, everybody)` | `Ghost.OnRoleGhostChanged(item, role)` |
| `Dress.BindTeleportEffect(role, item, everybody)`, `Dress.UnbindTeleportEffect(role, everybody)` | `Dress.OnRoleTeleportEffectChanged(item, role)` |
| `Reliquary.ChangeSkin(role, item)` | `Dress.OnReliquarySkinChange(item, role)` |
| `Emote.ChangeEmoteSlot(role, place, emote)`, `Emote.ApplyEmoteToAllRole(role)` | `Emote.OnChangeEmoteSlotResult(role, place, emote)`, `Emote.OnApplyEmoteToAllRoleResult(role)` |
| `Emote.ReqSetDefaultSayHiEmote(role, emote)`: Use as Greeting Emote | only the property |
| `Vehicle.PutOnRoleVehicle(item, role, everybody)` | `Vehicle.OnRoleVehicleChanged(item, role)` (`docs/sparrow.md`) |
| `Dress.ChangeDressRedDotState(item)`, `Dress.ChangeDressSuitRedDotState(suit)`: he has looked at it | the sets of bits `dressItemRedDotState` (by `bitSetIndex`) and `dressSuitRedDotState` |

## Where the names come from

The scripts of these pages (`CharacterExteriorMainNewUI.RequestChange…`) are only in memory while the page is open: `tools/pydump.py` has to run then.
The calls of the table are from there or from the log of the server. `Dress.PutOffHelmet`, `Dress.ChangeMultiPartsDress` and
`Dress.ChangeDressSuitRedDotState` were only read in the scripts, not seen in the log. `Emote.Change…Slot` and `Emote.Apply…ToAllRole` for the emotes after an activity, badges and the chat are named after those of `Emote`,
and have not been seen.

If something does not change in the game, the log of the server has a line such as `<- ….#123456789('h308', 3, 6400018)`. Then

```powershell
python -I tools\rpcguess.py runtime\server.log
```

looks for names that fit such numbers. One in 300 fits by accident, so it has to make sense as well.

## What is ours

- What a character cannot wear, or the player does not have, is left out. An emote only has to be one of its kind: we do not know which ones everybody
  has from the beginning.
- When he changes something by himself, or a saved outfit does not fit as a whole, he wears none of his outfits any more.
- Emotes for all characters: they get the same ones in the same places, and lose their own in the others. The page says that an emote of one
  character only cannot be given to others; that they then keep what they had there is ours.

Strike and Sparrow race results send the finishing character’s `roleSettleEmoteSlots`.
Bots and characters without a selection get an empty map for client defaults. Tested in the
result payloads after reloading a save. The end screen still needs a visual check.

## Not there yet

- Colours: `Dress.SaveChromatic`, `RandomChromatic`, `ResetChromatic`, `SwitchChromaticScheme`, `SaveChromaticSlot`, `ClearSaveChromaticSlot`,
  `PopCacheChromatic`.
- Decals: `Sticker.UseRoleSticker`, `AdjustRoleSticker`, `RemoveRoleSticker`, `RoleStickerSwitchColor`, `SetRoleStickerLevel`.
- Plumes of the Sparrow, looks of weapons, the emotes that one makes oneself (`AIEmote`), names for the outfits.
