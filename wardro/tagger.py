"""Tag a clothing photo with Gemini: what it is, its colours, how formal it is.

Needs a free API key from https://aistudio.google.com/apikey in the
GEMINI_API_KEY environment variable (or a .env file). Without one, the app
falls back to tagging items by hand.
"""

from __future__ import annotations

import io
import os
from typing import Literal

from PIL import Image
from pydantic import BaseModel, Field

from .colors import KNOWN_COLORS, normalize_color
from .models import CATEGORIES, WARMTH_LEVELS, Item

MODEL = os.environ.get("WARDRO_MODEL", "gemini-2.5-flash")
MAX_SIDE = 1024  # shrink photos before upload: faster and plenty for tagging
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # refuse bigger files outright
MAX_PIXELS = 60_000_000  # refuse huge images that would eat all the memory when opened


class ClothingTags(BaseModel):
    name: str = Field(description="Short everyday name, e.g. 'Navy oxford shirt'")
    category: Literal["top", "bottom", "dress", "outerwear", "shoes", "accessory"]
    colors: list[str] = Field(description="Main colour first, at most 3")
    formality: int = Field(ge=1, le=5, description="1 lounge, 2 casual, 3 smart casual, 4 business, 5 formal")
    warmth: Literal["light", "medium", "warm"]
    pattern: str = Field(description="solid, striped, checked, printed, graphic, ...")


PROMPT = f"""You are tagging one item of clothing for a digital wardrobe app.
Look only at the main garment in the photo and describe it.
Use colours from this list where possible: {", ".join(KNOWN_COLORS)}.
Categories: {", ".join(CATEGORIES)}. A full-body one-piece is a dress.
Jackets, blazers, coats and hoodies worn open over a top are outerwear.
Warmth is how warm the piece keeps you: {", ".join(WARMTH_LEVELS)}."""


class TaggingError(RuntimeError):
    pass


def api_key() -> str | None:
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")


def prepare_image(data: bytes) -> bytes:
    """Fix rotation, drop transparency and shrink to a sensible JPEG."""
    from PIL import ImageOps

    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("photo is larger than 15 MB")
    opened = Image.open(io.BytesIO(data))
    if opened.width * opened.height > MAX_PIXELS:
        raise ValueError("photo has too many pixels")
    img = ImageOps.exif_transpose(opened).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=88)
    return out.getvalue()


def tags_to_item(tags: ClothingTags) -> Item:
    colors = [c for c in (normalize_color(x) for x in tags.colors) if c] or ["grey"]
    return Item(
        name=tags.name.strip()[:60] or "Unnamed item",
        category=tags.category,
        colors=list(dict.fromkeys(colors))[:3],
        formality=tags.formality,
        warmth=tags.warmth,
        pattern=tags.pattern.strip().lower() or "solid",
    )


def tag_photo(jpeg: bytes) -> Item:
    """Send one prepared photo to Gemini and return an untagged-id Item."""
    key = api_key()
    if not key:
        raise TaggingError("No GEMINI_API_KEY set")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key)
    try:
        resp = client.models.generate_content(
            model=MODEL,
            contents=[types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"), PROMPT],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ClothingTags,
                temperature=0.2,
            ),
        )
    except Exception as exc:  # network, quota, bad key ...
        raise TaggingError(f"Gemini request failed: {exc}") from exc

    tags = resp.parsed
    if not isinstance(tags, ClothingTags):
        try:
            tags = ClothingTags.model_validate_json(resp.text or "")
        except Exception as exc:
            raise TaggingError("Gemini did not return usable tags") from exc
    return tags_to_item(tags)
