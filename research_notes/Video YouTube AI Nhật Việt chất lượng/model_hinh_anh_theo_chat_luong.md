# Local image / image-edit / video models ranked by OUTPUT QUALITY (licence not a constraint) — state as of 2026-11-27

Reading notes for the report writer:
- All leaderboard numbers were read from the live Artificial Analysis (AA) pages on 2026-11-27 through a page-summarising fetch tool. The pages show no "last updated" date; treat the Elo values as a late-November-2026 snapshot that drifts weekly.
- The landscape changed substantially since the earlier licence-driven research (Z-Image-Turbo / FLUX.2 klein 4B / Wan 2.2). Several models in the brief (FLUX.2 dev, Qwen-Image-2512, HiDream, FLUX.1 Kontext) are no longer at the top; newer open-weight releases (Qwen-Image-2.1, FLUX 3 Image Klein, MiniMax H3 / H3-Image, LTX-2.5, Ming-Image) now lead.
- Evidence quality labels used below: [PRIMARY] = vendor/model-card/official docs; [ARENA] = blind human-vote leaderboard; [SECONDARY] = blog/news aggregation; [ANECDOTAL] = single-user/community report. Vendor blogs and SEO-style "best of 2026" posts are flagged; many of them contradict each other on VRAM.
- I exceeded the planned search budget and still could not retrieve Reddit threads (r/StableDiffusion, r/comfyui) or Civitai articles directly; community evidence here is second-hand.

## 1. Text-to-image quality ranking (local weights, licence ignored)

### Takeaway
On the AA open-weights arena (FLUX.2 [dev] anchored at 1000), the best locally runnable generators in Nov 2026 are Qwen-Image-2.1 (1049) and FLUX 3 Image Klein (1040), both small (7B / 5.6B) and runnable on 12–16 GB; MiniMax H3-Image (1066) and Ming-Image-0.2-Design (1095) score higher but are very large or poorly documented for consumer GPUs. The licence-safe picks sit clearly lower: Z-Image Turbo 937 and FLUX.2 klein 4B 839, i.e. roughly 100–200 Elo behind the quality leaders.

### Cited Findings

AA open-weights text-to-image leaderboard (AA-Image-T2I v2.1, overall, blind pairwise votes; read 2026-11-27) [ARENA]:

| Rank | Model | Elo | 95% CI | Released |
|---|---|---|---|---|
| 1 | Ming-Image-0.2-Design (InclusionAI) | 1095 | 1083–1107 | Nov 2026 |
| 2 | H3-Image (MiniMax) | 1066 | 1052–1080 | Nov 2026 |
| 3–4 | Qwen-Image-2.1 (Alibaba) | 1049 | 1038–1060 | Sep 2026 |
| 3–5 | FLUX 3 Image Klein (BFL) | 1040 | 1029–1051 | Oct 2026 |
| 4–6 | Fibo 2.0 (Bria) | 1037 | 1026–1048 | Oct 2026 |
| 6 | Ideogram 4.0 (Quality) | 1026 | 1016–1036 | Jun 2026 |
| 7–11 | Ideogram 4.0 | 1004 | 994–1014 | Jun 2026 |
| 7–11 | Ming-Image-0.1-Design | 1001 | 992–1010 | Sep 2026 |
| 9 | FLUX.2 [dev] (anchor) | 1000 | n/a | Nov 2025 |
| 7–12 | FLUX.2 [dev] Turbo (fal distill) | 997 | 986–1008 | Dec 2025 |
| 7–12 | Cosmos3-Super-Text2Image (agentic) (NVIDIA) | 996 | 987–1005 | May 2026 |
| 10–17 | Cosmos3-Super-Text2Image | 988 | 978–998 | May 2026 |
| 11–17 | HunyuanImage 3.0 Instruct | 986 | 975–997 | Jan 2026 |
| 12–18 | HiDream-O1-Image | 979 | 969–989 | May 2026 |
| 20–22 | Z-Image Turbo | 937 | 926–948 | Dec 2025 |
| 20–22 | HunyuanImage 3.0 | 933 | 918–948 | Sep 2025 |
| 20–22 | FLUX.2 [klein] 9B | 931 | 921–941 | Jan 2026 |
| 23–25 | ERNIE Image Turbo / ERNIE Image (Baidu) | 916 / 908 | — | Apr 2026 |
| 23–25 | Qwen Image (original 20B) | 911 | 895–927 | Aug 2025 |
| 26 | GLM-Image | 891 | 875–907 | Jan 2026 |
| 26–29 | FLUX.1 Krea [dev] | 873 | 846–900 | Jul 2025 |
| 30–31 | FLUX.2 [klein] 4B | 839 | 827–851 | Jan 2026 |
| 30–34 | FLUX.1 [dev] | 813 | 783–843 | Aug 2024 |
| 32–34 | HiDream-O1-Image-Dev | 806 | 788–824 | May 2026 |
| 35 | FLUX.1 [schnell] | 742 | 724–760 | Aug 2024 |

