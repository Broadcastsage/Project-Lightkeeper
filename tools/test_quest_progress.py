"""Run the first success path of the prepared quests outside test_exploration.py.
python -I tools/test_quest_progress.py

Each quest starts independently. Simulate movement, dialogue, mission wins, character
requirements, kills and client reports. This tests server transitions, not availability
in a normal save, UI navigation, branch choices, loot or actual combat.
"""
import itertools
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import simfight
import batteries
import braziers
import efrideet
import exploration
import gate
import hacking
import holds
import lifts
import pictures
import quests
import rides
import sequences
import steps
import trackers
import walkers
import wounded


class Progress(unittest.TestCase):
    def test_paths(self):
        area = exploration.offers()
        tasks = [int(k) for k, row in gate.game_table("TaskData").items() if isinstance(row, dict)
                 and (row.get("Formal") == 1 or int(k) in quests.UNRELEASED) and int(k) not in area and quests.script(int(k))]
        if not tasks or not area:
            self.skipTest("Prepare quest tables and levels first.")
        self.addCleanup(simfight.clock.__setitem__, 0, simfight.clock[0])
        for task in sorted(tasks):
            with self.subTest(task=task), patch.object(steps.Step, "later"), patch("asyncio.get_running_loop"):
                self.play(task)
        print(f"Exercised {len(tasks)} quest paths")

    def play(self, task):
        player = simfight.session()
        story = player.quests
        spaces, dungeons = gate.game_table("SpaceData"), gate.game_table("DungeonData")
        serial = itertools.count()
        player.create_in_space = lambda *args, **kwargs: str(next(serial)).encode()
        for name in ("remove_entity", "entity_call", "set_attr", "set_props", "later", "log"):
            setattr(player, name, Mock())
        player.rewards.give = player.handbook.check = story.look = Mock()
        player.arrived = player.settled = True
        player.teleport = lambda pos, yaw: setattr(player, "position", pos)
        story.loading = lambda: False
        story.bring = lambda *args: False
        story.newbie = lambda param: param["num"]

        def arrive(space, position=None, yaw=0):
            player.dungeon = space if str(space) in dungeons else None
            player.spaceno = dungeons[str(space)]["spaceno"] if player.dungeon else space
            player.scripts = spaces.get(str(player.spaceno), {}).get("serverSpaceTaskOppositePhaseEvents", [])
            if position:
                player.teleport(position, yaw)
            if str(task) in story.active():
                story.start(task)

        story.go = arrive
        arrive((quests.script(task)["TaskData"]["task_spacenos"] or [100101])[0])
        story.accept(task)
        for _ in range(120):
            if str(task) in story.finished():
                self.assertNotIn(str(task), story.active())
                self.assertNotIn(task, story.work)
                return
            node = story.node(task)
            key = story.active()[str(task)]["node"]
            param, kind, work = node["Param"], node["Type"], story.work.get(task)
            player.position = steps.spot(param) or player.position
            if kind != "TaskTeleport" and not story.there(task):
                arrive(story.place(task), player.position)
            elif kind == "TaskTalk":
                dialog = quests.dialog_of(param)
                story.begin(dialog, task, key, player.avatar_id)
                story.talked(dialog)
            elif kind == "TaskTeleport" or isinstance(work, walkers.Guide) and not isinstance(work, efrideet.Light):
                story.reported(task, key)
            elif isinstance(work, steps.Call):
                story.heard(work.name)
            elif isinstance(work, steps.Film):
                story.film_over(work.name)
            elif isinstance(work, (steps.Mission, steps.Group)):
                self.win(story, task, work)
            elif isinstance(work, steps.Use):
                self.assertTrue(work.things, (task, param.get("idx"), "missing interaction"))
                eid = next(iter(work.things))
                choice = quests.TASK_CHOICE if eid in story.people or eid in story.standing else steps.INTERACT
                story.use(eid, work.param.get("interactID") or choice)
            elif isinstance(work, steps.Fight):
                self.fight(player, work)
            elif isinstance(work, batteries.Carry):
                work.used(work.core)
                self.assertTrue(work.own)
                work.used(work.machine)
            elif kind in quests.BY_CLIENT:
                story.reported(task, key)
            elif work:
                self.signal(player, work)
            else:
                self.fail((task, param.get("idx"), kind))
        self.fail((task, param.get("idx"), kind, "did not finish"))

    def win(self, story, task, work):
        param = work.param
        if isinstance(work, steps.Group):
            param = next((n["Param"] for n in story.children(task) if story.playable(n["Param"])), None)
            if not param:
                return work.wait()
        if story.dungeon_of(param):
            story.won(quests.rules(param)["dungeonList"][-1])
            story.over = False
            if str(task) in story.active():
                story.start(task)
        else:
            self.assertTrue(story.playable(param))
            story.won_strike(story.realm_run(param) or quests.activity(param))

    def fight(self, player, work):
        targets = list(getattr(work, "targets", {}))
        if isinstance(work, sequences.Order):
            targets.sort(key=lambda eid: work.right.index(work.targets[eid]))
        for eid in targets:
            work.hit(eid)
        if isinstance(work, braziers.Braziers):
            self.assertFalse(work.targets)
            work.later.assert_called_with(braziers.DISSOLVES, work.opened)
            work.opened()
        for _ in range(70):
            for eid in work.here:
                player.monsters[eid] = 0
            work.later.reset_mock()
            work.look()
            if isinstance(work, batteries.Keys):
                for eid in list(work.cores):
                    work.used(eid)
                    work.used(work.machine)
            if work.later.call_args and work.later.call_args.args[-1] == work.end:
                work.end()
                return
        self.fail((work.quest, work.param.get("idx"), "fight did not end"))

    def signal(self, player, work):
        if isinstance(work, rides.Ride):
            for pos, _ in work.points:
                player.position = pos
                work.look()
        elif isinstance(work, trackers.Follow) and hasattr(work, "guide"):
            player.cs_FinishCurveMotionPath(work.guide)
        elif isinstance(work, steps.Wound):
            player.monsters[work.eid] = 0
            work.look()
            work.later.assert_called_with(1.0, work.goes)
            work.goes()
        elif isinstance(work, holds.Hold):
            player.position = work.point.spot
            work.look()
            simfight.clock[0] += work.seconds + 1
            work.look()
        elif isinstance(work, hacking.Hack):
            work.used(work.terminal)
            for part in work.parts:
                work.complete(work.terminal.decode(), *part)
        elif isinstance(work, (braziers.Portal, efrideet.Light)):
            work.used(next(iter(work.things)))
        elif isinstance(work, efrideet.Gallery):
            for eid in list(work.targets):
                work.hit(eid)
            self.assertTrue(work.waits)
            work.later.call_args.args[-1]()
        elif isinstance(work, efrideet.Arcade):
            work.played()
        elif isinstance(work, lifts.Ride) and work.lift:
            lift = work.lift
            lift.to, lift.at = None, work.goals[work.param["idx"]]
            lift.pos = lift.stops[lift.at]
            player.position = [a + b for a, b in zip(lift.pos, lift.middle)]
            work.tick(player.position, 0.1)
            self.assertIsNone(work.lift)
            work.later.assert_called_with(0.1, work.done)
            work.done()
        elif isinstance(work, walkers.Walk) and work.walker:
            player.position = work.end
            work.arrived()
        elif isinstance(work, walkers.Pursuit):
            work.tick(player.position, 0.1)
            self.assertTrue(work.there)
            work.done()
        elif isinstance(work, (trackers.Footsteps, braziers.Icefield, trackers.Rumours)):
            player.position = work.marks[0] if isinstance(work, trackers.Rumours) else work.mark
            work.wait()
        elif isinstance(work, wounded.Heal):
            for pos in list(work.left.values()):
                player.position = pos
                work.helped()
            self.assertFalse(work.left)
            work.later.assert_called_with(wounded.SOON, work.done)
            work.done()
        elif isinstance(work, efrideet.Paint):
            for _ in range(work.THROWS):
                work.painted(player.position)
        elif isinstance(work, pictures.Look):
            work.solve(work.picture)
            work.later.assert_called_with(pictures.SHOWN, work.done)
            work.done()
        elif type(work) is steps.Step or isinstance(work, (walkers.Walk, trackers.Follow, lifts.Ride)):
            work.wait()
        else:
            self.fail((work.quest, work.param.get("idx"), type(work).__name__))


if __name__ == "__main__":
    unittest.main()
