# The operation on the train (210901)

Level script `GauntletPrimary_Dream_train`. The server runs it as a list of fights (`missions.plan`), and the end has a course of its own
(`server/train.py`): the boss goes at half of his health, a ship comes, the player shoots it down with a gun of the train (`server/guns.py`), and
the boss is back. We found no recording or guide. From the client: the boss stands there twice, and by the names of the groups a ship crashes in between.
Ours: at what health he goes, that three hits are enough, that no shells have to be carried, and that it goes on without the ship after four minutes.

## Who and what is there
- The boss (`GP_Train_Cabal_Centurion_BFG_Boss`) twice: "phase 1" and "phase 2". Between them, by the names of the groups, a ship crashes: there are
  reinforcements "before the crash" and "after the crash".
- Three cannons (`GPChargeCannonEntity`), a loader beside each (`InteractSubmitorEntity`), and eight shells in one place (`InteractWeaponEntity`,
  prefab `CabalPEBall`).
- A ship (`GP2SpaceShip`, model `s5718`), three heaters above the deck (the same type, model `s5719`), twelve areas that explode (`ExplodeArea`),
  and walls of fire with safe places.

## Seen in the game, with debug commands
- **A seat at a cannon**: `strikes.arm` with the form `10047`, `entityType` `GPChargeCannonEntity`, `loaded=True`, and one bullet. The player holds the
  wheel, turns with the cannon and has its camera. Without a bullet the skill cannot be used. Only `Interact_carryOwnerID` gives the seat, but no weapon.
- The cannon turns 30 degrees to each side of its own direction (`MIN_YAW`, `MAX_YAW`). All three point over the side of the train, so the heaters
  are no targets. While somebody sits there the client sends `UpdateTargetPos` (in the log `#743812203`) with a point 100 m away.
- **Fire** is skill `2590`. It calls `GPCannonBuffRealFire` of the cannon in the client itself. It is no RPC: called from the server it is a script error.
- **The ship flies** by `Status_state`: `PLACE_HOLDER_2` to `_5` (n * 2^44) are its places A to D, plus `Openning` (80), which opens it. At C and D
  it is beside the train. D is in reach of the third cannon (`tCD2c...`).

## The hit
The client says `OnHitGP2SpaceShip` for the cannon, with the ship as argument, when a shell touches a ship that is there and open. For a long time
it never came, because the ship was open (80), but its status had neither SHOW nor ACTIVE. `Status_state` is made of sections of four bits, and each
is a state of its own, so the values are added:
- the ship: `5 * 2^44` (place D) `+ 80` (Openning) `+ 256` (SHOW) `+ 2` (ACTIVE); the cannon: `256 + 2`.
- From the third cannon the ship is hit with aims from about (112, 8, 703) to (-37, 22, 719). With an aim at (127, 8, 666) or farther back the shell
  misses, and the client says nothing. (Which of SHOW and ACTIVE it needs was not tried.)
- Firing does not take the bullet, so one in the magazine is enough.

## Not tried
- Form `10048` for a carried shell, and what the loader sends (`Interact.OnInteractEnd`, probably).
- Buff `3400`, by its name the screen effect of the heat.
