# Clans

A clan ("Pack") with its page, the Pack Hunt and the Post Benediction. Server: `server/clan.py`, `server/hunt.py`, `server/wish.py`. Test: `tools/test_clan.py`.

## How the client sees it

- What belongs to the player are properties of his own (`Guild_...`, `GuildTreasure_...`, `GuildWish_...`). The clan itself is an entity of the class `Guild`,
  which is in no place: it stays when he travels. It must not be sent as the player's own (`area_create(player=False)`), or the client takes it for the one who
  stands in the place.
- The client knows a member by the id of his character, which is new at each login. Who is away gets an id made from his number (`clan.away`).
- Clans are in the save under `clans`, next to `avatars`; a character has `clan` (which one), `hunt` and `wish` (what he has used up). So nobody has a limit twice
  by changing the clan. `sync()` compares what the client has with the save and sends only what is new.

## Different from live

| | Live | Here | Why |
|---|---|---|---|
| Founding | five supporters | at once, for 30,000 Glimmer | one player cannot get five |
| Joining | the leader can want to be asked | everybody can join while there is room (30) | **Ours** |
| Pack Hunt | 721 areas in 15 rings, with fights and traders | 721 areas with 18 gates and five bosses | solo clears, no traders |
| Action points | one a day, more for opened chests and for 100 Lumia Leaves each | the same, and 20 when a week begins | no table for a weekly number is known. **Ours** |
| A leader who leaves | not known | who has been there the longest leads it | **Ours** |
| Post Benediction | a member gives a Light Crystal to another | the same, with the limits of `GuildWishCommonData` | |
| Practice Range | after level 2 of the hangar | open with the clan ([training.md](training.md)) | there is no hangar yet |

**Not there yet:** the hangar and its levels, the shop of the clan, challenges, wars, home, and sending a member away.

[Pack chat](social.md#chat) follows current membership. Ten messages count for the Chapter 6 Handbook.

## Passing the walls

Explore a gate first, then win its [Guild Treasure activity](activities.md). Use the activity launcher with the number below.
The server checks which area was discovered when the run began. The first solo win for that area opens the way,
credits materials to the clan and gives the winner the personal reward. The map updates for other members too.

| Point | Ring | Activity |
|---|---|---|
| 601 through 606 | 6 and 11 | 6020101 through 6020106, in order |
| 701 | 9 | 6020108 |
| 702 and 703 | 13 | 6020109 and 6020110 |
| 704 and 705 | 13 | 6020118 and 6020119 |

Local rules apply. A win clears one discovered point, oldest first when they share a number. Exploration still costs
an action point. Launching a dungeon costs nothing extra. Losing, practicing before discovery or finishing in a later
week gives no map credit. Shared boss damage, repeat assists and starting the fight from the map are unverified.
On older boards the inner five rings keep their layout. Six mountains become gates in ring 6, retaining exploration records.

## Two things about big saves

- The client cannot put a message together that has more segments than its receive window (128). The login of a character with 4,204 artifacts had more, and the
  client waited for ever. The channel is one stream, so `send_message` sends a long message as several of at most 64 segments.
- For each new artifact the client says that the player has seen it. A save for each took so long that the client's pings waited, and it said "Network unstable"
  (11250). `GateDb.soon()` saves all of them together, a second later.
