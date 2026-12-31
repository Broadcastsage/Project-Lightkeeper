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
import osiris

OPMAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runtime", "opmap.json")


LONG_TIME_OPEN = "TID_GameEvent_PY_All_LongTimeOpen"  # "Long term": the client's own text, which some events have, in all its languages
COMPARE = {"<": 0, "==": 2, "!=": 3, ">": 4}
STACK = 12


class Code(bytes):
    """A marshalled code object, as a constant of another one."""


def function(table, name, arguments, *instructions, values=()):
    """A code object as CPython 3.11 marshals it. instructions: (name, argument), where the argument is the constant, name or variable
    itself, and for a jump the text of the label (a text on its own) to go to. values: the other variables besides the arguments."""
    numbers = {name: int(number, 16) for number, name in table["opnames"].items()}
    caches = {int(number, 16): count for number, count in table["caches"].items()}
    consts, names, variables = [], [], [*arguments, *values]

    def index(items, item):
        if not any(type(old) is type(item) and old == item for old in items):
            items.append(item)
        return next(i for i, old in enumerate(items) if type(old) is type(item) and old == item)
    places, at, lines = {}, 0, []
    for line in instructions:
        if isinstance(line, str):
            places[line] = at
            continue
        at += 1 + caches.get(numbers[line[0]], 0)
        lines.append((at, *line))
    text = b""
    for after, instruction, argument in lines:
        if instruction == "LOAD_CONST":
            argument = index(consts, argument)
        elif instruction in ("LOAD_FAST", "STORE_FAST"):
            argument = variables.index(argument)
        elif instruction == "COMPARE_OP":
            argument = COMPARE[argument]
        elif "JUMP" in instruction or instruction == "FOR_ITER":
            argument = abs(places[argument] - after)
        elif isinstance(argument, str):
            argument = index(names, argument)
        text += bytes([numbers[instruction], argument]) + bytes(2 * caches.get(numbers[instruction], 0))

    def dump(value):
        return bytes(value) if isinstance(value, Code) else marshal.dumps(value, 2)

    def number(value):
        return value.to_bytes(4, "little")
    flags = 3 if variables else 0  # CO_OPTIMIZED | CO_NEWLOCALS
    return Code(b"c" + number(len(arguments)) + number(0) * 2 + number(STACK) + number(flags) + dump(text) +
                b"(" + number(len(consts)) + b"".join(map(dump, consts)) + dump(tuple(names)) + dump(tuple(variables)) +
                dump(b"\x20" * len(variables)) + dump("lightkeeper") + dump(name) * 2 + number(1) + dump(b"") * 2)


def call(method, *arguments, count=None):
    """A method of what is on the stack. count: how many arguments these instructions make, if it is not one each."""
    count = len(arguments) if count is None else count
    return [("LOAD_METHOD", method), *arguments, ("PRECALL", count), ("CALL", count)]


def replace(table, module, owner, name, new, package="NewGUI.GUIView.GachaUI", more=()):
    """The function `name` of a module (of the draws' screen), or of its class `owner`, becomes `new`; the old one is its last argument.
    more: what the arguments before that are if the caller leaves them out."""
    return function(table, "<module>", (), ("RESUME", 0), ("LOAD_CONST", 0), ("LOAD_CONST", (module,)), ("IMPORT_NAME", package),
                    ("IMPORT_FROM", module), *([("LOAD_ATTR", owner)] if owner else []), ("STORE_NAME", "owner"), ("POP_TOP", 0),
                    *[("LOAD_CONST", value) for value in more],
                    ("LOAD_NAME", "owner"), ("LOAD_ATTR", name), ("BUILD_TUPLE", len(more) + 1), ("LOAD_CONST", new), ("MAKE_FUNCTION", 1),
                    ("LOAD_NAME", "owner"), ("STORE_ATTR", name), ("LOAD_CONST", None), ("RETURN_VALUE", 0))


def opnames():
    """The user's table of the instructions, or None."""
    try:
        with open(OPMAP, encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return None


def prices(leaves):
    """Goods that the client would sell for money cost Lumia Leaves: {its number for them: how many}.

    UIRechargeUtils.GetRechargeData, what there is to know about them:
        def goods(key, old):
            return GOODS.get(key) or old(key)

    The client writes "currency_name currency" on the button. It only sells what has a productID, which nobody but the server gets to see."""
    table = opnames()
    if not table or not leaves:
        return []
    known = {key: {"productID": "lightkeeper." + key, "currency": str(number), "currency_name": "Lumia Leaf", "kind": "Normal"}
             for key, number in leaves.items()}
    goods = function(table, "goods", ("key", "old"), ("RESUME", 0), ("LOAD_CONST", known), *call("get", ("LOAD_FAST", "key")),
                     ("JUMP_IF_TRUE_OR_POP", "end"), ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "key"), ("PRECALL", 1), ("CALL", 1),
                     "end", ("RETURN_VALUE", 0))
    return [replace(table, "UIRechargeUtils", None, "GetRechargeData", goods, package="Core.UI")]


GHOST_LOWER = 89  # how far the bubble of Zev is below where the client puts that of a Ghost: right above his name, as in the recording
MINUS, DIVIDED = 10, 11  # BINARY_OP


def ghost_bubble(images):
    """The pictures that only Zev shows are in the bubble of a Ghost, with the green frame and beside him, not in that of a player.

    NpcTalkBubbleUI.RefreshData, what a bubble looks like:
        def bubble(self, data, old):
            if data.get("image") in IMAGES:
                data["exData"] = {"bubbleType": 1}  # Ghost
                data["offset"] = None  # a used bubble is moved over his head after this, as for a player
                self.setPosition(self.basePosition)  # and a new one before
                self.setPositionY(self.getPositionY() - GHOST_LOWER)
            old(self, data)

    By itself the client only asks for this one in an effect of a skill (CreateTalkBubble), and for text."""
    table = opnames()
    if not table:
        return []
    bubble = function(
        table, "bubble", ("self", "data", "old"), ("RESUME", 0), ("LOAD_FAST", "data"), *call("get", ("LOAD_CONST", "image")),
        ("LOAD_CONST", tuple(images)), ("CONTAINS_OP", 0), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
        ("LOAD_CONST", {"bubbleType": 1}), ("LOAD_FAST", "data"), ("LOAD_CONST", "exData"), ("STORE_SUBSCR", 0),
        ("LOAD_CONST", None), ("LOAD_FAST", "data"), ("LOAD_CONST", "offset"), ("STORE_SUBSCR", 0),
        ("LOAD_FAST", "self"), *call("setPosition", ("LOAD_FAST", "self"), ("LOAD_ATTR", "basePosition"), count=1), ("POP_TOP", 0),
        ("LOAD_FAST", "self"), *call("setPositionY", ("LOAD_FAST", "self"), *call("getPositionY"), ("LOAD_CONST", GHOST_LOWER),
                                     ("BINARY_OP", MINUS), count=1), ("POP_TOP", 0),
        "end", ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("LOAD_FAST", "data"), ("PRECALL", 2), ("CALL", 2), ("RETURN_VALUE", 0))
    return [replace(table, "NpcTalkBubbleUI", "NpcTalkBubbleUI", "RefreshData", bubble, package="NewGUI.GUIView.NameBarUI")]


