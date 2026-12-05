"""Save the wardrobe, photos and wear history to a local data folder."""

from __future__ import annotations

import json
import os
import threading
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from .models import Item

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "data"
_lock = threading.RLock()  # requests run in threads; read-then-write must not interleave


def _write_json(path: Path, data) -> None:
    """Write atomically, so a crash mid-write can't leave a half-written file."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path) -> list:
    """Read a list from JSON; a missing or damaged file counts as empty (a damaged one is kept as .bad)."""
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
    except ValueError:
        pass
    os.replace(path, path.with_suffix(path.suffix + ".bad"))
    return []


class Wardrobe:
    def __init__(self, data_dir: Path | str = DEFAULT_DIR) -> None:
        self.dir = Path(data_dir)
        self.images = self.dir / "images"
        self.images.mkdir(parents=True, exist_ok=True)
        self._items_file = self.dir / "wardrobe.json"
        self._wears_file = self.dir / "wears.json"

    # ---- items -------------------------------------------------------------
    def items(self) -> list[Item]:
        items = []
        for d in _read_json(self._items_file):
            try:
                items.append(Item.from_dict(d))
            except (TypeError, ValueError):
                continue  # skip one bad entry instead of losing the whole wardrobe
        return items

    def _save_items(self, items: list[Item]) -> None:
        _write_json(self._items_file, [i.to_dict() for i in items])

    def add(
        self, item: Item, image_bytes: bytes | None = None, cutout_bytes: bytes | None = None
    ) -> Item:
        with _lock:
            return self._add(item, image_bytes, cutout_bytes)

    def _add(self, item: Item, image_bytes: bytes | None, cutout_bytes: bytes | None) -> Item:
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
        with _lock:
            self._save_items([item if i.id == item.id else i for i in self.items()])

    def remove(self, item_id: str) -> None:
        with _lock:
            self._remove(item_id)

    def _remove(self, item_id: str) -> None:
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
        return [w for w in _read_json(self._wears_file) if isinstance(w, dict) and "date" in w and "items" in w]

    def log_wear(self, item_ids: list[str], on: date | None = None) -> None:
        entry = {"date": (on or date.today()).isoformat(), "items": list(item_ids)}
        with _lock:
            _write_json(self._wears_file, self.wears() + [entry])

    def wear_counts(self, days: int | None = None) -> Counter:
        cutoff = (date.today() - timedelta(days=days)).isoformat() if days else ""
        counts: Counter = Counter()
        for w in self.wears():
            if w["date"] >= cutoff:
                counts.update(w["items"])
        return counts
