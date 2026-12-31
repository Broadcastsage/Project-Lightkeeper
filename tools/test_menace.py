"""Exercise the teaching gate and both control rooms in a prepared copy of The Menace Above."""
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import menace


class Passcode(unittest.TestCase):
    def test_lift(self):
        host, timers = simfight.session(), []
        host.dungeon = 200201
        host.set_props, host.call = Mock(), Mock()
        host.guids[b"lift"] = 1
        steps = menace.story(host.dungeon)
        ride, courses = steps[-2], menace.courses
        key = ride["moves"][0][0]
        host.acts.scene[key] = b"lift"
        loop = Mock()
        loop.call_later.side_effect = lambda wait, callback: timers.append(callback)
        with patch.object(courses.asyncio, "get_running_loop", return_value=loop), patch.object(courses.time, "monotonic", side_effect=[0, 0, 10, 20]):
            host.acts.move(key)
            self.assertEqual(host.set_props.call_args.args[1]["MovingEnt_state"], courses.MOVES)
            timers.pop()()
            self.assertEqual(host.call.call_count, 2)
            timers.pop()()
            self.assertFalse(timers)
            self.assertEqual(host.set_props.call_args.args[1]["MovingEnt_state"], courses.STANDS)

    def test_partial_code_expires(self):
        host = simfight.session()
        host.dungeon = 200201
        host.later, host.set_props, host.set_attr = Mock(), Mock(), Mock()
        host.create_in_space = Mock(side_effect=[str(i).encode() for i in range(10)])
        step = next(step for step in menace.story(host.dungeon) if step.get("lethal"))
        host.acts.begin(step)
        code = host.acts.code
        first, last = code.right
        code.use(first)
        wait, _, expire = host.later.call_args.args
        self.assertEqual(wait, host.set_attr.call_args.args[2]["startDataJs"]["timeLimit"])
        self.assertGreater(wait, 0)
        expire()
        self.assertEqual(code.right, {first, last})
        self.assertFalse(code.taken)
        self.assertIsNone(host.set_attr.call_args.args[2])
        self.assertFalse(code.use(last))
        again = host.later.call_args.args[-1]
        expire()
        self.assertEqual(code.right, {first})
        self.assertTrue(code.use(first))
        again()
        self.assertFalse(code.right)
        self.assertIsNone(code.timer)

    def test_rooms(self):
        steps = [step for step in menace.story(200201) if "code" in step]
        self.assertEqual(len(steps), 7)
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
                self.assertEqual(code.timer is not None, bool(index))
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