def long_term(pool):
    """For one pool of the draws that never closes: no countdown and no dates.

    GachaUtil.GetPoolRemindTimeStr, the time that is left:
        def label(pool, old):
            return (LONG_TIME_OPEN, {}) if pool == POOL else old(pool)

    DetailTitleItemUI.SetData, the text of DETAILS. Its first line only says when the draws start and end; the label keeps it with the
    names of the parts of the dates. A language where they are elsewhere keeps the whole text:
        def details(self, data, old):
            old(self, data)
            if data["poolID"] == POOL:
                first, line, rest = self.txtContent.getString().partition("\\n")
                if "{end_year}" in first and rest and "{" not in rest:
                    self.txtContent.setStringEx(rest)
                    self.setContentHeight(self.txtContent.getVirtualRendererSize().height + 122)  # as SetData does

    GachaRuleUI.SwitchPool, the line above the draw history, which has the same dates:
        def history(self, pool, old):
            old(self, pool)
            if pool == POOL:
                self["PanelMove.TxtDepict"].setStringByKey(LONG_TIME_OPEN)"""
    table = opnames()
    if not table:
        return []
    otherwise, end = ("POP_JUMP_FORWARD_IF_FALSE", "end"), ["end", ("LOAD_CONST", None), ("RETURN_VALUE", 0)]
    this_pool = [("LOAD_CONST", pool), ("COMPARE_OP", "=="), otherwise]
    text = [("LOAD_FAST", "self"), ("LOAD_ATTR", "txtContent")]

    def old(argument):
        return [("RESUME", 0), ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("LOAD_FAST", argument), ("PRECALL", 2), ("CALL", 2),
                ("POP_TOP", 0)]
    label = function(table, "label", ("pool", "old"), ("RESUME", 0), ("LOAD_FAST", "pool"), *this_pool,
                     ("LOAD_CONST", LONG_TIME_OPEN), ("BUILD_MAP", 0), ("BUILD_TUPLE", 2), ("RETURN_VALUE", 0),
                     "end", ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "pool"), ("PRECALL", 1), ("CALL", 1), ("RETURN_VALUE", 0))
    details = function(
        table, "details", ("self", "data", "old"), *old("data"), ("LOAD_FAST", "data"), ("LOAD_CONST", "poolID"), ("BINARY_SUBSCR", 0), *this_pool,
        *text, *call("getString"), *call("partition", ("LOAD_CONST", "\n")),
        ("UNPACK_SEQUENCE", 3), ("STORE_FAST", "first"), ("STORE_FAST", "line"), ("STORE_FAST", "rest"),
        ("LOAD_CONST", "{end_year}"), ("LOAD_FAST", "first"), ("CONTAINS_OP", 0), otherwise, ("LOAD_FAST", "rest"), otherwise,
        ("LOAD_CONST", "{"), ("LOAD_FAST", "rest"), ("CONTAINS_OP", 1), otherwise,
        *text, *call("setStringEx", ("LOAD_FAST", "rest")), ("POP_TOP", 0),
        ("LOAD_FAST", "self"), ("LOAD_METHOD", "setContentHeight"), *text, *call("getVirtualRendererSize"), ("LOAD_ATTR", "height"),
        ("LOAD_CONST", 122), ("BINARY_OP", 0), ("PRECALL", 1), ("CALL", 1), ("POP_TOP", 0), *end, values=("first", "line", "rest"))
    history = function(
        table, "history", ("self", "pool", "old"), *old("pool"), ("LOAD_FAST", "pool"), *this_pool,
        ("LOAD_FAST", "self"), ("LOAD_CONST", "PanelMove.TxtDepict"), ("BINARY_SUBSCR", 0),
        *call("setStringByKey", ("LOAD_CONST", LONG_TIME_OPEN)), ("POP_TOP", 0), *end)
    return [replace(table, "GachaUtil", None, "GetPoolRemindTimeStr", label),
            replace(table, "GachaRuleUI", "DetailTitleItemUI", "SetData", details),
            replace(table, "GachaRuleUI", "GachaRuleUI", "SwitchPool", history)]


def fishing_last():
    """At a pond the client offers to fish twice a second, over whatever else is there to be used or picked up (PlayerFishComponent.
    OnCanFishChanged sets customEntityInteracting). It has a second kind of offer that gives way to the others, and this makes it one:

        def offer(self, before, pond, old):
            who, timer = self.entity.InteractAvatar, self.entity.Timer
            if pond and who.sendProxyDataLen and timer.HasTimer("CheckCanFish"):
                return  # something else is offered; the timer asks again
            who.customEntityInteractingLowPriority = False
            old(self, before, pond)
            if who.customEntityInteracting and timer.HasTimer("CheckCanFish"):
                who.customEntityInteracting = False
                who.customEntityInteractingLowPriority = True"""
    table = opnames()
    if not table:
        return []
    done = [("LOAD_CONST", None), ("RETURN_VALUE", 0)]
    who, low = ("LOAD_FAST", "who"), "customEntityInteractingLowPriority"
    waits = [("LOAD_FAST", "self"), ("LOAD_ATTR", "entity"), ("LOAD_ATTR", "Timer"), *call("HasTimer", ("LOAD_CONST", "CheckCanFish"))]

    def unless(label):
        return "POP_JUMP_FORWARD_IF_FALSE", label
    offer = function(
        table, "offer", ("self", "before", "pond", "old"), ("RESUME", 0),
        ("LOAD_FAST", "self"), ("LOAD_ATTR", "entity"), ("LOAD_ATTR", "InteractAvatar"), ("STORE_FAST", "who"),
        ("LOAD_FAST", "pond"), unless("ask"), who, ("LOAD_ATTR", "sendProxyDataLen"), unless("ask"), *waits, unless("ask"), *done,
        "ask", ("LOAD_CONST", False), who, ("STORE_ATTR", low),
        ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("LOAD_FAST", "before"), ("LOAD_FAST", "pond"),
        ("PRECALL", 3), ("CALL", 3), ("POP_TOP", 0),
        who, ("LOAD_ATTR", "customEntityInteracting"), unless("end"), *waits, unless("end"),
        ("LOAD_CONST", False), who, ("STORE_ATTR", "customEntityInteracting"), ("LOAD_CONST", True), who, ("STORE_ATTR", low),
        "end", *done, values=("who",))
    return [replace(table, "PlayerFishComponent", "PlayerFishComponent", "OnCanFishChanged", offer, "Component.PlayerAvatarComponent")]


def mouse_in_films():
    """In a film the client does nothing with the buttons of the mouse, only with the keyboard (MouseBase.DoKeyCodeFunc asks whether the
    camera may turn). So whoever has Interact on a mouse button cannot draw the sword of the prologue, which waits for it:

        def press(self, event, key, old):
            result = old(self, event, key)
            for functions in self._inputfuncs.get(event, {}).get(key, {}).values():
                for do in functions:
                    if do.__name__ == "Interact" and not Game.Player.Movie.CanRotateCamInPCorGamepad():
                        do()
            return result

    Game is not among the globals of ours, but among those of the old one."""
    table = opnames()
    if not table:
        return []
    press = function(
        table, "press", ("self", "event", "key", "old"), ("RESUME", 0),
        ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("LOAD_FAST", "event"), ("LOAD_FAST", "key"), ("PRECALL", 3), ("CALL", 3),
        ("STORE_FAST", "result"),
        ("LOAD_FAST", "self"), ("LOAD_ATTR", "_inputfuncs"), *call("get", ("LOAD_FAST", "event"), ("LOAD_CONST", {})),
        *call("get", ("LOAD_FAST", "key"), ("LOAD_CONST", {})), *call("values"), ("GET_ITER", 0),
        "lists", ("FOR_ITER", "end"), ("GET_ITER", 0),
        "one", ("FOR_ITER", "lists again"), ("STORE_FAST", "do"),
        ("LOAD_FAST", "do"), ("LOAD_ATTR", "__name__"), ("LOAD_CONST", "Interact"), ("COMPARE_OP", "=="), ("POP_JUMP_FORWARD_IF_FALSE", "next"),
        ("LOAD_FAST", "old"), ("LOAD_ATTR", "__globals__"), ("LOAD_CONST", "Game"), ("BINARY_SUBSCR", 0),
        ("LOAD_ATTR", "Player"), ("LOAD_ATTR", "Movie"), *call("CanRotateCamInPCorGamepad"),
        ("POP_JUMP_FORWARD_IF_TRUE", "next"),
        ("PUSH_NULL", 0), ("LOAD_FAST", "do"), ("PRECALL", 0), ("CALL", 0), ("POP_TOP", 0),
        "next", ("JUMP_BACKWARD", "one"),
        "lists again", ("JUMP_BACKWARD", "lists"),
        "end", ("LOAD_FAST", "result"), ("RETURN_VALUE", 0), values=("result", "do"))
    return [replace(table, "MouseController", "MouseBase", "DoKeyCodeFunc", press, "Core.Input")]


