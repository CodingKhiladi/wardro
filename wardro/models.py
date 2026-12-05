"""Core data types for Wardro."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import date

CATEGORIES = ["top", "bottom", "dress", "outerwear", "shoes", "accessory"]

# 1 = loungewear, 2 = casual, 3 = smart casual, 4 = business, 5 = formal
FORMALITY_LABELS = {
    1: "Lounge",
    2: "Casual",
    3: "Smart casual",
    4: "Business",
    5: "Formal",
}

WARMTH_LEVELS = ["light", "medium", "warm"]  # how warm the piece keeps you


@dataclass
class Item:
    """One piece of clothing in the wardrobe."""

    name: str
    category: str
    colors: list[str]
    formality: int = 2
    warmth: str = "medium"
    pattern: str = "solid"
    image_file: str | None = None
    cutout_file: str | None = None  # transparent PNG for the rack
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    added_on: str = field(default_factory=lambda: date.today().isoformat())

    def __post_init__(self) -> None:
        if self.category not in CATEGORIES:
            raise ValueError(f"Unknown category: {self.category!r}")
        if not 1 <= self.formality <= 5:
            raise ValueError("formality must be between 1 and 5")
        if self.warmth not in WARMTH_LEVELS:
            raise ValueError(f"Unknown warmth: {self.warmth!r}")
        if not self.colors:
            raise ValueError("an item needs at least one colour")

    @property
    def main_color(self) -> str:
        return self.colors[0]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Item":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class Outfit:
    """A combination of items with a score and the reasons behind it."""

    items: list[Item]
    score: float
    reasons: list[str]

    @property
    def key(self) -> tuple[str, ...]:
        return tuple(sorted(i.id for i in self.items))
