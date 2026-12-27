"""Bake the local Osiris overview from a fitted Blender rig and KinemIQ clips."""
import json
from math import atan2
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

def load_glb(path):
    data = path.read_bytes()
    size, tag = struct.unpack_from("<I4s", data, 12)
    if data[:4] != b"glTF" or tag != b"JSON":
        raise ValueError(f"Expected a binary glTF file: {path}")
    return json.loads(data[20:20 + size]), data[28 + size:]


def attach_clip(mannequin, motion, output):
    """The pack's animation-only GLB needs the mannequin's skin for Blender to import a rig."""
    rig, binary = load_glb(mannequin)
    clip, channels = load_glb(motion)
    nodes = {node.get("name"): i for i, node in enumerate(rig["nodes"])}
    view_base, accessor_base = len(rig["bufferViews"]), len(rig["accessors"])
    for view in clip["bufferViews"]:
        view["byteOffset"] = view.get("byteOffset", 0) + len(binary)
    for accessor in clip["accessors"]:
        accessor["bufferView"] += view_base
    rig["bufferViews"].extend(clip["bufferViews"])
    rig["accessors"].extend(clip["accessors"])
    anim = next(a for a in clip["animations"] if a["name"] == motion.stem)
    for sampler in anim["samplers"]:
        sampler["input"] += accessor_base
        sampler["output"] += accessor_base
    for channel in anim["channels"]:
        t = channel["target"]
        t["node"] = nodes[clip["nodes"][t["node"]]["name"]]
    rig["animations"] = [anim]
    binary += channels
    rig["buffers"][0]["byteLength"] = len(binary)
    metadata = json.dumps(rig, separators=(",", ":")).encode()
    metadata += b" " * (-len(metadata) % 4)
    output.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 28 + len(metadata) + len(binary), len(metadata), b"JSON")
                       + metadata + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


motion, weapon, output, *extra = map(Path, sys.argv[sys.argv.index("--") + 1:])
target = bpy.data.objects["rig"]
mannequin = extra[0] if extra else None
talking_motion = extra[1] if len(extra) > 1 else None


def import_motion(path):
    with TemporaryDirectory(dir=output.resolve().parent) as temp:
        merged = Path(temp) / "clip.glb"
        if mannequin:
            attach_clip(mannequin, path, merged)
        bpy.ops.import_scene.gltf(filepath=str(merged if mannequin else path))
        rig = next(o for o in bpy.context.selected_objects if o.type == "ARMATURE")
        action = bpy.data.actions.get(path.stem) or bpy.data.actions["Idle_relaxed"]
        for track in rig.animation_data.nla_tracks:
            track.mute = True
        rig.animation_data.action = action
        rig.animation_data.action_slot = action.slots[0]
        return rig, action


source, clip = import_motion(motion)
talking, talking_clip = import_motion(talking_motion) if talking_motion else (None, None)

slots = {"b_pelvis": 48, "b_spine_1": 4, "b_spine_2": 28, "b_spine_3": 42,
         "b_neck_1": 66, "b_neck_2": 13, "b_head": 12}
links = {"b_pelvis": "pelvis", "b_spine_1": "spine_01", "b_spine_2": "spine_02",
         "b_spine_3": "spine_03", "b_neck_1": "neck_01", "b_head": "Head"}
limbs = ("clav", "upperarm", "forearm", "hand", "thigh", "calf", "foot", "toe")
source_limbs = ("clavicle", "upperarm", "lowerarm", "hand", "thigh", "calf", "foot", "ball")
digits = ("index", "middle", "pinky", "ring", "thumb")
for side, arm, leg, finger in (
    ("l", (63,49,52,27), (65,39,20,60), (16,0,10,24,3,26,14,46,36,40,62,58,17,18,64)),
    ("r", (59,22,21,25), (5,11,33,41), (55,2,23,7,51,47,19,50,31,9,43,1,15,34,54)),
):
    for limb, src, slot in zip(limbs, source_limbs, arm + leg):
        name = f"b_{side}_{limb}"
        slots[name], links[name] = slot, f"{src}_{side}"
    for k, slot in enumerate(finger):
        slots[f"b_{side}_{digits[k//3]}_{1+k%3}"] = slot