def peaceful_places():
    """Where nobody fights, as in Haven, there is a button to throw what the player carries, and it is only seen then. The fire key of the PC
    controls presses it all the same, and he shoots a blue ray with his bare hands. CombatInNoCombatUI.CmdShot, what the button does:

        def shot(self, old):
            if self["PanelShoot"].isVisible():
                old(self)"""
    table = opnames()
    if not table:
        return []
    shot = function(
        table, "shot", ("self", "old"), ("RESUME", 0), ("LOAD_FAST", "self"), ("LOAD_CONST", "PanelShoot"), ("BINARY_SUBSCR", 0),
        *call("isVisible"), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
        ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("PRECALL", 1), ("CALL", 1), ("POP_TOP", 0),
        "end", ("LOAD_CONST", None), ("RETURN_VALUE", 0))
    return [replace(table, "CombatInNoCombatUI", "CombatInNoCombatUI", "CmdShot", shot, "NewGUI.GUIView.MainUI")]


AIM = 7  # UConst.UIEnum.AIM


def no_aim_in_supers():
    """While a Super lasts there is no button to aim: its data says so (disableActionList, by the numbers of the buttons). The aim key of the PC
    controls does not look there, and the weapon of the Super is gone from the hands while it is held. PlayerWeaponComponent.CmdOpenScope,
    what the key does:

        def aim(self, isAuto, old):
            if AIM not in self.entity.SuperAbility.GetTransformData().get("disableActionList", ()):
                return old(self, isAuto)"""
    table = opnames()
    if not table:
        return []
    aim = function(
        table, "aim", ("self", "isAuto", "old"), ("RESUME", 0), ("LOAD_CONST", AIM),
        ("LOAD_FAST", "self"), ("LOAD_ATTR", "entity"), ("LOAD_ATTR", "SuperAbility"), *call("GetTransformData"),
        *call("get", ("LOAD_CONST", "disableActionList"), ("LOAD_CONST", ())), ("CONTAINS_OP", 0), ("POP_JUMP_FORWARD_IF_FALSE", "may"),
        ("LOAD_CONST", None), ("RETURN_VALUE", 0),
        "may", ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("LOAD_FAST", "isAuto"), ("PRECALL", 2), ("CALL", 2), ("RETURN_VALUE", 0))
    return [replace(table, "PlayerWeaponComponent", "PlayerWeaponComponent", "CmdOpenScope", aim, "Component.PlayerAvatarComponent", more=(False,))]


RANGE = "hn14"  # DestinationMapData: the Training Ground on the map of Haven, MapUITool.SHOOTING_TARGETS


def range_on_map():
    """The map of Haven shows the way to the Training Ground only to who is in a clan, and there are no clans here. RadarMapComponent.GetEntranceArgs,
    what the map asks about such a place:

        def entrance(self, target, old):
            found = old(self, target)
            if target == RANGE:
                found["visible"] = True
            return found"""
    table = opnames()
    if not table:
        return []
    entrance = function(
        table, "entrance", ("self", "target", "old"), ("RESUME", 0), ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"),
        ("LOAD_FAST", "target"), ("PRECALL", 2), ("CALL", 2), ("STORE_FAST", "found"), ("LOAD_FAST", "target"), ("LOAD_CONST", RANGE),
        ("COMPARE_OP", "=="), ("POP_JUMP_FORWARD_IF_FALSE", "end"), ("LOAD_CONST", True), ("LOAD_FAST", "found"), ("LOAD_CONST", "visible"),
        ("STORE_SUBSCR", 0), "end", ("LOAD_FAST", "found"), ("RETURN_VALUE", 0), values=("found",))
    return [replace(table, "RadarMapComponent", "RadarMapComponent", "GetEntranceArgs", entrance, "Component.PlayerAvatarComponent")]


LUMIA_ROW, LEAF = 1000, 2200001  # the number of the row, after all others


def lumia(leaves):
    """Lumia Leaves on top of what some rewards hold (rewards.leaves), wherever the client shows what is in them. leaves: {reward: how many}.
    RewardManager.GetRewardConfigList, the rows of a reward for a reward level:

        def rows(self, reward, level, with_keys, old):
            found = old(self, reward, level, with_keys)
            if with_keys and reward in LEAVES:  # only for the previews
                found.append(LEAVES[reward])
            return found"""
    table = opnames()
    if not table or not leaves:
        return []
    added = {reward: (LUMIA_ROW, {"dropID": str(LEAF), "dropWeight": float(number), "noCostCull": False, "number": reward, "source": reward})
             for reward, number in leaves.items()}
    more = function(
        table, "rows", ("self", "reward", "level", "with_keys", "old"), ("RESUME", 0), ("PUSH_NULL", 0), ("LOAD_FAST", "old"),
        ("LOAD_FAST", "self"), ("LOAD_FAST", "reward"), ("LOAD_FAST", "level"), ("LOAD_FAST", "with_keys"), ("PRECALL", 4), ("CALL", 4),
        ("STORE_FAST", "found"), ("LOAD_FAST", "with_keys"), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
        ("LOAD_FAST", "reward"), ("LOAD_CONST", added), ("CONTAINS_OP", 0), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
        ("LOAD_FAST", "found"), *call("append", ("LOAD_CONST", added), ("LOAD_FAST", "reward"), ("BINARY_SUBSCR", 0), count=1), ("POP_TOP", 0),
        "end", ("LOAD_FAST", "found"), ("RETURN_VALUE", 0), values=("found",))
    return [replace(table, "RewardManager", "RewardManager", "GetRewardConfigList", more, "NewGUI.GUIManager", more=(False,))]


MARKER = "/sdcard/lightkeeper-preview-role"


def osiris_mark(text):
    """Tells the loader where he is to be seen besides the world (own_body.c): "h113" on the character screen, "film" in a film,
    as the most valuable player and on the results screen, and nothing elsewhere."""
    return [("LOAD_CONST", 0), ("LOAD_CONST", None), ("IMPORT_NAME", "builtins"),
            *call("open", ("LOAD_CONST", MARKER), ("LOAD_CONST", "w")), *call("write", text), ("POP_TOP", 0)]


def osiris_preview_role(table):
    """Write a local marker when the character screen selects or hides a role."""
    def report(module, method, role):
        code = function(
            table, "report_preview_role", ("self", "old"),
            ("RESUME", 0), ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"),
            ("PRECALL", 1), ("CALL", 1), ("STORE_FAST", "result"),
            *role, ("LOAD_CONST", "h113"), ("COMPARE_OP", "=="),
            ("POP_JUMP_FORWARD_IF_FALSE", "other"),
            ("LOAD_CONST", "h113"), ("JUMP_FORWARD", "write"),
            "other", ("LOAD_CONST", ""),
            "write", ("STORE_FAST", "marker"),
            *osiris_mark(("LOAD_FAST", "marker")), ("LOAD_FAST", "result"), ("RETURN_VALUE", 0),
            values=("result", "marker"))
        return replace(table, module, module, method, code, package="NewGUI.GUIView.CharacterUI")

    return [
        report("CharacterUIManager", "_ChangeTopRole", [("LOAD_FAST", "self"), ("LOAD_ATTR", "roleID")]),
        report("CharacterMainUI", "OnUIHide", [("LOAD_CONST", None)]),
    ]


