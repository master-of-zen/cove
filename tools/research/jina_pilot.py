"""Jina CLIP v2 offline trial on the original Cove pilot images."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import subprocess
import time

import numpy as np
import onnx
from onnx.utils import Extractor
import onnxruntime as ort
from PIL import Image
from tokenizers import Tokenizer

from gemma_pilot import CACHE, CLASSES, N, report

MODEL = CACHE.parent / "jina-clip-v2"
GRAPH = MODEL / "onnx"
NODE_HOME = CACHE.parent / "siglip2-base-256"
COUNT = len(CLASSES) * N
SIZE = 512
DIM = 1024


def prepare():
    expected = "0440b0a93e5afeda20b182e97f7730ec7b0d396e64d05a5aa055f55dbb38312f"
    if hashlib.sha256((CACHE / "names.json").read_bytes()).hexdigest() != expected:
        raise ValueError("Sample order differs from Gemma pilot")
    # Keep all tensors in Jina's single original external data file.
    model = onnx.load(GRAPH / "model.onnx", load_external_data=False)
    for tower, source in (("text", "input_ids"), ("image", "pixel_values")):
        graph = Extractor(model).extract_model([source], [f"l2norm_{tower}_embeddings"])
        onnx.save(graph, GRAPH / f"{tower}.onnx")


def cpu(tower):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 8
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(str(GRAPH / f"{tower}.onnx"), opts, providers=["CPUExecutionProvider"])


def checked(x):
    v = np.asarray(x, dtype=np.float32).reshape(DIM)
    if not np.isclose(np.linalg.norm(v), 1.0, atol=1e-4):
        raise ValueError("Invalid Jina vector")
    return v


def text_features():
    model = cpu("text")
    tok = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
    tok.no_padding()
    prefix = json.loads((MODEL / "config_sentence_transformers.json").read_text())["prompts"]["retrieval.query"]

    def encode(s):
        tokenized = tok.encode(s)
        if tokenized.overflowing or tokenized.ids[0] != 0 or tokenized.ids[-1] != 2:
            raise ValueError("Unexpected tokens")
        ids = np.array([tokenized.ids], dtype=np.int64)
        return checked(model.run(None, {"input_ids": ids})[0])

    return [np.array([[encode(instruction + c[lang]) for c in CLASSES] for lang in (-2, -1)])
            for instruction in (prefix, "")]


def image_loader():
    cfg = json.loads((MODEL / "preprocessor_config.json").read_text())
    assert cfg["size"] == SIZE and cfg["resize_mode"] == "shortest" and cfg["interpolation"] == "bicubic"
    mean, std = (np.asarray(cfg[k], dtype=np.float32) for k in ("mean", "std"))

    def pixels(i, crop):
        suffix = "-crop" if crop else ""
        with Image.open(CACHE / f"{i}{suffix}.png") as source:
            w, h = source.size
            scale = min(w, h)
            w, h = w * SIZE // scale, h * SIZE // scale
            im = source.convert("RGB").resize((w, h), Image.Resampling.BICUBIC)
            left, top = round((w - SIZE) / 2), round((h - SIZE) / 2)
            im = im.crop((left, top, left + SIZE, top + SIZE))
            a = (np.asarray(im, dtype=np.float32) / 255.0 - mean) / std
            return np.ascontiguousarray(a.transpose(2, 0, 1)[None])

    return pixels


@contextmanager
def vision():
    script = Path(__file__).with_name("siglip_webgpu.cjs").resolve()
    with subprocess.Popen(["node", script, GRAPH / "image.onnx"], cwd=NODE_HOME,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        def embed(p):
            proc.stdin.write(p.tobytes())
            proc.stdin.flush()
            raw = proc.stdout.read(DIM * 4)
            if len(raw) != DIM * 4:
                raise RuntimeError("WebGPU image encoder stopped")
            return checked(np.frombuffer(raw, dtype=np.float32))
        yield embed
        proc.stdin.close()
        if proc.wait(timeout=60):
            raise RuntimeError("WebGPU inference failed")


def run():
    prepare()
    queries, bare = text_features()
    pixels = image_loader()
    print("Encoded", queries.shape, "queries with each prompt", flush=True)
    with vision() as embed:
        for crop in (False, True):
            tag = "jinacrop" if crop else "jina"
            embed(pixels(0, crop))
            vectors, elapsed = [], []
            for i in range(COUNT):
                start = time.perf_counter()
                vectors.append(embed(pixels(i, crop)))
                elapsed.append(time.perf_counter() - start)
                if (i + 1) % 50 == 0:
                    print(tag, i + 1, round(sum(elapsed), 2), "s", flush=True)
            np.savez(MODEL / f"{tag}.npz", vectors=vectors, queries=queries, bare=bare, seconds=elapsed)
            validate(tag, crop)


def validate(tag, crop):
    data = np.load(MODEL / f"{tag}.npz")
    reference = cpu("image")
    pixels = image_loader()
    indices = np.arange(0, COUNT, N)
    cosines = np.array([data["vectors"][i] @ checked(reference.run(None, {"pixel_values": pixels(i, crop)})[0])
                        for i in indices])
    print(tag, "min CPU/GPU cosine", cosines.min(), flush=True)
    if not np.all(cosines > .995):
        raise ValueError("CPU and WebGPU disagreed")
    np.savez(CACHE / f"{tag}.npz", **data, cpu_indices=indices, check_cosines=cosines)
    report(tag)


if __name__ == "__main__":
    run()
