"""Outfit generation: turn the clothes you own into combinations worth wearing."""

from __future__ import annotations

from collections import Counter
from itertools import product

from .colors import palette_score
from .models import Item, Outfit

# name -> (lowest allowed formality, highest allowed, ideal)
OCCASIONS = {
    "Casual": (1, 3, 2),
    "Smart casual": (2, 4, 3),
    "Work / interview": (3, 5, 4),
    "Formal event": (4, 5, 5),
}

WEATHER = ["Hot", "Mild", "Cold"]

GOOD_ENOUGH = 0.6  # outfits scoring below this are not worth suggesting


def _by_category(items: list[Item]) -> dict[str, list[Item]]:
    groups: dict[str, list[Item]] = {}
    for item in items:
        groups.setdefault(item.category, []).append(item)
    return groups


def _bases(groups: dict[str, list[Item]]) -> list[list[Item]]:
    """Every top+bottom pair, plus every dress on its own."""
    bases = [[t, b] for t, b in product(groups.get("top", []), groups.get("bottom", []))]
    bases += [[d] for d in groups.get("dress", [])]
    return bases


def _formality_score(items: list[Item], ideal: int) -> tuple[float, str | None]:
    levels = [i.formality for i in items]
    spread = max(levels) - min(levels)
    off = sum(abs(f - ideal) for f in levels) / len(levels)
    score = max(0.0, 1.0 - 0.2 * off - 0.15 * spread)
    reason = None
    if spread >= 2:
        reason = "mixes very casual and very dressy pieces"
    elif off == 0 and spread == 0:
        reason = "every piece is pitched right for the occasion"
    return score, reason


def _weather_score(items: list[Item], weather: str) -> tuple[float, str | None]:
    warmth = [i.warmth for i in items]
    has_outer = any(i.category == "outerwear" for i in items)
    if weather == "Hot":
        if has_outer or "warm" in warmth:
            return 0.2, "too warm for a hot day"
        return 1.0, None
    if weather == "Cold":
        if not has_outer and "warm" not in warmth:
            return 0.3, "nothing warm in it for a cold day"
        return 1.0, None
    return 1.0, None


def _freshness_bonus(items: list[Item], wear_counts: Counter) -> tuple[float, str | None]:
    """Small push towards clothes you rarely wear."""
    never = [i for i in items if wear_counts.get(i.id, 0) == 0]
    if never and wear_counts:
        return 0.05 * len(never), f"brings out something you haven't worn yet ({never[0].name})"
    return 0.0, None


def score_outfit(
    items: list[Item],
    occasion: str,
    weather: str,
    wear_counts: Counter | None = None,
) -> Outfit:
    wear_counts = wear_counts or Counter()
    _, _, ideal = OCCASIONS[occasion]

    color, reasons = palette_score([i.main_color for i in items])
    formal, r_formal = _formality_score(items, ideal)
    climate, r_weather = _weather_score(items, weather)
    bonus, r_fresh = _freshness_bonus(items, wear_counts)

    layer = next((i for i in items if i.category == "outerwear"), None)
    r_layer = f"layered with the {layer.name.lower()}" if layer and weather != "Hot" else None

    for r in (r_formal, r_weather, r_layer, r_fresh):
        if r:
            reasons.append(r)

    score = 0.45 * color + 0.35 * formal + 0.20 * climate + bonus
    return Outfit(items=items, score=round(min(score, 1.0), 3), reasons=reasons)


def _candidates(
    wardrobe: list[Item],
    occasion: str,
    weather: str,
    wear_counts: Counter | None,
) -> list[Outfit]:
    """Every outfit that fits the occasion and weather, best first."""
    low, high, _ = OCCASIONS[occasion]
    usable = [i for i in wardrobe if low <= i.formality <= high and i.category != "accessory"]
    if weather == "Hot":  # no hoodies or boots on a hot day, however well they match
        usable = [i for i in usable if i.warmth != "warm"]
    groups = _by_category(usable)

    shoes: list[Item | None] = list(groups.get("shoes", [])) or [None]
    outer: list[Item | None]
    if weather == "Hot":
        outer = [None]
    elif weather == "Cold" and groups.get("outerwear"):
        outer = list(groups["outerwear"])
    else:
        outer = [None] + list(groups.get("outerwear", []))

    candidates = []
    for base, shoe, layer in product(_bases(groups), shoes, outer):
        pieces = base + [p for p in (layer, shoe) if p is not None]
        candidates.append(score_outfit(pieces, occasion, weather, wear_counts))

    candidates.sort(key=lambda o: o.score, reverse=True)
    return candidates


