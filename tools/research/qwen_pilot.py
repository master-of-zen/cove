"""Run Qwen3-VL-Embedding-2B on the saved Cove pilot inputs with llama-server."""
import argparse
import base64
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import secrets
import socket
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import numpy as np

from gemma_pilot import CACHE, CLASSES, N, report

MODEL = CACHE.parent / "qwen3-vl-embedding-2b"
COUNT = len(CLASSES) * N
QUANTS = {"qwen4": "Q4_K_M", "qwen8": "Q8_0"}
DEFAULT = "Represent the user's input."
SEARCH = "Retrieve images of tabletop role-playing game assets matching the user's query."
END = "<|im_end|>\n<|im_start|>assistant\n"


def image_item(i, crop):
    suffix = "-crop" if crop else ""
    data = base64.b64encode((CACHE / f"{i}{suffix}.png").read_bytes()).decode()
    return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + data}}


@contextmanager
def server(key, cpu):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    auth = secrets.token_hex(24)
    log = MODEL / f"{key}-{'cpu' if cpu else 'gpu'}.log"
    command = ["llama-server", "--embeddings", "--pooling", "last", "--host", "127.0.0.1",
               "--port", str(port), "--no-webui", "--api-key", auth, "--no-cache-prompt",
               "-c", "2048", "-b", "2048", "-ub", "2048", "-np", "1", "-t", "8",
               "-m", f"Qwen3-VL-Embedding-2B.{QUANTS[key]}.gguf",
               "--mmproj", "Qwen3-VL-Embedding-2B.mmproj-f16.gguf",
               "--image-min-tokens", "4", "--image-max-tokens", "1800"]
    if cpu:
        command.extend(["--device", "none", "-ngl", "0", "--no-mmproj-offload", "--no-op-offload"])
    else:
        command.extend(["--device", "Vulkan0", "-ngl", "99"])

    def embed(item, instruction=DEFAULT):
        start = f"<|im_start|>system\n{instruction}<|im_end|>\n<|im_start|>user\n"
        if isinstance(item, str):
            value = start + item + END
        else:
            value = [{"content": [{"type": "text", "text": start}, item, {"type": "text", "text": END}]}]
        req = Request(url + "/v1/embeddings", data=json.dumps({"input": value}).encode(),
                      headers={"Content-Type": "application/json", "Authorization": "Bearer " + auth})
        try:
            with urlopen(req, timeout=90) as response:
                reply = json.load(response)
        except HTTPError as err:
            raise RuntimeError(err.read()[:400]) from err
        v = np.array(reply["data"][0]["embedding"], dtype=np.float32)
        if v.shape != (2048,) or not np.isclose(np.linalg.norm(v), 1, atol=1e-4):
            raise ValueError("Invalid Qwen embedding")
        return v

    with log.open("w") as out, subprocess.Popen(command, stdout=out, stderr=subprocess.STDOUT, cwd=MODEL) as proc:
        try:
            for _ in range(400):
                if proc.poll() is not None:
                    raise RuntimeError(log.read_text()[-1200:])
                try:
                    with urlopen(url + "/health", timeout=1) as response:
                        if json.load(response)["status"] == "ok":
                            break
                except URLError:
                    pass
                time.sleep(.15)
            else:
                raise TimeoutError(log)
            yield embed, proc.pid
        finally:
            proc.terminate()
            proc.wait(timeout=30)


def vram(pid):
    for f in Path(f"/proc/{pid}/fdinfo").glob("*"):
        try:
            for line in f.read_text().splitlines():
                if line.startswith("drm-resident-vram:"):
                    return int(line.split()[1])
        except FileNotFoundError:
            pass
    return 0


def measure(key):
    with server(key, False) as (embed, pid):
        def queries(instruction):
            return np.array([[embed(c[lang], instruction) for c in CLASSES] for lang in (-2, -1)])
        default = queries(DEFAULT)
        search = queries(SEARCH)
        print(key, "query vectors", default.shape, flush=True)
        for crop in [False, True]:
            name = key + ("crop" if crop else "")
            embed(image_item(0, crop))
            vectors, elapsed, memory = [], [], []
            for i in range(COUNT):
                start = time.perf_counter()
                vectors.append(embed(image_item(i, crop)))
                elapsed.append(time.perf_counter() - start)
                if (i+1) % 50 == 0:
                    memory.append(vram(pid))
                    print(name, i+1, round(sum(elapsed), 2), "s", memory[-1], "KiB", flush=True)
            np.savez(MODEL / f"{name}.npz", vectors=vectors, queries=default,
                     search=search, seconds=elapsed, vram_kib=memory)


def validate(key):
    # Test the actual deployment boundary: a CPU query against the Vulkan image index.
    # Keep the 0.995 vector consistency result separate from retrieval overlap.
    sample = np.arange(0, COUNT, N)
    with server(key, True) as (embed, _):
        queries = np.array([[embed(c[lang]) for c in CLASSES] for lang in (-2, -1)])
        reference = np.array([[embed(image_item(i, crop)) for i in sample]
                              for crop in [False, True]])
    np.savez(MODEL / f"{key}-cpu.npz", queries=queries, reference=reference, sample=sample)
    for crop, images in enumerate(reference):
        name = key + ("crop" if crop else "")
        data = np.load(MODEL / f"{name}.npz")
        v, q = data["vectors"], data["queries"]
        if v.shape != (COUNT, 2048) or q.shape != queries.shape:
            raise ValueError("Incomplete Qwen run")
        image_cos = np.sum(images * v[sample], axis=1)
        text_cos = np.sum(queries * q, axis=2)
        checks = np.concatenate([image_cos, text_cos.ravel()])
        if not np.isfinite(checks).all():
            raise ValueError("Invalid CPU comparison")
        print(name, "CPU/GPU min cosine (image, text)", image_cos.min(), text_cos.min(),
              "checks below 0.995", (checks < .995).sum(), flush=True)
        gpu = np.argsort(-(q @ v.T), axis=2)[:, :, :5]
        cpu = np.argsort(-(queries @ v.T), axis=2)[:, :, :5]
        truth = np.arange(len(CLASSES))[None, :, None]
        print("CPU queries P@5", (cpu // N == truth).sum((1, 2)),
              "top-5 overlap", (cpu[..., None] == gpu[..., None, :]).any(-1).sum((1, 2)),
              "same top hit", (cpu[:, :, 0] == gpu[:, :, 0]).sum(axis=1))
        print("CPU/GPU sample label agreement", ((queries @ images.T).argmax(axis=1)
              == (q @ v[sample].T).argmax(axis=1)).sum(axis=1))
        np.savez(CACHE / f"{name}.npz", **data, check_cosines=checks,
                 cpu_queries=queries, cpu_images=images, cpu_indices=sample)
        report(name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", choices=QUANTS)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    if hashlib.sha256((CACHE / "names.json").read_bytes()).hexdigest() != "0440b0a93e5afeda20b182e97f7730ec7b0d396e64d05a5aa055f55dbb38312f":
        raise ValueError("Different sample order")
    if not args.validate_only:
        measure(args.key)
    validate(args.key)
