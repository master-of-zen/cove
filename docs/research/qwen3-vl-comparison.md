# Qwen3-VL-Embedding-2B on the Cove sample

**Use EmbeddingGemma 2 Q4 with trimmed margins for bilingual search.** SigLIP 2 Base 256 led on indexing speed. Qwen Q8 did best on full frames, but on this sample it trailed Gemma on search, classification, similarity and throughput.

## Matched results

| Pipeline | Frame | EN P@5 | UK P@5 | EN label | UK label | Nearest image | Three examples | Images/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Gemma Q4 | Full | 85% | 81% | 215 | 217 | 284 | 86.8% | 20.9 |
| Gemma Q4 | Trimmed | 90% | 87% | 229 | 220 | 280 | 86.2% | 21.9 |
| SigLIP GPU | Full | 86% | 63% | 221 | 190 | 280 | 87.3% | 47.7 |
| SigLIP GPU | Trimmed | 87% | 56% | 226 | 195 | 281 | 88.1% | 48.5 |
| Qwen Q4 | Full | 80% | 70% | 202 | 201 | 269 | 84.7% | 7.8 |
| Qwen Q4 | Trimmed | 77% | 65% | 195 | 193 | 264 | 82.1% | 7.3 |
| Qwen Q8 | Full | 82% | 75% | 211 | 194 | 273 | 84.2% | 7.4 |
| Qwen Q8 | Trimmed | 79% | 70% | 202 | 179 | 268 | 82.4% | 7.6 |

P@5 counts category matches across the first five results for each of 20 queries per language. Labels and nearest images are correct matches out of 300. Three examples measures classification by the nearest mean of three example vectors per category across five overlapping rotations. Qwen scores use the default instruction and GPU queries. SigLIP uses the photo prompt. Its plain labels scored 89% English and 67% Ukrainian with trimmed images.

- **Specific searches.** Qwen Q8 full returned five category matches for “fantasy battle map”, including a castle roof layer. For “orc” it returned four goblins and one orc. With trimmed frames all five hits were goblins. Gemma Q4 trimmed returned five orcs.
- **Instructions.** Changing the Qwen Q8 full text instruction to “Retrieve images of tabletop role-playing game assets matching the user's query.” reduced P@5 from 82% to 75% in English and 75% to 67% in Ukrainian. English classification rose from 211 to 217 correct, while Ukrainian fell from 194 to 191.
- **Vector size.** Truncating Qwen Q8 full to the first 768 components and renormalizing both image and text vectors reduced P@5 to 80% and 68%. The primary comparison uses the full 2,048 components.
- **Memory.** The largest sampled server VRAM readings were 2.83 GiB for Q4 and 3.50 GiB for Q8. Samples were taken every 50 images.

## How the comparison works

This trial reuses [the original 300 images](embeddinggemma-pilot.md), both full and trimmed, with the same 20 English and 20 Ukrainian queries. Original labels come from folders and filenames. All models receive pixels alone for the image index. The trial includes related variants and 13 maps from one castle pack. Scores measure agreement with pack labels. They do not establish accuracy on the entire library or on long descriptions.

The offline gallery in `target/Cove-Vision.html` compares saved rankings. Choose a label, change the query language, or select a thumbnail to find similar images. The CPU query option tests text search against the existing Qwen GPU image index. Changing the text instruction does not affect image-to-image search.

## CPU and GPU consistency

I originally stopped Q4 validation when its minimum cosine similarity fell below 0.995. I kept that threshold and added a ranking check to measure the practical difference. Q4 appears in the gallery with a warning. **Use Q8 for the Qwen comparison.** The source of the Q4 discrepancy is unresolved.

For each build I checked 40 default text queries and one image per category in each framing against CPU inference with the same GGUF files. Q8 passed every check with a minimum of 0.9969. Q4 reached 0.9894. Switching the text encoder from GPU to CPU while holding the full-frame GPU index fixed gave the following results.

| Qwen build | Identical first result | Shared top-five entries | EN P@5 | UK P@5 |
| --- | ---: | ---: | ---: | ---: |
| Q8 | 40/40 | 198/200 | 82% | 75% |
| Q4 | 38/40 | 189/200 | 78% | 70% |

These checks measure agreement between two llama.cpp backends using the same converted weights. They do not verify equivalence to the original Transformers model. The reference checks covered a sample of image vectors. The ranking comparison used all 300 indexed assets.

## Runtime

- The [Qwen model card](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B), [reference implementation](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B/blob/main/scripts/qwen3_vl_embedding.py) and [chat template](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B/blob/main/chat_template.jinja) informed the Qwen formatting. Each input uses a system instruction, user content, assistant prefix and last-token pooling. The default instruction is “Represent the user's input.” Each vector has 2,048 normalized components.
- The [pinned GGUF build](https://huggingface.co/mradermacher/Qwen3-VL-Embedding-2B-GGUF/tree/ac21c8784ed86e50391e32ed945f21e42140b1f6) supplied Q4_K_M, Q8_0 and a shared F16 vision projector. Combined weights are 1.93 GB for Q4 or 2.65 GB for Q8. File hashes matched the published SHA-256 metadata.
- Qwen used llama.cpp Vulkan on the RX 6800, one request at a time, a 2,048-token context, and the reference image budget of 4 to 1,800 visual tokens. The pilot embeds whole images without asking for bounding boxes. The [Gemma](embeddinggemma-pilot.md) and [SigLIP](siglip2-comparison.md) timings come from their prior runs. Each timing covers one warm pass over cached PNGs including local transport and preprocessing. It excludes archives, initial thumbnail creation, queries, validation, loading weights and writing an index. These are pipeline speeds from different runs.
- Keep each model and quantization in a separate index. At float32 precision, storing 148,508 Qwen vectors takes 1,160 MiB versus 435 MiB at 768 dimensions, before database overhead.

## Reproduction

The [Qwen pilot](../../tools/research/qwen_pilot.py) reads the original PNGs from `~/.cache/cove/embeddinggemma-2` and expects the three published GGUF files under `~/.cache/cove/qwen3-vl-embedding-2b`. It starts a temporary loopback server for each device, then stops it. Run from the repository root with Python, NumPy, Pillow and llama-server.

```bash
python3 -B tools/research/qwen_pilot.py qwen4
python3 -B tools/research/qwen_pilot.py qwen8
python3 -B tools/research/gallery.py
```

Use `--validate-only` on either Qwen command to rerun CPU checks against the cached GPU outputs. Keep the gallery local because it contains thumbnails.
