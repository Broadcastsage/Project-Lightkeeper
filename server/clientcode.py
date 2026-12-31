"""Whole mods for the client's own Python (3.11), written as normal source. tools/clientmods.py compiles them to a tree with Python's own instruction
numbers; here they get those of the player's copy of the game (runtime/opmap.json) and the form that PlayerAvatar.Hotfix takes."""
import json
import marshal


def numbers(ops, table):
    """Python's number -> the game's, for all that both know."""
    theirs = {name: int(number, 16) for number, name in table["opnames"].items() if not name.endswith("*")}
    return {int(number): theirs[name] for number, name in ops.items() if name in theirs}


def dump(value, new, ops):
    def number(n):
        return n.to_bytes(4, "little")
    if not isinstance(value, dict):
        return marshal.dumps(value, 2)
    if "tuple" in value:
        return b"(" + number(len(value["tuple"])) + b"".join(dump(v, new, ops) for v in value["tuple"])
    if "set" in value:
        return b">" + number(len(value["set"])) + b"".join(dump(v, new, ops) for v in value["set"])
    if "bytes" in value:
        return marshal.dumps(bytes.fromhex(value["bytes"]), 2)
    if "float" in value:
        return marshal.dumps(float(value["float"]), 2)
    if "ellipsis" in value:
        return b"."
    text = bytearray.fromhex(value["text"])
    for i in range(0, len(text), 2):
        if text[i] not in new:
            raise ValueError(f"the game's number for {ops[str(text[i])]} is not known ({value['qualname']})")
        text[i] = new[text[i]]
    return (b"c" + b"".join(map(number, value["code"])) + marshal.dumps(bytes(text), 2) +
            b"(" + number(len(value["consts"])) + b"".join(dump(v, new, ops) for v in value["consts"]) + marshal.dumps(tuple(value["names"]), 2) +
            marshal.dumps(tuple(value["locals"]), 2) + marshal.dumps(bytes.fromhex(value["kinds"]), 2) + marshal.dumps(value["file"], 2) +
            marshal.dumps(value["name"], 2) + marshal.dumps(value["qualname"], 2) + number(value["line"]) + marshal.dumps(bytes.fromhex(value["lines"]), 2) +
            marshal.dumps(bytes.fromhex(value["except"]), 2))


def body(tree, table):
    """A marshalled module for hotfix.send."""
    return dump(tree["module"], numbers(tree["ops"], table), tree["ops"])
