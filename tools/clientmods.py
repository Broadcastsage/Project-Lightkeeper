"""Makes server/client/*.json from the .py files there: what runs inside the client, of the emotes and of the switch between battle passes.

The client does not compile text, so this needs CPython 3.11, the version inside the game: py -3.11 tools\\clientmods.py. The result still has
Python's own numbers for the instructions; server/clientcode.py changes them into the game's with runtime/opmap.json."""
import json
import opcode
import os
import sys
import types

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server", "client")


def tree(v):
    if isinstance(v, types.CodeType):
        kinds = {n: 0x20 for n in v.co_varnames}
        for n in v.co_cellvars:
            kinds[n] = kinds.get(n, 0) | 0x40
        names = [*v.co_varnames, *[n for n in v.co_cellvars if n not in v.co_varnames], *v.co_freevars]
        free = set(v.co_freevars)
        return {"code": [v.co_argcount, v.co_posonlyargcount, v.co_kwonlyargcount, v.co_stacksize, v.co_flags], "text": v.co_code.hex(),
                "consts": [tree(c) for c in v.co_consts], "names": list(v.co_names), "locals": names,
                "kinds": bytes(0x80 if n in free else kinds[n] for n in names).hex(), "file": v.co_filename, "name": v.co_name,
                "qualname": v.co_qualname, "line": v.co_firstlineno, "lines": v.co_linetable.hex(), "except": v.co_exceptiontable.hex()}
    if isinstance(v, tuple):
        return {"tuple": [tree(x) for x in v]}
    if isinstance(v, frozenset):
        return {"set": [tree(x) for x in v]}
    if isinstance(v, bytes):
        return {"bytes": v.hex()}
    if v is Ellipsis:
        return {"ellipsis": 1}
    if isinstance(v, float):
        return {"float": repr(v)}
    if v is None or isinstance(v, (bool, int, str)):
        return v
    raise TypeError(type(v))


def compiled(text, name):
    return {"python": "3.11", "ops": {str(n): o for n, o in enumerate(opcode.opname) if not o.startswith("<")},
            "module": tree(compile(text, name, "exec", dont_inherit=True, optimize=1))}


if __name__ == "__main__":
    if sys.version_info[:2] != (3, 11):
        sys.exit("This needs Python 3.11: py -3.11 tools\\clientmods.py")
    for name, more in (("emotes", {"call": 'LKE("@")'}), ("passes", {})):
        with open(os.path.join(HERE, name + ".py"), encoding="utf-8") as f:
            made = {"mod": compiled(f.read(), f"lightkeeper_{name}.py"), **{key: compiled(text, f"lightkeeper_{name}") for key, text in more.items()}}
        with open(os.path.join(HERE, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(made, f, separators=(",", ":"))
