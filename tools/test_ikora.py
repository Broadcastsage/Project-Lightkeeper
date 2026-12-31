"""The Phoenix guides in Conspiracy. Run python -I tools/test_ikora.py after Prepare."""
import math
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight  # noqa: E402
import courses  # noqa: E402
import ikora  # noqa: E402
import missions  # noqa: E402


@unittest.skipUnless(missions.script(ikora.MISSION), "Prepare Ikora_Quest03_AR first")
class Phoenix(unittest.TestCase):
    def test_runes(self):
        player = simfight.session()
        player.dungeon = ikora.MISSION
        player.remove_entity, player.set_props = Mock(), Mock()
        player.later = Mock()
        acts = courses.Acts(player)
        keys = set()
        for index, seconds in ((7, 18), (14, 9)):
            altar = ikora.story()[index]
            self.assertEqual(altar["hold"], seconds)
            player.create_in_space = Mock(side_effect=[b"a", b"b", b"c"])
            player.later.reset_mock()
            acts.step = altar
            acts.lay(altar)
            self.assertEqual(len(acts.things), 3)
            self.assertTrue(keys.isdisjoint(acts.breaks.values()))
            keys.update(acts.breaks.values())
            for call in player.create_in_space.call_args_list:
                kind, props, pos = call.args
                self.assertEqual(kind, "Destructible")
                self.assertTrue(props["Status_stateToLogicList"][0]["effectID"])
                self.assertLess(math.dist(pos, altar["at"]), 12)
            with patch("asyncio.get_running_loop"):
                for eid in list(acts.things):
                    player.later.assert_not_called()
                    self.assertTrue(acts.hit(eid, None))
                    self.assertFalse(acts.hit(eid, None))
            player.later.assert_called_once_with(1.0, player.step, player.held)

    def test_timer_leaves_no_targets(self):
        player = simfight.session()
        player.dungeon = ikora.MISSION
        player.create_in_space = Mock(side_effect=[b"a", b"b", b"c"])
        player.remove_entity = Mock()
        acts = courses.Acts(player)
        story = ikora.story()
        acts.lay(story[14])
        acts.lay(story[15])
        self.assertEqual(player.remove_entity.call_count, 3)
        self.assertFalse(acts.things or acts.spots or acts.breaks)

    def test_three_trails(self):
        player = simfight.session()
        player.dungeon = ikora.MISSION
        player.create_in_space = Mock(return_value=b"guide")
        player.remove_entity = Mock()
        player.guids = {b"guide": 7}
        acts = courses.Acts(player)
        story = ikora.story()
        for start in (1, 8, 15):
            (key, state), = story[start]["sets"]
            acts.set(key, state)
            kind, props, spot = player.create_in_space.call_args.args
            self.assertEqual((kind, props["unitCharID"]), ("OfflineDynamicTrack", "s5134"))
            path = props["groupSingleTrackList"]
            self.assertEqual(len(path), 4)
            self.assertLess(math.dist(spot, path[0]["pos"]), 0.01)
            for node, waypoint in zip(story[start:], path):
                self.assertLess(math.dist(node["at"], waypoint["pos"]), node["range"])
            self.assertEqual(story[start + 4]["sets"], [(key, courses.GONE)])
            acts.set(key, courses.GONE)
            self.assertNotIn(key, acts.scene)
        self.assertEqual(player.remove_entity.call_count, 3)


if __name__ == "__main__":
    unittest.main()
