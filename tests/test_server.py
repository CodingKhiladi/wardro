"""API and cutout tests. Background removal is stubbed so tests stay fast and offline."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import server
from wardro import cutout


def jpeg_bytes(size=(400, 400), color=(120, 30, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(server, "load_dotenv", lambda *a, **k: None)
    return TestClient(server.create_app(tmp_path))


def test_trim_crops_to_garment_with_padding():
    img = Image.new("RGBA", (500, 500), (0, 0, 0, 0))
    img.paste((200, 0, 0, 255), (100, 150, 300, 450))  # 200 x 300 garment
    out = cutout.trim(img)
    pad = round(300 * cutout.PAD)
    assert out.size == (200 + 2 * pad, 300 + 2 * pad)


def test_trim_leaves_fully_transparent_image_alone():
    img = Image.new("RGBA", (50, 50), (0, 0, 0, 0))
    assert cutout.trim(img).size == (50, 50)


def test_empty_wardrobe_then_sample(client):
    assert client.get("/api/items").json() == []
    items = client.post("/api/sample").json()
    assert len(items) == 12
    # loading the sample twice doesn't double it
    assert len(client.post("/api/sample").json()) == 12


def test_drawn_art_for_items_without_photo(client):
    item = client.post("/api/sample").json()[0]
    r = client.get(item["art"])
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert 'preserveAspectRatio="none"' in r.text


def test_add_with_photo_saves_cutout(client, monkeypatch):
    png = io.BytesIO()
    Image.new("RGBA", (10, 10), (1, 2, 3, 255)).save(png, "PNG")
    monkeypatch.setattr(cutout, "cutout", lambda jpeg: png.getvalue())

    r = client.post(
        "/api/items",
        data={"name": "Maroon tee", "category": "top", "colors": "burgundy, white", "formality": "2"},
        files={"photo": ("tee.jpg", jpeg_bytes(), "image/jpeg")},
    )
    assert r.status_code == 200
    item = r.json()
    assert item["colors"] == ["maroon", "white"]  # aliases normalised
    assert item["has_cutout"] is True
    art = client.get(item["art"])
    assert art.headers["content-type"] == "image/png"


def test_add_without_photo_and_remove(client):
    r = client.post("/api/items", data={"name": "Navy chinos", "category": "bottom", "colors": "navy"})
    item_id = r.json()["id"]
    assert r.json()["has_cutout"] is False
    assert client.delete(f"/api/items/{item_id}").json() == {"ok": True}
    assert client.get("/api/items").json() == []
    assert client.delete(f"/api/items/{item_id}").status_code == 404


def test_bad_input_is_rejected(client):
    r = client.post("/api/items", data={"name": "x", "category": "hat", "colors": "red"})
    assert r.status_code == 400
    r = client.post("/api/items", data={"name": "x", "category": "top", "colors": "not-a-colour"})
    assert r.status_code == 400
    r = client.post(
        "/api/items",
        data={"name": "x", "category": "top", "colors": "red"},
        files={"photo": ("a.jpg", b"not an image", "image/jpeg")},
    )
    assert r.status_code == 400


def test_tagging_off_without_key(client):
    assert client.get("/api/config").json()["tagging"] is False
    r = client.post("/api/tag", files={"photo": ("a.jpg", jpeg_bytes(), "image/jpeg")})
    assert r.status_code == 400


def test_outfits_for_one_piece(client):
    items = {i["name"]: i for i in client.post("/api/sample").json()}
    shirt = items["Maroon shirt"]
    data = client.get(f"/api/items/{shirt['id']}/outfits").json()
    assert data["occasion"] == "Smart casual"  # picked from how formal the shirt is
    assert data["outfits"], data["note"]
    matches = [o["match"] for o in data["outfits"]]
    assert matches == sorted(matches, reverse=True)
    for o in data["outfits"]:
        assert shirt["id"] in [i["id"] for i in o["items"]]


def test_layered_outfits_say_so(client):
    items = {i["name"]: i for i in client.post("/api/sample").json()}
    jacket = items["Olive bomber jacket"]
    data = client.get(f"/api/items/{jacket['id']}/outfits", params={"weather": "Cold"}).json()
    assert any("layered with the olive bomber jacket" in o["reasons"] for o in data["outfits"])


def test_no_outfits_explains_why(client):
    items = {i["name"]: i for i in client.post("/api/sample").json()}
    hoodie = items["Mustard hoodie"]
    data = client.get(f"/api/items/{hoodie['id']}/outfits", params={"weather": "Hot"}).json()
    assert data["outfits"] == []
    assert data["note"] == "Too warm to wear on a hot day"
    blazer = items["Navy blazer"]
    data = client.get(f"/api/items/{blazer['id']}/outfits", params={"occasion": "Casual"}).json()
    assert data["note"].startswith("Too dressy")


def test_wear_logs_and_rejects_unknown(client):
    items = client.post("/api/sample").json()
    ids = [items[0]["id"], items[5]["id"]]
    assert client.post("/api/wear", json={"item_ids": ids}).json() == {"ok": True}
    assert client.post("/api/wear", json={"item_ids": ["nope"]}).status_code == 400


def test_buy_next_for_wardrobe_and_piece(client):
    items = {i["name"]: i for i in client.post("/api/sample").json()}
    general = client.get("/api/buy").json()
    assert general["suggestions"][0]["name"] == "Denim jacket"
    gains = [s["new_outfits"] for s in general["suggestions"]]
    assert gains == sorted(gains, reverse=True)

    shirt = items["Maroon shirt"]
    mine = client.get(f"/api/items/{shirt['id']}/buy").json()["suggestions"]
    assert mine and all(s["category"] != "top" for s in mine)  # another top can't help a top
    assert client.get(mine[0]["art"]).status_code == 200


def test_check_purchase_verdicts(client):
    client.post("/api/sample")
    good = client.post("/api/check", json={"category": "bottom", "colors": ["navy"], "formality": 4}).json()
    assert good["label"] == "Worth buying" and good["gain"] > 0
    dup = client.post("/api/check", json={"category": "shoes", "colors": ["white"], "formality": 2}).json()
    assert dup["label"] == "You already have this"
    assert client.post("/api/check", json={"category": "hat", "colors": ["red"]}).status_code == 400


def test_stats_track_wears(client):
    items = client.post("/api/sample").json()
    s = client.get("/api/stats").json()
    assert s["pieces"] == 12 and s["worn_30_pct"] == 0 and s["tracking"] is False
    client.post("/api/wear", json={"item_ids": [items[0]["id"], items[1]["id"], items[2]["id"]]})
    s = client.get("/api/stats").json()
    assert s["worn_30_pct"] == 25 and s["tracking"] is True
    assert len(s["never_worn"]) == 9


def test_classifier_guesses_a_category(client):
    import pytest
    from wardro import classifier

    if not classifier.available():
        pytest.skip("offline classifier not installed")
    assert client.get("/api/config").json()["classifier"] is True
    r = client.post("/api/classify", files={"photo": ("a.jpg", jpeg_bytes(), "image/jpeg")})
    assert r.status_code == 200
    body = r.json()
    assert body["category"] in {"top", "bottom", "dress", "outerwear", "shoes", "accessory"}
    assert 0 < body["confidence"] <= 1
    assert len(body["ranked"]) == 3


def test_classify_rejects_non_images(client):
    r = client.post("/api/classify", files={"photo": ("a.jpg", b"not an image", "image/jpeg")})
    assert r.status_code == 400
