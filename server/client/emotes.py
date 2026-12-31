"""The half of the emotes of one's own that runs inside the client. server/emotes.py sends it (as emotes.json, which tools/clientmods.py makes from this
file), and after that only short messages: LKE('{"do": ["emote", "/sdcard/lightkeeper_emote.bin"]}'). It does three things: it moves the bones of a character,
it has a tab on the game's page for the looks of a character, and it lets the game's own quick menu have these emotes. Nothing of the game is changed on the
disk, and all of it is gone when the game ends. Its Python knows no `~x`, no `+x` and no `a, *b = c` (clientcode.py)."""


def _install():
    import builtins
    import json
    import time

    import Core.Timer.FrameTimerManager as FrameTimer
    import Game.Game as G
    import MType

    old = builtins.__dict__.get("LKE_STATE")
    if old:  # an older one of ours is still running
        old["over"] = True
        try:
            old["stop"]()
        except BaseException:  # noqa: BLE001
            pass
    # dances: what there is, [[number, name, what stands under it]]; known: the same by number; dance: the last one that he chose on the page
    mem = {"over": False, "errors": 0, "emote": None, "way": None, "dances": [], "known": {}, "dance": 0, "page": []}
    V = MType.Vector3

    def answer(**what):
        """To the server (emotes.answered), with a call that it knows."""
        try:
            G.Player.server.CallServer("Recharge.CheckRechargeValid", "lightkeeper emotes", json.dumps(what), 0)
        except BaseException:  # noqa: BLE001
            pass

    def save(path, text, how="w"):
        try:
            f = open(path, how)
            f.write(text)
            f.close()
        except BaseException:  # noqa: BLE001
            pass

    def note(what):
        """The first few errors go to the server, and to a file."""
        mem["errors"] += 1
        if mem["errors"] <= 12:
            import traceback
            text = what + "\n" + traceback.format_exc()
            answer(error=text[-1500:])
            save("/sdcard/lightkeeper_emotes.log", text + "\n", "a" if mem["errors"] > 1 else "w")

    def tip(text):
        """A line of the game's own kind on the screen."""
        import NewGUI.GUITools.SmallTipsTools as Tips
        Tips.ShowCommonTip(text)

    def trouble(text, **more):
        """Why one does not play: for him, and for the log of the server."""
        answer(emote=text, **more)
        try:
            tip(text)
        except BaseException:  # noqa: BLE001
            note("tip")

    # ---- emotes of the player's own (server/emotes.py) ----
    TURNED = MType.Matrix4x3  # rows: where the x, y and z of a bone point

    def matrix(x, y, z, at=None):
        m = TURNED()
        m.x_axis, m.y_axis, m.z_axis = V(*x), V(*y), V(*z)
        m.translation = V(at.x, at.y, at.z) if at is not None else V(0.0, 0.0, 0.0)
        return m

    def rows_of(m):
        return [(v.x, v.y, v.z) for v in (m.x_axis, m.y_axis, m.z_axis)]

    def flipped(m):
        """The inverse of a turn, without the place."""
        a, b, c = rows_of(m)
        return matrix((a[0], b[0], c[0]), (a[1], b[1], c[1]), (a[2], b[2], c[2]))

    def dot(a, b):
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

    def crossed(a, b):
        return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]

    def unit(a, other=(1.0, 0.0, 0.0)):
        size = dot(a, a) ** 0.5
        return (a[0] / size, a[1] / size, a[2] / size) if size > 1e-6 else other

    def framed(along, front):
        """Three directions at right angles: along the bone, its front, and the third one."""
        along = unit(along)
        much = dot(front, along)
        front = unit((front[0] - much * along[0], front[1] - much * along[1], front[2] - much * along[2]), (along[1], along[2], along[0]))
        return along, front, crossed(along, front)

    def nearest(v):
        """The axis that is closest to it."""
        n = max((0, 1, 2), key=lambda k: abs(v[k]))
        return tuple((1.0 if v[k] > 0 else -1.0) if k == n else 0.0 for k in (0, 1, 2))

    def skeleton(p):
        """What the bones of the character are called, and which is which: {ours: number}. By name where that is clear, else by what hangs on what."""
        import re
        actor = p.instance.Skeleton
        names, above = [str(n) for n in actor.GetPoseBones()], [int(n) for n in actor.GetPoseBoneParentIds()]
        low = [n.lower() for n in names]

        def one(*patterns):
            for pattern in patterns:
                for n, name in enumerate(low):
                    if re.fullmatch(pattern, name):
                        return n
            return None

        def chain(n):
            found = []
            while n is not None and 0 <= n < len(above) and n not in found:
                found.append(n)
                n = above[n]
            return found
        extra = re.compile("twist|roll|null|helper|corr|ik|fix|cloth|dyn")
        got = {"pelvis": one("b_pelvis", ".*pelvis", ".*hips?"), "head": one("b_head", ".*[ _]head", "head")}
        if got["pelvis"] is None or got["head"] is None:
            raise ValueError("no pelvis or head: " + ", ".join(names[:40]))
        trunk = chain(got["head"])
        middle = [n for n in trunk[1:trunk.index(got["pelvis"])] if not extra.search(low[n])] if got["pelvis"] in trunk else \
            [n for n in trunk[1:] if "spine" in low[n]]
        necks = [n for n in middle if "neck" in low[n]]
        got["necks"] = necks
        got["spines"] = [n for n in middle if n not in necks][::-1]
        for side, word in ("l", "(l|left)"), ("r", "(r|right)"):
            hand, foot = one(f"b_{side}_hand", f".*[ _]{word}[ _]?hand"), one(f"b_{side}_foot", f".*[ _]{word}[ _]?foot")
            if hand is None or foot is None:
                raise ValueError("no hand or foot: " + ", ".join(names[:60]))
            arm = [n for n in chain(hand)[1:] if n not in trunk and not extra.search(low[n])]
            leg = [n for n in chain(foot)[1:] if n not in trunk and not extra.search(low[n])]
            if len(arm) < 2 or len(leg) < 2:
                raise ValueError(f"arm {[names[n] for n in arm]}, leg {[names[n] for n in leg]}")
            got.update({f"{side}_hand": hand, f"{side}_fore": arm[0], f"{side}_upper": arm[1], f"{side}_foot": foot, f"{side}_calf": leg[0], f"{side}_thigh": leg[1]})
            if len(arm) > 2:
                got[f"{side}_clav"] = arm[2]
            toe = [n for n in range(len(above)) if above[n] == foot and re.search("toe|ball", low[n]) and not extra.search(low[n])]
            if toe:
                got[f"{side}_toe"] = toe[0]
            for finger in "index", "pinky", "middle":
                there = [n for n in range(len(above)) if re.search(finger, low[n]) and hand in chain(n)]
                if there:
                    got[f"{side}_{finger}"] = min(there, key=lambda n: len(chain(n)))
        return names, above, got

    def standing(p, names):
        """Where the bones are now, as seen by the character: {number: matrix}."""
        actor, found = p.instance.Skeleton, {}
        whole = p.instance.Transform
        for n, name in enumerate(names):
            found[n] = actor.GetBoneTransform(name)
        return found, whole

    def seen_from(found, whole, pelvis):
        """The same, if the game has told where they are in the world."""
        a, b = found[pelvis].translation, whole.translation
        away = ((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2) ** 0.5
        if away < 3.0 and (b.x ** 2 + b.y ** 2 + b.z ** 2) ** 0.5 > 6.0:
            back = whole.inverse
            return {n: m * back for n, m in found.items()}
        return found

    def facing(got, now):
        """For each of our bones, its own axes that point along it, to its front and to the third side; and left, up and forward of the character."""
        def spot(n):
            v = now[n].translation
            return v.x, v.y, v.z

        def way(a, b):
            a, b = spot(a), spot(b)
            return b[0] - a[0], b[1] - a[1], b[2] - a[2]
        up = nearest(way(got["pelvis"], got["head"]))
        left = way(got["r_thigh"], got["l_thigh"])
        left = nearest(tuple(0.0 if up[k] else left[k] for k in (0, 1, 2)))
        ahead = [0.0, 0.0, 0.0]
        for side in "lr":
            step = way(got[f"{side}_foot"], got[f"{side}_toe"]) if f"{side}_toe" in got else (0.0, 0.0, 0.0)
            bend = way(got[f"{side}_thigh"], got[f"{side}_calf"])
            whole_leg = way(got[f"{side}_thigh"], got[f"{side}_foot"])
            much = dot(bend, whole_leg) / max(1e-6, dot(whole_leg, whole_leg))
            for k in (0, 1, 2):  # the toes and the knees are in front
                ahead[k] += step[k] + bend[k] - much * whole_leg[k]
        forward = nearest(tuple(0.0 if up[k] or left[k] else ahead[k] for k in (0, 1, 2)))
        axes = {}

        def learn(bone, n, along, front):
            to = rows_of(now[n])

            def own(v):
                return tuple(dot(v, row) for row in to)
            along, front = unit(own(along)), unit(own(front))
            if max(abs(v) for v in along) > 0.985:  # most bones lie along one of their axes
                along = nearest(along)
                front = nearest(tuple(0.0 if along[k] else front[k] for k in (0, 1, 2)))
            axes[bone] = n, framed(along, front)
        learn("pelvis", got["pelvis"], up, forward)
        for k, n in enumerate(got["spines"]):
            learn(f"spines{k}", n, up, forward)
        for k, n in enumerate(got["necks"]):
            learn(f"necks{k}", n, up, forward)
        learn("head", got["head"], up, forward)
        for side in "lr":
            if f"{side}_clav" in got:
                learn(f"{side}_clav", got[f"{side}_clav"], way(got[f"{side}_clav"], got[f"{side}_upper"]), forward)
            for a, b, c, sign in ("upper", "fore", "hand", 1.0), ("thigh", "calf", "foot", -1.0):
                one, two = unit(way(got[f"{side}_{a}"], got[f"{side}_{b}"])), unit(way(got[f"{side}_{b}"], got[f"{side}_{c}"]))
                much = dot(one, two)
                bent = tuple(sign * (two[k] - much * one[k]) for k in (0, 1, 2))
                if dot(bent, bent) < 0.0225:  # straight: it does not say which way it bends
                    bent = forward
                hinge = crossed(one, bent)
                learn(f"{side}_{a}", got[f"{side}_{a}"], one, bent)
                learn(f"{side}_{b}", got[f"{side}_{b}"], two, crossed(hinge, two))
            fore = way(got[f"{side}_fore"], got[f"{side}_hand"])
            along = way(got[f"{side}_hand"], got[f"{side}_middle"]) if f"{side}_middle" in got else fore
            front = way(got[f"{side}_pinky"], got[f"{side}_index"]) if f"{side}_pinky" in got and f"{side}_index" in got else forward
            learn(f"{side}_hand", got[f"{side}_hand"], along, front)
            step = way(got[f"{side}_foot"], got[f"{side}_toe"]) if f"{side}_toe" in got else forward
            learn(f"{side}_foot", got[f"{side}_foot"], step, up)
            if f"{side}_toe" in got:
                learn(f"{side}_toe", got[f"{side}_toe"], step, up)
        return axes, (left, up, forward)

    def locals_of(now, above, which):
        return {n: now[n] * now[above[n]].inverse if above[n] in now else now[n] for n in which}

    # What the game may do with a change to a bone (`change`), whose place to its parent was `was`; the other way round it is `needed`
    WAYS = {"set": (lambda change, was: change, lambda goal, was: goal),
            "before": (lambda change, was: change * was, lambda goal, was: goal * was.inverse),
            "after": (lambda change, was: was * change, lambda goal, was: was.inverse * goal)}

    def turned_off(a, b):
        return max(abs(x - y) for one, two in zip(rows_of(a), rows_of(b)) for x, y in zip(one, two))

    def moved_off(a, b):
        """The same for their places, in parts of the length of the bone, at most 1."""
        a, b = a.translation, b.translation
        long = (b.x ** 2 + b.y ** 2 + b.z ** 2) ** 0.5
        return min(1.0, ((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2) ** 0.5 / max(0.01, long))

    def emote_report(e, **more):
        """For whoever has to find out why it looks wrong: a file next to the log."""
        try:
            book = {"names": e.get("names"), "above": e.get("above"), "got": e.get("got"), "way": mem["way"],
                    "axes": {k: [n, a] for k, (n, a) in e.get("axes", {}).items()}, "self": e.get("self"),
                    "pose": {n: rows_of(m) + [(m.translation.x, m.translation.y, m.translation.z)] for n, m in e.get("base", {}).items()}}
            book.update(more)
            save("/sdcard/lightkeeper_emote_report.json", json.dumps(book))
        except BaseException:  # noqa: BLE001
            pass

    def emote(p, path, where=None):
        """Begins with the one in that file; without a file: ends. where: "page" for the character on the page Appearance."""
        settle()
        if where == "page":
            u = appearance()
            if path and (u is None or not on_ours(u)):  # he has gone on in the meantime
                return
            p = u and doll(u)
        if not path or p is None:
            return
        import struct
        f = open(path, "rb")
        data = f.read()
        f.close()
        fps, frames, loop, bones = struct.unpack_from("<f3I", data, 8)
        line = struct.Struct("<%dh" % (3 + 6 * bones))
        if data[:5] != b"LKEM1" or len(data) < 24 + frames * line.size:
            raise ValueError("the file of the emote is not whole")
        mem["emote"] = {"data": data, "line": line, "fps": fps, "frames": frames, "loop": loop, "player": p, "state": "look", "since": time.time(), "tries": 0,
                        "page": where == "page"}

    def settle():
        """The character moves by himself again."""
        e, mem["emote"] = mem["emote"], None
        if e and e.get("modifier") is not None:
            try:
                e["modifier"].RemoveAll()
                if e.get("before") is not None:
                    e["actor"].SetPoseModifier(e["before"])
            except BaseException:  # noqa: BLE001
                note("emote ends")

    ORDER = ("pelvis", "spine0", "spine1", "spine2", "spine3", "neck", "head") + tuple(
        side + "_" + bone for side in "lr" for bone in ("clav", "upper", "fore", "hand", "thigh", "calf", "foot", "toe"))

    def dance(p, now):
        """One frame of it."""
        e = mem["emote"]
        if not e:
            return
        if e["page"]:  # the one on the page, as long as he looks at it
            u = appearance()
            p = doll(u) if u is not None and on_ours(u) else None
            if p is None:
                return settle()
        actor = p.instance.Skeleton
        if actor is None:
            trouble("Your character is not there yet. Try again in a moment")
            return settle()
        if p is not e["player"] or e.get("actor", actor) is not actor and e["state"] != "look":
            return settle()
        try:
            if e["state"] == "look":
                import MCharacter
                import MObject
                e["actor"] = actor
                e["names"], e["above"], e["got"] = skeleton(p)
                if not mem["way"]:
                    for name in e["names"]:
                        MCharacter.RegisterLocalPoseModifierBoneName(name)
                found, whole = standing(p, e["names"])
                e["base"] = seen_from(found, whole, e["got"]["pelvis"])
                e["axes"], e["self"] = facing(e["got"], e["base"])
                e["place"] = p.instance.Translation
                e["was"] = locals_of(e["base"], e["above"], range(len(e["names"])))
                e["before"] = actor.GetPoseModifier()
                e["modifier"] = MObject.CreateObject("LocalPoseModifier")
                actor.SetPoseModifier(e["modifier"])
                e.update(state="try" if mem["way"] is None else "play", since=now, count=0)
                if e["state"] == "try":  # nobody has written down what the game does with a change: so one bone is moved, to see it
                    # One that lies much turned to its parent: with a straight one, the ways differ only in the place
                    n = e["bone"] = max((e["got"][f"{side}_{bone}"] for side in "lr" for bone in ("fore", "upper", "calf", "thigh")),
                                        key=lambda n: round(min(1.0, turned_off(e["was"][n], TURNED())), 1))
                    e["test"] = matrix((0.8253, 0.4755, -0.3047), (-0.3047, 0.8253, 0.4755), (0.4755, -0.3047, 0.8253), e["was"][n].translation)
                    e["modifier"].SetBoneModifier(e["names"][n], e["test"])
                return None
            if e["state"] == "try":
                e["count"] += 1
                if e["count"] < 5:
                    return None
                found, whole = standing(p, e["names"])
                n = e["bone"]
                seen = locals_of(seen_from(found, whole, e["got"]["pelvis"]), e["above"], [n])[n]
                off = {name: round(turned_off(seen, how[0](e["test"], e["was"][n])), 3) for name, how in WAYS.items()}
                still = round(turned_off(seen, e["was"][n]), 3)
                sure = {name: off[name] + 0.3 * moved_off(seen, how[0](e["test"], e["was"][n])) for name, how in WAYS.items()}
                best = min(sure, key=sure.get)
                e["modifier"].RemoveAll()
                if off[best] < 0.2 and still > 0.2:
                    mem["way"] = best
                    emote_report(e, off=off, still=still)
                    e.update(state="play", since=now)
                    return None
                e["tries"] += 1
                if e["tries"] < 3:
                    e.update(state="look")
                    if e["before"] is not None:
                        actor.SetPoseModifier(e["before"])
                    return None
                emote_report(e, off=off, still=still)
                trouble("The game did not move the way it should. Please send lightkeeper_emote_report.json", detail=str((off, still)))
                return settle()
            here, there = p.instance.Translation, e["place"]
            if (here.x - there.x) ** 2 + (here.z - there.z) ** 2 > 0.16 or abs(here.y - there.y) > 0.6:
                return settle()
            play(e, now)
        except BaseException:
            settle()
            trouble("That did not work. The log says why")
            raise

    def play(e, now):
        at = (now - e["since"]) * e["fps"]
        last = e["frames"] - 1
        if at > last and e["loop"] >= e["frames"]:  # once is enough
            return settle()
        if at > last:
            around = max(1, last - e["loop"])
            at = e["loop"] + (at - e["loop"]) % around
        first = min(int(at), last - 1)
        part = at - first
        a, b = (e["line"].unpack_from(e["data"], 24 + e["line"].size * n) for n in (first, first + 1))
        blend = min(1.0, (now - e["since"]) / 0.3)
        numbers = [(x + (y - x) * part) / 16384.0 for x, y in zip(a, b)]
        left, up, forward = e["self"]

        def world(k):
            x, y, z = numbers[k:k + 3]
            return tuple(x * left[i] + y * up[i] + z * forward[i] for i in (0, 1, 2))

        def goal(name):
            k = 3 + 6 * ORDER.index(name)
            return world(k), world(k + 3)
        spines, necks, goals = e["got"]["spines"], e["got"]["necks"], {}
        for bone, (n, own) in e["axes"].items():
            if bone.startswith("spines"):
                k = int(bone[6:]) / max(1, len(spines) - 1) * 3 if len(spines) > 1 else 3.0
                one, two, much = goal("spine%d" % int(k)), goal("spine%d" % min(3, int(k) + 1)), k - int(k)
                way = tuple(tuple(x + (y - x) * much for x, y in zip(u, v)) for u, v in zip(one, two))
            else:
                way = goal("neck" if bone.startswith("necks") else bone)
            goals[n] = own, way
        base, was, above, done, change = e["base"], e["was"], e["above"], {}, WAYS[mem["way"]][1]
        hip = e["got"]["pelvis"]
        tall = abs(dot(tuple((base[hip].translation.x - base[e["got"]["l_foot"]].translation.x, base[hip].translation.y - base[e["got"]["l_foot"]].translation.y,
                              base[hip].translation.z - base[e["got"]["l_foot"]].translation.z)), up))

        def place(n):
            """Where this bone is now, with all that it hangs on."""
            if n in done:
                return done[n]
            parent = above[n]
            over = place(parent) if parent in base else None
            if n not in goals:
                done[n] = was[n] * over if over is not None else was[n]
                return done[n]
            own, (along, front) = goals[n]
            if blend < 1.0:
                m = rows_of(base[n])
                old = [tuple(sum(v[i] * m[i][k] for i in (0, 1, 2)) for k in (0, 1, 2)) for v in own[:2]]
                along = tuple(x + (y - x) * blend for x, y in zip(old[0], along))
                front = tuple(x + (y - x) * blend for x, y in zip(old[1], front))
            turned = flipped(matrix(*own)) * matrix(*framed(along, front))
            local = turned * flipped(over) if over is not None else turned
            t = was[n].translation
            local.translation = V(t.x, t.y, t.z)
            if n == hip:
                moved = world(0)
                moved = V(*(v * 2.0 * tall * blend for v in moved))
                if over is not None:
                    moved = flipped(over).transform_v(moved)
                local.translation = V(t.x + moved.x, t.y + moved.y, t.z + moved.z)
            done[n] = local * over if over is not None else local
            e["modifier"].SetBoneModifier(e["names"][n], change(local, was[n]))
            return done[n]
        for n in goals:
            place(n)

    # ---- the tab with them on the game's own page (Characters, Appearance, the emotes), next to Quick and Victory ----
    # The page (CharacterExteriorMainNewUI) keeps in _emoteTabType which tab is open: 0 that of the AI, which is switched off, 1 Quick, 2 Victory. Ours is
    # 3. What the page does for a tab goes by that number, so for ours it is done here, with the page's own parts.
    TAB, LINES = 3, 3

    def appearance():
        """The page, if it is open."""
        proxies = G.ProxyMgr
        proxy = proxies.GetProxy(proxies.ProxyEnum.CharacterExteriorMainNewUIProxy)
        return proxy._uiInstance if proxy is not None and proxy.IsOpen() else None

    def on_ours(u):
        import NewGUI.GUIView.CharacterExteriorUI.ExteriorUitls as Kinds
        return u._nodeTabType == Kinds.ListTypeEnum.Emote and u._emoteTabType == TAB

    def doll(u):
        """The character who stands there, once he is loaded."""
        actor = u.viceWorld.mainActors.get("role")
        body = getattr(actor, "instance", None)
        return actor if body is not None and body.Skeleton is not None else None

    def dances(p, found):
        """What there is: [[number, name, what stands under it]]. The number stands for it wherever the game has one for an emote; None: a file that
        cannot be read."""
        mem["dances"], mem["known"] = found, {one[0]: one for one in found if one[0]}
        u = appearance()
        if u is not None and on_ours(u):
            u._RefreshScrollData()

    def put(owner, name, new):
        """Something of the client becomes ours, until tab_away."""
        mem["page"].append((owner, name, owner.__dict__.get(name)))
        setattr(owner, name, new)

    def game_page():
        """The game asks a few functions what a number is, and one plays it. With ours in them, its quick menu and the page where one sets that up have these
        emotes like its own."""
        import Component.PlayerAvatarComponent.PlayerBehavior as Behavior
        import NewGUI.GUIView.CharacterExteriorUI.CharacterExteriorEmoteUI as Setup
        import NewGUI.GUIView.CharacterExteriorUI.CharacterExteriorMainNewUI as Page
        items, tables, kind, setup = Page.ItemUtil, Page.CAReleaseUtils, Behavior.PlayerBehavior, Setup.CharacterExteriorEmoteUI
        PICTURE = "icon_item_random_l"  # the game's own for "any emote"

        def asked(owner, name, ours):
            old = getattr(owner, name)

            def new(number, *more, **others):
                one = mem["known"].get(number) if isinstance(number, int) else None
                return ours(one) if one else old(number, *more, **others)
            put(owner, name, new)
        asked(items, "GetItemName", lambda one: one[1])
        asked(items, "GetItemIcon", lambda one: PICTURE)
        asked(items, "GetItemQuality", lambda one: 4)
        asked(tables, "GetItemData", lambda one: {"itemID": one[0], "name": one[1], "desc": one[2], "icon": PICTURE, "quality": 4})
        play, turn = kind.PlayAnim, setup._OnChangeEmoteType

        def PlayAnim(self, index, emoteID=None):
            settle()
            number = emoteID or self.entity.Emote.GetEmoteID(index)
            if number not in mem["known"]:
                return play(self, index, emoteID)
            state, states, orders = self.entity.State, Behavior.AvatarStateEnum, Behavior.StateCmdType
            if not state.IsInState(states.LowerIdle):  # as for the game's own: not while he runs
                return None
            if state.IsInState(states.Anim):
                state.Handle(orders.STOP_ANIM, {"emoteID": number})
            answer(pick=number, where="game")
            return None

        def _OnChangeEmoteType(self, tab):
            return turn(self, 1 if self.isEmote and tab == TAB else tab)  # ours go into the same places as those of Quick
        put(kind, "PlayAnim", PlayAnim)
        put(setup, "_OnChangeEmoteType", _OnChangeEmoteType)

    def hide(u, *names):
        for name in names:
            u[name].setVisible(False)

    def tab_page():
        import cc
        import ccui
        import NewGUI.GUIView.CharacterExteriorUI.CharacterExteriorMainNewUI as Page
        import NewGUI.GUIView.CharacterExteriorUI.ExteriorUitls as Kinds
        import NewGUI.GUIView.CharacterExteriorUI.PartUIItem as Tile
        kind, tile, types = Page.CharacterExteriorMainNewUI, Tile.PartUIItem, Kinds.ListTypeEnum
        olds = {name: getattr(kind, name) for name in ("OnUIShow", "_OnClickEmoteTab", "_RefreshScrollData", "_RefreshScrollSelectItem", "_OnEmoteItemCallback",
                                                       "_RefreshLeftInfo", "_RefreshRightBtnState", "_OnClickBtnEnterBig", "_OnSlotEmotesChanged")}
        paint = tile.SetData

        def as_quick(self, name, *more):
            """What the page does for the tab Quick, with ours in it."""
            self._emoteTabType = 1
            try:
                return olds[name](self, *more)
            finally:
                self._emoteTabType = TAB

        def add_tab(u):
            tab = u._emoteTab
            rows = list(tab.realDataList)
            if rows and rows[-1]["tabItemID"] != "lightkeeper":
                last = dict(rows[-1].items())
                last["tabItemID"], last["itemIDData"] = "lightkeeper", dict(last["itemIDData"].items())
                last["itemIDData"]["tabItemName"], last["itemIDData"]["tabItemID"] = "Custom", "lightkeeper"
                rows.append(last)
                for row in rows:
                    row["extraTData"] = {"contentSize": cc.Size(520.0 / len(rows), 76)}
                tab.realDataList = rows
                tab.scrollTab.SetData(rows)
            tab.callback = u._OnClickEmoteTab  # the page may be older than this
            u.btnEnterBig.ResetCallback(u._OnClickBtnEnterBig)

        def OnUIShow(self, args):
            try:
                add_tab(self)
            except BaseException:  # noqa: BLE001  the page has to open all the same
                note("emote tab")
            return olds["OnUIShow"](self, args)

        def _OnClickEmoteTab(self, index, *more):
            ours = index + (0 if G.ENABLE_AI_EMOTE else 1) == TAB
            if ours:
                self._curChooseEmoteIndex = mem["dance"]
            return olds["_OnClickEmoteTab"](self, index, *more)

        def rows_for(u):
            slots, emotes = Page.CharacterUtil.GetRoleData(u.roleID)["roleEmoteSlots"], G.Player.Emote
            using = [emotes.GetEmoteIDByRoleEmoteSlots(slots, k, includeTemp=False)[0] for k in range(1, 10)]
            found = [{"type": types.VehicleFlame, "vehicleFlameID": 0, "emoteID": one[0] or -1, "quality": 4, "icon": None, "isUnlock": bool(one[0]),
                      "isEquipped": one[0] in using, "lightkeeper": one} for one in mem["dances"]]
            while len(found) < 4 * LINES or len(found) % LINES:
                found.append({"type": types.Emote, "emoteID": "empty"})
            for k, row in enumerate(found):
                row["count"] = k
            return found

        def _RefreshScrollData(self):
            if not on_ours(self):
                return olds["_RefreshScrollData"](self)
            self.sayHiCheckBox.setVisible(False)
            hide(self, "PanelList03.NodeBtnTips", "PanelList03.PanelListAI", "PanelList03.TxtDepict", "BtnAIUpload", "PanelLeft.PanelAI")
            self["PanelList03.PanelListCut"].setVisible(True)
            self._emoteData, self._refreshDataFlag[types.Emote] = rows_for(self), False
            if not (self._curChooseEmoteIndex or 0) < len(mem["dances"]):
                self._curChooseEmoteIndex = 0
            self._emoteScrollUI.SetData(self._emoteData)
            self._emoteScrollUI.JumpTo(self._curChooseEmoteIndex)
            self._emoteScrollUI.SelectItem(self._curChooseEmoteIndex)
            return None

        def _RefreshScrollSelectItem(self):
            if not on_ours(self):
                return olds["_RefreshScrollSelectItem"](self)
            return self._OnEmoteItemCallback(self._emoteData[self._curChooseEmoteIndex], self._curChooseEmoteIndex)

        def _OnEmoteItemCallback(self, data, index):
            if not on_ours(self):
                return olds["_OnEmoteItemCallback"](self, data, index)
            one = self._emoteData[index].get("lightkeeper")
            if not one:
                return None
            self._curChooseEmoteIndex = mem["dance"] = index
            self._RefreshLeftInfo()
            self._RefreshRightBtnState()
            if "role" in self.viceWorld.mainActors and self.viceWorld.mainActors["role"] is not None:
                self._SetAIEmoteEff(None)
                self._PlayAnim(one[0] or 0, None)  # he stands still: what he did before is over. And the places for the quick menu show it
            if one[0]:
                answer(pick=one[0], where="page")
            else:
                settle()
            return None

        def _RefreshLeftInfo(self):
            if not on_ours(self):
                return olds["_RefreshLeftInfo"](self)
            one = self._emoteData[self._curChooseEmoteIndex].get("lightkeeper") if self._emoteData else None
            hide(self, "ListBtn.Btn01", "ListBtn.Btn02", "ListBtn.Btn03", "ListBtn.Btn04", "ListBtn.Btn05", "PanelLeft.PanelInfo.PanelTop.ImgQuality",
                 "PanelLeft.PanelInfo.PanelCollect")
            self.vehicleRadar.Hide()
            self._scrollTag.setVisible(False)
            self["PanelLeft"].setVisible(bool(one) and not self.isInEmoteConfigMode and not self.isInRoleListUnfold)
            if one:
                self["PanelLeft.NodeInfo"].setVisible(True)
                name = self["PanelLeft.PanelInfo.PanelTop.TxtName"]
                name.setStringEx(one[1])
                name.setColor(cc.Color3B(255, 210, 122))
                self["PanelLeft.PanelInfo.TxtName"].setPositionY(24)
                self["PanelLeft.PanelInfo.TxtInfo"].setStringEx(one[2])
            return None

        def _RefreshRightBtnState(self):
            if not on_ours(self):
                return olds["_RefreshRightBtnState"](self)
            self["PanelBtnX2"].setVisible(False)
            for button in (self.btnEnter, self.btnDetail, self.btnDetailBig):
                button.setVisible(False)
            there = bool(mem["dances"]) and bool(mem["dances"][self._curChooseEmoteIndex][0]) and not self.isInEmoteConfigMode
            self.btnEnterBig.setVisible(there)
            if there:
                self.btnEnterBig.SetBgImageByButtonType(Page.ComUIButtonType.Main)
                self.btnEnterBig.SetStringByKey("TID_Character_Panel_PY_Exterior_Config")
            return None

        def _OnClickBtnEnterBig(self, *more):
            if not on_ours(self):
                return olds["_OnClickBtnEnterBig"](self, *more)
            return as_quick(self, "_OnClickBtnEnterBig", *more)

        def _OnSlotEmotesChanged(self, *more):
            return as_quick(self, "_OnSlotEmotesChanged", *more) if on_ours(self) else olds["_OnSlotEmotesChanged"](self, *more)

        def SetData(self, data):
            """A tile with a name on it instead of a picture. The tiles are used again for others."""
            done = paint(self, data)
            one, label = data.get("lightkeeper"), self.__dict__.get("lk_name")
            if label is None and one:
                size = self.getContentSize()
                label = self.__dict__["lk_name"] = ccui.Text.create("", "w9arial_en", 30)
                label.setTextHorizontalAlignment(1)
                label.setTextVerticalAlignment(1)
                label.setAnchorPoint(cc.Vec2(0.5, 0.5))
                label.setPosition(cc.Vec2(size.width / 2, size.height / 2))
                label.setTouchEnabled(False)
                label.setLocalZOrder(50)
                self.addChild(label)
            if label is not None:
                label.setVisible(bool(one))
                if one:  # the size comes after the text: before it, the text would stay in one line
                    size = self.getContentSize()
                    label.setStringEx(one[1])
                    label.ignoreContentAdaptWithSize(False)
                    label.setContentSize(cc.Size(size.width * 0.86, size.height * 0.8))
                    label.setAdaptive(True)  # a long one gets smaller letters
            return done
        news = {"OnUIShow": OnUIShow, "_OnClickEmoteTab": _OnClickEmoteTab, "_RefreshScrollData": _RefreshScrollData, "_RefreshScrollSelectItem": _RefreshScrollSelectItem,
                "_OnEmoteItemCallback": _OnEmoteItemCallback, "_RefreshLeftInfo": _RefreshLeftInfo, "_RefreshRightBtnState": _RefreshRightBtnState,
                "_OnClickBtnEnterBig": _OnClickBtnEnterBig, "_OnSlotEmotesChanged": _OnSlotEmotesChanged}
        for name, new in news.items():
            put(kind, name, new)
        put(tile, "SetData", SetData)

    def tab_away():
        for owner, name, old in reversed(mem["page"]):
            if old is None:
                delattr(owner, name)
            else:
                setattr(owner, name, old)
        mem["page"] = []

    DO = {"dances": dances, "emote": emote, "tip": lambda p, text: tip(text)}

    def step(dt=0.0):
        """In every picture."""
        p = G.Player
        if mem["over"] or p is None or getattr(p, "instance", None) is None:
            return
        try:
            dance(p, time.time())
        except BaseException:  # noqa: BLE001
            note("emote")

    def stop():
        settle()
        tab_away()
        FrameTimer.CancelFrameTimer(mem["timer"])

    def hear(text):
        """A message of the server."""
        try:
            todo = json.loads(text)["do"]
            DO[todo[0]](G.Player, *todo[1:])
        except BaseException:  # noqa: BLE001
            note("message " + text[:200])

    mem["stop"] = stop
    builtins.LKE_STATE, builtins.LKE = mem, hear
    mem["timer"] = FrameTimer.AddFrameTimer(step)
    for what, how in (("the game's own places for them", game_page), ("the tab", tab_page)):
        try:
            how()
        except BaseException:  # noqa: BLE001  the rest does not need it
            note(what)
    answer(alive=1)


def _begin():
    """The client says nothing about an error in what the server sends (PlayerAvatar.DoHotfix): so this does."""
    try:
        _install()
    except BaseException:  # noqa: BLE001
        import json
        import traceback

        import Game.Game as G
        G.Player.server.CallServer("Recharge.CheckRechargeValid", "lightkeeper emotes", json.dumps({"error": traceback.format_exc()[-1500:]}), 0)


_begin()
