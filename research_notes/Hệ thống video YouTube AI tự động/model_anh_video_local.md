# Local (self-hosted) AI models for images, image-to-video/animation and thumbnails — state as of 27 Nov 2026

Reader notes on evidence quality (applies to every section):
- Almost all 2026 figures below come from secondary comparison articles dated Aug–Nov 2026 (VDF AI, Botmonster, InsiderLLM, RunAIHome). VDF AI states it checked model cards and licence files on its publication dates (14 Oct 2026 and 4 Nov 2026). I did NOT open the Hugging Face model cards or LICENSE files myself in this session. Before monetizing, re-check the licence file of the exact checkpoint used.
- Models released after mid-2026 (Qwen-Image-2.1, "FLUX 3 Image Klein", MiniMax H3 / H3-Image, LTX-2.5, Kandinsky 6.0, Krea 2, Ideogram 4 open weights, ERNIE-Image, HiDream-O1) are known to me only through these articles. Qwen-Image-2.1 and MiniMax H3 appear in two independent articles; "FLUX 3 Image Klein" appears in only one (Botmonster) and is absent from the VDF AI list dated a month earlier — treat as lower confidence.
- Speed numbers are from different testers, settings and software, so they are not directly comparable.

## 1. Best local text-to-image models (VRAM, speed, license, text rendering)

### Takeaway
For monetized YouTube output, the safe commercial set is Z-Image-Turbo (Apache 2.0, 6B, runs on 6–16 GB, ~2.3 s/image on a 4090), FLUX.2 [klein] 4B (Apache 2.0, ~1 s on a 4090), Qwen-Image / Qwen-Image-2512 (Apache 2.0, 20B, best open text rendering but needs 24 GB FP8 or a Q4 GGUF at ~13 GB), FLUX.1 schnell and SDXL. FLUX.1 dev, FLUX.1 Kontext dev, FLUX.2 dev, FLUX.2 klein 9B, Qwen-Image-2.1 and Ideogram 4 are non-commercial without a paid licence; SD 3.5 and Krea 2 are free only under $1M annual revenue.

### Cited Findings

