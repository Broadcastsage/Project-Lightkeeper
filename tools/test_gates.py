"""Run with python -I tools/test_gates.py. The course of a match of Shifting Gates: detectors, Prime Anomalies and events. Synthetic things only."""
import random
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
import gate  # noqa: E402, F401
import anomaly  # noqa: E402
import detectors  # noqa: E402
import surprises  # noqa: E402

START = 1000.0


def match(event=0):
    trove = Mock(event=event, sector="A", double=False, lesson=None, ends=START + 480.0, PLAY=480.0, FINAL=90.0, PIECE=1,
                 SECTORS={"A": 3, "B": 2, "C": 1})
    trove.things = {f"矿机-{sector}区域": ("key" + sector, {"Property": {"charid": "x"}}) for sector in "ABC"}
    trove.stands.return_value = [1, 2, 3]
    trove.make.side_effect = lambda name, **props: name
    trove.match.covers = {}
    trove.draw.side_effect = lambda what: random
    return trove


class Course(unittest.TestCase):
    def setUp(self):
        self.clock = patch("time.time", return_value=START)
        self.time = self.clock.start()
        self.addCleanup(self.clock.stop)
        spot = patch("missions.place", return_value=(0.0, 0.0, 0.0))
        spot.start()
        self.addCleanup(spot.stop)

    def detector(self, trove, seconds):
        one = detectors.Detector(trove)
        one.begin(START)
        found = []
        for second in seconds:
            self.time.return_value = START + second
            one.tick()
            if one.there:
                found.append(second)
        return one, found

    def test_detector_works_by_itself_once(self):
        trove = match()
        one, found = self.detector(trove, range(480))
        self.assertEqual((found[0], found[-1]), (75, 149))
        self.assertEqual([call.args[0] for call in trove.drop.call_args_list], [7] * 14)
        self.assertEqual(one.clocks, [])

    def test_all_three_have_a_clock(self):
        trove = match()
        one, _ = self.detector(trove, [75])
        self.assertEqual(one.clocks, ["keyA", "keyB", "keyC"])
        self.assertEqual({call.args[2]["endTime"] for call in trove.session.set_attr.call_args_list}, {START + 150.0})

    def test_detector_icons_follow_the_clocks(self):
        trove = match()
        trove.icon_of.side_effect = lambda key: "icon" + key[-1]
        one, _ = self.detector(trove, [74])
        trove.mark.assert_not_called()
        self.time.return_value = START + 75
        one.tick()
        marks = [("icon" + sector, True) for sector in "ABC"]
        self.assertEqual([call.args for call in trove.mark.call_args_list], marks)
        one.clear()
        trove.sector = "B"
        one.tick()
        self.assertIn("矿机-B区域", one.there)
        self.assertEqual(trove.mark.call_count, 3)
        self.time.return_value = START + 150
        one.tick()
        self.assertEqual([call.args for call in trove.mark.call_args_list], marks + [(key, False) for key, _ in marks])

    def test_late_player_gets_no_old_data(self):
        trove = match()
        self.detector(trove, [120, 121, 125])
        self.assertEqual(trove.drop.call_count, 1)

    def test_data_stream_has_some_in_the_last_part(self):
        _, found = self.detector(match(surprises.STREAM), range(480))
        self.assertIn(390, found)
        self.assertNotIn(300, found)

    def test_bosses_come_together(self):
        trove = match()
        with patch.object(anomaly, "Anomaly") as made:
            anomaly.Hunt(trove).begin()
        self.assertEqual([call.args[2] for call in made.call_args_list], [START + 210.0] * 2)
        self.assertEqual(made.call_args_list[0].args[1], "B")

    def boss(self, state, inside=False):
        one = object.__new__(anomaly.Anomaly)
        one.trove, one.session, one.sector, one.begins, one.key, one.picture = match(), Mock(), "B", START + 210.0, "key", "picture"
        one.session.enemies.groups = []
        one.state, one.inside, one.there, one.boss, one.trial, one.doors, one.exits = state, inside, [], None, None, {}, {}
        one.thing = {}
        return one

    def test_boss_nobody_fights_is_gone(self):
        one = self.boss(anomaly.ALIVE)
        self.time.return_value = START + 389.0
        one.tick()
        self.assertEqual(one.state, anomaly.ALIVE)
        self.time.return_value = START + 390.0
        one.tick()
        self.assertEqual(one.state, anomaly.GONE)
        one.session.set_attr.assert_called_once_with(one.trove.data, ["bossStatus", "key"], None)
        one.remove()
        one.session.set_attr.assert_called_once()

    def test_boss_stays_while_he_is_fought(self):
        one = self.boss(anomaly.FIGHT, inside=True)
        one.trove.near.return_value = True
        self.time.return_value = START + 400.0
        one.tick()
        self.assertEqual(one.state, anomaly.FIGHT)

    def test_one_event_that_stays(self):
        trove = match()
        one = surprises.Surprises(trove)
        with patch("random.choice", return_value=surprises.WEAPONS), patch.object(one, "arrive"):
            one.begin(START)
            self.assertEqual(one.plan, [(START + 6.0, surprises.WEAPONS)])
            for second in (5.0, 6.0, 470.0):
                self.time.return_value = START + second
                one.tick(second)
                self.assertEqual(one.kind, surprises.WEAPONS if second >= 6.0 else None)


if __name__ == "__main__":
    unittest.main()
