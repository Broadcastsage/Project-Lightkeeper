"""Copies of a place. The live game had several of each place of the open world, and its client calls them lines (IsInitiativeSwitchLine): when one is
full, the next player comes into another. Players see each other only in the same copy, and the chat of a place belongs to one copy (docs/others.md).

A copy is just a number, from 1. It is there as long as somebody is in it: who is where is asked anew each time, so nothing has to be closed. Whoever
plays alone, or offline, is always in number 1. A mission or a strike is not a place in this sense: each has its own already (chat.place).

DRGATE_PLACE_SIZE: how many fit into a copy, instead of what the table says. For tests: 1 gives everybody his own Haven."""
import os

import gate

FEW = 16  # if the table does not know the place: as in the open areas


def size(spaceno):
    """How many players fit into one (SpaceData.maxAvtCnt: 60 in Haven, 16 in the open areas)."""
    wanted = os.environ.get("DRGATE_PLACE_SIZE", "")
    if wanted.isdigit() and int(wanted):
        return int(wanted)
    return gate.game_table("SpaceData").get(str(spaceno), {}).get("maxAvtCnt") or FEW


def number(session):
    """The copy in which a player is."""
    return getattr(session, "copy", 1)


def players(session, spaceno):
    """The others in a place of the open world, by copy: {number: [session]}. Also those who are still loading it, and those
    whose connection is silent: their seats are taken until the server closes the session (gate.py, after two minutes), as they may come back."""
    found, me = {}, str(session.avatar.get("roleid"))
    for one in list(getattr(session.proto, "sessions", {}).values()):
        if (one is not session and not one.over and not one.offline and not session.offline and one.avatar_id and getattr(one, "spaceno", None) == spaceno and not one.dungeon
                and str(one.avatar.get("roleid")) != me):  # his own old connection
            found.setdefault(number(one), []).append(one)
    return found


def choose(session, spaceno, wanted=None):
    """The copy for a player who comes into a place now. wanted: the one that he would like, such as that of a friend; if it is full he does not get
    it. Without that he stays in his own if he is in the place already, or else comes to where his fireteam is,
    or most of the others. That is ours."""
    there, most, mates = players(session, spaceno), size(spaceno), session.strikes.fireteam.mates()
    free = [one for one in sorted(there, key=lambda one: (-sum(mate in there[one] for mate in mates), -len(there[one]), one)) if len(there[one]) < most]
    if wanted is not None:
        return wanted if len(there.get(wanted, ())) < most else None
    if getattr(session, "spaceno", None) == spaceno and not session.dungeon and session.arrived and len(there.get(number(session), ())) < most:
        return number(session) if there.get(number(session)) or not free else free[0]
    return free[0] if free else next(one for one in range(1, len(there) + 2) if one not in there)


def join(session, friend):
    """The player goes to where another one is in the open world, into the same copy. False if that does not work: the friend is in a mission or on his
    way somewhere, or it is full there. This is what a fireteam that travels together needs (#183)."""
    if friend is session or friend.over or friend.offline or session.offline or friend.dungeon or not friend.arrived or not friend.position:
        return False
    if (copy := choose(session, friend.spaceno, number(friend))) is None:
        return False
    session.enter_space(friend.spaceno, tuple(friend.position), friend.yaw, copy=copy)
    return True
