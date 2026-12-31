# Emotes of one's own

Off by default: without the folder `runtime\emotes` nothing of this runs, and the emotes are those of the game. With it, the player has three small emotes of ours
(*Bounce*, *Hello*, *Robot*) and one for each `.bvh` file that he puts into the folder.

## How to add them

1. Make the folder `runtime\emotes`. `runtime\opmap.json` has to be there, too (**Prepare** or `tools\opmap.py` makes it).
2. Put `.bvh` files into it, if you like. Blender writes them (*File, Export, Motion Capture*), and most motion capture does. The person needs joints with usual
   names (hips, head, and for each side arm, forearm, hand, thigh or upper leg, leg, foot) and stands in the pose of the offsets, with his arms out or down.
   Fingers and faces are not used, and at most three minutes of each are played.
3. In the game: *Characters*, *Appearance*, the emotes, tab **Custom**, next to *Quick* and *Victory*. Pick one, press the button below, and choose one of the nine
   places. It is in the quick emote wheel then.

A new file is there after a few seconds. An emote goes on until one walks. Only the player himself sees it. What is in the wheel stays after a restart; if its file is gone, the place has the
game's own emote again. The files are the player's own: use only movements that you made or have the right to use, and never commit them.

## How it is made

`server/emotes.py` makes the same of every file: for each frame, where each of 23 bones points and where its front is, as seen by the person. That does not depend on how a
skeleton is built. The client gets it as `/sdcard/lightkeeper_emote.bin`.

`server/client/emotes.py` runs inside the client, sent once with `PlayerAvatar.Hotfix`, as the changes of `server/hotfix.py`. The client does not compile text, so
`tools/clientmods.py` compiles the file with CPython 3.11 to `emotes.json`, and `server/clientcode.py` gives that the instruction numbers of the player's own copy
(`runtime/opmap.json`). After that only short messages go there. It answers with `Recharge.CheckRechargeValid`, a call that the client knows and that asks for nothing here
(`battlepass.py`). Nothing of the game is changed on the disk.

- **Movement:** it finds the bones of the character by name and by what hangs on what, and turns them with the engine's `LocalPoseModifier` (`SetPoseModifier`). Nothing says what
  the engine does with such a change, so before the first emote one bone is moved for a moment, to see it (`WAYS`): it takes the place of the bone's own turn, or comes
  before or after it. What was found is in `runtime\sdcard\lightkeeper_emote_report.json`.
- **The game's pages:** each emote has a number that the game has no emote for (`FIRST`), made of its file and its name. `game_page` puts these numbers into the functions
  that say what an item is (`ItemUtil`, `CAReleaseUtils`) and into `PlayerBehavior.PlayAnim`. The wheel and the page where one sets it need nothing else. The tab is a third one of
  `CharacterExteriorMainNewUI`, made of the page's own parts.
- **The save:** `looks` has them under `own`, apart from the game's (`Emotes.equip`), and the client only hears of them once its half has answered. So a save goes with a server
  without this as well.

`python -I tools/test_emotes.py` tries it with a made-up skeleton and a made-up client. `tools/test_wardrobe.py` has the places.

## Not tried yet

The tab, the page of the wheel and the start of an emote from it were tried in the real client, but there without a character in 3D. How one moves on the real characters still has to be seen.
