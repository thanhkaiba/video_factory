# Local AI audio for an automated YouTube pipeline: TTS (Vietnamese priority), music/SFX, subtitles, video assembly (state as of 2026-11-27)

Method note: ~30 tool calls (searches + primary-page fetches). Page contents were read through a summarising fetch tool, so numbers below are as reported by that tool from the cited page; anything I could not source is in "Gaps" and explicitly marked as unverified background knowledge. Vendor/author benchmark claims are labelled as self-reported.

## Local TTS: which models support Vietnamese well (plus English), cloning, VRAM, speed, license

### Takeaway
For monetized Vietnamese narration, the commercially-clean local candidates found are VieNeu-TTS v3 Turbo (Apache-2.0 repo, vi+en, cloning, ~1.1 GB VRAM), OmniVoice (Apache-2.0 repo, 8,482 h of Vietnamese training data, zero-shot cloning), ZeroTTS (MIT, lowest self-reported Vietnamese WER, but no cloning in the public release) and ViZipVoice (Apache-2.0 per search result). The historically popular Vietnamese options — F5-TTS Vietnamese fine-tunes, EraX-Smile, ZipVoice-Vietnamese-2500h, viXTTS/XTTS-v2, Viterbox — are all non-commercial (CC-BY-NC / CC-BY-NC-SA / CPML) and should be excluded from a monetized channel.

### Cited Findings

**Comparison table (only sourced cells; "n/s" = not stated on the source page)**

