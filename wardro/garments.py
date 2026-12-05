"""Flat garment drawings, so items without a photo still look like clothes.

Each shape is a simple silhouette on a 100x100 canvas, filled with the item's
main colour, with a soft fold highlight and a hairline edge.
"""

from __future__ import annotations

from .demo import SWATCH

SHAPES = {
    "top": (
        "M31 17 L43 12 Q50 20 57 12 L69 17 L86 31 L77 42 L70 37 L70 87 L30 87 "
        "L30 37 L23 42 L14 31 Z",
        "M43 12 Q50 20 57 12",
    ),
    "bottom": (
        "M31 11 L69 11 L73 89 L56 89 L50 38 L44 89 L27 89 Z",
        "M31 18 L69 18 M50 18 L50 38",
    ),
    "dress": (
        "M41 9 L59 9 L57 31 L75 89 L25 89 L43 31 Z",
        "M43 31 L57 31",
    ),
    "outerwear": (
        "M29 15 L42 11 L50 25 L58 11 L71 15 L88 70 L78 74 L71 44 L71 89 L29 89 "
        "L29 44 L22 74 L12 70 Z",
        "M50 25 L50 89 M42 11 L46 40 M58 11 L54 40",
    ),
    "shoes": (
        "M9 63 Q11 45 24 43 L39 41 Q47 53 62 55 L84 59 Q92 61 92 70 L92 75 L9 75 Z",
        "M9 69 L92 69 M30 44 L36 52 M24 46 L30 54",
    ),
    "accessory": (
        "M29 37 L71 37 L77 85 L23 85 Z",
        "M38 37 Q38 20 50 20 Q62 20 62 37",
    ),
}


def _shade(hex_color: str, amount: float) -> str:
    """Darken (negative) or lighten (positive) a #rrggbb colour."""
    h = hex_color.lstrip("#")
    rgb = [int(h[i : i + 2], 16) for i in (0, 2, 4)]
    if amount < 0:
        rgb = [round(c * (1 + amount)) for c in rgb]
    else:
        rgb = [round(c + (255 - c) * amount) for c in rgb]
    return "#" + "".join(f"{max(0, min(255, c)):02x}" for c in rgb)


def garment_svg(category: str, color: str, size: int = 96) -> str:
    body, detail = SHAPES.get(category, SHAPES["accessory"])
    fill = SWATCH.get(color, "#b8b8b8")
    edge = _shade(fill, -0.35)
    gid = "shade"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" '
        f'width="{size}" height="{size}">'
        f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{_shade(fill, 0.10)}"/>'
        f'<stop offset="1" stop-color="{_shade(fill, -0.06)}"/></linearGradient></defs>'
        f'<path d="{body}" fill="url(#{gid})" stroke="{edge}" stroke-width="1.2" '
        f'stroke-linejoin="round"/>'
        f'<path d="{detail}" fill="none" stroke="{edge}" stroke-opacity=".55" '
        f'stroke-width="1.1" stroke-linecap="round"/>'
        f"</svg>"
    )
