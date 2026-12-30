"""Season menu calls without game files. Run python -I tools/test_season_events.py."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
import gate
import season


class Events(unittest.TestCase):
    def setUp(self):
        self.s = season.Handlers()
        self.s.avatar, self.s.avatar_id = {}, b"me"
        self.s.list_append, self.s.set_attr = Mock(), Mock()
        self.s.season = season.Season(self.s)
        self.db = self.enterContext(patch.object(gate, "DB"))
        self.enterContext(patch.object(season.characters, "everybody", return_value={"one": {}, "two": {}}))
        self.enterContext(patch.object(season, "quests", return_value={}))

    def test_character_at_victory(self):
        self.s.characters, self.s.crew = Mock(), Mock()
        self.s.crew.others.return_value = []
        self.s.season.happened, self.s.season.play = Mock(), Mock()
        tables = {"RoleData": {"one": {"temporaryRoleFlag": False}, "trial": {"temporaryRoleFlag": True}}}
        with patch.object(season.combat, "table", side_effect=lambda name: tables.get(name, {})):
            for role in ("one", "trial", "unknown"):
                self.s.characters.role = role
                self.s.season.happened.reset_mock()
                self.s.season.won(123, 12)
                call = self.s.season.happened.call_args_list[0]
                self.assertEqual(call.args, ("GamePlaySucceed",))
                self.assertTrue(season.fits(call.kwargs, {"roleId": role, "teamNum": 1}))
                self.assertEqual(season.fits(call.kwargs, {"ignoreTempRole": 1}), role == "one")

    def test_menu_and_reconnect(self):
        for number in (10, 2**34, 10):
            self.s.cs_GameEvent__NotifyGameEvent(None, number)
        for role in ("one", "one", "two"):
            self.s.cs_HeroBlessing__ChooseHero(None, role)
        self.assertEqual(self.db.save.call_count, 4)
        self.assertEqual(self.s.list_append.call_count, 2)
        self.s.list_append.assert_called_with(b"me", "GameEvent_notifyEvents", 2**34)
        self.s.set_attr.assert_called_with(b"me", ["HeroBlessing_heroID"], "two")
        self.s.avatar = json.loads(json.dumps(self.s.avatar))
        props = season.Season(self.s).props()
        self.assertEqual(props["GameEvent_notifyEvents"], [10, 2**34])
        self.assertEqual(props["HeroBlessing_heroID"], "two")
        with patch.object(gate, "SEASON", gate.SEASON + 1):
            props = self.s.season.props()
            self.assertNotIn("GameEvent_notifyEvents", props)
            self.assertNotIn("HeroBlessing_heroID", props)

    def test_invalid_calls(self):
        for event in (True, None, -1, 0, 2**63, "1", []):
            self.s.cs_GameEvent__NotifyGameEvent(None, event)
        for hero in (None, [], "unknown"):
            self.s.cs_HeroBlessing__ChooseHero(None, hero)
        self.db.save.assert_not_called()
        self.assertFalse(self.s.avatar)

    def test_dispatch(self):
        for name in ("GameEvent.NotifyGameEvent", "HeroBlessing.ChooseHero"):
            self.assertEqual(gate.RPC_NAMES[gate.rpc_index(name)], name)
            self.assertTrue(hasattr(gate.GateSession, "cs_" + name.replace(".", "__")))


if __name__ == "__main__":
    unittest.main()
