"""Repeat on the frozen NAS crops. The last ten searches are paraphrases."""

import sys, time, resource

sys.path.insert(0, "worker")
from semantic import *

uk = "книга ліжко свічка миска диван трон коштовність щит намет сходи гриб квіти шестерня валун дракон птах скелет орк гоблін мапа".split()
extra = [
    (0, "old tome", "стародавній фоліант"),
    (1, "sleeping furniture", "меблі для сну"),
    (2, "wax light", "воскова свічка"),
    (7, "defensive shield", "бойовий щит"),
    (8, "camp shelter", "похідний намет"),
    (10, "fungus", "грибок"),
    (11, "blossoms", "цвітіння"),
    (14, "winged dragon", "крилатий дракон"),
    (16, "undead bones", "кістки мерця"),
    (19, "castle", "замок"),
]
truth = np.array(list(range(20)) + [p[0] for p in extra])


def report(name, v, q):
    for lang, Q in zip(["en", "uk"], q):
        scores = Q @ v.T
        hits = (-scores).argsort()[:, :5] // 15 == truth[:, None]
        print(
            name,
            lang,
            "top1",
            hits[:, 0].sum(),
            "top5",
            hits.sum(),
            "label errors",
            sum(scores[:20].argmax(0) != np.arange(300) // 15),
            "castle",
            hits[-1].sum(),
            flush=True,
        )


d = np.load(M / "q4crop.npz")
report(
    "Gemma",
    d["vectors"],
    np.concatenate(
        [d["queries"], np.array([[query(x[j]) for x in extra] for j in (1, 2)])], axis=1
    ),
)
import onnxruntime as ort
from tokenizers import Tokenizer

sig = B / "sig"


def load(n):
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 4
    model = ort.InferenceSession(
        str(sig / (n + "_model_int8.onnx")), opt, providers=["CPUExecutionProvider"]
    )

    def run(k, x):
        v = model.run(["pooler_output"], {k: x})[0].reshape(768)
        return v / np.linalg.norm(v)

    return run


start = time.monotonic()
vision = load("vision")
v = []
for i in range(300):
    im = (
        Image.open(M / f"{i}-crop.png")
        .convert("RGB")
        .resize((256, 256), Image.Resampling.BILINEAR)
    )
    v.append(
        vision(
            "pixel_values",
            (np.array(im, dtype="f") / 127.5 - 1).transpose(2, 0, 1)[None],
        )
    )
print("SigLIP seconds", time.monotonic() - start, flush=True)
del vision
tok = Tokenizer.from_file(str(sig / "tokenizer.json"))
text = load("text")
q = np.array(
    [
        [
            text("input_ids", np.array([tok.encode(x).ids], dtype=np.int64))
            for x in a + [t[j + 1] for t in extra]
        ]
        for j, a in enumerate([labels, uk])
    ]
)
report("SigLIP", np.array(v), q)
print("SigLIP benchmark peak KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
