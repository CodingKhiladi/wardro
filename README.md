<p align="center">
  <img src="web/hanger.svg" width="48" alt="">
</p>

<h1 align="center">Wardro</h1>

<p align="center">
  Photograph your clothes, hang them on a virtual rack, and get outfits from what you already own.<br>
  Before you buy anything new, see how many outfits it would actually add.
</p>

<p align="center">
  <a href="https://github.com/CodingKhiladi/wardro/actions/workflows/tests.yml"><img src="https://github.com/CodingKhiladi/wardro/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-34558b" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/FastAPI-backend-34558b" alt="FastAPI">
  <img src="https://img.shields.io/badge/license-MIT-34558b" alt="MIT license">
</p>

![The Wardro rack with twelve pieces hanging and two pairs of shoes on the shelf](docs/rack.png)

> "I have nothing to wear" usually means "I can't see what I have."

## What it does

**The rack.** Every piece hangs on a clothes rail, with shoes on the shelf below. Move the
cursor along it and pieces magnify like the macOS dock. Click one to lift it off the rail.

**Outfits for one piece.** A picked-up piece shows every outfit it works in, best first, with
the reason each one works.

![The maroon shirt picked up, with six outfits ranked by match](docs/piece.png)

**Buy next.** Wardro tries common basics you don't own and counts how many *new* good
outfits each one would make with your clothes. Buy the biggest number, not whatever
looked nice in the shop. A **check before you buy** form tells you whether something
you're eyeing is worth it, or whether you already own it.

![Buy next: a denim jacket adds 46 outfits, navy trousers 28, a navy polo 26](docs/buy-next.png)

**Also in the app:**

- **Cutouts.** Each photo's background is removed on your own machine with [rembg](https://github.com/danielgatis/rembg), so the garment hangs on its own.
- **AI tagging.** Gemini's vision model reads a photo and fills in type, colours, formality (1-5) and warmth. You check the tags and save.
- **Wear tracking.** Press "Wear this today". Suggestions lean towards pieces you rarely wear.
- **Your wardrobe in numbers.** How much of it you wore in the last 30 days, and what you've never worn.

## How outfit scoring works

```
score = 0.45 × colour harmony + 0.35 × formality fit + 0.20 × weather fit  (+ small bonus for rarely worn pieces)
```

- **Colour harmony.** Neutrals (black, white, grey, navy, beige, denim…) go with anything.
  One accent colour with neutrals scores full marks. Two accents score well when they sit
  close on the colour wheel (analogous) or opposite (complementary), and badly otherwise.
  Three or more accents is too many.
- **Formality fit.** Each occasion has an ideal level. Pieces far from it, or outfits that
  mix very casual and very dressy pieces, lose points.
- **Weather.** Hot days drop jackets and warm pieces; cold days need a layer.

Only outfits scoring 60% or more are shown, spread across your clothes so one favourite
shirt doesn't win every time. All of this lives in [`wardro/outfits.py`](wardro/outfits.py)
and [`wardro/colors.py`](wardro/colors.py) and runs without any API.

"Buy next" reuses the same scorer: for each candidate basic it counts good outfits across
casual, smart casual and work before and after adding it ([`wardro/gaps.py`](wardro/gaps.py)).

## Run it

```bash
git clone https://github.com/CodingKhiladi/wardro.git
cd wardro
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # optional: paste a free Gemini key for photo tagging
uvicorn server:app --port 8502  # open http://localhost:8502
```

No key? Everything still works: tag pieces by hand, or press **Try a sample wardrobe** to
load 12 example pieces. A free Gemini key is at
[aistudio.google.com/apikey](https://aistudio.google.com/apikey).

## Offline classifier

With no API key, adding a photo still guesses its **category** (top, bottom, dress, outerwear,
shoes, accessory) on your machine, with no network. It is a frozen MobileNetV3-Large
([`backbone.onnx`](wardro/models_data), 6 MB, half precision: same predictions as full precision on 657 test photos) plus a logistic-regression head, run with
onnxruntime ([`wardro/classifier.py`](wardro/classifier.py)).

| | |
|---|---|
| Trained on | 10,776 photos from the open [Fashion Product Images (small)](https://huggingface.co/datasets/ashraq/fashion-product-images-small) set, capped at 2,500 per category |
| Held-out test set | 2,156 photos (20%, never used for training) |
| **Category accuracy** | **96.3%** |
| Weak spots | outerwear 71% F1, dress 83% F1 (only 299 and 480 training photos) |

Honest caveats: these are clean catalogue shots on a plain background, so photos taken in a
messy room will score lower, and I have not measured that. It guesses the category only: a
colour head scored 61%, too unreliable to ship, so colours still need Gemini or a human.
I used this dataset because DeepFashion needs an access request. Retrain with
`python tools/train_classifier.py` (needs torch, scikit-learn, datasets); the numbers above come from
[`metrics.json`](wardro/models_data/metrics.json).

The cutout model (about 170 MB) downloads once, on your first photo.

## Tests

```bash
pytest
```

43 tests cover colour harmony, outfit scoring, buy-next maths, the JSON API, and damaged-data and oversized-upload handling. They run
on every push.

## Project layout

```
server.py           FastAPI server: the rack page and a small JSON API
web/                the rack page (plain HTML, CSS and JavaScript, no build step)
wardro/
  models.py         Item and Outfit types
  colors.py         colour vocabulary and harmony rules
  outfits.py        outfit generation and scoring, outfits for one piece
  gaps.py           buy next and the check before you buy
  tagger.py         Gemini vision tagging (structured JSON output)
  classifier.py     offline category classifier (ONNX), weights in models_data/
  cutout.py         background removal with rembg
  garments.py       drawn garments for pieces without a photo
  storage.py        local JSON and image storage, wear history
  demo.py           sample wardrobe
tools/              train_classifier.py
tests/              pytest suite
```

Your photos and wardrobe data stay on your machine in `data/`, which is git-ignored.

## Next

- Offline colour detection from the cutout's pixels, to go with the offline category
- Weather from a forecast API instead of picking it by hand
- Learn personal taste from which suggested outfits actually get worn

## License

[MIT](LICENSE) © Deevanshu Garg
