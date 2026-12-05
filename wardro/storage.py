"""Save the wardrobe, photos and wear history to a local data folder."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from .models import Item

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "data"


class Wardrobe:
    def __init__(self, data_dir: Path | str = DEFAULT_DIR) -> None:
        self.dir = Path(data_dir)
        self.images = self.dir / "images"
        self.images.mkdir(parents=True, exist_ok=True)
        self._items_file = self.dir / "wardrobe.json"
        self._wears_file = self.dir / "wears.json"

    # ---- items -------------------------------------------------------------
    def items(self) -> list[Item]:
        if not self._items_file.exists():
            return []
        raw = json.loads(self._items_file.read_text(encoding="utf-8"))
        return [Item.from_dict(d) for d in raw]

    def _save_items(self, items: list[Item]) -> None:
        self._items_file.write_text(
            json.dumps([i.to_dict() for i in items], indent=2), encoding="utf-8"
        )

    def add(
        self, item: Item, image_bytes: bytes | None = None, cutout_bytes: bytes | None = None
    ) -> Item:
        if image_bytes:
            name = f"{item.id}.jpg"
            (self.images / name).write_bytes(image_bytes)
            item.image_file = name
        if cutout_bytes:
            name = f"{item.id}.png"
            (self.images / name).write_bytes(cutout_bytes)
            item.cutout_file = name
        self._save_items(self.items() + [item])
        return item

    def update(self, item: Item) -> None:
        self._save_items([item if i.id == item.id else i for i in self.items()])

    def remove(self, item_id: str) -> None:
        items = self.items()
        for i in items:
            if i.id == item_id:
                for f in (i.image_file, i.cutout_file):
                    if f:
                        (self.images / f).unlink(missing_ok=True)
        self._save_items([i for i in items if i.id != item_id])

    def image_path(self, item: Item) -> Path | None:
        if item.image_file and (self.images / item.image_file).exists():
            return self.images / item.image_file
        return None

    def cutout_path(self, item: Item) -> Path | None:
        if item.cutout_file and (self.images / item.cutout_file).exists():
            return self.images / item.cutout_file
        return None

    def get(self, item_id: str) -> Item | None:
        return next((i for i in self.items() if i.id == item_id), None)

    # ---- wear history ------------------------------------------------------
    def wears(self) -> list[dict]:
        if not self._wears_file.exists():
            return []
        return json.loads(self._wears_file.read_text(encoding="utf-8"))

    def log_wear(self, item_ids: list[str], on: date | None = None) -> None:
        entry = {"date": (on or date.today()).isoformat(), "items": list(item_ids)}
        self._wears_file.write_text(
            json.dumps(self.wears() + [entry], indent=2), encoding="utf-8"
        )

    def wear_counts(self, days: int | None = None) -> Counter:
        cutoff = (date.today() - timedelta(days=days)).isoformat() if days else ""
        counts: Counter = Counter()
        for w in self.wears():
            if w["date"] >= cutoff:
                counts.update(w["items"])
        return counts
