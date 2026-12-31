# SigLIP 2 and EmbeddingGemma 2 on the same 300 Cove assets

**Keep EmbeddingGemma 2 Q4 for bilingual search.** SigLIP 2 Base 256 indexed the trimmed images 2.2 times as fast on this PC. Its English results were competitive, but Ukrainian precision in the first five results dropped from Gemma’s 87% to 56% with a photo prompt and 67% with plain labels. For image similarity the two models differed by just one correct neighbor on the trimmed images.

## Measured results

Open the local gallery at `target/Cove-Vision.html` to compare ranked results. It embeds thumbnails and saved searches and works offline. Keep it private.

| Model and framing | EN P@5 | UK P@5 | EN label | UK label | Nearest image | Three examples | Images/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Gemma Q4 full | 85% | 81% | 215 | 217 | 284 | 86.8% | 20.9 |
| Gemma Q4 trimmed | 90% | 87% | 229 | 220 | 280 | 86.2% | 21.9 |
| Gemma Q8 full | 86% | 80% | 217 | 222 | 281 | 87.2% | 20.8 |
| Gemma Q8 trimmed | 89% | 86% | 227 | 225 | 282 | 86.5% | 21.3 |
| SigLIP GPU full | 86% | 63% | 221 | 190 | 280 | 87.3% | 47.7 |
| SigLIP GPU trimmed | 87% | 56% | 226 | 195 | 281 | 88.1% | 48.5 |
| SigLIP INT8 CPU full | 70% | 44% | 162 | 123 | 267 | 78.6% | 46.1 |
| SigLIP INT8 CPU trimmed | 75% | 37% | 166 | 122 | 264 | 76.7% | 46.8 |

P@5 measures category matches in the first five results for each of 20 English or Ukrainian queries, 100 slots per language. Label and nearest-image columns count correct predictions out of 300. Label picks the closest of 20 text queries for each image. Nearest image excludes the reference itself. The last accuracy column averages five rotations of three labeled examples per class, tested on the other twelve. See the [Gemma pilot](embeddinggemma-pilot.md) for the sampling and scoring rules.

- **Query language matters.** With trimmed frames, the English battle map query returned 5/5 matching results for SigLIP and 3/5 for Gemma. The Ukrainian equivalent returned 0/5 for SigLIP and 4/5 for Gemma. Several results are individual castle layers. Folder agreement can overstate usefulness.
- **Search depth matters.** Across the first 15 results for each English query, trimmed SigLIP returned 232 category matches in 300 slots against Gemma’s 212. In Ukrainian it returned 170 against Gemma’s 206.
- **Prompt sensitivity.** The main SigLIP runs used “This is a photo of {label}.” and “На фото {label}.” following the [Transformers example](https://huggingface.co/docs/transformers/en/model_doc/siglip2), localized for Ukrainian. With bare labels the trimmed GPU run scored 89% and 67% P@5 and assigned 227 and 177 labels correctly. Switching prompts can help retrieval while hurting classification. Gemma kept its search prefix in all comparisons.
- **Limits.** Labels come from filenames and folders. Same-pack variants can be visually close. These results cover 210 props, 75 tokens and 15 maps, including 13 from one castle pack. Differences of a handful of hits are weak evidence. No training, cloud inference or catalogue updates took place.

## Verification and runtime

The run reused both cached versions of every image, the original query pairs and all four recorded Gemma runs. SHA-256 checks confirmed the 600 input PNGs and four Gemma result files were unchanged. The same scoring code ran on normalized 768-dimensional vectors. The models have separate vector spaces.

The [Google SigLIP 2 Base 256](https://huggingface.co/google/siglip2-base-patch16-256) trial used [pinned ONNX files](https://huggingface.co/onnx-community/siglip2-base-patch16-256-ONNX/tree/d1114256522a37ffa257a0a58017348ab0058db2/onnx). The image encoder used bilinear resizing to 256 × 256 and RGB normalization to [−1, 1]. Text used lowercase, EOS and right padding to 64 tokens. The GPU run used FP32 vision on the Radeon RX 6800 through ONNX Runtime WebGPU with CPU fallback for some operations. Text used the FP16 export on CPU. The CPU-only run used INT8 exports for both encoders on the Ryzen 7 9800X3D.

The initial FP16 WebGPU image run failed a CPU consistency check, with cosine similarity as low as 0.44. It is excluded. All 600 FP32 WebGPU results agreed with CPU FP32 at cosine similarity above 0.99999. The source of the FP16 discrepancy remains unresolved.

Rates cover one sequential pass after a warm-up, including local PNG reads, preprocessing and inference. Gemma used llama.cpp with local HTTP. SigLIP GPU used a local Node process with binary pipes. CPU INT8 ran inside Python. These are observed pipeline speeds. They exclude ZIP extraction, preparing cached images, text encoding, CPU validation and database writes.

## Reproduce on this PC

The [SigLIP script](../../tools/research/siglip_pilot.py) uses the existing Gemma sample and expects the cached ONNX files, tokenizer.json, Python environment and Node dependencies under `~/.cache/cove/siglip2-base-256`. The GPU bridge uses Node 26 and onnxruntime-node 1.31.1. Python 3.12 uses onnxruntime 1.32.0, tokenizers 0.22.2, Pillow 13.0.0 and NumPy 2.6.0. Run from the repository root.

```bash
cache="$HOME/.cache/cove/siglip2-base-256"
"$cache/.venv/bin/python" -B tools/research/siglip_pilot.py
python3 -B tools/research/gallery.py
```

The comparison files sig32, sig32crop, sig8 and sig8crop are stored as NumPy archives alongside the original Gemma results. Each has image vectors, prompted and bare query vectors, and per-image timings.