def osiris_result(table):
    """No sword beside him after an activity: his relic is his bracers, and those are on his body.

    ResultViceWorldController._CreateRelics, what the characters there have with them:
        def relics(self, avatar, data, role, old):
            if role == ROLE:
                self.reliquaryActor[avatar] = []  # _AttachReliquary looks there for everybody
                mark("film")
                return
            old(self, avatar, data, role)

    ResultViceWorldController.Destroy:
        def over(self, old):
            mark("")
            old(self)"""
    relics = function(
        table, "relics", ("self", "avatar", "data", "role", "old"), ("RESUME", 0),
        ("LOAD_FAST", "role"), ("LOAD_CONST", osiris.ROLE), ("COMPARE_OP", "=="), ("POP_JUMP_FORWARD_IF_FALSE", "other"),
        ("BUILD_LIST", 0), ("LOAD_FAST", "self"), ("LOAD_ATTR", "reliquaryActor"), ("LOAD_FAST", "avatar"), ("STORE_SUBSCR", 0),
        *osiris_mark(("LOAD_CONST", "film")), ("LOAD_CONST", None), ("RETURN_VALUE", 0),
        "other", ("PUSH_NULL", 0), ("LOAD_FAST", "old"), *[("LOAD_FAST", name) for name in ("self", "avatar", "data", "role")],
        ("PRECALL", 4), ("CALL", 4), ("RETURN_VALUE", 0))
    over = function(
        table, "over", ("self", "old"), ("RESUME", 0), *osiris_mark(("LOAD_CONST", "")),
        ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("PRECALL", 1), ("CALL", 1), ("RETURN_VALUE", 0))
    screen = "ResultViceWorldController"
    return [replace(table, screen, screen, name, new, package="NewGUI.GUIView.ResultUI") for name, new in (("_CreateRelics", relics), ("Destroy", over))]


def osiris_film(table):
    """The film of the most valuable player is that of Tan-2: he has the same moves, and none of his own.

    MovieComponent.PlayMVPMontagePersonal, which takes the film from the fightMontage of a character. His is empty, so that he does not come
    in with it on the character screen:
        def film(self, roleID, dressID, readyCallback=None, old=old):  # called by these names
            if roleID == ROLE:
                roleID = LIKE
                mark("film")
            else:
                mark("")
            old(self, roleID, dressID, readyCallback)"""
    film = function(
        table, "film", ("self", "roleID", "dressID", "readyCallback", "old"), ("RESUME", 0),
        ("LOAD_FAST", "roleID"), ("LOAD_CONST", osiris.ROLE), ("COMPARE_OP", "=="), ("POP_JUMP_FORWARD_IF_FALSE", "other"),
        ("LOAD_CONST", osiris.LIKE), ("STORE_FAST", "roleID"), *osiris_mark(("LOAD_CONST", "film")), ("JUMP_FORWARD", "play"),
        "other", *osiris_mark(("LOAD_CONST", "")),
        "play", ("PUSH_NULL", 0), ("LOAD_FAST", "old"), *[("LOAD_FAST", name) for name in ("self", "roleID", "dressID", "readyCallback")],
        ("PRECALL", 4), ("CALL", 4), ("RETURN_VALUE", 0))
    return replace(table, "MovieComponent", "MovieComponent", "PlayMVPMontagePersonal", film, package="Component.PlayerAvatarComponent",
                   more=(None,))


def osiris_films(table):
    """In the films of missions and strikes the player's character has the body of the menus, as in that of the most valuable player.

    MovieComponent._OnEnterMovie and _OnLeaveMovie, for every film:
        def movie(self, movie, old):
            if "tan2" not in movie and not movie.startswith("ui_"):  # her own missions, and what the menus play
                file = open(MARKER, "a+")
                file.seek(0)
                if file.read() == WAS:  # not while the character screen is there
                    mark(NOW)
            old(self, movie)"""
    def movie(name, was, now):
        code = function(
            table, "movie", ("self", "movie", "old"), ("RESUME", 0),
            ("LOAD_CONST", "tan2"), ("LOAD_FAST", "movie"), ("CONTAINS_OP", 0), ("POP_JUMP_FORWARD_IF_TRUE", "end"),
            ("LOAD_FAST", "movie"), *call("startswith", ("LOAD_CONST", "ui_")), ("POP_JUMP_FORWARD_IF_TRUE", "end"),
            ("LOAD_CONST", 0), ("LOAD_CONST", None), ("IMPORT_NAME", "builtins"),
            *call("open", ("LOAD_CONST", MARKER), ("LOAD_CONST", "a+")), ("STORE_FAST", "file"),
            ("LOAD_FAST", "file"), *call("seek", ("LOAD_CONST", 0)), ("POP_TOP", 0),
            ("LOAD_FAST", "file"), *call("read"), ("LOAD_CONST", was), ("COMPARE_OP", "=="), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
            *osiris_mark(("LOAD_CONST", now)),
            "end", ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("LOAD_FAST", "movie"), ("PRECALL", 2), ("CALL", 2),
            ("RETURN_VALUE", 0), values=("file",))
        return replace(table, "MovieComponent", "MovieComponent", name, code, package="Component.PlayerAvatarComponent")
    return [movie("_OnEnterMovie", "", "film"), movie("_OnLeaveMovie", "film", "")]


GHOST_ASIDE = (.2, .25, 0.)  # metres, from where she flies beside the others


def osiris_ghost(table):
    """On the character screen Sagira flies the way of the Ghost of Tan-2, which comes down where he has his hand and the crystal of his idle.
    So she flies it higher and further out.

    RoleActor._OnAllActorReadyToAppear and NeedAttachGhost, which bind a Ghost to the root of the character:
        def aside(self, argument, old):
            old(self, argument)
            ghost = self.actors.get("ghost")
            if self.roleID == ROLE and ghost and ghost.instance and ghost.instance.Tach:
                place = ghost.instance.Tach.Transform
                place.translation = MType.Vector3(*GHOST_ASIDE)
                ghost.instance.Tach.Transform = place"""
    def aside(name, argument, more=()):
        tach = [("LOAD_FAST", "ghost"), ("LOAD_ATTR", "instance"), ("LOAD_ATTR", "Tach")]
        code = function(
            table, "aside", ("self", argument, "old"), ("RESUME", 0),
            ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("LOAD_FAST", argument), ("PRECALL", 2), ("CALL", 2), ("POP_TOP", 0),
            ("LOAD_FAST", "self"), ("LOAD_ATTR", "roleID"), ("LOAD_CONST", osiris.ROLE), ("COMPARE_OP", "=="), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
            ("LOAD_FAST", "self"), ("LOAD_ATTR", "actors"), *call("get", ("LOAD_CONST", "ghost")), ("STORE_FAST", "ghost"),
            ("LOAD_FAST", "ghost"), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
            ("LOAD_FAST", "ghost"), ("LOAD_ATTR", "instance"), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
            *tach, ("POP_JUMP_FORWARD_IF_FALSE", "end"),
            *tach, ("LOAD_ATTR", "Transform"), ("STORE_FAST", "place"),
            ("LOAD_CONST", 0), ("LOAD_CONST", None), ("IMPORT_NAME", "MType"), *call("Vector3", *[("LOAD_CONST", v) for v in GHOST_ASIDE]),
            ("LOAD_FAST", "place"), ("STORE_ATTR", "translation"), ("LOAD_FAST", "place"), *tach, ("STORE_ATTR", "Transform"),
            "end", ("LOAD_CONST", None), ("RETURN_VALUE", 0), values=("ghost", "place"))
        return replace(table, "ViceWorldRole", "RoleActor", name, code, package="NewGUI.GUICommon", more=more)
    return [aside("_OnAllActorReadyToAppear", "needFireEvent", (True,)), aside("NeedAttachGhost", "needAttach")]


