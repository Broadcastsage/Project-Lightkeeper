"""Which cards the characters play in a duel (server/cards.py), without the game: python -I tools/test_duel_cards.py [folder with the tables]"""
import os
import random
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last: tools/dis.py is not the dis of Python
from simfight import check, done

import cards
import combat

DATA = combat.table("DestinyCardData")
SIMPLE = [int(card) for card, row in DATA.items() if row.get("effectList") and row.get("cost")]


def duel(clever, seed):
    """One where both play in the same way. Returns how many cards they played, and how many of them were not the most expensive."""
    dice = random.Random(seed)
    game = cards.Table(DATA, ["a", "b"], {name: dice.sample(SIMPLE, cards.DECK) for name in "ab"}, rng=dice)
    played = wrong = 0
    turn = "a"
    for _ in range(6):
        game.start(turn)
        game.fight(turn)
        for _ in range(20):
            costs = {unit.uid: game.entry(unit)["cost"] for unit in game.hands[turn]}
            move = game.think(turn, clever)
            if not move:
                break
            can = [uid for uid, x, y in game.moves(turn)]
            wrong += costs[move[0]] < max(costs[uid] for uid in can)
            game.play(turn, *move)
            played += 1
        turn = game.other(turn)
    return played, wrong


for clever, many in (1, 8), (2, 4), (3, 2):
    found = [duel(clever, seed) for seed in range(many)]
    check(f"difficulty {clever}: they play", sum(played for played, _ in found) > many * 4, True)
    check(f"difficulty {clever}: the most expensive first", sum(wrong for _, wrong in found), 0)

# ---- a random one of those that cost the same ----
cost = max((DATA[str(card)]["cost"] for card in SIMPLE if DATA[str(card)]["cost"] <= 2))
same = [card for card in SIMPLE if DATA[str(card)]["cost"] == cost][:4]
seen = set()
for seed in range(30):
    game = cards.Table(DATA, ["a", "b"], {"a": same + same, "b": same + same}, rng=random.Random(seed), stacked=True)
    game.start("a")
    game.energy["a"] = cost
    if move := game.think("a", 1):
        seen.add(next(unit.card for unit in game.hands["a"] if unit.uid == move[0]))
check("not always the same card", len(seen) > 1, True)
done()
