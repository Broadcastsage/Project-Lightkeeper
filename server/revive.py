"""Somebody gets a fallen teammate back on his feet (docs/crew.md).

The client does most of it: whoever stands within two metres of the Ghost of a dead teammate gets the button "Revive", and presses it by itself. As long as
he is there it says Revive.BeginReviveOther ten times a second, and Revive.CancelReviveOther when he goes away. What it needs from the server are two
states (StateData): Revive, for the one who helps, and BeSave, for the one who is helped. Both show a clock.

Nothing here waits for a timer: ten times a second it is asked whether the two still fit together (tick). So a teleport, a lost connection, a
death, or that he has come back by himself are all the same case, and no old clock can bring somebody back later."""
import math
import time

import combat

BEGINS, ENDS = 92, 156  # the state Revive: enterCmd and leaveCmd in StateData
SAVED, UNSAVED = 147, 148  # the state BeSave
TAKES = 2.0  # seconds: ReviveComponent.reviveDuration. DungeonNumericalData has another number for a few missions
FAR = 4.0  # metres. The client goes by 2 (ReviveComponent.CallbackFunc); the rest is for the delay, ours


def takes(dungeon):
    """How long he has to stay there, as the client reckons it for the button (ReviveComponent.ShowInteractiveButton)."""
    setting = (combat.table("DungeonData").get(str(dungeon)) or {}).get("numericalSetting")
    more = (combat.table("DungeonNumericalData").get(str(setting)) or {}).get("reviveOtherDuration") or 0.0
    return more if more > 0 else TAKES


class Revive:
    """The part of one player in it."""
    def __init__(self, session):
        self.session = session
        self.who, self.by = None, None  # the session of the player whom he helps; of the one who helps him
        self.until, self.death = 0.0, 0  # when it is done; which death of his it is

    def begin(self, eid):
        """He helps the player with this entity id. If somebody else does that already he has to wait: his client goes on asking."""
        me = self.session
        if self.who:
            return
        who = next((one for one in me.others.seen() if one.avatar_id.decode() == eid), None)
        if not who or who.others.revive.by or not self.fits(who):
            return
        self.who, who.others.revive.by = who, me
        seconds = takes(me.dungeon)
        self.until, self.death = time.monotonic() + seconds, who.strikes.deaths
        now = time.time()
        me.log(f"revive: he helps {who.avatar.get('name')}")
        me.set_props(me.avatar_id, {"Revive_reviveTarget": eid})
        me.entity_call("State.Handle", BEGINS, {"beginReviveTime": now, "reviveId": eid}, eid=me.avatar_id)
        who.entity_call("State.Handle", SAVED, {"beginReviveTime": now, "reviveTime": seconds}, eid=who.avatar_id)

    def fits(self, who):
        """Whether he can help this player now."""
        me = self.session
        return bool(who.combat.dead and not me.combat.dead and me.settled and who.settled and me.others.together(who) and who.others.together(me)
                    and (me.crew.lead is who.crew.lead or not (me.dungeon or who.dungeon)) and not who.crew.lead.strikes.over
                    and math.dist(me.position, who.position) <= FAR)

    def cancel(self, eid):
        """He has gone away."""
        if self.who and self.who.avatar_id.decode() == eid:
            self.stop()

    def tick(self, now):
        """Ten times a second, for both of them: one of the two may be gone."""
        for one in (self, self.by and self.by.others.revive):
            if not one or not one.who:
                continue
            if one.who.strikes.deaths != one.death or not one.fits(one.who):
                one.stop()
            elif now >= one.until:
                one.done()

    def done(self):
        """The other one is back, where he lay. What he had in his hands is gone."""
        me, who = self.session, self.who
        self.stop()
        who.log(f"revive: {me.avatar.get('name')} has helped him")
        who.combat.stand_up(who.yaw)
        me.triumphs.happened("ReviveOther")

    def stop(self):
        me, who, self.who = self.session, self.who, None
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
