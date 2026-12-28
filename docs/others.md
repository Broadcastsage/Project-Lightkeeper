# Other players in the same place

`server/others.py`, tested by `tools/test_others.py`. Whoever is in the same place (a place of the open world, such as Haven; a mission is the
player's own) is an entity of the class `Avatar` for the others. Seen in the game on 2026-12-26 with two clients (Season 7) on one PC:
each shows the other in Haven with body, clothes, weapon and name, and neither reports an error. Before that with somebody who does not exist
(`DRGATE_GHOST=1`), who also walks.

For two clients, start `drloader` twice with the same `--server` and `--dump-root`, but each with its own `--data-root`. The save needs two characters: the
first window asks which one, the second gets the one that is left. A character is only played on one connection, and the last login has it.

- Once a second we compare who is there with who is shown. Coming, going, travelling and a lost connection (15 seconds of silence) are one case.
- Where he is goes on ten times a second, as for an enemy: `update_pos_info` of one is `update_aoi_info` for the others.
- Only the properties in `PUBLIC` go to others, never what a player owns.
- Without a weapon, the client shows his name and his dot on the map, but no body: it waits for `EventDoSetWeaponOnReady`. Of others, it takes the
  weapon from `Equip_weaponUid` {slot: uid} and `Equip_showWeaponItems` {slot: {weaponID, dyeColor}} (`EquipComponent.GetEquipDataByUID`).
- What he does (`EntityState`) the client says with `State.Handle`, `EnterState`, `LeaveState`, `SuspendState`, `ResumeState` and `HandleByList`; for
  the others there is `State.HandleFromRPC`, `EnterStateFromRPC` and so on.

## The Sparrow of another player

- It is the same entity `SparrowVehicle` for all, with the same entity id. For others, `isFirstBorn` is false: with it, the owner gets on by himself.
- Who sits on it is `driverID`. For another player the client does the rest: `VehicleBase._OnSteerVehicle` waits until his model is there and has him get
  on (`State.Handle(97)`), and has him get off when it becomes empty. So 97 and 98 of the driver do not go to the others. It also runs when the model of the
  Sparrow has loaded (`VehicleBase._OnModelInited`), so whoever comes later sees him sitting on it.
- While he rides, the client only says where the Sparrow is (`docs/sparrow.md`), and the others get the place of the Sparrow as well.
- `SyncByClient({...})` of the driver goes to the others as `SyncLocationFromServer({...})`, a method of the Sparrow: of it, `VehicleSyncComponent.TickSlaver`
  takes `forwardSpeed` and `sideSpeed`.

`DRGATE_GHOST=ride` has the player who does not exist sit on one, to look at this with one client, also in Haven, where one cannot call a Sparrow.

## How the body of another player moves

Seen in Haven with two clients on 2026-12-27: a player cheers, and stops when he walks on. The client of a player is the master of his animations
(`PlayerBehavior.SyncGraph`: `SetGraphSyncMaster`, `PoseSender.SetEnableSendGraphState`). For the others he is a slave (`AvatarBehavior.SyncGraph`:
`SetGraphSyncSlave`). `PositionInfo` has the bytes `sextra` (8) for it, most likely a `GraphSyncStateMsg` (38 to 61 of them
in Haven, in most updates and always next to a place); the server passes them on as they are.
Commands alone do not move the body: with 44 (an emote) and 309 (`EMOTE_PLAY_SOLO_ANIM`), he stands there idle.

A blow with the weapon of an ability (Wolf's sword) needs that weapon too, in the slot `superability` of `Equip_showWeaponItems`. Without it, the
client of the others reports `create weapon error, invalid weaponType:0, weaponID:None` and shows no blow.

`State.SyncStateData` begins with the player it is for, and the client drops it when that is not its own one. Until 2026-12-27 we named the player who
is shown: he was in no state at all.

## The skills of another player

Seen in Jiangshi with two clients on 2026-12-27: the punch of Wolf, his leap and slash with the sword and its fire, and his second ability. Wolf's Super remains untested.
The client says what its skills do with `SkillLite.HandleTotalSkillLiteEventFromRPC`
([[owner, command, data], …]), and has a method of the same name to show it of somebody else (`SkillLiteComponent`). The server passes on the events
that the player himself owns. His skills (`SkillLite_skillData`) go to the others too: `UseSkill` takes its timeline from them.

- By itself the client leaves out most ordinary shots of others (`WeaponFireSpellID`, unless the bullet has `needCBOth`).
- Only the commands in `CASTS` go on, and only up to a size. `CMD_SKILL_EVENT` (24) stays out: it can name another entity, so one client could
  reach into the player of another.

## Additional two-client checks (2026-12-27)

In Haven, Bravo saw Fena wave Goodbye, perform Fisticuffs and nod Yes. The cloak made Please and Cry difficult to judge from behind.
In Jiangshi, with the roles reversed, Fena saw Bravo punch, cast both abilities and activate a Super with a blue burst.
These checks cover what the observer sees. They do not establish damage or shared enemy state.

Not there yet: enemies that are the same for all, and fireteams. Who comes later sees a player standing, whatever
he is doing.
