"""Cut the garment out of a photo so it can hang on the rack.

Uses rembg, which runs a background-removal model on your own machine: free,
no API key. The model (about 170 MB) downloads once, on the first photo.
Pick a different one with WARDRO_CUTOUT_MODEL, e.g. "u2netp" (5 MB, rougher).
If rembg isn't installed, Wardro keeps the plain photo instead.
"""

from __future__ import annotations

import io
import os
from functools import lru_cache

from PIL import Image

MODEL = os.environ.get("WARDRO_CUTOUT_MODEL", "u2net")
MAX_SIDE = 800
PAD = 0.04  # breathing room around the garment, as a share of its size


def available() -> bool:
    try:
        import rembg  # noqa: F401
    except Exception:
        return False
    return True


@lru_cache(maxsize=1)
def _session():
    from rembg import new_session

    return new_session(MODEL)


def trim(img: Image.Image) -> Image.Image:
    """Crop a transparent image to the garment, with a little padding."""
    img = img.convert("RGBA")
    alpha = img.getchannel("A").point(lambda a: 255 if a > 24 else 0)
    box = alpha.getbbox()
    if not box:
        return img
    left, top, right, bottom = box
    pad = round(max(right - left, bottom - top) * PAD)
    box = (
        max(0, left - pad),
        max(0, top - pad),
        min(img.width, right + pad),
        min(img.height, bottom + pad),
    )
    img = img.crop(box)
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    return img


def cutout(jpeg: bytes) -> bytes | None:
    """Return a trimmed transparent PNG of the garment, or None if it fails."""
    if not available():
        return None
    from rembg import remove

    try:
        src = Image.open(io.BytesIO(jpeg))
        out = remove(src, session=_session(), post_process_mask=True)
    except Exception:
        return None
    img = trim(out)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
