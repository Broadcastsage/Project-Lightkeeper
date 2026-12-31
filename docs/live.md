# Live, and what is different here

This project is to keep the game as it was. So:

1. **Live is the default.** What the game's files or a recording show is built like that.
2. **Help for one player is the exception.** Something is only made easier or opened if one could not play it alone, or not at all.
   When fireteams work (#183), that help has to go away with each player more, and a full team gets the numbers of the live game.
3. **A guess is marked.** What the live server decided and nobody knows is "Ours" in the docs and the code. A recording or a video replaces it.
4. **A pull request says it.** It has a table "Different from live": what live did, what we do, and why.

This page has the differences that somebody would notice. It is not complete: search for "ours" in `docs/` and `server/` for the small ones.

## On purpose, for one player

| | Live | Here | Where |
|---|---|---|---|
| Morgran's Prey, all forms | points for a fireteam of three | 1 player a third, 2 two thirds, 3 all | [prey.md](prey.md) |
| Shield of the Rapid-Fire Shinka | a hit counts once | 1 player 3 times, 2 players 1.5 times, 3 once | [shields.md](shields.md) |
| Mutated Shield | what an ability takes from it is for three | the same: 3 times, 1.5 times, once | [mutated.md](mutated.md) |
| Mutated Shield, harder kinds | need the ability of an easy one first | one hit does both | [mutated.md](mutated.md) |
| Showdown on the Leviathan | six players | enemies do half the damage with 1 player, a tenth more with each other one, all with 6 | `leviathan.ALONE`, [leviathan.md](leviathan.md) |
| Its puzzles | for six | can be done alone | [leviathan.md](leviathan.md) |
| The Ogre of Shifting Gates | a shield, and four balls to throw | a shield for four seconds at 60 % health, which goes by itself | [shifting_gates.md](shifting_gates.md) |

`server/solo.py` has the numbers. `players` there is always 1 until fireteams work, so one player notices nothing of it; with fireteams it is the only
place that has to know how many there are. That the help shrinks evenly is ours. What is not a number (the puzzles, the Ogre, the harder shields) still
needs a form for a team.

## On purpose, because one could not have it otherwise

| | Live | Here | Where |
|---|---|---|---|
| Characters | one by one, from the draws | all from the start | `server/characters.py` |
| When an activity opens | with its condition and its team level | all are open. `DRGATE_LIMITS=1` gives a character who begins with it the limits of the live game, but never one who has played before. It is off because one stuck mission of the story would close the raids | [upgrades.md](upgrades.md) |
| Activities whose condition nobody could meet here | closed, or open after something that we do not have | open, with `DRGATE_LIMITS=1` too | [upgrades.md](upgrades.md) |
| Morgran's Hunt | an event, nine times until June 2026 | one of the nine is open each week. Team level 71, as in live | [prey.md](prey.md) |

## Added by us

Osiris as a character ([osiris.md](osiris.md), off by default), emotes from the player's own files ([custom_emotes.md](custom_emotes.md), off by default), our name on the title screen ([title_logo.md](title_logo.md)), and what the
loader does for a PC, such as upscaling and frame generation.

## Guesses that one would notice

- When a boss uses which attack, and in most strikes and raids which enemies come when ([strikes.md](strikes.md), [missions.md](missions.md)).
- Which elites a Shinka replaces where the level script has none ([shields.md](shields.md)).
- The prices of the Battle Pass in Lumia Leaves, and its experience for a week (`server/battlepass.py`).
- Which raids are open today, and in which order they come (`server/strikes.py`).
- How a run of Morgran's Hunt ends, and what is in its chest ([prey.md](prey.md)).
- Where the first of Efrideet's quests begins ([quests.md](quests.md)).
