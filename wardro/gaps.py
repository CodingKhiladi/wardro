"""'What should I buy next?' - find the one piece that unlocks the most outfits."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Item
from .outfits import OCCASIONS, count_good_outfits, outfits_with

# Versatile basics worth considering. Wardro only suggests ones you don't own.
BASICS = [
    Item("White t-shirt", "top", ["white"], formality=2, warmth="light"),
    Item("Black t-shirt", "top", ["black"], formality=2, warmth="light"),
    Item("White shirt", "top", ["white"], formality=4, warmth="light"),
    Item("Sky blue shirt", "top", ["sky blue"], formality=3, warmth="light"),
    Item("Grey sweatshirt", "top", ["grey"], formality=2, warmth="warm"),
    Item("Navy polo", "top", ["navy"], formality=3, warmth="light"),
    Item("Blue jeans", "bottom", ["denim"], formality=2),
    Item("Black jeans", "bottom", ["black"], formality=2),
    Item("Beige chinos", "bottom", ["beige"], formality=3),
    Item("Navy trousers", "bottom", ["navy"], formality=4),
    Item("White sneakers", "shoes", ["white"], formality=2),
    Item("Brown loafers", "shoes", ["brown"], formality=4),
    Item("Black formal shoes", "shoes", ["black"], formality=5),
    Item("Navy blazer", "outerwear", ["navy"], formality=4, warmth="medium"),
    Item("Denim jacket", "outerwear", ["denim"], formality=2, warmth="medium"),
]

DEFAULT_OCCASIONS = ("Casual", "Smart casual", "Work / interview")


@dataclass
class Suggestion:
    item: Item
    new_outfits: int
    before: int


def _already_owned(candidate: Item, wardrobe: list[Item]) -> bool:
    return any(
        i.category == candidate.category and i.main_color == candidate.main_color
        for i in wardrobe
    )


def _total(wardrobe: list[Item], occasions: tuple[str, ...]) -> int:
    return sum(count_good_outfits(wardrobe, occ, "Mild") for occ in occasions)


def suggest_purchases(
    wardrobe: list[Item],
    occasions: tuple[str, ...] = DEFAULT_OCCASIONS,
    limit: int = 3,
) -> list[Suggestion]:
    """Rank basics you don't own by how many new good outfits each one adds."""
    before = _total(wardrobe, occasions)
    results = []
    for basic in BASICS:
        if _already_owned(basic, wardrobe):
            continue
        after = _total(wardrobe + [basic], occasions)
        if after > before:
            results.append(Suggestion(basic, after - before, before))
    results.sort(key=lambda s: s.new_outfits, reverse=True)
    return results[:limit]


# ---- buying with one piece in mind ----------------------------------------------

def piece_occasions(piece: Item) -> tuple[str, ...]:
    """The everyday occasions this piece can be worn to."""
    fits = tuple(o for o in DEFAULT_OCCASIONS if OCCASIONS[o][0] <= piece.formality <= OCCASIONS[o][1])
    return fits or tuple(o for o in OCCASIONS if OCCASIONS[o][0] <= piece.formality <= OCCASIONS[o][1])


def _total_with(piece: Item, wardrobe: list[Item], occasions: tuple[str, ...]) -> int:
    return sum(
        len(outfits_with(piece, wardrobe, occ, "Mild", limit=10**9, max_repeats=10**9))
        for occ in occasions
    )


def suggest_for_piece(piece: Item, wardrobe: list[Item], limit: int = 3) -> list[Suggestion]:
    """Basics that would give this one piece the most new outfits."""
    occasions = piece_occasions(piece)
    if piece.category == "accessory" or not occasions:
        return []
    before = _total_with(piece, wardrobe, occasions)
    results = []
    for basic in BASICS:
        if basic.category == piece.category or _already_owned(basic, wardrobe):
            continue
        after = _total_with(piece, wardrobe + [basic], occasions)
        if after > before:
            results.append(Suggestion(basic, after - before, before))
    results.sort(key=lambda s: s.new_outfits, reverse=True)
    return results[:limit]


NOUNS = {  # category -> (one, several)
    "top": ("top", "tops"), "bottom": ("bottom", "bottoms"), "dress": ("dress", "dresses"),
    "outerwear": ("layer", "layers"), "shoes": ("pair of shoes", "pairs of shoes"),
    "accessory": ("accessory", "accessories"),
}


@dataclass
class Verdict:
    before: int
    after: int
    label: str
    advice: str

    @property
    def gain(self) -> int:
        return self.after - self.before


def check_purchase(candidate: Item, wardrobe: list[Item],
                   occasions: tuple[str, ...] = DEFAULT_OCCASIONS) -> Verdict:
    """Before you buy something: how many new good outfits would it give you?"""
    before = _total(wardrobe, occasions)
    after = _total(wardrobe + [candidate], occasions)
    gain = after - before
    owned = sum(
        1 for i in wardrobe
        if i.category == candidate.category and i.main_color == candidate.main_color
    )
    best = max((s.new_outfits for s in suggest_purchases(wardrobe, occasions, limit=1)), default=0)

    if owned:
        label = "You already have this"
        advice = (f"You own {'a' if owned == 1 else owned} {candidate.main_color} "
                  f"{NOUNS[candidate.category][owned > 1]} already, so it mostly repeats outfits you can wear today")
    elif gain == 0:
        label, advice = "Skip it", "It doesn't make a single new outfit with what you own"
    elif best and gain >= 0.6 * best:
        label, advice = "Worth buying", "It works with a lot of what you already own"
    elif gain >= 5:
        label, advice = "Some use", "It adds outfits, but a basic from Buy next would add more"
    else:
        label, advice = "Probably skip", "It only adds a few outfits"
    return Verdict(before, after, label, advice)
