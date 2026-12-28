# python -I app_icon.py [PICTURE]: makes the icon of the launcher, launcher/assets/icon.ico, from launcher/assets/mark.png. With PICTURE, a logo in
# white on a dark ground, it makes mark.png from that first. Needs Pillow. launcher/build.rs puts the icon in the program.
import os, sys
from PIL import Image, ImageDraw

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'launcher', 'assets')
MARK, ICON = os.path.join(ASSETS, 'mark.png'), os.path.join(ASSETS, 'icon.ico')
GROUND = (1, 4, 38)
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)

if len(sys.argv) > 1:
    seen = Image.open(sys.argv[1]).convert('RGB').getchannel('R').point(lambda v: max(0, min(255, (v - 20) * 255 // 215)))
    seen = seen.crop(seen.point(lambda v: 255 * (v > 128)).getbbox())
    side = max(seen.size)
    whole = Image.new('L', (side, side))
    whole.paste(seen, ((side - seen.width) // 2, (side - seen.height) // 2))
    mark = Image.new('RGBA', (512, 512), 'white')
    mark.putalpha(whole.resize((512, 512), Image.LANCZOS))
    mark.save(MARK, optimize=True)

seen = Image.open(MARK).getchannel('A')
pictures = []
for size in SIZES:
    tile = Image.new('L', (size * 8, size * 8))
    ImageDraw.Draw(tile).rounded_rectangle((0, 0, size * 8 - 1, size * 8 - 1), size * 1.5, 255)
    picture = Image.new('RGBA', (size, size), GROUND)
    edge = max(1, round(size * .07))  # what is small needs all the room it can get
    inner = size - 2 * edge
    small = seen.resize((inner, inner), Image.LANCZOS)
    if size < 40:  # thin lines are only grey there
        small = small.point(lambda v: round(255 * (v / 255) ** .65))
    picture.paste('white', (edge, edge), small)
    picture.putalpha(tile.resize((size, size), Image.LANCZOS))
    pictures.append(picture)
pictures[-1].save(ICON, sizes=[p.size for p in pictures], append_images=pictures[:-1])
