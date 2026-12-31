"""Build an offline gallery from gemma_pilot.py results, without including source assets in Git."""
import base64
import json
from pathlib import Path

import numpy as np

from gemma_pilot import CACHE, CLASSES, N


def ranking(scores):
    return np.argsort(-scores, axis=-1, kind="stable")[..., :15].tolist()


def model(key):
    data = np.load(CACHE / f"{key}.npz")
    v = data["vectors"]
    text = data["queries"] @ v.T
    image = v @ v.T
    np.fill_diagonal(image, -np.inf)
    truth = np.arange(len(v)) // N
    labels = (text.argmax(axis=1) == truth).sum(axis=1)
    result = {"text": ranking(text), "image": ranking(image),
              "labels": labels.tolist(), "speed": round(1 / data["seconds"].mean(), 1)}
    if "check_cosines" in data:
        result["minCosine"] = float(data["check_cosines"].min())
    for mode in ("bare", "search", "cpu_queries"):
        if mode in data:
            alternative = data[mode] @ v.T
            result[mode] = ranking(alternative)
            result[mode+"Labels"] = (alternative.argmax(axis=1) == truth).sum(axis=1).tolist()
    return result


names = json.loads((CACHE / "names.json").read_text())
keys = ["q4", "q8", "q4crop", "q8crop"]
sig = ["sig32", "sig32crop", "sig8", "sig8crop"]
if all((CACHE / f"{k}.npz").exists() for k in sig):
    keys.extend(sig)
if all((CACHE / f"{k}.npz").exists() for k in ("jina", "jinacrop")):
    keys.extend(["jina", "jinacrop"])
for qwen in ("qwen4", "qwen8"):
    if all((CACHE / f"{qwen}{suffix}.npz").exists() for suffix in ("", "crop")):
        keys.extend([qwen, qwen+"crop"])
info = {
    "labels": [c[-2:] for c in CLASSES],
    "n": N,
    "names": [name.split("/")[-1] for name in names],
    "images": [base64.b64encode((CACHE / f"{i}.webp").read_bytes()).decode() for i in range(len(names))],
    "models": {key: model(key) for key in keys},
}
template = Path(__file__).with_name("gallery.html").read_text()
dest = Path(__file__).resolve().parents[2] / "target" / "Cove-Vision.html"
dest.parent.mkdir(exist_ok=True)
dest.write_text(template.replace("/* DATA */", json.dumps(info, ensure_ascii=False).replace("<", r"\u003c")))
print(dest)
