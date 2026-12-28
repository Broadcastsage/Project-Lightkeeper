"""Lifts of the quests (docs/quests.md): the big one of Gwynn's quest 210304. They move as those of the missions do (platforms.py).

The level script has the lift, its stops and how long the whole way takes (MovingEnt). When it goes is in its logic, which we do not have. So this is
ours: a step of the quest that waits for it names the stop, it goes when the player stands on it, and it comes back to a stop where he waits."""
import math

import missions
import platforms
import steps

# quest -> (the place, its level script, name of the lift there, {idx of the step that waits for it: number of the stop where it goes})
LIFTS = {210304: (603603, "GwynnSubQuest02", "电梯平台0-1", {8: 1, 21: 2})}
PANELS = {(210304, 7), (210304, 20)}  # steps that use something that stands on the lift


def lift(quest):
    """(The entities of its level script, the key of the lift), or ({}, None)."""
    _, script, name, _ = LIFTS[quest]
    things = steps.level(script)
    key = next((key for key, thing in things.items() if thing["Edit"].get("editName") == name and thing.get("MovingEnt", {}).get("destPositions")), None)
    return ({each: {**thing, "script": script} for each, thing in things.items()}, key) if key else ({}, None)


def stops(thing):
    """Where it stops, from the first to the last, and how many metres a second it goes."""
    found = [tuple(each["Property"]["pos"]) for each in thing["MovingEnt"]["destPositions"]]
    return found, sum(map(math.dist, found, found[1:])) / (thing["MovingEnt"].get("moveTotalTime") or platforms.LONGEST)


def stop(quest, done, idx):
    """The number of the stop where it has to be: that of the last step that waited for it. done: the steps that are over."""
    return max([number for step, number in LIFTS[quest][3].items() if step in done or step == idx], default=0)


def place(quests, quest, done, idx):
    """A step begins in a place with a lift: the lift is there, and knows where it has to go."""
    if quest not in LIFTS or quests.here() != LIFTS[quest][0]:
        return
    all_, (things, key) = quests.session.platforms, lift(quest)
    if not key:  # no level script (runtime/levels)
        return
    there = next((platform for platform in all_.all.values() if platform.key == key), None)
    if not there:
        points, speed = stops(things[key])
        there = all_.put(things, key, missions.RIDE, points, len(all_.all) + 1, stop(quest, done, None))
        there.speed = speed
    there.goal = stop(quest, done, idx)


class Ride(steps.Step):
    """It is over when the lift has brought the player there."""
    def begin(self):
        key = lift(self.quest)[1]
        self.lift = next((platform for platform in self.session.platforms.all.values() if key and platform.key == key), None)
        if not self.lift:
            super().begin()

    def tick(self, player, step):
        if self.lift and self.lift.to is None and self.lift.at == LIFTS[self.quest][3][self.param["idx"]] and (
                abs(self.session.position[1] - self.lift.pos[1]) < platforms.NEAR):
            self.lift = None
            self.later(0.1, self.done)  # not in the middle of the round of the enemies
        return []


class Panel(steps.Use):
    """The button is where the lift is; the level script only says where both are at the beginning."""
    def targets(self):
        things, key = lift(self.quest)
        there = next((platform for platform in self.session.platforms.all.values() if key and platform.key == key), None)
        if not there:
            return super().targets()
        moved = [b - a for a, b in zip(there.stops[0], there.stops[there.at])]
        return {each: {**thing, "position": [a + b for a, b in zip(thing["position"], moved)]} for each, thing in super().targets().items()}


steps.OWN.update({**{(quest, idx): Ride for quest, (*_, waits) in LIFTS.items() for idx in waits}, **dict.fromkeys(PANELS, Panel)})
