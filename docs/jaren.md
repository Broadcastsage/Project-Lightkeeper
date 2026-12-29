# Jaren: the marks of Blazing Shot and High Noon Duel

Both abilities look for their targets in the client, which marks them and shoots at them. Neither did with our server, so the
first one had no marks and no bullets (the server only took the damage), and the Super had no mark. The two had different causes.

## No ability could aim at an enemy

An effect that looks for a target may leave out those that are protected (`CheckValidWithoutProtect`; 1474 of Blazing Shot does).
Whether an enemy is, is in its property `protectedParts`: `{part: whether}`, where the part is `all`, `body` or a weak spot.
`BaseMonster.IsProtectedParts` looks for one that is not protected and says yes if it finds none, **also if the property is
empty**. We never sent it, so for such an effect every enemy was protected.

Each enemy now comes with `{"all": 0}` (`create_monster` in `server/prologue.py`). `Strikes.protect` still sets it for a boss that
nothing hurts for a while. The search has been looked at in the game only for Jaren, but all effects with that flag use it.

## Blazing Shot (skill 1896)

| when | what the client does |
|---|---|
| the button is held | effect 1474 looks for enemies 20 times a second, in a cone of 17 degrees, and marks up to six |
| it is let go | event 1323 ends the search; event 1525 takes the list, and does nothing if it is empty |
| 0.2 s later, then every 0.1 s | effects 1475, 1622, 1623, 1624, 1625 and 1855: the six bullets, each for one of the marked, in turn |

Each bullet comes to the server as an effect with its hit, so the damage is that of its own hit (`Abilities.hit`). The six blows
that the server used to deal by its own clock are gone: they came while the button was still held, and now they would be a second
time the same damage. Without a target there are no bullets and there is no damage.

One bullet costs `303_a1_05`. `303_a1_11`, the number in the description, is three times as much: the six bullets on one enemy
at half their damage (`303_a1_09`). That is our reading of the numbers.

The hits of 1474 itself never reach the server, so it does not know how many are marked. Talent 1 needs that; `Abilities.mark`
works it out from the same cone when the first bullet comes. With eight enemies at known angles its six were the client's six.

## High Noon Duel (skill 385, transformation 8)

Effect 283 looks for the one target of the Super, marks it and turns the guns to it. Nothing in the client begins it: it waits
for the server. `Abilities.aim` begins it with the transformation (command 2, `NEW_SPELL`) and ends it with the Super
(command 15); without the end the mark stays on the enemy. The shots (skill 371, effect 189) report their own hits, as before.

## Seen in the game

Global Season 7, in the practice range, with eight Dregs 15 m away and with none:

- Blazing Shot: six marks, six bullets with their fire, one damage number for each. No enemy: no marks, bullets or damage.
- High Noon Duel: the mark, the golden shots, one damage number for each; the mark goes when the Super ends. No enemy: he shoots
  and nobody is hurt.
- The ammunition of the weapons stays as it was with both.

The tests are in `tools/test_reports.py`.
