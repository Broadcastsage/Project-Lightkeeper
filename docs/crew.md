# Several players in one mission

Server: `server/crew.py` (together in a mission) and `server/matches.py` (finding each other); tests: `tools/test_crew.py`, `tools/test_matches.py`.

## Finding each other

START MATCHING makes a *party* (`matches.Party`). While it is open, everybody who looks for the same comes into it; with a playlist, the parties go for
what all of them would play. It closes when it is full (`ActivityRuleData.maxTeamAvatarNum`: 3 or 6) or after `enableBotTime`, 14 s: then the live server
took bots, here the places stay empty. If nobody else is online, or somebody plays Offline, it goes on after 3 s as before.

The client shows the others by itself: `Match_matchCount` is the number in the search ("2/3"), `Match_confirmDict` has everybody for the window with
READY, `Match_avatarState` who is ready (1) or has said no (2). If somebody says no or is gone, the others look again. The first one of the party is the
host of the mission.

## How it works

One player is the **host**: the mission runs in his session, as it does for a single player. The others are his **guests**.

- **The same place.** Guests enter with the `space_id` of the host. Players in the same copy of a place see each other (`others.py`), here too.
- **The same things.** Every entity that the host creates gets the same entity id and guid for the guests. What a session tells its client about
  such a thing (`GateSession.call` -> `Crew.told`) goes to all, whoever says it. What is about a player himself stays with him.
- **The same enemies.** Health, places and shields are not copied: a guest's session holds the very objects of the host. A hit is worked out in the
  session of who shoots, with his weapons, perks and artifacts, and what is left of the enemy is the same for all.
- **The objective** and the music are passed on to the guests (`Crew.set`, `Crew.called`).
- **On the way.** A guest who is still loading gets what he has missed when he arrives, in order. Nothing may be left out: the client reports an error
  when a field changes inside a map entry that it has never got. The strike waits for everybody, 60 s at most.
- **Enemies** go for a player whom they see, the nearest one; another one has to be clearly nearer before they turn (`Enemies.choose`; ours).
  What an enemy sees is reported by each client for its own player.
- **Areas** count as reached when one of them is there, also in a mission that is made from its level script (`Crew.moved`). The checkpoint is the
  same for all. Who falls, or finds no way, is brought back alone.
- **Morgran's Prey**: the run is the host's, and the guests have the same one (`session.prey`). Everybody taps a mutator in the
  window; what most have goes, and it closes when all have confirmed. The points of all are added up.
  In the hardest form everybody keeps a record of his own. With the duel (3210) an enemy chooses who hits it first, and another one once he has fallen: he hurts
  it more and the others less, by the numbers of the table. Whom it chose in the live game is not known, and the screen does not show it here.
- **The Leviathan** (`leviathan.py`, up to six): fires, crystals on the ground, shields, enemies and tasks are the raid's. A crystal, motes and Leviathan's
  Gaze are each player's own, and a fire takes the gaze only from who is near it. The orb and the key are with who has taken them. Ours: motes are only
  there for the player who has killed the enemy; if one of them is in the bubble of the last fight, all can hurt the boss; only who has the key can step on the
  braziers; a crystal of somebody who leaves lies beside the host.
- **Legacy** (`legacy.py`, up to three): what is stored counts for all. Detritus on the ground is only there for the player who has broken the cluster or
  killed the enemy, each carries his own, and each goes through the portal for himself (ours; how much is needed is as for one).
