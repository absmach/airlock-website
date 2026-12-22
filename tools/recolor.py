"""Shift the accent hue of the engraved illustrations.

Originals (orange accent) live in art-src/. Run from the repository root:
    python3 tools/recolor.py [degrees]
The default turns the original orange into the site's amber.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

shift = float(sys.argv[1]) if len(sys.argv) > 1 else 23
for source in sorted(Path("art-src").glob("*.webp")):
    art = Image.open(source).convert("RGB")
    if source.stem == "assembly":
        # Paint out the flat cube icon so the open iris is simply dark.
        ImageDraw.Draw(art).ellipse((251, 738, 355, 842), fill=art.getpixel((303, 738)))
    hsv = np.asarray(art.convert("HSV")).astype(np.float32)
    hue = hsv[..., 0] * 360 / 255
    warm = (hsv[..., 1] > 50) & ((hue < 55) | (hue > 345))
    hsv[..., 0] = np.where(warm, ((hue + shift) % 360) * 255 / 360, hsv[..., 0])
    Image.fromarray(hsv.astype(np.uint8), "HSV").convert("RGB").save(
        Path("public") / source.name, quality=88, method=6
    )
    print(source.name)
