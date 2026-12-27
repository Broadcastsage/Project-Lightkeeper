"""Bakes how Osiris stands on the character screen (runtime/osiris/preview.dat, docs/osiris.md) from the local rig and two CC0 clips.

The twelve seconds are those of the CN Character Lab by criersjs7030-ux (AGPL-3.0, see NOTICE.md): its profiles/h113/preview/motion.py and
profiles/h113/presentation/idle.h, written anew for our rig. It has the same joints, but not the Lab's stance, which comes from its own model: STANCE is ours.

blender -b model/osiris_rig.blend -P tools/osiris_preview.py -- KinemIQ_Free_Animations_CC0_GLB.zip runtime/osiris/preview.dat [picture.png]"""
import json
from math import atan2, asin, cos, pi, radians, sin
from pathlib import Path
import struct
import sys
from zipfile import ZipFile

import bpy
from mathutils import Matrix
import numpy as np

archive, output, *picture = map(Path, sys.argv[sys.argv.index("--") + 1:])
FPS, SECONDS, BONES = 30, 12, 68
GEM = 60 + 2 * 3 * 4 * 36  # vertices of the crystal: its sparks, its pieces and their dust; own_body.vert makes them from their number
X, Y, Z = np.eye(3)
AXES = np.array([[0, -1, 0, 0], [0, 0, 1, 0], [-1, 0, 0, 0], [0, 0, 0, 1.]])  # Blender's (+X forward, +Z up) -> the game's (+Y up, -Z forward)
TURN = 162 - 180  # degrees; the Lab's camera is on the other side
# Where an arm points while it hangs, and how far it is turned around itself (degrees). Of the left one; seen in the Lab's video
STANCE = {"upperarm": ((-.29, -.95, .05), 0.), "forearm": ((-.23, -.94, -.22), 0.), "hand": ((-.05, -.96, -.26), 0.)}
CURL = {"index": 3., "middle": 6., "ring": 8., "pinky": 9., "thumb": 3.}  # degrees more at each joint of a finger

slots = {"b_pelvis": 48, "b_spine_1": 4, "b_spine_2": 28, "b_spine_3": 42, "b_neck_1": 66, "b_neck_2": 13, "b_head": 12}
for side, arm, leg, finger in (
        ("l", (63, 49, 52, 27), (65, 39, 20, 60), (16, 0, 10, 24, 3, 26, 14, 46, 36, 40, 62, 58, 17, 18, 64)),
        ("r", (59, 22, 21, 25), (5, 11, 33, 41), (55, 2, 23, 7, 51, 47, 19, 50, 31, 9, 43, 1, 15, 34, 54))):
    slots |= {f"b_{side}_{limb}": slot for limb, slot in zip(("clav", "upperarm", "forearm", "hand", "thigh", "calf", "foot", "toe"), arm + leg)}
    slots |= {f"b_{side}_{name}_{1 + k}": finger[3 * i + k] for i, name in enumerate(("index", "middle", "pinky", "ring", "thumb")) for k in range(3)}


# ---- small geometry ----
def unit(a):
    return a / np.linalg.norm(a)


def turn(axis, angle):
    x, y, z = unit(np.asarray(axis, float)) * sin(angle / 2)
    w = cos(angle / 2)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def swing(a, b):
    a, b = unit(a), unit(b)
    axis = np.cross(a, b)
    return turn(axis, atan2(np.linalg.norm(axis), a @ b)) if np.linalg.norm(axis) > 1e-9 else np.eye(3)


def about(r, centre, move=0.):
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = r, centre + move - r @ centre
    return m


def smooth(a, b, t):
    t = min(1., max(0., (t - a) / (b - a)))
    return t * t * (3 - 2 * t)


def ease(t):
    t = min(1., max(0., t))
    return t * t * t * (10 + t * (6 * t - 15))


def window(t, a, b, c, d):
    return ease((t - a) / (b - a)) * ease((d - t) / (d - c))


def between(a, b, w):
    return unit(a * (1 - w) + b * w)