# Blender source forward -Y changes to target +X. Target then changes to OSM coordinates.
source_to_target = Matrix(((0,-1,0), (1,0,0), (0,0,1)))
axes = Matrix(((0,-1,0,0), (0,0,1,0), (-1,0,0,0), (0,0,0,1)))
scene = bpy.context.scene
start, end = clip.frame_range
fps = 30
count = 12 * fps
duration = (end-start) * scene.render.fps_base / scene.render.fps
idle_repeats = max(1, round(12 / duration))


def move_at(frame):
    scene.frame_set(int(frame), subframe=frame-int(frame))


def directions(rig):
    return {name: (source_to_target @ (rig.pose.bones[src].tail - rig.pose.bones[src].head)).normalized()
            for name, src in links.items()}


def smoothstep(lo, hi, value):
    t = max(0., min(1., (value-lo)/(hi-lo)))
    return t*t*(3-2*t)

gesture = {
    "b_l_upperarm": Vector((.29,.28,-.91)),
    "b_l_forearm": Vector((.65,.13,.75)),
    "b_l_hand": Vector((.95,.08,.29)),
}
frames = []
for i in range(count):
    seconds = i / fps
    lift = smoothstep(2.2, 4.5, seconds) * (1-smoothstep(7.6, 9.8, seconds))
    move_at(start + ((i * idle_repeats / count) % 1.) * (end-start))
    idle_directions = directions(source)
    speech = {}
    if talking and lift:
        talk_start, talk_end = talking_clip.frame_range
        # Play the talking gesture once during the reveal. Keep the feet and sword on the sword idle.
        progress = max(0., min(1., (seconds - 3.15) / 5.2))
        move_at(talk_start + progress * (talk_end-talk_start))
        speech = directions(talking)
    solved = {}
    matrices = np.repeat(np.eye(4)[None, :, :], 68, axis=0)
    for bone in target.data.bones:
        rest = bone.matrix_local
        pose = solved[bone.parent.name] @ bone.parent.matrix_local.inverted() @ rest if bone.parent else rest.copy()
        if bone.name in links:
            name = bone.name
            direction = idle_directions[name]
            if name in gesture:
                raised = gesture[name].normalized()
                if speech:
                    raised = raised.lerp(speech[name], .34).normalized()
                direction = direction.lerp(raised, lift)
            elif speech and name in ("b_spine_2", "b_spine_3", "b_neck_1", "b_head", "b_l_clav"):
                direction = direction.lerp(speech[name], .45 * lift)
            axis = pose.to_3x3() @ Vector((0,1,0))
            if direction.length > 1e-5:
                change = axis.rotation_difference(direction)
                pose = Matrix.Translation(pose.translation) @ change.to_matrix().to_4x4() @ Matrix.Translation(-pose.translation) @ pose
        solved[bone.name] = pose
        matrices[slots[bone.name]] = axes @ pose @ rest.inverted() @ axes.inverted()
    frames.append(matrices[:, :3].astype("<f4"))

