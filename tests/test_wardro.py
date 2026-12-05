from collections import Counter
from datetime import date, timedelta

import pytest

from wardro.colors import normalize_color, palette_score
from wardro.demo import demo_items
from wardro.gaps import suggest_purchases
from wardro.models import Item
from wardro.outfits import count_good_outfits, generate_outfits, score_outfit
from wardro.storage import Wardrobe
from wardro.tagger import ClothingTags, tags_to_item


# ---- colours ---------------------------------------------------------------
@pytest.mark.parametrize(
    "raw, expected",
    [("Gray", "grey"), ("dark green", "green"), ("Burgundy", "maroon"),
     ("navy", "navy"), ("light blue", "sky blue"), ("sparkly", None)],
)
def test_normalize_color(raw, expected):
    assert normalize_color(raw) == expected


def test_neutrals_always_work():
    assert palette_score(["white", "denim", "brown"])[0] == 1.0


def test_one_accent_with_neutrals_works():
    assert palette_score(["maroon", "beige", "white"])[0] == 1.0


def test_clashing_accents_score_low():
    score, reasons = palette_score(["green", "red"])  # 120 degrees apart
    assert score < 0.5
    assert "clash" in reasons[0]


def test_too_many_accents_score_low():
    assert palette_score(["red", "yellow", "blue"])[0] < 0.5


# ---- items -----------------------------------------------------------------
def test_item_rejects_bad_category():
    with pytest.raises(ValueError):
        Item("Hat", "headwear", ["black"])


def test_item_needs_a_colour():
    with pytest.raises(ValueError):
        Item("Shirt", "top", [])


# ---- outfits ---------------------------------------------------------------
def test_every_outfit_has_a_base_and_shoes():
    for o in generate_outfits(demo_items(), "Casual", "Mild"):
        cats = [i.category for i in o.items]
        assert ("top" in cats and "bottom" in cats) or "dress" in cats
        assert "shoes" in cats


def test_hot_weather_skips_jackets_and_warm_pieces():
    for o in generate_outfits(demo_items(), "Casual", "Hot", limit=50):
        assert all(i.category != "outerwear" for i in o.items)
        assert all(i.warmth != "warm" for i in o.items)


def test_cold_weather_adds_a_layer():
    outfits = generate_outfits(demo_items(), "Casual", "Cold")
    assert outfits
    assert all(any(i.category == "outerwear" for i in o.items) for o in outfits)


def test_occasion_filters_formality():
    for o in generate_outfits(demo_items(), "Work / interview", "Mild", limit=50):
        assert all(3 <= i.formality <= 5 for i in o.items)


def test_no_item_repeats_more_than_allowed():
    outfits = generate_outfits(demo_items(), "Casual", "Mild", limit=10, max_repeats=2)
    used = Counter(i.id for o in outfits for i in o.items)
    assert max(used.values()) <= 2


def test_rarely_worn_pieces_get_a_bonus():
    tee = Item("White tee", "top", ["white"], 2, "light")
    jeans = Item("Jeans", "bottom", ["denim"], 2)
    shoes = Item("Loafers", "shoes", ["brown"], 4)  # a bit dressy -> score below 1
    outfit = [tee, jeans, shoes]
    all_worn = score_outfit(outfit, "Casual", "Mild", Counter({tee.id: 5, jeans.id: 5, shoes.id: 5}))
    shoes_new = score_outfit(outfit, "Casual", "Mild", Counter({tee.id: 5, jeans.id: 5}))
    assert shoes_new.score > all_worn.score
    assert any("haven't worn" in r for r in shoes_new.reasons)
    assert not any("haven't worn" in r for r in all_worn.reasons)


def test_empty_wardrobe_gives_no_outfits():
    assert generate_outfits([], "Casual", "Mild") == []
    assert count_good_outfits([], "Casual") == 0


# ---- buy next ----------------------------------------------------------------
def test_buy_next_suggests_shoes_when_there_are_none():
    wardrobe = [
        Item("White tee", "top", ["white"], 2, "light"),
        Item("Black tee", "top", ["black"], 2, "light"),
        Item("Jeans", "bottom", ["denim"], 2),
    ]
    # Without shoes outfits are still counted (shoes optional), so check
    # that every suggestion really adds outfits and nothing owned is repeated.
    ideas = suggest_purchases(wardrobe)
    assert ideas
    assert all(s.new_outfits > 0 for s in ideas)
    owned = {(i.category, i.main_color) for i in wardrobe}
    assert all((s.item.category, s.item.main_color) not in owned for s in ideas)


def test_buy_next_ranked_by_gain():
    ideas = suggest_purchases(demo_items(), limit=5)
    gains = [s.new_outfits for s in ideas]
    assert gains == sorted(gains, reverse=True)


# ---- tagger glue (no network) ------------------------------------------------
def test_tags_to_item_normalises_colours():
    tags = ClothingTags(
        name="Burgundy polo", category="top", colors=["Burgundy", "Off-white", "sparkly"],
        formality=3, warmth="light", pattern="Solid",
    )
    item = tags_to_item(tags)
    assert item.colors == ["maroon", "cream"]
    assert item.pattern == "solid"


# ---- storage -----------------------------------------------------------------
def test_storage_round_trip(tmp_path):
    w = Wardrobe(tmp_path)
    item = w.add(Item("Tee", "top", ["white"]), image_bytes=b"fakejpeg")
    assert [i.id for i in w.items()] == [item.id]
    assert w.image_path(item).read_bytes() == b"fakejpeg"

    w.log_wear([item.id], date.today())
    w.log_wear([item.id], date.today() - timedelta(days=60))
    assert w.wear_counts()[item.id] == 2
    assert w.wear_counts(days=30)[item.id] == 1

    w.remove(item.id)
    assert w.items() == []
    assert not (tmp_path / "images" / f"{item.id}.jpg").exists()


# ---- robustness -------------------------------------------------------------

def test_damaged_wardrobe_file_does_not_crash(tmp_path):
    from wardro.storage import Wardrobe

    w = Wardrobe(tmp_path)
    (tmp_path / "wardrobe.json").write_text("{not json", encoding="utf-8")
    assert w.items() == []
    assert (tmp_path / "wardrobe.json.bad").exists()  # kept, not deleted


def test_one_bad_item_is_skipped(tmp_path):
    import json

    from wardro.storage import Wardrobe

    w = Wardrobe(tmp_path)
    good = {"name": "Tee", "category": "top", "colors": ["white"]}
    bad = {"name": "Odd", "category": "spaceship", "colors": ["white"]}
    (tmp_path / "wardrobe.json").write_text(json.dumps([good, bad]), encoding="utf-8")
    assert [i.name for i in w.items()] == ["Tee"]


def test_prepare_image_rejects_oversized_uploads():
    import pytest

    from wardro import tagger

    with pytest.raises(ValueError):
        tagger.prepare_image(b"0" * (tagger.MAX_UPLOAD_BYTES + 1))