# ---- the clips ----
def clip(label):
    """Where each joint of a clip is, frame by frame."""
    with ZipFile(archive) as z:
        data = z.read(f"GLB/{label}.glb")
    size, = struct.unpack_from("<I", data, 12)
    scene, raw = json.loads(data[20:20 + size]), data[28 + size:]

    def values(i):
        a = scene["accessors"][i]
        at = scene["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)
        wide = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        return np.frombuffer(raw, "<f4", a["count"] * wide, at).reshape(-1, wide).astype(float)

    moves = scene["animations"][0]
    count = len(values(moves["samplers"][0]["input"]))
    keys = {(c["target"]["node"], c["target"]["path"]): values(moves["samplers"][c["sampler"]]["output"]) for c in moves["channels"]}
    places = {}

    def visit(i, parent):
        node = scene["nodes"][i]
        get = lambda key, usual: keys.get((i, key), np.tile(np.array(node.get(key, usual), float), (count, 1)))
        m = np.tile(np.eye(4), (count, 1, 1))
        for k, q in enumerate(get("rotation", [0, 0, 0, 1])):
            m[k, :3, :3] = np.array(Matrix.Identity(3)) if not q[:3].any() else turn(q[:3], 2 * atan2(np.linalg.norm(q[:3]), q[3]))
        m[:, :3, :3] *= get("scale", [1, 1, 1])[:, None, :]
        m[:, :3, 3] = get("translation", [0, 0, 0])
        world = parent @ m
        places[node["name"]] = world[:, :3, 3] * [-1., 1., -1.]  # a clip looks to +Z, he to -Z
        for child in node.get("children", []):
            visit(child, world)
    for i in scene["scenes"][scene.get("scene", 0)]["nodes"]:
        visit(i, np.eye(4))
    return places


def at(places, joint, phase):
    seq = places[joint]
    x = phase % 1 * (len(seq) - 1)
    i = int(x)
    return seq[i] * (1 - x + i) + seq[min(i + 1, len(seq) - 1)] * (x - i)


relaxed, talking = clip("Idle_relaxed"), clip("Idle_talking")

# ---- how he stands ----
rig = bpy.data.objects["rig"]
rest = {b.name: AXES[:3, :3] @ np.array(b.head_local) for b in rig.data.bones}
stance = {name: np.eye(4) for name in slots}
stance["b_neck_2"] = about(turn(Y, radians(5)), rest["b_head"])
stance["b_head"] = about(turn(Y, radians(12)) @ turn(X, radians(-3)), rest["b_head"])
for side, sign in (("l", 1), ("r", -1)):
    joint = {limb: rest[f"b_{side}_{limb}"] for limb in ("upperarm", "forearm", "hand", "middle_1", "index_1", "pinky_1")}
    parent, r = np.eye(4), np.eye(3)
    for limb, after in (("upperarm", "forearm"), ("forearm", "hand"), ("hand", "middle_1")):
        to, twist = STANCE[limb]
        to = unit(np.array(to) * [sign, 1, 1])
        r = turn(to, radians(twist * sign)) @ swing(r @ (joint[after] - joint[limb]), to) @ r
        here = (parent @ np.r_[joint[limb], 1])[:3]
        parent = stance[f"b_{side}_{limb}"] = about(r, joint[limb], here - joint[limb])
    palm = unit(np.cross(joint["middle_1"] - joint["hand"], joint["index_1"] - joint["pinky_1"])) * sign
    for name, curl in CURL.items():
        m = parent
        for k in (1, 2, 3):
            bone = rig.data.bones[f"b_{side}_{name}_{k}"]
            along = AXES[:3, :3] @ np.array(bone.tail_local - bone.head_local)
            m = stance[bone.name] = m @ about(turn(np.cross(along, palm), radians(curl)), rest[bone.name])
bones = {name: (stance[name] @ np.r_[place, 1])[:3] for name, place in rest.items()}


def group(name):
    part = name.split("_")
    if part[1] in "lr" and part[2] in ("upperarm", "forearm"):
        return name
    if part[1] in "lr" and part[2] in ("hand", *CURL):
        return f"b_{part[1]}_hand"
    return {"b_l_clav": "b_spine_3", "b_r_clav": "b_spine_3"}.get(name, name)


def body(t):
    """What moves each group from his stance at a time of the twelve seconds (motion.py, retarget)."""
    phase, q = t / 4, t * pi / 6
    breath = at(relaxed, "neck_01", phase) - relaxed["neck_01"][:-1].mean(axis=0)
    sway, lift, glance = sin(q - .8), window(t, 2.35, 4.18, 7.3, 9.42), window(t, 2.92, 4.84, 6.9, 8.62)
    move = breath * [.5, .85, .42] + [-.019 * sway, .002 * sin(2 * q), -.008 * lift]
    spine = lambda w: about(turn(Y, radians((2.5 * sway + 4 * lift) * w)) @ turn(X, radians((-1.5 * lift + .8 * sin(3 * q)) * w)), bones["b_spine_1"], move * w)
    chest = spine(1.)

    def look(w):
        yaw = (22 * glance - 10 * window(t, 9.1, 10.2, 10.55, 11.96) + 2 * sin(q)) * w
        nod = (-21 * glance + .9 * cos(2 * q) + 2 * window(t, 9.2, 10.2, 10.9, 11.9)) * w
        return chest @ about(turn(Y, radians(yaw)) @ turn(X, radians(nod)) @ turn(Z, radians(-2.7 * w * glance)), bones["b_neck_1"])
    moved = {"b_spine_1": spine(.24), "b_spine_2": spine(.65), "b_spine_3": chest, "b_neck_1": look(.17), "b_neck_2": look(.51), "b_head": look(1.)}
    for side in "lr":
        S, E, H, M, I, P = (bones[f"b_{side}_{k}"] for k in ("upperarm", "forearm", "hand", "middle_1", "index_1", "pinky_1"))
        vec = lambda source, when, child, parent: at(source, f"{child}_{side}", when) - at(source, f"{parent}_{side}", when)
        change = lambda child, parent: vec(relaxed, phase, child, parent) - vec(relaxed, 0., child, parent)
        weight = lift if side == "l" else 0.
        when = (t - 2.35) / (9.42 - 2.35)  # the left hand of the talking clip, once
        upper = between(unit(E - S + .78 * change("lowerarm", "upperarm")), unit(vec(talking, when, "lowerarm", "upperarm") + [-.005, .01, -.175]), weight)
        lower = between(unit(H - E + .84 * change("hand", "lowerarm")), unit(vec(talking, when, "hand", "lowerarm") + [.024, .102, -.018]), weight)
        out = turn(Z, radians(-4 - 5 * weight if side == "l" else 6))
        upper, lower = out @ upper, out @ lower
        r_up = swing(E - S, upper)
        r_low = swing(r_up @ (H - E), lower) @ r_up
        along = between(unit(r_low @ (M - H)), unit(vec(talking, when, "middle_01", "hand") + [.003, -.032, -.003]), weight)
        r_hand = swing(r_low @ (M - H), along) @ r_low
        if weight:  # the palm upwards
            palm = r_hand @ unit(np.cross(M - H, I - P))
            angle = atan2(along @ np.cross(palm, Y), palm @ Y) * weight * .89
            r_hand, r_low = turn(along, angle) @ r_hand, turn(lower, angle * .48) @ r_low
        elbow = S + r_up @ (E - S)
        wrist = elbow + r_low @ (H - E)
        moved |= {f"b_{side}_upperarm": chest @ about(r_up, S), f"b_{side}_forearm": chest @ about(r_low, E, elbow - E),
                  f"b_{side}_hand": chest @ about(r_hand, H, wrist - H)}
    return moved


def offer(pose, t):
    """The arm and the look more to the crystal, and the chin out of the collar (idle.h, offer_pose and fit_collar)."""
    w = smooth(2.35, 4.1, t) * (1 - smooth(7.3, 9.21, t))
    if w:
        joint = lambda name: (pose[name] @ np.r_[rest[name], 1])[:3]
        r = about(turn(Y, radians(32 * w)), joint("b_l_upperarm"))
        for name in pose:
            if group(name) in ("b_l_upperarm", "b_l_forearm", "b_l_hand"):
                pose[name] = r @ pose[name]
        neck = joint("b_neck_1")
        for name, yaw in (("b_neck_1", 2), ("b_neck_2", 6), ("b_head", 12)):
            pose[name] = about(turn(Y, radians(yaw * w)), neck) @ pose[name]
    active = smooth(2.35, 3.16, t) * (1 - smooth(8.35, 9.21, t))
    if active:
        chest = pose["b_spine_3"][:3, :3].copy()
        z = chest.T @ pose["b_head"][:3, 2]
        a = active * min(1.05, max(0., (atan2(z[0], z[2]) - radians(12)) / radians(35)))
        b = active * min(1.05, max(0., (asin(max(-1., min(1., z[1]))) - radians(2)) / radians(20)))
        for name, w in (("b_neck_1", .2), ("b_neck_2", .6), ("b_head", 1.)):
            pose[name] = pose[name] @ about(turn(X, radians(3 * w * b)), np.array([0., 1.67677, .004]))
            pose[name][:3, 3] += w * chest @ [.068 * a, .055 * (.6 * a + .4 * b), .014 * a]


frames = []
root = about(turn(Y, radians(TURN)), np.zeros(3))
for i in range(SECONDS * FPS):
    moved = body(i / FPS)
    pose = {name: root @ moved.get(group(name), np.eye(4)) @ stance[name] for name in slots}
    offer(pose, i / FPS)
    frames.append(pose)

poses = np.repeat(np.eye(4)[None, None, :3], BONES, axis=1).repeat(len(frames), axis=0)
for i, pose in enumerate(frames):
    for name, slot in slots.items():
        poses[i, slot] = pose[name][:3]
assert np.isfinite(poses).all() and abs(np.linalg.det(poses[..., :3]) - 1).max() < 1e-6
step = abs(np.diff(poses, axis=0, append=poses[:1])).max(axis=(1, 2, 3))
assert step.max() < .12, f"a jump of {step.max():.3f} after {step.argmax() / FPS:.2f} s"
with output.open("wb") as out:
    out.write(struct.pack("<5I", 0x3157504f, len(frames), FPS, GEM, GEM))
    out.write(poses.astype("<f4").tobytes())
    out.write(b"".join(struct.pack("<8f4B4BI", 0, 0, 0, 0, 1, 0, k, 0, 27, 0, 0, 0, 255, 0, 0, 0, 2048) for k in range(GEM)))
    out.write(np.arange(GEM, dtype="<u4").tobytes())
print(f"Preview: {len(frames)} samples at {FPS} FPS, at most {step.max():.3f} from one to the next")

if picture:  # the same moments as in the video, from the camera of own_body.c
    scene = bpy.context.scene
    camera = bpy.data.objects.new("look", bpy.data.cameras.new("look"))
    scene.collection.objects.link(camera)
    scene.camera, camera.data.type, camera.data.ortho_scale = camera, "ORTHO", 2.15
    camera.matrix_world = Matrix(((0, 0, 1, 8), (1, 0, 0, 0), (0, 1, 0, 1.02), (0, 0, 0, 1)))
    scene.render.engine, scene.render.resolution_x, scene.render.resolution_y = "BLENDER_WORKBENCH", 330, 500
    scene.display.shading.color_type, scene.display.shading.light = "TEXTURE", "STUDIO"
    order = [b.name for b in rig.data.bones]
    for k, t in enumerate((0, 2.5, 3.5, 4.5, 6, 7.5, 8.5, 10.5)):
        for name in order:
            rig.pose.bones[name].matrix = Matrix((np.linalg.inv(AXES) @ frames[int(t * FPS)][name] @ AXES @ np.array(rig.data.bones[name].matrix_local)).tolist())
            bpy.context.view_layer.update()
        scene.render.filepath = str(picture[0].with_name(f"{picture[0].stem}_{k}.png").resolve())
        bpy.ops.render.render(write_still=True)