— [Artificial Analysis, Text to Image Leaderboard (Open Weights)](https://artificialanalysis.ai/image/leaderboard/text-to-image/open-weights)

- The same page shows no anime / photoreal / typography category breakdown in the captured view, no licence column, and does not list SDXL, Illustrious, NoobAI, Chroma, SD 3.5, Z-Image base, Qwen-Image-2512 or Krea 2. — [Artificial Analysis open-weights leaderboard](https://artificialanalysis.ai/image/leaderboard/text-to-image/open-weights)
- Proprietary ceiling for context: GPT Image 2 (high) leads the all-models board at Elo 1339 on a search-snippet snapshot (different scale/version from the open-weights table above — do not subtract across the two). — [Artificial Analysis Text to Image Leaderboard](https://artificialanalysis.ai/image/leaderboard/text-to-image)
- A 2026-11-16 secondary roundup reproduces near-identical AA numbers (H3-Image 1066, Qwen-Image-2.1 1047, FLUX 3 Image Klein 1041, FLUX.2 dev 1000, Z-Image Turbo 937, klein 9B 931, Qwen-Image 908, klein 4B 840, FLUX.1 dev 816), which corroborates the snapshot. It notes FLUX 3 Image Klein beats FLUX.2 klein 9B by ~91 Elo with 38% fewer parameters. [SECONDARY] — [Botmonster, Local Image Models in 2026 (2026-11-16)](https://botmonster.com/ai/best-local-image-generation-models-2026/)

Model facts, VRAM and speed:

- **FLUX 3 Image Klein** (BFL, released 2026-10-15): 5.6B image transformer + separate Qwen3-VL-4B text encoder; variants base (fine-tuning), distilled (16 steps), FP8 / NVFP4 / INT8. Weights 11.2 GB BF16, 5.6 GB FP8. BFL states 8 GB minimum on RTX cards (not tied to a variant or output size). Does T2I, instruction editing, multi-reference generation, bounding-box control, native 4K. [SECONDARY reporting vendor data] — [VentureBeat](https://venturebeat.com/technology/black-forest-labs-opens-flux-3-image-klein-weights-with-free-commercial-use-limited-to-smaller-businesses); [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- FLUX 3 Image Klein speed (vendor charts, INT8): RTX 5090 distilled 1024² = 4.1 s generate / 7.2 s edit; base 50 steps = 12.5 s / 27.4 s; 2048² distilled = 15 s / 43 s. RTX 4070 (12 GB) distilled = 8.9 s at 1024², 50.4 s at 2048²; edit 18.9 s / 150 s. — [VentureBeat](https://venturebeat.com/technology/black-forest-labs-opens-flux-3-image-klein-weights-with-free-commercial-use-limited-to-smaller-businesses)
- FLUX 3 Image Klein licence (side note): "FLUX Kommunity License", free commercial use under $5M annual revenue — i.e. it may be both the quality pick and licence-acceptable for a small creator; verify the licence file. BFL's "first among open weights" claim is an internal evaluation with no prompts/sample sizes published, and the local checkpoint may not match the hosted API, which adds a prompt-processing pipeline. — [VentureBeat](https://venturebeat.com/technology/black-forest-labs-opens-flux-3-image-klein-weights-with-free-commercial-use-limited-to-smaller-businesses)
- **Qwen-Image-2.1** (Alibaba, Sep 2026): 7B, native 2K (2048²), text rendering, transparent (RGBA) output, editing with up to 10 reference images; "runs locally on 11 GB VRAM with GGUFs and 24 GB with INT8/FP8". GGUF is denoiser only; needs VAE + Qwen3-VL-8B text encoder. Qwen Research License (non-commercial). [PRIMARY-ish: Unsloth docs] — [Unsloth docs, Qwen-Image-2.1](https://unsloth.ai/docs/models/qwen-image-2.1)
- Qwen-Image-2.1 third-party measurements: ~13.9 GB used for 1024² on a 16 GB card, ~7 GB with 4-bit quantisation; official minimum VRAM not published. [SECONDARY] — [Codersera, How to run Qwen Image 2.1 locally](https://codersera.com/blog/how-to-run-qwen-image-2-1-locally-2026/)
- Qwen-Image-2.1 on NVIDIA DGX Spark: 54 s per 1024 image at 40 steps, 31.6 GB (forum thread title; unified-memory box, not a consumer GPU). [ANECDOTAL] — [NVIDIA developer forum](https://forums.developer.nvidia.com/t/qwen-image-2-1-on-dgx-spark-54-s-per-1024-image-40-steps-31-6-gb-and-a-fix-for-the-pink-vertical-line/384774)
- Qwen-Image-2.1 runs 40 steps at 2048², Turbo variant fixed at 8 steps. — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- **MiniMax H3-Image** (Nov 2026): 33.1B DiT, distilled 6-step sampler without CFG, ~16 MP output (4096×4096 up to 6272×2688), one checkpoint for T2I + editing; ComfyUI native. INT8 diffusion model ≈ 21 GB plus a large text encoder (docs conflict: Qwen3-VL-32B INT8 25.28 GB vs a 7.34 GB W4A8 encoder). Default template opens at 4 MP so low-VRAM machines don't OOM. No clear VRAM requirement published. — [ComfyUI docs, MiniMax H3 Image](https://docs.comfy.org/tutorials/image/minimax/minimax-h3-image); [ComfyUI blog](https://blog.comfy.org/p/minimax-h3-image-is-now-available)
- H3-Image is described as "~135 GB of weights; fits consumer cards only with heavy offloading" (BF16). [SECONDARY] — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- **FLUX.2 [dev]**: 32B; 18–24 GB quantised, 80+ GB unoffloaded; "best-in-class" literal prompt adherence per one roundup; markedly slower than alternatives. [SECONDARY] — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- **Z-Image Turbo**: 6B, 8 steps, ~16 GB listed, targets bilingual English/Chinese text. **FLUX.2 klein 4B**: ~13 GB (another source: ~8 GB per official README). **Qwen-Image (20B)**: ~13 GB Q4 GGUF, 24 GB FP8. — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/); [BFL flux2 README](https://raw.githubusercontent.com/black-forest-labs/flux2/HEAD/README.md)
- Quantisation trade-off: FP8 "nearly lossless for most work"; GGUF Q4 saves the most VRAM but can hurt text rendering. [SECONDARY] — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- SDXL: ~6 s for 20 steps on RTX 4090, ~0.5 s with Lightning 4-step; "poor on text", "fair" adherence, but 5,000+ LoRAs and the deepest ControlNet/inpainting tooling. — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)

Anime / illustration (Japanese-market relevance):

- **Anima** (CircleStone Labs + Comfy Org), an anime/illustration-specialised model; official "Anima-Base" released 2026-05-15; praised in preview for natural-language prompting and high prompt adherence. — [GIGAZINE 2026-05-15](https://gigazine.net/news/20260515-anima-image-generation-ai/)
- Anima is described as a new 2B ComfyUI-first model with speed and Aesthetic variants. [SECONDARY] — [lilting.ch, Anima 2B](https://lilting.ch/articles/anima-2b-anime-image-generation)
- Japanese comparison of local anime models (Anima / NoobAI XL / Illustrious XL / Pony XL): NoobAI XL 1.1 has the deepest booru-tag coverage (non-commercial licence); Illustrious XL has one of the largest LoRA ecosystems and native 1536×1536 and is the strongest base for derivatives/LoRA training, but the raw base model gives unstable style/noisy outputs; Pony XL has the largest community assets. [SECONDARY] — [airmore.ai JP comparison](https://airmore.ai/ja/ai-review/local-anime-ai-image-models-comparison); [wikiwiki.jp Illustrious-XL](https://wikiwiki.jp/sd_toshiaki/Illustrious-XL)
- A side-by-side output gallery of anime/illustration checkpoints including Anima-family models exists for visual comparison. — [iPentec](https://www.ipentec.com/document/ai-image/software-anima-output-comparison-for-anime-illust-model)

### Inferences
- Elo gap to win-rate (standard Elo formula, my calculation): Qwen-Image-2.1 vs Z-Image Turbo = +112 Elo ≈ 66% blind-preference win rate; FLUX 3 Image Klein vs Z-Image Turbo = +103 ≈ 64%; FLUX.2 dev vs Z-Image Turbo = +63 ≈ 59%; FLUX 3 Image Klein vs FLUX.2 klein 4B = +201 ≈ 76%; Qwen-Image-2.1 vs klein 4B = +210 ≈ 77%. So the gain over Z-Image Turbo is real but moderate (about 2 in 3 head-to-heads), while the gain over klein 4B is large (about 3 in 4).
- Because the two best practical models are small, the quality ranking barely changes by VRAM tier — the tier mostly decides precision/resolution/speed:
  - **12 GB**: FLUX 3 Image Klein (INT8/FP8, 1024² in ~9 s on a 4070) is the safest top-quality pick; Qwen-Image-2.1 GGUF (~Q4, 11 GB claim) is the alternative when in-image text matters, at the cost of Q4 text degradation. Anime: Illustrious/NoobAI SDXL fine-tunes or Anima fit easily.
  - **16 GB**: Qwen-Image-2.1 at a higher GGUF quant (≈13.9 GB at 1024²) or FLUX 3 Image Klein FP8/BF16 with 2K output.
  - **24 GB**: Qwen-Image-2.1 INT8/FP8 at native 2K; FLUX 3 Image Klein base (50 steps); FLUX.2 dev quantised only if its literal prompt adherence is specifically needed (it is now below both on the arena and much slower). H3-Image INT8 (21 GB DiT + large text encoder) is possible only with offloading.
  - **32 GB**: same picks at full precision; H3-Image INT8 becomes the plausible "maximum quality" experiment (arena +17 to +26 Elo over Qwen-Image-2.1/FLUX 3 Klein — within or near overlapping confidence intervals, so the practical gain is small relative to the cost).
- FLUX.2 dev, FLUX.1 dev/Krea, HiDream, SD 3.5 and the original Qwen-Image are no longer quality leaders; there is no arena-based reason to choose them in Nov 2026 except for existing LoRA/ControlNet ecosystems.
- The AA arena measures general prompts with a photoreal/design bias; it says nothing about anime. For Japanese-style anime illustration the SDXL-lineage (Illustrious/NoobAI) and Anima remain a separate track chosen on style and LoRA availability, not on Elo.
- Ming-Image-0.2-Design tops the board but I found no information on its size, VRAM or ComfyUI support; the "-Design" suffix suggests a graphic-design/typography focus. Treat as unverified for local use.

### Gaps
- No arena data for SDXL/Illustrious/NoobAI/Anima, Chroma, SD 3.5, Z-Image base, Qwen-Image-2512, Krea 2 (12.9B, mentioned only as a comparator in BFL charts). Could not rank these with evidence.
- No nunchaku/SVDQuant benchmarks for the 2026 models were found; only GGUF, FP8, INT8 and NVFP4 (Blackwell/RTX 50-series only) appear in sources.
- No LMArena (arena.ai) open-weights numbers retrieved; only the AA board was read.
- "Qwen-Image-3.0" was reviewed by GIGAZINE on 2026-07-22 via the hosted Qwen Studio; I could not determine whether weights are open (it does not appear on the AA open-weights board, suggesting hosted-only) — [GIGAZINE](https://gigazine.net/news/20260722-qwen-image-3/).
- No direct Reddit/Civitai side-by-side threads retrieved; photoreal-vs-illustration strengths per model are not evidenced beyond the anime sources above.
- Unverified background (from prior knowledge, not re-checked in this session): Chroma as an uncensored FLUX.1-schnell-derived model; Z-Image base as the non-distilled LoRA-training base; nunchaku builds for FLUX.1/Qwen-Image. Do not cite without checking.

## 2. Character consistency and editing quality (same character across ~40 scenes)

### Takeaway
No independent head-to-head test of the current editors on long-run character consistency was found; the best-supported approach is multi-reference editing (Qwen-Image-2.1 or FLUX 3 Image Klein, both up to 10 reference images) driven from a fixed character sheet, with a character LoRA as the fallback for strict identity across many scenes. Older evidence favours FLUX.1 Kontext for "only change what you ask" fidelity and Qwen-Image-Edit-2511 for reduced identity drift, but both are a generation behind.

### Cited Findings
- Qwen-Image-Edit-2511 (Dec 2025): vendor states it mitigates image drift, improves character and multi-person consistency over 2509, fuses two person images into one group shot, and integrates LoRA capabilities natively. [PRIMARY/vendor] — [Hugging Face model card](https://huggingface.co/Qwen/Qwen-Image-Edit-2511); [Alibaba Cloud blog](https://www.alibabacloud.com/blog/qwen-image-edit-2511-improve-consistency_602762); [ComfyUI docs](https://docs.comfy.org/tutorials/image/qwen/qwen-image-edit-2511)
- An independent blog comparison (older Qwen-Image-Edit vs FLUX.1 Kontext) found Kontext "tends to only change what you tell it to" and holds truer to the original image, while Qwen-Image-Edit takes a freer approach; character consistency was "good across all models" in a second test. [SECONDARY, 2025] — [Diffusion Doodles](https://diffusiondoodles.substack.com/p/qwen-image-edit-vs-flux1-kontext)
- A review notes Qwen handles complex scenes well but "maintaining precise subject identity across generations proves challenging". [SECONDARY] — [DigitalOcean image-editing model review](https://www.digitalocean.com/community/tutorials/image-editing-model-review)
- A hosted-model vendor claims Qwen-Image-Edit-2511 has stronger geometric control and fewer artefacts in precise edits than FLUX.2. [VENDOR claim, not independent] — [RunComfy](https://www.runcomfy.com/models/qwen/qwen-image/qwen-image-edit-2511)
- User report: 3-reference Qwen multi-image edits show reference-content-dependent artefacts at true CFG but are fine with the Lightning LoRA. [ANECDOTAL] — [HF forum](https://discuss.huggingface.co/t/multi-image-edit-3-refs-artifacts-at-true-cfg-fine-on-lightning-reference-content-dependent/175726)
- BFL documents character consistency in FLUX.2 as a multi-reference editing workflow (supply references, describe the new scene). [PRIMARY] — [BFL docs](https://docs.bfl.ai/guides/usecases_editing_character_consistency)
- FLUX.2 klein: all variants do T2I, single- and multi-reference editing; 9B KV variant is faster for multi-reference via KV caching; Base checkpoints are intended for LoRA/fine-tuning; some multi-reference edits available on the BFL API are not in the open-weight implementation. — [BFL flux2 README](https://raw.githubusercontent.com/black-forest-labs/flux2/HEAD/README.md); [WaveSpeed](https://wavespeed.ai/blog/image-model-access/flux-klein-local/)
- Qwen-Image-2.1: editing with up to 10 reference images. — [Unsloth docs](https://unsloth.ai/docs/models/qwen-image-2.1)
- FLUX 3 Image Klein: editing + multi-reference (one summary says up to 10 images) + bounding boxes; base checkpoint positioned for adaptation with Ostris AI Toolkit support. BFL claims it beats other open-weight models on reference-based creation and editing (internal eval, no methodology). — [VentureBeat](https://venturebeat.com/technology/black-forest-labs-opens-flux-3-image-klein-weights-with-free-commercial-use-limited-to-smaller-businesses); [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- Reference sheet vs LoRA: July 2026 vendor guides favour reference sheets for most short-form work and say LoRAs still win for strict identity reuse across hundreds of scenes or many projects. [VENDOR] — [invideo FAQ](https://invideo.io/faq/lora-fine-tuning-vs-reference-sheets-for-ai-character/)
- Single-author test, 600 comic panels per setup: a hybrid reference-based method scored 84% vs 78% for a LoRA on panel-level identity checks, with no training step. [ANECDOTAL, one author] — [dev.to](https://dev.to/qcrao/character-consistency-in-ai-comics-3-tricks-that-beat-lora-training-for-me-3ad7)
- Community tooling for Qwen-Edit consistency: multiple-angle LoRA for character turnarounds; "InScene" LoRAs. — [stable-diffusion-art.com](https://stable-diffusion-art.com/qwen-image-edit-multiple-angle-lora/); [HF peteromallet/Qwen-Image-Edit-InScene](https://huggingface.co/peteromallet/Qwen-Image-Edit-InScene)
- img.ly publishes an AI-benchmark findings page on consistency (not read in this session). — [img.ly](https://img.ly/ai-benchmarks/findings/consistency.md)
- A complaint about character continuity across cuts in a MiniMax H3 ComfyUI pipeline is mentioned in passing. [ANECDOTAL] — [RunAIHome](https://runaihome.com/blog/ltx-2-5-local-ai-video-hardware-guide-2026/)

### Inferences
- Most reliable recipe for 40 scenes (inference from the above): (1) generate one canonical character sheet (front/side/3-4 view, expression set) once; (2) for every scene, call a multi-reference editor with the same 2–4 sheet crops + the scene prompt, rather than chaining edits from the previous scene (chaining accumulates drift); (3) gate each output with a face/identity check and retry; (4) if identity pass rate is too low, train a character LoRA on the sheet (base checkpoints: FLUX 3 Image Klein base, FLUX.2 klein Base, Qwen-Image family, or Illustrious for anime).
- Editor choice by tier: 12–16 GB → FLUX 3 Image Klein (edit 7–19 s at 1024² on 5090/4070 per vendor); 16–24 GB → Qwen-Image-2.1 with up to 10 refs. FLUX.1 Kontext dev and Qwen-Image-Edit-2511 remain workable but are superseded by models that unify generation and editing in one checkpoint.
- For anime characters, SDXL-lineage LoRAs (Illustrious/NoobAI) are the lowest-effort route because of the mature tag-based training ecosystem; this is an inference from ecosystem size, not a measured result.

### Gaps
- No independent benchmark of Qwen-Image-2.1 vs FLUX 3 Image Klein vs FLUX.2 dev multi-reference on identity retention; no numbers on pass rate across 40 scenes for any model.
- No evidence on LoRA training time/VRAM per model in 2026 (AI Toolkit / kohya / musubi) — not retrieved.
- FLUX.1 Kontext dev was not re-verified in this session beyond the 2025 comparison.

## 3. Text rendering in images: Japanese (kanji/kana) and Vietnamese (diacritics)

### Takeaway
No tested local model renders Japanese reliably: even Alibaba's newest hosted Qwen-Image-3.0 produced garbled kana in a July 2026 GIGAZINE test, and Qwen's own claims cover English and Chinese only. I found no test at all for Vietnamese diacritics. Composite the text with code (HTML/CSS or Pillow) for both languages.

### Cited Findings
- GIGAZINE (2026-07-22) tested Qwen-Image-3.0 on Qwen Studio: images looked high quality from a distance but Japanese text was broken — hiragana nonsense such as "ととのける" and "そろてとろりとしった"; katakana errors such as "クエスト" rendered as "ケェスト" and a wrong dakuten in "メイドパンチ". Conclusion: "日本語のテキスト描写にはまだ課題が残っている". [SECONDARY, hands-on, hosted model] — [GIGAZINE](https://gigazine.net/news/20260722-qwen-image-3/)
- Qwen-Image's technical report claims high-fidelity rendering for alphabetic languages (English) and logographic ones (Chinese); Japanese is not mentioned. [PRIMARY] — [arXiv 2508.02324](https://arxiv.org/pdf/2508.02324); [Qwen blog](https://qwenlm.github.io/blog/qwen-image)
- A Japanese test article (Aug 2025) notes official materials do not state Japanese support and only speculates it may work. [SECONDARY] — [WEEL](https://weel.co.jp/media/tech/qwen-image/)
- Roundup ratings: Qwen-Image "Excellent (multilingual)" for English and CJK; Z-Image Turbo targets English + Chinese; Qwen-Image-2.1 claims better typography than predecessors; FLUX "handles short text decently"; SDXL "poor on text"; GGUF Q4 can hurt text rendering. [SECONDARY; "CJK" here is not backed by a Japanese test] — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)

### Inferences
- Chinese-trained glyph competence gives partial kanji coverage (shared Han characters) but kana and Japanese-specific forms fail; thumbnail text with a single wrong stroke is unusable, so generated text should be treated as decoration at best.
- Vietnamese stacked diacritics (ế, ợ, ữ …) are likely worse than plain Latin text in every model, but this is untested inference.
- Practical rule: prompt the image model for "no text, clean negative space on the left/right third" and add all text in a deterministic layer.

### Gaps
- No test of Qwen-Image-2.1, FLUX 3 Image Klein, H3-Image or Ming-Image-Design on Japanese or Vietnamese text found. Ming-Image-0.2-Design and Ideogram 4.0 (open weights, typography-oriented) are the most plausible candidates worth a 20-prompt in-house test.
- No source found on Vietnamese diacritic rendering by any image model.

## 4. Thumbnail style: Japanese YouTube vs Vietnamese YouTube, and how to generate them

### Takeaway
Japanese creator guides consistently prescribe thick gothic/pop fonts with double outlines (袋文字-style フチ取り) and shadows for legibility; I found no source that directly compares JP and VN thumbnail density, and Vietnamese guides retrieved were generic (big bold few words, contrast, expressive faces). Generate an AI background/character without text and composite text in code.

### Cited Findings
- JP guidance: choose "overwhelmingly thick gothic (or pop) fonts"; thin Mincho and handwriting fonts are hard to read on small screens; recommended examples include Noto Sans JP Bold and M PLUS Rounded Black. [SECONDARY, JP creator guides] — [Filmora JP thumbnail design](https://filmora.wondershare.jp/video-creativity/youtube-thumbnail-design.html); [Adobe JP](https://www.adobe.com/jp/creativecloud/roc/blog/video/youtube-thumbnail1.html)
- A May 2026 JP article lists a double border (2重フチ取り) that keeps text from blending into the background as one of three visibility rules; outline + shadow keeps text from sinking into busy photos. — [libecity library article](https://library.libecity.com/articles/01KRT5Z4EH90FH6GDTXV92SWZ2); [minto.tech](https://minto.tech/?p=58402)
- Character count and size trade off inversely; avoid the bottom-right corner (covered by the duration badge). — [Canva JP](https://www.canva.com/ja_jp/learn/youtube_thumbnail/); [Filmora JP](https://filmora.wondershare.jp/video-creativity/youtube-thumbnail-design.html)
- Spec: 1280×720 recommended (min width 640), file ≤ 2 MB. — [Picsart JP](https://picsart.com/ja/design/youtube-thumbnails/)
- Adobe JP notes text-only thumbnails can also attract views and advises studying popular channels in the same genre. — [Adobe JP](https://www.adobe.com/jp/creativecloud/roc/blog/video/youtube-thumbnail1.html)
- YouTube supports per-language thumbnails, intended for adapting visual style and text layout to different regions/cultures. [SECONDARY] — [MiniTool JP](https://youtubedownload.minitool.com/jp/news/youtube-multilingual-thumbnail.html)
- Generic/VN-language guidance: design for a small mobile frame first, then A/B test in YouTube Studio; large bold legible text limited to a few words; thin type and small details vanish when scaled down; contrasting colours; close-up faces with exaggerated expressions; study and deliberately break competitors' colour/font patterns; avoid misleading clickbait. — [vidIQ 2026 thumbnail tips](https://vidiq.com/blog/post/youtube-thumbnail-tips/); [CapCut VN](https://www.capcut.com/vi-vn/resource/how-to-make-a-thumbnail); [GeeLark VN](https://www.geelark.com/vi/blog-vn/youtube-thumbnails/)

### Inferences
- Practical pipeline: (1) image model renders 16:9 key art with reserved negative space and no text; (2) optional subject cut-out (Qwen-Image-2.1 can output RGBA directly) so text can sit behind/around the character; (3) text layer in HTML/CSS rendered by headless Chromium (`-webkit-text-stroke` + stacked `text-shadow`/`paint-order: stroke fill` for double outlines, per-word colour spans, rotation, gradient fills) or Pillow (`ImageDraw.text(stroke_width=…)` drawn twice for the double border); (4) downscale to 320×180 and have the vision gate confirm legibility.
- HTML/CSS is the better fit for JP テロップ-style layouts (multi-colour emphasis words, mixed sizes, vertical text via `writing-mode`) and for Vietnamese (browser shaping handles combining diacritics; needs fonts with full Vietnamese coverage and extra line-height so stacked marks are not clipped by the outline).
- JP template: 2–3 text blocks, 10–20 characters total in heavy gothic, yellow/red/white fills with black+white double outline. VN template: fewer, larger words (3–6), uppercase heavy sans with Vietnamese glyph coverage, strong face/emotion. The JP/VN contrast here is my synthesis of separate guides, not a sourced comparison.
- Use YouTube's per-language thumbnail feature to ship distinct JP and VN designs for the same video.

### Gaps
- No source directly comparing JP vs VN thumbnail text density or explaining it; the "JP = dense colourful テロップ" premise is not evidenced by a comparative study in what I retrieved.
- No Vietnamese creator guide specifically on fonts with diacritics ("font Việt hóa") or VN-specific colour conventions was found; note.com / Zenn posts on AI-generated JP thumbnails were not retrieved.
- Specific font recommendations for Vietnamese (e.g. which heavy display fonts have full coverage) are unsourced.

## 5. Local video models ranked by quality (no licence filter)

### Takeaway
On the AA open-weights arenas the MiniMax H3 family (MiniMax H3 768p, Hyperflow H3, Pika H3 Flex) leads by ~200 Elo over LTX-2.5, which in turn beats LTX-2.3; all of these generate synchronised audio. H3 is very heavy (42.5 GB smallest variant, minutes per clip even on 5090-class hardware), so LTX-2.5 distilled is the realistic best-quality-per-minute option on 24–32 GB, and Wan 2.2 14B GGUF + Lightning remains the practical choice at 12–16 GB and for photoreal humans.

### Cited Findings

AA open-weights leaderboards (v2.1, blind votes; read 2026-11-27; the fetch was truncated after 7 rows, so lower-ranked models such as Wan 2.2 and HunyuanVideo 1.5 were not visible) [ARENA]:

| Model | I2V Elo | T2V Elo | Released |
|---|---|---|---|
| MiniMax H3 (768p) | 1135 | 1164 ±12 | Jul 2026 |
| Hyperflow H3 (Video Rebirth; creator attribution ambiguous) | 1120 | 1156 ±13 | Sep 2026 |
| Pika H3 Flex (Pika) | 1116 | 1123 ±13 | Oct 2026 |
| LTX-2.5 Fast | 914 | 938 ±13 | Aug 2026 |
| LTX-2.5 Pro | 912 | 932 ±13 | Aug 2026 |
| LTX-2.3 Pro | 838 | 884 ±14 | Mar 2026 |
| LTX-2.3 Fast | 832 | 831 ±14 | Mar 2026 |

— [AA Image-to-Video (Open Weights)](https://artificialanalysis.ai/video/leaderboard/image-to-video/open-weights); [AA Text-to-Video (Open Weights)](https://artificialanalysis.ai/video/leaderboard/text-to-video/open-weights)

- Caveat: the arena entries (e.g. "LTX-2.5 Pro/Fast", "MiniMax H3 768p") may be hosted-endpoint configurations of open-weight models; local quantised/distilled runs can differ. The I2V page describes the board as "with audio"; a separate search snapshot of the silent board showed MiniMax H3 first, followed by NVIDIA Cosmos3-Super-Image2Video (4-step and standard) and, on the audio board, MAGI-2 Preview — those snapshots use a different benchmark version. — [AA Image to Video leaderboard](https://artificialanalysis.ai/video/leaderboard/image-to-video)
- Historical: Wan 2.2 A14B led open-source video rankings at its release (2025). — [The Decoder](https://the-decoder.com/wan2-2-a14b-now-leads-the-rankings-for-open-source-video-models/)

MiniMax H3:
- Released with day-0 ComfyUI support on 2026-08-03 (AA lists Jul 2026); first MiniMax video model with open weights; up to 2K, up to 15 s, native stereo audio in the same pass; T2V, I2V, first/last-frame control, reference-to-video (image/video/audio references). Full precision 123.6 GB; smallest variants 42.5 GB; ships INT8 ("convrot") quantised; ComfyUI claims it can run on an RTX 3060 with dynamic VRAM offloading (no speed given). [PRIMARY/vendor] — [ComfyUI blog](https://blog.comfy.org/p/minimax-h3-day-0-support-in-comfyui); [ComfyUI docs](https://docs.comfy.org/tutorials/video/minimax/minimax-h3)
- Open checkpoints are H3-Base only (FL2VA and Ref2VA, CFG-distilled); open weights generate base 768p, not the 2K shown in API demos. A 2× RTX 5090 BF16 run peaked at 26.3 GB per GPU, took ~9.3 minutes and needed ~384 GB host RAM. [SECONDARY, cloud vendors] — [Runpod blog](https://www.runpod.io/blog/minimax-h3-the-open-weight-omni-modal-video-model-and-what-it-takes-to-run-it); [Spheron](https://www.spheron.network/blog/deploy-minimax-h3-gpu-cloud/)
- NVFP4 community quants require Blackwell GPUs (RTX 50-series). One HF user reports it works on a 5090 with 32 GB. [ANECDOTAL] — [HF MiniMax-H3-NVFP4](https://huggingface.co/lilcheaty/MiniMax-H3-NVFP4); [HF discussion](https://huggingface.co/Comfy-Org/MiniMax-H3/discussions/54)
- Licence side note: MiniMax H3 Community License, not OSI open source; local commercial use needs a MiniMax commercial licence; weights reportedly released with the US and EU excluded (a vendor blog adds UK and Korea). Verify the territory clause — Japan/Vietnam are not named in what I saw. — [NYU Shanghai RITS](https://rits.shanghai.nyu.edu/ai/minimax-ships-h3-weights-with-the-us-and-eu-excluded/); [Atlas Cloud](https://www.atlascloud.ai/blog/guides/minimax-h3-open-source-weights)

LTX-2.5 / LTX-2.3:
- LTX-2.5 released 2026-08-11 as open weights with day-0 ComfyUI templates (ComfyUI ≥ 0.32.0; gated HF repo); 22B DiT generating video + synchronised audio in one pass; Dev and Distilled (8 steps, CFG 1); T2V, I2V, first/last frame; up to 4K/50 fps, clips up to 20 s (over 10 s drops to 720p/1080p at 24/25 fps); new multi-shot generation and diffusion decoder. — [RunAIHome hardware guide (2026-08-19)](https://runaihome.com/blog/ltx-2-5-local-ai-video-hardware-guide-2026/); [ComfyUI blog](https://blog.comfy.org/p/ltx-25-day-0-support-in-comfyui); [NYU RITS](https://rits.shanghai.nyu.edu/ai/ltx-2-5-adds-native-multi-shot-video-and-a-diffusion-decoder/)
- LTX-2.5 VRAM: bf16 ≈ 42 GB; int8 ≈ 21.5 GB; measured on RTX 4090 for 5 s clips 20.03 GiB transformer / 22.67 GiB all weights; 10 s clips can stall at VAE decode on 24 GB; 35 GB+ disk incl. Gemma 4 12B text encoder; 32 GB system RAM floor. GGUF Q5_K_M recommended for 24 GB cards. — [RunAIHome](https://runaihome.com/blog/ltx-2-5-local-ai-video-hardware-guide-2026/); [HF agosh/LTX-2.5-Comfy-GGUF](https://huggingface.co/agosh/LTX-2.5-Comfy-GGUF)
- LTX-2.5 speed: RTX 5090 ≈ 25 s for a 4 s 720p clip; ≈ 3 min for an 8 s clip because it exceeds 32 GB and weight streaming engages (NVIDIA guide, as relayed); RTX 3090 ≈ 2.5 min for 5 s distilled without SageAttention [ANECDOTAL]; a community FP8 build reports ≈ 99 s per generation on RTX 4090 (variant/length unspecified) [ANECDOTAL]; the "6.8 s for a 10 s clip" headline is on 2× GB200 datacentre hardware. — [RunAIHome](https://runaihome.com/blog/ltx-2-5-local-ai-video-hardware-guide-2026/); [HF guillaume127/LTX-2.5-FP8](https://huggingface.co/guillaume127/LTX-2.5-FP8); [VentureBeat](https://venturebeat.com/technology/ltx-2-5-can-generate-a-10-second-ai-video-from-an-image-in-just-6-8-seconds-on-nvidia-superchips-and-its-open-weights)
- LTX-2.5 tiering per that guide: 32 GB comfortable (clips < ~8 s stay resident); 24 GB value tier (int8 distilled, 5 s clips); 16 GB "patience tier" (partial offload, slow); 8–12 GB proof-of-concept only. Licence: free commercial use under $10M revenue. — [RunAIHome](https://runaihome.com/blog/ltx-2-5-local-ai-video-hardware-guide-2026/)
- Qualitative comparison: Wan 2.2 gives better photorealistic humans (faces, skin, hair); HunyuanVideo better physics-heavy motion; both silent; community comparisons put LTX at 3–4× the generation speed of Wan 2.2 / HunyuanVideo. [SECONDARY] — [RunAIHome](https://runaihome.com/blog/ltx-2-5-local-ai-video-hardware-guide-2026/)
- LTX-2.3 (Mar 2026): ~16 GB FP8 at 720p; ~10 GB Q4 GGUF at 960×544; 4K fp16 ~44 GB. — [InsiderLLM (updated 2026-11-26)](https://insiderllm.com/guides/local-ai-video-generation/)

Wan 2.2 and others:
- Wan 2.2 14B (A14B MoE): 480p/720p, 16 fps native, ~5 s; FP16 with T5 on GPU 50 GB+; GGUF Q5 ~11–16 GB; Q3/Q4 + T5 offload ~6–8 GB at 480p with noticeable quality loss. TI2V-5B: 720p/24 fps, ~8 GB. Wan 2.5/2.6 are closed/API-only; Wan 2.7 is not on Hugging Face with clear licence terms — Wan 2.2 is the "open, downloadable ceiling" of the Wan line. [SECONDARY; article has internal inconsistencies on FP16-on-24 GB] — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- Time per ~5 s clip on RTX 4090: Wan 2.2 14B ≈ 4–8 min (no distillation); Wan 2.2 TI2V-5B ≈ 2–4 min; HunyuanVideo 1.5 distilled 720p ≈ 75 s, standard 3–12 min; CogVideoX 5B ≈ 15 min. RTX 3090 ≈ 40–50% slower. RTX 3060 12 GB: Wan 14B Q5 480p ≈ 10–15 min. — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- Wan 2.2 I2V 14B with LightX2V 4-step distillation on RTX 5090 (vendor card; requires RTX 50-series/Blackwell build): ≈ 10.7 s at 480p and 26.7 s at 720p end-to-end, vs ≈ 787 s / 2685 s for the standard 40-step model. [PRIMARY/vendor] — [HF lightx2v/LightWan2.2-A14B](https://huggingface.co/lightx2v/LightWan2.2-A14B)
- Community guide: Lightning-style optimisations cut a 480p 5 s Wan 2.2 clip on RTX 4090 to roughly 1–3 min; 12 GB minimum with block swap, 24 GB recommended. [SECONDARY] — [aiidelist](https://aiidelist.com/blog/how-to-make-wan-2-2-video-generation-faster.md)
- HunyuanVideo 1.5: 8.3B, 720p up to 121 frames, ~24 GB standard / ~14 GB with offloading, "best faces", no native audio. — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- VBench: Wan 2.2 cited with the highest verified open-source VBench quality score (~84.7%) in one roundup. [SECONDARY, unverified] — search summary of [aimagicx comparison](https://www.aimagicx.com/blog/open-source-ai-video-models-comparison-2026)

Upscaling / interpolation:
- SeedVR2 (ByteDance Seed) is a one-step diffusion video/image restoration model with official ComfyUI support; VRAM scales with input size; block swap trades speed for VRAM; GGUF builds recommended under 12 GB; a community note says even the 3B model needs ~18 GB and larger batches > 24 GB. — [ComfyUI docs SeedVR2](https://docs.comfy.org/tutorials/utility/seedvr2); [numz/ComfyUI-SeedVR2_VideoUpscaler](https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler)

### Inferences
- Quality ranking without licence filter (arena + qualitative): 1) MiniMax H3 family (H3 768p ≈ Hyperflow H3 > Pika H3 Flex); 2) LTX-2.5 (Fast ≈ Pro); 3) LTX-2.3; then Wan 2.2 14B / HunyuanVideo 1.5 (not visible in the truncated AA table; placed below LTX-2.5 on recency and because newer boards are 1080p-with-audio, but Wan 2.2 is still reported better for realistic humans).
- Elo gap to win-rate (my calculation): MiniMax H3 vs LTX-2.5 on I2V = +221 Elo ≈ 78% preference; LTX-2.5 vs LTX-2.3 ≈ +76 ≈ 61%. The quality gain of H3 over the previous licence-safe pick (Wan 2.2) cannot be quantified from the data retrieved, but is at least as large as H3-over-LTX-2.5 if Wan 2.2 sits below LTX-2.5.
- Per VRAM tier (I2V for 5 s scene clips):
  - **12 GB**: Wan 2.2 14B I2V GGUF Q4/Q5 + Lightning 4-step at 480p (minutes per clip), or LTX-2.3 Q4 GGUF for speed/audio. H3 is "possible" per ComfyUI but with no usable speed evidence. For a 40-scene video, Ken Burns/parallax on stills is the realistic default with AI video only on hero shots.
  - **16 GB**: Wan 2.2 14B GGUF Q6/Q8 + Lightning; LTX-2.3 FP8 720p; LTX-2.5 only with slow partial offload.
  - **24 GB**: LTX-2.5 distilled int8 / GGUF Q5_K_M for 5 s clips (~1.5–2.5 min on 3090/4090 by anecdote) — best measured arena quality that fits; Wan 2.2 14B + Lightning when realistic human faces matter.
  - **32 GB (5090)**: LTX-2.5 (≈ 25 s for 4 s 720p) for throughput; MiniMax H3 INT8/NVFP4 as the top-quality option for hero shots, expect minutes per clip and heavy system-RAM needs.
- Throughput reality: at 1–3 min per 5 s clip, 40 fully animated scenes ≈ 1–2 hours per video on a 24 GB card before retries; I2V failure/retry rates are undocumented, so budget 1.5–2×.
- Wan natively outputs 16 fps, so frame interpolation (e.g. RIFE to 32 fps) is a standard post-step; LTX outputs 24/25/50 fps and does not need it.

### Gaps
- Wan 2.2 14B, HunyuanVideo 1.5, FramePack, Kandinsky 5/6, Cosmos3, MAGI-2 positions on the current AA open-weights v2.1 boards were not visible (table truncated) — relative Elo vs LTX-2.5/H3 unknown.
- No evidence retrieved on Wan 2.2 VACE / Wan-Animate quality, FramePack, or Kandinsky 5/6 in this session; no I2V reliability (success-rate) statistics for any model.
- No RIFE/GIMM-VFI timings, no SeedVR2 per-clip timings, and nothing on depth-parallax tools (DepthFlow, Depth Anything-based 2.5D) was found — the Ken Burns/parallax alternative is therefore unsourced here.
- MiniMax H3 speed on a single 24 GB or 32 GB card is not documented by any source read; only a 2×5090 BF16 run (9.3 min) and unquantified "runs on a 3060" claims.
- "LTX-2.5 Pro/Fast" arena names vs local Dev/Distilled checkpoints mapping is unconfirmed.

## 6. Automated quality gates (vision-LLM scoring, aesthetic predictors, artefact detection, retries)

### Takeaway
Published practice supports a cascade: cheap automatic metrics first, then a VLM judge returning structured multi-criterion scores with a weakest-link pass rule, then optional human review; research also shows LLM judges are still worse than humans at judging anatomy, so hands/limbs need a dedicated check or stricter prompts. I found no source specific to Claude-as-judge for image pipelines or to hand-artefact detectors.

### Cited Findings
- A 2026 survey recommends chaining cheap automated metrics for coarse filtering, VLM scoring for semantic checks, and optional human review; it also notes aggressive over-generation with strict selection maximises quality at higher compute cost. — [arXiv 2604.28185, Visual Generation in the New Era](https://arxiv.org/pdf/2604.28185)
- A benchmark pipeline scores each image on four orthogonal dimensions (incl. foreground clarity, realism, scene integrity) on a 1–5 scale with a weakest-link criterion (one failing dimension fails the image), then a second stage checks compliance with a small VLM constrained by a per-image whitelist of expected tokens. — [arXiv 2606.31711, Arena-T2I Hard (dependency-aware checklist)](https://arxiv.org/pdf/2606.31711)
- A cost study models AutoQA → ManualQA (manual review only sees images passing the automatic stage); its best setup (zero-shot VLM + AutoML) reportedly cut financial cost by ~51.6%. — [arXiv 2510.16179](https://arxiv.org/html/2510.16179v1)
- A study of multimodal LLMs as image judges found humans still outperform LLMs at judging anatomy validity. — [AAAI paper](https://ojs.aaai.org/index.php/AAAI/article/view/39666/43627)
- AutoRater (WACV 2026 workshop) combines specialist aesthetic/detail models with a general VLM judge via in-context learning and reports 2–8% better alignment with human preference. — [WACVW 2026 paper](https://openaccess.thecvf.com/content/WACV2026W/WVAQ/papers/V._Vision_Language_Models_Learn_to_Assess_Images_with_Specialists_WACVW_2026_paper.pdf)
- A structured judge format (JSON with score, pass/fail flag and list of issues) is used in recent work — the natural key for a retry loop. — [arXiv 2607.29679](https://arxiv.org/pdf/2607.29679)
- A worked blog example of VLM-guided generation loops exists. [SECONDARY] — [Nipun Batra, VLM-Guided Image Generation (2026-01-03)](https://nipunbatra.github.io/blog/posts/2026-01-03-vlm-image-generation.html)

### Inferences
- Suggested gate for this pipeline (synthesis, not a sourced recipe): per image, send scene description + character sheet + candidate to the vision LLM and request JSON `{adherence 1-5, character_match 1-5, anatomy 1-5 (count fingers/limbs explicitly), artefacts/unwanted_text 1-5, composition/negative_space 1-5, issues[], pass}`; pass only if the minimum dimension ≥ 4 (weakest-link). Use a dependency-style checklist derived from the scene description (objects, counts, setting, emotion) rather than a single holistic score.
- Retry policy: generate 2–4 seeds per scene up front (over-generation is cheap with 4–9 s/image models), pick the best passing candidate; on failure feed `issues[]` back into prompt revision, max ~3 rounds, then fall back to an edit/inpaint pass or flag for human review.
- Because VLM judges are weak on anatomy, prefer compositions that hide hands for bulk scenes, and add a specialist check (hand/pose detector or a second targeted "zoom on hands" VLM call on crops) for hero shots and thumbnails.
- For thumbnails add deterministic checks: render at 320×180 and have the VLM read the text back (OCR-style) and compare with the intended string; this also catches clipped Vietnamese diacritics.
- For video clips, judge 3–5 sampled frames (first/middle/last) for identity drift and morphing, plus a first-frame-vs-source similarity check for I2V.

### Gaps
- No source on LAION-aesthetic / HPSv2 / ImageReward / PickScore behaviour in retry loops, and none on hand-artefact detectors, was retrieved; thresholds above are untested suggestions.
- No published data on Claude specifically as an image-quality judge (agreement with humans, cost per image) was found in this session.
- No community write-ups (Reddit/ComfyUI) of end-to-end retry strategies were retrieved.
