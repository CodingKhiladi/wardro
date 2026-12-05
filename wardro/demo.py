"""A small sample wardrobe so the app can be tried before adding real photos."""

from __future__ import annotations

from .models import Item

SWATCH = {
    "black": "#1d1d1f", "white": "#f5f5f5", "grey": "#9a9a9e", "navy": "#1f2a44",
    "beige": "#d9c7a7", "cream": "#f3ead7", "brown": "#7a4b2a", "denim": "#3b5b85",
    "khaki": "#b5a77a", "olive": "#6b6b3a", "red": "#c0392b", "maroon": "#7b1e2b",
    "pink": "#e88aa8", "orange": "#e67e22", "mustard": "#d4a017", "yellow": "#f1c40f",
    "green": "#2e8b57", "teal": "#138d90", "blue": "#2f6fd6", "sky blue": "#8ec5ff",
    "purple": "#7d3c98", "lavender": "#b9a7e8",
}


def demo_items() -> list[Item]:
    return [
        Item("White t-shirt", "top", ["white"], 2, "light"),
        Item("Maroon shirt", "top", ["maroon"], 3, "light"),
        Item("Sky blue oxford shirt", "top", ["sky blue"], 3, "light"),
        Item("Black graphic tee", "top", ["black"], 1, "light", pattern="graphic"),
        Item("Mustard hoodie", "top", ["mustard"], 2, "warm"),
        Item("Blue jeans", "bottom", ["denim"], 2, "medium"),
        Item("Beige chinos", "bottom", ["beige"], 3, "medium"),
        Item("Black track pants", "bottom", ["black"], 1, "medium"),
        Item("White sneakers", "shoes", ["white"], 2, "medium"),
        Item("Brown boots", "shoes", ["brown"], 3, "warm"),
        Item("Olive bomber jacket", "outerwear", ["olive"], 2, "warm"),
        Item("Navy blazer", "outerwear", ["navy"], 4, "medium"),
    ]
