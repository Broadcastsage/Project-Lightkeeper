"""Packs the player's own model of Osiris as a mod for the launcher (docs/osiris.md, docs/launcher.md).

python -I tools/osiris_mod.py runtime/osiris/body.osm runtime/osiris/preview.dat Osiris.zip

The zip has only data: mod.json, osiris/body.osm and osiris/preview.dat (how he stands on the character screen; "-" leaves it out).
It holds a model that is not ours to give away: it is for the player's own use, and never goes into the repository or a release."""
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

if len(sys.argv) != 4:
    sys.exit(__doc__)
body, idle, output = sys.argv[1:]
if Path(body).read_bytes()[:4] != b"OSM1":
    sys.exit(f"{body} is not a body")
with ZipFile(output, "w", ZIP_DEFLATED) as out:
    out.writestr("mod.json", json.dumps({"format": "lightkeeper-mod-1", "id": "osiris", "name": "Osiris"}, indent=2) + "\n")
    out.write(body, "osiris/body.osm")
    if idle != "-":
        out.write(idle, "osiris/preview.dat")
print(f"{output}: {Path(output).stat().st_size / 1e6:.1f} MB")
