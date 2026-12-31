# Vision models for Cove Atlas

## Selected model

Cove uses **EmbeddingGemma 2 UD-Q4_K_XL** with the **Q8_0 multimodal projector** for local image indexing, bilingual text search and visual similarity. The [NAS launcher](../../deploy/model) loads both files with mean pooling. The [semantic worker](../../worker/semantic.py) trims transparent margins and compares normalized 768-dimensional vectors. Keep suggested tags subject to review.

The [NAS pilot](../../tests/RESULTS.md) measures CPU performance on the deployed hardware. The desktop trials below use the PC GPU. Their throughput estimates apply to those runs only.

## Model comparison

**Local results** — [EmbeddingGemma 2 in GGUF format](embeddinggemma-pilot.md) led on bilingual search across 300 Cove images. Use Q4 with trimmed transparent margins as the baseline. [SigLIP 2 Base 256](siglip2-comparison.md) indexed the same images faster. [Jina CLIP v2](jina-clip-comparison.md) placed second in Ukrainian search, ahead of [Qwen3-VL-Embedding-2B](qwen3-vl-comparison.md). Captioning models remain untested.

## What the collection changes

A read-only check of six Forgotten Adventures ZIP directories found **147,053 core asset pairs and 1,455 token pairs**. PNG and WebP paths match after removing the pack root and extension. A sample of 100 pairs per group had matching pixel dimensions in all 200 cases. This checks names and image headers only. Verify visual equivalence, including transparency, before reusing predictions. If every pair qualifies, those packs need 148,508 image passes instead of 297,016. Preserve each original and its pack membership.

Paths already describe many items. For example, `Giant_Wasp_A1_Medium_Beast_01.png` provides useful hints about subject, size and creature type. Keep that evidence separate from what the model sees. Read pixel dimensions directly. Use image analysis for details such as perspective, equipment, terrain and lighting. Leave ruleset, character class and encounter difficulty unknown without supporting metadata.

## Custom tags and visual search

**SigLIP 2 Base 256** and EmbeddingGemma 2 both map an image and a phrase to comparable vectors. Cove could index each image once, then score new tags against those saved vectors as the vocabulary changes. The same index could power “find similar” and text searches.

