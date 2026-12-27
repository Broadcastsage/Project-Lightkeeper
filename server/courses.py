"""Missions that somebody has recorded or filmed: ikora.py from a recording, rescue.py from a video (docs/missions.md). Each has a list of steps
of its own, which prologue.Prologue runs. Besides what that knows, a step can have:

  lines   what one hears: (after how many seconds, DialogData key)
  chat    a conversation that fills the screen (DialogData key); goes on when it is over
  people  characters of the level script (Npc) who stand there from here on, instead of those before: Script.people. They do not fight
  tune    a piece of music: (bank, piece)
  around  enemies that are there while he goes somewhere. He need not kill them
  shows   enemies whom nothing hurts. They are gone with the step
  stands  the same, but they do nothing: they see nobody
  levels  parts of the map that the client keeps hidden until it is told to show them. That takes it some seconds: so name them a step
          before he goes there
  starts  the share of its health that the first enemy of a fight begins with
  until   a fight that is over when the first enemy has only this share left: he flees
  wards   (share, enemies, DialogData key or None): when the first one has no more than this, others come, and nothing hurts him until
          they are dead. With a share of 1 they are there from the start
  cries   (share, DialogData key): what one hears then"""
import math
import time

import gate
import missions
import seen

SHOW = 2  # UConst.SceneLevelShowType
FLAGS = ("playSoundEffect", "is3DSoundEffect", "forceNotHLOD", "customSoundEffectType", "delayHide", "onlyPhysic", "selfIsTransitionLevel",
         "coverMaterialCategory", "needVexWarning")
DEEP = 25.0  # so far below the lower end of a stretch he has fallen


class Script:
    """Makes the steps, from the names in the level script of a mission."""
    def __init__(self, mission, title):
        self.things, self.title = missions.script(mission), title
        self.by = {thing["Edit"].get("editName"): thing for thing in self.things.values()}
        self.keys = {name: key for key, thing in self.things.items() if (name := thing["Edit"].get("editName"))}

    def spot(self, name):
        return tuple(missions.place(self.by[name])) if isinstance(name, str) else name

    def back(self, name):
        return self.spot(name), math.radians(missions.turn(self.things, self.by[name]))

    def way(self, text, to, near=8, since=None, **more):
        """He goes to a place. since: where he comes back after a fall."""
        low = min(self.spot(to)[1], self.spot(since)[1] if since else math.inf)
        return {"quest": self.title, "go": text, "at": self.spot(to), "range": near, "floor": low - DEEP,
                **({"back": self.back(since)} if since else {}), **more}

    def group(self, name, *kinds):
        """Those who stand at a place: these, or who was seen there."""
        kinds = kinds or seen.crew(self.keys[name]) or [self.by[name]["PrefabID"]]
        return missions.stand(kinds, self.spot(name), missions.turn(self.things, self.by[name]))

    def fight(self, text, *groups, **more):
        """groups: names, or (name, kind, kind, ...)."""
        return {"quest": self.title, "fight": text, "enemies": [enemy for group in groups for enemy in self.group(
            *(group if isinstance(group, tuple) else (group,)))], **more}

    def people(self, script, *names):
        """names: of characters, or (name, place) for one who is somewhere else by now."""
        found = []
        for name in names:
            name, spot = name if isinstance(name, tuple) else (name, name)
            if name in self.by:
                found.append({"prefabID": self.by[name]["PrefabID"], "etsName": script, "entityKey": self.keys[name], "mapDataID": "",
                              "position": self.spot(spot), "yaw": missions.turn(self.things, self.by[name])})
        return found

    def stay(self, text, at, seconds, *lines, **more):
        return {"quest": self.title, "hold": seconds, "text": text, "at": self.spot(at), "waves": [], "lines": lines, **more}


