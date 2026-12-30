"""The storm of the last fight of Fulminator: rain, lightning in the cables, and the tower that opens and turns behind Vanok. The things are those of
the level script. When each of them does what, and the weather, are from a recording (docs/strikes.md)."""
import asyncio
import functools
import time

import courses
import missions

WEATHER, SIZE = "天气盒6", {"height": 50.0, "length": 70.0, "radius": 90.0}  # the WeatherVolume, which the script does not measure
TOWER, MODEL = "雷电塔2", "s3093"  # an AnimationEntity, and its BaseModel
CABLES = "电缆电流1", "电缆电流2", "电缆电流3", "电缆电流4"
RAIN, DRY = "Boss_Rain", "no_weather"  # what falls: Weather_weather of the player
SKY, CLEAR = "CubeEnv_boss_rain", "CubeEnv_boss_norain"  # the light: worldWeathers of the strike (WorldDataEntity)
BEGINS = ((0.0, "build"), (0.3, "clear"), (1.0, "weather", RAIN, SKY), (1.6, "light"), (2.0, "tower", "AnimationOpen"),
          (12.0, "tower", "AnimOpenState"), (15.0, "tower", "FastAnimationLoop"))  # seconds, and the method
MUSIC = "music_strike1", "play_strike1_section_13"  # when Vanok is dead
ENDS = ((0.0, "tower", "AnimationClosing"), (0.0, "dark"), (4.0, "weather", DRY, CLEAR), (4.0, "tower", "AnimCloseState"), (4.6, "calm"), (7.0, "lower"))


class Storm:
    def __init__(self, session, acts):
        self.session, self.acts, self.ended = session, acts, False
        self.keys = {thing["Edit"].get("editName"): key for key, thing in missions.script(session.dungeon).items()}
        self.play(BEGINS)

    def play(self, parts):
        for wait, what, *args in parts:
            asyncio.get_running_loop().call_later(wait, self.part, parts is ENDS, functools.partial(getattr(self, what), *args))

    def part(self, last, what):
        if self.session.acts is self.acts and self.acts.storm is self and last == self.ended:
            what()

    def end(self):
        """Vanok is dead."""
        if not self.ended:
            self.ended = True
            self.session.strikes.play(*MUSIC)
            self.play(ENDS)

    def over(self):
        """The player leaves: it does not rain on him any more."""
        self.ended = True
        self.session.set_props(self.session.avatar_id, {"Weather_weather": {}})

    # ---- the parts ----
    def set(self, name, state=None, **more):
        if name in self.keys:
            self.acts.set(self.keys[name], state, **more)

    def build(self):
        self.set(WEATHER, **SIZE)
        self.set(TOWER, charid=MODEL)

    def clear(self):
        self.session.set_props(self.session.avatar_id, {"Weather_weather": {}})
        if self.session.strikes.data in self.session.guids:
            self.session.set_props(self.session.strikes.data, {"worldWeathers": []})

    def weather(self, falls, sky):
        session, volume = self.session, self.acts.scene.get(self.keys.get(WEATHER))
        if volume in session.guids:
            session.set_attr(session.avatar_id, ["Weather_weather", volume.decode()], falls)
        if session.strikes.data in session.guids:
            session.list_append(session.strikes.data, "worldWeathers", {"name": sky, "immediately": 0, "enable": 1, "aoiLevel": 0})

    def calm(self):
        """The first of the two is over."""
        if self.session.strikes.data in self.session.guids:
            self.session.set_attr(self.session.strikes.data, ["worldWeathers", 0, "enable"], 0)

    def light(self):
        for name in CABLES:
            self.set(name)

    def dark(self):
        """No effect is left, those of the steps neither."""
        things = missions.script(self.session.dungeon)
        for key in [key for key in self.acts.scene if things[key]["Type"] == "SceneEffect"]:
            self.acts.set(key, courses.GONE)

    def tower(self, action):
        if self.acts.scene.get(self.keys.get(TOWER)) in self.session.guids:
            self.set(TOWER, {"beginTime": time.time(), "action": action})

    def lower(self):
        self.set(TOWER, courses.GONE)
