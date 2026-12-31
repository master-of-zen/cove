# Jina CLIP v2 on Cove’s 300-image trial

**Keep EmbeddingGemma 2 Q4 for bilingual search.** Jina placed second in Ukrainian search on this sample. With trimmed images, Jina’s retrieval prompt found 79 matching results in 100 Ukrainian slots, against Gemma’s 87. Gemma processed the same inputs about 5.6 times as fast. SigLIP 2 remained the fastest pipeline.

## Four models with the same trimmed inputs

The first table matches the gallery defaults. Counts in the label and nearest-image columns are out of 300.

| Model | English P@5 | Ukrainian P@5 | EN label | UK label | Nearest image | Three examples | Images/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| EmbeddingGemma 2 Q4 | 90% | 87% | 229 | 220 | 280 | 86.2% | 21.9 |
| Jina CLIP v2 FP32, retrieval prompt | 82% | 79% | 204 | 164 | 275 | 80.1% | 3.9 |
| Qwen3-VL-Embedding-2B Q8 | 79% | 70% | 202 | 179 | 268 | 82.4% | 7.6 |
| SigLIP 2 Base 256 FP32, photo prompt | 87% | 56% | 226 | 195 | 281 | 88.1% | 48.5 |

Qwen Q8 improved to 82% English and 75% Ukrainian with full frames. SigLIP improved to 89% and 67% when given plain labels on trimmed inputs. These settings were explored on the same sample, so small differences should carry little weight.

## Jina’s prompt and framing

| Frame | Query | EN P@5 | UK P@5 | EN label | UK label | Nearest image | Images/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | Retrieval | 77% | 73% | 195 | 168 | 280 | 3.8 |
| Full | Plain | 84% | 76% | 195 | 188 | 280 | 3.8 |
| Trimmed | Retrieval | 82% | 79% | 204 | 164 | 275 | 3.9 |
| Trimmed | Plain | 85% | 74% | 209 | 184 | 275 | 3.9 |

- **Search and tagging differ.** On trimmed images, the retrieval prompt improved Ukrainian P@5 by five points but lost 20 correct Ukrainian classifications. In English the plain labels did better on both measures.
- **Examples.** On the trimmed Ukrainian query “дракон”, Jina with the retrieval prompt found five dragons in the first five results, while Gemma found two. For “валун”, Jina found zero boulders and Gemma found five. Inspect the results for each term before deciding which tags to automate.
- **Storage.** Truncating Jina vectors to 768 dimensions and renormalizing both sides kept trimmed retrieval P@5 at 82% and 79% on this sample. That would save 25% of the raw vector storage. The gallery uses all 1,024 dimensions.
- **Validation.** All 600 image vectors passed dimension and normalization checks. A CPU reference for the first image of every class in each framing gave a minimum cosine similarity above 0.99999 across 40 checks. Observed WebGPU process VRAM was about 1.56 GiB. Checksums confirmed that all 600 input PNGs, the sample list and 12 earlier model result files remained unchanged.

## Reading the results

The [offline gallery](../../target/Cove-Vision.html) uses saved queries and precomputed rankings. Expand **Compare the 20 saved searches** to see category matches in the first five results for each model. Select a row to inspect those images. Switching to Ukrainian uses the paired Ukrainian labels. Click any image to compare its nearest visual neighbors. Keep the gallery local because it includes thumbnails.

Each language has 20 queries, so precision at five (P@5) counts relevant results across 100 positions. Classification assigns each of 300 images to the closest of the 20 text labels. Nearest-image accuracy checks the top neighbor after excluding the image itself. Three-example accuracy averages five rotations with three reference vectors per class and twelve remaining items. These metrics use cosine similarity on normalized vectors.

The same input files and sampling order were used for [EmbeddingGemma 2](embeddinggemma-pilot.md), [SigLIP 2](siglip2-comparison.md), [Qwen3-VL-Embedding-2B](qwen3-vl-comparison.md) and Jina. The sample contains 210 props, 75 creature tokens and 15 maps. Labels are inferred from pack paths. Related variants can make nearest-neighbor results optimistic, and some images can be relevant to more than one query. Thirteen map images are from a single castle pack. These scores describe the sample and its short labels.

## Model and runtime

- [Jina CLIP v2](https://huggingface.co/jinaai/jina-clip-v2) produces 1,024-dimensional vectors. Its published weights carry a CC BY-NC 4.0 license. This trial used the [pinned ONNX export](https://huggingface.co/jinaai/jina-clip-v2/tree/e10d47f5691d0454a0fb5d13f46f2199b74cb436/onnx). The graph and external data total 3.46 GB. Both encoder graphs reference the same original weights. The model, weights and tokenizer files matched the SHA-256 values in the publisher’s repository.
- The [image processor settings](https://huggingface.co/jinaai/jina-clip-v2/blob/e10d47f5691d0454a0fb5d13f46f2199b74cb436/preprocessor_config.json) specify bicubic resizing of the shorter side to 512 pixels and [a square center crop](https://huggingface.co/jinaai/jina-clip-implementation/blob/main/transform.py). This can remove content near the edges. “Full” and “trimmed” describe the files **before** the model-specific resize. Trimmed copies reduce transparent margins. The gallery shows each asset with its original framing.
- Both English and Ukrainian queries ran twice. One run used the [retrieval instruction](https://huggingface.co/jinaai/jina-clip-v2/blob/e10d47f5691d0454a0fb5d13f46f2199b74cb436/config_sentence_transformers.json) and the other used just the label. Text inference ran on CPU. The same image vectors serve both settings.
- The FP32 image encoder ran on the Radeon RX 6800 through ONNX Runtime WebGPU with CPU fallback. Like the earlier trials, each timing covers one warm pass, one image at a time, including cached PNG reads, preprocessing and local transport. Archive extraction, preview creation, model loading, text queries, CPU checks and database writes are excluded. Rates describe these particular pipelines.

## Repeat locally

From the repository root, use the original cached sample, Jina files in `~/.cache/cove/jina-clip-v2` and the SigLIP ONNX environment with the additional `onnx` package. The [pilot script](../../tools/research/jina_pilot.py) extracts two subgraphs from the official ONNX graph. It uses the same WebGPU bridge as SigLIP and stores results beside the prior NumPy archives.

```bash
~/.cache/cove/siglip2-base-256/.venv/bin/python -B tools/research/jina_pilot.py
python3 -B tools/research/gallery.py
```