def _pick(candidates: list[Outfit], limit: int, max_repeats: int, keep: str | None = None) -> list[Outfit]:
    """Take the best outfits, but stop one piece showing up in all of them.

    `keep` is a piece that is allowed in every outfit (the one you picked up).
    """
    picked: list[Outfit] = []
    used: Counter = Counter()
    for outfit in candidates:
        if outfit.score < GOOD_ENOUGH or len(picked) >= limit:
            break
        if any(used[i.id] >= max_repeats for i in outfit.items if i.id != keep):
            continue
        picked.append(outfit)
        used.update(i.id for i in outfit.items)
    return picked


def generate_outfits(
    wardrobe: list[Item],
    occasion: str = "Casual",
    weather: str = "Mild",
    wear_counts: Counter | None = None,
    limit: int = 6,
    max_repeats: int = 2,
) -> list[Outfit]:
    """Return up to `limit` good outfits, spread across different pieces.

    `max_repeats` stops one favourite shirt from appearing in every suggestion.
    """
    return _pick(_candidates(wardrobe, occasion, weather, wear_counts), limit, max_repeats)


def best_occasion(item: Item) -> str:
    """The occasion this piece suits best, by how formal it is."""
    fits = [name for name, (low, high, _) in OCCASIONS.items() if low <= item.formality <= high]
    pool = fits or list(OCCASIONS)
    return min(pool, key=lambda name: abs(OCCASIONS[name][2] - item.formality))


def outfits_with(
    piece: Item,
    wardrobe: list[Item],
    occasion: str = "Casual",
    weather: str = "Mild",
    wear_counts: Counter | None = None,
    limit: int = 6,
    max_repeats: int = 3,
) -> list[Outfit]:
    """The best outfits built around one piece, best first."""
    around = [o for o in _candidates(wardrobe, occasion, weather, wear_counts)
              if any(i.id == piece.id for i in o.items)]
    return _pick(around, limit, max_repeats, keep=piece.id)


def why_no_outfits(piece: Item, wardrobe: list[Item], occasion: str, weather: str) -> str:
    """Explain in plain words why a piece has no good outfits right now."""
    low, high, _ = OCCASIONS[occasion]
    if piece.category == "accessory":
        return "Wardro doesn't match accessories yet"
    if piece.formality > high:
        return f"Too dressy for {occasion.lower()}. Try a smarter occasion"
    if piece.formality < low:
        return f"Too casual for {occasion.lower()}. Try a more relaxed occasion"
    if weather == "Hot" and (piece.warmth == "warm" or piece.category == "outerwear"):
        return "Too warm to wear on a hot day"
    owned = {i.category for i in wardrobe if low <= i.formality <= high}
    if piece.category in ("top", "bottom") and not owned & {"bottom" if piece.category == "top" else "top"}:
        other = "bottoms" if piece.category == "top" else "tops"
        return f"Add some {other} for {occasion.lower()} to make outfits with this"
    if piece.category in ("shoes", "outerwear") and not owned & {"top", "bottom", "dress"}:
        return "Add tops and bottoms to make outfits with this"
    return "Nothing you own goes well with this yet. Buy next shows what would help"


def count_good_outfits(
    wardrobe: list[Item], occasion: str = "Casual", weather: str = "Mild"
) -> int:
    """How many distinct outfits clear the GOOD_ENOUGH bar (no repeat limit)."""
    return len(
        generate_outfits(
            wardrobe, occasion, weather, limit=10**9, max_repeats=10**9
        )
    )
