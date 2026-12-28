# Crota's End, the raid (200601 to 200604)

One dungeon for each part. Nobody has recorded any of them. The server runs each as a list of fights (`missions.plan`); the first has a course of its
own (`server/crota.py`). Raids are for a team; here one player does it alone.

## The Abyss (200601)
- **The way**: the hall above with its first fights, then down (he would fall for a kilometre), 16 lanterns (`HiveLamp`, `Hive光能灯笼1` to `16`), the
  bridge and the door at the end. A lantern lights up when he is there, and its enemies come.
- **From the client**: the places of the lanterns and the respawn points, the groups (`刷怪笼N-...` belongs to lantern N, the others to the last one),
  and how many of each kind there are. The general plan left out 134 normal and 10 elite Thralls, because no group says that they are in it.
- **Ours**: how the Thralls are divided among the lanterns, that a lantern lights up at once, that he is put down there, and that the bridge is
  there when everybody is dead.
- **Not done**: the Chalice of Light and what it does, the darkness that slows a player down, the plate and the bridge of the first hall, the door.

## What the client knows of it (Client/Addons/RaidHive)
- `HiveLamp`: `CHARGING` (8192) is dark, `CHARGE_END` (12288) is lit, `CHARGE_WARNING` (16384) is about to go out, with an effect and a sound.
- `HiveChaliceOfLight`: `carryOwnerID` says who has it. The buff "Light" adds up until it is "Engulfed in Light"; who is "Enlightened" can use a lantern.
- `HiveLightAltar`: the chalice stands on it (`placeChaliceEntityID`). Only who has "Light" can put it there.
- `HiveGroupBridge`: grows from `beginChangeProgress` in `maxChangeTime` seconds after `enterActiveTime`, and goes back after `leaveActiveTime`.
- `Status_state` is made of sections of four bits; each is a state of its own, so they can be added: 2 (ACTIVE), 80 (Openning), 256 (SHOW), 12288.
