"""Exercise the teaching gate and both control rooms in a prepared copy of The Menace Above."""
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import menace


class Passcode(unittest.TestCase):
    def test_rooms(self):
        steps = [step for step in menace.story(200201) if "code" in step]
        self.assertEqual(len(steps), 3)
        for index, step in enumerate(steps):
            with self.subTest(room=index):
                host, guest, dead = [simfight.session() for _ in range(3)]
                host.crew.guests = [guest, dead]
                for player in (host, guest, dead):
                    player.combat.fall = Mock()
                    player.position, player.arrived = (1, 2, 3), True
                dead.combat.dead = True
                host.back, host.dungeon = step["back"], 200201
                host.end_node, host.start_node, host.entity_call = Mock(), Mock(), Mock()
                host.later, host.set_props = Mock(), Mock()
                host.create_in_space = Mock(side_effect=[str(i).encode() for i in range(10)])
                host.acts.begin(step)
                code = host.acts.code
                first, last = code.right
                wrong = next(iter(code.terminals.keys() - code.right))
                self.assertFalse(code.use(first))
                self.assertFalse(code.use(first))
                self.assertFalse(code.use(b"unrelated"))
                host.combat.fall.assert_not_called()
                self.assertFalse(code.use(wrong))
                self.assertFalse(code.use(wrong))
                self.assertTrue(code.use(last))
                self.assertFalse(code.use(wrong))
                dead.combat.fall.assert_not_called()
                for player in (host, guest):
                    if index:
                        player.combat.fall.assert_called_once_with(*host.back)
                    else:
                        player.combat.fall.assert_not_called()


if __name__ == "__main__":
    unittest.main()
