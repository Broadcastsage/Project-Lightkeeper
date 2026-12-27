"""The mission in the fourth quest of Ikora, "Conspiracy" (20805, dungeon 604201), as it was recorded (docs/quests.md): her Phoenix leads the
player over stones above the void, and on tomb ships, to three altars. At each he fights and then looks at the runes.

The places are those of the client's level script `Ikora_Quest03_AR`, by name; who comes is in seen.py. A step has what prologue.Prologue knows,
and "lines" (seconds, DialogData) and "tune" (a piece of its music)."""
import math

import missions
import seen

MISSION = 604201
TEXT = "TID_ETS_Ikora_Quest03_AR_NOD.{}.Data.nodeDesc"
TITLE = "TID_ReusableTerms_O"
PHOENIX, FOLLOW, LEAP, FIGHT, RUNES, NEXT, SHIP, SECOND, MORE, WAIT, LAST, THIRD, FINAL, BARRIER, TALK = (TEXT.format(node) for node in (
    "roBgYxCLnSX6YCcJZPSTcS", "mbJzbeuoqd88uTWhMFk4XC", "FSo4xS3s7oaUvgR9S4gFE4", "FMaecBWnTEwA9g6xMWCTgH", "R5EKgHZGDPb7WTHyuSUyBQ",
    "jyPKE3fsNvViJXZcG5Vjp2", "EHy8mqVkjGzJPEcgyFMhSb", "ShbAezJhD2SYN4eLNSBvWS", "cNtvUSmeq6fGkVMsKnv5h9", "qJG4uwG5k4GvdagSMboJyg",
    "A4FpX6zLKZjGZJtWjNfb6d", "NZYxSVwamYKUUGShJHRs2M", "HjUuXLznwkRddVmpJmiYnL", "82Zfm5RcNWcyhAN6sakpuQ", "dmbDetFVucSqXqQZZjwSJC"))
LINE, MUSIC = "side_char_Ikora_quest03_{:02}", ("music_ikora", "play_ikora_quest03_section{:02}")
DEEP = 25.0  # so far below the lower end of a stretch he has fallen


def story():
    """For missions.plan: the steps of prologue.Prologue. How near he has to come and how long he looks at the runes is ours."""
    things = missions.script(MISSION)
    by = {thing["Edit"].get("editName"): thing for thing in things.values()}
    if not by:
        return []

    def spot(name):
        return tuple(missions.place(by[name]))

    def back(name):
        return spot(name), math.radians(missions.turn(things, by[name]))

    def way(text, to, near=8, since=None, **more):
        low = min(spot(to)[1], spot(since)[1] if since else math.inf)
        return {"quest": TITLE, "go": text, "at": spot(to), "range": near, "floor": low - DEEP, **({"back": back(since)} if since else {}), **more}

    def fight(text, *groups, **more):
        keys = {name: key for key, thing in things.items() if (name := thing["Edit"].get("editName")) in groups}
        return {"fight": text, "enemies": [enemy for name in groups for enemy in missions.stand(
            seen.crew(keys[name]), spot(name), missions.turn(things, by[name]))], **more}

    def stay(text, at, seconds, *lines, **more):
        return {"hold": seconds, "text": text, "at": spot(at), "waves": [], "lines": lines, **more}
    return [
        way(PHOENIX, "[R]初见", 6, "出生点 1017", lines=[(0.5, 28), (6.8, 8)], tune=2),
        way(FOLLOW, "[R]凤凰1", 8, "复活-0", lines=[(0.3, 9)]),
        way(LEAP, "复活-1", 9, lines=[(0.5, 11), (3.5, 12)]),  # over the edge: from here he leaps from stone to stone
        way(LEAP, "复活-2", 9, "复活-1"),
        way(LEAP, "复活-3", 9, "复活-2"),
        fight(FIGHT, "战斗2-巫师", "战斗2-补充怪", "战斗2-补充怪1", "战斗2-补充怪2", back=back("复活-3"), tune=3),
        way(RUNES, "[I]调查祭坛1", 4),
        stay(RUNES, "[I]调查祭坛1", 18, (0.3, 13)),
        way(NEXT, "复活-4", 8, lines=[(0.3, 15), (4.5, 16)]),
        way(NEXT, "复活-5", 7, "复活-4", lines=[(0.5, 25)]),
        way(SHIP, "复活-6", 9, "复活-5"),
        way(SHIP, "复活-7", 9, "复活-6", lines=[(0.5, 26)]),
        fight(SECOND, "战斗4-巫师R", "战斗4-巫师L", "战斗4-补充怪", "战斗4-补充怪1", "战斗4-补充怪2", back=back("复活-7")),
        way(MORE, "祭坛2-屏障-不可摧毁", 6, lines=[(0.3, 27)]),
        stay(WAIT, "祭坛2-屏障-不可摧毁", 9, (2.6, 18), (3.0, 19)),
        way(LAST, "复活-8", 8, tune=4),
        way(LAST, "复活-9", 8, "复活-8"),
        way(LAST, "复活-10", 8, "复活-9"),
        way(LAST, "复活-11", 9, "复活-10", lines=[(0.5, 20)]),
        fight(THIRD, "战斗5-补充怪", "战斗5-补充怪1", "战斗5-自爆L", "战斗5-自爆R", back=back("复活-11")),
        fight(THIRD, "战斗5-后侧", "战斗5-自爆L1", "战斗5-自爆R1"),
        fight(THIRD, "战斗5-自爆L2", "战斗5-自爆R2"),
        way(FINAL, "[R]目标点指引", 5, lines=[(0.5, 21)]),
        stay(BARRIER, "[R]目标点指引", 8, (1.6, 29), (2.7, 22)),
        stay(TALK, "[R]目标点指引", 30, (0.3, 23), tune=5)]


missions.WRITTEN[MISSION] = story


def show(session, step):
    """What such a step has besides what the stories of the missions know."""
    for wait, line in step.get("lines", ()):
        session.later(wait, session.step, lambda line=line: session.say(LINE.format(line)))
    if "tune" in step:
        bank, piece = MUSIC
        session.entity_call("Audio.PlayAudioByBank", bank, piece.format(step["tune"]), [], False, session.spaceno, eid=session.avatar_id)