HOVERS = 100  # the form of his Super (SkillLiteTransformData)
NO_GRAVITY = -0.01  # what the client makes of no gravity at all, so that it still finds out about the ground
HOVER = {"hover": True}  # what the server says for osiris_float: the client only takes a dict there


def osiris_hover(table):
    """He does not sink in his Super.

    The Super takes his gravity away, but GravityKeyMotion.SetGravity makes -0.01 of 0, and the speed of the fall adds up in every
    frame: three metres in 25 seconds, and he stood on the ground for the rest of it. The game does so for everybody, but it only shows
    in something this long. GravityKeyMotion.FrameTickUpdate:
        def hover(self, dt, old):
            if self.gravity == NO_GRAVITY and self.realVelocity.y < 0 and self.realVelocity.y > -1:  # a dive is faster
                entity = self.GetEntity()
                if entity.isPlayerAvatar and entity.SuperAbility.transformID == HOVERS:
                    self.realVelocity = self.realVelocity * 0.0
            old(self, dt)"""
    speed = ("LOAD_FAST", "self"), ("LOAD_ATTR", "realVelocity")
    hover = function(
        table, "hover", ("self", "dt", "old"), ("RESUME", 0),
        ("LOAD_FAST", "self"), ("LOAD_ATTR", "gravity"), ("LOAD_CONST", NO_GRAVITY), ("COMPARE_OP", "=="), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
        *speed, ("LOAD_ATTR", "y"), ("LOAD_CONST", 0.0), ("COMPARE_OP", "<"), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
        *speed, ("LOAD_ATTR", "y"), ("LOAD_CONST", -1.0), ("COMPARE_OP", ">"), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
        ("LOAD_FAST", "self"), *call("GetEntity"), ("STORE_FAST", "entity"),
        ("LOAD_FAST", "entity"), ("LOAD_ATTR", "isPlayerAvatar"), ("POP_JUMP_FORWARD_IF_FALSE", "end"),
        ("LOAD_FAST", "entity"), ("LOAD_ATTR", "SuperAbility"), ("LOAD_ATTR", "transformID"), ("LOAD_CONST", HOVERS), ("COMPARE_OP", "=="),
        ("POP_JUMP_FORWARD_IF_FALSE", "end"),
        *speed, ("LOAD_CONST", 0.0), ("BINARY_OP", 5), ("LOAD_FAST", "self"), ("STORE_ATTR", "realVelocity"),
        "end", ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("LOAD_FAST", "dt"), ("PRECALL", 2), ("CALL", 2),
        ("RETURN_VALUE", 0), values=("entity",))
    return replace(table, "GravityKeyMotion", "GravityKeyMotion", "FrameTickUpdate", hover, package="Component.EntityComponent.Motion")


def osiris_float(table):
    """He hovers with his gun (osiris_fight.rise_with_gun). The client goes into the form with the sword by itself, and leaving that ends his
    hovering. Nothing that the server can say begins it again, so SuperAbility.ExitTransform hears one more word:
        def leave(self, transformID, args, old):
            if args == HOVER:
                EnterSkillFloatState(None, self.entity, -1.0, 0.0, False)  # as SkillEvent5184: without end and without gravity
            elif args is None: old(self, transformID)
            else: old(self, transformID, args)"""
    start = "EnterSkillFloatState"
    leave = function(
        table, "leave", ("self", "transformID", "args", "old"), ("RESUME", 0),
        ("LOAD_FAST", "args"), ("LOAD_CONST", HOVER), ("COMPARE_OP", "=="), ("POP_JUMP_FORWARD_IF_FALSE", "other"),
        ("LOAD_CONST", 0), ("LOAD_CONST", (start,)), ("IMPORT_NAME", "Scene.Entities.Skill.SkillLite.LogicEffect.LogicEffectState"),
        ("IMPORT_FROM", start), ("STORE_FAST", "start"), ("POP_TOP", 0),
        ("PUSH_NULL", 0), ("LOAD_FAST", "start"), ("LOAD_CONST", None), ("LOAD_FAST", "self"), ("LOAD_ATTR", "entity"), ("LOAD_CONST", -1.0),
        ("LOAD_CONST", 0.0), ("LOAD_CONST", False), ("PRECALL", 5), ("CALL", 5), ("RETURN_VALUE", 0),
        "other", ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("LOAD_FAST", "transformID"),
        ("LOAD_FAST", "args"), ("POP_JUMP_FORWARD_IF_NONE", "short"),
        ("LOAD_FAST", "args"), ("PRECALL", 3), ("CALL", 3), ("RETURN_VALUE", 0),
        "short", ("PRECALL", 2), ("CALL", 2), ("RETURN_VALUE", 0), values=("start",))
    return replace(table, "SuperAbility", "SuperAbilityComponent", "ExitTransform", leave, package="Component.AvatarComponent", more=(None,))


def osiris_mark_place(table):
    """His weak point, and the mark that shows it, in the middle of the enemy instead of somewhere on it. Buff2711 (AddWeak) draws two numbers with
    random.uniform: how far to the side, from -1 to 1, and how high. Nothing else in its module uses random, and Umeko's has its own, so there:
        def middle(low, high): return (low + high) / 2
        Buff113.random = middle; middle.uniform = middle"""
    middle = function(table, "middle", ("low", "high"), ("RESUME", 0), ("LOAD_FAST", "low"), ("LOAD_FAST", "high"), ("BINARY_OP", 0),
                      ("LOAD_CONST", 2), ("BINARY_OP", 11), ("RETURN_VALUE", 0))
    return function(table, "<module>", (), ("RESUME", 0), ("LOAD_CONST", 0), ("LOAD_CONST", ("Buff113",)), ("IMPORT_NAME", "Data.SkillLite.BuffCls"),
                    ("IMPORT_FROM", "Buff113"), ("STORE_NAME", "buffs"), ("POP_TOP", 0),
                    ("LOAD_CONST", middle), ("MAKE_FUNCTION", 0), ("STORE_NAME", "middle"),
                    ("LOAD_NAME", "middle"), ("LOAD_NAME", "middle"), ("STORE_ATTR", "uniform"),
                    ("LOAD_NAME", "middle"), ("LOAD_NAME", "buffs"), ("STORE_ATTR", "random"), ("LOAD_CONST", None), ("RETURN_VALUE", 0))


def osiris_texts(table):
    """His texts in each language of the mod. The client has a way to correct its texts (LocalizeManager.SetHotFixData), which also holds when the
    player changes the language. It looks for a text by what stands in the table: for him that is the English one, so that is its name here."""
    return [function(table, "<module>", (), ("RESUME", 0), ("LOAD_CONST", 0), ("LOAD_CONST", ("LocalizeManager",)), ("IMPORT_NAME", "Public.Localize"),
                     ("IMPORT_FROM", "LocalizeManager"), ("STORE_NAME", "manager"), ("POP_TOP", 0),
                     ("LOAD_NAME", "manager"), *call("Instance"), *call("SetHotFixData", ("LOAD_CONST", {language: known})), ("POP_TOP", 0),
                     ("LOAD_CONST", None), ("RETURN_VALUE", 0)) for language, known in osiris.texts().items()]


def osiris_small_picture(table):
    """The smallest size of his own portrait, which has a name of its own.

    CharacterUtil.GetNewRoleTextureXS, the name of the picture of a character and "_xs":
        def small(role, old):
            name = old(role)
            return SMALL if name == HIS + "_xs" else name"""
    small = function(
        table, "small", ("role", "old"), ("RESUME", 0), ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "role"), ("PRECALL", 1), ("CALL", 1),
        ("STORE_FAST", "name"), ("LOAD_FAST", "name"), ("LOAD_CONST", osiris.PICTURES["newRoleIcon"] + "_xs"), ("COMPARE_OP", "=="),
        ("POP_JUMP_FORWARD_IF_FALSE", "end"), ("LOAD_CONST", osiris.SMALL), ("RETURN_VALUE", 0),
        "end", ("LOAD_FAST", "name"), ("RETURN_VALUE", 0), values=("name",))
    return replace(table, "CharacterUtil", None, "GetNewRoleTextureXS", small, package="NewGUI.GUIView.CharacterUI")