- **Operation Cordon** (`cordon.py`, up to three): only those meet who look for the same tower and stage. They vote for the modifiers, and the most votes count (if it is
  even, the first one's: ours). The kills of all make the score, and each gets his own progress, stars and rewards. Who launches with modifiers of his own does not
  look for others: that they are his is on the button, that nobody can join is ours. In his own window with READY each is the leader (`is_leader`), and nobody else: else the client
  asks `TeamComponent.GetTeamMemberName` for the leader's name, which fails without a fireteam, and the window stays open through the whole mission.
- **New enemies** choose among all players who are about as near (`Enemies.choose`). Before, almost all went for the host: in a run of the hardest Prey with two games
  9, 2, 0, 0 and 0 of about 20 went for the guest. How the live game shares them out is not known.
- **Crota** (`crota.py`, up to six): one at a time carries the chalice, and one at a time has the sword (`Duel.holder`). Everybody who has charged the chalice has his own
  light (`Chalice.lit`) and can go through the portal, until his sword is used up. The enemies behind it are there from the first one on. Only who has the sword gets the
  screen of the clash, and only his answer counts. When the sword is gone, those who are still inside are back in the hall, because the next sword needs the next Knight.
- **The Deathsingers** (`deathsingers.py`): the same Chalice and sword, and one at a time carries the rune. Who dies loses what he had in his hands: the rune lies there
  again, the Chalice is back at its place, for the sword the next bearer comes. What is open stays open, and the other one keeps what he has. Played with two games on 2026-12-30:
  one of them died with the rune, with the Chalice, with the sword, while the other one had the sword, and in Ir Yut's fight, and once both did. A script moved
  the players, killed the enemies and struck the Wizards.
- **Moving platforms** go when anybody stands on them.
- **At the end** everybody gets his own result (with the numbers of all), quests, rewards and proficiency, and opens the one chest for himself.
  The chest is where the level script has it, or beside the player who is nearest to that. Who is more than 100 m away gets what is in it at once: his
  client would not show it.
- **Orbs:** anybody can carry one; it belongs to who has picked it up.
- **Power cells, slag and weapons that enemies leave** (`courses.Acts`): anybody can take one, and it stays with him (`carrier`, `Orb.holder`, `gunner`). A
  power cell counts as brought only when the one who has it gets there. If he dies or leaves, it is back at its place. Only one of them at a time can have
  such a weapon (ours). The gun on the train is for whoever sits down at it, one at a time.
- **The Access Key:** one takes it, and the doors let all of them through (ours: what the live game did is not known).
- **Getting a teammate back on his feet** (`revive.py`), in missions with the same team, and between all in the open world. Who stands within two metres of a
  fallen teammate gets the button "Revive" from the client (`ReviveComponent`), which normally begins by itself and says `Revive.BeginReviveOther`, once. The server
  puts him into the state `Revive` (command 92, out of it 156) and the other one into `BeSave` (147, 148; `StateData`). It takes two seconds, or `reviveOtherDuration`
  of `DungeonNumericalData`, which is 5 for a few missions. The server asks ten times a second whether it still fits: it ends when one of them leaves, travels, loses
  the connection or is more than four metres away (ours: two, and some for the delay), when the helper dies or his client says that he has let go (command 199: he
  has moved, or a state such as `Frozen` has interrupted him; a hit does not, in the client's `StateData`), and when the fallen one comes back by himself. Then
  nothing happens later either. A client that stands still says nothing for up to 0.75 seconds, so shortly before the end both have to acknowledge a message, and he
  is only back when both have. He is back where his Ghost is, with full health, as after coming back by himself (ours: the live number is not known). Two cannot help the
  same one at once: the second one waits up to ten seconds and takes over when the first one stops (ours; the client could show several). The Ghost is where he lies, or on the last firm ground if he was in the air, or where he comes back if he fell into
  an abyss (`Combat.ghost`). The server says that with the death (`ghostUseServerPos`), because otherwise each client has its own idea of it. Not there: that a raid team can
  only do it so often (`teamInitReviveOtherCnt`, six in most raids), and that some perks make it faster (`reviveOperRatio`).
- **Leaving.** When a guest leaves, the others go on. When the host leaves by the door, they go on, too, as live, where the
  mission was the server's (`Crew.step_out`): it stays in his session with nobody in it (`abandon`, below), and he gets a new session on the same connection
  (`gate.LINK`), as if he had logged in again, only that his client is told nothing of it: same entity, same fireteam (`Fireteam.move`). For the mission he is then
  a guest who leaves. That happens between two messages of his client, in the ticker. All still go back to Haven when the host travels or begins something else,
  when he had to play somebody else there (`lent`), and while he is still loading: ours.
- **The host loses the connection**, closes the game or logs in again: the mission goes on (`Crew.abandon`). It stays in his session, with everything
  that belongs to it, and nobody is in it (`Crew.empty`): his client is sent nothing and not listened to, he counts as dead, and not as one of them. What he
  carried is back at its place. Ten times a second (`Crew.carry_on`) he is put where the first guest is who is alive and has loaded (`Crew.speaker`), and does what his client would have done: arrive,
  finish loading, reach a place, and end a film when a guest has seen it, or a line after six seconds (the guests do not hear those). About the enemies the mission
  listens to that guest then (`Crew.speaks`). It is over when the last guest leaves. His save is set aside at that moment (`gate.set_aside`): he keeps what he had,
  and what the mission still earns is only for those who are there. Ours: he counts as gone after 15 seconds without a word, or 60 while he is loading.
  Live, somebody without a connection stays in the mission, marked as `isAFK`, and can come back (`UpdateReconnectkey`); here he comes back through Haven (below). And with
  `joinAfterStart`, which 547 of 676 activities have, others can come into a mission that is running. Whether an empty place is filled that way by itself is not known.
- **Somebody comes later** (`Crew.late`). The session of the host writes down what all have been told (`Journal`): each thing that is there, its properties, and where it is.
  A new value takes the place of the one before it, but a change inside of a list or a deleted entry stays, with all that comes before it, because the client needs them in that order. Things that are gone are left out,
  and so are calls to a thing, which are for a moment. Who comes gets all of that as what he has missed on the way, with the objective on the screen and the music, and stands beside the first one who is alive.
  The health bar of a boss follows after 1.5 seconds, when the client knows him. Not there: films that are running.
- **Coming back after a lost connection** (`Strikes.back`), whatever `joinAfterStart` says: the host's session keeps a place for each player (`Crew.seats`, by the role id). Whoever
  logs in again and has a place in something that still runs goes from Haven into it, beside the first one who is alive, with his kills and deaths. For five minutes nobody else gets his place (`Crew.held`); after that it can be taken. The place is gone when he leaves by the door,
  when it is over, or when nobody is there any more. While all of the others are down he waits, ten seconds at most, and then stands where they come back: he may be the one who can help them up. What he carried stays where it was. In Shifting Gates, where each has a course of his own,
  the match keeps the places ([shifting_gates.md](shifting_gates.md)). For somebody who was alone it is not there yet, except in Shifting Gates; PvP matches have their own rules ([pvp.md](pvp.md)). All of that is ours: what live did is only known from the client's side.
  A short search of the web (30 December 2026) found nothing about it, and neither do the four official weekly notes read for it say anything:
  [11 September](https://www.playdestinyrising.com/patches/20250911/41119_1258778.html) and [30 October 2025](https://www.playdestinyrising.com/patches/20251030/41119_1268048.html),
  [25 June](https://www.playdestinyrising.com/news/20260624/41118_1305480.html) and [9 July 2026](https://www.playdestinyrising.com/news/20260708/41118_1306950.html).
- **Which ones let somebody in** (`joinAfterStart`): of the raids 13 of 39 activities (`gameplayType` 6), but none of the Leviathan (999); of the hunts (`prey.py`) 8 of 18; not Operation
  Cordon. The Legendary Campaign is for one player (`maxTeamAvatarNum` 1). So the live table says no for most raids, and here it is the same.
- **Help for a small team** (`solo.py`) follows the number of players: with three the numbers are the live ones.

## Not done yet

- Fireteams: friends who go in together, and stay together.
- Realm of the Nine, the treasure hunt (`trove.py`). The campaign is not missing here: its activities (`ActivityRuleData`, `gameplayType` 17) are
  for one player in the live game (`maxTeamAvatarNum` 1).
- Missions with something that one player has to hold (`matches.HANDS`: a duel, a ride). There the search
  still takes one player only.
- Bots in the place of missing players.
