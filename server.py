"""Wardro web server: the rack page plus a small JSON API.

Run with:  uvicorn server:app --port 8502
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote

from datetime import date

from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from wardro import classifier, cutout
from wardro.colors import KNOWN_COLORS, normalize_color
from wardro.demo import SWATCH, demo_items
from wardro.garments import garment_svg
from wardro.models import CATEGORIES, FORMALITY_LABELS, WARMTH_LEVELS, Item
from wardro.gaps import DEFAULT_OCCASIONS, Suggestion, check_purchase, piece_occasions, suggest_for_piece, suggest_purchases
from wardro.outfits import (
    OCCASIONS, WEATHER, best_occasion, count_good_outfits, generate_outfits, outfits_with, why_no_outfits,
)
from wardro.storage import DEFAULT_DIR, Wardrobe
from wardro.tagger import TaggingError, api_key, prepare_image, tag_photo

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Read KEY=value lines from .env without overriding real env vars."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            if v.strip():
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def item_json(item: Item, wardrobe: Wardrobe) -> dict:
    d = item.to_dict()
    d["formality_label"] = FORMALITY_LABELS[item.formality]
    d["swatches"] = [SWATCH.get(c, "#b8b8b8") for c in item.colors]
    d["has_cutout"] = wardrobe.cutout_path(item) is not None
    d["art"] = f"/api/items/{item.id}/art?v={item.cutout_file or 'drawn'}"
    return d


def art_url(category: str, color: str) -> str:
    return f"/api/art/{category}/{quote(color)}"


def suggestion_json(s: Suggestion) -> dict:
    return {
        "name": s.item.name,
        "category": s.item.category,
        "colors": s.item.colors,
        "swatches": [SWATCH.get(c, "#b8b8b8") for c in s.item.colors],
        "art": art_url(s.item.category, s.item.main_color),
        "new_outfits": s.new_outfits,
        "before": s.before,
    }


def occasion_words(occasions) -> str:
    words = [o.split(" / ")[0].lower() for o in occasions]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def create_app(data_dir: Path | str = DEFAULT_DIR) -> FastAPI:
    load_dotenv()
    app = FastAPI(title="Wardro")
    wardrobe = Wardrobe(data_dir)

    @app.get("/api/config")
    def config() -> dict:
        return {
            "tagging": bool(api_key()),
            "classifier": classifier.available(),
            "cutouts": cutout.available(),
            "categories": CATEGORIES,
            "colors": KNOWN_COLORS,
            "swatches": SWATCH,
            "formality": FORMALITY_LABELS,
            "warmth": WARMTH_LEVELS,
            "occasions": list(OCCASIONS),
            "weather": WEATHER,
        }

    @app.get("/api/items")
    def list_items() -> list[dict]:
        return [item_json(i, wardrobe) for i in wardrobe.items()]

    @app.get("/api/items/{item_id}/art")
    def art(item_id: str) -> Response:
        item = wardrobe.get(item_id)
        if not item:
            raise HTTPException(404, "No such item")
        path = wardrobe.cutout_path(item)
        if path:
            return FileResponse(path, media_type="image/png")
        # Let the drawing stretch to the garment's length on the rack.
        svg = garment_svg(item.category, item.main_color, 240).replace(
            'viewBox="0 0 100 100"', 'viewBox="0 0 100 100" preserveAspectRatio="none"'
        )
        return Response(svg, media_type="image/svg+xml")

    @app.get("/api/items/{item_id}/outfits")
    def piece_outfits(item_id: str, occasion: str | None = None, weather: str = "Mild") -> dict:
        items = wardrobe.items()
        piece = next((i for i in items if i.id == item_id), None)
        if not piece:
            raise HTTPException(404, "No such item")
        occasion = occasion if occasion in OCCASIONS else best_occasion(piece)
        weather = weather if weather in WEATHER else "Mild"
        found = outfits_with(piece, items, occasion, weather, wardrobe.wear_counts())
        return {
            "occasion": occasion,
            "weather": weather,
            "outfits": [outfit_json(o) for o in found],
            "note": None if found else why_no_outfits(piece, items, occasion, weather),
        }

    def outfit_json(o) -> dict:
        return {
            "match": round(o.score * 100),
            "reasons": o.reasons,
            "items": [item_json(i, wardrobe) for i in o.items],
        }

    @app.get("/api/outfits")
    def all_outfits(occasion: str = "Casual", weather: str = "Mild") -> dict:
        occasion = occasion if occasion in OCCASIONS else "Casual"
        weather = weather if weather in WEATHER else "Mild"
        found = generate_outfits(wardrobe.items(), occasion, weather, wardrobe.wear_counts())
        return {"occasion": occasion, "weather": weather, "outfits": [outfit_json(o) for o in found]}

    @app.get("/api/buy")
    def buy_next() -> dict:
        items = wardrobe.items()
        return {
            "for": occasion_words(DEFAULT_OCCASIONS),
            "suggestions": [suggestion_json(s) for s in suggest_purchases(items)] if len(items) >= 3 else [],
        }

    @app.get("/api/items/{item_id}/buy")
    def buy_for_piece(item_id: str) -> dict:
        items = wardrobe.items()
        piece = next((i for i in items if i.id == item_id), None)
        if not piece:
            raise HTTPException(404, "No such item")
        return {
            "for": occasion_words(piece_occasions(piece)),
            "suggestions": [suggestion_json(s) for s in suggest_for_piece(piece, items)],
        }

    @app.post("/api/check")
    def check(
        category: str = Body(...), colors: list[str] = Body(...),
        formality: int = Body(2), warmth: str = Body("medium"),
    ) -> dict:
        picked = [c for c in (normalize_color(x) for x in colors) if c]
        try:
            candidate = Item("Candidate", category, list(dict.fromkeys(picked))[:3], formality, warmth)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        v = check_purchase(candidate, wardrobe.items())
        return {"before": v.before, "after": v.after, "gain": v.gain, "label": v.label, "advice": v.advice,
                "for": occasion_words(DEFAULT_OCCASIONS), "art": art_url(category, candidate.main_color)}

    @app.get("/api/stats")
    def stats() -> dict:
        items = wardrobe.items()
        worn = wardrobe.wear_counts(days=30)
        all_worn = wardrobe.wear_counts()
        by_id = {i.id: i for i in items}
        return {
            "pieces": len(items),
            "worn_30_pct": round(100 * sum(1 for i in items if worn.get(i.id)) / len(items)) if items else 0,
            "good_outfits": sum(count_good_outfits(items, occ, "Mild") for occ in OCCASIONS) if items else 0,
            "tracking": bool(wardrobe.wears()),
            "never_worn": [i.name for i in items if not all_worn.get(i.id)],
            "most_worn": [by_id[i].name for i, _ in worn.most_common(5) if i in by_id],
        }

    @app.get("/api/art/{category}/{color}")
    def drawn_art(category: str, color: str) -> Response:
        if category not in CATEGORIES:
            raise HTTPException(404, "Unknown category")
        svg = garment_svg(category, normalize_color(color) or "grey", 240)
        return Response(svg, media_type="image/svg+xml")

    @app.post("/api/wear")
    def wear(item_ids: list[str] = Body(..., embed=True)) -> dict:
        known = {i.id for i in wardrobe.items()}
        ids = [i for i in item_ids if i in known]
        if not ids:
            raise HTTPException(400, "None of those pieces are in the wardrobe")
        wardrobe.log_wear(ids, date.today())
        return {"ok": True}

    @app.post("/api/classify")
    async def classify(photo: UploadFile = File(...)) -> dict:
        if not classifier.available():
            raise HTTPException(400, "The offline classifier isn't installed")
        try:
            jpeg = prepare_image(await photo.read())
            ranked = await run_in_threadpool(classifier.classify, jpeg)
        except Exception:
            raise HTTPException(400, "That file isn't an image Wardro can read")
        return {
            "category": ranked[0][0],
            "confidence": round(ranked[0][1], 3),
            "ranked": [{"category": c, "confidence": round(p, 3)} for c, p in ranked[:3]],
        }

    @app.post("/api/tag")
    async def tag(photo: UploadFile = File(...)) -> dict:
        if not api_key():
            raise HTTPException(400, "Photo tagging is off: add GEMINI_API_KEY to .env")
        try:
            jpeg = prepare_image(await photo.read())
        except Exception:
            raise HTTPException(400, "That file isn't an image Wardro can read")
        try:
            item = await run_in_threadpool(tag_photo, jpeg)
        except TaggingError as exc:
            raise HTTPException(502, str(exc))
        return item.to_dict()

    @app.post("/api/items")
    async def add_item(
        name: str = Form(...),
        category: str = Form(...),
        colors: str = Form(..., description="Comma-separated, main colour first"),
        formality: int = Form(2),
        warmth: str = Form("medium"),
        photo: UploadFile | None = File(None),
    ) -> dict:
        picked = [c for c in (normalize_color(x) for x in colors.split(",")) if c]
        try:
            item = Item(
                name=name.strip()[:60] or "Unnamed item",
                category=category,
                colors=list(dict.fromkeys(picked))[:3],
                formality=formality,
                warmth=warmth,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc))

        jpeg = png = None
        if photo is not None and photo.filename:
            try:
                jpeg = prepare_image(await photo.read())
            except Exception:
                raise HTTPException(400, "That file isn't an image Wardro can read")
            png = await run_in_threadpool(cutout.cutout, jpeg)
        wardrobe.add(item, image_bytes=jpeg, cutout_bytes=png)
        return item_json(item, wardrobe)

    @app.delete("/api/items/{item_id}")
    def remove_item(item_id: str) -> dict:
        if not wardrobe.get(item_id):
            raise HTTPException(404, "No such item")
        wardrobe.remove(item_id)
        return {"ok": True}

    @app.post("/api/sample")
    def load_sample() -> list[dict]:
        if not wardrobe.items():
            for it in demo_items():
                wardrobe.add(it)
        return [item_json(i, wardrobe) for i in wardrobe.items()]

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(WEB / "index.html")

    app.mount("/static", StaticFiles(directory=WEB), name="static")
    return app


app = create_app()
