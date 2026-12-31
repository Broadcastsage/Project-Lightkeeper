"""The Mentor Handbook (a page of the player's profile): from New Light to Mentor. docs/mentor.md.

The client's MentorComponent has the state as properties (Mentor_...), and the page takes the rest from the name card (playercard.py).
Saved in avatar["mentor"]: the status, since when he has had each one, and whether the client has shown the last promotion."""
import time

import combat
import gate
import handbook
import rewards

NEW_LIGHT, JUNIOR = 1, 2  # UConst.MentorType: ROOKIE, INTERNSHIP. 3 is a Mentor, 4 an Expert
MENTOR, NEEDED = 3, 12
DAILY, TEST = 0, 1  # UConst.MentorTaskType
TUTORIAL, FRIEND = 1, 3
CHANNEL = 4  # MentorTargetData.group, UConst.MentorDepartment: the Mentor channel. 1 Mentor mode, 2 drift bottles, 3 interactions
TIMES = {NEW_LIGHT: "graduationTime", JUNIOR: "internshipTime", MENTOR: "promotionTime"}


def tutorial(team, rules):
    """Local Mentor mode. Both roles must play together in an eligible activity."""
    if not rules.get("mentorTutorial"):
        return {}
    roles = {one: status for one in team if (status := one.session.avatar.get("mentor", {}).get("status", NEW_LIGHT)) in (NEW_LIGHT, JUNIOR, 3, 4)}
    if NEW_LIGHT in roles.values() and any(role != NEW_LIGHT for role in roles.values()):
        return roles
    return {}


class Mentor:
    """That of a session's player."""
    def __init__(self, session):
        self.session = session

    def state(self):
        return self.session.avatar.setdefault("mentor", {"status": NEW_LIGHT, "times": {}, "shown": 1})

    def graduated(self):
        """Whether he is at the last chapter of the Handbook: the client opens the questions then (MentorComponent.IsInternshipVerifiable)."""
        return bool(handbook.chapters()) and self.session.handbook.level() >= max(handbook.chapters())

    def grown(self):
        """The player may have come to the last chapter. Gives whether that is new."""
        times = self.state()["times"]
        if not self.graduated() or str(NEW_LIGHT) in times:
            return False
        times[str(NEW_LIGHT)] = int(time.time())
        gate.DB.save()
        return True

    def props(self):
        self.grown()
        self.promote(notify=False)
        state = self.state()
        if state["status"] == JUNIOR and state.get("counts") and "daily" not in state:
            state["daily"] = {"day": rewards.today(), "counts": dict(state["counts"])}
            gate.DB.save()
        return {"Mentor_status": state["status"], "Mentor_effectFlag": state["shown"],
                "Mentor_targetFinishCount": {int(target): count for target, count in state.get("counts", {}).items()},
                **{"Mentor_" + name: state["times"].get(str(status), 0) for status, name in TIMES.items()}}

    def fields(self):
        """For the name card."""
        state = self.state()
        return {"chapterLevel": max(1, self.session.handbook.level()), "mentorStatus": state["status"], "mentorStatusTime": dict(state["times"])}

    def tell(self, **props):
        self.session.set_props(self.session.avatar_id, {"Mentor_" + name: value for name, value in props.items()})

    def chapter(self):
        """The Handbook has gone on by a chapter."""
        if self.grown():
            self.tell(graduationTime=self.state()["times"][str(NEW_LIGHT)])

    def answered(self):
        """He has answered all questions. The client checks the answers. It reads the time when the status changes, so that goes first."""
        state = self.state()
        if state["status"] != NEW_LIGHT or not self.graduated():
            return
        state["times"][str(JUNIOR)] = int(time.time())
        state["status"], state["shown"] = JUNIOR, 0
        gate.DB.save()
        self.session.log("mentor: the player is a Junior Mentor")
        self.tell(internshipTime=state["times"][str(JUNIOR)], effectFlag=0)
        self.tell(status=JUNIOR)

    def promote(self, notify=True):
        """Junior Mentors need twelve daily points and a clear from each test group."""
        state = self.session.avatar.get("mentor", {})
        if state.get("status") != JUNIOR:
            return
        targets = combat.table("MentorTargetData")
        points = sum(state.get("counts", {}).get(key, 0) * row["score"] for key, row in targets.items() if row["taskType"] == DAILY)
        if points < NEEDED:
            return
        tests = [row["gameplayID"] for row in targets.values() if row["taskType"] == TEST]
        done = self.session.avatar.get("finished", {})
        rules = combat.table("ActivityRuleData")

        def passed(play):
            # The Heroic Strike test names a playlist. The result is saved against the selected course.
            return done.get(str(play)) or any(done.get(str(child)) for child in rules.get(str(play), {}).get("gamePlayList", ()))

        if len(tests) != 4 or not all(any(map(passed, choices)) for choices in tests):
            return
        when = state["times"][str(MENTOR)] = int(time.time())
        state.update(status=MENTOR, shown=0)
        gate.DB.save()
        if notify:
            self.tell(promotionTime=when, effectFlag=0)
            self.tell(status=MENTOR)

    def befriended(self, other):
        """Local New Light interaction. Accepting the same friendship again today gives no more credit."""
        if self.session.avatar.get("mentor", {}).get("status") == JUNIOR and other.avatar.get("mentor", {}).get("status", NEW_LIGHT) == NEW_LIGHT:
            self.did(FRIEND, str(other.avatar["roleid"]))

    def did(self, group, friend=None):
        """He has done something that a Daily Quest of a Junior Mentor counts."""
        state = self.state()
        if state["status"] != JUNIOR:
            return
        day = rewards.today()
        if state.get("daily", {}).get("day") != day:
            state["daily"] = {"day": day, "counts": {}}
        if friend and friend in state["daily"].get("friends", []):
            return
        daily = state["daily"]["counts"]
        for target, row in combat.table("MentorTargetData").items():
            if row.get("taskType") != DAILY or row.get("group") != group:
                continue
            used = daily.get(target, 0)
            if used < row["dailyLimit"]:
                if friend:
                    state["daily"].setdefault("friends", []).append(friend)
                daily[target] = used + 1
                count = state.setdefault("counts", {}).get(target, 0) + 1
                state["counts"][target] = count
                gate.DB.save()
                self.session.set_attr(self.session.avatar_id, ["Mentor_targetFinishCount", int(target)], count)
                self.promote()

    def taught(self, status, rules):
        """One shared victory. The mentor's extra reward belongs in the activity chest."""
        state = self.state()
        state["tutorials"] = state.get("tutorials", 0) + 1
        if 120159 in self.session.handbook.told:
            self.session.handbook.check()
        gate.DB.save()
        if status != NEW_LIGHT:
            self.did(TUTORIAL)
            return rules["mentorTutorial"].get("mentorReward")

    def seen(self):
        """The client has shown the promotion."""
        if not self.state()["shown"]:
            self.state()["shown"] = 1
            gate.DB.save()
            self.tell(effectFlag=1)


class Handlers:
    """The client's calls, for GateSession."""
    def cs_Mentor__MentorQAFinished(self, eid, *rest):
        self.mentor.answered()

    def cs_Mentor__PromotionEffectFinish(self, eid, *rest):
        self.mentor.seen()