NOBODY = "role_head_yx_h000"  # the empty picture that the client puts under a moving one


def osiris_frames(parent, width):
    """His moving portrait on a widget, as the last lines of a function: leaves it in the local variable `sprite`. The client makes those of the
    others from sprite frames, which come from a file in its packages; it can neither make one from a picture (cc.SpriteFrame.create gives
    None) nor read such a file from elsewhere. So for him a sprite shows one part of a picture after the other:
        sprite = cc.Sprite.create()
        sprite.updateWithFile(MOVING + ".png", cc.Rect(*FRAMES[0]))
        parent.addChild(sprite)
        steps = []
        for frame in FRAMES:
            steps.append(cc.CallFunc.create(functools.partial(sprite.setTextureRect, cc.Rect(*frame))))
            steps.append(cc.DelayTime.create(1 / 15))
        sprite.runAction(cc.RepeatForever.create(cc.Sequence.create(steps)))
        sprite.setAnchorPoint(cc.Vec2(0, 0))
        sprite.setScale(width / SIDE)"""
    side = osiris.CELL - 2 * osiris.BORDER
    frames = tuple((n % osiris.IN_A_LINE * osiris.CELL + osiris.BORDER, n // osiris.IN_A_LINE * osiris.CELL + osiris.BORDER, side, side)
                   for n in range(osiris.FRAMES))
    cc, sprite = ("LOAD_FAST", "cc"), ("LOAD_FAST", "sprite")

    def new(kind, *arguments):
        return [cc, ("LOAD_ATTR", kind), *call("create", *arguments, count=int(bool(arguments)))]

    def made(kind, numbers):
        return [("PUSH_NULL", 0), cc, ("LOAD_ATTR", kind), numbers, ("CALL_FUNCTION_EX", 0)]

    def step(action):
        return [("LOAD_FAST", "steps"), *call("append", *action, count=1), ("POP_TOP", 0)]
    return [
        ("LOAD_CONST", 0), ("LOAD_CONST", None), ("IMPORT_NAME", "cc"), ("STORE_FAST", "cc"), *new("Sprite"), ("STORE_FAST", "sprite"),
        sprite, *call("updateWithFile", ("LOAD_CONST", osiris.MOVING + ".png"), *made("Rect", ("LOAD_CONST", frames[0])), count=2), ("POP_TOP", 0),
        *parent, *call("addChild", sprite), ("POP_TOP", 0),
        ("BUILD_LIST", 0), ("STORE_FAST", "steps"), ("LOAD_CONST", frames), ("GET_ITER", 0),
        "next", ("FOR_ITER", "end"), ("STORE_FAST", "frame"),
        *step(new("CallFunc", ("LOAD_CONST", 0), ("LOAD_CONST", None), ("IMPORT_NAME", "functools"),
                  *call("partial", sprite, ("LOAD_ATTR", "setTextureRect"), *made("Rect", ("LOAD_FAST", "frame")), count=2))),
        *step(new("DelayTime", ("LOAD_CONST", 1 / 15))), ("JUMP_BACKWARD", "next"),
        "end", sprite, *call("runAction", *new("RepeatForever", *new("Sequence", ("LOAD_FAST", "steps"))), count=1), ("POP_TOP", 0),
        sprite, *call("setAnchorPoint", *made("Vec2", ("LOAD_CONST", (0, 0))), count=1), ("POP_TOP", 0),
        sprite, *call("setScale", *width, ("LOAD_CONST", side), ("BINARY_OP", DIVIDED), count=1), ("POP_TOP", 0)]


def osiris_moving_picture(table):
    """His moving portrait, for his sixth talent.

    CommonRoleSlotBaseUI.SetDynamicAvatorSprite, what every place with a moving portrait calls (but one, see osiris_ring), for the character in data:
        def moving(image, data, premium=None, old=old):
            if data["roleID"] != ROLE:
                return old(image, data) if premium is None else old(image, data, premium)
            if not data.get("forceShowDynamic") and not (data.get("showDynamic") and CharacterUtil.GetShowDynamic(ROLE)):
                return None
            LOAD_UI_TEXTURE(image, NOBODY)
            sprite = ...    # osiris_frames, as wide as image.getLayoutSize()
            return sprite"""
    image = ("LOAD_FAST", "image")

    def other(*names):
        return [("PUSH_NULL", 0), ("LOAD_FAST", "old"), *[("LOAD_FAST", name) for name in names], ("PRECALL", len(names)), ("CALL", len(names)),
                ("RETURN_VALUE", 0)]

    def said(name):
        return [("LOAD_FAST", "data"), *call("get", ("LOAD_CONST", name))]
    moving = function(
        table, "moving", ("image", "data", "premium", "old"), ("RESUME", 0),
        ("LOAD_FAST", "data"), ("LOAD_CONST", "roleID"), ("BINARY_SUBSCR", 0), ("LOAD_CONST", osiris.ROLE), ("COMPARE_OP", "=="),
        ("POP_JUMP_FORWARD_IF_TRUE", "his"), ("LOAD_FAST", "premium"), ("POP_JUMP_FORWARD_IF_NOT_NONE", "premium"), *other("image", "data"),
        "premium", *other("image", "data", "premium"),
        "his", *said("forceShowDynamic"), ("POP_JUMP_FORWARD_IF_TRUE", "show"), *said("showDynamic"), ("POP_JUMP_FORWARD_IF_FALSE", "still"),
        ("LOAD_CONST", 0), ("LOAD_CONST", ("CharacterUtil",)), ("IMPORT_NAME", "NewGUI.GUIView.CharacterUI"), ("IMPORT_FROM", "CharacterUtil"),
        ("STORE_FAST", "util"), ("POP_TOP", 0), ("LOAD_FAST", "util"), *call("GetShowDynamic", ("LOAD_CONST", osiris.ROLE)),
        ("POP_JUMP_FORWARD_IF_TRUE", "show"), "still", ("LOAD_CONST", None), ("RETURN_VALUE", 0),
        "show", ("LOAD_CONST", 0), ("LOAD_CONST", None), ("IMPORT_NAME", "builtins"),
        *call("LOAD_UI_TEXTURE", image, ("LOAD_CONST", NOBODY)), ("POP_TOP", 0),
        *osiris_frames([image], [image, *call("getLayoutSize"), ("LOAD_ATTR", "width")]),
        ("LOAD_FAST", "sprite"), ("RETURN_VALUE", 0), values=("util", "cc", "sprite", "steps", "frame"))
    return replace(table, "CommonItemUI", "CommonRoleSlotBaseUI", "SetDynamicAvatorSprite", moving, package="NewGUI.GUIView.CommonUI", more=(None,))


def osiris_ring(table):
    """The same portrait in the ring below the sixth talent, which has a way of its own to the sprite frames.

    CharacterTreeUI.ShowDynamicAvatar:
        def ring(self, roleID, itemID=None, old=old):
            if roleID != ROLE:
                return old(self, roleID, itemID)
            old(self, LIKE, None)    # shows the ring and clears what was in it
            if self.dynamicAvatarSprite:
                self.dynamicAvatarSprite.stopAllActions()
                self.dynamicAvatarSprite.removeFromParent()
            sprite = ...             # osiris_frames, in self.dynamicAvatarNode["PanelRole"]
            self.dynamicAvatarSprite = sprite"""
    this = ("LOAD_FAST", "self")
    panel = [this, ("LOAD_ATTR", "dynamicAvatarNode"), ("LOAD_CONST", "PanelRole"), ("BINARY_SUBSCR", 0)]
    was = [this, ("LOAD_ATTR", "dynamicAvatarSprite")]

    def old(*arguments):
        return [("PUSH_NULL", 0), ("LOAD_FAST", "old"), this, *arguments, ("PRECALL", 3), ("CALL", 3)]
    ring = function(
        table, "ring", ("self", "roleID", "itemID", "old"), ("RESUME", 0),
        ("LOAD_FAST", "roleID"), ("LOAD_CONST", osiris.ROLE), ("COMPARE_OP", "=="), ("POP_JUMP_FORWARD_IF_TRUE", "his"),
        *old(("LOAD_FAST", "roleID"), ("LOAD_FAST", "itemID")), ("RETURN_VALUE", 0),
        "his", *old(("LOAD_CONST", osiris.LIKE), ("LOAD_CONST", None)), ("POP_TOP", 0), *was, ("POP_JUMP_FORWARD_IF_FALSE", "clear"),
        *was, *call("stopAllActions"), ("POP_TOP", 0), *was, *call("removeFromParent"), ("POP_TOP", 0),
        "clear", *osiris_frames(panel, [*panel, *call("getContentSize"), ("LOAD_ATTR", "width")]),
        ("LOAD_FAST", "sprite"), this, ("STORE_ATTR", "dynamicAvatarSprite"), ("LOAD_CONST", None), ("RETURN_VALUE", 0),
        values=("cc", "sprite", "steps", "frame"))
    return replace(table, "CharacterTreeUI", "CharacterTreeUI", "ShowDynamicAvatar", ring, package="NewGUI.GUIView.CharacterUI", more=(None,))


def osiris_signature(table):
    """His signature on the page where he ascends. The client has the names in the table of the characters' stories, and he has none.

    CharacterStoryTools.GetRoleSignImg:
        def signature(role, old):
            return PICTURE if role == ROLE else old(role)"""
    signature = function(
        table, "signature", ("role", "old"), ("RESUME", 0), ("LOAD_FAST", "role"), ("LOAD_CONST", osiris.ROLE), ("COMPARE_OP", "=="),
        ("POP_JUMP_FORWARD_IF_FALSE", "other"), ("LOAD_CONST", osiris.SIGNATURE_PICTURE if os.path.isfile(osiris.SIGNATURE) else NOBODY),
        ("RETURN_VALUE", 0), "other", ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "role"), ("PRECALL", 1), ("CALL", 1), ("RETURN_VALUE", 0))
    return replace(table, "CharacterStoryTools", None, "GetRoleSignImg", signature, package="NewGUI.GUIView.CharacterStoryUI")


