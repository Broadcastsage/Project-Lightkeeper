"""Packs the player's own model of Osiris as a mod for the launcher (docs/osiris.md, docs/launcher.md).

python -I tools/osiris_mod.py runtime/osiris/body.osm runtime/osiris/preview.dat Osiris.zip [portrait.png]

The zip has only data: mod.json, osiris/body.osm, osiris/preview.dat (how he stands on the character screen; "-" leaves it out) and, from
a square picture, osiris/portrait.dat (this part needs Pillow).
It holds a model that is not ours to give away: it is for the player's own use, and never goes into the repository or a release."""
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

WEIGHTS = (0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64)
FACE = (0.06, 0.05, 0.94, 0.93)  # the part of the picture that is shown, so that the face can be made out when it is small
ORANGE = (190, 112, 58)  # the frame of the characters of his rank


def block(texels):
    """16 opaque texels in BC7 mode 6: two colours, and 4 bits for each texel to say where between them it is."""
    middle = [sum(t[c] for t in texels) / 16 for c in range(3)]
    apart = [[t[c] - middle[c] for c in range(3)] for t in texels]
    axis = [max(t[c] for t in texels) - min(t[c] for t in texels) + 0.01 for c in range(3)]
    for _ in range(6):  # the direction in which the colours differ most
        along = [sum(a * b for a, b in zip(t, axis)) for t in apart]
        axis = [sum(s * t[c] for s, t in zip(along, apart)) for c in range(3)]
        size = sum(a * a for a in axis) ** 0.5
        if size < 1e-6:
            axis = [0, 0, 0]
            break
        axis = [a / size for a in axis]
    along = [sum(a * b for a, b in zip(t, axis)) for t in apart]
    ends = [[max(0, min(127, round((middle[c] + s * axis[c] - 1) / 2))) for c in range(3)] for s in (min(along), max(along))]
    first, last = ([2 * v + 1 for v in end] for end in ends)
    steps = [[a + (b - a) * w / 64 for a, b in zip(first, last)] for w in WEIGHTS]
    index = [min(range(16), key=lambda i: sum((a - b) ** 2 for a, b in zip(steps[i], t))) for t in texels]
    if index[0] > 7:  # the first index has only 3 bits
        ends, index = ends[::-1], [15 - i for i in index]
    bits, at = 1 << 6, 7
    for c in range(3):
        for end in ends:
            bits |= end[c] << at
            at += 7
    bits |= 0xFFFF << at  # the alpha of both, and the lowest bit of all
    at += 16
    for i, v in enumerate(index):
        bits |= v << at
        at += 4 if i else 3
    return bits.to_bytes(16, "little")


def encode(image):
    px = image.load()
    return b"".join(block([px[x + i % 4, y + i // 4] for i in range(16)]) for y in range(0, image.height, 4) for x in range(0, image.width, 4))


def portrait(path):
    """The four pictures that loader/src/portrait.c wants: two of the face, one with a frame, and a small one."""
    from PIL import Image
    whole = Image.open(path).convert("RGB")
    face = whole.crop([round(part * side) for part, side in zip(FACE, whole.size * 2)])
    face = face.point([round(255 * max(0, (v / 255 - 0.05) / 0.95) ** 0.65) for v in range(256)] * 3)  # lighter, as he is dark, but not the black
    big, small = (face.resize((side, side), Image.LANCZOS) for side in (148, 52))
    framed = Image.new("RGB", big.size, ORANGE)
    framed.paste(face.resize((140, 134), Image.LANCZOS, (0, 0, face.width, face.height * 134 // 140)), (4, 4))
    return b"OPT1" + b"".join(map(encode, (big, big, framed, small)))


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    body, idle, output, *picture = sys.argv[1:]
    if Path(body).read_bytes()[:4] != b"OSM1":
        sys.exit(f"{body} is not a body")
    with ZipFile(output, "w", ZIP_DEFLATED) as out:
        out.writestr("mod.json", json.dumps({"format": "lightkeeper-mod-1", "id": "osiris", "name": "Osiris"}, indent=2) + "\n")
        out.write(body, "osiris/body.osm")
        if idle != "-":
            out.write(idle, "osiris/preview.dat")
        if picture:
            out.writestr("osiris/portrait.dat", portrait(picture[0]))
    print(f"{output}: {Path(output).stat().st_size / 1e6:.1f} MB")
