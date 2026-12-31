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
| Pack Hunt | 721 areas in 15 rings, with fights and traders | 126 areas: the start, rings 1 to 5 and a wall of mountains in ring 6 | the fights are not built yet, and they are the gates of that wall |
| Action points | one a day, more for opened chests and for 100 Lumia Leaves each | the same, and 20 when a week begins | no table for a weekly number is known. **Ours** |
| A leader who leaves | not known | who has been there the longest leads it | **Ours** |
| Post Benediction | a member gives a Light Crystal to another | the same, with the limits of `GuildWishCommonData` | |
| Practice Range | after level 2 of the hangar | open with the clan ([training.md](training.md)) | there is no hangar yet |

**Not there yet:** the hangar and its levels, the shop of the clan, its chat channel, challenges, wars, home, and sending a member away.

## Two things about big saves

- The client cannot put a message together that has more segments than its receive window (128). The login of a character with 4,204 artifacts had more, and the
  client waited for ever. The channel is one stream, so `send_message` sends a long message as several of at most 64 segments.
- For each new artifact the client says that the player has seen it. A save for each took so long that the client's pings waited, and it said "Network unstable"
  (11250). `GateDb.soon()` saves all of them together, a second later.
