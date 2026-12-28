"""Packs the player's own model of Osiris as a mod for the launcher (docs/osiris.md, docs/launcher.md).

python -I tools/osiris_mod.py runtime/osiris/body.osm runtime/osiris/preview.dat Osiris.zip [pictures.zip]

The zip has only data: mod.json, osiris/body.osm, osiris/preview.dat (how he stands on the character screen; "-" leaves it out) and, from
a zip with his pictures (PICTURES), osiris/portrait.dat (this part needs Pillow and numpy). If that zip also has mark_yx_h113.png, it
becomes osiris/mark.dat, his mark on an enemy with the weak point, and signature_yx_h113.png osiris/signature.dat.
His texts in the languages of the game (osiris_texts.json, next to this file) always go in, as osiris/texts.json.
It holds a model that is not ours to give away: it is for the player's own use, and never goes into the repository or a release."""
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

# How the files of the pictures are called ("yx_h113" in the place of the *), the size that each one goes in with, which is that of the
# picture of the game whose place it takes, and what that one is. In the order of loader/src/portrait.c.
PICTURES = (
    ("role_head_*", (148, 148)),  # role_head_centurion
    ("role_head_n_*", (148, 148)),  # role_h403
    ("role_*", (148, 148)),  # role_h402
    ("role_head_*_xs", (52, 52)),  # icon_creation_305
    ("gacha_*", (2048, 2048)),  # bg_et_cs_wp_share
    ("cloth_*_0001_xl", (632, 1080)),  # cloth_yx_h303_t1_0001_xl
    ("score_*", (1476, 1916)),  # card_l_Donovan17
    ("dec_strategy_*", (804, 956)),  # bg_event_reappearday_book01
    ("img_card_*", (624, 1272)),  # bg_clan_create_flag
    ("img_story_rj_*", (956, 1140)),  # bg_event_roletopic_yx_h312
    ("card_*", (312, 480)),  # card_Ata
    ("gacha_role_avatar_*", (324, 332)),  # icon_battlepass_advanced
    ("tab_gacha_role_*", (340, 168)),  # bg_event_tab09
    ("avatar_anim_*", (1476, 1916)),  # card_l_Pandora7: his moving portrait, all its pictures in one (server/osiris.py: MOVING)
)
DRAW = (2048, 1996)
TEXTS = Path(__file__).resolve().parent / "osiris_texts.json"
MARK, MARK_SIZES, MARK_SEEN = "mark_yx_h113.png", (512, 256, 128, 64, 32, 16, 8, 4), 0.8  # how much of it one sees: the rest is the enemy
SIGNATURE, SIGNATURE_SIDE, SIGNATURE_WIDE = "signature_yx_h113.png", 320, 300
WEIGHTS = (0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64)


def blocks(texels):
    """Blocks of 16 RGBA texels in BC7 mode 6: two colours with alpha, and 4 bits for each texel to say where between them it is."""
    import numpy as np
    steps = np.array(WEIGHTS, np.float32) / 64
    texels = texels.astype(np.float32)
    count = np.arange(len(texels))
    seen = texels[..., 3:] / 255
    colour = (texels[..., :3] * seen).sum(1) / np.maximum(seen.sum(1), 1e-3)
    texels[..., :3] = colour[:, None] + (texels[..., :3] - colour[:, None]) * seen  # the colour of what cannot be seen is free
    middle = texels.mean(1)
    apart = texels - middle[:, None]
    axis = np.ptp(texels, 1) + 0.01
    spread = np.einsum("btc,btd->bcd", apart, apart)
    for _ in range(12):  # the direction in which they differ most
        axis = np.einsum("bcd,bd->bc", spread, axis) + 1e-6
        axis /= np.linalg.norm(axis, axis=1, keepdims=True)
    along = np.einsum("btc,bc->bt", apart, axis)
    ends = np.stack([middle + axis * along.min(1)[:, None], middle + axis * along.max(1)[:, None]], 1)
    least = np.full(len(texels), np.inf, np.float32)
    best, low, index = np.zeros((len(texels), 2, 4), np.int64), np.zeros((len(texels), 2), np.int64), np.zeros((len(texels), 16), np.int64)
    for odd in ((0, 0), (0, 1), (1, 0), (1, 1)):  # the lowest bit is one for all of a colour: only 1 gives an alpha of 255, only 0 one of 0
        odd = np.array(odd)
        high = np.clip(np.rint((ends - odd[None, :, None]) / 2), 0, 127).astype(np.int64)
        first, last = np.moveaxis((2 * high + odd[None, :, None]).astype(np.float32), 1, 0)
        way = last - first
        at = np.einsum("btc,bc->bt", texels - first[:, None], way) / np.maximum((way * way).sum(1), 1e-6)[:, None]
        near = np.abs(at[..., None] - steps).argmin(2)
        wrong = ((first[:, None] + way[:, None] * steps[near][..., None] - texels) ** 2).sum((1, 2))
        better = wrong < least
        least = np.where(better, wrong, least)
        best[better], low[better], index[better] = high[better], odd, near[better]
    turn = index[:, 0] > 7  # the first index has only 3 bits
    best[turn], low[turn], index[turn] = best[turn][:, ::-1], low[turn][:, ::-1], 15 - index[turn]
    out = np.zeros((len(texels), 2), np.uint64)
    out[:, 0] = 1 << 6
    for c in range(4):
        for end in range(2):
            out[:, 0] |= best[:, end, c].astype(np.uint64) << np.uint64(7 + 14 * c + 7 * end)
    out[:, 0] |= low[:, 0].astype(np.uint64) << np.uint64(63)
    out[:, 1] = low[count, 1].astype(np.uint64) | index[:, 0].astype(np.uint64) << np.uint64(1)
    for i in range(1, 16):
        out[:, 1] |= index[:, i].astype(np.uint64) << np.uint64(4 * i)
    return out.astype("<u8").tobytes()