Licences (commercial use)
- Commercial use allowed (Apache 2.0 or MIT): Z-Image and Z-Image-Turbo, FLUX.2 [klein] 4B, Qwen-Image-2512, ERNIE-Image, LongCat-Image, HiDream-O1-Image, GLM-Image — [VDF AI, 14 Oct 2026](https://vdf.ai/blog/best-local-image-generation-models/)
- NON-COMMERCIAL: Qwen-Image-2.1 and Turbo (Qwen Research License), FLUX.2 [dev], FLUX.2 [klein] 9B (FLUX Non-Commercial License), Ideogram 4 (Ideogram 4 Non-Commercial). Black Forest Labs and Qwen offer separate commercial terms — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- Revenue-capped: Stable Diffusion 3.5 (Stability AI Community License) and Krea 2 are free below $1M annual revenue — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- HunyuanImage-3.0's licence does not apply in the EU, UK or South Korea, and it needs at least three 80 GB GPUs (not practical locally) — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- SDXL: CreativeML Open RAIL++-M, commercial output allowed with standard restrictions; FLUX.1 schnell: Apache 2.0; FLUX.1 dev: BFL non-commercial, "No without a BFL license"; the article notes FLUX.1 dev licence wording is contradictory (BFL claims no ownership of outputs yet bars commercial/production use; BFL's FAQ says paid products or client work need a commercial licence) — [Botmonster, 16 Nov 2026](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- FLUX.1 Kontext [dev]: weights under the FLUX.1 dev non-commercial licence; quantized GGUF and Nunchaku builds carry the same restrictions. Whether outputs may be used commercially is disputed (a Hugging Face discussion says the v1.1 licence dropped an earlier explicit output line) — [QuantStack GGUF card](https://huggingface.co/QuantStack/FLUX.1-Kontext-dev-GGUF); [Nunchaku Kontext card](https://huggingface.co/mit-han-lab/nunchaku-flux.1-kontext-dev); [HF discussion](https://huggingface.co/black-forest-labs/FLUX.1-Kontext-dev/discussions/6)
- "FLUX 3 Image Klein" (Oct 2026, 5.6B): "FLUX Kommunity License", free under $5M annual revenue (single-source claim) — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- MiniMax H3-Image (Nov 2026): community licence excludes US, EU, UK, South Korea; authorization needed above $1M revenue; ~135 GB weights, not practical on consumer cards — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)

Model facts (release, size, memory)
- Z-Image-Turbo (Alibaba Tongyi Lab, Nov 2025, 6B): fits 16 GB consumer GPUs per its card — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- Z-Image-Turbo file sizes: BF16 12.3 GB (16 GB card), FP8 6.15 GB (8 GB card), GGUF Q8_0 7.22 GB, Q5_K_M 5.52 GB, Q4_K_M 4.98 GB (6 GB card), Q3_K_M 4.12 GB (quality floor); text encoder (Qwen3-4B) and VAE are extra files; CFG locked at 1.0, no negative prompts — [RunAIHome, 26 Aug 2026](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)
- FLUX.2 [klein] 4B (BFL, Jan 2026): about 13 GB, RTX 3090/4070 and up; FP8 recommended for 8 GB — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/); FP8 is ~7 GB on disk, VRAM floor ~8 GB — [RunAIHome](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)
- FLUX.2 [klein] 9B (Jan 2026): 9.43 GB FP8, non-commercial — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- FLUX.2 [dev] (Nov 2025, 32B): 35.46 GB FP8 ComfyUI build — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/); 18–24 GB quantized, 16 GB possible with Q3 GGUF (tight), 19–20 GB for a usable quant — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/); [RunAIHome](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)
- Qwen-Image-2512 (Dec 2025, 20B, Apache 2.0): 40.86 GB BF16, 20.43 GB FP8; recommended from 32 GB (FP8) — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- Qwen-Image (Aug 2025, 20B): ~13 GB with Q4 GGUF, 24 GB FP8 (20.4 GB file), Q2_K 7.1 GB; 20–50 steps or 4–8 with Lightning LoRA; can run in as little as 4 GB via DiffSynth-Studio layer-by-layer offload — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- Qwen-Image-2.1 and Turbo (Sep/Oct 2026, 7B + 8B text encoder): 14.23 GB + 17.53 GB encoder BF16; INT8 7.26 GB + 6.31 GB; non-commercial — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- HiDream-O1-Image (May 2026, 8B, MIT): 16.37 GB BF16, 8.07 GB FP8 — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- ERNIE-Image and Turbo (Baidu, Apr 2026, 8B, Apache 2.0): runs on 24 GB; GLM-Image (Z.ai, Jan 2026, 9B + 7B decoder, MIT): ~23 GB with CPU offloading, designed for text-heavy images; LongCat-Image (Meituan, Dec 2025, 6B, Apache 2.0): ~17 GB with offloading — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- SD 3.5 Large / Medium (Oct 2024, 8.1B / 2.5B): Medium needs 9.9 GB excluding text encoders — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- SDXL: 5.14 GB FP16 UNet — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/); 6–8 GB minimum, 12 GB comfortable in ComfyUI — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- FLUX.1 dev (12B): 7 GB GGUF, 12–16 GB FP8, 24–33 GB FP16; 20–28 steps; FLUX.1 schnell 4 steps — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- FLUX.1 Kontext dev: FP8 runs in 12 GB VRAM, NF4 squeezes to 7 GB; Nunchaku ships INT4 (pre-50-series) and NVFP4 variants — [dev.to guide](https://dev.to/jovan_chan_9500711396d4e6/flux1-kontext-dev-for-local-ai-in-2026-image-editing-on-consumer-gpus-without-the-api-bills-3nd3); [Nunchaku card](https://huggingface.co/mit-han-lab/nunchaku-flux.1-kontext-dev)
- "FLUX 3 Image Klein" (single source): 5.6B, 8 GB INT8, 16 steps, 1 MP in ~4 s on RTX 5090 and under 9 s on RTX 4070 — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- Quantization: FP8 nearly lossless; GGUF Q4 saves most VRAM but softens fine detail and can hurt text rendering; NVFP4 aims to keep more quality on recent GPUs — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)

