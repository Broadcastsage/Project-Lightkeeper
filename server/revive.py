"""Somebody gets a fallen teammate back on his feet (docs/crew.md).

The client does most of it: whoever stands within two metres of the Ghost of a dead teammate gets the button "Revive", and begins by itself
(InteractUIProxy.forceAutoInteract). It says Revive.BeginReviveOther once, and Revive.CancelReviveOther when he goes away. What it needs from the server are
two states (StateData): Revive, for the one who helps, and BeSave, for the one who is helped. Both show a clock.

Nothing here waits for a timer: ten times a second it is asked whether the two still fit together (tick). So a teleport, a lost connection, a
death, or that he has come back by himself are all the same case, and no old clock can bring somebody back later."""
import math
import time

import chat
import combat
import others

BEGINS, ENDS = 92, 156  # the state Revive: enterCmd and leaveCmd in StateData
SAVED, UNSAVED = 147, 148  # the state BeSave
HOLDS, LETS_GO = 198, 199  # the state Interact. Out of it: he has let go, moved, or something has interrupted him
TAKES = 2.0  # seconds: ReviveComponent.reviveDuration. DungeonNumericalData has another number for a few missions
FAR = 4.0  # metres. The client goes by 2 (ReviveComponent.CallbackFunc); the rest is for the delay, ours
BESIDE = 1.0  # metres: so near to his Ghost he gets up where he is. Ours
WAITS = 10.0  # seconds that a wish to help counts which cannot come true at once: the client does not ask again. Ours
# A client that stands still says nothing for up to 0.75 s (measured with two games). So shortly before the end both get something that they have to
# acknowledge, and he is back when both have. Who has lost the connection does not. Both numbers are ours
PROBE, LATE = 0.3, 1.0  # seconds before the end; seconds after it in which the answer still counts


def takes(dungeon):
    """How long he has to stay there, as the client reckons it for the button (ReviveComponent.ShowInteractiveButton)."""
    setting = (combat.table("DungeonData").get(str(dungeon)) or {}).get("numericalSetting")
    more = (combat.table("DungeonNumericalData").get(str(setting)) or {}).get("reviveOtherDuration") or 0.0
    return more if more > 0 else TAKES


def connected(one):
    if getattr(one, "bot", False):
        return not one.over
    return not one.over and one in getattr(one.proto, "sessions", {}).values() and time.monotonic() - one.last_seen < others.SILENT


class Revive:
    """The part of one player in it."""
    def __init__(self, session):
        self.session = session
        self.who, self.by = None, None  # the session of the player whom he helps; of the one who helps him
        self.until, self.death = 0.0, 0  # when it is done; which death of his it is
        self.probes = []  # what both have to acknowledge: session, number of the first segment and of the one after the last
        self.held = False  # his client has said that he holds on, since the last time that this was over
        self.wish = None  # whom he would like to help: the session, which death, until when that counts

    def begin(self, eid):
        """He helps the player with this entity id, at once or as soon as it is possible: somebody else may be at it, or he is not quite there yet."""
        who = self.session.others.shown.get(eid.encode()) if isinstance(eid, str) else None
        if who and who is not self.session.others.ghost and who is not self.who:
            self.wish = who, who.strikes.deaths, time.monotonic() + WAITS
            self.start()

    def start(self):
        """What he would like to do, if it is possible now."""
        if not self.wish:
            return
        me, (who, death, end) = self.session, self.wish
        if who.strikes.deaths != death or time.monotonic() > end or not self.possible(who):
            self.wish = None
            return
        if self.who or who.others.revive.by or not self.there(who):
            return
        self.wish, self.probes = None, []
        self.who, who.others.revive.by = who, me
        seconds, now = takes(me.dungeon), time.time()
        self.until, self.death = time.monotonic() + seconds, death
        me.log(f"revive: he helps {who.avatar.get('name')}")
        me.set_props(me.avatar_id, {"Revive_reviveTarget": who.avatar_id.decode()})
        me.entity_call("State.Handle", BEGINS, {"beginReviveTime": now, "reviveId": who.avatar_id.decode()}, eid=me.avatar_id)
        who.entity_call("State.Handle", SAVED, {"beginReviveTime": now, "reviveTime": seconds}, eid=who.avatar_id)

    def possible(self, who):
        """Whether this player needs his help, and he can give it."""
        me = self.session
        return bool(who.combat.dead and not me.combat.dead and connected(me) and connected(who) and chat.place(me) == chat.place(who)
                    and (me.crew.lead is who.crew.lead or not (me.dungeon or who.dungeon)) and not who.crew.lead.strikes.over
                    and me.others.pvp.camp == who.others.pvp.camp)  # not an opponent in a match

    def there(self, who):
        """Neither of them is on his way, and they are near enough."""
        return all(one.arrived and one.settled for one in (self.session, who)) and math.dist(self.session.position, who.combat.ghost) <= FAR

    def cancel(self, eid):
        """He has gone away."""
        if self.wish and self.wish[0].avatar_id.decode() == eid:
            self.wish = None
        if self.who and self.who.avatar_id.decode() == eid:
            self.stop()

    def hand(self, what):
        """He holds on, or not any more. At the very end his client says the latter by itself, because its clock has run out. And it says it just after
        that, when he may be at the next one already: that is still about the one before (held)."""
        if what == HOLDS:
            self.held = True
        elif self.held and not (self.who and time.monotonic() >= self.until - PROBE):
            self.wish = None
            if self.who:
                self.stop()
            self.held = False

    def tick(self, now):
        """Ten times a second, for both of them: one of the two may be gone."""
        for one in (self, self.by and self.by.others.revive):
            if one and one.who:
                one.go_on(now)
        self.start()

    def go_on(self, now):
        me, who = self.session, self.who
        if now >= self.until + LATE or who.strikes.deaths != self.death or not self.possible(who) or not self.there(who):
            self.stop()
        elif not self.probes and now >= self.until - PROBE:
            for one, target in (me, who.avatar_id.decode()), (who, ""):
                first = one.snd_nxt
                one.set_props(one.avatar_id, {"Revive_reviveTarget": target})  # as it is already: only the answer counts
                self.probes.append((one, first, one.snd_nxt))
        elif now >= self.until and not any(number in one.snd_buf for one, first, end in self.probes for number in range(first, end)):
            self.done()

    def done(self):
        """The other one is back, where his Ghost is: beside his body, or on firm ground if he has fallen. What he had in his hands is gone."""
        me, who = self.session, self.who
        self.stop()
        who.log(f"revive: {me.avatar.get('name')} has helped him")
        if math.dist(who.position, who.combat.ghost) > BESIDE:
            who.teleport(who.combat.ghost, who.yaw)
        who.combat.stand_up(who.yaw)
        me.triumphs.happened("ReviveOther")

    def stop(self):
        me, who, self.who, self.held = self.session, self.who, None, False
        who.others.revive.by = None
        if not me.over:
            me.entity_call("State.Handle", ENDS, eid=me.avatar_id)
            me.set_props(me.avatar_id, {"Revive_reviveTarget": ""})
        if not who.over:
            who.entity_call("State.Handle", UNSAVED, eid=who.avatar_id)


class Handlers:
    """For GateSession, by others.Handlers."""
    def cs_Revive__BeginReviveOther(self, eid, who="", *rest):
        self.others.revive.begin(who)

    def cs_Revive__CancelReviveOther(self, eid, who="", *rest):
        self.others.revive.cancel(who)
