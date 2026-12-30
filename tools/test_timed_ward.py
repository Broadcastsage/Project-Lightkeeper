"""Timed shield transitions without a game client. Run with python -I tools/test_timed_ward.py."""
import os
import sys
from types import SimpleNamespace

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from simfight import check, done, session
import trials

player = session()
boss = SimpleNamespace(eid=b"B" * 16, prefab_id="test", immune=False)
fight = SimpleNamespace(session=player, trove=SimpleNamespace(place=None), boss=boss, name="欧哥")
updates = []
player.set_props = lambda eid, props: updates.append(props["protectedParts"]["all"])
player.full[boss.eid] = 100


def start():
    player.monsters[boss.eid] = 61
    return trials.KINDS[fight.name](fight)


trial = start()
trial.tick(1)
check("above threshold", boss.immune, False)
player.monsters[boss.eid] = 60
trial.tick(2)
check("at threshold", boss.immune, True)
trial.tick(5.99)
check("still protected", boss.immune, True)
trial.tick(6)
check("exact expiry", boss.immune, False)
player.monsters[boss.eid] = 10
trial.tick(20)
check("one pair of updates", updates == [1, 0], True)
trial = start()
player.monsters[boss.eid] = 40
trial.tick(22)
check("crossed threshold", boss.immune, True)
trial.finish()
trial.finish()
check("cleanup once", updates == [1, 0, 1, 0], True)
trial = start()
del player.monsters[boss.eid]
trial.tick(30)
check("no shield after removal", boss.immune, False)
done()
