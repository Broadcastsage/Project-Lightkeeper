# The two raids, compared with the live game

"Live" is from the raid page of [NamuWiki](https://en.namu.wiki/w/%EB%8D%B0%EC%8A%A4%ED%8B%B0%EB%8B%88%20%EB%9D%BC%EC%9D%B4%EC%A7%95/%EB%A0%88%EC%9D%B4%EB%93%9C),
a fan wiki about this game (as of 2026-11-19), in our own words. A raid is for six players. Here one can play it alone, so each part needs a
way for one player, which should help less the more players there are. How the parts work is in [strikes.md](strikes.md) and [crota.md](crota.md).

## Fall of the Great Spire (built from a video)

| Part | Live | Missing here |
|---|---|---|
| Break In | three rounds: two consoles lower the bridge, two players cross with the key, take a Scorch Cannon and break one circuit breaker. In the third the other side has a console, too | one player can carry the key for everybody. The team returns automatically after the first two breakers. Teams must occupy both consoles together in all four pairs. Solo players can activate them in sequence. The original time limits are missing |
| The Menace Above | six power cells in three rounds. In each, two players go to control rooms through portals, and a passcode brings the others after them. A wrong passcode kills | The original time limits and splitting the team are missing. Locally the first correct half starts a 30-second clock. Expiry clears the partial code for a retry. Here one player steps into each active portal for the group. Six cells in three A/B rounds power a moving elevator. A wrong answer drops the standing team in either control room. The teaching gate is safe here |
| Issakis's Tabernacle | break the circuit breakers left and right, then two players see in other rooms which weak spot it is, and the others shoot it. Hitting a wrong limb kills the team. After two failed tries the team dies | The original screen graphics are missing. Each of the two damage phases lasts up to 120 seconds locally. Remaining health carries over after the first window. Missing the second ends the attempt. The whole team receives a control room clue and the matching spot glows. The Arc wave uses a warning and a height check |

## Crota's End (from videos and the wiki, no recording of the traffic)

The videos, by the minute, are in [issue 358](https://github.com/KIexster/Project-Lightkeeper/issues/358).

| Part | Live | Missing here |
|---|---|---|
| The Abyss | a plate makes the first bridge. In the maze the chalice goes to a pedestal at each lantern, five times, and who is "Enlightened" renews a clock of one minute. When it is over the team dies. At each pedestal a Knight whom nothing hurts, until the right symbols around him are shot | Manual deposits are missing. Hard has four immune Knights. If the reader falls or leaves, everyone gets the clues. A nearby teammate can take a full Chalice. The clock runs between lanterns. Here one player charges the Chalice at each of five marked positions |
| The Bridge | only who is "Enlightened", or has the sword or the chalice, gets over it alive. Somebody stands on the plate, somebody crosses with the sword and kills those over there whom only a sword hurts. Somebody has to stand under both totems. Six swords go across, each to the pedestal with its symbol, then six Knights whom only swords hurt | The sword carrier must reach the far checkpoint. An unprotected player falls on entering the far half until the carrier reaches the checkpoint. Six deliveries are missing. Teams hold both totems simultaneously. A solo player can hold the two totems on each bank in sequence and carry one sword against the shielded Knight |
| The Deathsingers | Knights leave runes. These open the lock at the chalice, and three rooms, each with a Wizard for somebody with the sword. From the first open door there are 10 seconds for all three Wizards. Then one can hurt Ir Yut, twice at most (wiki), then the team dies | The harder course has the rune, chain and room sequence, then two local 120-second openings separated by the phantoms. The sequential Wizards have no ten-second limit |
| Crota | [crota.md](crota.md#his-shield-and-the-swords-crotaduel) | the pillars and the jumps behind the portal. The shared clock uses a local 90 seconds. See crota.md for the local Oversoul rules |

**All four parts of Crota's End need the chalice**, so it comes first. The client already has its rules ([crota.md](crota.md#what-the-client-knows-of-it-clientaddonsraidhive)),
and the level scripts have the places: chalices, altars, totems, the bridge, runes and their chains.