| Candidate | Where to try it | Trade-off |
| --- | --- | --- |
| [Google SigLIP 2 Base 256](https://huggingface.co/google/siglip2-base-patch16-256) · Apache 2.0 | Suggest multiple labels such as `battle map`, `forest` and `river` without training a classifier. | The [paper](https://arxiv.org/html/2502.14786v1) reports 90% English training pairs. Test Ukrainian separately. For unusually wide maps, compare [NaFlex](https://huggingface.co/docs/transformers/en/model_doc/siglip2), which preserves aspect ratio. |
| [Google EmbeddingGemma 2](https://huggingface.co/google/embeddinggemma-2) · Apache 2.0 | Search by image and text together, such as a map plus “similar layout in winter”. Google reports 100+ languages. | The text and image configuration uses about 440M parameters. Disable audio for this test. Follow the recommended task prompts and measure indexing cost. |
| [Qwen3-VL-Embedding-2B](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B) · Apache 2.0 | Try longer instructions, screenshots and rendered document pages if the smaller models miss complex queries. | Larger model with 30+ reported languages. It returns vectors. Caption generation needs a separate model. |
| [Jina CLIP v2](https://huggingface.co/jinaai/jina-clip-v2) · CC BY-NC 4.0 | Compare bilingual retrieval at 512 × 512. The [language list](https://huggingface.co/jinaai/jina-clip-v2/raw/main/README.md) explicitly includes Ukrainian and English. | The noncommercial restriction makes it a poor default for general distribution. |
| [Meta DINOv2 ViT-S/14](https://github.com/facebookresearch/dinov2) · Apache 2.0 | Test whether image features help group alternate illustrations, recolored tokens or day and night maps. | The base encoder takes images only. Add it only if it finds variants the primary index misses. Similarity alone should never merge assets. |

## Descriptions and detailed inspection

| Model | Suggested job | Approximate download for local inference |
| --- | --- | --- |
| [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) · Apache 2.0 | First choice for short captions and structured suggestions on ambiguous assets. Ask for visible evidence and permit unknown values. | [3.41 GB](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/main) |
| [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) · Apache 2.0 | Compare on dense maps and small labels. Qwen reports OCRBench scores of 89.2 for 9B and 85.0 for 4B. The published scores do not establish performance on quantized models or fantasy artwork. | [6.60 GB](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/tree/main) |
| [Gemma 4 E4B IT](https://huggingface.co/google/gemma-4-E4B-it) · Apache 2.0 | Independent comparison for wide maps and multilingual captions. Supports variable aspect ratios and resolutions. | [5.97 GB](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF/tree/main) |

Sizes add the listed Q4_K_M language weights and F16 vision projector. Runtime memory also depends on image resolution, context, buffers and concurrency. The test PC has a Ryzen 7 9800X3D and a 16 GiB Radeon RX 6800. The installed `llama-server --list-devices` detected it through Vulkan with about 8.9 GiB free at the time of inspection. Run one model at a time. Verify actual image input with the matching projector and measure peak memory before scheduling batches. [llama.cpp documents the multimodal server interface](https://github.com/ggml-org/llama.cpp/blob/master/docs/multimodal.md).

Two narrower tools may be useful. [Florence-2 Base](https://huggingface.co/microsoft/Florence-2-base) (230M, MIT) can propose regions for individual objects on sprite sheets. For books, extract embedded text first. Benchmark [Tesseract English](https://github.com/tesseract-ocr/tessdata_fast/blob/main/eng.traineddata) and [Ukrainian](https://github.com/tesseract-ocr/tessdata_fast/blob/main/ukr.traineddata) on scans and keep page references for search.

## Suggested integration

- **Rust baseline.** Use [`ort`](https://docs.rs/ort/latest/ort/) with ONNX Runtime on CPU first. The [community SigLIP 2 export](https://huggingface.co/onnx-community/siglip2-base-patch16-256-ONNX/tree/main/onnx) offers separate INT8 vision and text files of 94.7 MB and 283 MB. Those are download sizes. Compare rankings with the full-precision model before choosing quantization. [EmbeddingGemma 2 also has an ONNX export](https://huggingface.co/onnx-community/embeddinggemma-2-ONNX). The local trial tested SigLIP 2 on the RX 6800 and CPU. EmbeddingGemma 2 used GGUF.
- **Bilingual tags.** Give each tag a stable ID, editable aliases and optional example images. Pair “forest battle map” with “бойова мапа лісу”. Use exact aliases for known tags and visual search for free-form queries. Preserve manual selections and rejections across rescans.
- **Confidence and variants.** Calibrate suggestions per tag using reviewed examples. Let Cove abstain when evidence is weak. Keep day/night and grid/gridless as configurable variant relationships. Check fine grid lines at higher resolution before proposing that distinction.
- **Index compatibility.** Record model revision, preprocessing and vector dimensions. Rebuild the relevant index when changing encoders. Keep each model’s vectors separate even when their dimensions match.
- **Availability.** Queue image jobs for the PC. Persist tags, previews and vectors with the catalogue. If hosted on the NAS, test whether it can run the text encoder for new natural-language queries while the PC is offline. Keyword, alias and tag filters can work from stored metadata alone. Keep cloud transfers disabled unless the admin enables a covered integration.

## How to choose

1. Review 300 examples across maps, transparent tokens, isolated props, illustrations, sprite sheets and book pages. Keep variants of each asset together when splitting calibration and evaluation sets. Include wide maps, faint grids and near-identical color variants.
2. Compare filename and folder rules alone, image scores alone, and both combined. For transparent assets, compare neutral light and dark backgrounds. Report precision and recall per tag, false variant matches, images per second and peak memory.
3. Use 30 paired English and Ukrainian searches. Count relevant items in the first ten results separately for each language. Include exact aliases such as “castle” and “замок” and descriptive queries such as “snowy forest bridge” and “міст у засніженому лісі”. Test free-form queries with aliases disabled as well.
4. Give the caption models the same difficult examples and crops. Count corrected tags, unsupported details and seconds per asset. Keep the larger model only if it reduces review work. Preserve admin edits and use accepted and rejected examples to improve later suggestions.