Speed (1024x1024 unless stated)
- Z-Image-Turbo, 8 steps: RTX 4090 BF16 ~2.3 s (up to ~3.4 s in other tests); RTX 3060 12GB FP8/offload ~18 s; RTX 4060 8GB FP8 ~15–20 s — [RunAIHome](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)
- One user reported 7.2 s per 1024x1024 image with Z-Image-Turbo at 9 steps on their setup — [NVIDIA developer forum](https://forums.developer.nvidia.com/t/image-diffusion-speeds/369095)
- FLUX.2 klein 4B: ~1 s on RTX 4090; FLUX.2 dev Q8 GGUF 20 steps: 15–17 s on RTX 4090; FLUX.1 dev 20+ steps: ~15 s on RTX 4090 — [RunAIHome](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)
- SDXL on RTX 4090: ~6 s for 20 steps base; Lightning 4 steps ~0.5 s; Turbo 1 step ~0.3 s — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- RTX 5090 estimated ~30% faster than RTX 4090 in a general diffusion-speed thread — [NVIDIA developer forum](https://forums.developer.nvidia.com/t/image-diffusion-speeds/369095)
- Qwen-Image-Edit at 1K in ComfyUI on RTX 4090: vendor (QuantFunc) claims reduction from 9.6 s to 1.6 s with its build; steps/variant not stated — [QuantFunc](https://huggingface.co/QuantFunc/Qwen-Image-Edit-Series/blob/main/README.md)

Quality ranking
- Artificial Analysis open-weights Elo (FLUX.2 dev = 1000 anchor), as reported: MiniMax H3-Image 1066, Qwen-Image-2.1 1047, FLUX 3 Image Klein 1041, FLUX.2 dev 1000, Z-Image Turbo 937, FLUX.2 klein 9B 931, Qwen-Image 908, FLUX.2 klein 4B 840, FLUX.1 dev 816, FLUX.1 schnell 743; SDXL not on the board — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- FLUX leads literal prompt adherence (counting, spatial relations, attribute binding); SDXL has the deepest LoRA/ControlNet ecosystem (5,000+ LoRAs on Civitai) — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- Community portrait-realism scoring: FLUX.2 klein 9B 4.2 vs Z-Image-Turbo 4.0 out of 5; FLUX.2 klein 4B is fastest but weaker in fine detail — [RunAIHome](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)

Text rendering
- Qwen-Image: excellent, multilingual (English and CJK); Z-Image Turbo: built for bilingual English + Chinese; FLUX.1 dev: fair-to-good for short text; SDXL: poor, garbles beyond a word or two — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- FLUX.2 klein 4B handles short English strings — [RunAIHome](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)
- Z-Image paper claims strong photorealism and bilingual (Chinese/English) text rendering — [arXiv 2511.22699](https://arxiv.org/html/2511.22699v2)
- Vietnamese: an invideo.io comparison says Polish, Turkish and Vietnamese diacritics "get dropped or duplicated" by image models (anecdotal, no test details, model not named) — [invideo](https://invideo.io/blog/best-ai-model-text-in-images/)

### Inferences
- Recommended default for this pipeline (commercial, bulk scene images): Z-Image-Turbo (quality/speed/licence balance, 6–16 GB) or FLUX.2 klein 4B (fastest, Apache 2.0). Use Qwen-Image / Qwen-Image-2512 (Apache 2.0) only where in-image text matters and VRAM allows (24 GB FP8 or Q4 GGUF at ~13 GB, with reduced text fidelity at Q4).
- Avoid FLUX.1 dev, Kontext dev, FLUX.2 dev, klein 9B, Qwen-Image-2.1 for a monetized channel unless a commercial licence is purchased; much community content (LoRAs, workflows) is built on these, so the licence trap is easy to fall into.
- No open model is documented as reliably rendering Vietnamese tone marks (ệ, ự, ậ, ữ…); the models' text training is positioned around English and Chinese. Vietnamese thumbnail/scene text should be composited programmatically (see section 5), not generated.
- SDXL/Illustrious remains the lowest-VRAM option with the largest LoRA library, but with poor text and lower prompt adherence; useful for stylized (anime/illustration) channels on 8–12 GB.

### Gaps
- Illustrious (SDXL anime fine-tune): no source retrieved on its licence or benchmarks in this session; its licence must be checked on the model card (each Illustrious version has had different terms).
- HiDream-I1 (2025) was not covered by the sources; only HiDream-O1-Image (May 2026, MIT) was.
- No consistent benchmark for RTX 3090, 4070 and 5090 across these models was found; RTX 3090 and 5090 Z-Image numbers exist in a Reddit thread (r/StableDiffusion "Z-Image-Turbo - GPU Benchmark (RTX 5090, RTX Pro 6000, RTX 3090 (Ti))") that I could not read.
- Qwen-Image full-step timings per GPU and Nunchaku Qwen timings: not found (Nunchaku 2511 Lightning pages say "metrics pending").
- No controlled test of Vietnamese diacritics on Qwen-Image, Z-Image or FLUX.2 was found. Must be tested locally.
- Existence and licence of "FLUX 3 Image Klein" not confirmed from a primary source.

## 2. Local image-to-video / text-to-video models, and practicality versus Ken Burns / parallax

### Takeaway
Wan 2.2 (Apache 2.0) is the default commercial-safe local video model: the 5B variant runs on 8 GB and takes about 2–4 minutes per 5-second 720p clip on an RTX 4090, the 14B variant 4–8 minutes. At those rates a fully generated 8–15 minute video costs many GPU-hours, so still images animated with Ken Burns or depth parallax (DepthFlow), with AI video reserved for a handful of hero shots, is the practical design.

### Cited Findings

Models, licences
- Wan 2.2 T2V/I2V A14B (Alibaba, Jul 2025; 27B MoE, 14B active per step) and Wan 2.2 TI2V-5B: Apache 2.0, commercial use allowed; the README says authors claim no rights over generated content. No sound — [VDF AI, 4 Nov 2026](https://vdf.ai/blog/best-local-video-generation-models/)
- Wan 2.5 and later have no published weights; Wan 3.0 is API-only in ComfyUI — [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/); Wan 2.5/2.6/2.7 are hosted-only — [InsiderLLM, updated 26 Nov 2026](https://insiderllm.com/guides/local-ai-video-generation/)
- Wan-Animate-2 (7 Aug 2026, Apache 2.0): animates a character image using a driving video's motion — [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/)
- LTX-2 open-sourced Jan 2026; LTX-2.3 (Mar 2026): up to 4K, 5–10 s clips, native synchronized audio (dialogue, ambience, lip-sync) in one pass; Lightricks community licence free under $10M revenue — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- LTX-2.5 (weights 11 Aug 2026, 22B, sound): LTX-2.x Community License (amended 29 Oct 2026), free below $10M annual revenue; watermarking/provenance features must stay intact; Lightricks states 32 GB+ NVIDIA GPU — [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/)
- HunyuanVideo 1.5 (Tencent, Nov 2025, 8.3B): Tencent Hunyuan Community License; does not apply in EU, UK, South Korea; >100M MAU needs separate licence — [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/)
- MiniMax H3 (weights 3 Aug 2026, 33B / 20B pruned, 32 kHz stereo audio, 4–15 s clips): licence excludes US, EU, UK, South Korea; written authorisation above $20M revenue — [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/)
- Kandinsky 6.0 Lite (Sep 2026, 3B, sound, MIT, transformer 7.48 GB) and Pro (29B, MIT); LongCat-Video (Oct 2025, 13.6B, MIT, 720p 30 fps); MAGI-2-preview (Apache 2.0, needs eight Hopper GPUs) — [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/)
- Mochi 1 (Genmo): Apache 2.0, 848x480, ~5.4 s — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- CogVideoX 2B/5B: 720x480 at 8 fps, 6 s; CogVideoX 1.5 up to 1360x768 — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- FramePack (lllyasviel): an architecture on top of HunyuanVideo (13B), minimum RTX 30/40/50 GPU with 6 GB VRAM — [Tom's Hardware](https://www.tomshardware.com/tech-industry/artificial-intelligence/framepack-can-generate-ai-videos-locally-with-just-6gb-of-vram); [review](https://chatforest.com/reviews/framepack-lllyasviel-long-video-generation-consumer-gpu/)

VRAM
- Wan 2.2 TI2V-5B: ~8 GB; GGUF Q3/Q4 + T5 offload ~6–8 GB. Wan 2.2 14B: full FP16 with T5 resident 50 GB+; GGUF Q5 ~11–16 GB — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- Wan 2.2 A14B FP8 experts are 14.29 GB each (two experts), umT5-XXL encoder 6.74 GB FP8; estimated to fit 16 GB with offloading and 24 GB in FP8 — [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/)
- LTX-2.3: FP8 720p ~16 GB; Q4 GGUF at 960x544 ~10 GB; 4K fp16 ~44 GB — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- HunyuanVideo 1.5: ~24 GB standard, ~14 GB with offloading; Tencent says as little as 6 GB in WanGP — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/); [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/)
- CogVideoX 2B ~12 GB (8 GB with offload); 5B ~16–18 GB (12 GB with offload) — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- WanGP runs select models in 4 GB VRAM; MiniMax H3 can produce 15 s of 480p in 5–6 GB per the WanGP author — [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/)

Time per ~5 s clip
- RTX 4090: Wan 2.2 TI2V-5B ~2–4 min; Wan 2.2 14B ~4–8 min; Wan 2.1 14B 720p ~4–8 min; Wan 2.1 1.3B 480p ~4 min; HunyuanVideo 1.5 distilled 720p ~75 s, standard 3–12 min; CogVideoX 5B ~15 min; LTX-Video 2B (old) 768x512 4–11 s — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- RTX 3090: add 40–50% to 4090 times. RTX 3060 12GB: GGUF only; Wan 14B Q5 at 480p ~10–15 min per clip — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- Official: Wan 2.2 TI2V-5B 5 s 720p in under 9 minutes on one consumer GPU; HunyuanVideo 1.5 step-distilled I2V 480p within 75 s on one RTX 4090; MiniMax H3 5 s at 1344x768/50 steps took 559.67 s on two RTX 5090s. No published per-GPU timings for LTX-2.5 — [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/)
- FramePack on RTX 4090: 1.5 s/frame with TeaCache, 2.5 s/frame without (laptop GPUs 4–8x slower) — [HF blog](https://huggingface.co/blog/Dzkaka/framepack); other sources say ~10 min per 5 s video on a 4090 — [stable-diffusion-art](https://stable-diffusion-art.com/?p=17978)

Still-image animation alternative
- DepthFlow (BrokenSource): open-source parallax shader turning a single image into a 2.5D video using an estimated depth map (DepthAnything); exports H264/HEVC/AV1 (+NVENC) at any resolution/framerate; supports seamless loops; Python scripting for mass production; README cites rendering 8k50 on an RTX 3060; licence AGPL-3.0 — [DepthFlow GitHub mirror](https://github.imc.re/BrokenSource/DepthFlow); [PyPI](https://pypi.org/project/depthflow/0.5.0); [ecosyste.ms listing](https://awesome.ecosyste.ms/projects/github.com%2Fbrokensource%2Fdepthflow)

### Inferences
- Arithmetic from the cited times: a 10-minute video = 120 five-second clips. On an RTX 4090 with Wan 2.2 5B (2–4 min/clip) that is 4–8 GPU-hours; with Wan 2.2 14B (4–8 min) 8–16 hours; on an RTX 3060 12GB with Wan 14B Q5 480p (10–15 min) 20–30 hours — before rejects/retries. HunyuanVideo 1.5 distilled (~75 s) would be ~2.5 hours on a 4090 but its licence excludes EU/UK/South Korea (Vietnam is not excluded per the cited territories; verify).
- By contrast, 120 stills at 2.3–18 s each take 5–36 minutes, and DepthFlow/Ken Burns rendering is near real-time on a mid-range GPU. Full AI video for 8–15 minute videos is therefore impractical on one consumer GPU for daily publishing; the practical mix is stills + Ken Burns/parallax for roughly 90%+ of runtime, with 3–10 I2V hero clips (Wan 2.2 I2V from the same stills, which also preserves style consistency).
- For commercial safety and Vietnam-based use: Wan 2.2 (Apache 2.0) first; LTX-2.x acceptable under the $10M revenue cap but LTX-2.5 needs 32 GB (RTX 5090 class); Kandinsky 6.0 Lite (MIT, 3B, with sound) is a possible low-VRAM alternative but has no cited timings.
- DepthFlow's AGPL-3.0 applies to the software (matters if you distribute or host modified code); using it internally to render videos should not affect video ownership, but this is not legal advice.

### Gaps
- FramePack licence: one secondary review says Apache 2.0; not verified on the GitHub repo. Note FramePack builds on HunyuanVideo weights, whose own licence may also apply.
- CogVideoX licence not captured (historically the 2B was Apache 2.0 and the 5B under a custom CogVideoX licence — from my memory, unverified in this session).
- No quality ranking of video models from an independent arena was retrieved; VDF AI explicitly does not rank visual quality.
- Sources conflict on the newest LTX: InsiderLLM centres on LTX-2.3 (Mar 2026), VDF AI lists LTX-2.5 (Aug 2026); both may be right at their writing dates.
- No timing data for Wan 2.2 with Lightning/lightx2v 4-step LoRAs (widely used to cut times several-fold) was retrieved.
- No documented comparison of viewer retention for parallax-stills versus AI video was found.

## 3. Character and style consistency across dozens of scenes

### Takeaway
The 2026 mainstream local approach is reference-based editing rather than per-character LoRA training: generate one canonical character sheet, then use Qwen-Image-Edit-2511 (multi-reference, supports LoRA and 4-step Lightning) or FLUX Kontext to place that character in each scene; LoRAs remain the fallback for a fixed recurring character or a fixed art style.

### Cited Findings
- Qwen-Image-Edit-2511: official ComfyUI tutorial describes improved character consistency, multi-person editing and built-in LoRA support; the template uses the diffusion model, Qwen 2.5-VL text encoder, VAE and an optional 4-step Lightning LoRA, and pairs with a multiple-angles LoRA to re-shoot one input image from other angles — [ComfyUI docs](https://docs.comfy.org/tutorials/image/qwen/qwen-image-edit-2511)
- Lightx2v publishes a 4-step distilled Lightning LoRA for Qwen-Image-Edit-2511, plus an FP8 fused variant for low-memory use; community GGUF builds of 2511 exist in 4/5/6/8-bit — [lightx2v](https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning); [GGUF](https://huggingface.co/Daex032/Qwen-Image-Edit-2511-GGUF)
- Community workflows use 1, 2 or 3 reference images (the triple-reference one labelled for maximum consistency) — [wizdroid workflows](https://huggingface.co/wizdroid/comfyui-workflows)
- A three-reference setup (face close-up, front body, back body) produced artifacts at true CFG but was fine with Lightning; results depend on reference content — [HF forum](https://discuss.huggingface.co/t/multi-image-edit-3-refs-artifacts-at-true-cfg-fine-on-lightning-reference-content-dependent/175726)
- A guide shows one reference kept consistent across six scenes using Qwen Image Edit 2511 without a LoRA — [Earngenix](https://www.earngenix.com/tutorials/character-consistency-comfyui)
- "Consistent Character Creator 3.8" workflow uses Qwen-Image-Edit-2511 GGUF + Lightning LoRA with the TextEncodeQwenImageEditPlus node — [RunComfy](https://www.runcomfy.com/comfyui-workflows/consistent-character-creator-3-8-in-comfyui-hyperrealistic-consistent-ai-characters)
- Multiple-angle consistent character with a Qwen Edit LoRA — [stable-diffusion-art](https://stable-diffusion-art.com/qwen-image-edit-multiple-angle-lora/)
- BFL's guide covers placing a character from a reference image into a different setting while preserving appearance and style with FLUX Kontext — [BFL docs](https://docs.bfl.ai/guides/usecases_editing_character_consistency)
- A developer write-up argues reference conditioning (Kontext-style) beat per-character LoRA training for comic generation — [dev.to](https://dev.to/qcrao/character-consistency-in-ai-comics-3-tricks-that-beat-lora-training-for-me-3ad7)
- Qwen-Image-2.1 edits with up to 10 reference images and outputs RGBA (non-commercial); H3-Image accepts up to 16 references — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- SDXL: character LoRAs plus ControlNet (5+ types incl. union) for pose control; LoRA training for newer models via Diffusers and Ostris AI Toolkit — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)

### Inferences
- Suggested recipe (synthesis, not from one source): (1) per channel/series, fix a style block (medium, palette, lighting, lens) appended verbatim to every prompt, and a fixed sampler/steps/model version; (2) per character, generate a reference sheet (face close-up, full body front, optionally back) once and store it; (3) per scene, run Qwen-Image-Edit-2511 + Lightning with the reference images and the scene prompt; (4) if a character recurs across many videos, train a LoRA (Z-Image / Qwen-Image / SDXL) from 20–40 curated outputs; (5) automated QC with a face-embedding similarity check and regenerate on failure.
- Licensing matters here too: Qwen-Image-Edit lineage is reported as Apache 2.0 for the base Qwen-Image family, while FLUX Kontext dev is non-commercial; prefer Qwen-Image-Edit-2511 for monetized output. The licence of Qwen-Image-Edit-2511 itself was not captured from a primary source — verify.
- Fixed seeds alone do not give character consistency across different prompts; they only help reproducibility.
- Many faceless-channel formats avoid the problem by using no recurring character (documentary/illustrative stills), needing only style consistency, which a prompt template or a style LoRA solves.

### Gaps
- IP-Adapter / PuLID / InstantID availability for Z-Image, FLUX.2 klein and Qwen was not researched; no source retrieved.
- FLUX.2 klein's own multi-reference editing capability (it is reported by some as an edit-capable model) was not confirmed by the sources read.
- No VRAM or seconds-per-image benchmark for Qwen-Image-Edit-2511 on 12 GB / 3090 was found.
- No quantitative consistency comparison (LoRA vs reference-edit) was found; evidence is anecdotal.

## 4. Automation: ComfyUI API, queueing, headless, alternatives

### Takeaway
ComfyUI is the standard headless backend: export a workflow in API format, patch node inputs (prompt, seed, size, reference image) in Python, POST to /prompt, wait on the /ws WebSocket, then fetch files via /history and /view. Diffusers pipelines (ZImagePipeline, Flux2KleinPipeline) are the pure-Python alternative.

### Cited Findings
- ComfyUI server endpoints: POST /prompt (submit workflow), GET /history/{prompt_id} (results incl. output filenames), GET /view?filename=&subfolder=&type= (download), WS /ws?clientId= (status messages and binary previews) — [ComfyUI docs](https://docs.comfy.org/development/comfyui-server/api-examples.md)
- Recommended flow: open WebSocket with a client_id, POST workflow, read messages until an "executing" message with matching prompt_id and node = null (execution done), then GET /history and /view; described as the best balance of simplicity and reliability — [ComfyUI docs](https://docs.comfy.org/development/comfyui-server/api-examples.md)
- Payload shape: {"prompt": {node_id: {"class_type": ..., "inputs": {...}}}, "client_id": uuid, "prompt_id": uuid}; fire-and-forget (prompt only) also possible; official examples use Python stdlib + websocket-client — [ComfyUI docs](https://docs.comfy.org/development/comfyui-server/api-examples.md)
- API-format JSON is obtained via File → Export (API) in the ComfyUI UI; the default port is 8188 — [dev.to tutorial](https://dev.to/shawn95618/how-to-use-comfyui-api-with-python-a-complete-guide-4b97); [ComfyUI docs](https://docs.comfy.org/development/comfyui-server/api-examples.md)
- Wrappers: SaladTechnologies/comfyui-api supports the full /prompt API, stateless execution and forwarding WebSocket events to a webhook — [GitHub](https://github.com/SaladTechnologies/comfyui-api)
- ComfyUI 0.44.0 (4 Nov 2026) ships templates for Wan 2.2, Wan Animate 2, LTX-2.5, MiniMax H3, HunyuanVideo 1.5; ComfyUI is GPL-3.0, with no official Docker image — [VDF AI video](https://vdf.ai/blog/best-local-video-generation-models/); [VDF AI image](https://vdf.ai/blog/best-local-image-generation-models/)
- Diffusers: pipelines such as ZImagePipeline and Flux2KleinPipeline; several new models need Diffusers from source; Diffusers 0.40.0 (20 Aug 2026) added LTX-2.5, MiniMax H3, Wan-Animate-2 — [VDF AI image](https://vdf.ai/blog/best-local-image-generation-models/); [VDF AI video](https://vdf.ai/blog/best-local-video-generation-models/)
- Other runtimes: WanGP (low-VRAM video UI, select models in 4 GB), stable-diffusion.cpp (GGUF builds of Wan 2.1/2.2, LTX-2.3/2.5, HunyuanVideo 1.5) — [VDF AI video](https://vdf.ai/blog/best-local-video-generation-models/)
- Ollama is not an option: experimental image generation was removed in v0.32.6 (4 Aug 2026) and it does not generate video — [VDF AI image](https://vdf.ai/blog/best-local-image-generation-models/); [VDF AI video](https://vdf.ai/blog/best-local-video-generation-models/)
- Operational notes: GGUF load times are long, offload stutters on tight VRAM, switching models mid-session can cost minutes — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)

### Inferences
- Pipeline design: run ComfyUI as a long-lived service (e.g. `python main.py --listen --port 8188`, from my knowledge of ComfyUI flags; verify), keep one workflow JSON per task (scene image, reference edit, thumbnail background, I2V, upscale), and have the orchestrator submit all jobs of the same model consecutively to avoid model reloads (the model-switch cost cited above). ComfyUI queues submitted prompts and executes them sequentially on one GPU, so the orchestrator can submit the whole batch and track prompt_ids.
- Because the GPL-3.0 (ComfyUI) and AGPL-3.0 (DepthFlow) licences cover the tools, keep them as separate services called over HTTP/CLI rather than embedding their code in proprietary code.
- Diffusers scripts are simpler to version and test for a single fixed model (e.g. Z-Image-Turbo only) but lag ComfyUI for GGUF/Nunchaku quantization and newest-model support; ComfyUI is the better fit on 12–16 GB cards.

### Gaps
- /queue, /interrupt, /free, /upload/image endpoints exist in ComfyUI's "Server Routes" doc but were not read in this session; needed for reference-image upload and VRAM freeing.
- SwarmUI and InvokeAI API capabilities and their current model support were not researched (no source retrieved).
- No measured batch-throughput figures for ComfyUI under queue load were found.

## 5. Thumbnails: local workflows and high-CTR practice

### Takeaway
Practitioner guidance converges on one clear idea, high contrast, an expressive face where the niche suits it, and at most 3–5 bold words that do not repeat the title, at 1280x720 16:9, validated by A/B testing judged on watch time. For Vietnamese text, generate the background/subject locally and composite the text programmatically (Pillow or HTML/CSS render), because no open model is documented as reliable with Vietnamese diacritics.

### Cited Findings
- Recommended spec and style: 1280x720, 16:9, bright contrasting colours, simple design, short bold text, one clear idea — [entreresource](https://entreresource.com/youtube-thumbnail-best-practices/)
- Limit thumbnail text to three words or fewer and do not repeat the title — [vidIQ](https://vidiq.com/blog/post/youtube-thumbnails-5-expert-tips/); vidIQ's 2026 guide allows three to five bold words — [vidIQ 2026](https://vidiq.com/blog/post/youtube-thumbnail-tips/)
- Faces: a vidIQ study reported 69% of thumbnails used a face, 80% among the biggest overperformers — [vidIQ](https://vidiq.com/blog/post/youtube-thumbnail-tips/)
- Counter-evidence: an analysis of a 300K-video dataset found thumbnails with faces perform about the same as those without, with larger differences by niche; multiple faces did better than single faces — [Search Engine Journal](https://www.searchenginejournal.com/do-faces-help-youtube-thumbnails-heres-what-the-data-says/563944/)
- Strong emotional expressions, especially showing the whites of the eyes, are recommended; expression-level analysis — [Kapwing](https://www.kapwing.com/resources/the-youtube-thumbnail-faces-that-attract-the-most-views/)
- YouTube's own thumbnail and title tips — [YouTube Help](https://support.google.com/youtube/answer/12340300?hl=en)
- YouTube's native thumbnail testing optimizes for watch-time outcomes rather than CTR alone; rough practitioner CTR ranges: 3–4% average, 5–7% good (unofficial) — [hellothematic](https://hellothematic.com/youtube-thumbnails-playbook/)
- Text-capable local models: Qwen-Image (excellent English/CJK), Z-Image Turbo (English/Chinese), FLUX.2 klein 4B (short English strings), SDXL poor; Q4 GGUF quantization can hurt text rendering — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/); [RunAIHome](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)
- Vietnamese diacritics reported as dropped or duplicated by image models (anecdotal) — [invideo](https://invideo.io/blog/best-ai-model-text-in-images/)
- A common workflow pattern is to keep a fast model loaded for iteration and switch to a text-capable model only for jobs needing readable text — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- Qwen-Image-2.1 can output transparent RGBA (useful for cut-out subjects) but is non-commercial — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)

### Inferences
- Recommended local thumbnail workflow (synthesis): (1) LLM writes 3–5 thumbnail concepts and a 2–4 word hook different from the title; (2) generate a 16:9 background + exaggerated-emotion subject with Z-Image-Turbo/Qwen-Image at ~1344x768, leaving negative space on one side via the prompt; (3) optionally reuse the series character through Qwen-Image-Edit-2511 for brand consistency; (4) composite Vietnamese text with Pillow or a headless-browser HTML/CSS render using a heavy font with full Vietnamese glyph coverage, thick stroke/outline, drop shadow, high-contrast colours (yellow/white/red on dark); (5) downscale to 1280x720, keep under YouTube's file limit; (6) produce 2–3 variants and use YouTube's built-in thumbnail testing.
- Programmatic text gives 100% correct diacritics, consistent branding and trivially cheap variants; in-model text is only worth it for English text integrated into the scene (signs, objects).
- Given the conflicting face data, faces should be treated as niche-dependent and tested, not assumed.

### Gaps
- No source describing a specific, widely used local ComfyUI "clickbait thumbnail" workflow (with benchmarks or CTR results) was retrieved; the workflow above is my synthesis.
- YouTube Test & Compare specifics (number of variants, eligibility, duration) were not retrieved; the YouTube Help page was not read in detail.
- Local upscalers (e.g. SeedVR2, ESRGAN-family) and background-removal models for thumbnails were not researched.
- YouTube's policy on mass-produced / "inauthentic" AI content and AI-disclosure rules were out of scope here but directly affect monetization; another researcher should cover it.

## 6. Hardware recommendations and rough throughput

### Takeaway
A 12 GB card (RTX 3060) is sufficient for a stills-based pipeline: roughly 200 Z-Image-Turbo images per hour, i.e. all images for one long video in well under an hour; 16 GB runs BF16 Z-Image and FLUX.2 klein 4B comfortably; 24 GB (used RTX 3090, ~$1,500–1,725) is the threshold for Qwen-Image FP8 and practical Wan 2.2 14B video.

### Cited Findings
- Z-Image-Turbo 1024x1024, 8 steps: ~18 s on RTX 3060 12GB (FP8/offload), 15–20 s on RTX 4060 8GB, ~2.3–3.4 s on RTX 4090 — [RunAIHome](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)
- FLUX.2 klein 4B ~1 s on RTX 4090; FLUX.2 dev Q8 15–17 s on RTX 4090 — [RunAIHome](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)
- Electricity: ~0.29 Wh per image (450 W for 2.3 s), about $0.035 per 1,000 images at $0.12/kWh, versus $5 per 1,000 via Alibaba Cloud API — [RunAIHome](https://runaihome.com/blog/z-image-turbo-16gb-vram-home-lab-image-gen-2026/)
- VRAM-tier picks (commercial-safe): 8 GB → FLUX.2 klein 4B FP8, SDXL; 12 GB → Z-Image-Turbo INT8 (6.20 GB), FLUX.2 klein 4B; 16 GB → Z-Image-Turbo, FLUX.2 klein 4B; 24 GB → ERNIE-Image, HiDream-O1-Image, GLM-Image, LongCat-Image; 32–48 GB → Qwen-Image-2512 FP8/BF16 — [VDF AI](https://vdf.ai/blog/best-local-image-generation-models/)
- 24 GB picks also include Qwen-Image FP8 for Apache-licensed text work — [Botmonster](https://botmonster.com/ai/best-local-image-generation-models-2026/)
- Video tiers: 8–12 GB → Wan 2.2 TI2V-5B; 16 GB → Wan 2.2 A14B FP8 with offloading (estimate); 24 GB → Wan 2.2 A14B FP8 (estimate); 32 GB+ → LTX-2.5 — [VDF AI](https://vdf.ai/blog/best-local-video-generation-models/)
- Used GPU prices (eBay US sold, Oct–Nov 2026): RTX 3060 12GB ~$310–350; RTX 3090 ~$1,500–1,725; RTX 4090 ~$2,900–3,100; RTX 5090 ~$5,900–6,350 — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/)
- RTX 3090 video times are ~40–50% longer than RTX 4090; RTX 5090 ~30% faster than 4090 for image diffusion — [InsiderLLM](https://insiderllm.com/guides/local-ai-video-generation/); [NVIDIA forum](https://forums.developer.nvidia.com/t/image-diffusion-speeds/369095)

### Inferences
- Images/hour (derived from cited seconds per image, pure sampling time, excluding model load, VAE/save overhead and rejects): Z-Image-Turbo on RTX 3060 12GB ≈ 200/h (18 s); on RTX 4090 ≈ 1,050–1,550/h (2.3–3.4 s); FLUX.2 klein 4B on RTX 4090 ≈ up to ~3,600/h (1 s); FLUX.2 dev Q8 on 4090 ≈ 210–240/h; SDXL base 20 steps on 4090 ≈ 600/h. Realistic sustained throughput is plausibly 60–80% of these after overhead and a 10–30% reject rate.
- 16 GB cards (4060 Ti 16GB / 4070 Ti Super / 5060 Ti 16GB): no cited figure; expected to sit between the 3060 and 4090 numbers, likely several hundred Z-Image images/hour with the BF16 model fully in VRAM (estimate, unverified).
- A 10-minute video with a scene change every 5–8 s needs ~75–120 images: ~25–40 minutes on a 3060, 2–7 minutes on a 4090. Image generation is not the bottleneck on any modern 12 GB+ card; video generation is.
- Buying guidance: stills + parallax pipeline → 12–16 GB is enough (RTX 3060 12GB minimum, 16 GB card preferred to run BF16 Z-Image plus an edit model); adding Qwen-Image-Edit reference editing and Wan 2.2 14B hero clips → 24 GB (used RTX 3090 is the value pick at the cited prices); LTX-2.5 with audio → 32 GB (RTX 5090).
- System RAM of 32–64 GB is advisable because offloading-based workflows move text encoders and model experts to system memory (inference from the offloading figures; no source cited a RAM number).

### Gaps
- No measured benchmarks for 16 GB cards, RTX 4070, RTX 3090 or RTX 5090 with Z-Image-Turbo / FLUX.2 klein were captured.
- No measured end-to-end "images per hour through the ComfyUI queue" figures were found; all hourly numbers above are arithmetic from per-image sampling times.
- Throughput of Qwen-Image / Qwen-Image-Edit-2511 with Lightning on 12–24 GB cards is unknown (only an unqualified vendor figure of 1.6–9.6 s on a 4090).
- New-GPU retail prices and Vietnam-local prices were not researched.