bpy.ops.import_scene.gltf(filepath=str(weapon))
sword = next(o for o in bpy.context.selected_objects if o.type == "MESH")
mesh = sword.data
mesh.calc_loop_triangles()
grip = target.data.bones["b_r_hand"].head_local.lerp(target.data.bones["b_r_middle_1"].head_local, .63)
# Fit the blade in the opening idle pose, then transform it into the hand's bind pose.
# In OSM coordinates this points down and away from the coat, with a small forward tilt.
idle_hand = Matrix(frames[0][25, :, :3].tolist())
blade = axes.to_3x3().inverted() @ idle_hand.inverted() @ Vector((.48, -.83, -.23)).normalized()
positions = [v.co for v in mesh.vertices]
length_x = max(v.x for v in positions) - min(v.x for v in positions)
length_z = max(v.z for v in positions) - min(v.z for v in positions)
# The metre-scale blade has its tip along glTF +Y (Blender +Z).
upright = length_z > length_x
blade_axis = Vector((0, 0, 1) if upright else (-1, 0, 0))
surface_axis = Vector((0, -1, 0) if upright else (0, 0, 1))
rotation = blade_axis.rotation_difference(blade)
front = axes.to_3x3().inverted() @ idle_hand.inverted() @ Vector((0, 0, -1))
broadside = (front - blade * front.dot(blade)).normalized()
normal = rotation @ surface_axis
rotation = Quaternion(blade, atan2(blade.dot(normal.cross(broadside)), normal.dot(broadside))) @ rotation
anchor = Vector((0, 0, .025) if upright else (108, 0, 0))
scale = .70 if upright else .00074
uv_layer = mesh.uv_layers.active
shader = next((n for n in sword.active_material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if sword.active_material else None

def image_for(socket, channel=None):
    if not shader or not shader.inputs[socket].links:
        return None
    node = shader.inputs[socket].links[0].from_node
    if channel and node.type == "SEPARATE_COLOR" and node.inputs[0].links:
        node = node.inputs[0].links[0].from_node
    if node.type == "NORMAL_MAP" and node.inputs["Color"].links:
        node = node.inputs["Color"].links[0].from_node
    if node.type != "TEX_IMAGE" or not node.image:
        return None
    temp = node.image.copy()
    temp.scale(1024, 1024)
    pixels = np.empty(1024 * 1024 * 4, "f4")
    temp.pixels.foreach_get(pixels)
    bpy.data.images.remove(temp)
    return pixels.reshape(1024, 1024, 4)[::-1].copy()

color = image_for("Base Color") if uv_layer else None
maps = b""
emissive = None
if color is not None:
    packed = np.empty_like(color)
    packed[:] = (.5, .5, .38, .65)
    normal_map = image_for("Normal")
    rough_metal = image_for("Roughness", True)
    if normal_map is not None:
        packed[..., :2] = normal_map[..., :2]
    if rough_metal is not None:
        packed[..., 2:] = rough_metal[..., 1:3]
    emissive = image_for("Emission Color")
    if emissive is not None:
        emissive[..., :3] *= shader.inputs["Emission Strength"].default_value
    maps = b"".join((np.clip(x,0,1)*255+.5).astype("u1").tobytes() for x in ((color, packed, emissive) if emissive is not None else (color, packed)))
vertices = bytearray()
indices = []
seen = {}
for tri in mesh.loop_triangles:
    for li in tri.loops:
        v = mesh.loops[li].vertex_index
        n = mesh.corner_normals[li].vector
        uv = tuple(uv_layer.data[li].uv) if maps else (.5, .5)
        key = (v, tuple(n), uv)
        if key not in seen:
            seen[key] = len(seen)
            pos = axes.to_3x3() @ (grip + rotation @ ((mesh.vertices[v].co - anchor)*scale))
            norm = axes.to_3x3() @ (rotation @ n)
            vertices.extend(struct.pack("<8f4B4BI", *pos, *norm, uv[0], 1-uv[1], 25,0,0,0, 255,0,0,0, 0))
        indices.append(seen[key])
# Local preview crystal and three orbiting fragments. These are rigid on the left hand.
origin = axes.to_3x3() @ target.data.bones["b_l_hand"].tail_local
for center, width, height in [
    ((0,0,0), .066, .119), ((.12,.02,0), .019, .036),
    ((-.10,-.03,.05), .016, .028), ((.02,.10,-.095), .013, .024),
]:
    points = [Vector(p) + Vector(center) for p in [(0,height,0),(0,-height*.72,0),
              (width,0,0),(0,0,width),(-width,0,0),(0,0,-width)]]
    for i in range(4):
        a, b = 2+i, 2+(i+1)%4
        for face in [(0,b,a),(1,a,b)]:
            x,y,z = [points[k] for k in face]
            norm = (y-x).cross(z-x).normalized()
            for v in (x,y,z):
                indices.append(len(vertices)//44)
                vertices.extend(struct.pack("<8f4B4BI", *(origin+v), *norm, .5,.5, 27,0,0,0, 255,0,0,0, 2048))
with output.open("wb") as out:
    out.write(struct.pack("<5I", 0x3357504f if emissive is not None else 0x3257504f if maps else 0x3157504f, count, fps, len(vertices)//44, len(indices)))
    out.write(b"".join(p.tobytes() for p in frames))
    out.write(vertices)
    out.write(np.asarray(indices, dtype="<u4").tobytes())
    out.write(maps)
print(f"Preview: {count} samples at {fps} FPS and {len(indices)//3} weapon and crystal triangles")