def osiris_draw_pictures(table):
    """Who can be chosen for a draw: the client makes the names of the pictures from the character, and there are none for him.

    GachaUtil.GetOptionalRoleAvatar and GetOptionalRoleTabImg:
        def picture(role, old):
            return PICTURE if role == ROLE else old(role)   # without a picture of his own: old(LIKE)"""
    def picture(own):
        his = [("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_CONST", osiris.LIKE), ("PRECALL", 1), ("CALL", 1)]
        return function(
            table, "picture", ("role", "old"), ("RESUME", 0), ("LOAD_FAST", "role"), ("LOAD_CONST", osiris.ROLE), ("COMPARE_OP", "=="),
            ("POP_JUMP_FORWARD_IF_FALSE", "other"), *([("LOAD_CONST", own)] if osiris.has_pictures() else his), ("RETURN_VALUE", 0),
            "other", ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "role"), ("PRECALL", 1), ("CALL", 1), ("RETURN_VALUE", 0))
    return [replace(table, "GachaUtil", None, name, picture(own)) for name, own in osiris.DRAW_PICTURES.items()]


# Whose banner has a single picture of the character, that picture and the one behind it, which is purple; and one of the Sun for Osiris
BANNER, BANNER_PICTURE, BANNER_BACK, SUN = "h301", "shop_role01_yx_h301_a", "bg_gacha_qualify_301", "bg_gacha_qualify_303"
SLOT = "h210"  # whose place among what came out of a draw he shares


