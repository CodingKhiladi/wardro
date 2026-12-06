"""Offline clothing classifier: guesses a photo's category without any API key.

A MobileNetV3 backbone (ONNX) turns the photo into 960 numbers; a small
logistic-regression head turns those into one of Wardro's six categories.
Trained by tools/train_classifier.py; accuracy is in models_data/metrics.json.
"""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

DATA = Path(__file__).parent / "models_data"
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)


def available() -> bool:
    if not (DATA / "backbone.onnx").exists() or not (DATA / "heads.npz").exists():
        return False
    try:
        import numpy  # noqa: F401
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


@lru_cache(maxsize=1)
def _load():
    import numpy as np
    import onnxruntime as ort

    heads = np.load(DATA / "heads.npz", allow_pickle=False)
    session = ort.InferenceSession(str(DATA / "backbone.onnx"), providers=["CPUExecutionProvider"])
    return session, heads["cat_w"], heads["cat_b"], [str(x) for x in heads["cat_labels"]]


def _prepare(data: bytes):
    import numpy as np

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGBA")
    flat = Image.new("RGBA", img.size, (255, 255, 255, 255))  # the training photos are on white
    flat.alpha_composite(img)
    img = flat.convert("RGB").resize((224, 224))
    arr = (np.asarray(img, dtype=np.float32) / 255 - np.array(MEAN, dtype=np.float32)) / np.array(STD, dtype=np.float32)
    return arr.transpose(2, 0, 1)[None].astype(np.float32)


def classify(data: bytes) -> list[tuple[str, float]]:
    """Return (category, probability) pairs, most likely first."""
    import numpy as np

    session, w, b, labels = _load()
    feats = session.run(None, {"image": _prepare(data)})[0]
    logits = feats @ w.T + b
    p = np.exp(logits - logits.max())
    p = (p / p.sum())[0]
    order = np.argsort(-p)
    return [(labels[i], float(p[i])) for i in order]
