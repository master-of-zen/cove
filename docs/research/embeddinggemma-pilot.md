# EmbeddingGemma 2 on Cove assets

Use **UD-Q4_K_XL with the Q8_0 projector** as the local search baseline. Trim transparent margins on inference copies. Keep original dimensions for scale filters. Use suggested categories for review. Even the best English run mislabeled 71 of 300 assets when forced to choose one category.

## Measurements

| GGUF and framing | English P@5 | Ukrainian P@5 | English label | Ukrainian label | Similar image | Images/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Q4 full | 85% | 81% | 215/300 | 217/300 | 284/300 | 20.9 |
| Q8 full | 86% | 80% | 217/300 | 222/300 | 281/300 | 20.8 |
| Q4 trimmed | 90% | 87% | 229/300 | 220/300 | 280/300 | 21.9 |
| Q8 trimmed | 89% | 86% | 227/300 | 225/300 | 282/300 | 21.3 |

- **P@5** counts same-category hits among the first five results for each of 20 queries per language. Q4 trimmed ranked a matching image first for all 40 searches. In English, trimming raised orc hits from 1/5 to 5/5. Candles still returned 1/5 and battlemaps 3/5.
- **Label** assigns each image to its closest text query. **Similar image** checks the category of its closest other image. Every vector contained 768 finite, normalized components. All scores use cosine similarity.
- **Learning from examples** used three reference images per category to form a normalized mean vector and classified the remaining 12 per category by the closest mean. Across five rotations, trimmed Q4 averaged 86.2% and trimmed Q8 averaged 86.5%. These are exploratory results on overlapping test sets. Similar variants can occur on both sides.
- **Timing** covers one sequential warm run per setting on a Radeon RX 6800 using llama.cpp Vulkan b13813. Includes reading cached PNGs, local HTTP and inference. Excludes model startup, ZIP extraction, image preparation, text queries and index writes. Small speed differences can be noise. Observed process-resident VRAM during the full-frame runs was about 1.2 GiB for each configuration.
- **Limitations** include filename and folder labels, a small balanced sample, related variants and tuning on the same sample. There are 210 Forgotten Adventures props, 75 creature tokens and 15 maps. Thirteen maps come from one castle pack. Search relevance can differ from folder membership. A book showing a dragon counts as a miss for “dragon”. No unrelated distractor collection, open-ended search, multi-label evaluation or manual ground truth was used.

## Repeat locally

The [pilot script](../../tools/research/gemma_pilot.py) expects the current TTRPG directory beside the repository, Python with Pillow and NumPy, and a local llama-server. Use the [pinned Unsloth files](https://huggingface.co/unsloth/embeddinggemma-2-GGUF/tree/031f0d4b35536f69ab3509d4893c923264fcf253) in `~/.cache/cove/embeddinggemma-2`. Their SHA-256 hashes were checked against the Hugging Face file metadata. Both builds use the same mmproj-Q8_0.gguf. The combined weight sizes are 730.5 MB for Q4 and 864.7 MB for Q8.

From the repository root, prepare the samples once and start the server.

```bash
python3 tools/research/gemma_pilot.py prepare
cache="$HOME/.cache/cove/embeddinggemma-2"
llama-server --embeddings --pooling mean --host 127.0.0.1 --port 19378 \
  -c 2048 -b 2048 -ub 2048 -np 1 -ngl 99 --mmproj "$cache/mmproj-Q8_0.gguf" \
  -m "$cache/embeddinggemma-2-UD-Q4_K_XL.gguf"
```

In another terminal, use the run name matching the active model. The script uses this name to choose framing and name the output. It does not switch models.

```bash
python3 tools/research/gemma_pilot.py measure q4
python3 tools/research/gemma_pilot.py measure q4crop
python3 tools/research/gemma_pilot.py report q4crop
```

Stop the server and repeat with `embeddinggemma-2-Q8_0.gguf` and run names `q8` and `q8crop`. Stop the server when finished. Run `python3 -B tools/research/gallery.py` to rebuild the standalone gallery in `target/Cove-Vision.html`. It embeds private thumbnails and precomputed rankings. Keep it local.

Images are scaled down to fit 512 pixels, then composited over light gray. The trimmed runs first bound nontransparent content at alpha 24 and add an 8% margin when there is empty space. Only pixels enter image inference. Text uses the [Google search query prefix](https://huggingface.co/google/embeddinggemma-2) with [mean pooling in llama.cpp](https://unsloth.ai/docs/models/embeddinggemma-2). No cloud inference or catalogue changes were made.
