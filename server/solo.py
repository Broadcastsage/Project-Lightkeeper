"""The help for a fireteam that is not full (docs/live.md): the fewer players, the more. A full one gets the numbers of the live game.

How much it is with one player, and that it grows evenly with each more, is ours."""


def players(session):
    """How many players are in the activity. Always one so far. With fireteams (#183) this is the only place that has to know."""
    return 1


def share(session, full=3):
    """What part of a full fireteam is there: 1/3, 2/3 or 1 of three."""
    return min(max(players(session), 1), full) / full


def points(session, most, full=3):
    """What the players that are there need of the points that are for a full fireteam."""
    return most * min(max(players(session), 1), full) // full


def between(session, alone, full):
    """A factor that is `alone` for one player and 1 for a full fireteam."""
    return alone + (1.0 - alone) * (min(max(players(session), 1), full) - 1) / (full - 1)
