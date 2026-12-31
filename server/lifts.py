"""Lifts of the quests (docs/quests.md), such as the big one of Gwynn's quest 210304. They move as those of the missions do (platforms.py).

The level script has the lifts, their stops and how long the whole way takes (MovingEnt). When one goes is in its logic, which we do not have. So
this is ours: from which step on it has to be at which stop, by the places of the steps. It goes when the player stands on it, and it comes back to a
stop where he waits."""
import math
import re

import courses
import missions
import platforms
import prologue
import steps

# quest -> [(the place, its level script, name of the lift there, {idx of a step: number of the stop where it has to be from then on})]
LIFTS = {
    20403: [(6023, "TristerSubQuest01B", "移动平台-电梯", {12: 1})],
    20434: [(602605, "JarenQuest02_2", "电梯", {501: 1}), *((602605, "JarenQuest02_2", f"08平台{number}", {401: 1}) for number in (11, 22, 33, 44, 55))],
    20702: [(604102, "FinnalaQuest01", "移动平台_04_1", {13: 1})],
    210302: [(3002, "GwynnSubQuest01", "电梯", {15: 1})],
    210304: [(603603, "GwynnSubQuest02", "电梯平台0-1", {8: 1, 21: 2})],
}
# quest -> (the place, its level script): the updrafts there throw the player up, 12 m and 67 m. There is no other way
UPDRAFTS, WINDS = {20436: (300603, "JarenQuest03_2")}, "^上升气流"
ALONE = "08平台"  # the platforms of 20434 come when the console is destroyed, whether he stands on them or not
PISTONS = {20436: (300603, "JarenQuest03_2"), 20712: (3006, "RossiQuest02")}
DESCENT = (20403, 12)
RIDES = {DESCENT, (210304, 8), (210304, 21)}  # steps that are over when the lift is there; the others say themselves where the player has to get
# The map has a floor of its own where this lift begins (mapparts.py). While it is there, the lift goes down without the player. The quest hides it in
# step 4 and shows it again in step 5; when the live game hid it for the ride is not known. Here it goes when he is on the lift, so that he always has something to stand on
FLOORS = {210304: "ElevatorCube"}
OFF = 3.0  # metres: he may have stepped off already when it stops
PANELS = {(210304, 7), (210304, 20)}  # steps that use something that stands on the lift


def lift(script, name):
    """(The entities of a level script, the key of the lift), or ({}, None)."""
    things = steps.level(script)
    key = next((key for key, thing in things.items() if thing["Type"] in missions.MOVING and thing["Edit"].get("editName") == name), None)
    return ({each: {**thing, "script": script} for each, thing in things.items()}, key) if key else ({}, None)


def stops(thing):
    """Where it stops, from the first to the last, and how many metres a second it goes (None: as the others)."""
    found = [tuple(missions.place(thing))]
    for each in thing.get("MovingEnt", {}).get("destPositions") or []:
        if math.dist(found[-1], each["Property"]["pos"]) > 1:  # most of them name the first one again
            found.append(tuple(each["Property"]["pos"]))
    time = thing.get("MovingEnt", {}).get("moveTotalTime")
    return found, sum(map(math.dist, found, found[1:])) / time if time else None


def cart(session, script, name, elapsed=0.0):
    """A cart in the camp or Glimmer Robbery. Join partway along its route without taking riders."""
    things = {key: {**thing, "script": script} for key, thing in steps.level(script).items()}
    for key, thing in things.items():
        if thing["Type"] != "MovingVehicleEntity" or thing["Edit"].get("editName") != name:
            continue
        points, speed = stops(thing)
        if not thing["Property"].get("charid") or not speed or len(points) < 2:
            return
        speed = min(speed, 12.0)
        distance = elapsed * speed
        while distance > 0:
            length = math.dist(*points[:2])
            if distance < length:
                points[0] = tuple(a + (b - a) * distance / length for a, b in zip(*points[:2]))
                break
            distance -= length
            points.pop(0)
            if len(points) < 2:
                return
        fleet = session.platforms
        vehicle = fleet.put(things, key, "cart", [points[0], points[-1]], len(fleet.all) + 1)
        vehicle.speed = speed
        return vehicle, points[1:], sum(map(math.dist, points, points[1:])) / vehicle.speed


def stop(goals, done, idx):
    """The number of the stop where it has to be. done: the steps that are over."""
    return max([number for step, number in goals.items() if step in done or step == idx], default=0)