def osiris_draws(table, picture):
    """The banner and the card of a draw for him. picture: his gachaImage.

    The items that stand for a character are in a list that the client makes when it starts:
        CharacterUtil.CONSTELLATION_ITEM_ID_TO_ROLE_ID.update({SELF: ROLE, CRYSTAL: ROLE})

    Each character has a layout for his banner, and he has none. So he takes the one of BANNER, with his own picture. The client keeps the
    layout for the next time, so BANNER gets the old picture back.
    GachaOptionalBannerUI.GetBgFileSuffix, the end of the name of the layout:
        def suffix(self, old):
            return BANNER[1:] if self.selectedRoleID == ROLE else old(self)
    GachaOptionalBannerUI.OnBgNodeCreated, each time that it is shown:
        def shown(self, node, old):
            old(self, node)
            if self.selectedRoleID in PICTURES:
                LOAD_UI_TEXTURE(node["*ImgRole"], PICTURES[self.selectedRoleID])
                LOAD_UI_TEXTURE(node["*ImgBg"], BACKS[self.selectedRoleID])

    GachaRewardBaseUI._TryPlayMontage, how a character comes in before his card. There is nothing for him, and the client would wait 15 s:
        def montage(self, old):
            return self.StopRewardMontage() if self.rewardData.roleID == ROLE else old(self)

    A mythic character has a place of his own, with his picture, beside the other cards (_SetSSRInfo) and at the end (GachaSSRItemUI.SetData).
    Osiris takes that of SLOT. The place may be kept for the next draw, so SLOT gets its own picture back.
        def place(self, old):
            old(self)
            if self.rewardData.ssrData and self.rewardData.ssrData.roleID in PLACES:  # SetData: self.roleID
                self[CLIPPING].setVisible(True)
                # LOAD_UI_TEXTURE cannot do a Sprite. The pictures have this size; under his there is an empty strip
                self[CLIPPING + ".SpriteCharacter"].updateWithFile(PLACES[self.rewardData.ssrData.roleID], cc.Rect(0, 0, 2048, 1996))"""
    old = [("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("PRECALL", 1), ("CALL", 1), ("RETURN_VALUE", 0)]
    chosen = [("LOAD_FAST", "self"), ("LOAD_ATTR", "selectedRoleID")]
    known = function(
        table, "<module>", (), ("RESUME", 0), ("LOAD_CONST", 0), ("LOAD_CONST", ("CharacterUtil",)), ("IMPORT_NAME", "NewGUI.GUIView.CharacterUI"),
        ("IMPORT_FROM", "CharacterUtil"), ("LOAD_ATTR", "CONSTELLATION_ITEM_ID_TO_ROLE_ID"),
        *call("update", ("LOAD_CONST", {osiris.SELF: osiris.ROLE, osiris.CRYSTAL: osiris.ROLE})), ("POP_TOP", 0), ("LOAD_CONST", None), ("RETURN_VALUE", 0))
    suffix = function(
        table, "suffix", ("self", "old"), ("RESUME", 0), *chosen, ("LOAD_CONST", osiris.ROLE), ("COMPARE_OP", "=="),
        ("POP_JUMP_FORWARD_IF_FALSE", "other"), ("LOAD_CONST", BANNER[1:]), ("RETURN_VALUE", 0), "other", *old)
    pictures, backs = {osiris.ROLE: picture, BANNER: BANNER_PICTURE}, {osiris.ROLE: SUN, BANNER: BANNER_BACK}
    builtins = [("LOAD_CONST", 0), ("LOAD_CONST", None), ("IMPORT_NAME", "builtins")]

    def load(widget, path, names, role):
        return [*builtins, *call("LOAD_UI_TEXTURE", ("LOAD_FAST", widget), ("LOAD_CONST", path), ("BINARY_SUBSCR", 0),
                                 ("LOAD_CONST", names), *role, ("BINARY_SUBSCR", 0), count=2), ("POP_TOP", 0)]

    def place(arguments, path, role, *first):
        """first: what has to be true before one can ask for the character."""
        path, places = path + "NodeRole.PanelSsr.ClippingCharacter" + SLOT, {osiris.ROLE: picture + ".png", SLOT: f"gacha_yx_{SLOT}.png"}
        return function(
            table, "place", (*arguments, "old"), ("RESUME", 0), ("PUSH_NULL", 0), ("LOAD_FAST", "old"), *[("LOAD_FAST", name) for name in arguments],
            ("PRECALL", len(arguments)), ("CALL", len(arguments)), ("POP_TOP", 0), *first, *role, ("LOAD_CONST", tuple(places)), ("CONTAINS_OP", 0),
            ("POP_JUMP_FORWARD_IF_FALSE", "end"), ("LOAD_FAST", "self"), ("LOAD_CONST", path), ("BINARY_SUBSCR", 0),
            *call("setVisible", ("LOAD_CONST", True)), ("POP_TOP", 0),
            ("LOAD_FAST", "self"), ("LOAD_CONST", path + ".SpriteCharacter"), ("BINARY_SUBSCR", 0),
            *call("updateWithFile", ("LOAD_CONST", places), *role, ("BINARY_SUBSCR", 0), ("LOAD_CONST", 0), ("LOAD_CONST", None), ("IMPORT_NAME", "cc"),
                  *call("Rect", *[("LOAD_CONST", number) for number in (0, 0, 2048, 1996)]), count=2), ("POP_TOP", 0),
            "end", ("LOAD_CONST", None), ("RETURN_VALUE", 0))
    mythic = [("LOAD_FAST", "self"), ("LOAD_ATTR", "rewardData"), ("LOAD_ATTR", "ssrData")]
    shown = function(
        table, "shown", ("self", "node", "old"), ("RESUME", 0), ("PUSH_NULL", 0), ("LOAD_FAST", "old"), ("LOAD_FAST", "self"), ("LOAD_FAST", "node"),
        ("PRECALL", 2), ("CALL", 2), ("POP_TOP", 0), *chosen, ("LOAD_CONST", tuple(pictures)), ("CONTAINS_OP", 0),
        ("POP_JUMP_FORWARD_IF_FALSE", "end"), *load("node", "*ImgRole", pictures, chosen), *load("node", "*ImgBg", backs, chosen),
        "end", ("LOAD_CONST", None), ("RETURN_VALUE", 0))
    montage = function(
        table, "montage", ("self", "old"), ("RESUME", 0), ("LOAD_FAST", "self"), ("LOAD_ATTR", "rewardData"), ("LOAD_ATTR", "roleID"),
        ("LOAD_CONST", osiris.ROLE), ("COMPARE_OP", "=="), ("POP_JUMP_FORWARD_IF_FALSE", "other"),
        ("LOAD_FAST", "self"), *call("StopRewardMontage"), ("RETURN_VALUE", 0), "other", *old)
    return [known, replace(table, "GachaOptionalBannerUI", "GachaOptionalBannerUI", "GetBgFileSuffix", suffix),
            replace(table, "GachaOptionalBannerUI", "GachaOptionalBannerUI", "OnBgNodeCreated", shown),
            replace(table, "GachaPopMainUI", "GachaRewardBaseUI", "_TryPlayMontage", montage),
            replace(table, "GachaPopMainUI", "GachaRewardBaseUI", "_SetSSRInfo", place(
                ("self",), "NodeSsr.", [*mythic, ("LOAD_ATTR", "roleID")], *mythic, ("POP_JUMP_FORWARD_IF_FALSE", "end"))),
            replace(table, "GachaRewardUI", "GachaSSRItemUI", "SetData", place(("self", "data"), "", [("LOAD_FAST", "self"), ("LOAD_ATTR", "roleID")]))]


def preparing():
    return os.environ.get("DRGATE_PREPARE") == "1"


def rows(new):
    """More rows in the client's tables: {table: [(key of the row it is like, its own key, what is different)]}. The client's own way for it:

        CommonUtil.BeforeHotfixData()  # its tables cannot be changed otherwise
        table.Data[key] = {**table.Data[like], **row}
        table.roleToFragment[row["roleId"]] = key  # only RoleFragmentData, which has its rows a second time, by character
        CAReleaseUtils.AfterHotfix(table)  # forget which rows are published, as it was found out before
        CommonUtil.AfterHotfixData()

    Not while tools/prepare.py reads the tables (DRGATE_PREPARE=1): a changed row is not where the others are, and it would read nonsense."""
    table = opnames()
    if not table or preparing():
        return []

    def module(package, name):
        return [("LOAD_CONST", 0), ("LOAD_CONST", (name,)), ("IMPORT_NAME", package), ("IMPORT_FROM", name), ("STORE_NAME", name), ("POP_TOP", 0)]

    def data(name):
        return [("LOAD_NAME", name), ("LOAD_ATTR", "Data")]
    bodies = [function(
        table, "<module>", (), ("RESUME", 0), *module("Public.Utils", "CommonUtil"), *module("Universal.UPublic", "CAReleaseUtils"),
        *module(".".join(["Data", *folder]), name),
        ("LOAD_NAME", "CommonUtil"), *call("BeforeHotfixData"), ("POP_TOP", 0),
        ("BUILD_MAP", 0), *data(name), ("LOAD_CONST", like), ("BINARY_SUBSCR", 0), ("DICT_UPDATE", 1), ("LOAD_CONST", row), ("DICT_UPDATE", 1),
        *data(name), ("LOAD_CONST", key), ("STORE_SUBSCR", 0),
        *([("LOAD_CONST", key), ("LOAD_NAME", name), ("LOAD_ATTR", "roleToFragment"), ("LOAD_CONST", row["roleId"]), ("STORE_SUBSCR", 0)]
          if name == "RoleFragmentData" else []),
        ("LOAD_NAME", "CAReleaseUtils"), *call("AfterHotfix", ("LOAD_NAME", name)), ("POP_TOP", 0),
        ("LOAD_NAME", "CommonUtil"), *call("AfterHotfixData"), ("POP_TOP", 0), ("LOAD_CONST", None), ("RETURN_VALUE", 0))
        for path, more in new.items() for *folder, name in [path.split("/")] for like, key, row in more]
    if any(key == "h113" for _, key, _ in new.get("RoleData", ())):
        bodies.extend(osiris_preview_role(table))
        bodies.extend((*osiris_result(table), osiris_film(table), *osiris_films(table), osiris_hover(table), osiris_float(table), osiris_mark_place(table),
                       *osiris_ghost(table), *osiris_texts(table), osiris_signature(table)))
    if any("newRoleIcon" in row for _, _, row in new.get("RoleData", ())):
        bodies.extend((osiris_small_picture(table), osiris_moving_picture(table), osiris_ring(table)))
    if new.get("GachaPoolData"):
        bodies.extend(osiris_draw_pictures(table))
        bodies.extend(osiris_draws(table, osiris.PICTURES["gachaImage"] if osiris.has_pictures() else "gacha_yx_" + osiris.LIKE))
    return bodies



def load(module):
    """The client imports a module that it would only load later: a table, for tools/livetable.py."""
    table = opnames()
    return [function(table, "<module>", (), ("RESUME", 0), ("LOAD_CONST", 0), ("LOAD_CONST", None), ("IMPORT_NAME", module), ("POP_TOP", 0),
                     ("LOAD_CONST", None), ("RETURN_VALUE", 0))] if table else []


def send(session, bodies, eid=None):
    """eid: the account, for what the client has to know before there is a player."""
    if not bodies and not preparing():
        session.log("runtime/opmap.json is missing (tools/opmap.py makes it): the client keeps its own text")
    for body in bodies:  # one by one: one that fails does not stop the others
        session.entity_call("Hotfix", [[base64.b64encode(bytes(16) + body).decode()]], eid=eid or session.avatar_id)
