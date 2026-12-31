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

## Copies of a place

`server/copies.py`, tested by `tools/test_copies.py`. The live game had several copies of each place of the open world. The client calls them lines
(`IsInitiativeSwitchLine`), and `SpaceData.maxAvtCnt` says how many players fit into one: 60 in Haven, 16 in the open areas.

- A copy is a number from 1, and only there while somebody is in it. Whoever plays alone is always in number 1.
- Players see each other only in the same copy. Its chat is a channel of its own: `S100101` for the first Haven, as before, `S100101_2` for the
  second. The world chat, whispers and friends do not care about copies.
- `copies.join(session, friend)` takes a player to where another one is, into the same copy, if there is room. Fireteams will need it (#183).
- **What is ours**: a new player comes to where the most others are and there is still room. Whoever travels inside of a place stays in his copy, if
  others are there. The client does not show the number of the copy, and there is no way yet to choose one.
- `DRGATE_PLACE_SIZE` is for tests: with 1, everybody has his own Haven.

What is not shared yet: enemies, public events and all that belongs to a mission are still each player's own.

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

## The same enemies

`server/camps.py`, tested by `tools/test_camps.py`. Until now each player of the open world had enemies of his own: two who stood side by side did not
see what the other one was shooting at. Now the enemies that belong to a place are the same ones for everybody in the same copy of it.

- **One group, one owner.** Each group (`enemies.level_groups`) belongs to the session of the player who came near it first. It thinks for the group,
  exactly as for somebody who is alone. Who comes near later makes none of his own, but joins: he gets each enemy as it is then (health, shield,
  place, turrets, effects), with the same entity ids but with his own `space_id`, which every session has for itself.
- **What is said about it goes to all who have it**, whichever session says it, as in a mission together (docs/crew.md). A client that has not got an
  enemy yet hears nothing about it: a body, for example, is not shown to somebody who comes later.
- **The owner goes** (walks away, travels, loses the connection): the nearest guest is the owner now. The enemies stay where they are, with their
  health. A blow is broken off, a grenade in the air still lands.
- **They come back** at one time for all (`RETURN`). The copy remembers it, not a player, so nobody finds a camp full that was just cleared. Who
  comes into an empty place finds everything there, as always.
- **Whom they attack**: whoever they see, the nearest first, as in a mission together.
- Shots have numbers of the whole server, and every player has his own list of those that can hit him: one who falls must not erase them for the rest.
- Quest enemies, chests, characters and what lies on the ground stay each player's own. Who plays offline, or in another copy, has no part in it.

Ours, not known from the live game: whoever has hurt an enemy gets loot of his own and it counts for him; and an enemy has the level of the player who
came first, but everybody takes the share of its health, and is hit as hard, as he would be alone. Otherwise a new player next to a strong one could
do nothing.

## Fights together: Front Lines and public events

`frontlines.Fights` and `frontlines.Front`, tested by `tools/test_frontlines.py` and `tools/test_publicevents.py` (`Together`). What is going on in an
area is one `Front` for all in the same copy: which fight, its waves and enemies, how far it is, its time, and who has taken the flag. Whoever is
alone has one for himself, so nothing changes for him.

- Each player has for himself: whether he takes part, the entities that show it (`WorldDataEntity`, `NewPublicEvent`), chests, choices and rewards.
- The enemies are groups as above (`Camps.share`), only that the fight says who has them: whoever is near enough, also if he only watches.
- One of those who take part does the thinking (`leads`). If he goes, the next one does.
- A Front Line is given up when the last one has gone. A public event is lost then, as before.
- Everybody who takes part when it is won gets chests of his own. When an event is lost, so does who was in it before.
- Ours: the number of enemies does not grow with the players.
