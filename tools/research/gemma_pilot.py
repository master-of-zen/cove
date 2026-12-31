"""Cove image retrieval pilot. Run from the repo with Python, Pillow, NumPy and llama-server."""
import argparse
import base64
import io
import json
from pathlib import Path
import random
import time
from urllib.request import Request, urlopen
from zipfile import ZipFile

import numpy as np
from PIL import Image

CACHE = Path.home() / ".cache/cove/embeddinggemma-2"
LIBRARY = Path(__file__).resolve().parents[3] / "TTRPG"
N = 15
# Source pack, subdirectory, filename prefix, EN and UK queries
CLASSES = [
    (1, "Books_and_Tomes", "Book_", "book", "книга"),
    (1, "Single_Beds", "Single_Bed_", "bed", "ліжко"),
    (1, "Candles", "Candle_", "candle", "свічка"),
    (1, "Bowls", "Bowl_", "bowl", "миска"),
    (1, "Couches", "Couch_", "sofa", "диван"),
    (1, "Thrones", "Throne_", "throne", "трон"),
    (1, "Gems", "Gem_", "gemstone", "коштовний камінь"),
    (1, "Shields", "Shield_", "shield", "щит"),
    (2, "Tents", "Tent_Cloth_", "tent", "намет"),
    (2, "Stairs_Wood", "Stairs_Wood_", "wooden stairs", "дерев'яні сходи"),
    (3, "Mushrooms", "Mushroom_", "mushroom", "гриб"),
    (3, "Flowers", "Flower", "flowers", "квіти"),
    (3, "Cogs", "Cog_", "metal gear wheel", "металева шестерня"),
    (3, "Boulders", "Boulder_", "boulder", "валун"),
    (4, "Dragon", "", "dragon", "дракон"),
    (4, "Birds", "", "bird", "птах"),
    (4, "Skeletons", "Skeleton_", "skeleton warrior", "воїн-скелет"),
    (4, "Orcs", "Orc_", "orc", "орк"),
    (4, "Goblinoids", "Goblin_", "goblin", "гоблін"),
    (5, "", "", "fantasy battle map", "бойова мапа фентезі"),
]


def samples():
    rng = random.Random(42)
    for p in range(1, 5):
        pattern = f"!Core Assets Part{p} v*.zip" if p < 4 else "Free Tokens Library v*.zip"
        archive, = (LIBRARY / "Mapmaking").rglob(pattern)
        with ZipFile(archive) as z:
            names = sorted(n for n in z.namelist() if n.endswith(".png"))
            for pack, folder, prefix, *_ in CLASSES:
                if pack != p:
                    continue
                pool = [n for n in names if f"/{folder}/" in n and n.rsplit("/", 1)[1].startswith(prefix)]
                if len(pool) < N:
                    raise ValueError((folder, len(pool)))
                for name in rng.sample(pool, N):
                    yield name, z.read(name)
    maps = sorted((LIBRARY / "itch.io").glob("*/*[Bb]attlemap*/*.png"))
    maps = [p for p in maps if p.parent.name.startswith(("Barricaded Castle", "🌑 Rencontres"))]
    for path in rng.sample(maps, N):
        yield path.name, path.read_bytes()


def prepare():
    CACHE.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, (name, data) in enumerate(samples()):
        with Image.open(io.BytesIO(data)) as im:
            im.thumbnail((512, 512), Image.Resampling.LANCZOS)
            rgba = im.convert("RGBA")
            rgb = Image.new("RGB", im.size, "#dadada")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            rgb.save(CACHE / f"{i}.png")
            rgb.thumbnail((200, 200))
            rgb.save(CACHE / f"{i}.webp", quality=85)
            box = rgba.getchannel("A").point(lambda a: 255 if a >= 24 else 0).getbbox()
            if box and box != (0, 0, *rgba.size):
                cut = rgba.crop(box)
                pad = max(1, round(0.08 * max(cut.size)))
                tight = Image.new("RGB", (cut.width + 2 * pad, cut.height + 2 * pad), "#dadada")
                tight.paste(cut, (pad, pad), mask=cut.getchannel("A"))
                tight.save(CACHE / f"{i}-crop.png")
            else:
                (CACHE / f"{i}-crop.png").write_bytes((CACHE / f"{i}.png").read_bytes())
        paths.append(name)
    assert len(paths) == N * len(CLASSES) == len(set(paths))
    (CACHE / "names.json").write_text(json.dumps(paths))


def embed(item):
    req = Request("http://127.0.0.1:19378/v1/embeddings",
                  data=json.dumps({"input": item}).encode(), headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=60) as res:
        reply = json.load(res)
    vec = np.array(reply["data"][0]["embedding"], dtype=np.float32)
    assert vec.shape == (768,) and abs(np.linalg.norm(vec) - 1) < 1e-4
    return vec


def measure(quant):
    def image(i):
        suffix = "-crop" if quant.endswith("crop") else ""
        encoded = base64.b64encode((CACHE / f"{i}{suffix}.png").read_bytes()).decode()
        return [{"content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + encoded}}]}]

    embed(image(0))
    vectors, elapsed = [], []
    for i in range(N * len(CLASSES)):
        start = time.perf_counter()
        vectors.append(embed(image(i)))
        elapsed.append(time.perf_counter() - start)
        if (i+1) % 50 == 0:
            print(i+1, round(sum(elapsed), 2), flush=True)
    queries = np.array([[embed("task: search result | query: " + c[lang])
                         for c in CLASSES] for lang in (-2, -1)])
    np.savez(CACHE / f"{quant}.npz", vectors=vectors, queries=queries, seconds=elapsed)


def report(quant):
    data = np.load(CACHE / f"{quant}.npz")
    v, queries, t = data["vectors"], data["queries"], data["seconds"]
    print(quant, "seconds", t.sum(), "images/sec", 1/t.mean(), "median ms", 1000*np.median(t))
    truth = np.arange(len(v)) // N
    for lang, q in zip(["en", "uk"], queries):
        scores = q @ v.T
        order = np.argsort(-scores, axis=1)
        correct = truth[order] == np.arange(len(q))[:, None]
        hits = correct[:, :5].sum(axis=1)
        print(lang, "top1", correct[:, 0].sum(), "top5", hits.sum(),
              "classification", (scores.argmax(axis=0) == truth).sum())
        print(dict(zip([c[-2] for c in CLASSES], hits.tolist())))
    scores = v @ v.T
    np.fill_diagonal(scores, -np.inf)
    print("nearest image", (truth[scores.argmax(axis=1)] == truth).sum())
    hits = []
    for split in range(5):
        train = np.arange(len(v)) % 5 == split
        avg = v[train].reshape(len(CLASSES), 3, v.shape[1]).mean(axis=1)
        centers = avg / np.linalg.norm(avg, axis=1, keepdims=True)
        predicted = (v[~train] @ centers.T).argmax(axis=1)
        hits.append(np.mean(predicted == truth[~train]))
    print("3 examples per class, five splits", np.mean(hits))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["prepare", "measure", "report"])
    parser.add_argument("quant", nargs="?", choices=["q4", "q8", "q4crop", "q8crop"], default="q4")
    args = parser.parse_args()
    if args.step == "prepare":
        prepare()
    elif args.step == "measure":
        measure(args.quant)
    else:
        report(args.quant)
