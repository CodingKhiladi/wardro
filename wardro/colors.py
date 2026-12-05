"""Colour vocabulary and simple colour-harmony rules.

Every colour Wardro knows is either a neutral (goes with almost anything)
or has a hue on the colour wheel, in degrees.
"""

from __future__ import annotations

NEUTRALS = {"black", "white", "grey", "navy", "beige", "cream", "brown", "denim", "khaki", "olive"}

HUES = {
    "red": 0,
    "maroon": 350,
    "pink": 330,
    "orange": 30,
    "mustard": 45,
    "yellow": 55,
    "green": 120,
    "teal": 175,
    "blue": 215,
    "sky blue": 200,
    "purple": 275,
    "lavender": 265,
}

KNOWN_COLORS = sorted(NEUTRALS | HUES.keys())

# Words a vision model (or a person) might use, mapped onto the vocabulary.
ALIASES = {
    "gray": "grey",
    "charcoal": "grey",
    "silver": "grey",
    "off-white": "cream",
    "ivory": "cream",
    "tan": "beige",
    "camel": "beige",
    "chocolate": "brown",
    "dark blue": "navy",
    "light blue": "sky blue",
    "baby blue": "sky blue",
    "royal blue": "blue",
    "cobalt": "blue",
    "indigo": "denim",
    "burgundy": "maroon",
    "wine": "maroon",
    "crimson": "red",
    "coral": "orange",
    "rust": "orange",
    "gold": "mustard",
    "lime": "green",
    "mint": "green",
    "forest green": "green",
    "army green": "olive",
    "turquoise": "teal",
    "violet": "purple",
    "lilac": "lavender",
    "magenta": "pink",
    "rose": "pink",
}


def normalize_color(name: str) -> str | None:
    """Map a free-text colour onto Wardro's vocabulary, or None if unknown."""
    c = name.strip().lower()
    if c in NEUTRALS or c in HUES:
        return c
    if c in ALIASES:
        return ALIASES[c]
    # "dark green", "light grey" ... keep the last word if we know it
    last = c.split()[-1] if c else ""
    if last in NEUTRALS or last in HUES:
        return last
    return ALIASES.get(last)


def is_neutral(color: str) -> bool:
    return color in NEUTRALS


def hue_distance(a: str, b: str) -> int:
    d = abs(HUES[a] - HUES[b]) % 360
    return min(d, 360 - d)


def pair_score(a: str, b: str) -> tuple[float, str | None]:
    """Score how well two colours sit together. Returns (score, reason)."""
    if is_neutral(a) or is_neutral(b):
        return 1.0, None
    if a == b:
        return 0.6, f"{a} on {a} works, but it's a bold tonal look"
    d = hue_distance(a, b)
    if d <= 45:
        return 0.8, f"{a} and {b} are close on the colour wheel"
    if 150 <= d <= 210:
        return 0.7, f"{a} and {b} are complementary: a deliberate contrast"
    return 0.1, f"{a} and {b} are likely to clash"


def palette_score(colors: list[str]) -> tuple[float, list[str]]:
    """Score a whole outfit's colours (main colour of each piece)."""
    reasons: list[str] = []
    chromatic = sorted({c for c in colors if not is_neutral(c)})
    if not chromatic:
        return 1.0, ["all neutral colours, which always work together"]
    if len(chromatic) == 1:
        return 1.0, [f"one accent colour ({chromatic[0]}) with neutrals"]
    if len(chromatic) > 2:
        return 0.2, [f"too many accent colours ({', '.join(chromatic)})"]
    score, reason = pair_score(chromatic[0], chromatic[1])
    if reason:
        reasons.append(reason)
    return score, reasons
