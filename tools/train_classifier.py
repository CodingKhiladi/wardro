"""Train Wardro's offline clothing classifier.

Data: ashraq/fashion-product-images-small (Myntra product photos, open on Hugging Face).
Model: frozen MobileNetV3-Large features (ImageNet) + logistic-regression heads for
category (6 classes) and colour (Wardro's vocabulary). The backbone is exported to
ONNX and the heads to a small .npz so the app needs only onnxruntime + numpy.

Run in a separate env (needs torch, torchvision, scikit-learn, datasets):
    python tools/train_classifier.py --out wardro/models_data
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
import torchvision
from datasets import load_dataset
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split

CATEGORY = {
    "top": ["Tshirts", "Shirts", "Tops", "Sweatshirts", "Sweaters", "Tunics", "Kurtas", "Kurtis", "Polo"],
    "bottom": ["Jeans", "Shorts", "Trousers", "Track Pants", "Skirts", "Capris", "Leggings", "Jeggings", "Trousers"],
    "dress": ["Dresses", "Jumpsuit"],
    "outerwear": ["Jackets", "Blazers", "Waistcoat", "Rain Jacket", "Shrug", "Nehru Jackets"],
    "shoes": ["Casual Shoes", "Sports Shoes", "Formal Shoes", "Heels", "Flats", "Sandals", "Flip Flops", "Sports Sandals"],
    "accessory": ["Handbags", "Watches", "Sunglasses", "Wallets", "Belts", "Backpacks", "Caps", "Ties", "Scarves", "Clutches"],
}
ART2CAT = {a: c for c, arts in CATEGORY.items() for a in arts}

COLOR = {
    "Black": "black", "White": "white", "Off White": "cream", "Cream": "cream", "Grey": "grey",
    "Grey Melange": "grey", "Charcoal": "grey", "Steel": "grey", "Silver": "grey", "Navy Blue": "navy",
    "Blue": "blue", "Turquoise Blue": "teal", "Teal": "teal", "Green": "green", "Sea Green": "green",
    "Olive": "olive", "Khaki": "khaki", "Beige": "beige", "Tan": "beige", "Brown": "brown",
    "Coffee Brown": "brown", "Red": "red", "Maroon": "maroon", "Burgundy": "maroon", "Pink": "pink",
    "Magenta": "pink", "Orange": "orange", "Rust": "orange", "Peach": "orange", "Yellow": "yellow",
    "Mustard": "mustard", "Gold": "mustard", "Purple": "purple", "Lavender": "lavender", "Mauve": "lavender",
}

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="wardro/models_data")
    ap.add_argument("--per-class", type=int, default=2500, help="cap images per category")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ds = load_dataset("ashraq/fashion-product-images-small", split="train")
    rng = np.random.default_rng(0)
    arts, cols = ds["articleType"], ds["baseColour"]
    keep, seen = [], {}
    for i in rng.permutation(len(ds)):
        cat = ART2CAT.get(arts[i])
        if cat and seen.get(cat, 0) < args.per_class:
            seen[cat] = seen.get(cat, 0) + 1
            keep.append(int(i))
    print("per category:", seen)

    net = torchvision.models.mobilenet_v3_large(weights=torchvision.models.MobileNet_V3_Large_Weights.IMAGENET1K_V2)
    net.classifier = torch.nn.Identity()  # 960-d pooled features
    net.eval()
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    net.to(dev)

    feats, ycat, ycol = [], [], []
    batch = 64
    for s in range(0, len(keep), batch):
        idx = keep[s : s + batch]
        arr = []
        for i in idx:
            im = ds[i]["image"].convert("RGB").resize((224, 224))
            arr.append((np.asarray(im, dtype=np.float32) / 255 - MEAN) / STD)
        x = torch.from_numpy(np.stack(arr)).permute(0, 3, 1, 2).to(dev)
        with torch.no_grad():
            feats.append(net(x).cpu().numpy())
        ycat += [ART2CAT[arts[i]] for i in idx]
        ycol += [COLOR.get(cols[i], "") for i in idx]
        if (s // batch) % 20 == 0:
            print(f"{s}/{len(keep)}", flush=True)
    X = np.concatenate(feats)
    ycat, ycol = np.array(ycat), np.array(ycol)

    Xtr, Xte, ctr, cte, ltr, lte = train_test_split(X, ycat, ycol, test_size=0.2, random_state=0, stratify=ycat)
    cat_clf = LogisticRegression(max_iter=2000, C=1.0).fit(Xtr, ctr)
    cat_pred = cat_clf.predict(Xte)
    cat_acc = float((cat_pred == cte).mean())
    print(classification_report(cte, cat_pred, digits=3))

    m_tr, m_te = ltr != "", lte != ""
    col_clf = LogisticRegression(max_iter=2000, C=1.0).fit(Xtr[m_tr], ltr[m_tr])
    col_acc = float((col_clf.predict(Xte[m_te]) == lte[m_te]).mean())
    print(f"category accuracy {cat_acc:.4f}   colour accuracy {col_acc:.4f}")

    np.savez(
        out / "heads.npz",
        cat_w=cat_clf.coef_.astype(np.float32), cat_b=cat_clf.intercept_.astype(np.float32),
        cat_labels=cat_clf.classes_,
        col_w=col_clf.coef_.astype(np.float32), col_b=col_clf.intercept_.astype(np.float32),
        col_labels=col_clf.classes_,
    )
    net.cpu()
    torch.onnx.export(net, torch.zeros(1, 3, 224, 224), out / "backbone.onnx",
                      input_names=["image"], output_names=["features"], opset_version=17, dynamo=False)
    (out / "metrics.json").write_text(json.dumps({
        "dataset": "ashraq/fashion-product-images-small", "images": len(keep), "test_images": int(len(cte)),
        "category_accuracy": round(cat_acc, 4), "colour_accuracy": round(col_acc, 4),
        "per_category_counts": seen,
    }, indent=2))


if __name__ == "__main__":
    main()
