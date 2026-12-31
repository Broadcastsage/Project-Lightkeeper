# Starting a solo activity

Run `python -I tools/activities.py` in a prepared checkout for the new routes, or add
`--all` to include other direct starts. The list depends on the local tables and levels.
It counts start numbers, including difficulty variants and individual tournament maps. It omits test entries
and activities that need a linked quest sequence.

Character practice uses five quest maps that have no activity queue. Enter 602404 for
Antonio's labyrinth, 602405 for Tariq's labyrinth, or 602706, 604602 and 300502 for
Tariq's three combat routes. Prepare loads their level scripts. Only courses with a start
and a fight appear. The server builds the patrols and objectives from the level markers.
Finishing practice leaves through the map exit without reporting a quest victory.
Ordinary quest travel to the same places keeps its own steps.

For the [Shifting Gates tutorial](shifting_gates.md#the-tutorial), enter 7000102.
Start at the Aeronautic Campus, bank Data, cross to the Ice Field, defeat the Ogre
and carry the nucleus until translation finishes. Bank Data again at B1 to return
to the tower. You can fight the two opponents on the way or pass them.

Front Lines shortcuts use the number of the first fight in each three-fight group.
Both routes in each of six areas are listed when all three fights and the boss
have local levels. They require chapter four. The shortcut takes you to the first
fight and selects that route in a fresh area. If others are already there, the
shared route takes priority. Follow the current map marker in that case.
When the festival scripts are available, 10020107, 10020208 and 10020308 start
a Blooming round of two fights and a boss in Jiangshi. After the boss the regular rotation resumes.
Earn the boss and chest through the usual [Front Lines](frontlines.md) rules.

For a public event, 9000101 through 9000106 take you to the flag in the open world.
Chapter four of the Handbook is required. Wait for the flag effect and use the Talk
button to begin. An event already running in the area keeps its own clock.
These shortcuts use the normal [public event](publicevents.md) rules and rewards.

For a playlist the server starts one unlocked local course. Daily rotations use the same
course as the menu and stay in Haven if it is unavailable or locked. Other playlists draw
one of the available choices at random. The short list includes 18 playlists here, including
the two Prey entries 3000001 and 3000002. Some playlist numbers used to start a fixed map.
These are shortcuts to existing courses.

Use 9982 for the Training Ground. For a Handbook lesson or character trial, use its listed
dungeon number. The launcher uses the usual training entrance and records completed lessons.
With limits enabled it checks the lesson unlock condition. Only entries with a Handbook row
and a local course are listed (49 lessons and 18 trials in the tested installation).

The short list also includes standalone campaign, side and character missions (13, 3 and 19 here).
These use the normal mission entrance and exit. They can advance matching active quests on your
save. The prologue stays on its own login path. Multi-part missions still start through quests.

Strike practice includes the type 18 variants with a strike data entity, spawn and combat
objectives. The 16 local entries reuse five maps. These start as missions because the client
could not load a match card for 1500293. There is no strike settlement on this path.

For solo combat practice, start Snowball with 1110101 or choose an Iron Tournament final
map with 320501, 320502 or 320503. The tournament takes a dungeon number from the event
table and checks the parent activity lock. These use mission objectives, normal weapons
and the ordinary mission exit. Snowball also offers nine optional five-shot cannons at
the weapon markers. The level names the pickup sites, and the transformation and weapon
tables give the cannon and its magazine. All nine are available from the start locally.
Each lasts until it is emptied, dropped or the course ends. Use a snow pile near a
launcher before firing the last shot to refill the cannon. The 26 piles within ten
metres of launcher sites each give one full refill. The range, amount and availability
are local rules.

In Snowball practice, open one gift at either base to increase direct hit damage for the
rest of the course. Each new tier replaces the previous offer after three more waves,
up to tier five after twelve waves. Missing an offer does not block later ones.
The level supplies 44 red and blue team box sites across the five tiers. The bonus
uses the red damage and speed ratios and the green health ratio in SnowBallBoxData,
replacing the previous bonus.
Damage rises by 25% per tier up to 125%. Speed rises by 10% per tier and shares the
40% movement cap with equipment bonuses. Older preparations use the same ratios.
Maximum health rises by 5% per tier up to 25%. Taking a gift adds the increase
to current health without healing earlier damage. Leaving restores the original cap.
The wave schedule, one shared claim per tier and combining both colors are practice rules.
The six temporary boxes, golden drop effects, team scoring, tournament
rounds and event payouts remain open. The launcher omits maps without a start or enemy encounters.

Iron Games (1120101) and the qualifier (1120201) share the Legacy square
and its entrance. In these solo drills, clear the two sides of the square and
return to the Sentinel's Piece. The Games start on the left with Fallen and
the qualifier on the right with Cabal. The groups use Legacy placements and
enemy types. These routes do not award tournament points or advance rounds.

Guild Campaign practice uses three layouts from the local placement table.
In 6010102, 6010105 and 6010108, hold each of the two quest points after clearing its patrol.
The bar pauses when you leave and resumes when you return. The local hold time uses
the Shifting Gates capture rate. Without both quest points, the drill keeps the patrols. In 6010103,
clear three groups and reach the cart.

Seven more Guild Campaign drills use local quest markers. Defeat the first patrol,
follow the marker to the Captain and clear the destination. The collection layouts
are 6010101, 6010104 and 6010107. The defense layout is 6010105. The two escort
layouts, 6010106 and 6010109, start at the first fight. In 6010110 the last Captain
is a miniboss. Missing or mismatched quest markers keep the route off the list.

The collection drills finish with 20 parts. Approach the four bundles where the last patrol stood.
They use a standard pickup with the Guild Materials model and can fly to you together.
Walk over the marked spot if a bundle does not register.
Expired bundles return until picked up.
The opponents, wave order and drop positions are local approximations. These drills omit
cart movement, guild scoring, event rewards and other players.

Arena practice uses the dungeon number from a local queue, for example `400201`.
Run Prepare to collect the level scripts. Approach each marker, clear the Fallen
patrol and step into the zone to set a checkpoint. The three patrols are local
practice encounters on two maps with several layouts. The course uses capture
points and weapon stations where present, then respawn points. It has no matchmaking,
opposing players, rank or event payout.

For an entry missing from the menu, set `DRGATE_ACTIVITY` in the environment of the
local server. For example, in PowerShell, for a private solo session only,

```powershell
$env:DRGATE_ACTIVITY = "4500101"
python -I server/drserver.py --port 47000
```

Launch the client as usual against that server. After the character reaches Haven the
server starts the selected activity once per session. Choose an existing character past
the prologue. The normal character locks still apply. To stop automatic starts, close
the server, run `Remove-Item Env:DRGATE_ACTIVITY` and start the server again.

Use `8000101/1` for a Shadowshaper match with a bot using the starter deck.
For a private [Shadowshaper duel](duels.md#private-duels), both players send `/duel` in the same private chat.
For Shadowshaper Duels against a character use `8000101` to visit Wu Ming or append the opponent number from
the list, for example `8000101/2070`. The number is the numeric part of the NPC prefab ID.
The launcher checks the activity unlock and first difficulty level. Choose Duel and the
difficulty after arrival. A quest can temporarily move someone away from their usual spot.
Only standing opponents with a card interaction are listed. This does not start matchmaking.

Fishing uses `10000101` for Haven or `10000101/1` through `10000101/6` for specific ponds.
Pond 1 is in Haven, 2–4 in Jiangshi and 5–6 in the Red Sea Rift. The shortcut checks
the fishing quest unlock and travels to the pond marker. Use Fish there to cast.

## Scope of the local checks

| Activity | Direct entries in the tested copy | What the server does |
|---|---:|---|
| Rifts | 8 | Generate a combat route from the two level scripts |
| Guild Treasure | 14 | Use the treasure or boss map for a solo fight |
| Daily Ordeal | 6 | Use the mission layout of each variant |
| Weekly Ordeal | 4 | Use the encounter layout for each difficulty |
| [Earlier Expanse towers](nine.md) | 8 | Ten rooms each, three rest halls and the final chest |
| Halloween towers | 16 | Use the event room pools and the Order progression rules |
| Bulwark squad maps | 4 | Give one player the building sites and send the configured waves |
| [Bulwark practice](bulwark.md) | 5 | Evolution, PvP practice, early endless and two squad variants without stage rewards |

Guild Treasure uses `GuildTreasurePointData` to keep the boss when both the point
and a monster in the level identify it. In 6020119 the borrowed enemy list leaves out
the Gladiator. The local course now ends with that boss. The courtyard entries have
a place instead of a monster in the same field. Wins at a discovered [Pack Hunt](clan.md#passing-the-walls)
gate or boss now count toward the clan map.

The first four use the data entity named by the dungeon, the mission planner for objectives,
and the standard completion screen. No strike chest is substituted for missing event rewards.
Special mechanics, guild assists, leaderboards, seasonal rewards and team rules remain open.

`python -I tools/test_activity_routes.py` runs the default entries through a simulated session.
It tests server launch and settlement, each tower transition and the wave schedules. In the
Handbook lessons and routes made of movement and combat steps, the test places the player at
each objective, deals lethal damage to the enemies and checks that the server advances. Routes
with films or other scripted actions still skip to settlement. This does not test pathfinding,
client UI, damage balance or whether a player can finish every fight.

Run `python -I tools/test_extended_launch.py` for the additional `--all` entries. It simulates a high-level player
and checks the return to Haven for active matches. For mission-based strikes, operations, raids and Legendary
Campaign it advances the objectives, including destructibles, timed holds, capture zones and the train cannon.
For The Pit it follows the area triggers, carries both orbs and fights through the floor collapse and guard rings.
Both paths check for one victory notification. The test uses instant movement, simulated time and lethal damage.
It also advances tower rooms. Separate game modes such as Prey and Leviathan still stop at entry in this test.
It does not verify pathfinding, client controls, unlock requirements or rewards.

In the client check, Rift 4500101 failed on the match loading screen with a missing
entry in `ActivityUIHelper.GetComGamePlayData`. Using the ordinary mission transfer instead
reached space 6006 and started the first two mission steps without a game report.
This checks entry, not the full run.