def there(session, quest):
    """(The lift of the quest that is there or None, {idx: stop}) for each of them."""
    for _, script, name, goals in LIFTS.get(quest, []):
        key = lift(script, name)[1]
        yield next((platform for platform in session.platforms.all.values() if key and platform.key == key), None), goals


def place(quests, quest, done, idx):
    """A step begins in a place with lifts: they are there, and know where they have to go."""
    all_ = quests.session.platforms
    for (space, script, name, goals), (platform, _) in zip(LIFTS.get(quest, []), list(there(quests.session, quest))):
        things, key = lift(script, name)
        if quests.here() != space or not key:  # or no level script (runtime/levels)
            continue
        if not platform:
            points, speed = stops(things[key])
            platform = all_.put(things, key, missions.RIDE, points, len(all_.all) + 1, stop(goals, done, None))
            platform.speed, platform.alone = speed, name.startswith(ALONE)
        platform.goal = stop(goals, done, idx)
    if quest == 20434 and quests.here() == 602605 and idx in (601, 602, 603, 701, 702, 703):
        # At the mine overlook the arena rises. Keep it up for the boss and on re-entry.
        for number in range(1, 5):
            things, key = lift("JarenQuest02_2", f"10Boss平台{number}")
            if not key or any(platform.key == key for platform in all_.all.values()):
                continue
            points, speed = stops(things[key])
            if len(points) == 2:
                platform = all_.put(things, key, missions.RIDE, points, len(all_.all) + 1, 1 if idx == 601 else 0)
                platform.alone, platform.goal, platform.speed = True, 0, speed
    if quest in PISTONS and quests.here() == PISTONS[quest][0]:
        script = PISTONS[quest][1]
        things = {key: {**thing, "script": script} for key, thing in steps.level(script).items()}
        present = {platform.key for platform in all_.all.values()}
        for key, thing in things.items():
            if key in present or thing["Type"] not in missions.MOVING or not re.fullmatch("跳跳乐移动平台[123]", thing["Edit"].get("editName") or ""):
                continue
            points, speed = stops(thing)
            if len(points) >= 2:  # the third point is a rest position between the extremes
                piston = all_.put(things, key, missions.SWING, points[:2], len(all_.all) + 1)
                piston.speed = speed
                # The map describes the shaft. The player stands on the round disk at its foot.
                piston.radius = 5.0
                piston.middles = [(0.0, 0.0, 0.0)] * 2
                piston.middle = piston.middles[0]
    space, script = UPDRAFTS.get(quest, (None, None))
    if space and quests.here() == space and not all_.blows:
        things = {key: {**thing, "script": script} for key, thing in steps.level(script).items()}
        for key, thing in things.items():
            if thing["Type"] == missions.PAD and re.search(WINDS, thing["Edit"].get("editName") or ""):
                own = thing["Property"]
                all_.blows.append(quests.session.create_in_space(missions.PAD, {
                    **missions.ids(things, key), **{name: own[name] for name in prologue.PAD_KNOWS if name in own},
                    "Status_state": prologue.PAD_WORKS}, missions.place(thing)))


class Ride(steps.Step):
    """It is over when the lift has brought the player there."""
    def begin(self):
        self.lift, self.goals = next(iter(there(self.session, self.quest)))
        if not self.lift:
            super().begin()

    def tick(self, player, step):
        if self.lift and self.session.platforms.on is self.lift and self.quest in FLOORS:
            self.quests.parts.put(self.quest, FLOORS[self.quest], courses.HIDE)
        if not self.lift or self.session.position is None or self.session.combat.dead:
            return []
        goal = self.goals[self.param["idx"]]
        # The lower landing is reachable by dropping down or logging back in there.
        landed = ((self.quest, self.param["idx"]) == DESCENT and self.lift.to is None
                  and math.dist(self.session.position, self.lift.stops[goal]) < 6.0)
        if landed or (self.lift.to is None and self.lift.at == goal and self.lift.has(self.session.position, OFF)):
            self.lift = None
            self.later(0.1, self.done)  # not in the middle of the round of the enemies
        return []


class Panel(steps.Use):
    """The button is where the lift is; the level script only says where both are at the beginning."""
    def targets(self):
        platform = next(iter(there(self.session, self.quest)))[0]
        if not platform:
            return super().targets()
        moved = [b - a for a, b in zip(platform.stops[0], platform.stops[platform.at])]
        return {each: {**thing, "position": [a + b for a, b in zip(thing["position"], moved)]} for each, thing in super().targets().items()}


steps.OWN.update({**dict.fromkeys(RIDES, Ride), **dict.fromkeys(PANELS, Panel)})
