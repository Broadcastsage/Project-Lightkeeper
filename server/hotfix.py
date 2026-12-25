"""Corrections for the running client, through its own call for them (PlayerAvatar.Hotfix, Account.Hotfix).

The client runs what it gets there: base64 of 16 bytes (a checksum it does not look at) and a marshalled code object. Its Python
(3.11) refuses to compile text ("Please compile the script in advance"), and it has its own numbers for the instructions. They
come from the user's copy of the game: runtime/opmap.json (tools/opmap.py). Without that file nothing is sent.
Only for small things that no message or property can do; each one is written out here."""
import base64
import json
import marshal
import os

import gate

OPMAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runtime", "opmap.json")


def assemble(numbers, caches, *instructions):
    """The bytes of (name, argument) pairs."""
    return b"".join(bytes([numbers[name], argument]) + bytes(2 * caches.get(numbers[name], 0)) for name, argument in instructions)


def code(name, instructions, consts=(), names=(), arguments=(), flags=0):
    """A code object as CPython 3.11 marshals it. consts: marshalled already."""
    def dump(value):
        return marshal.dumps(value, 2)

    def number(value):
        return value.to_bytes(4, "little")
    return (b"c" + number(len(arguments)) + number(0) * 2 + number(8) + number(flags) + dump(instructions) +
            b"(" + number(len(consts)) + b"".join(consts) + dump(tuple(names)) + dump(tuple(arguments)) + dump(b"\x20" * len(arguments)) +
            dump("lightkeeper") + dump(name) * 2 + number(1) + dump(b"") * 2)


def long_term(pool):
    """GachaUtil.GetPoolRemindTimeStr, the time that is left of a pool of the draws, for one pool that never closes:

        def label(pool, count_down=GachaUtil.GetPoolRemindTimeStr):
            return (LONG_TIME_OPEN, {}) if pool == POOL else count_down(pool)
        GachaUtil.GetPoolRemindTimeStr = label

    The text is one of the client's own, which some events have, so it is there in all its languages."""
    try:
        with open(OPMAP, encoding="utf-8") as f:
            table = json.load(f)
    except OSError:
        return None
    numbers = {name: int(number, 16) for number, name in table["opnames"].items()}
    caches = {int(number, 16): count for number, count in table["caches"].items()}
    label = assemble(numbers, caches, ("RESUME", 0), ("LOAD_FAST", 0), ("LOAD_CONST", 0), ("COMPARE_OP", 2),  # ==
                     ("POP_JUMP_FORWARD_IF_FALSE", 4), ("LOAD_CONST", 1), ("BUILD_MAP", 0), ("BUILD_TUPLE", 2), ("RETURN_VALUE", 0),
                     ("PUSH_NULL", 0), ("LOAD_FAST", 1), ("LOAD_FAST", 0), ("PRECALL", 1), ("CALL", 1), ("RETURN_VALUE", 0))
    label = code("label", label, [marshal.dumps(pool, 2), marshal.dumps("TID_GameEvent_PY_All_LongTimeOpen", 2)],
                 arguments=("pool", "count_down"), flags=3)  # CO_OPTIMIZED | CO_NEWLOCALS
    main = assemble(numbers, caches, ("RESUME", 0), ("LOAD_CONST", 0), ("LOAD_CONST", 1), ("IMPORT_NAME", 0), ("IMPORT_FROM", 1),
                    ("STORE_NAME", 1), ("POP_TOP", 0), ("LOAD_NAME", 1), ("LOAD_ATTR", 2), ("BUILD_TUPLE", 1), ("LOAD_CONST", 2),
                    ("MAKE_FUNCTION", 1), ("LOAD_NAME", 1), ("STORE_ATTR", 2), ("LOAD_CONST", 3), ("RETURN_VALUE", 0))
    return code("<module>", main, [marshal.dumps(0, 2), marshal.dumps(("GachaUtil",), 2), label, marshal.dumps(None, 2)],
                ("NewGUI.GUIView.GachaUI", "GachaUtil", "GetPoolRemindTimeStr"))


def send(session, body):
    if body is None:
        session.log("runtime/opmap.json is missing (tools/opmap.py makes it): the client keeps its own text")
        return
    session.entity_call("Hotfix", [[base64.b64encode(bytes(16) + body).decode()]], eid=session.avatar_id)
