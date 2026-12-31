"""Check the order of events without a client or game tables."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
import gate
import strikes


class Arrival(unittest.TestCase):
    def setUp(self):
        session = self.session = Mock(avatar_id=b"player", avatar={"roleid": "1"}, in_space={}, dungeon=None)
        setattr(session, "", None)  # no activity-specific game object
        session.crew.again.return_value = []
        session.crew.guests = []
        session.crew.members.return_value = [session]
        session.cordon.run.return_value = {"realmLevel": {"player": 6}}
        session.strikes = self.run_state = strikes.Strikes(session)
        self.events = []

        def enter(dungeon, place, **extra):
            session.dungeon = dungeon
            session.space_id = "next"
            session.in_space = {}
            session.strikes.leave()
            self.events.append("teleport")

        def create(kind, props, position):
            self.events.append(kind)
            session.in_space[b"run"] = props
            return b"run"

        session.enter_dungeon.side_effect = enter
        session.create_in_space.side_effect = create
        for owner, name, result in [
            (strikes, "course", 301201), (strikes, "game", None),
            (strikes, "rules", {"gameplayType": strikes.cordon.TYPE}),
            (strikes.missions, "names", ["stage"]), (strikes, "level", {}),
            (strikes.combat, "table", {})]:
            change = patch.object(owner, name, return_value=result)
            change.start()
            self.addCleanup(change.stop)

    def test_early_run_reused(self):
        self.run_state.enter(42)
        self.assertEqual(self.events, ["teleport", "DungeonStrikeDataEntity"])
        self.assertEqual(self.session.in_space[b"run"]["realmLevel"], {"player": 6})
        self.assertEqual(self.run_state.started, 0)
        self.run_state.arrive()
        self.assertEqual(self.session.create_in_space.call_count, 1)
        self.assertGreater(self.run_state.started, 0)
        self.session.entity_call.assert_called_with("Match.MatchLoaded", eid=b"player")

    def test_group_waits_for_arrival(self):
        guest = Mock(avatar_id=b"guest")
        guest.strikes.session = guest
        self.session.crew.members.return_value = [self.session, guest]
        self.run_state.enter(42, [guest])
        self.session.crew.take.assert_called_once()
        self.session.create_in_space.assert_not_called()
        self.run_state.arrive()
        self.assertEqual(set(self.session.in_space[b"run"]["avatarInfo"]), {"player", "guest"})

    def test_failed_entry(self):
        self.session.dungeon = 301201
        self.session.enter_dungeon.side_effect = None
        self.run_state.enter(42)
        self.session.create_in_space.assert_not_called()

    def test_ordinary_strike(self):
        strikes.rules.return_value = {"gameplayType": 8}
        self.run_state.enter(8)
        self.session.create_in_space.assert_not_called()
        self.run_state.arrive()
        self.assertEqual(self.session.create_in_space.call_count, 1)


if __name__ == "__main__":
    unittest.main()
