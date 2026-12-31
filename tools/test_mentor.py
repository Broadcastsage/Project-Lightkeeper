"""The Mentor Handbook (server/mentor.py) without the game: python -I tools/test_mentor.py [folder with the tables]"""
import os
import sys
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
from simfight import check as simcheck, done, session

import handbook
import mentor

if not handbook.chapters():
    sys.exit("HandBookChapterData is missing: run tools/gamedata.py again.")
LAST = max(handbook.chapters())


def check(name, got, want):
    if got != want:
        print(f"  {name}: {got!r}, not {want!r}")
    simcheck(name, got == want, True)


def player(level):
    who = session()
    who.avatar["handbook"] = {"level": level, "ready": [], "claimed": [], "score": 0}
    who.seen, who.order = who.mentor.props(), []

    def set_props(eid, props):
        who.seen.update(props)
        who.order.extend(props)
    who.set_props = set_props
    return who


new = player(LAST - 1)
check("a New Light", new.seen, {"Mentor_status": 1, "Mentor_effectFlag": 1, "Mentor_targetFinishCount": {}, "Mentor_graduationTime": 0, "Mentor_internshipTime": 0, "Mentor_promotionTime": 0})
check("his name card", new.mentor.fields(), {"chapterLevel": LAST - 1, "mentorStatus": 1, "mentorStatusTime": {}})
new.cs_Mentor__MentorQAFinished(None)
new.cs_Mentor__PromotionEffectFinish(None)
check("no answers before the last chapter", (new.mentor.state()["status"], new.order), (1, []))
check("one without the Handbook is at chapter 1", player(0).mentor.fields()["chapterLevel"], 1)

new.handbook.state()["level"] = LAST
new.mentor.chapter()
since = new.seen["Mentor_graduationTime"]
check("the last chapter: the client gets the time", since > 0 and new.order == ["Mentor_graduationTime"], True)
new.mentor.chapter()
check("once", new.order, ["Mentor_graduationTime"])

new.cs_Mentor__MentorQAFinished(None)
check("a Junior Mentor", (new.seen["Mentor_status"], new.seen["Mentor_effectFlag"], new.seen["Mentor_internshipTime"] > 0), (2, 0, True))
check("the status comes last", new.order[-1], "Mentor_status")
card = new.mentor.fields()
check("his new name card", (card["mentorStatus"], sorted(card["mentorStatusTime"])), (2, ["1", "2"]))
before = list(new.order)
new.cs_Mentor__MentorQAFinished(None)
check("the questions count once", new.order, before)
new.cs_Mentor__PromotionEffectFinish(None)
check("the promotion is shown once", (new.seen["Mentor_effectFlag"], new.mentor.props()["Mentor_effectFlag"]), (1, 1))
check("the next login", (new.mentor.props()["Mentor_status"], new.mentor.props()["Mentor_graduationTime"]), (2, since))

TARGET = next((int(t) for t, row in mentor.combat.table("MentorTargetData").items()
               if row["taskType"] == mentor.DAILY and row["group"] == mentor.CHANNEL), None)
if TARGET is None:
    sys.exit("MentorTargetData has no daily Mentor channel target. Run tools/gamedata.py again.")
sent = []
new.set_attr = lambda eid, path, value, oper=None: sent.append((path, value))
for _ in range(5):
    new.mentor.did(mentor.CHANNEL)
check("messages in the Mentor channel count, three at most", sent, [(["Mentor_targetFinishCount", TARGET], n) for n in (1, 2, 3)])
check("and are there at the next login", new.mentor.props()["Mentor_targetFinishCount"], {TARGET: 3})

rookie = player(LAST - 1)
eligible = {"mentorTutorial": {"mentorReward": "test"}}
check("a lone mentor is practice", mentor.tutorial([new.strikes], eligible), {})
check("two New Lights", mentor.tutorial([rookie.strikes, player(1).strikes], eligible), {})
pair = [new.strikes, rookie.strikes]
check("a course without Mentor settings", mentor.tutorial(pair, {}), {})
check("one eligible mixed team", mentor.tutorial(pair, eligible), {new.strikes: mentor.JUNIOR, rookie.strikes: mentor.NEW_LIGHT})
rookie.mentor.state()["status"] = -1
check("a former rookie cannot fill the New Light slot", mentor.tutorial(pair, eligible), {})

# Preserve old progress and cap each source separately across the daily reset.
new.mentor.state().pop("daily")
with patch.object(mentor.rewards, "today", return_value=40):
    new.mentor.props()
    new.mentor.did(mentor.CHANNEL)
    check("legacy counts cannot be claimed twice", new.mentor.state()["counts"][str(TARGET)], 3)
    for _ in range(4):
        new.mentor.did(mentor.TUTORIAL)
    check("independent daily limits", sum(new.mentor.state()["counts"].values()), 6)
with patch.object(mentor.rewards, "today", return_value=41):
    for _ in range(4):
        new.mentor.did(mentor.CHANNEL)
        new.mentor.did(mentor.TUTORIAL)
    check("another day adds to lifetime points", sum(new.mentor.state()["counts"].values()), 12)
    check("daily points alone are not certification", new.mentor.state()["status"], mentor.JUNIOR)
new.avatar["finished"] = {"2000501": 1, "1010101": 1, "1700101": 1, "1300201": 1}
new.mentor.promote()
check("a normal strike does not count for Heroic", new.mentor.state()["status"], mentor.JUNIOR)
new.avatar["finished"]["1300202"] = 1
new.quests.won_strike(1300202)
check("four activities including a playlist member", new.mentor.state()["status"], mentor.MENTOR)
check("the time reaches the client before the status", new.order[-3:], ["Mentor_promotionTime", "Mentor_effectFlag", "Mentor_status"])
before = list(new.order)
new.mentor.promote()
check("promotion once", new.order, before)
new.mentor.seen()
check("a Mentor at the next login", new.mentor.props()["Mentor_status"], mentor.MENTOR)
check("on the card too", new.mentor.fields()["mentorStatusTime"]["3"], new.seen["Mentor_promotionTime"])

old = player(LAST)
check("a save from before: the time of its next login", old.seen["Mentor_graduationTime"] > 0, True)
old.set_attr = None
old.mentor.did(mentor.CHANNEL)
check("those of a New Light do not", old.mentor.props()["Mentor_targetFinishCount"], {})
check("the card of the profile has the fields", {"chapterLevel", "mentorStatus", "mentorStatusTime"} <= old.playercard.fields().keys(), True)
done()
