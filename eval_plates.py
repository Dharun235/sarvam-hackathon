"""Check that blurred plates are left empty, not guessed. Uses the API.

Name each photo after its true plate, for example photos/TN00AB1234.jpg. Run: python eval_plates.py photos/
"""

import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

import sarvam_api
from checks import normalise_plate


def shrink(path, size, quality):
    image = Image.open(path).convert("RGB")
    image.thumbnail((size, size))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality)
    return out.getvalue()


def result(case):
    plate = normalise_plate(sarvam_api.read_vehicle(shrink(*case), "image/jpeg")["plate"])
    return "left empty" if not plate else "right" if plate == case[0].stem else "WRONG"


photos = sorted(Path(sys.argv[1]).glob("*.jpg"))
cases = [(path, size, quality) for path in photos for size in range(285, 900, 41) for quality in (20, 55)]
with ThreadPoolExecutor(2) as pool:
    results = list(pool.map(result, cases))
for name in ("right", "left empty", "WRONG"):
    print(name, results.count(name))