def encode(image):
    import numpy as np
    w, h = image.size
    texels = np.asarray(image.convert("RGBA")).reshape(h // 4, 4, w // 4, 4, 4).swapaxes(1, 2).reshape(-1, 16, 4)
    return b"".join(blocks(texels[i:i + 16384]) for i in range(0, len(texels), 16384))


def portrait(path):
    """osiris/portrait.dat, from a zip with a PNG for each of PICTURES."""
    from PIL import Image
    out = [b"OPT6"]
    with ZipFile(path) as pictures:
        for name, size in PICTURES:
            with pictures.open(name.replace("*", "yx_h113") + ".png") as file:
                image = Image.open(file).convert("RGBA")
            if name == "gacha_*":  # those of the others are 2048x1996, so the last lines stay empty
                image, small = Image.new("RGBA", size), image if image.size == DRAW else image.resize(DRAW, Image.LANCZOS)
                image.paste(small, (0, 0))
            out.append(encode(image if image.size == size else image.resize(size, Image.LANCZOS)))
    return b"".join(out)


def mark(path):
    """osiris/mark.dat, or None if the zip has no mark. The effect is twice as wide as high, and its texture is square."""
    from PIL import Image
    with ZipFile(path) as pictures:
        if MARK not in pictures.namelist():
            return None
        with pictures.open(MARK) as file:
            image = Image.open(file).convert("RGBA")
    image = image.crop(image.getchannel("A").getbbox())
    high = round(max(image.height, image.width / 2) * 1.04)
    whole = Image.new("RGBA", (2 * high, high))
    whole.paste(image, (high - image.width // 2, (high - image.height) // 2))
    whole.putalpha(whole.getchannel("A").point(lambda seen: round(seen * MARK_SEEN)))
    return b"OMK1" + b"".join(encode(whole.resize((size, size), Image.LANCZOS)) for size in MARK_SIZES)


def signature(path):
    """osiris/signature.dat, or None if the zip has none. Those of the others are about 300 wide in the middle of a square."""
    from PIL import Image
    with ZipFile(path) as pictures:
        if SIGNATURE not in pictures.namelist():
            return None
        with pictures.open(SIGNATURE) as file:
            image = Image.open(file).convert("RGBA")
    image.putalpha(image.getchannel("A").point(lambda seen: seen if seen > 24 else 0))  # specks that one does not see
    image = image.crop(image.getchannel("A").getbbox())
    image.thumbnail((SIGNATURE_WIDE, SIGNATURE_WIDE), Image.LANCZOS)
    whole = Image.new("RGBA", (SIGNATURE_SIDE, SIGNATURE_SIDE))
    whole.paste(image, ((SIGNATURE_SIDE - image.width) // 2, (SIGNATURE_SIDE - image.height) // 2))
    return b"OSG1" + encode(whole)


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    body, idle, output, *pictures = sys.argv[1:]
    if Path(body).read_bytes()[:4] != b"OSM1":
        sys.exit(f"{body} is not a body")
    with ZipFile(output, "w", ZIP_DEFLATED) as out:
        out.writestr("mod.json", json.dumps({"format": "lightkeeper-mod-1", "id": "osiris", "name": "Osiris"}, indent=2) + "\n")
        out.write(body, "osiris/body.osm")
        if idle != "-":
            out.write(idle, "osiris/preview.dat")
        if pictures:
            out.writestr("osiris/portrait.dat", portrait(pictures[0]))
            if eye := mark(pictures[0]):
                out.writestr("osiris/mark.dat", eye)
            if name := signature(pictures[0]):
                out.writestr("osiris/signature.dat", name)
        out.write(TEXTS, "osiris/texts.json")
    print(f"{output}: {Path(output).stat().st_size / 1e6:.1f} MB")
