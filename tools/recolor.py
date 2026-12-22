"""Shift the accent hue of the engraved illustrations and make black transparent.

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
    rgb = np.asarray(Image.fromarray(hsv.astype(np.uint8), "HSV").convert("RGB"))
    rgb = rgb.astype(np.float32)
    # Treat brightness as opacity, so the art sits on any background.
    light = rgb.max(axis=2, keepdims=True)
    colour = rgb * 255 / np.maximum(light, 1)
    alpha = np.clip((light - 6) * 255 / 249, 0, 255)
    result = Image.fromarray(np.dstack([colour, alpha]).astype(np.uint8), "RGBA")
    options = {"quality": 62, "alpha_quality": 45, "method": 6}
    result.save(Path("public") / source.name, **options)
    if source.stem == "assembly":
        # Phones load a smaller copy of the hero.
        result.resize((800, 800), Image.LANCZOS).save(
            "public/assembly-small.webp", **options
        )
    print(source.name)