| Model | Vietnamese | Voice cloning | VRAM / speed | License / commercial | Source |
|---|---|---|---|---|---|
| VieNeu-TTS v3 Turbo | Yes, bilingual vi+en | Yes, 3–8 s clip | Peak 1.1 GB VRAM at 16 concurrent streams (RTX 3060); GPU RTF 0.011–0.02 batched, ~0.10 single sentence; CPU RTF 0.55–0.62 fp32, 0.35–0.37 int8 (12th-gen i5) | Repo Apache-2.0; no separate weight license stated in README | [GitHub](https://github.com/pnnbao97/VieNeu-TTS) |
| VieNeu-TTS v3 Nano (preview) | Yes (close to Turbo); English weaker | Yes (+~110 MB graphs) | 48M params, 282 MB, CPU-only ONNX; RTF 0.22 (16 steps) / 0.11 (8 steps) on i5 | n/s | [GitHub](https://github.com/pnnbao97/VieNeu-TTS) |
| VieNeu-TTS v4 | n/s | "near-original fidelity" | n/s | Proprietary, API-only (vieneu.io) — not local | [GitHub](https://github.com/pnnbao97/VieNeu-TTS) |
| VieNeu-TTS older 0.3B | Yes | Yes | n/s | CC BY-NC 4.0, commercial prohibited without authorization (older 0.5B: Apache-2.0) | [PyPI vieneu](https://pypi.org/project/vieneu/1.1.0/) |
| OmniVoice (k2-fsa) | Yes — row "607 Vietnamese vi vie 8481.98" hours training data | Zero-shot, 3–10 s ref; auto-transcribes ref with Whisper | RTF "as low as 0.025"; H100 fp16 baseline RTF 0.0899 (bs1); tested on 4 GB Intel Arc A310 | Repo Apache-2.0; separate weight license n/s | [GitHub](https://github.com/k2-fsa/OmniVoice), [languages.md](https://raw.githubusercontent.com/k2-fsa/OmniVoice/master/docs/languages.md) |
| ZeroTTS (zeroweight-ai) | Yes, Vietnamese-specific; self-reported WER 1.03% | NOT in public release (encoder unpublished; preset .npz voices only) | 202M params, ONNX, CPU RTF ~0.50 on 8 threads, 53–89 ms first audio | MIT weights+code (benchmark dataset CC-BY-NC) | [HF](https://huggingface.co/thuongvv/ZeroTTS) |
| ViZipVoice | Yes (ZipVoice fine-tune) | Zero-shot | n/s | Apache-2.0 (per search summary of card — verify) | [HF](https://huggingface.co/contextboxai/ViZipvoice) |
| ZipVoice-Vietnamese-2500h | Yes, 2,500 h (PhoAudioBook, ViVoice, TeacherDinh-UEH) | Zero-shot | 123M params, "small and fast", no figures | CC-BY-NC-SA-4.0 — NON-COMMERCIAL | [HF](https://huggingface.co/wt5719001/ZipVoice-Vietnamese-2500h) |
| F5-TTS (base) | No native vi | Zero-shot | n/s | Code MIT; checkpoints CC-BY-NC-4.0 (Emilia data) — NON-COMMERCIAL | [HF README](https://huggingface.co/SWivid/F5-TTS/blob/main/README.md), [GitHub](https://github.com/swivid/f5-tts) |
| F5-TTS-Vietnamese-ViVoice (hynt) | Yes, 1,000 h | Zero-shot | n/s | Non-commercial research only | [HF](https://huggingface.co/hynt/F5-TTS-Vietnamese-ViVoice) |
| EraX-Smile-UnixSex-F5 | Yes, >2.7M vi samples incl. 1,000 h private set; needs Vinorm text normalization | Zero-shot | n/s | cc-by-nc-4.0 — NON-COMMERCIAL; vendor says a separate from-scratch commercial model exists on request | [HF](https://huggingface.co/erax-ai/EraX-Smile-UnixSex-F5) |
| zalopay/vietnamese-tts (F5 fine-tune) | Yes, 200+ h | Zero-shot | n/s | Card says CC-BY-4.0 (but F5 base weights are CC-BY-NC — conflict, treat as risky) | [HF](https://huggingface.co/zalopay/vietnamese-tts) |
| viXTTS (capleaf) | Yes; poor on sentences <10 words | Zero-shot (XTTS) | n/s | Coqui Public Model License (CPML) — NON-COMMERCIAL | [HF](https://huggingface.co/capleaf/viXTTS) |
| Chatterbox Multilingual V3 | CONFLICT (see below) | Yes, ~10 s ref; cross-language | 500M params; VRAM n/s | MIT; every output carries PerTh neural watermark | [GitHub](https://github.com/resemble-ai/chatterbox) |
| Viterbox (Chatterbox vi fine-tune) | Yes | Yes | n/s | CC BY-NC 4.0 — NON-COMMERCIAL | [HF](https://huggingface.co/dolly-vn/viterbox) |
| Fish Speech S2-Pro | "about a hundred languages", Vietnamese not named on page | Yes | 4B params; RTF 0.195 on one H200; ~100 ms first audio | Fish Audio Research License (weights) — commercial terms not confirmed | [GitHub](https://github.com/fishaudio/fish-speech) |
| CosyVoice 3 (Fun-CosyVoice3-0.5B-2512) | NO — 9 languages (zh, en, ja, ko, de, es, fr, it, ru) | Zero-shot, cross-lingual | 0.5B; 150 ms streaming latency | Apache-2.0 | [GitHub](https://github.com/FunAudioLLM/CosyVoice) |
| Kokoro-82M | No official vi (maintainer had no Vietnamese data, Mar 2025); unverified third-party "ContextBoxAI Kokoro Vietnamese" checkpoint mentioned | No | 82M | Apache-2.0 | [GitHub issue #153](https://github.com/hexgrad/kokoro/issues/153), [AssemblyAI](https://www.assemblyai.com/blog/free-open-source-text-to-speech) |
| Dia (Nari Labs) | No — English only | — | n/s | Apache-2.0 | [AssemblyAI](https://www.assemblyai.com/blog/free-open-source-text-to-speech) |
| Orpheus | Multilingual = research preview; vi not confirmed | — | n/s | Code Apache-2.0, weights gated | [AssemblyAI](https://www.assemblyai.com/blog/free-open-source-text-to-speech) |
| VibeVoice | English + experimental voices in 9 languages (0.5B realtime); README "research use only"; vi not confirmed | — | n/s | Research-use wording | [AssemblyAI](https://www.assemblyai.com/blog/free-open-source-text-to-speech) |
| IndexTTS-2 | vi not confirmed | Yes | n/s | Custom "Bilibili Model License" | [tts.ai](https://tts.ai/text-to-speech/?model=indextts2) |

**Additional detail**
- VieNeu-TTS: v3 Turbo is "the latest open-source version available in this repository"; benchmarks dated September 2026; long text is auto-chunked/batched inside a single `infer()` call and `infer_batch()` takes up to 32 texts; int8 CPU build needs VNNI or it "can produce garbled audio"; fine-tuning needs ~6 GB GPU; v1/v2/v2-CPU/v2-Turbo are deprecated — [GitHub](https://github.com/pnnbao97/VieNeu-TTS)
- ZeroTTS self-reported ZeroBench-TTS results (raw text): WER 1.03% vs OmniVoice 4.13%, XTTS-v2-vietnamese 16.42%, viXTTS 18.40%; UTMOS 2.91 vs 2.76 / 2.43 / 2.35; speaker similarity 0.936 vs 0.950 / 0.940 / 0.935. Paper arXiv 2602.10934 (2026-02-11). Author benchmark, not independently validated — [HF ZeroTTS](https://huggingface.co/thuongvv/ZeroTTS)
- OmniVoice: claims 600+ languages; "voice design" (attribute prompts without reference audio) was trained only on Chinese/English and may be unstable for low-resource languages; long-form handling is not documented — [GitHub](https://github.com/k2-fsa/OmniVoice)
- Chatterbox: the repo README states "As of August 2026, Chatterbox is retired research and is no longer maintained"; code remains MIT as an archive; line-up = Turbo 350M (English), Nano 110M (English, CPU ~3x realtime on 8 cores), Multilingual V3 500M (23+ languages), 6 single-language packs (zh, es-LatAm, pt-BR, es-ES, pt-PT, hi) — [GitHub](https://github.com/resemble-ai/chatterbox)
- CONFLICT on Chatterbox Vietnamese: the fetch of the GitHub README reported Vietnamese absent from the 23-language list; a search summary of Resemble's own v3 pages reported Vietnamese (vi) in the v3 language list — [GitHub](https://github.com/resemble-ai/chatterbox); contradicted by [Resemble v3 blog](https://www.resemble.ai/resources/chatterbox-multilingual-v3-tts-with-embedded-watermarking-for-25-languages). Must be tested hands-on before relying on it.
- Fish Audio: repo now lists "Fish Audio Drama 3" as new flagship and S2-Pro (4B) as previous generation; code+weights under "Fish Audio Community License", S2-Pro weights under "Fish Audio Research License" — [GitHub](https://github.com/fishaudio/fish-speech)
- XTTS-v2 is under the non-commercial CPML and Coqui (the company) has closed, so no commercial license can be purchased — [yaps.ai](https://www.yaps.ai/blog/best-local-tts-models)
- KorvaTTS is described as a Vietnamese-first on-device TTS using voice styles rather than cloning — [PyPI](https://pypi.org/project/korvatts/)
- Piper: engine license reported inconsistently (MIT vs GPL-3.0-or-later) and per-voice dataset licenses vary — [tts.ai](https://tts.ai/text-to-speech/?model=piper)

### Inferences
- Shortlist for a monetized Vietnamese channel: (1) VieNeu-TTS v3 Turbo — only option found that is simultaneously Vietnamese-native, bilingual, cloning-capable, tiny VRAM, with built-in long-text chunking and Apache-2.0; (2) OmniVoice — strongest data scale for Vietnamese (8.5k h) and Apache-2.0, good second engine / fallback; (3) ZeroTTS — best if a fixed preset narrator voice is acceptable and CPU-only inference is desired.
- At GPU RTF ~0.02–0.10 a 12-minute narration renders in roughly 15–75 s with VieNeu v3 Turbo, so TTS is not the pipeline bottleneck; TTS can share a 8–12 GB GPU with image/video models.
- Pipeline design for long-form stability regardless of engine: sentence-level chunking, Vietnamese text normalization (numbers, dates, abbreviations, English loanwords) before TTS, per-chunk ASR round-trip check (WER threshold, re-generate on failure), then concatenate with fixed pauses. The ASR round-trip also yields word timestamps for captions.
- Use a licensed/own/consented reference voice; all cloning models carry anti-impersonation terms.
- Chatterbox being retired (Aug 2026) plus mandatory watermark makes it a weak foundation even for English; for English secondary content, Kokoro (Apache-2.0, no cloning) or VieNeu/OmniVoice bilingual are simpler.

### Gaps
- VieNeu-TTS v3 Turbo weights: Hugging Face model-card license was not opened (PyPI page for v2.6.1 showed a "Hugging Face v2 Turbo License" heading with no terms). Confirm weight license on the HF card before monetizing.
- OmniVoice weight license (HF card) and VRAM not confirmed; Vietnamese listening quality has no independent evaluation found (only ZeroTTS's author benchmark, in which OmniVoice had 4.13% WER).
- No independent blind listening test / arena for Vietnamese was found; TTS Arena leaderboards were not checked. Vietnamese community posts (Viblo, Facebook groups, r/LocalLLaMA) were not retrieved.
- Not verified this session (background knowledge only, treat as unverified): Higgs Audio v2 (Apache-2.0 as I recall, ~24 GB VRAM class, no confirmed Vietnamese); Piper has vi_VN voices (vais1000, vivos, 25hours_single) with dataset-dependent licenses; IndexTTS-2 is zh/en focused; Dia2; Qwen3-TTS, Echo-TTS, Step-Audio-EditX, Pocket-TTS appear in 2026 tool lists ([TTS-Audio-Suite](https://github.com/diodiogod/TTS-Audio-Suite)) but Vietnamese support was not checked.
- Fish Speech S2/Drama 3 Vietnamese quality, VRAM and exact commercial terms not confirmed.
- Long-form stability figures (drift over minutes) were not found for any model.

## Local music generation and SFX: quality, VRAM, license; royalty-free alternative

### Takeaway
ACE-Step 1.5 (MIT, <4 GB VRAM base, up to 10-minute tracks, XL 4B variant released 2026-04-02) is the clear local choice for commercially usable background music; Stable Audio Open/3.0 is usable commercially only under Stability's Community License (<US$1M annual revenue, registration). MusicGen/AudioGen and MMAudio weights are CC-BY-NC — not for monetized output.

### Cited Findings
- ACE-Step 1.5: MIT license; "runs locally with less than 4GB of VRAM"; "under 2s per full song on A100, under 10s on RTX 3090"; 10 s to 10 min (600 s) generation; lyrics in 50+ languages; LoRA training (example: 8 songs, 1 hour on a 12 GB 3090); Repaint & Edit; Vocal2BGM — [GitHub](https://github.com/ACE-Step/ACE-Step-1.5)
- ACE-Step 1.5 XL (4B DiT; xl-base / xl-sft / xl-turbo) released 2026-04-02; needs ≥12 GB VRAM with offload+quantization or ≥20 GB without; weights ~9 GB vs ~4.7 GB for the 2B model — [GitHub](https://github.com/ACE-Step/ACE-Step-1.5)
- ACE-Step authors claim quality "between Suno v4.5 and Suno v5" (self-reported, no evidence on page); the README's disclaimer asks users to verify originality and disclose AI involvement; the page makes no training-data provenance claim — [GitHub](https://github.com/ACE-Step/ACE-Step-1.5); technical report [arXiv 2602.00744](https://arxiv.org/abs/2602.00744)
- Stable Audio Open 1.0 license (Stability AI Community License): free, including commercial use, for individuals/organizations under US$1,000,000 annual revenue; above that an Enterprise license is required — [HF LICENSE](https://huggingface.co/stabilityai/stable-audio-open-1.0/blob/main/LICENSE.md)
- Stable Audio 3.0 family: three of four models are open-weight under the same Community License — [Stability AI](https://stability.ai/news-updates/meet-stable-audio-3-the-model-family-built-for-artistic-experimentation-with-open-weight-models)
- MusicGen (large, 3.3B): "Code is released under MIT, model weights are released under CC-BY-NC 4.0"; trained on 20K hours of licensed music (Meta Music Initiative Sound Collection, Shutterstock, Pond5) — [HF](https://huggingface.co/facebook/musicgen-large)
- MMAudio (video-to-audio and text-to-audio SFX): code MIT, checkpoints CC-BY-NC 4.0, "We do not guarantee that the pre-trained models are suitable for commercial use"; ~6 GB VRAM in 16-bit mode; default 8 s clips; trained on AudioSet, Freesound, VGGSound, AudioCaps, WavCaps — [GitHub](https://github.com/hkchengrex/MMAudio)

### Inferences
- Recommended: ACE-Step 1.5 turbo (2B) for instrumental beds — generate a few 2–4 minute instrumentals per video (prompt "instrumental", no lyrics) and loop/crossfade; runs on the same 8–12 GB GPU as TTS. Use XL only with ≥12 GB.
- For SFX (whoosh, pop, riser, ambience), Stable Audio Open is the only sourced local model with a commercial path (<$1M revenue). MMAudio/AudioGen are excluded by NC weights. A small curated SFX pack is a lower-risk, deterministic alternative for the handful of transition sounds a pipeline actually needs.
- AI music carries Content ID / originality uncertainty (ACE-Step's own disclaimer); keep generation seeds/prompts logged per video as provenance.

### Gaps
- YuE, DiffRhythm, AudioGen specifics and any newer 2026 music models: not retrieved. Unverified background knowledge: YuE is Apache-2.0 but slow and VRAM-heavy (lyrics-to-song), DiffRhythm is Apache-2.0-coded fast full-song diffusion; AudioGen weights are CC-BY-NC like MusicGen.
- Stable Audio Open VRAM and max duration not sourced here (background: 1.0 generates up to 47 s stereo 44.1 kHz).
- YouTube Audio Library terms were not fetched (background: free for monetized YouTube videos, some tracks require attribution; no official API for bulk download, so it is a manual curated-library step rather than an automated one).
- No independent quality comparison of ACE-Step 1.5 vs Stable Audio 3.0 was found.

## Subtitles: word-level timestamps (Vietnamese accuracy) and animated karaoke/Hormozi-style caption rendering

### Takeaway
Because the script text is already known, the most accurate route is forced alignment of the known text to the TTS audio (or per-sentence TTS timing + alignment within the sentence) rather than free ASR; WhisperX ships a default Vietnamese aligner (`nguyenvulebinh/wav2vec2-base-vi-vlsp2020`). For rendering, the options are ASS+libass (fastest, pure FFmpeg), pycaps (CSS-styled, alpha), or Remotion `@remotion/captions` (most flexible, license needed above 3 people).

### Cited Findings
- WhisperX default alignment model for Vietnamese: `"vi": 'nguyenvulebinh/wav2vec2-base-vi-vlsp2020'`; 36 languages in `DEFAULT_ALIGN_MODELS_HF` — [alignment.py](https://raw.githubusercontent.com/m-bain/whisperX/main/whisperx/alignment.py)
- WhisperX: BSD-2-Clause; ~70x realtime with large-v2 batched; large-v2 beam 5 needs <8 GB GPU memory (less with smaller models / int8); words containing characters not in the align model's dictionary (e.g. "2014.", "£13.60") get no timestamp — [GitHub](https://github.com/m-bain/whisperX)
- ctc-forced-aligner: BSD-2-Clause code, MMS-based, 1,130-language coverage, ISO-639-3 codes, word/sentence/char granularity, "at least 5X less memory" than TorchAudio's forced-alignment API; README warns "the default model has CC-BY-NC 4.0 License, so make sure to use a different model for commercial usage"; default model requires `--romanize` — [GitHub](https://github.com/MahmoudAshraf97/ctc-forced-aligner)
- Subtitle Edit adopted MMS-300M forced alignment for Whisper word timestamps — [GitHub issue](https://github.com/SubtitleEdit/subtitleedit/issues/11332)
- English-only studies: Montreal Forced Aligner outperformed both WhisperX and MMS for alignment (Interspeech 2024) — [arXiv 2406.19363](https://arxiv.org/pdf/2406.19363); an Oct 2026 paper reports MMS-300M CTC aligner at 46.8 ms boundary error on clean TIMIT — [arXiv 2610.17782](https://arxiv.org/html/2610.17782v1). Neither evaluates Vietnamese.
- Remotion `createTikTokStyleCaptions()`: groups `Caption` objects (`text`, `startMs`, `endMs`, `timestampMs`, `confidence`) into pages with per-word `tokens` (`fromMs`, `toMs`); `combineTokensWithinMilliseconds` controls words per page (low value = word-by-word); text is whitespace-sensitive (leading space per word; render with `white-space: pre`) — [Remotion docs](https://www.remotion.dev/docs/captions/create-tiktok-style-captions)
- pycaps: open-source Python library/CLI for CSS-styled animated subtitles with Whisper transcription; word states `word-not-narrated-yet` / `word-being-narrated` / `word-already-narrated`; tagging by regex/word list/AI; README says "very alpha stage" and not on PyPI; a browser-less `[fast]` renderer exists — [GitHub](https://github.com/francozanardi/pycaps), [pycaps.com](https://www.pycaps.com/)

### Inferences
- Recommended flow: TTS per sentence (durations known exactly → sentence-level SRT for free) → WhisperX `align()` with the known script text as the transcript and the Vietnamese wav2vec2 model → word-level JSON → generate both (a) a plain SRT/VTT for YouTube upload and (b) burned-in animated captions.
- Normalize the script before both TTS and alignment (spell out numbers/currency/dates in Vietnamese) — this fixes both mispronunciation and WhisperX's "no timestamp for words with digits/symbols" limitation; keep a mapping to display the original form on screen.
- Vietnamese is monosyllabic and space-separated per syllable, so "word-level" = syllable-level; group 2–4 syllables per caption page (Remotion `combineTokensWithinMilliseconds` or own grouping) so compound words (e.g. "tự động") are not split across pages.
- Commercial-license caution: MMS aligner default weights are CC-BY-NC; the WhisperX wav2vec2 Vietnamese model's license was not checked. The aligner only produces timing metadata, not shipped audio, but it is still commercial use of the model.
- Rendering choice: ASS karaoke (`\k`/`\kf` tags, per-word `\t` scale/colour transforms) burned with FFmpeg `subtitles`/`ass` filter is the cheapest and fully local; Remotion gives spring/bounce/emoji-level control; pycaps sits between but is alpha.

### Gaps
- No Vietnamese-specific alignment accuracy numbers (ms boundary error) or Whisper large-v3 / PhoWhisper Vietnamese WER figures were retrieved.
- License of `nguyenvulebinh/wav2vec2-base-vi-vlsp2020` not checked (background recollection: CC-BY-NC-4.0 — verify; if so, an MFA Vietnamese acoustic model or a permissive CTC model is needed).
- MFA Vietnamese acoustic model/dictionary availability, stable-ts and faster-whisper word-timestamp behaviour for Vietnamese were not sourced (background: MFA publishes a Vietnamese MFA model; stable-ts has an `align()` mode for known text; faster-whisper is MIT with `word_timestamps=True`).
- Whether VieNeu/OmniVoice can emit timestamps directly from the TTS: not documented on their pages.
- No sourced ASS-karaoke tutorial/benchmark was retrieved.

## Video assembly and effects: FFmpeg, MoviePy v2, Remotion (license), Editly, Revideo/Motion Canvas, NVENC

### Takeaway
Only Remotion's terms were verified: free for individuals and companies of up to 3 people (commercial use allowed), otherwise a Company License — $25/seat/month (Creators) or $0.01/render with a $100/month minimum (Automators); Enterprise from $500/month. No sourced performance comparison of FFmpeg vs MoviePy vs Remotion was found; the recommendation below is inference.

### Cited Findings
- Remotion Free License: individuals and companies of up to 3 people; eligibility depends on total company headcount; no functional difference between free and company license — [pricing](https://www.remotion.dev/docs/license/pricing), [FAQ](https://www.remotion.dev/docs/license/faq)
- Remotion Company License: Creators $25 per seat per month; Automators $0.01 per render billed in blocks of 1,000 ($10) with $100 monthly minimum; developers on automation projects do not need a Creators seat; Enterprise starts at $500/month — [pricing](https://www.remotion.dev/docs/license/pricing)
- Remotion license text limits the free tier to for-profit organizations with up to 3 employees — [LICENSE.md](https://raw.githubusercontent.com/remotion-dev/remotion/HEAD/LICENSE.md)
- pycaps runs its animations from Python via "movielite" rather than CSS keyframes — [pycaps.com](https://www.pycaps.com/)

### Inferences
- For a solo creator / ≤3-person team the Remotion free license applies even to monetized videos; if the operation is part of a company with ≥4 people, an automated pipeline falls under Automators (min $100/month).
- Suggested architecture (inference, not benchmarked here): FFmpeg as the backbone — per-scene clips rendered independently (image + Ken Burns/zoompan or AI video clip, scaled to 1920x1080 or 1080x1920), concatenated with `xfade`, captions burned from ASS, audio mixed in one filter graph, encoded with `h264_nvenc`. This is deterministic, license-free, and the fastest for 8–15 minute videos. Use Remotion only for caption/motion-graphics layers that need web-grade animation (or for Shorts where style matters most), since headless-Chrome frame rendering is much slower per frame than FFmpeg filters for long videos.
- MoviePy v2 is convenient for prototyping but composes frames in Python/NumPy, so it is typically the slowest option for 10+ minute 1080p renders; prefer generating FFmpeg commands from Python.
- NVENC accelerates only encoding; zoompan, xfade, and libass run on CPU, so render scenes in parallel processes and pre-upscale stills (e.g. 2x) before zoompan to avoid its known jitter.

### Gaps
- No sources retrieved for: MoviePy v2 performance, Editly maintenance status, Revideo/Motion Canvas license and status, FFmpeg zoompan/xfade/NVENC performance numbers. Unverified background: Editly is MIT but lightly maintained; Motion Canvas is MIT; Revideo is an MIT fork of Motion Canvas for headless/API rendering (its 2026 status unknown); FFmpeg is LGPL/GPL depending on build.
- Remotion docs do not define on the pricing page what counts as a "render" for self-hosted Automators billing (FAQ / automatic-billing page not read).

## Audio post: loudness normalization (-14 LUFS) and ducking music under voice

### Takeaway
Use FFmpeg two-pass `loudnorm` to about -14 LUFS integrated / -1 dBTP on the final mix; single-pass can miss the target by ~1 LU. Sidechain ducking was not sourced this session.

### Cited Findings
- Common target for online video is -14 LUFS integrated with true peak ≤ about -1 dBTP; YouTube is widely measured to normalize to roughly that level, though it publishes no simple official "master to -14" rule and some guides cite -16 — [32blog](https://32blog.com/en/ffmpeg/ffmpeg-audio-normalization-loudnorm), [mitz17](https://mitz17.com/en/blog/ffmpeg-loudnorm-guide/), [JAD Apps](https://jadapps.app/audio-tools/solutions/lufs-normalize-for-youtube-free)
- Two-pass procedure: pass 1 `loudnorm=...:print_format=json` to measure; pass 2 feeds measured_I/TP/LRA/thresh with `linear=true`; single-pass loudnorm is a live estimator that "routinely lands a full LU off target"; add `aresample=48000` after loudnorm because the filter upsamples internally — [DEV: numpy SFX + two-pass loudnorm](https://dev.to/fast_data_asap/how-to-add-sound-effects-to-a-code-rendered-video-with-numpy-and-hit-14-lufs-with-ffmpegs-2nee), [ffmpeg-micro](https://www.ffmpeg-micro.com/blog/ffmpeg-loudnorm-filter-ebu-r128)

### Inferences
- Chain: normalize voice alone first (so TTS chunks are consistent) → mix music at roughly -18 to -22 dB below voice with ducking → SFX → two-pass loudnorm on the full mix → AAC 48 kHz.
- Ducking can be done either with FFmpeg `sidechaincompress` (music as main input, voice as sidechain) or, more deterministically, by computing volume envelopes from the known sentence timings (we know exactly when the voice speaks) and applying `volume` automation with short fades.

### Gaps
- No source retrieved for `sidechaincompress` parameters (background starting point, unverified: `threshold=0.03:ratio=8:attack=20:release=400`, tune by ear).
- YouTube's exact current normalization behaviour (it only turns loud content down, not quiet content up — background knowledge) was not confirmed from an official source.
