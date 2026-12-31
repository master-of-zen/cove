"""Compare SigLIP 2 Base 256 with cached EmbeddingGemma 2 runs."""
from contextlib import contextmanager
import hashlib
from pathlib import Path
import subprocess
import time

import numpy as np
import onnxruntime as ort
from PIL import Image
from tokenizers import Tokenizer

from gemma_pilot import CACHE, CLASSES, N, report

MODEL = CACHE.parent / "siglip2-base-256"
COUNT = len(CLASSES) * N


def unit(x):
    x = np.asarray(x, dtype=np.float32).reshape(768)
    norm = np.linalg.norm(x)
    if not np.isfinite(norm) or norm < 1e-8:
        raise ValueError("Invalid embedding")
    return x / norm


def cpu_model(name):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 8
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(str(MODEL / name), options, providers=["CPUExecutionProvider"])


def text_features(dtype):
    tok = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
    model = cpu_model(f"text_model_{dtype}.onnx")

    def text(s):
        ids = np.array([tok.encode(s.lower()).ids], dtype=np.int64)
        assert ids.shape == (1, 64) and ids[0, -1] == 0 and 1 in ids
        return unit(model.run(["pooler_output"], {"input_ids": ids})[0])

    def prompts(en, uk):
        return np.array([[text(fmt.format(c[lang])) for c in CLASSES]
                         for lang, fmt in [(-2, en), (-1, uk)]])

    return prompts("This is a photo of {}.", "На фото {}."), prompts("{}", "{}")


def pixels(i, crop):
    suffix = "-crop" if crop else ""
    with Image.open(CACHE / f"{i}{suffix}.png") as im:
        im = im.convert("RGB").resize((256, 256), Image.Resampling.BILINEAR)
        a = np.asarray(im, dtype=np.float32) / 127.5 - 1.0
        return np.ascontiguousarray(a.transpose(2, 0, 1)[None])


def cpu_image(dtype):
    model = cpu_model("vision_model.onnx" if dtype == "fp32" else f"vision_model_{dtype}.onnx")
    return lambda p: unit(model.run(["pooler_output"], {"pixel_values": p})[0])


@contextmanager
def vision(dtype):
    if dtype == "int8":
        yield cpu_image(dtype)
        return
    with subprocess.Popen(["node", Path(__file__).with_name("siglip_webgpu.cjs").resolve()],
                          cwd=MODEL, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        def image(p):
            proc.stdin.write(p.tobytes())
            proc.stdin.flush()
            raw = proc.stdout.read(768 * 4)
            if len(raw) != 768 * 4:
                raise RuntimeError("WebGPU process stopped")
            return unit(np.frombuffer(raw, dtype=np.float32))

        yield image
        proc.stdin.close()
        if proc.wait(timeout=30):
            raise RuntimeError("WebGPU inference failed")


def run(dtype):
    queries, bare = text_features("fp16" if dtype == "fp32" else dtype)
    key = "sig32" if dtype == "fp32" else "sig8"
    with vision(dtype) as image:
        for crop in (False, True):
            tag = key + ("crop" if crop else "")
            image(pixels(0, crop))
            vectors, elapsed = [], []
            for i in range(COUNT):
                start = time.perf_counter()
                vectors.append(image(pixels(i, crop)))
                elapsed.append(time.perf_counter() - start)
            if dtype == "fp32":
                reference = cpu_image(dtype)
                dots = [vectors[i] @ reference(pixels(i, crop)) for i in range(COUNT)]
                print("Lowest GPU vs CPU cosine", min(dots), flush=True)
                assert min(dots) > .995
                del reference
            np.savez(CACHE / f"{tag}.npz", vectors=vectors, queries=queries,
                     bare=bare, seconds=elapsed)
            report(tag)


if __name__ == "__main__":
    names = (CACHE / "names.json").read_bytes()
    if hashlib.sha256(names).hexdigest() != "0440b0a93e5afeda20b182e97f7730ec7b0d396e64d05a5aa055f55dbb38312f":
        raise ValueError("Sample order differs from the original Gemma pilot")
    for precision in ("fp32", "int8"):
        run(precision)
