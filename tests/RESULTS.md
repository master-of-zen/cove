# NAS retrieval pilot

300 private images, 15 per class. Ground truth uses pack folders and filenames. The last ten prompts are paraphrases or subtopics, including castle and замок, mapped to their parent class. The castle score counts battle maps, not manually verified castles. These are pilot metrics, not whole-library precision. Runtime is CPU only. No network inference or billing.

| Model | Language | Top one /30 | Hits /150 | Forced label errors /300 | Castle hits /5 |
|---|---|---:|---:|---:|---:|
| EmbeddingGemma 2 trimmed Q4 | English | 28 | 124 | 71 | 2 |
| EmbeddingGemma 2 trimmed Q4 | Ukrainian | 28 | 117 | 86 | 1 |
| SigLIP 2 Base 256 int8 | English | 24 | 101 | 150 | 2 |
| SigLIP 2 Base 256 int8 | Ukrainian | 11 | 60 | 183 | 1 |

Gemma image embedding took 316.24 s with 1,631,248,384 bytes peak in the pilot service. SigLIP took 37.93 s for its image loop including setup, with peak benchmark process RSS 740,140 KiB. The prompts for SigLIP use shorter labels. These are different processes and timings exclude archive reads. Gemma found a same-class nearest image 279 times. Use suggestions only. See [the model card](https://huggingface.co/google/embeddinggemma-2) for Apache 2.0 terms. Local weights and the 300 crops stay outside Git.

Reproduce the comparison with deploy/env "$B/venv/bin/python" tests/pilot.py using the frozen names.json, crops and q4crop.npz in $B/models and ONNX files in $B/sig. The tests require tokenizers 0.22.2. Across the first 2,548 candidate pairs, 1,490 passed strict checks. Rejections are not necessarily incorrect matches. Never merge originals. Inspect checks.match, including NULL for failures.
