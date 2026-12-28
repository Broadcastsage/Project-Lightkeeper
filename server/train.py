"""The operation on the train (dungeon 210901). docs/train.md. Its way is that of the general plan. From the client: the boss stands there twice
("phase 1" and "phase 2"), and by the names of the groups a ship crashes between them. Ours: at what health he goes, and how many hits the ship takes."""
import missions

GUN, SHIP = "tCD2cZGiJqm9ZFZCXmvn3R", "yzy8TkjXvYAXCo2KsojNJH"
BOSS = "GP_Train_Cabal_Centurion_BFG_Boss"
HITS, HALF, LONG = 3, 0.5, 240  # hits; the share of his health; seconds after which it goes on without the ship


def story(plan, things):
    first, second = (at for at, step in enumerate(plan) if any(enemy[0].startswith(BOSS) for enemy in step.get("enemies", ())))
    fight, spot = plan[first], tuple(missions.place(things[GUN]))
    return [*plan[:first], {**fight, "until": HALF},
            {"hold": LONG, "text": missions.GO, "at": spot, "waves": [], "lines": (), "cannon": (GUN, SHIP, HITS)},
            *plan[first + 1:second], {**plan[second], "starts": HALF}, *plan[second + 1:]]
