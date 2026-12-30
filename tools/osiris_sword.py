"""Adds a sword to the player's own model of Osiris (docs/osiris.md, "His sword"): the loader draws it in the place of Tan-2's.

python -I tools/osiris_sword.py body.osm sword.dat out.osm

sword.dat is a preview file with a sword in it (OPW3: tools/osiris_preview.py as it was in 7f0cc78, which takes a GLB). Its blade is made to
glow like Solar Light. Needs numpy and Pillow.
What it reads and writes is a model that is not ours to give away: it never goes into the repository or a release."""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

VERTEX = np.dtype([("at", "<f4", 3), ("normal", "<f4", 3), ("uv", "<f4", 2), ("bone", "u1", 4), ("weight", "u1", 4), ("picture", "<u4")])
PICTURE, POSE = 1024 * 1024 * 4, 68 * 12 * 4
CRYSTAL, GLOWS, SWORD = 2048, 1024, 65536  # flags of a vertex' picture; the last one is own_body.c's
SCALE, GRIP = 1.1, .13  # as long as Tan-2's; from the end of the hilt to the middle of the hand, in metres
BLADE = -.19  # from where on the blade glows; own_body.frag has the colour


def solar(v, index, maps):
    """The third picture, what glows, with the blade in it."""
    side = 1024
    blade = Image.new("L", (side, side))
    draw = ImageDraw.Draw(blade)
    for corners in v["uv"][index[(v["at"][:, 2][index] < BLADE).all(1)]] % 1.0000001 * side:
        draw.polygon([tuple(c) for c in corners], fill=255)
    there = np.asarray(blade.filter(ImageFilter.MaxFilter(5)), np.float32)[..., None] / 255
    colour, _, glow = np.frombuffer(maps, "u1").reshape(3, side, side, 4)
    shade = colour[..., :3].max(2, keepdims=True) / 255  # its lines and scratches stay
    glow = glow.copy()
    glow[..., :3] = np.maximum(glow[..., :3], there * shade * 255)
    return maps[:2 * PICTURE] + glow.tobytes()


def main(body, sword, out):
    raw = Path(sword).read_bytes()
    magic, poses, _, vertices, indices = struct.unpack_from("<5I", raw)
    if magic != 0x3357504F:
        sys.exit(f"{sword} has no sword with pictures")
    at = 20 + poses * POSE
    v = np.frombuffer(raw, VERTEX, vertices, at).copy()
    at += v.nbytes
    index = np.frombuffer(raw, "<u4", indices, at).reshape(-1, 3)
    maps = raw[at + index.nbytes:]
    index = index[(v["picture"][index] & CRYSTAL == 0).all(1)]
    used, index = np.unique(index, return_inverse=True)
    v, index = v[used], index.reshape(-1, 3)

    # In the file it lies in a hand. Here: the grip at 0, the blade along -Z, the guard along X, as the game has Tan-2's
    middle = v["at"].mean(0)
    along, wide, _ = np.linalg.svd(v["at"] - middle, full_matrices=False)[2]
    length = (v["at"] - middle) @ along
    guard = length[np.argmax(np.abs((v["at"] - middle) @ wide))]  # nearer to the hilt's end than to the tip
    hilt = along if length.max() - guard < guard - length.min() else -along
    turn = np.stack([wide, np.cross(hilt, wide), hilt])
    v["at"] = (v["at"] - middle) @ turn.T * SCALE
    v["at"][:, 2] -= v["at"][:, 2].max() - GRIP
    v["at"][:, :2] -= (v["at"][:, :2].max(0) + v["at"][:, :2].min(0)) / 2
    v["normal"] = v["normal"] @ turn.T
    v["bone"], v["weight"] = 0, (255, 0, 0, 0)

    maps = solar(v, index, maps)

    raw = Path(body).read_bytes()
    head = list(struct.unpack_from("<8I", raw))
    a = 32 + head[2] * VERTEX.itemsize
    b = a + head[3] * 4
    if head[0] != 0x314D534F or len(raw) != b + head[6] * PICTURE:
        sys.exit(f"{body} is not a body")
    if (np.frombuffer(raw, VERTEX, head[2], 32)["picture"] & SWORD).any():
        sys.exit(f"{body} has a sword already")
    v["picture"] = head[6] // 2 | GLOWS | SWORD
    index = (index + head[2]).astype("<u4")
    maps += bytes(4 * PICTURE - len(maps))  # pictures go in pairs
    new = [*head[:2], head[2] + len(v), head[3] + index.size, *head[4:6], head[6] + 4, head[7]]
    Path(out).write_bytes(struct.pack("<8I", *new) + raw[32:a] + v.tobytes() + raw[a:b] + index.tobytes() + raw[b:] + maps)
    print(f"{out}: {index.size // 3} triangles of the sword, {np.ptp(v['at'], 0).round(3)} m, the tip at {v['at'][:, 2].min():.3f}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