class Acts:
    """What such a step has besides what the stories of the missions know, for a session's player."""
    def __init__(self, session):
        self.session, self.step, self.wards, self.cries, self.guards = session, {}, [], [], set()
        self.here = []  # the characters
        self.left = None  # who has fled
        self.data = None  # the entity that says which parts of the map are there

    def begin(self, step):
        session, before, self.step, self.guards = self.session, self.step, step, set()
        if "chat" in before and session.spoken == before["chat"]:  # it took too long
            session.hush()
        if self.left in session.monsters:
            session.remove_entity(self.left)
        self.left = None
        self.wards, self.cries = list(step.get("wards", ())), list(step.get("cries", ()))
        for wait, line in step.get("lines", ()):
            session.later(wait, session.step, lambda line=line: session.say(line))
        if "chat" in step:
            session.hush()
            session.say(step["chat"])
        if "people" in step:
            for eid in self.here:
                if eid in session.guids:
                    session.remove_entity(eid)
            self.here = [eid for npc in step["people"] if (eid := session.create_character(npc, True))]
        if self.data is None and any("levels" in step for step in session.story):  # long before the first part: else it stays hidden
            self.data = session.create_in_space("DungeonDataEntity", {"dungeonNo": session.dungeon}, session.position)
        self.show(step.get("levels", ()))
        if "around" in step:
            session.reinforce(step["around"])
        for what in {"shows", "stands"} & step.keys():
            before = set(session.helpers)
            session.reinforce(step[what])
            for monster in set(session.helpers) - before:
                enemy = session.enemies.find(monster)
                session.strikes.protect(enemy, True)
                enemy.led = what == "stands"
        if "tune" in step:
            session.entity_call("Audio.PlayAudioByBank", *step["tune"], [], False, session.spaceno, eid=session.avatar_id)
        if "starts" in step and session.fight:
            boss = session.fight[0]
            session.monsters[boss] = step["starts"] * session.full[boss]
            session.set_props(boss, {"hp": session.monsters[boss]})
        if session.fight and self.wards and self.wards[0][0] >= 1:
            self.guard()

    def show(self, levels):
        """The live server did this for the stones of Ikora's mission. Most fields are about how a part appears: with 0 it is simply there."""
        for name in levels:
            self.session.set_attr(self.data, ["SceneLevelVisibleData", name], {
                **dict.fromkeys(("materialAdditionalTime", "vexWarningTime", "delayTime"), 0.0), **dict.fromkeys(FLAGS, 0),
                "startHideTime": time.time(), "state": SHOW, "soundEffectPosition": [0.0, 0.0, 0.0], "afterPerformRealLevelName": "",
                "transitionalPerformLevelName": ""}, gate.PROP_AMAP)

    def guard(self):
        """Others come, and protect him."""
        _, others, line = self.wards.pop(0)
        self.session.strikes.protect(self.session.enemies.find(self.session.fight[0]), True)
        before = set(self.session.helpers)
        self.session.reinforce(others)
        self.guards = set(self.session.helpers) - before
        if line:
            self.session.say(line)

    def hurt(self, monster, hp):
        """The first enemy of a fight has only so much health left. Returns how much he keeps."""
        session = self.session
        if monster not in session.fight[:1] or not self.step.keys() & {"until", "wards", "cries"}:
            return hp
        full = session.full[monster]
        while self.cries and hp <= self.cries[0][0] * full:
            session.say(self.cries.pop(0)[1])
        if self.wards and hp <= self.wards[0][0] * full:
            hp = self.wards[0][0] * full
            self.guard()
        elif "until" in self.step and hp <= self.step["until"] * full:
            hp = self.step["until"] * full
            session.strikes.protect(session.enemies.find(monster), True)
            self.left = monster
            session.later(1.5, session.step, session.held)
        return hp

    def gone(self, monster):
        """An enemy is dead."""
        if monster in self.guards:
            self.guards.discard(monster)
            if not self.guards and self.session.fight:
                self.session.strikes.protect(self.session.enemies.find(self.session.fight[0]), False)
